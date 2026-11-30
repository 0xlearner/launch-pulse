import json

import yaml

from launch_pulse.backfill import build_steps, load_plan, run_backfill
from launch_pulse.config import load_actors, load_project
from launch_pulse.settings import REPO_ROOT
from launch_pulse.storage import LocalStorage
from tests.conftest import FakeGateway

PLAN = REPO_ROOT / "config/backfill/gta6.yml"


def _small_plan(tmp_path, **overrides):
    plan = {
        "plan_id": "test-plan",
        "max_total_usd": 1.0,
        "max_run_usd": 0.5,
        "reddit_windows": [
            {
                "id": "w1",
                "start": "2025-05-01",
                "end": "2025-05-03",
                "queries": ["GTA 6 trailer 2"],
                "posts": 10,
                "comments": 10,
                "comments_per_post": 1,
            },
        ],
        "tiktok_runs": [
            {
                "id": "t1",
                "queries": ["gta 6"],
                "sort_by": "likes",
                "posted_within_days": 180,
                "videos": 10,
                "comments": 0,
                "comments_per_video": 0,
            },
        ],
    } | overrides
    path = tmp_path / "plan.yml"
    path.write_text(yaml.safe_dump(plan))
    return path


def _gw():
    return FakeGateway(
        {
            "nextgensda/reddit-scraper": [{"dataType": "post", "id": "p1"}],
            "nextgensda/tiktok-scraper": [{"dataType": "video", "id": "v1"}],
        }
    )


def test_shipped_plan_fits_budget(project):
    plan = load_plan(PLAN)
    steps = build_steps(plan, project, load_actors(REPO_ROOT / "config/actors.yml"))
    # the total is enforced at run time on actual spend + remaining worst case (see test below)
    assert all(s.estimate.total_usd <= plan.max_run_usd for s in steps)
    w = next(s for s in steps if s.step_id == "trailer_1")
    assert w.run_input["postedAfter"] == "2023-12-01" and w.run_input["postedBefore"] == "2023-12-19"
    assert w.run_input["sort"] == "top" and w.run_input["onlyNew"] is False
    t = next(s for s in steps if s.step_id == "tt_alltime_events")
    assert t.run_input["postedWithinDays"] == 0 and t.run_input["hashtags"] == []


def test_runs_then_resumes_without_repeating(settings, tmp_path):
    plan = _small_plan(tmp_path)
    storage = LocalStorage(settings.local_data_dir)
    gw = _gw()
    assert run_backfill(settings, plan, gateway=gw, storage=storage) == 0
    assert len(gw.calls) == 2
    m = json.loads(next(settings.local_data_dir.glob("_manifests/**/reddit-backfill-*.json")).read_text())
    assert m["labels"]["step_id"] == "w1" and m["labels"]["backfill_plan"] == "test-plan"
    assert gw.calls[0][2] == 0.5  # per-run cap from the plan

    gw2 = _gw()
    assert run_backfill(settings, plan, gateway=gw2, storage=storage) == 0
    assert gw2.calls == []  # both steps already succeeded


def test_refuses_plan_over_total_budget(settings, tmp_path):
    plan = _small_plan(tmp_path, max_total_usd=0.001)
    gw = _gw()
    assert run_backfill(settings, plan, gateway=gw, storage=LocalStorage(settings.local_data_dir)) == 1
    assert gw.calls == []


def test_only_selects_steps(settings, tmp_path):
    plan = _small_plan(tmp_path)
    gw = _gw()
    assert (
        run_backfill(settings, plan, only=["t1"], gateway=gw, storage=LocalStorage(settings.local_data_dir))
        == 0
    )
    assert [c[0] for c in gw.calls] == ["nextgensda/tiktok-scraper"]


def test_project_fixture_loads():
    assert load_project(REPO_ROOT / "config/projects/gta6.yml").project_id == "gta6"


def test_partial_step_is_not_repaid_unless_retry_partial(settings, tmp_path):
    plan = _small_plan(tmp_path)
    storage = LocalStorage(settings.local_data_dir)
    gw = FakeGateway({"nextgensda/reddit-scraper": [{"dataType": "post", "id": "p1"}]}, status="FAILED")
    run_backfill(settings, plan, only=["w1"], gateway=gw, storage=storage)
    gw2 = _gw()
    assert run_backfill(settings, plan, only=["w1"], gateway=gw2, storage=storage) == 0
    assert gw2.calls == []
    gw3 = _gw()
    assert run_backfill(settings, plan, only=["w1"], retry_partial=True, gateway=gw3, storage=storage) == 0
    assert len(gw3.calls) == 1


def test_adopt_run_lands_data_without_starting_actor(settings, tmp_path):
    from launch_pulse.backfill import adopt_run, completed_runs

    plan = _small_plan(tmp_path)
    storage = LocalStorage(settings.local_data_dir)
    step = next(
        s
        for s in build_steps(
            load_plan(plan),
            load_project(REPO_ROOT / "config/projects/gta6.yml"),
            load_actors(REPO_ROOT / "config/actors.yml"),
        )
        if s.step_id == "w1"
    )
    gw = _gw()
    gw.stored_input = step.run_input | {"fastSearch": True}  # platform-filled default is ignored
    gw.adopt_dataset = "nextgensda/reddit-scraper"
    assert adopt_run(settings, plan, "w1", "RUN123", gateway=gw, storage=storage) == 0
    assert gw.calls == [] and gw.waited == ["RUN123"]
    done = completed_runs(settings, storage, "gta6", "test-plan")
    assert done[step.input_hash]["status"] == "succeeded"

    # a run started with a different input is refused
    gw.stored_input = step.run_input | {"maxItems": 1}
    assert adopt_run(settings, plan, "w1", "RUN999", gateway=gw, storage=storage) == 1


def test_search_only_window_has_no_subreddit_listings(project):
    plan = load_plan(PLAN)
    steps = build_steps(plan, project, load_actors(REPO_ROOT / "config/actors.yml"))
    more = next(s for s in steps if s.step_id == "trailer_1_more")
    assert more.run_input["subreddits"] == []
    assert more.run_input["maxItemsPerSource"] * len(more.run_input["searches"]) >= 150
    base = next(s for s in steps if s.step_id == "trailer_1")
    assert base.run_input["subreddits"] == project.reddit.subreddits  # unchanged → still marked done
