"""One JSON manifest per Actor run: the ingestion layer's observability record.

dbt reads these (ops_ingestion_runs) to report status, volume, cost and duration per run.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict
from typing import Any

from launch_pulse.budget import CostEstimate
from launch_pulse.runner import RunResult

MANIFEST_VERSION = 1


def manifest_key(project_id: str, pipeline_run_id: str, source: str, mode: str, run_id: str) -> str:
    return f"_manifests/project={project_id}/pipeline_run_id={pipeline_run_id}/{source}-{mode}-{run_id}.json"


def build(
    *,
    project_id: str,
    pipeline_run_id: str,
    source: str,
    mode: str,
    actor_id: str,
    budget_profile: str,
    run_input: dict[str, Any],
    input_hash: str,
    estimate: CostEstimate,
    max_run_cost_usd: float,
    status: str,
    run: RunResult | None = None,
    rows_by_entity: dict[str, int] | None = None,
    files: list[dict[str, Any]] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    rows_by_entity = rows_by_entity or {}
    duration = None
    if run and run.started_at and run.finished_at:
        duration = (run.finished_at - run.started_at).total_seconds()
    return {
        "manifest_version": MANIFEST_VERSION,
        "written_at": dt.datetime.now(dt.UTC).isoformat(),
        "project_id": project_id,
        "pipeline_run_id": pipeline_run_id,
        "source": source,
        "mode": mode,
        "actor_id": actor_id,
        "budget_profile": budget_profile,
        "status": status,  # succeeded | empty | failed | aborted
        "error": error,
        "apify_run": asdict(run) if run else None,
        "duration_secs": duration,
        "rows_total": sum(rows_by_entity.values()),
        "rows_by_entity": rows_by_entity,
        "estimated_cost_usd": estimate.total_usd,
        "estimated_cost_breakdown": estimate.breakdown,
        "max_run_cost_usd": max_run_cost_usd,
        "actual_cost_usd": run.usage_total_usd if run else None,
        "input_hash": input_hash,
        "input": run_input,
        "files": files or [],
    }


def to_bytes(manifest: dict[str, Any]) -> bytes:
    return json.dumps(manifest, indent=2, default=str).encode()
