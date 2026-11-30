"""dbt artifact publishing and mart export (local storage, no network)."""

from __future__ import annotations

import json

import duckdb
import pyarrow.parquet as pq

from launch_pulse.dbt_artifacts import node_rows, publish_dbt_artifacts
from launch_pulse.export import export_marts
from launch_pulse.storage import LocalStorage

T1 = "2026-11-30T10:00:01Z"
RUN_RESULTS = {
    "metadata": {
        "invocation_id": "inv-1",
        "dbt_version": "1.12.7",
        "generated_at": "2026-11-30T10:00:05Z",
        "invocation_started_at": "2026-11-30T10:00:00Z",
    },
    "args": {"which": "build", "target": "local"},
    "results": [
        {
            "unique_id": "model.launch_pulse.fct_content",
            "status": "success",
            "execution_time": 1.5,
            "timing": [
                {"name": "compile", "started_at": T1, "completed_at": T1},
                {"name": "execute", "started_at": T1, "completed_at": "2026-11-30T10:00:02Z"},
            ],
            "adapter_response": {"_message": "OK"},
            "message": "OK",
            "failures": None,
        },
        {
            "unique_id": "test.launch_pulse.not_null_fct_content_apify_run_id.abc",
            "status": "fail",
            "execution_time": 0.1,
            "timing": [],
            "message": "Got 3 results",
            "failures": 3,
        },
    ],
}

MANIFEST = {
    "nodes": {
        "model.launch_pulse.fct_content": {
            "resource_type": "model",
            "name": "fct_content",
            "original_file_path": "models/marts/core/fct_content.sql",
            "config": {"materialized": "table"},
        },
        "test.launch_pulse.not_null_fct_content_apify_run_id.abc": {
            "resource_type": "test",
            "name": "not_null_fct_content_apify_run_id",
            "original_file_path": "models/marts/_marts__models.yml",
            "config": {"materialized": "test", "severity": "ERROR"},
            "test_metadata": {"name": "not_null"},
            "attached_node": "model.launch_pulse.fct_content",
            "column_name": "apify_run_id",
        },
    }
}


def test_node_rows_join_results_with_manifest():
    model, test = node_rows(RUN_RESULTS, MANIFEST, "run-1")
    assert model["layer"] == "marts" and model["materialized"] == "table" and model["command"] == "build"
    assert model["pipeline_run_id"] == "run-1" and model["execution_time_s"] == 1.5
    assert test["resource_type"] == "test" and test["test_name"] == "not_null"
    assert test["tested_node"] == "model.launch_pulse.fct_content" and test["tested_column"] == "apify_run_id"
    assert test["failures"] == 3 and test["status"] == "fail" and test["started_at"] is None


def test_publish_writes_one_parquet_per_invocation(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "run_results.json").write_text(json.dumps(RUN_RESULTS))
    (target / "manifest.json").write_text(json.dumps(MANIFEST))
    storage = LocalStorage(tmp_path / "store")
    assert publish_dbt_artifacts(storage, target, "gta6", "run-1") == 0
    path = tmp_path / "store/_ops/dbt_runs/project=gta6/date=2026-11-30/inv-1.parquet"
    assert pq.read_table(path).num_rows == 2


def test_publish_without_results_fails(tmp_path):
    assert publish_dbt_artifacts(LocalStorage(tmp_path), tmp_path, "gta6", "run-1") == 1


def test_export_marts_copies_tables_and_writes_summary(tmp_path):
    db = tmp_path / "wh.duckdb"
    con = duckdb.connect(str(db))
    con.execute("create schema marts; create schema staging")
    con.execute("create table marts.fct_x as select range as id from range(5)")
    con.execute("create view marts.v_x as select 1")  # views are not exported
    con.execute("create table staging.s as select 1")  # other schemas are not exported
    con.close()
    storage = LocalStorage(tmp_path / "store")
    assert export_marts(storage, db, "gta6", "run-1") == 0
    out = tmp_path / "store/marts/project=gta6"
    assert pq.read_table(out / "marts/fct_x.parquet").num_rows == 5
    summary = json.loads((out / "_export.json").read_text())
    assert [t["table"] for t in summary["tables"]] == ["fct_x"] and summary["pipeline_run_id"] == "run-1"


def test_export_without_warehouse_fails(tmp_path):
    assert export_marts(LocalStorage(tmp_path), tmp_path / "missing.duckdb", "gta6", "run-1") == 1


def test_run_summary_reports_runs_rows_and_freshness(tmp_path):
    from launch_pulse.summary import run_summary

    db = tmp_path / "wh.duckdb"
    con = duckdb.connect(str(db))
    con.execute("create schema ops")
    con.execute(
        "create table ops.ops_ingestion_runs as select 'run-1' as pipeline_run_id, 'reddit' as source, "
        "'daily' as collection_mode, 'succeeded' as status, 10 as rows_reported, 10 as rows_in_raw, "
        "0.01 as charged_cost_usd, 'abc' as apify_run_id"
    )
    con.execute(
        "create table ops.ops_layer_row_counts as select * from (values "
        "('raw', 'reddit', 'post', 12), ('staging', 'reddit', 'post', 10), ('marts', 'reddit', 'post', 8)) "
        "as t(layer, platform, content_type, row_count)"
    )
    con.execute(
        "create table ops.ops_source_freshness as select 'reddit' as platform, 'post' as content_type, "
        "timestamptz '2026-11-30 06:00:00+00' as last_ingested_at, 2.0 as hours_since_ingest, "
        "'pass' as freshness_status"
    )
    con.close()
    (tmp_path / "run_results.json").write_text(json.dumps(RUN_RESULTS))
    text = run_summary(db, tmp_path, "run-1")
    assert "**dbt build:** 1 fail, 1 success" in text
    assert "| reddit | daily | succeeded | 10 | 10 | 0.01 | abc |" in text
    assert "| reddit | post | 12 | 10 | 8 |" in text
    assert "2026-11-30 06:00 UTC" in text


def test_export_snapshot_layout_and_pull_skip_private_tables(tmp_path):
    from launch_pulse.export import pull_marts

    db = tmp_path / "wh.duckdb"
    con = duckdb.connect(str(db))
    con.execute("create schema marts")
    con.execute("create table marts.fct_content as select 'text' as text")
    con.execute("create table marts.fct_x as select 1 as id")
    con.close()

    snap = LocalStorage(tmp_path / "snap")
    assert export_marts(snap, db, "gta6", "run-1", prefix="", exclude=frozenset({"fct_content"})) == 0
    assert (tmp_path / "snap/marts/fct_x.parquet").exists()
    assert not (tmp_path / "snap/marts/fct_content.parquet").exists()

    remote = LocalStorage(tmp_path / "remote")  # stands in for R2: full export incl. private tables
    assert export_marts(remote, db, "gta6", "run-1") == 0
    assert pull_marts(remote, tmp_path / "pulled", "gta6") == 0
    assert (tmp_path / "pulled/marts/fct_x.parquet").exists()
    assert not (tmp_path / "pulled/marts/fct_content.parquet").exists()
    summary = json.loads((tmp_path / "pulled/_export.json").read_text())
    assert [t["table"] for t in summary["tables"]] == ["fct_x"]


def test_pull_without_export_fails(tmp_path):
    from launch_pulse.export import pull_marts

    assert pull_marts(LocalStorage(tmp_path), tmp_path / "out", "gta6") == 1
