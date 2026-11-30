# Run launch-pulse on your own accounts

The upstream repository never calls Apify on a schedule (see [ADR 0002](adr/0002-fork-safe-actions.md)). A fork
does nothing until you opt in, and then everything runs on **your** Apify account and **your** R2 bucket.

You need:

- an [Apify](https://apify.com) account (the free plan is enough for the `tiny` profile, see [COSTS.md](COSTS.md))
- a Cloudflare account with R2 enabled (the free tier is plenty)
- locally: [uv](https://docs.astral.sh/uv/), and Node 22 for the dashboard

## 1. Fork and try it locally

```bash
git clone https://github.com/<you>/launch-pulse && cd launch-pulse
make setup
make demo            # dbt on the committed sample data: no accounts needed
cp .env.example .env
```

GitHub disables Actions on new forks: open the **Actions** tab and enable workflows. `ci` runs on every push and
pull request and needs no secrets.

## 2. Storage: a Cloudflare R2 bucket

1. Cloudflare dashboard → **R2** → **Create bucket** (e.g. `launch-pulse`). Note your **account ID**.
2. **R2 → Manage API tokens → Create API token**: permission **Object Read & Write**, limited to that bucket.
   Copy the access key ID and secret.
3. In `.env`: `STORAGE_BACKEND=r2`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`.
4. `make check-storage` writes, reads and deletes a test object, and checks that DuckDB can read the bucket.

Local-only works too (`STORAGE_BACKEND=local`, data in `./data`), but GitHub Actions needs R2: a runner's disk
is wiped after each job.

## 3. Apify

Locally, either set `APIFY_TOKEN` in `.env` or run `apify login` once (the token is then read from the Apify
CLI; set `APIFY_CLI` if your global CLI is older than 1.14). Then:

```bash
make ingest-dry                 # prints the exact Actor inputs and the worst-case cost: no Apify calls
make ingest                     # one daily collection run on your account (about $0.15 on `tiny`)
make transform                  # dbt build on your R2 data, then publishes the run's results
make snapshot dashboard         # refresh the dashboard snapshot and build the site
```

Set a random `PII_SALT` in `.env` before your first run (`python -c "import secrets; print(secrets.token_hex(32))"`).
Usernames are hashed with it in dbt. Keep it secret and keep it stable, or hashes change between runs.

## 4. History (optional, one-off)

The scheduled pipeline collects from today onward. To load the past, write a backfill plan (see
`config/backfill/gta6.yml`: one Reddit date window per event, TikTok in slices) and run it locally:

```bash
uv run launch-pulse backfill --plan config/backfill/<yours>.yml --dry-run   # steps + worst-case total
uv run launch-pulse backfill --plan config/backfill/<yours>.yml
```

The plan's `max_total_usd` and `max_run_usd` are enforced before each run, and a rerun skips steps that already
succeeded. The GTA VI backfill cost $2.12 against a worst case of $8.24.

## 5. Turn on the schedule

Repository **Settings → Secrets and variables → Actions**:

| Name | Kind | Required | Value |
|---|---|---|---|
| `APIFY_TOKEN` | secret | yes | Your Apify API token (Console → Settings → API & Integrations) |
| `R2_ACCOUNT_ID` | secret | yes | Cloudflare account ID |
| `R2_ACCESS_KEY_ID` | secret | yes | R2 token access key |
| `R2_SECRET_ACCESS_KEY` | secret | yes | R2 token secret |
| `PII_SALT` | secret | yes | The same salt as in your `.env` |
| `R2_BUCKET` | variable | yes | Bucket name |
| `PIPELINE_ENABLED` | variable | yes | `true` turns the schedule on. Delete it or set anything else to stop |
| `BUDGET_PROFILE` | variable | no | `tiny` (default) or `standard` (`config/budgets.yml`) |
| `MAX_RUN_COST_USD` | variable | no | Per-run cap, default `0.25`. Raise it for `standard` (about `1.00`) |
| `PROJECT_CONFIG` | variable | no | Default `config/projects/gta6.yml` |
| `PROJECT_ID` | variable | no | `project_id` from that file, default `gta6` |
| `PAGES_ENABLED` | variable | no | `true` lets your fork deploy the dashboard to GitHub Pages |
| `DASHBOARD_FROM_R2` | variable | no | `true` builds the dashboard from your latest export in R2 (daily) instead of the committed snapshot |

Then **Actions → pipeline → Run workflow** with *dry run* ticked. The log shows the Actor inputs and the cost
estimate. Untick it for a real run. After that it runs daily at 06:17 UTC: ingest (new posts, plus re-collecting
known TikTok videos for engagement over time) → dbt build → source freshness → export to R2, with a summary
on the run page.

For the dashboard: **Settings → Pages → Source: GitHub Actions**, set `PAGES_ENABLED=true` (and
`DASHBOARD_FROM_R2=true` for live data), then run the `pages` workflow. It serves from
`https://<you>.github.io/<repo name>/`.

## 6. Track a different launch

Everything specific to GTA VI is configuration:

| What | Where |
|---|---|
| Searches, communities, hashtags, launch date | `config/projects/<yours>.yml` (copy `gta6.yml`), then set `PROJECT_CONFIG` and `PROJECT_ID` |
| Event calendar (must include a `launch` event) | `transform/seeds/events.csv` |
| Relevance (what counts as "about the launch") | `relevance_pattern`, `relevance_community_pattern` in `transform/dbt_project.yml` |
| Topics and features | `transform/seeds/topic_keywords.csv`, `feature_keywords.csv`, `feature_labels.csv` |
| Domain words that sentiment misreads | `transform/seeds/sentiment_lexicon_overrides.csv` |
| Sentiment check | `transform/seeds/sentiment_gold.csv`: relabel about 200 of your own texts, so the accuracy test measures your domain |
| History | `config/backfill/<yours>.yml` |
| Dashboard wording | `dashboard/pages/*.md` (the numbers are queries; the title and the overview text mention GTA VI) |

Run `make demo` after changing seeds or vars: the tests catch most mistakes (unknown features, missing launch
event, broken patterns).

## Stopping

Set `PIPELINE_ENABLED` to anything but `true`, or disable the `pipeline` workflow. Nothing else calls Apify.
Data in R2 stays until you delete the bucket.
