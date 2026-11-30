"""Ingestion orchestration: config → Actor input → budget guard → Apify run → raw Parquet + manifest."""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import shlex
import shutil
import subprocess
import time
from typing import Any

import duckdb

from launch_pulse import budget, manifest, raw
from launch_pulse.config import (
    SOURCES,
    ActorSpec,
    BudgetProfile,
    ProjectConfig,
    Source,
    load_actors,
    load_budget,
    load_project,
)
from launch_pulse.duck import connect
from launch_pulse.inputs import Mode, Window, reddit_input, tiktok_input
from launch_pulse.runner import ActorGateway, ApifyGateway, RunResult
from launch_pulse.settings import Settings
from launch_pulse.storage import Storage, from_settings

log = logging.getLogger("launch_pulse.ingest")

REOBSERVE_LOOKBACK_DAYS = 8


def resolve_apify_token(s: Settings) -> str | None:
    """APIFY_TOKEN wins. Otherwise (local dev) ask the Apify CLI, which keeps its login in the OS keyring.

    `APIFY_CLI` picks the CLI command (default `apify`; e.g. `npx -y apify-cli@latest`). The CLI must
    support `auth token` (apify-cli >= 1.14). The token is never logged or written anywhere.
    """
    if s.apify_token:
        return s.apify_token
    cmd = shlex.split(os.getenv("APIFY_CLI") or "apify")
    if os.getenv("CI") or not cmd or not shutil.which(cmd[0]):
        return None
    proc = None
    try:
        proc = subprocess.run([*cmd, "auth", "token"], capture_output=True, text=True, timeout=120)
    except (subprocess.SubprocessError, OSError) as exc:
        log.warning("could not run the Apify CLI", extra={"cli": cmd, "error": type(exc).__name__})
        return None
    token = proc.stdout.strip() if proc.returncode == 0 else ""
    if not token:
        last = (proc.stderr.strip().splitlines() or [""])[-1]
        log.warning(
            "Apify CLI gave no token", extra={"cli": cmd, "rc": proc.returncode, "stderr": last[:200]}
        )
        return None
    log.info("using Apify token from the Apify CLI login", extra={"cli": cmd})
    return token


def select_reobserve_urls(s: Settings, storage: Storage, project_id: str, limit: int) -> list[str]:
    """Top TikTok videos (by plays) ingested in the last few days, to re-observe their engagement."""
    if limit <= 0:
        return []
    glob = storage.uri(f"raw/project={project_id}/source=tiktok/entity=video/*/*/*.parquet")
    sql = f"""
        with v as (
            select json_extract_string(_raw, '$.url') as url,
                   try_cast(json_extract(_raw, '$.playCount') as bigint) as plays
            from read_parquet(?, hive_partitioning = true, union_by_name = true)
            where _ingested_at >= now() - interval {REOBSERVE_LOOKBACK_DAYS} day
        )
        select url from v where url is not null
        group by url order by max(plays) desc nulls last limit ?
    """
    try:
        with connect(s) as con:
            return [r[0] for r in con.execute(sql, [glob, limit]).fetchall()]
    except duckdb.IOException:
        log.warning("no raw tiktok videos found to re-observe", extra={"glob": glob})
        return []


CHARGE_SETTLE_ATTEMPTS = 10
CHARGE_SETTLE_SECONDS = 3.0


def settle_charges(gateway: ActorGateway, run: RunResult, items: list[dict[str, Any]]) -> RunResult:
    """Re-read the run until its charged-event counts cover the delivered rows.

    Apify updates charged counts a few seconds after the run finishes. The event names of both Actors
    equal the rows' `dataType` (post, comment, video…), so delivered rows tell us what to expect.
    """
    expected: dict[str, int] = {}
    for item in items:
        expected[str(item.get("dataType"))] = expected.get(str(item.get("dataType")), 0) + 1
    for attempt in range(CHARGE_SETTLE_ATTEMPTS):
        try:
            run = gateway.refresh(run)
        except Exception:
            log.warning("could not refresh run stats", extra={"apify_run_id": run.run_id})
            return run
        counts = run.charged_event_counts
        if all(counts.get(dt_, 0) >= n for dt_, n in expected.items() if dt_ in counts):
            return run
        if attempt < CHARGE_SETTLE_ATTEMPTS - 1:
            time.sleep(CHARGE_SETTLE_SECONDS)
    log.warning(
        "charged counts did not settle; manifest cost may be low",
        extra={"apify_run_id": run.run_id, "expected": expected, "charged": run.charged_event_counts},
    )
    return run


def build_input(
    source: Source,
    mode: Mode,
    project: ProjectConfig,
    budget_profile: BudgetProfile,
    *,
    s: Settings,
    storage: Storage,
    window: Window | None,
) -> dict[str, Any] | None:
    if source == "reddit":
        if mode == "reobserve":
            log.info("reddit has no reobserve mode; skipping", extra={"source": source})
            return None
        return reddit_input(project, budget_profile, mode, window)
    if mode == "reobserve":
        urls = select_reobserve_urls(s, storage, project.project_id, budget_profile.tiktok.reobserve_videos)
        if not urls:
            return None
        return tiktok_input(project, budget_profile, mode, video_urls=urls)
    return tiktok_input(project, budget_profile, mode, window=window)


def _run_source(
    source: Source,
    run_input: dict[str, Any],
    spec: ActorSpec,
    *,
    s: Settings,
    project: ProjectConfig,
    mode: Mode,
    storage: Storage,
    gateway: ActorGateway,
    est: budget.CostEstimate,
    allow_empty: bool,
    labels: dict[str, Any] | None = None,
    max_run_cost_usd: float | None = None,
    adopt_run_id: str | None = None,
) -> bool:
    cap = s.max_run_cost_usd if max_run_cost_usd is None else max_run_cost_usd
    ihash = raw.input_hash(run_input)
    common = dict(
        project_id=project.project_id,
        pipeline_run_id=s.pipeline_run_id,
        source=source,
        mode=mode,
        actor_id=spec.actor_id,
        budget_profile=s.budget_profile,
        run_input=run_input,
        input_hash=ihash,
        estimate=est,
        max_run_cost_usd=cap,
        prices=spec.prices,
        labels=labels or {},
    )
    run = None
    try:
        log.info(
            "actor run starting",
            extra={"source": source, "actor": spec.actor_id, "input_hash": ihash, **(labels or {})},
        )
        # adopt = salvage a run that already happened; it never starts the Actor
        run = gateway.wait(adopt_run_id) if adopt_run_id else gateway.call(spec, run_input, cap)
        log.info(
            "actor run finished",
            extra={
                "source": source,
                "apify_run_id": run.run_id,
                "status": run.status,
                "usage_total_usd": run.usage_total_usd,
                "charged_events": run.charged_event_counts,
            },
        )
        if not run.dataset_id:
            raise RuntimeError(f"Apify run {run.run_id} ended with status {run.status} and no dataset")
        items = list(gateway.iter_items(run.dataset_id))
        if not run.succeeded and not items:
            raise RuntimeError(f"Apify run {run.run_id} ended with status {run.status}: {run.status_message}")
        run = settle_charges(gateway, run, items)
        ctx = raw.RunContext(
            project_id=project.project_id,
            source=source,
            mode=mode,
            actor_id=spec.actor_id,
            apify_run_id=run.run_id,
            pipeline_run_id=s.pipeline_run_id,
            input_hash=ihash,
            ingested_at=dt.datetime.now(dt.UTC),
        )
        files, rows_by_entity = [], {}
        for entity, group in sorted(raw.group_by_entity(items).items()):
            data = raw.to_parquet_bytes(raw.to_table(group, ctx))
            key = raw.raw_key(ctx, entity)
            storage.write_bytes(key, data)
            files.append({"key": key, "entity": entity, "rows": len(group), "bytes": len(data)})
            rows_by_entity[entity] = len(group)
            log.info(
                "raw file written",
                extra={
                    "source": source,
                    "key": key,
                    "rows": len(group),
                    "bytes": len(data),
                    "storage": storage.backend,
                },
            )

        # A run that failed after delivering rows is still paid for: keep its data, flag it `partial`.
        status = ("succeeded" if run.succeeded else "partial") if items else "empty"
        if status == "partial":
            log.warning(
                "actor run failed after delivering rows; keeping them as partial",
                extra={"source": source, "apify_run_id": run.run_id, "status_message": run.status_message},
            )
        m = manifest.build(**common, status=status, run=run, rows_by_entity=rows_by_entity, files=files)
        storage.write_bytes(
            manifest.manifest_key(project.project_id, s.pipeline_run_id, source, mode, run.run_id),
            manifest.to_bytes(m),
            "application/json",
        )
        if not items:
            level = logging.WARNING if allow_empty else logging.ERROR
            log.log(level, "actor returned 0 rows", extra={"source": source, "apify_run_id": run.run_id})
            return allow_empty
        return True
    except Exception as exc:
        log.exception("source failed", extra={"source": source})
        run_id = run.run_id if run else f"norun-{ihash}"
        m = manifest.build(**common, status="failed", run=run, error=f"{type(exc).__name__}: {exc}")
        storage.write_bytes(
            manifest.manifest_key(project.project_id, s.pipeline_run_id, source, mode, run_id),
            manifest.to_bytes(m),
            "application/json",
        )
        return False


def ingest(
    s: Settings,
    mode: Mode,
    sources: list[Source],
    *,
    dry_run: bool = False,
    window: Window | None = None,
    allow_empty: bool = False,
    gateway: ActorGateway | None = None,
    storage: Storage | None = None,
) -> int:
    """Returns a process exit code: 0 = all sources OK, 1 = at least one failed or aborted."""
    unknown = set(sources) - set(SOURCES)
    if unknown:
        raise ValueError(f"unknown sources: {sorted(unknown)}")

    project = load_project(s.project_config)
    profile = load_budget(s.budgets_config, s.budget_profile)
    actors = load_actors(s.actors_config)
    storage = storage or from_settings(s)
    log.info(
        "ingest started",
        extra={
            "mode": mode,
            "sources": sources,
            "project": project.project_id,
            "budget_profile": s.budget_profile,
            "dry_run": dry_run,
            "storage": storage.backend,
        },
    )

    plans: list[tuple[Source, dict[str, Any], budget.CostEstimate]] = []
    ok = True
    for source in sources:
        run_input = build_input(source, mode, project, profile, s=s, storage=storage, window=window)
        if run_input is None:
            continue
        est = budget.estimate(source, run_input, actors[source])
        log.info(
            "cost estimate",
            extra={
                "source": source,
                "estimated_usd": est.total_usd,
                "breakdown": est.breakdown,
                "max_rows": est.max_rows,
                "cap_usd": s.max_run_cost_usd,
            },
        )
        try:
            budget.enforce(est, s.max_run_cost_usd)
        except budget.BudgetExceededError as exc:
            log.error(str(exc), extra={"source": source})
            ok = False
            continue
        plans.append((source, run_input, est))

    if dry_run:
        print(
            json.dumps(
                {
                    src: {"input": inp, "estimated_usd": est.total_usd, "breakdown": est.breakdown}
                    for src, inp, est in plans
                },
                indent=2,
            )
        )
        total = sum(e.total_usd for _, _, e in plans)
        log.info("dry run complete, no Apify calls made", extra={"estimated_total_usd": round(total, 6)})
        return 0 if ok else 1

    if plans and gateway is None:
        token = resolve_apify_token(s)
        if not token:
            raise SystemExit(
                "No Apify token. Set APIFY_TOKEN (CI) or run `apify login` locally (see .env.example)."
            )
        gateway = ApifyGateway(lambda: resolve_apify_token(s))

    for source, run_input, est in plans:
        ok &= _run_source(
            source,
            run_input,
            actors[source],
            s=s,
            project=project,
            mode=mode,
            storage=storage,
            gateway=gateway,
            est=est,
            allow_empty=allow_empty,
        )  # type: ignore[arg-type]

    log.info("ingest finished", extra={"ok": ok})
    return 0 if ok else 1


def upload_log(
    storage: Storage, s: Settings, project_id: str, lines: list[str], layer: str = "ingestion"
) -> None:
    if not lines:
        return
    day = f"{dt.datetime.now(dt.UTC):%Y-%m-%d}"
    key = f"logs/project={project_id}/layer={layer}/date={day}/{s.pipeline_run_id}.jsonl"
    storage.write_bytes(key, ("\n".join(lines) + "\n").encode(), "application/x-ndjson")
