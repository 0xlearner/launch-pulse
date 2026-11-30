import datetime as dt

import pytest

from launch_pulse import budget
from launch_pulse.inputs import Window, reddit_input, tiktok_input


def test_reddit_daily_input_overrides_prefills(project, tiny):
    inp = reddit_input(project, tiny, "daily")
    assert inp["startUrls"] == [] and inp["users"] == []
    assert inp["searches"] == project.reddit.searches
    assert inp["onlyNew"] is True and inp["monitorName"] == "gta6-daily"
    assert inp["postedAfter"] == "2 days"
    assert inp["maxItems"] == tiny.reddit.posts + tiny.reddit.comments
    n_sources = len(project.reddit.searches) + len(project.reddit.subreddits)
    assert inp["maxItemsPerSource"] * n_sources >= tiny.reddit.posts


def test_reddit_fixture_does_not_touch_daily_monitor_state(project, tiny):
    assert reddit_input(project, tiny, "fixture")["onlyNew"] is False


def test_reddit_backfill_uses_window_and_queries(project, tiny):
    w = Window(dt.date(2025, 5, 1), dt.date(2025, 5, 20), ("GTA 6 trailer 2",))
    inp = reddit_input(project, tiny, "backfill", w)
    assert inp["postedAfter"] == "2025-05-01" and inp["postedBefore"] == "2025-05-21"
    assert inp["searches"] == ["GTA 6 trailer 2"]
    with pytest.raises(ValueError):
        reddit_input(project, tiny, "backfill")


def test_window_rejects_reversed_dates():
    with pytest.raises(ValueError):
        Window(dt.date(2025, 5, 2), dt.date(2025, 5, 1))


def test_tiktok_daily_and_reobserve(project, tiny):
    daily = tiktok_input(project, tiny, "daily")
    assert daily["searches"] == project.tiktok.searches and daily["hashtags"] == project.tiktok.hashtags
    assert daily["sortBy"] == "latest" and daily["outputFormat"] == "native"
    re = tiktok_input(project, tiny, "reobserve", video_urls=["u1", "u2", "u1"])
    assert re["videos"] == ["u1", "u2"] and re["maxItems"] == 2 and re["searches"] == []
    with pytest.raises(ValueError):
        tiktok_input(project, tiny, "reobserve", video_urls=[])


def test_tiny_profile_fits_default_cap(project, tiny, actors):
    total = 0.0
    for source, inp in (
        ("reddit", reddit_input(project, tiny, "daily")),
        ("tiktok", tiktok_input(project, tiny, "daily")),
    ):
        est = budget.estimate(source, inp, actors[source])
        budget.enforce(est, 0.25)
        assert est.max_rows <= inp["maxItems"]
        total += est.total_usd
    assert total < 0.20  # ≈ $0.15/day for the daily runs, documented in budgets.yml


def test_budget_guard_aborts_over_cap(project, actors):
    from launch_pulse.config import load_budget
    from launch_pulse.settings import REPO_ROOT

    standard = load_budget(REPO_ROOT / "config/budgets.yml", "standard")
    est = budget.estimate("reddit", reddit_input(project, standard, "daily"), actors["reddit"])
    with pytest.raises(budget.BudgetExceededError):
        budget.enforce(est, 0.25)


def test_reddit_estimate_worst_case_math(project, tiny, actors):
    inp = reddit_input(project, tiny, "daily")
    est = budget.estimate("reddit", inp, actors["reddit"])
    assert est.breakdown["post"] == pytest.approx(60 * 0.001)
    assert est.breakdown["comment"] == pytest.approx(100 * 0.0004)
    assert est.breakdown["start"] == pytest.approx(0.001)


def test_platform_charge_cap_respects_apify_minimum():
    from launch_pulse.runner import platform_charge_cap

    assert platform_charge_cap(0.25) == 0.50
    assert platform_charge_cap(3.0) == 3.0
