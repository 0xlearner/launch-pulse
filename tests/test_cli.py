from launch_pulse.cli import build_parser


def test_ingest_args_parse():
    args = build_parser().parse_args(["ingest", "--mode", "backfill", "--sources", "reddit", "--dry-run"])
    assert args.mode == "backfill"
    assert args.sources == "reddit"
    assert args.dry_run is True
