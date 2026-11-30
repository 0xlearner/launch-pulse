import dataclasses
import json

import pytest

from launch_pulse.fixtures import Anonymizer, build_fixtures
from launch_pulse.pipeline import ingest
from launch_pulse.storage import LocalStorage
from tests.conftest import FakeGateway

TIKTOK_VIDEO = {
    "dataType": "video",
    "id": "7713",
    "url": "https://www.tiktok.com/@real.handle/video/7713",
    "desc": "GTA 6 patch made it worse @friend.one #GTA6",
    "authorUniqueId": "real.handle",
    "authorNickname": "Real Name",
    "authorAvatar": "https://cdn/avatar.jpg",
    "playCount": 378,
    "videoPlayUrl": "https://v16m.tiktokcdn-us.com/signed",
    "mentions": ["@friend.one"],
    "hashtags": ["gta6"],
    "musicTitle": "original sound - real.handle",
}
REDDIT_COMMENT = {
    "dataType": "comment",
    "id": "c1",
    "author": "redditor42",
    "author_fullname": "t2_abc",
    "body": "ask u/redditor42 or /u/other_guy about 60fps",
    "score": 5,
    "created_utc": 1796027225.4,
    "permalink": "https://www.reddit.com/r/GTA6/comments/1y92skk/comment/c1/",
}


def test_scrub_removes_identity_media_and_mentions():
    a = Anonymizer("s3cret")
    v = a.scrub_item(TIKTOK_VIDEO)
    dumped = json.dumps(v)
    assert "real.handle" not in dumped and "Real Name" not in dumped and "friend.one" not in dumped
    assert v["authorUniqueId"] == a.pseudonym("real.handle")  # stable pseudonym → joins still work
    assert v["authorAvatar"].startswith("anon_") and v["videoPlayUrl"] is None
    assert v["url"] == "https://www.tiktok.com/@user/video/7713"
    assert v["playCount"] == 378 and v["hashtags"] == ["gta6"] and "#GTA6" in v["desc"]

    c = a.scrub_item(REDDIT_COMMENT)
    assert "redditor42" not in json.dumps(c) and "other_guy" not in json.dumps(c)
    assert c["score"] == 5 and c["created_utc"] == 1796027225.4


def test_salt_is_required():
    with pytest.raises(ValueError):
        Anonymizer("change-me-to-a-long-random-string")


def test_build_fixtures_round_trip(settings, tmp_path):
    s = dataclasses.replace(settings, pii_salt="s3cret")
    src = LocalStorage(s.local_data_dir)
    gw = FakeGateway(
        {"nextgensda/reddit-scraper": [REDDIT_COMMENT], "nextgensda/tiktok-scraper": [TIKTOK_VIDEO]}
    )
    assert ingest(s, "fixture", ["reddit", "tiktok"], gateway=gw, storage=src) == 0

    dest_root = tmp_path / "sample"
    counts = build_fixtures(s, src, LocalStorage(dest_root), "gta6")
    assert counts == {"reddit/comment": 1, "tiktok/video": 1}
    files = [p.read_bytes() for p in dest_root.rglob("*.parquet")]
    assert files and all(b"real.handle" not in f and b"redditor42" not in f for f in files)
    assert len(list(dest_root.glob("_manifests/**/*.json"))) == 2


def test_item_identity_removed_from_any_field():
    a = Anonymizer("s3cret")
    item = {"author": "GamerGuy99", "subreddit": "u_GamerGuy99", "title": "gamerguy99 here: GTA 6 review"}
    out = a.scrub_item(item)
    assert "gamerguy99" not in json.dumps(out).lower()
    assert out["subreddit"] == "u_user" and out["title"] == "user here: GTA 6 review"
