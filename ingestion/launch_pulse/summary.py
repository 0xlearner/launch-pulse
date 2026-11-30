"""Markdown summary of a pipeline run (for the GitHub Actions job summary or a terminal).

Reads the warehouse dbt just built plus the build's run_results.json, so it reports this run's Actor runs,
the dbt outcome, the row-count funnel and source freshness in one place.
"""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path


def _table(headers: list[str], rows: list[tuple]) -> str:
    def fmt(v: object) -> str:
        if v is None:
            return ""
        if isinstance(v, float | Decimal):
            return f"{float(v):g}"
        return f"{v:,}" if isinstance(v, int) else str(v)

    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def run_summary(duckdb_path: Path, target_dir: Path, pipeline_run_id: str) -> str:
    import duckdb

    out = [f"## launch-pulse run `{pipeline_run_id}`", ""]

    rr_path = target_dir / "run_results.json"
    if rr_path.exists():
        run_results = json.loads(rr_path.read_text())
        results = run_results.get("results") or []
        command = (run_results.get("args") or {}).get("which", "dbt")
        by_status = Counter(r.get("status") for r in results)
        out += [f"**dbt {command}:** " + ", ".join(f"{n} {s}" for s, n in sorted(by_status.items())), ""]
        bad = [r for r in results if r.get("status") in ("error", "fail", "warn")]
        if bad:
            out += [
                _table(
                    ["node", "status", "message"],
                    [(r["unique_id"], r["status"], (r.get("message") or "")[:120]) for r in bad[:20]],
                ),
                "",
            ]

    if not duckdb_path.exists():
        out.append("_No warehouse found: dbt did not run._")
        return "\n".join(out) + "\n"

    con = duckdb.connect(str(duckdb_path), read_only=True)
    con.execute("set TimeZone = 'UTC'")
    try:
        runs = con.execute(
            "select source, collection_mode, status, rows_reported, rows_in_raw, "
            "round(charged_cost_usd, 4), apify_run_id from ops.ops_ingestion_runs "
            "where pipeline_run_id = ? order by source, collection_mode",
            [pipeline_run_id],
        ).fetchall()
        out += ["### Actor runs", ""]
        out += [
            _table(["source", "mode", "status", "rows", "rows in raw", "charged USD", "Apify run"], runs)
            if runs
            else "_No Actor runs in this pipeline run._",
            "",
        ]

        funnel = con.execute(
            "select platform, content_type, "
            "max(row_count) filter (where layer = 'raw'), "
            "max(row_count) filter (where layer = 'staging'), "
            "max(row_count) filter (where layer = 'marts') "
            "from ops.ops_layer_row_counts group by all order by 1, 2"
        ).fetchall()
        out += ["### Rows by layer", "", _table(["platform", "type", "raw", "staging", "marts"], funnel), ""]

        fresh = con.execute(
            "select platform, content_type, strftime(last_ingested_at, '%Y-%m-%d %H:%M UTC'), "
            "round(hours_since_ingest, 1), freshness_status from ops.ops_source_freshness order by 1, 2"
        ).fetchall()
        out += [
            "### Freshness",
            "",
            _table(["platform", "type", "last landed", "hours ago", "status"], fresh),
            "",
        ]
    finally:
        con.close()
    return "\n".join(out)
