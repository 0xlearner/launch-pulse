# launch-pulse

**Track how the internet reacts to a launch, from Reddit and TikTok to dbt and DuckDB to a static dashboard.**
Flagship case study: **Grand Theft Auto VI** (launched 19 Nov 2026).

> 🚧 Work in progress. Architecture decisions live in [`docs/adr/`](docs/adr/).

## Questions it answers
1. How did public sentiment change before and after launch?
2. Are people discussing gameplay, bugs, graphics, story, pricing or performance?
3. Which topics generate the most engagement on TikTok?
4. Does Reddit discussion lead TikTok trends?
5. Which features generate the most positive and negative conversation?
6. How quickly does attention decay after a major update?

## Stack
Apify Actors (ingestion) · Cloudflare R2 (storage) · DuckDB + dbt (transform) · GitHub Actions (CI and an opt-in schedule) ·
Evidence.dev on GitHub Pages (dashboard)

Every layer logs and records its runs under one `pipeline_run_id`, so any number can be traced back to
the Apify runs behind it. See [`docs/observability.md`](docs/observability.md).

## Powered by
- [nextgensda/reddit-scraper](https://apify.com/nextgensda/reddit-scraper): posts, comment threads, search, date filters, de-duplicating monitor mode
- [nextgensda/tiktok-scraper](https://apify.com/nextgensda/tiktok-scraper): videos, hashtags, keyword search, comments, engagement metrics

## Quickstart (no accounts needed)
```bash
make setup
make demo     # runs the dbt pipeline on the committed sample data
```

## Run it on your own data
Fork the repo, add **your own** Apify token and (optionally) Cloudflare R2 credentials, then enable the pipeline.
The full guide is coming in `docs/FORKING.md`. This repo never runs scheduled jobs on the maintainer's account.

## License
MIT
