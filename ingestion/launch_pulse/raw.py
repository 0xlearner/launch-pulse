"""Turn Actor dataset items into raw-layer Parquet files.

The raw schema is deliberately narrow and stable. A few routing columns, the lineage columns, and the
full item as JSON in `_raw`. Field parsing happens in dbt staging, so an Actor adding or renaming
fields never breaks ingestion and no field is ever lost.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

RAW_SCHEMA = pa.schema(
    [
        ("data_type", pa.string()),
        ("native_id", pa.string()),
        ("_raw", pa.string()),
        ("_project_id", pa.string()),
        ("_source", pa.string()),
        ("_collection_mode", pa.string()),
        ("_apify_actor", pa.string()),
        ("_apify_run_id", pa.string()),
        ("_pipeline_run_id", pa.string()),
        ("_input_hash", pa.string()),
        ("_ingested_at", pa.timestamp("us", tz="UTC")),
    ]
)

_ID_KEYS = ("id", "videoId", "cid", "commentId", "name", "permalink", "url")


def input_hash(run_input: dict[str, Any]) -> str:
    canonical = json.dumps(run_input, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def _entity(item: dict[str, Any]) -> str:
    value = str(item.get("dataType") or "unknown").lower()
    return re.sub(r"[^a-z0-9_]+", "_", value).strip("_") or "unknown"


def _native_id(item: dict[str, Any]) -> str | None:
    for key in _ID_KEYS:
        if item.get(key) not in (None, ""):
            return str(item[key])
    return None


@dataclass(frozen=True)
class RunContext:
    project_id: str
    source: str
    mode: str
    actor_id: str
    apify_run_id: str
    pipeline_run_id: str
    input_hash: str
    ingested_at: dt.datetime


def group_by_entity(items: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        groups[_entity(item)].append(item)
    return dict(groups)


def to_table(items: list[dict[str, Any]], ctx: RunContext) -> pa.Table:
    n = len(items)
    cols = {
        "data_type": [str(i.get("dataType")) if i.get("dataType") is not None else None for i in items],
        "native_id": [_native_id(i) for i in items],
        "_raw": [json.dumps(i, ensure_ascii=False, default=str) for i in items],
        "_project_id": [ctx.project_id] * n,
        "_source": [ctx.source] * n,
        "_collection_mode": [ctx.mode] * n,
        "_apify_actor": [ctx.actor_id] * n,
        "_apify_run_id": [ctx.apify_run_id] * n,
        "_pipeline_run_id": [ctx.pipeline_run_id] * n,
        "_input_hash": [ctx.input_hash] * n,
        "_ingested_at": [ctx.ingested_at] * n,
    }
    return pa.Table.from_pydict(cols, schema=RAW_SCHEMA)


def to_parquet_bytes(table: pa.Table) -> bytes:
    buf = io.BytesIO()
    pq.write_table(table, buf, compression="zstd")
    return buf.getvalue()


def raw_key(ctx: RunContext, entity: str) -> str:
    return (
        f"raw/project={ctx.project_id}/source={ctx.source}/entity={entity}/"
        f"ingest_date={ctx.ingested_at:%Y-%m-%d}/run_id={ctx.apify_run_id}/part-0.parquet"
    )
