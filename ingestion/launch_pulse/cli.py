"""launch-pulse command-line entry point."""

from __future__ import annotations

import argparse
import sys

from launch_pulse import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="launch-pulse", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="Run Apify Actors and land raw data")
    ingest.add_argument("--mode", choices=["daily", "reobserve", "backfill", "fixture"], default="daily")
    ingest.add_argument("--sources", default="reddit,tiktok", help="Comma-separated: reddit,tiktok")
    ingest.add_argument("--dry-run", action="store_true", help="Print inputs + cost estimate; no Apify calls")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "ingest":
        print(f"ingest mode={args.mode} sources={args.sources} dry_run={args.dry_run}: not implemented yet")
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
