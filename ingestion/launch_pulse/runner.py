"""Thin gateway over apify-client so the pipeline can be tested without network access."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol

from launch_pulse.config import ActorSpec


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
    console_url: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.status == "SUCCEEDED"


class ActorGateway(Protocol):
    def call(self, spec: ActorSpec, run_input: dict[str, Any], max_total_charge_usd: float) -> RunResult: ...

    def iter_items(self, dataset_id: str) -> Iterator[dict[str, Any]]: ...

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
    )


class ApifyGateway:
    def __init__(self, token: str):
        from apify_client import ApifyClient

        self._client = ApifyClient(token)

    def call(self, spec: ActorSpec, run_input: dict[str, Any], max_total_charge_usd: float) -> RunResult:
        run = self._client.actor(spec.actor_id).call(
            run_input=run_input,
            memory_mbytes=spec.memory_mbytes,
            run_timeout=dt.timedelta(seconds=spec.timeout_secs),
            max_total_charge_usd=Decimal(str(platform_charge_cap(max_total_charge_usd))),
            logger=None,
        )
        if run is None:
            raise RuntimeError(f"{spec.actor_id}: run did not finish (no run returned)")
        return _to_result(run)

    def refresh(self, result: RunResult) -> RunResult:
        """Re-read the run. Charged event counts settle a few seconds after the run returns."""
        run = self._client.run(result.run_id).get()
        return _to_result(run) if run is not None else result

    def iter_items(self, dataset_id: str) -> Iterator[dict[str, Any]]:
        yield from self._client.dataset(dataset_id).iterate_items(clean=True)
