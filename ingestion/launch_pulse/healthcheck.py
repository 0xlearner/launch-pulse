"""`launch-pulse check-storage`: prove the configured storage works end to end before spending money.

Write a tiny Parquet file → read it back over the storage API → read it with DuckDB (the path dbt uses)
→ delete it.
"""

from __future__ import annotations

import logging

import pyarrow as pa

from launch_pulse.duck import connect
from launch_pulse.raw import to_parquet_bytes
from launch_pulse.settings import Settings
from launch_pulse.storage import Storage

log = logging.getLogger("launch_pulse.healthcheck")


def check_storage(s: Settings, storage: Storage) -> bool:
    key = f"_healthcheck/{s.pipeline_run_id}.parquet"
    data = to_parquet_bytes(pa.table({"ok": [1], "pipeline_run_id": [s.pipeline_run_id]}))
    step = "write"
    try:
        storage.write_bytes(key, data)
        step = "read"
        if storage.read_bytes(key) != data:
            raise RuntimeError("read-back bytes differ from what was written")
        step = "duckdb"
        with connect(s) as con:
            (n,) = con.execute("select count(*) from read_parquet(?)", [storage.uri(key)]).fetchone()
        if n != 1:
            raise RuntimeError(f"duckdb read {n} rows, expected 1")
        step = "delete"
        storage.delete(key)
    except Exception:
        log.exception("storage check failed", extra={"step": step, "storage": storage.backend, "key": key})
        return False
    log.info("storage check passed", extra={"storage": storage.backend, "uri": storage.uri(key)})
    return True
