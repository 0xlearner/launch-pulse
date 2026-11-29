"""Typed loaders for the YAML files in config/."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

Source = Literal["reddit", "tiktok"]
SOURCES: tuple[Source, ...] = ("reddit", "tiktok")
TIKTOK_POSTED_WITHIN = {0, 1, 7, 30, 90, 180}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- project -------------------------------------------------------------------------------------
class RedditProject(_Strict):
    searches: list[str] = Field(default_factory=list)
    subreddits: list[str] = Field(default_factory=list)
    daily_lookback: str = "2 days"


class TikTokProject(_Strict):
    searches: list[str] = Field(default_factory=list)
    hashtags: list[str] = Field(default_factory=list)
    daily_posted_within_days: int = 7

    @field_validator("daily_posted_within_days")
    @classmethod
    def _allowed(cls, v: int) -> int:
        if v not in TIKTOK_POSTED_WITHIN:
            raise ValueError(f"must be one of {sorted(TIKTOK_POSTED_WITHIN)}")
        return v


class ProjectConfig(_Strict):
    project_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    display_name: str
    launch_date: dt.date
    region: str = "US"
    reddit: RedditProject
    tiktok: TikTokProject


# --- budgets -------------------------------------------------------------------------------------
class RedditBudget(_Strict):
    posts: int = Field(ge=1)
    comments: int = Field(ge=0)
    comments_per_post: int = Field(ge=0)


class TikTokBudget(_Strict):
    videos: int = Field(ge=1)
    comments: int = Field(ge=0)
    comments_per_video: int = Field(ge=0)
    search_variants: int = Field(default=0, ge=0)
    reobserve_videos: int = Field(default=0, ge=0)


class BudgetProfile(_Strict):
    reddit: RedditBudget
    tiktok: TikTokBudget


# --- actors --------------------------------------------------------------------------------------
class ActorSpec(_Strict):
    actor_id: str
    memory_mbytes: int = Field(ge=128)
    timeout_secs: int = Field(ge=60)
    prices: dict[str, float]


def _load_yaml(path: Path) -> dict:
    with path.open() as fh:
        return yaml.safe_load(fh) or {}


def load_project(path: Path) -> ProjectConfig:
    return ProjectConfig.model_validate(_load_yaml(path))


def load_budget(path: Path, profile: str) -> BudgetProfile:
    profiles = _load_yaml(path).get("profiles", {})
    if profile not in profiles:
        raise KeyError(f"Unknown budget profile {profile!r}. Available: {', '.join(profiles)}")
    return BudgetProfile.model_validate(profiles[profile])


def load_actors(path: Path) -> dict[Source, ActorSpec]:
    raw = _load_yaml(path).get("actors", {})
    return {k: ActorSpec.model_validate(v) for k, v in raw.items()}  # type: ignore[misc]
