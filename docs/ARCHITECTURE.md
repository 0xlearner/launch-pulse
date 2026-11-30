# Architecture

```
config/ ──► ingestion (Python CLI) ──► Apify Actors ──► storage (R2 or local) ──► dbt + DuckDB ──► export ──► dashboard
```

## Layers

| Layer | Code | Output | Notes |
|---|---|---|---|
| Ingestion | `ingestion/launch_pulse/` (`launch-pulse ingest`, `backfill`) | `raw/`, `_manifests/`, `logs/` | Budget-capped Actor runs; items stored unchanged |
| Staging | `transform/models/staging/` (views) | | Typed fields from the raw JSON, hashed usernames, latest observation per item |
| Intermediate | `transform/models/intermediate/` (tables) | | One schema for all platforms; relevance; topics, features; sentiment (dbt Python model) |
| Marts | `transform/models/marts/` (tables, contract on `fct_content`) | | One or more models per question, plus core dims |
| Ops | `transform/models/ops/` | `_ops/` | Run health, freshness, row funnel, dbt results, sentiment accuracy |
| Export | `launch-pulse export-marts` | `marts/` | Mart + ops tables as Parquet |
| Dashboard | `dashboard/` (Evidence) | GitHub Pages | Reads a snapshot of the export (aggregates only) |

## Storage layout

Same keys locally (`./data/…`) and in R2 (`r2://<bucket>/…`):

```
raw/project=<id>/source=<reddit|tiktok>/entity=<post|comment|video>/ingest_date=YYYY-MM-DD/run_id=<apify run>/part-0.parquet
_manifests/project=<id>/pipeline_run_id=<run>/<source>-<mode>-<apify run>.json   one per Actor run
_ops/dbt_runs/project=<id>/date=YYYY-MM-DD/<invocation>.parquet  one per dbt build
logs/project=<id>/layer=<ingestion|transform|export>/date=YYYY-MM-DD/<pipeline run>.jsonl
marts/project=<id>/<marts|ops>/<table>.parquet + _export.json
```

Raw files have a deliberately narrow schema: routing columns, lineage columns (`_apify_run_id`,
`_pipeline_run_id`, `_input_hash`, `_collection_mode`, `_ingested_at`) and the full item as JSON in `_raw`.
An Actor adding or renaming fields never breaks ingestion, and nothing is lost: staging picks the fields.

## Decisions

- **Stateless warehouse** ([ADR 0001](adr/0001-stateless-warehouse.md)): the DuckDB file is a build artefact.
  dbt rebuilds everything from raw Parquet on each run, so there is no database to back up or migrate, and a
  fork can rebuild from its own bucket.
- **Fork-safe automation** ([ADR 0002](adr/0002-fork-safe-actions.md)): the upstream repository has no Apify
  token; the schedule is opt-in per repository and runs on the fork owner's account.
- **Sampling is recorded, not hidden**: every row knows the Actor run, backfill step and sort mode that found
  it, and marts compare like with like (Q3 within sample mode, Q4 from launch onward, Q6 flags overlaps).
- **Privacy**: usernames are hashed with a secret salt in staging. Text stays in private storage; the public
  dashboard and the committed snapshot hold aggregates only; `sample_data/` is anonymised.

## Lineage

`make docs` builds the dbt docs with the lineage graph, from the raw sources to the dashboard exposure. It is
published at [/dbt/](https://0xlearner.github.io/launch-pulse/dbt/). Row-level lineage and run tracing:
[observability.md](observability.md).
