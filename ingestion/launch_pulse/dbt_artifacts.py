"""Publish dbt run results as Parquet so the transform layer is observable like ingestion.

After every `dbt build`, `target/run_results.json` (what ran, status, timing, failures) is joined with
`target/manifest.json` (layer, materialization, what a test checks) into one row per node and written to
    _ops/dbt_runs/project={project}/date={YYYY-MM-DD}/{invocation_id}.parquet
dbt reads that history back in `stg_ops__dbt_node_results`, so ops models show earlier builds.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path
from typing import Any

import pyarrow as pa

from launch_pulse.raw import to_parquet_bytes
from launch_pulse.storage import Storage

log = logging.getLogger(__name__)

NODE_SCHEMA = pa.schema(
    [
        ("invocation_id", pa.string()),
        ("pipeline_run_id", pa.string()),
        ("command", pa.string()),
        ("target_name", pa.string()),
        ("dbt_version", pa.string()),
        ("invocation_started_at", pa.timestamp("us", tz="UTC")),
        ("generated_at", pa.timestamp("us", tz="UTC")),
        ("unique_id", pa.string()),
        ("resource_type", pa.string()),
        ("name", pa.string()),
        ("layer", pa.string()),
        ("materialized", pa.string()),
        ("status", pa.string()),
        ("execution_time_s", pa.float64()),
        ("started_at", pa.timestamp("us", tz="UTC")),
        ("completed_at", pa.timestamp("us", tz="UTC")),
        ("rows_affected", pa.int64()),
        ("failures", pa.int64()),
        ("message", pa.string()),
        ("test_name", pa.string()),
        ("tested_node", pa.string()),
        ("tested_column", pa.string()),
        ("severity", pa.string()),
    ]
)

_LAYERS = ("staging", "intermediate", "marts", "ops")


def _ts(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def _layer(node: dict[str, Any], resource_type: str) -> str | None:
    if resource_type == "seed":
        return "seeds"
    parts = Path(node.get("original_file_path") or "").parts
    for part in parts:
        if part in _LAYERS:
            return part
    return None


def _timing(result: dict[str, Any], name: str) -> dict[str, Any]:
    return next((t for t in result.get("timing") or [] if t.get("name") == name), {})


def node_rows(run_results: dict[str, Any], manifest: dict[str, Any], pipeline_run_id: str) -> list[dict]:
    meta = run_results.get("metadata") or {}
    args = run_results.get("args") or {}
    nodes = {**(manifest.get("nodes") or {}), **(manifest.get("sources") or {})}
    rows = []
    for r in run_results.get("results") or []:
        uid = r["unique_id"]
        node = nodes.get(uid, {})
        resource_type = node.get("resource_type") or uid.split(".", 1)[0]
        config = node.get("config") or {}
        test_meta = node.get("test_metadata") or {}
        execute = _timing(r, "execute")
        compile_ = _timing(r, "compile")
        rows.append(
            {
                "invocation_id": meta.get("invocation_id"),
                "pipeline_run_id": pipeline_run_id,
                "command": args.get("which"),
                "target_name": args.get("target") or None,
                "dbt_version": meta.get("dbt_version"),
                "invocation_started_at": _ts(meta.get("invocation_started_at")),
                "generated_at": _ts(meta.get("generated_at")),
                "unique_id": uid,
                "resource_type": resource_type,
                "name": node.get("name") or uid.rsplit(".", 1)[-1],
                "layer": _layer(node, resource_type),
                "materialized": config.get("materialized"),
                "status": r.get("status"),
                "execution_time_s": r.get("execution_time"),
                "started_at": _ts(compile_.get("started_at") or execute.get("started_at")),
                "completed_at": _ts(execute.get("completed_at") or compile_.get("completed_at")),
                "rows_affected": (r.get("adapter_response") or {}).get("rows_affected"),
                "failures": r.get("failures"),
                "message": (r.get("message") or "")[:2000] or None,
                "test_name": test_meta.get("name") if resource_type == "test" else None,
                "tested_node": node.get("attached_node") if resource_type == "test" else None,
                "tested_column": node.get("column_name") if resource_type == "test" else None,
                "severity": config.get("severity") if resource_type == "test" else None,
            }
        )
    return rows


def artifacts_key(project_id: str, run_results: dict[str, Any]) -> str:
    meta = run_results["metadata"]
    day = (_ts(meta.get("generated_at")) or dt.datetime.now(dt.UTC)).strftime("%Y-%m-%d")
    return f"_ops/dbt_runs/project={project_id}/date={day}/{meta['invocation_id']}.parquet"


def publish_dbt_artifacts(storage: Storage, target_dir: Path, project_id: str, pipeline_run_id: str) -> int:
    """Write the latest dbt invocation's node results to storage. Returns 0 on success."""
    rr_path, mf_path = target_dir / "run_results.json", target_dir / "manifest.json"
    if not rr_path.exists():
        log.error("no dbt run_results.json", extra={"path": str(rr_path)})
        return 1
    run_results = json.loads(rr_path.read_text())
    manifest = json.loads(mf_path.read_text()) if mf_path.exists() else {}
    rows = node_rows(run_results, manifest, pipeline_run_id)
    if not rows:
        log.warning("dbt invocation has no results; nothing to publish")
        return 0
    table = pa.Table.from_pylist(rows, schema=NODE_SCHEMA)
    key = artifacts_key(project_id, run_results)
    uri = storage.write_bytes(key, to_parquet_bytes(table))
    by_status: dict[str, int] = {}
    for row in rows:
        by_status[row["status"]] = by_status.get(row["status"], 0) + 1
    log.info(
        "published dbt results",
        extra={"uri": uri, "nodes": len(rows), "by_status": by_status, "command": rows[0]["command"]},
    )
    return 0
