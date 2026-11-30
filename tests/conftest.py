from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from launch_pulse.config import ActorSpec, load_actors, load_budget, load_project
from launch_pulse.runner import RunResult
from launch_pulse.settings import REPO_ROOT, Settings


@pytest.fixture
def project():
    return load_project(REPO_ROOT / "config/projects/gta6.yml")


@pytest.fixture
def tiny():
    return load_budget(REPO_ROOT / "config/budgets.yml", "tiny")


@pytest.fixture
def actors():
    return load_actors(REPO_ROOT / "config/actors.yml")


@pytest.fixture
def settings(tmp_path: Path, monkeypatch) -> Settings:
    for var in ("GITHUB_RUN_ID", "APIFY_TOKEN", "STORAGE_BACKEND", "BUDGET_PROFILE", "MAX_RUN_COST_USD"):
        monkeypatch.delenv(var, raising=False)
    s = Settings.from_env(env_file=tmp_path / "missing.env")
    return dataclasses.replace(
        s,
        local_data_dir=tmp_path / "data",
        storage_backend="local",
        pipeline_run_id="test-run",
        apify_token=None,
        budget_profile="tiny",
        max_run_cost_usd=0.25,
    )


class FakeGateway:
    """Stands in for Apify: returns canned items per actor, records calls."""

    def __init__(self, items_by_actor: dict[str, list[dict[str, Any]]], status: str = "SUCCEEDED"):
        self.items_by_actor = items_by_actor
        self.status = status
        self.calls: list[tuple[str, dict[str, Any], float]] = []
        self.refreshed: list[str] = []
        self.waited: list[str] = []
        self.stored_input: dict[str, Any] | None = None
        self.adopt_dataset: str | None = None

    def call(self, spec: ActorSpec, run_input: dict[str, Any], max_total_charge_usd: float) -> RunResult:
        self.calls.append((spec.actor_id, run_input, max_total_charge_usd))
        now = dt.datetime.now(dt.UTC)
        return RunResult(
            run_id=f"run{len(self.calls)}",
            status=self.status,
            dataset_id=spec.actor_id,
            started_at=now - dt.timedelta(seconds=30),
            finished_at=now,
            usage_total_usd=0.01,
            charged_event_counts={},  # stale at return time, like the real API
        )

    def iter_items(self, dataset_id: str) -> Iterator[dict[str, Any]]:
        yield from self.items_by_actor.get(dataset_id, [])

    def wait(self, run_id: str) -> RunResult:
        self.waited.append(run_id)
        now = dt.datetime.now(dt.UTC)
        return RunResult(
            run_id=run_id,
            status=self.status,
            dataset_id=self.adopt_dataset,
            started_at=now,
            finished_at=now,
            usage_total_usd=0.01,
            charged_event_counts={},
        )

    def get_input(self, run_id: str) -> dict[str, Any] | None:
        return self.stored_input

    def refresh(self, result: RunResult) -> RunResult:
        self.refreshed.append(result.run_id)
        return dataclasses.replace(result, charged_event_counts={"post": 2})
