"""Planned, budget-guarded, resumable historical backfill (see config/backfill/*.yml)."""

from __future__ import annotations

import datetime as dt
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import duckdb
import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from launch_pulse import budget, raw
from launch_pulse.config import (
    TIKTOK_POSTED_WITHIN,
    BudgetProfile,
    ProjectConfig,
    RedditBudget,
    Source,
    TikTokBudget,
    load_actors,
    load_project,
)
from launch_pulse.duck import connect
from launch_pulse.inputs import Window, reddit_input, tiktok_input
from launch_pulse.pipeline import _run_source, resolve_apify_token
from launch_pulse.runner import ActorGateway, ApifyGateway
from launch_pulse.settings import Settings
from launch_pulse.storage import Storage, from_settings

log = logging.getLogger("launch_pulse.backfill")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RedditWindow(_Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    start: dt.date
    end: dt.date
    events: list[str] = Field(default_factory=list)
    queries: list[str] = Field(min_length=1)
    sort: Literal["hot", "new", "top", "rising", "controversial"] = "top"
    search_sort: Literal["relevance", "hot", "top", "new", "comments"] = "top"
    timeframe: Literal["hour", "day", "week", "month", "year", "all"] = "all"
    posts: int = Field(ge=1)
    comments: int = Field(ge=0)
    comments_per_post: int = Field(ge=0)
    # None = the project's subreddits. [] = search only (e.g. extra keyword variants for a window whose
    # subreddit listings were already collected: they would just return the same top posts again).
    subreddits: list[str] | None = None

    @model_validator(mode="after")
    def _order(self) -> RedditWindow:
        if self.end < self.start:
            raise ValueError(f"{self.id}: end before start")
        return self


class TikTokRun(_Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    queries: list[str] = Field(min_length=1)
    sort_by: Literal["relevance", "likes", "latest"] = "likes"
    posted_within_days: int = 0
    videos: int = Field(ge=1)
    comments: int = Field(ge=0)
    comments_per_video: int = Field(ge=0)
    search_variants: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _days(self) -> TikTokRun:
        if self.posted_within_days not in TIKTOK_POSTED_WITHIN:
            raise ValueError(f"{self.id}: posted_within_days must be one of {sorted(TIKTOK_POSTED_WITHIN)}")
        return self


class BackfillPlan(_Strict):
    plan_id: str
    max_total_usd: float = Field(gt=0)
    max_run_usd: float = Field(gt=0)
    reddit_windows: list[RedditWindow] = Field(default_factory=list)
    tiktok_runs: list[TikTokRun] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> BackfillPlan:
        ids = [w.id for w in self.reddit_windows] + [r.id for r in self.tiktok_runs]
        if len(ids) != len(set(ids)):
            raise ValueError("step ids must be unique across the plan")
        return self


def load_plan(path: Path) -> BackfillPlan:
    with path.open() as fh:
        return BackfillPlan.model_validate(yaml.safe_load(fh))


@dataclass(frozen=True)
class Step:
    step_id: str
    source: Source
    run_input: dict[str, Any]
    estimate: budget.CostEstimate
    labels: dict[str, Any]

    @property
    def input_hash(self) -> str:
        return raw.input_hash(self.run_input)


_NO_TIKTOK = TikTokBudget(videos=1, comments=0, comments_per_video=0)
_NO_REDDIT = RedditBudget(posts=1, comments=0, comments_per_post=0)


def _reddit_input(project: ProjectConfig, w: RedditWindow) -> dict[str, Any]:
    profile = BudgetProfile(
        reddit=RedditBudget(posts=w.posts, comments=w.comments, comments_per_post=w.comments_per_post),
        tiktok=_NO_TIKTOK,
    )
    if w.subreddits is not None:
        reddit = project.reddit.model_copy(update={"subreddits": list(w.subreddits)})
        project = project.model_copy(update={"reddit": reddit})
    inp = reddit_input(project, profile, "backfill", Window(w.start, w.end, tuple(w.queries)))
    return inp | {"sort": w.sort, "searchSort": w.search_sort, "timeframe": w.timeframe}


def _tiktok_input(project: ProjectConfig, r: TikTokRun) -> dict[str, Any]:
    profile = BudgetProfile(
        reddit=_NO_REDDIT,
        tiktok=TikTokBudget(
            videos=r.videos,
            comments=r.comments,
            comments_per_video=r.comments_per_video,
            search_variants=r.search_variants,
        ),
    )
    today = dt.date.today()
    inp = tiktok_input(project, profile, "backfill", window=Window(today, today, tuple(r.queries)))
    return inp | {"sortBy": r.sort_by, "postedWithinDays": r.posted_within_days}


def build_steps(plan: BackfillPlan, project: ProjectConfig, actors: dict) -> list[Step]:
    steps: list[Step] = []
    for w in plan.reddit_windows:
        inp = _reddit_input(project, w)
        labels = {
            "backfill_plan": plan.plan_id,
            "step_id": w.id,
            "window_start": str(w.start),
            "window_end": str(w.end),
            "events": w.events,
        }
        steps.append(Step(w.id, "reddit", inp, budget.estimate("reddit", inp, actors["reddit"]), labels))
    for r in plan.tiktok_runs:
        inp = _tiktok_input(project, r)
        labels = {
            "backfill_plan": plan.plan_id,
            "step_id": r.id,
            "posted_within_days": r.posted_within_days,
            "sort_by": r.sort_by,
        }
        steps.append(Step(r.id, "tiktok", inp, budget.estimate("tiktok", inp, actors["tiktok"]), labels))
    return steps


_STATUS_RANK = {"succeeded": 3, "partial": 2, "empty": 1, "failed": 0}


def completed_runs(s: Settings, storage: Storage, project_id: str, plan_id: str) -> dict[str, dict[str, Any]]:
    """Earlier runs of this plan, keyed by input hash: {hash: {status, charged_cost_usd}}.

    `status` is the best outcome seen for that input. Spend is counted once per Apify run (the last
    manifest of a run has its final charges), so re-adopting a run never double-counts it.
    """
    glob = storage.uri(f"_manifests/project={project_id}/*/*.json")
    try:
        with connect(s) as con:
            rows = con.execute(
                "select input_hash, status, charged_cost_usd, labels, apify_run, written_at "
                "from read_json_auto(?, union_by_name = true, format = 'auto') where mode = 'backfill' "
                "order by written_at",
                [glob],
            ).fetchall()
    except (duckdb.IOException, duckdb.BinderException):
        return {}
    best: dict[str, str] = {}
    spend_by_run: dict[str, tuple[str, float]] = {}
    for ihash, status, cost, labels, apify_run, _ in rows:
        labels = labels if isinstance(labels, dict) else json.loads(labels or "{}")
        if (labels or {}).get("backfill_plan") != plan_id:
            continue
        if _STATUS_RANK.get(status, -1) > _STATUS_RANK.get(best.get(ihash, ""), -1):
            best[ihash] = status
        run_id = (apify_run or {}).get("run_id") if isinstance(apify_run, dict) else None
        if run_id and cost is not None:
            spend_by_run[run_id] = (ihash, float(cost))  # later manifests overwrite earlier ones
    spent: dict[str, float] = {}
    for ihash, cost in spend_by_run.values():
        spent[ihash] = spent.get(ihash, 0.0) + cost
    return {h: {"status": st, "charged_cost_usd": round(spent.get(h, 0.0), 6)} for h, st in best.items()}


def run_backfill(
    s: Settings,
    plan_path: Path,
    *,
    dry_run: bool = False,
    only: list[str] | None = None,
    retry_partial: bool = False,
    gateway: ActorGateway | None = None,
    storage: Storage | None = None,
) -> int:
    plan = load_plan(plan_path)
    project = load_project(s.project_config)
    actors = load_actors(s.actors_config)
    storage = storage or from_settings(s)

    steps = build_steps(plan, project, actors)
    if only:
        unknown = set(only) - {st.step_id for st in steps}
        if unknown:
            raise ValueError(f"unknown step ids: {sorted(unknown)}")
        steps = [st for st in steps if st.step_id in only]

    done = completed_runs(s, storage, project.project_id, plan.plan_id)
    already_spent = round(sum(d["charged_cost_usd"] for d in done.values()), 6)
    done_statuses = {"succeeded"} if retry_partial else {"succeeded", "partial"}
    todo = [st for st in steps if done.get(st.input_hash, {}).get("status") not in done_statuses]
    skipped = [st.step_id for st in steps if st not in todo]
    planned = round(sum(st.estimate.total_usd for st in todo), 6)

    over_run = [st.step_id for st in todo if st.estimate.total_usd > plan.max_run_usd]
    summary = {
        "plan": plan.plan_id,
        "steps": len(steps),
        "to_run": len(todo),
        "skipped_done": skipped,
        "planned_worst_case_usd": planned,
        "already_spent_usd": already_spent,
        "max_total_usd": plan.max_total_usd,
        "max_run_usd": plan.max_run_usd,
    }
    log.info("backfill plan", extra=summary)
    table = [
        {
            "step": st.step_id,
            "source": st.source,
            "max_rows": st.estimate.max_rows,
            "worst_case_usd": st.estimate.total_usd,
            "done": st not in todo,
        }
        for st in steps
    ]
    print(json.dumps({"summary": summary, "steps": table}, indent=2))

    if over_run:
        log.error("steps exceed max_run_usd", extra={"steps": over_run})
        return 1
    if already_spent + planned > plan.max_total_usd:
        log.error("plan exceeds max_total_usd", extra={"needed_usd": round(already_spent + planned, 6)})
        return 1
    if dry_run or not todo:
        return 0

    if gateway is None:
        token = resolve_apify_token(s)
        if not token:
            raise SystemExit("No Apify token. Set APIFY_TOKEN or run `apify login`.")
        gateway = ApifyGateway(lambda: resolve_apify_token(s))

    ok = True
    for st in todo:
        ok &= _run_source(
            st.source,
            st.run_input,
            actors[st.source],
            s=s,
            project=project,
            mode="backfill",
            storage=storage,
            gateway=gateway,
            est=st.estimate,
            allow_empty=True,
            labels=st.labels,
            max_run_cost_usd=plan.max_run_usd,
        )
    log.info("backfill finished", extra={"ok": ok})
    return 0 if ok else 1


def adopt_run(
    s: Settings,
    plan_path: Path,
    step_id: str,
    run_id: str,
    *,
    force: bool = False,
    gateway: ActorGateway | None = None,
    storage: Storage | None = None,
) -> int:
    """Land the data of an Apify run that already happened (e.g. the pipeline lost track of it) as a
    plan step, without starting the Actor. The run's stored INPUT must match the step's planned input."""
    plan = load_plan(plan_path)
    project = load_project(s.project_config)
    actors = load_actors(s.actors_config)
    storage = storage or from_settings(s)
    step = next((st for st in build_steps(plan, project, actors) if st.step_id == step_id), None)
    if step is None:
        raise ValueError(f"unknown step id {step_id!r}")
    gateway = gateway or ApifyGateway(lambda: resolve_apify_token(s))

    stored = gateway.get_input(run_id)
    if stored is not None:
        # Apify stores the input with the Actor's schema defaults filled in, so compare only the
        # fields we set ourselves.
        diff = sorted(k for k in step.run_input if stored.get(k) != step.run_input[k])
        if diff:
            log.error(
                "run input differs from the planned step", extra={"run_id": run_id, "differing_keys": diff}
            )
            if not force:
                return 1
    log.info("adopting existing run", extra={"run_id": run_id, "step_id": step_id})
    ok = _run_source(
        step.source,
        step.run_input,
        actors[step.source],
        s=s,
        project=project,
        mode="backfill",
        storage=storage,
        gateway=gateway,
        est=step.estimate,
        allow_empty=True,
        labels=step.labels | {"adopted": True},
        max_run_cost_usd=plan.max_run_usd,
        adopt_run_id=run_id,
    )
    return 0 if ok else 1
