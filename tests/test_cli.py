import datetime as dt

import pytest

from launch_pulse.cli import build_parser


def test_ingest_args_parse():
    args = build_parser().parse_args(
        [
            "ingest",
            "--mode",
            "backfill",
            "--sources",
            "reddit",
            "--dry-run",
            "--window",
            "2025-05-01:2025-05-20",
            "--query",
            "gta 6 trailer 2",
        ]
    )
    assert args.mode == "backfill"
    assert args.sources == ["reddit"]
    assert args.dry_run is True
    assert args.window == (dt.date(2025, 5, 1), dt.date(2025, 5, 20))
    assert args.query == ["gta 6 trailer 2"]


@pytest.mark.parametrize("bad", [["--sources", "twitter"], ["--window", "2025-05-01"], ["--mode", "nope"]])
def test_ingest_rejects_bad_args(bad):
    with pytest.raises(SystemExit):
        build_parser().parse_args(["ingest", *bad])
