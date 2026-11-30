"""Build the committed `sample_data/` from the latest fixture-mode runs, with personal data removed.

`sample_data/` uses the exact raw layout, so CI and `make demo` run the real dbt project with no
accounts. What gets scrubbed inside each item's `_raw` JSON:
- identity fields (author, nickname, uniqueId, secUid, avatar, signature, profile URL…) → salted hash
- signed/expiring CDN media URLs (play/download/cover/thumbnail/preview) → null
- @handles inside TikTok URLs and in free text (`@name`, `u/name`) → placeholders
The salt is PII_SALT, a secret, so public hashes can't be reversed by hashing known usernames.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import defaultdict
from typing import Any

import pyarrow as pa

from launch_pulse.duck import connect
from launch_pulse.manifest import manifest_key
from launch_pulse.raw import RAW_SCHEMA, to_parquet_bytes
from launch_pulse.settings import Settings
from launch_pulse.storage import Storage

log = logging.getLogger("launch_pulse.fixtures")

_IDENTITY_KEY = re.compile(r"author|nickname|uniqueid|secuid|avatar|signature|profileurl", re.I)
_MEDIA_KEY = re.compile(r"playurl|downloadurl|cover|thumbnail|^preview$|^media$|^gallery$", re.I)
# Boilerplate that embeds the creator name and carries no analytic value.
_DROP_KEYS = {"shareTitle"}
_TEXT_KEYS = {"title", "body", "selftext", "desc", "text", "post_title", "shareTitle", "musicTitle"}
_TIKTOK_HANDLE_URL = re.compile(r"(tiktok\.com/)@[\w.\-]+")
_AT_MENTION = re.compile(r"(?<![\w/])@[\w.]{2,}")
_REDDIT_USER = re.compile(r"(?<![\w])/?u/[\w-]{3,}", re.I)
# TikTok names a creator's own audio "original sound - <handle>" (also "som original - …" etc.).
_ORIGINAL_SOUND = re.compile(
    r"^(.*\b(?:original sound|son original|sonido original|som original)\s*-\s*).+$", re.I
)


class Anonymizer:
    def __init__(self, salt: str):
        if not salt or salt.startswith("change-me"):
            raise ValueError("PII_SALT must be set to a private random value before building fixtures")
        self.salt = salt

    def pseudonym(self, value: str) -> str:
        return "anon_" + hashlib.sha256(f"{self.salt}:{value}".encode()).hexdigest()[:12]

    def _text(self, value: str) -> str:
        value = _ORIGINAL_SOUND.sub(r"\1user", value)
        value = _TIKTOK_HANDLE_URL.sub(r"\1@user", value)
        value = _AT_MENTION.sub("@user", value)
        return _REDDIT_USER.sub("u/user", value)

    def scrub_item(self, item: dict[str, Any]) -> dict[str, Any]:
        """Scrub one Actor item. Its own identity values are also removed from every other text field."""
        idents = sorted(
            {
                str(v)
                for k, v in item.items()
                if _IDENTITY_KEY.search(k) and isinstance(v, str) and len(v) >= 4
            },
            key=len,
            reverse=True,
        )
        out = self.scrub(item)
        if not idents:
            return out
        # whole words only: a short nickname must not wipe ordinary words from the text
        alternatives = "|".join(re.escape(i) for i in idents)
        pattern = re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)", re.I)

        def strip(obj: Any, key: str = "") -> Any:
            if isinstance(obj, dict):
                return {k: strip(v, k) for k, v in obj.items()}
            if isinstance(obj, list):
                return [strip(v, key) for v in obj]
            if isinstance(obj, str) and not _IDENTITY_KEY.search(key):
                return pattern.sub("user", obj)
            return obj

        return strip(out)

    def scrub(self, obj: Any, key: str = "") -> Any:
        if isinstance(obj, dict):
            return {k: self.scrub(v, k) for k, v in obj.items()}
        if isinstance(obj, list):
            if key == "mentions":
                return ["@user" for _ in obj]
            return [self.scrub(v, key) for v in obj]
        if obj is None or isinstance(obj, bool | int | float):
            return obj
        value = str(obj)
        if _IDENTITY_KEY.search(key):
            return self.pseudonym(value)
        if key in _DROP_KEYS:
            return None
        if key == "subreddit" and value.lower().startswith("u_"):
            return "u_user"  # a user's profile pseudo-subreddit
        if _MEDIA_KEY.search(key):
            return None
        if key in _TEXT_KEYS or "url" in key.lower() or key == "permalink":
            return self._text(value)
        return value


def _latest_fixture_rows(s: Settings, src: Storage, project_id: str) -> list[dict[str, Any]]:
    glob = src.uri(f"raw/project={project_id}/source=*/entity=*/*/*/*.parquet")
    sql = """
        with r as (
            select * from read_parquet(?, hive_partitioning = true, union_by_name = true)
            where _collection_mode = 'fixture'
        ), latest as (
            select _source, arg_max(_apify_run_id, _ingested_at) as run_id from r group by _source
        )
        select r.* exclude (project, source, entity, ingest_date, run_id), r.entity, r.ingest_date
        from r join latest l on r._source = l._source and r._apify_run_id = l.run_id
    """
    with connect(s) as con:
        cur = con.execute(sql, [glob])
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]


def build_fixtures(s: Settings, src: Storage, dest: Storage, project_id: str) -> dict[str, int]:
    anon = Anonymizer(s.pii_salt or "")
    rows = _latest_fixture_rows(s, src, project_id)
    if not rows:
        raise RuntimeError("no fixture-mode raw data found; run `launch-pulse ingest --mode fixture` first")

    groups: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        r["_raw"] = json.dumps(anon.scrub_item(json.loads(r["_raw"])), ensure_ascii=False)
        groups[(r["_source"], r.pop("entity"), str(r.pop("ingest_date")), r["_apify_run_id"])].append(r)

    counts: dict[str, int] = {}
    manifests: set[tuple[str, str, str]] = set()
    for (source, entity, day, run_id), items in sorted(groups.items()):
        table = pa.Table.from_pylist(items, schema=RAW_SCHEMA)
        key = (
            f"raw/project={project_id}/source={source}/entity={entity}/"
            f"ingest_date={day}/run_id={run_id}/part-0.parquet"
        )
        dest.write_bytes(key, to_parquet_bytes(table))
        counts[f"{source}/{entity}"] = len(items)
        manifests.add((items[0]["_pipeline_run_id"], source, run_id))

    for pipeline_run_id, source, run_id in sorted(manifests):
        key = manifest_key(project_id, pipeline_run_id, source, "fixture", run_id)
        dest.write_bytes(key, src.read_bytes(key), "application/json")

    log.info("fixtures written", extra={"counts": counts, "dest": dest.uri("")})
    return counts
