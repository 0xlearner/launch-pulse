"""DuckDB connection that can read the raw layer from either storage backend."""

from __future__ import annotations

import duckdb

from launch_pulse.settings import Settings


def _q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def connect(s: Settings, database: str = ":memory:") -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(database)
    if s.storage_backend == "r2":
        con.execute("INSTALL httpfs; LOAD httpfs;")
        con.execute(
            "CREATE OR REPLACE SECRET r2_raw (TYPE r2, "
            f"KEY_ID {_q(s.r2_access_key_id or '')}, SECRET {_q(s.r2_secret_access_key or '')}, "
            f"ACCOUNT_ID {_q(s.r2_account_id or '')})"
        )
    return con
