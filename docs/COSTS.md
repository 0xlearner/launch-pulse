# Costs

Three services are involved. Only Apify costs money in practice.

| Service | What it is used for | Cost |
|---|---|---|
| Apify | The two Actors that collect the data | Pay per result (below) |
| Cloudflare R2 | Raw data, manifests, dbt results, exports | Free tier: 10 GB stored, 1M writes and 10M reads a month, no egress fees. The GTA VI project uses 2.6 MB |
| GitHub Actions + Pages | CI, the daily pipeline, the dashboard | Free for public repositories |

## Apify Actor prices

Both Actors are pay-per-event: you pay per run start and per item returned. The prices below are the ones the
pipeline uses for its estimates (`config/actors.yml`, checked 2026-11-29). The Actor pages are authoritative,
including whether platform usage is billed on top.

| Actor | Run start | Per item |
|---|---|---|
| [Reddit Scraper](https://apify.com/nextgensda/reddit-scraper) | $0.001 per GB of run memory (1 GB here) | post $0.001 · comment $0.0004 |
| [TikTok Scraper](https://apify.com/nextgensda/tiktok-scraper) | $0.001 per GB (256 MB here) | video $0.00018 · comment $0.00006 |

## What the GTA VI case actually cost

From the run manifests (`ops_ingestion_runs`), as of 30 Nov 2026:

| Source | Mode | Actor runs | Items | Charged | Per 1,000 items | Worst-case estimate |
|---|---|---|---|---|---|---|
| Reddit | backfill | 13 | 3,832 | $2.01 | $0.53 | $6.85 |
| TikTok | backfill | 6 | 949 | $0.11 | $0.11 | $1.39 |
| Reddit | fixture | 1 | 45 | $0.02 | $0.41 | $0.04 |
| TikTok | fixture | 1 | 60 | $0.01 | $0.13 | $0.01 |
| **Total** | | **21** | **4,886** | **$2.15** | | **$8.29** |

Comments are most of the volume, and Reddit comments cost about twice as much per item as TikTok videos.
Actual charges came to about a quarter of the worst-case estimates: the estimate assumes every requested
item is found, and older date windows return far fewer.

## Running it daily

Worst-case estimates from `make ingest-dry` (daily collection plus re-collecting known TikTok videos):

| Profile (`config/budgets.yml`) | Per run | Per day | Per 30 days |
|---|---|---|---|
| `tiny` (60 Reddit posts, 100 comments, 200 TikTok videos, 200 comments) | Reddit ≈ $0.10, TikTok ≈ $0.05, re-collect ≈ $0.01 | ≤ $0.16 | ≤ $4.85 |
| `standard` (300 posts, 1,500 comments, 1,000 videos, 2,000 comments) | Reddit ≈ $0.90, TikTok ≈ $0.30, re-collect ≈ $0.04 | ≤ $1.24 | ≤ $37 |

Expect less in practice, for the same reason as the backfill.

## Guards

- **Before a run:** the worst-case cost is computed from the exact Actor input. A run above `MAX_RUN_COST_USD`
  (default $0.25) is not started. For `standard`, raise it to about $1.00 (the largest run is Reddit at about $0.90).
- **During a run:** Apify's `maxTotalChargeUsd` is set on every run (the larger of the cap and $0.50, Apify's
  minimum), so an Actor stops charging at the cap.
- **Backfills:** a plan has a total budget and a per-run budget. Spend of earlier steps counts against the
  total, and steps that already succeeded are skipped on a rerun.
- **After a run:** each manifest records estimated and charged cost. The dashboard's
  [pipeline health](https://0xlearner.github.io/launch-pulse/pipeline-health) page sums them.
