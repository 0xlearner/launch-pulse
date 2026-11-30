"""launch-pulse command-line entry point."""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import sys
from pathlib import Path

from launch_pulse import __version__
from launch_pulse.config import SOURCES, load_project
from launch_pulse.inputs import MODES, Window


def _window(value: str) -> tuple[dt.date, dt.date]:
    try:
        start, end = value.split(":")
        return dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected START:END as YYYY-MM-DD:YYYY-MM-DD") from exc


def _sources(value: str) -> list[str]:
    items = [v.strip() for v in value.split(",") if v.strip()]
    bad = [v for v in items if v not in SOURCES]
    if bad or not items:
        raise argparse.ArgumentTypeError(f"sources must be a comma list of {', '.join(SOURCES)}")
    return items


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="launch-pulse", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--env-file", type=Path, default=None, help="Path to a .env file")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="Run Apify Actors and land raw data")
    ingest.add_argument("--mode", choices=MODES, default="daily")
    ingest.add_argument("--sources", type=_sources, default=list(SOURCES), help="Comma list: reddit,tiktok")
    ingest.add_argument("--dry-run", action="store_true", help="Print inputs + cost estimate; no Apify calls")
    ingest.add_argument("--window", type=_window, help="Backfill window START:END (YYYY-MM-DD:YYYY-MM-DD)")
    ingest.add_argument("--query", action="append", default=[], help="Backfill search query (repeatable)")
    ingest.add_argument("--allow-empty", action="store_true", help="Don't fail when an Actor returns 0 rows")

    sub.add_parser("check-storage", help="Verify the configured storage end to end")

    bf = sub.add_parser("backfill", help="Run a planned, budget-guarded historical backfill")
    bf.add_argument("--plan", type=Path, default=Path("config/backfill/gta6.yml"))
    bf.add_argument("--dry-run", action="store_true", help="Show steps + worst-case cost; no Apify calls")
    bf.add_argument("--retry-partial", action="store_true", help="Re-run steps that ended partial")
    bf.add_argument(
        "--only",
        type=lambda v: [x.strip() for x in v.split(",") if x.strip()],
        default=None,
        help="Comma list of step ids",
    )

    ad = sub.add_parser("adopt-run", help="Land an existing Apify run as a backfill step (no new run)")
    ad.add_argument("--plan", type=Path, default=Path("config/backfill/gta6.yml"))
    ad.add_argument("--step", required=True, help="Plan step id")
    ad.add_argument("--run-id", required=True, help="Apify run id")
    ad.add_argument("--force", action="store_true", help="Adopt even if the run input differs from the plan")

    fx = sub.add_parser("make-fixtures", help="Anonymise the latest fixture runs into sample_data/")
    fx.add_argument(
        "--dest", type=Path, default=Path("sample_data"), help="Output dir (default: sample_data)"
    )

    pub = sub.add_parser("publish-dbt-artifacts", help="Write the last dbt build's node results to storage")
    pub.add_argument("--target-dir", type=Path, default=Path("transform/target"))

    ex = sub.add_parser("export-marts", help="Export mart + ops tables from DuckDB to Parquet in storage")
    ex.add_argument(
        "--duckdb", type=Path, default=None, help="Warehouse path (default: $LP_DUCKDB_PATH or dbt's)"
    )
    ex.add_argument("--dest", type=Path, default=None, help="Write to this local dir instead (flat layout)")
    ex.add_argument("--exclude", default="", help="Comma list of tables to skip")

    pm = sub.add_parser("pull-marts", help="Download the latest mart export from storage into a local dir")
    pm.add_argument("--dest", type=Path, default=Path("dashboard/snapshot"))

    rs = sub.add_parser("run-summary", help="Markdown summary of this pipeline run (Actor runs, dbt, rows)")
    rs.add_argument("--duckdb", type=Path, default=None, help="Warehouse path (default: dbt's)")
    rs.add_argument("--target-dir", type=Path, default=Path("transform/target"))
    rs.add_argument(
        "--output", type=Path, default=None, help="Append to this file (e.g. $GITHUB_STEP_SUMMARY)"
    )
    return parser


_LAYER = {"publish-dbt-artifacts": "transform", "export-marts": "export", "pull-marts": "export"}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    from launch_pulse.log import setup_logging
    from launch_pulse.pipeline import ingest, upload_log
    from launch_pulse.settings import Settings
    from launch_pulse.storage import from_settings

    settings = Settings.from_env(args.env_file)
    if args.command == "run-summary":
        import os

        from launch_pulse.settings import REPO_ROOT
        from launch_pulse.summary import run_summary

        db = args.duckdb or Path(os.getenv("LP_DUCKDB_PATH") or "transform/target/launch_pulse.duckdb")
        db = db if db.is_absolute() else REPO_ROOT / db
        target = args.target_dir if args.target_dir.is_absolute() else REPO_ROOT / args.target_dir
        text = run_summary(db, target, settings.pipeline_run_id)
        if args.output:
            with args.output.open("a") as fh:
                fh.write(text + "\n")
        else:
            print(text)
        return 0
    buffer = setup_logging(_LAYER.get(args.command, "ingestion"), settings.pipeline_run_id)
    log = logging.getLogger("launch_pulse.cli")

    if args.command == "ingest":
        if args.mode == "backfill" and not args.window:
            raise SystemExit("--mode backfill requires --window START:END")
        window = Window(args.window[0], args.window[1], tuple(args.query)) if args.window else None
        code = ingest(
            settings,
            args.mode,
            args.sources,
            dry_run=args.dry_run,
            window=window,
            allow_empty=args.allow_empty,
        )
        if not args.dry_run:
            try:
                project_id = load_project(settings.project_config).project_id
                upload_log(from_settings(settings), settings, project_id, buffer.lines)
            except Exception:
                log.exception("failed to upload run log")
                code = code or 1
        return code
    if args.command == "check-storage":
        from launch_pulse.healthcheck import check_storage

        return 0 if check_storage(settings, from_settings(settings)) else 1
    if args.command == "backfill":
        from launch_pulse.backfill import run_backfill
        from launch_pulse.settings import REPO_ROOT as ROOT

        plan = args.plan if args.plan.is_absolute() else ROOT / args.plan
        code = run_backfill(
            settings, plan, dry_run=args.dry_run, only=args.only, retry_partial=args.retry_partial
        )
        if not args.dry_run:
            project_id = load_project(settings.project_config).project_id
            upload_log(from_settings(settings), settings, project_id, buffer.lines)
        return code
    if args.command == "adopt-run":
        from launch_pulse.backfill import adopt_run
        from launch_pulse.settings import REPO_ROOT as ROOT

        plan = args.plan if args.plan.is_absolute() else ROOT / args.plan
        code = adopt_run(settings, plan, args.step, args.run_id, force=args.force)
        project_id = load_project(settings.project_config).project_id
        upload_log(from_settings(settings), settings, project_id, buffer.lines)
        return code
    if args.command in _LAYER:
        import os

        from launch_pulse.settings import REPO_ROOT

        def resolve(p: Path) -> Path:
            return p if p.is_absolute() else REPO_ROOT / p

        storage = from_settings(settings)
        project_id = load_project(settings.project_config).project_id
        if args.command == "publish-dbt-artifacts":
            from launch_pulse.dbt_artifacts import publish_dbt_artifacts

            code = publish_dbt_artifacts(
                storage, resolve(args.target_dir), project_id, settings.pipeline_run_id
            )
        elif args.command == "pull-marts":
            from launch_pulse.export import pull_marts

            return pull_marts(storage, resolve(args.dest), project_id)
        else:
            from launch_pulse.export import export_marts
            from launch_pulse.storage import LocalStorage

            db = args.duckdb or Path(os.getenv("LP_DUCKDB_PATH") or "transform/target/launch_pulse.duckdb")
            exclude = frozenset(x.strip() for x in args.exclude.split(",") if x.strip())
            if args.dest:  # a local snapshot (e.g. for the dashboard): flat layout, no run log upload
                local = LocalStorage(resolve(args.dest))
                return export_marts(
                    local, resolve(db), project_id, settings.pipeline_run_id, prefix="", exclude=exclude
                )
            code = export_marts(storage, resolve(db), project_id, settings.pipeline_run_id, exclude=exclude)
        upload_log(storage, settings, project_id, buffer.lines, layer=_LAYER[args.command])
        return code
    if args.command == "make-fixtures":
        from launch_pulse.fixtures import build_fixtures
        from launch_pulse.settings import REPO_ROOT
        from launch_pulse.storage import LocalStorage

        dest = args.dest if args.dest.is_absolute() else REPO_ROOT / args.dest
        project_id = load_project(settings.project_config).project_id
        build_fixtures(settings, from_settings(settings), LocalStorage(dest), project_id)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
