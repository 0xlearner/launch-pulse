import dataclasses
import json

import duckdb

from launch_pulse.pipeline import ingest, select_reobserve_urls
from launch_pulse.storage import LocalStorage
from tests.conftest import FakeGateway

REDDIT_ITEMS = [
    {"dataType": "post", "id": "p1", "title": "GTA 6 is out", "score": 10, "author": "alice"},
    {"dataType": "comment", "id": "c1", "body": "finally", "score": 3, "author": "bob"},
    {"dataType": "comment", "id": "c2", "body": "60fps when", "score": 1, "author": "carol"},
]
TIKTOK_ITEMS = [
    {"dataType": "video", "id": "v1", "url": "https://www.tiktok.com/@a/video/1", "playCount": 500},
    {"dataType": "video", "id": "v2", "url": "https://www.tiktok.com/@b/video/2", "playCount": 9000},
]


def _gateway():
    return FakeGateway({"nextgensda/reddit-scraper": REDDIT_ITEMS, "nextgensda/tiktok-scraper": TIKTOK_ITEMS})


def test_ingest_writes_raw_partitions_and_manifests(settings):
    gw = _gateway()
    storage = LocalStorage(settings.local_data_dir)
    assert ingest(settings, "daily", ["reddit", "tiktok"], gateway=gw, storage=storage) == 0

    # every Actor run is hard-capped
    assert all(cap == settings.max_run_cost_usd for _, _, cap in gw.calls)

    root = settings.local_data_dir
    posts = list(root.glob("raw/project=gta6/source=reddit/entity=post/*/run_id=run1/part-0.parquet"))
    comments = list(root.glob("raw/project=gta6/source=reddit/entity=comment/*/*/part-0.parquet"))
    assert len(posts) == 1 and len(comments) == 1

    rows = duckdb.sql(
        f"select native_id, _apify_run_id, _pipeline_run_id, json_extract_string(_raw, '$.body') body "
        f"from read_parquet('{comments[0]}') order by native_id"
    ).fetchall()
    assert rows == [("c1", "run1", "test-run", "finally"), ("c2", "run1", "test-run", "60fps when")]

    manifests = sorted((root / "_manifests/project=gta6/pipeline_run_id=test-run").glob("*.json"))
    assert [m.name for m in manifests] == ["reddit-daily-run1.json", "tiktok-daily-run2.json"]
    m = json.loads(manifests[0].read_text())
    assert m["status"] == "succeeded" and m["rows_by_entity"] == {"comment": 2, "post": 1}
    assert m["platform_usage_usd"] == 0.01 and m["estimated_cost_usd"] > 0
    assert m["charged_cost_usd"] == 2 * 0.001  # FakeGateway charges 2 post events


def test_failed_run_writes_failed_manifest_and_nonzero_exit(settings):
    gw = FakeGateway({}, status="FAILED")
    storage = LocalStorage(settings.local_data_dir)
    assert ingest(settings, "daily", ["reddit"], gateway=gw, storage=storage) == 1
    m = json.loads(next(settings.local_data_dir.glob("_manifests/**/*.json")).read_text())
    assert m["status"] == "failed" and "FAILED" in m["error"]
    assert not list(settings.local_data_dir.glob("raw/**/*.parquet"))


def test_empty_run_fails_unless_allowed(settings):
    storage = LocalStorage(settings.local_data_dir)
    assert ingest(settings, "daily", ["reddit"], gateway=FakeGateway({}), storage=storage) == 1
    allowed = ingest(
        settings, "daily", ["reddit"], gateway=FakeGateway({}), storage=storage, allow_empty=True
    )
    assert allowed == 0


def test_over_budget_source_is_aborted_before_any_call(settings):
    s = dataclasses.replace(settings, max_run_cost_usd=0.001)
    gw = _gateway()
    assert ingest(s, "daily", ["reddit", "tiktok"], gateway=gw, storage=LocalStorage(s.local_data_dir)) == 1
    assert gw.calls == []


def test_dry_run_makes_no_calls(settings, capsys):
    gw = _gateway()
    assert (
        ingest(
            settings,
            "daily",
            ["reddit", "tiktok"],
            dry_run=True,
            gateway=gw,
            storage=LocalStorage(settings.local_data_dir),
        )
        == 0
    )
    assert gw.calls == []
    assert '"estimated_usd"' in capsys.readouterr().out


def test_reobserve_picks_top_videos_by_plays(settings):
    storage = LocalStorage(settings.local_data_dir)
    ingest(settings, "daily", ["tiktok"], gateway=_gateway(), storage=storage)
    urls = select_reobserve_urls(settings, storage, "gta6", limit=1)
    assert urls == ["https://www.tiktok.com/@b/video/2"]


def test_reobserve_with_no_data_is_skipped(settings):
    gw = _gateway()
    assert (
        ingest(
            settings,
            "reobserve",
            ["reddit", "tiktok"],
            gateway=gw,
            storage=LocalStorage(settings.local_data_dir),
        )
        == 0
    )
    assert gw.calls == []


def test_token_env_wins_and_ci_never_uses_cli(settings, monkeypatch):
    from launch_pulse.pipeline import resolve_apify_token

    assert resolve_apify_token(dataclasses.replace(settings, apify_token="tok")) == "tok"
    monkeypatch.setenv("CI", "true")
    assert resolve_apify_token(settings) is None


def test_check_storage_local(settings):
    from launch_pulse.healthcheck import check_storage

    storage = LocalStorage(settings.local_data_dir)
    assert check_storage(settings, storage) is True
    assert not list(settings.local_data_dir.glob("_healthcheck/*.parquet"))


def test_charged_cost_maps_start_event_and_flags_unknown_events():
    from launch_pulse.manifest import charged_cost

    prices = {"start": 0.001, "video": 0.00018, "comment": 0.00006}
    assert charged_cost({"apify-actor-start": 1, "video": 30, "comment": 30, "sound": 0}, prices) == 0.0082
    assert charged_cost({"mystery": 1}, prices) is None


def test_failed_run_with_rows_is_kept_as_partial(settings):
    gw = FakeGateway({"nextgensda/reddit-scraper": REDDIT_ITEMS}, status="FAILED")
    storage = LocalStorage(settings.local_data_dir)
    assert ingest(settings, "daily", ["reddit"], gateway=gw, storage=storage) == 0
    m = json.loads(next(settings.local_data_dir.glob("_manifests/**/*.json")).read_text())
    assert m["status"] == "partial" and m["rows_total"] == 3
    assert list(settings.local_data_dir.glob("raw/**/*.parquet"))


def test_gateway_refreshes_token_on_401(monkeypatch):
    from apify_client.errors import UnauthorizedError

    from launch_pulse import runner

    class Expired(UnauthorizedError):  # the real error needs an HTTP response to construct
        def __new__(cls):
            return Exception.__new__(cls)

        def __init__(self):
            Exception.__init__(self, "401")

    tokens = iter(["old", "new"])
    made = []

    class FakeClient:
        def __init__(self, token):
            self.token = token
            made.append(token)

    import apify_client

    monkeypatch.setattr(apify_client, "ApifyClient", FakeClient)
    gw = runner.ApifyGateway(lambda: next(tokens))

    def op(client):
        if client.token == "old":
            raise Expired()
        return "ok"

    assert gw._auth(op) == "ok" and made == ["old", "new"]


def test_settle_charges_waits_for_counts_to_cover_rows(monkeypatch):
    from launch_pulse import pipeline

    monkeypatch.setattr(pipeline, "CHARGE_SETTLE_SECONDS", 0)
    seen = iter([{"post": 0}, {"post": 1}, {"post": 2, "comment": 1}])

    class G:
        def refresh(self, r):
            return dataclasses.replace(r, charged_event_counts=next(seen))

    run = FakeGateway({}).call(type("S", (), {"actor_id": "a"})(), {}, 1.0)
    items = [{"dataType": "post"}, {"dataType": "post"}, {"dataType": "comment"}]
    assert pipeline.settle_charges(G(), run, items).charged_event_counts == {"post": 2, "comment": 1}
