# ADR 0002: Fork-safe GitHub Actions; upstream never calls Apify

- **Status:** Accepted (2026-11-29)

## Context
The repo is public and markets the nextgensda Apify Actors. The maintainer's Apify account may only be used for manual
development and testing, with an approved one-off budget of at most $5 for the backfill plus a few dollars of tests.
Anyone who forks the repo must be able to run the pipeline on **their own** accounts.

## Decision
- The upstream repository has **no `APIFY_TOKEN` secret**. Owner-account runs happen only locally from `.env`, and each run
  writes a manifest (run ID, item counts, cost) so the spend is auditable.
- `ci.yml` uses only committed fixtures in `sample_data/`. It needs no secrets, so it is safe on PRs from forks.
- `pipeline.yml` (schedule + manual) runs only when the repo variable `PIPELINE_ENABLED == 'true'` **and** the `APIFY_TOKEN` secret is
  present. Otherwise a guard job exits cleanly with a notice.
- Every run is capped: a budget profile, a pre-run cost estimate, and `maxTotalChargeUsd` on each Actor run.
- Least privilege: `permissions: contents: read`, actions pinned by SHA, `concurrency`, `timeout-minutes`.

## Consequences
- GitHub doesn't copy secrets or variables to forks, so a fork does nothing until its owner deliberately opts in.
- The upstream dashboard is built from a frozen showcase snapshot, labelled as such.
