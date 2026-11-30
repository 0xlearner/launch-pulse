# launch-pulse

[![ci](https://github.com/0xlearner/launch-pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/0xlearner/launch-pulse/actions/workflows/ci.yml)
[![pages](https://github.com/0xlearner/launch-pulse/actions/workflows/pages.yml/badge.svg)](https://0xlearner.github.io/launch-pulse/)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Track how the internet reacts to a launch: Reddit and TikTok → Apify → dbt + DuckDB → a static dashboard.**
Flagship case study: **Grand Theft Auto VI**, launched 19 November 2026.

**[Open the dashboard →](https://0xlearner.github.io/launch-pulse/)**

> After launch, the share of Reddit and TikTok posts talking about GTA VI's **story doubled (7% → 14%)**, while
> Reddit's net sentiment only **dipped from +27% to +20%**, inside the margin of error. TikTok warmed up
> (+6% → +17%). Bug talk grew from under 1% to about 3%. The whole dataset, about 4,900 posts, comments and
> videos collected (3,500 of them about the game) from the first trailer in Dec 2023 to ten days after launch,
> cost **$2.15** in Apify Actor charges.
> *Snapshot as of 30 Nov 2026; [methodology and limits](https://0xlearner.github.io/launch-pulse/methodology).*

## Questions it answers

| # | Question | Dashboard |
|---|---|---|
| 1 | How did sentiment change before and after launch? | [Sentiment](https://0xlearner.github.io/launch-pulse/sentiment) |
| 2 | Are people discussing gameplay, bugs, graphics, story, pricing or performance? | [Topics](https://0xlearner.github.io/launch-pulse/topics) |
| 3 | Which topics generate the most engagement on TikTok? | [TikTok engagement](https://0xlearner.github.io/launch-pulse/tiktok-engagement) |
| 4 | Does Reddit discussion lead TikTok trends? | [Reddit → TikTok](https://0xlearner.github.io/launch-pulse/reddit-vs-tiktok) |
| 5 | Which features get the most positive and negative conversation? | [Features](https://0xlearner.github.io/launch-pulse/features) |
| 6 | How quickly does attention fade after a major event? | [Attention decay](https://0xlearner.github.io/launch-pulse/attention-decay) |

Each answer states its sampling caveats. Q4 is honest about not being answerable yet: it needs a few weeks of
daily runs.

## How it works

```mermaid
flowchart LR
    subgraph Apify["Apify (your account)"]
        R[nextgensda/reddit-scraper]
        T[nextgensda/tiktok-scraper]
    end
    subgraph R2["Cloudflare R2 (or a local folder)"]
        RAW[raw/ Parquet<br/>+ run manifests]
        OPS[_ops/ dbt results<br/>logs/]
        MARTS[marts/ Parquet]
    end
    subgraph dbt["dbt + DuckDB (rebuilt from raw every run)"]
        STG[staging] --> INT[intermediate<br/>relevance, topics,<br/>features, sentiment] --> MART[marts: Q1-Q6<br/>+ ops models]
    end
    R & T -->|ingest, budget-capped| RAW --> STG
    MART -->|export| MARTS -->|snapshot / pull| DASH[Evidence dashboard<br/>GitHub Pages]
    MART -.->|run results| OPS
```

- **Ingestion** (`ingestion/launch_pulse/`): builds each Actor input from `config/`, estimates the worst-case
  cost and refuses to start above the cap, also sets Apify's `maxTotalChargeUsd`, and lands every item
  unchanged as Parquet with lineage columns plus a manifest per run.
- **Transform** (`transform/`): dbt on DuckDB, reading raw Parquet straight from R2. Staging parses and hashes
  usernames; intermediate filters to relevant content and tags topics, features and sentiment (VADER + a gaming
  lexicon, checked against a labelled evaluation set); marts answer the six questions.
- **Observability**: one `pipeline_run_id` across all layers, run manifests, published dbt results, freshness,
  volume-anomaly and row-reconciliation tests, a row funnel. See [`docs/observability.md`](docs/observability.md).
- **Dashboard** (`dashboard/`): Evidence on GitHub Pages, with the dbt docs and lineage graph at
  [`/dbt/`](https://0xlearner.github.io/launch-pulse/dbt/).

More in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/METRICS.md`](docs/METRICS.md).

## Quickstart (no accounts needed)

Needs [uv](https://docs.astral.sh/uv/) and, for the dashboard, Node 22.

```bash
make setup       # Python deps + pre-commit hooks
make demo        # dbt build on the committed, anonymised sample data
make dashboard   # build the dashboard from the committed snapshot (dashboard/build)
```

## Run it on your own data (or your own launch)

Fork the repo and add **your own** Apify token and Cloudflare R2 bucket. The scheduled pipeline stays off until
you opt in, and it runs on your account, never the maintainer's. Step by step, including how to point it at a
different game or product: **[`docs/FORKING.md`](docs/FORKING.md)**. What it costs:
**[`docs/COSTS.md`](docs/COSTS.md)** (about $0.15 a day on the smallest profile).

## Built with

- [**Reddit Scraper**](https://apify.com/nextgensda/reddit-scraper) (`nextgensda/reddit-scraper`): posts and
  comment threads from subreddits and site-wide search, date windows, de-duplicating monitor mode.
- [**TikTok Scraper**](https://apify.com/nextgensda/tiktok-scraper) (`nextgensda/tiktok-scraper`): videos by
  keyword or hashtag, comments, and engagement metrics you can re-collect to track over time.
- dbt, DuckDB, Cloudflare R2, Evidence, GitHub Actions.

## Repository layout

```
config/        project (what to track), budgets, Actor prices, backfill plan
ingestion/     the launch-pulse Python package and CLI (ingest, backfill, export, ...)
transform/     dbt project: staging → intermediate → marts, ops models, seeds, tests
dashboard/     Evidence site + committed data snapshot
sample_data/   anonymised fixture data for `make demo` and CI
docs/          architecture, metrics, costs, forking guide, ADRs
```

## License

MIT. Data collected from Reddit and TikTok is subject to their terms; the committed sample data is anonymised,
and the published dashboard shows aggregates only.
