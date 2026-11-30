"""Export the built marts (and ops tables) from the DuckDB warehouse to Parquet in storage.

    marts/project={project}/{schema}/{table}.parquet      one file per table, overwritten each build
    marts/project={project}/_export.json                  what was exported, when, by which pipeline run

The warehouse is rebuilt from raw on every run, so these files are the published, shareable result:
the dashboard and anyone without dbt can read them.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import tempfile
from pathlib import Path

from launch_pulse.storage import Storage

log = logging.getLogger(__name__)

EXPORT_SCHEMAS = ("marts", "ops")


def export_marts(
    storage: Storage, duckdb_path: Path, project_id: str, pipeline_run_id: str, schemas=EXPORT_SCHEMAS
) -> int:
    import duckdb

    if not duckdb_path.exists():
        log.error("warehouse not found; run dbt first", extra={"path": str(duckdb_path)})
        return 1
    con = duckdb.connect(str(duckdb_path), read_only=True)
    try:
        tables = con.execute(
            "select table_schema, table_name from information_schema.tables "
            "where table_type = 'BASE TABLE' and table_schema in (select unnest(?)) "
            "order by 1, 2",
            [list(schemas)],
        ).fetchall()
        if not tables:
            log.error("no tables to export", extra={"schemas": list(schemas)})
            return 1
        exported = []
        with tempfile.TemporaryDirectory() as tmp:
            for schema, table in tables:
                path = Path(tmp) / f"{schema}.{table}.parquet"
                con.execute(
                    f'copy (select * from "{schema}"."{table}") to \'{path}\' '
                    "(format parquet, compression zstd)"
                )
                rows = con.execute(f'select count(*) from "{schema}"."{table}"').fetchone()[0]
                key = f"marts/project={project_id}/{schema}/{table}.parquet"
                uri = storage.write_bytes(key, path.read_bytes())
                exported.append({"schema": schema, "table": table, "rows": rows, "key": key})
                log.info("exported table", extra={"table": f"{schema}.{table}", "rows": rows, "uri": uri})
    finally:
        con.close()
    summary = {
        "project_id": project_id,
        "pipeline_run_id": pipeline_run_id,
        "exported_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "tables": exported,
    }
    storage.write_bytes(
        f"marts/project={project_id}/_export.json",
        (json.dumps(summary, indent=2) + "\n").encode(),
        "application/json",
    )
    log.info("export complete", extra={"tables": len(exported)})
    return 0
