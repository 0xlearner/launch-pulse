"""Build Actor inputs from project config + budget + collection mode.

Every input field we rely on is set explicitly. The Actors' console prefills (e.g. a default
`startUrls` or `searches` value) must never leak into a run.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from typing import Any, Literal

from launch_pulse.config import BudgetProfile, ProjectConfig

Mode = Literal["daily", "reobserve", "backfill", "fixture"]
MODES: tuple[Mode, ...] = ("daily", "reobserve", "backfill", "fixture")


@dataclass(frozen=True)
class Window:
    """Inclusive date window for backfill runs."""

    start: dt.date
    end: dt.date
    queries: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError(f"window end {self.end} is before start {self.start}")


def _per_source(total: int, n_sources: int) -> int:
    return max(1, math.ceil(total / max(1, n_sources)))


# --- Reddit --------------------------------------------------------------------------------------
_REDDIT_BASE: dict[str, Any] = {
    "startUrls": [],
    "users": [],
    "searchFor": ["posts"],
    "includeExplore": False,
    "userProfile": False,
    "includeSubredditInfo": False,
    "includeRules": False,
    "commentSort": "top",
    "proxyConfiguration": {"useApifyProxy": True},
}


def reddit_input(
    project: ProjectConfig, budget: BudgetProfile, mode: Mode, window: Window | None = None
) -> dict[str, Any]:
    b = budget.reddit
    searches = list(project.reddit.searches)
    subreddits = list(project.reddit.subreddits)
    inp: dict[str, Any] = dict(_REDDIT_BASE)

    if mode in ("daily", "fixture"):
        inp |= {
            "sort": "new",
            "searchSort": "new",
            "timeframe": "week",
            "postedAfter": project.reddit.daily_lookback,
            "onlyNew": mode == "daily",
            "monitorName": f"{project.project_id}-daily",
        }
    elif mode == "backfill":
        if window is None:
            raise ValueError("backfill mode needs a Window")
        searches = list(window.queries) or searches
        inp |= {
            "sort": "top",
            "searchSort": "relevance",
            "timeframe": "all",
            "postedAfter": window.start.isoformat(),
            # windows are inclusive; the day after `end` makes that explicit whatever the Actor's boundary
            "postedBefore": (window.end + dt.timedelta(days=1)).isoformat(),
            "onlyNew": False,
        }
    else:
        raise ValueError(f"reddit does not support mode {mode!r}")

    n_sources = len(searches) + len(subreddits)
    if n_sources == 0:
        raise ValueError("reddit config has no searches or subreddits")
    inp |= {
        "searches": searches,
        "subreddits": subreddits,
        "includeComments": b.comments > 0 and b.comments_per_post > 0,
        "maxCommentsPerPost": b.comments_per_post,
        "maxItemsPerSource": _per_source(b.posts, n_sources),
        "maxItems": b.posts + b.comments,
    }
    return inp


# --- TikTok --------------------------------------------------------------------------------------
_TIKTOK_BASE: dict[str, Any] = {
    "videos": [],
    "profiles": [],
    "searches": [],
    "hashtags": [],
    "sounds": [],
    "locations": [],
    "userSearches": [],
    "followersOf": [],
    "followingOf": [],
    "feedItems": 0,
    "maxVideosPerProfile": 0,
    "includeReplies": False,
    "maxRepliesPerComment": 0,
    "includeProducts": False,
    "outputFormat": "native",
    "proxyConfiguration": {"useApifyProxy": True},
}


def tiktok_input(
    project: ProjectConfig,
    budget: BudgetProfile,
    mode: Mode,
    *,
    window: Window | None = None,
    video_urls: list[str] | None = None,
) -> dict[str, Any]:
    b = budget.tiktok
    inp: dict[str, Any] = dict(_TIKTOK_BASE) | {"region": project.region}

    if mode == "reobserve":
        urls = list(dict.fromkeys(video_urls or []))
        if not urls:
            raise ValueError("reobserve mode needs at least one video URL")
        return inp | {
            "videos": urls,
            "includeComments": False,
            "maxCommentsPerVideo": 0,
            "maxItems": len(urls),
        }

    searches = list(project.tiktok.searches)
    hashtags = list(project.tiktok.hashtags)
    if mode in ("daily", "fixture"):
        inp |= {"sortBy": "latest", "postedWithinDays": project.tiktok.daily_posted_within_days}
    elif mode == "backfill":
        # TikTok can't filter by absolute dates: take the most-liked videos of the last 180 days and
        # bin them by createdAt in dbt. Hashtag feeds are skipped (no date filter).
        if window is not None and window.queries:
            searches = list(window.queries)
        hashtags = []
        inp |= {"sortBy": "likes", "postedWithinDays": 180}
    else:
        raise ValueError(f"tiktok does not support mode {mode!r}")

    n_sources = len(searches) + len(hashtags)
    if n_sources == 0:
        raise ValueError("tiktok config has no searches or hashtags")
    return inp | {
        "searches": searches,
        "hashtags": hashtags,
        "searchVariants": b.search_variants,
        "maxItemsPerSearch": _per_source(b.videos, n_sources),
        "includeComments": b.comments > 0 and b.comments_per_video > 0,
        "maxCommentsPerVideo": b.comments_per_video,
        "maxItems": b.videos + b.comments,
    }
