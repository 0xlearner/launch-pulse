"""Worst-case cost estimate for an Actor run, computed from the exact input we are about to send."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from launch_pulse.config import ActorSpec, Source


class BudgetExceededError(RuntimeError):
    pass


@dataclass(frozen=True)
class CostEstimate:
    source: Source
    max_rows: int
    breakdown: dict[str, float] = field(default_factory=dict)

    @property
    def total_usd(self) -> float:
        return round(sum(self.breakdown.values()), 6)


def _start_events(spec: ActorSpec) -> int:
    # Apify charges the synthetic start event once per GB of run memory (at least once).
    return max(1, math.ceil(spec.memory_mbytes / 1024))


def estimate(source: Source, run_input: dict[str, Any], spec: ActorSpec) -> CostEstimate:
    p = spec.prices
    total_rows = int(run_input["maxItems"])
    breakdown = {"start": _start_events(spec) * p["start"]}

    if source == "reddit":
        n_sources = len(run_input.get("searches", [])) + len(run_input.get("subreddits", []))
        posts = min(total_rows, run_input["maxItemsPerSource"] * n_sources)
        comments = total_rows - posts if run_input.get("includeComments") else 0
        breakdown |= {"post": posts * p["post"], "comment": comments * p["comment"]}
        max_rows = posts + comments
    elif source == "tiktok":
        if run_input.get("videos"):
            videos = min(total_rows, len(run_input["videos"]))
        else:
            n_sources = len(run_input.get("searches", [])) + len(run_input.get("hashtags", []))
            videos = min(total_rows, run_input["maxItemsPerSearch"] * n_sources)
        comments = total_rows - videos if run_input.get("includeComments") else 0
        breakdown |= {"video": videos * p["video"], "comment": comments * p["comment"]}
        max_rows = videos + comments
    else:  # pragma: no cover - guarded by the Source literal
        raise ValueError(source)

    rounded = {k: round(v, 6) for k, v in breakdown.items()}
    return CostEstimate(source=source, max_rows=max_rows, breakdown=rounded)


def enforce(est: CostEstimate, max_run_cost_usd: float) -> None:
    if est.total_usd > max_run_cost_usd:
        raise BudgetExceededError(
            f"{est.source}: estimated worst-case cost ${est.total_usd:.4f} exceeds "
            f"MAX_RUN_COST_USD=${max_run_cost_usd:.4f}. Lower the budget profile or raise the cap."
        )
