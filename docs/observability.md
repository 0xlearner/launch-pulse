# Observability and lineage

Every layer writes what it did next to the data, keyed by one **`pipeline_run_id`**. In GitHub Actions
that id is `gh-<run id>-<attempt>`. Locally, `make` sets one per invocation (`local-<UTC timestamp>`).

| Layer | What it records | Where (local `data/` or R2 bucket) |
|---|---|---|
| Ingestion | One manifest per Apify run: status, rows per entity, estimated vs charged cost, the exact input, labels (backfill step) | `_manifests/project=…/pipeline_run_id=…/<source>-<mode>-<apify run id>.json` |
| Ingestion | Lineage columns on every raw row: `_apify_run_id`, `_pipeline_run_id`, `_input_hash`, `_collection_mode`, `_ingested_at` | `raw/…/run_id=<apify run id>/part-0.parquet` |
| Transform | One row per dbt node per build: status, duration, failures, what a test checks | `_ops/dbt_runs/project=…/date=…/<invocation id>.parquet` |
| Export | Which tables were published, row counts, by which run | `marts/project=…/_export.json` |
| All | JSON logs (`ts, level, layer, pipeline_run_id, msg, …`) | `logs/project=…/layer=<ingestion\|transform\|export>/date=…/<pipeline run id>.jsonl` |

## Ops models (schema `ops`)

| Model | Answers |
|---|---|
| `ops_ingestion_runs` | Did each Actor run succeed, what did it cost, and did every reported row land in raw? (test: `rows_in_raw = rows_reported`) |
| `ops_layer_row_counts` | How many rows survive each step, raw → staging → intermediate → marts? |
| `ops_source_freshness` | How old is the newest landed data per source? (pass / warn > 36 h / error > 72 h) |
| `ops_dbt_model_runs`, `ops_dbt_test_results` | How did earlier dbt builds go, and which models are slowest? |
| `ops_pipeline_health` | One row per pipeline run: Actor runs by status, rows, cost, the dbt build's results, healthy / degraded / failed |
| `ops_sentiment_accuracy` | Is the sentiment model still better than the plain VADER baseline on the labelled evaluation set? |

dbt results of a build are published after it finishes, so the `ops_dbt_*` models show history up to the
previous build. On a fresh fork they are empty until the first `make transform`.

## Checks

- **Tests on every layer**: keys, accepted values, ranges, row reconciliation, contracts on the core mart.
- **Source freshness**: `make freshness` (`dbt source freshness`), using the thresholds above.
- **Volume anomaly**: the generic test `volume_anomaly` compares the latest day with the median of the
  previous 7 days per group (warns below 0.3× or above 5×). It runs on daily ingestion volume per source.

## Lineage

- `make docs` builds the dbt docs site with the full lineage graph, from the raw Parquet sources to the
  dashboard (declared as a dbt exposure).
- Row-level: every row of `fct_content` carries `apify_run_id` and `pipeline_run_id`. A test ensures each
  `apify_run_id` has a manifest. Any dashboard number can be traced back to the Actor runs behind it:

```sql
-- Which Apify runs produced the Reddit launch-week sentiment sample?
select f.collection_step, f.apify_run_id, f.pipeline_run_id, r.status, r.charged_cost_usd, count(*) as rows
from marts.fct_content as f
join ops.ops_ingestion_runs as r using (apify_run_id)
where f.platform = 'reddit' and f.launch_phase = 'launch_week' and f.is_scored
group by all
order by rows desc;
```

The run id opens the run in the Apify console (`https://console.apify.com/actors/runs/<apify_run_id>`),
where its input, log and dataset are kept for the account's data retention period.
