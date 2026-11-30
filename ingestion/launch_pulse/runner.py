"""Thin gateway over apify-client so the pipeline can be tested without network access."""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol

from launch_pulse.config import ActorSpec

log = logging.getLogger("launch_pulse.runner")


@dataclass(frozen=True)
class RunResult:
    run_id: str
    status: str
    dataset_id: str | None
    started_at: dt.datetime | None
    finished_at: dt.datetime | None
    usage_total_usd: float | None
    charged_event_counts: dict[str, int] = field(default_factory=dict)
    build_number: str | None = None
    status_message: str | None = None
    console_url: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.status == "SUCCEEDED"


class ActorGateway(Protocol):
    def call(self, spec: ActorSpec, run_input: dict[str, Any], max_total_charge_usd: float) -> RunResult: ...

    def iter_items(self, dataset_id: str) -> Iterator[dict[str, Any]]: ...

    def wait(self, run_id: str) -> RunResult: ...

    def get_input(self, run_id: str) -> dict[str, Any] | None: ...

    def refresh(self, result: RunResult) -> RunResult: ...


# Apify rejects a maxTotalChargeUsd below this. Our own, lower MAX_RUN_COST_USD is enforced before the
# run (worst-case estimate) and by maxItems in the input; the platform cap is the backstop.
APIFY_MIN_CHARGE_CAP_USD = 0.50


def platform_charge_cap(max_run_cost_usd: float) -> float:
    return max(APIFY_MIN_CHARGE_CAP_USD, max_run_cost_usd)


def _enum_str(value: Any) -> str:
    return str(getattr(value, "value", value))


def _to_result(run: Any) -> RunResult:
    counts = run.charged_event_counts or {}
    if not isinstance(counts, dict):
        counts = counts.model_dump() if hasattr(counts, "model_dump") else dict(counts)
    return RunResult(
        run_id=run.id,
        status=_enum_str(run.status),
        dataset_id=run.default_dataset_id,
        started_at=run.started_at,
        finished_at=run.finished_at,
        usage_total_usd=float(run.usage_total_usd) if run.usage_total_usd is not None else None,
        charged_event_counts={str(k): int(v) for k, v in counts.items() if v is not None},
        build_number=run.build_number,
        console_url=getattr(run, "console_url", None),
        status_message=getattr(run, "status_message", None),
    )


TERMINAL_STATUSES = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT", "TIMED_OUT"}
POLL_SECONDS = 60


class ApifyGateway:
    """apify-client wrapper that survives token expiry.

    The Apify CLI login hands out short-lived session tokens (about 30 minutes). So the run is started
    and then polled in short waits, and any 401 makes us ask `token_provider` for a fresh token and retry.
    """

    def __init__(self, token_provider: Callable[[], str | None]):
        self._token_provider = token_provider
        self._client = self._new_client()

    def _new_client(self):
        from apify_client import ApifyClient

        token = self._token_provider()
        if not token:
            raise RuntimeError("no Apify token available")
        return ApifyClient(token)

    def _auth(self, fn: Callable[[Any], Any]) -> Any:
        from apify_client.errors import UnauthorizedError

        try:
            return fn(self._client)
        except UnauthorizedError:
            log.info("Apify token rejected; fetching a fresh one and retrying")
            self._client = self._new_client()
            return fn(self._client)

    def call(self, spec: ActorSpec, run_input: dict[str, Any], max_total_charge_usd: float) -> RunResult:
        run = self._auth(
            lambda c: c.actor(spec.actor_id).start(
                run_input=run_input,
                memory_mbytes=spec.memory_mbytes,
                run_timeout=dt.timedelta(seconds=spec.timeout_secs),
                max_total_charge_usd=Decimal(str(platform_charge_cap(max_total_charge_usd))),
            )
        )
        log.info("actor run started", extra={"apify_run_id": run.id, "actor": spec.actor_id})
        return self.wait(run.id)

    def wait(self, run_id: str) -> RunResult:
        while True:
            run = self._auth(
                lambda c: c.run(run_id).wait_for_finish(wait_duration=dt.timedelta(seconds=POLL_SECONDS))
            )
            if run is not None and _enum_str(run.status) in TERMINAL_STATUSES:
                return _to_result(run)

    def get(self, run_id: str) -> RunResult:
        run = self._auth(lambda c: c.run(run_id).get())
        if run is None:
            raise RuntimeError(f"Apify run {run_id} not found")
        return _to_result(run)

    def get_input(self, run_id: str) -> dict[str, Any] | None:
        run = self._auth(lambda c: c.run(run_id).get())
        record = self._auth(lambda c: c.key_value_store(run.default_key_value_store_id).get_record("INPUT"))
        return (record or {}).get("value")

    def refresh(self, result: RunResult) -> RunResult:
        """Re-read the run. Charged event counts settle a few seconds after the run returns."""
        return self.get(result.run_id)

    def iter_items(self, dataset_id: str) -> Iterator[dict[str, Any]]:
        items = self._auth(lambda c: list(c.dataset(dataset_id).iterate_items(clean=True)))
        yield from items
