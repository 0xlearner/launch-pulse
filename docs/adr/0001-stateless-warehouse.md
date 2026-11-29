# ADR 0001: Stateless warehouse, full rebuild from immutable raw

- **Status:** Accepted (2026-11-29)

## Context
GitHub Actions runners are ephemeral. Keeping a DuckDB database file between runs would mean downloading and uploading it
from R2 every time, with risks of lost writes, corruption and concurrent-writer conflicts. The data volume is small
(tens to hundreds of MB of Parquet).

## Decision
- Raw data is **append-only, immutable Parquet** in R2 (or `./data` locally), Hive-partitioned by source, entity, date and run.
- Every pipeline run **rebuilds** the dbt project from raw into an in-runner DuckDB database.
- Marts are exported as Parquet to `marts/` (R2) and are what the dashboard reads.

## Consequences
- Idempotent and replayable. Fixing a bug in a model fixes all history on the next run.
- No incremental-model complexity at this scale. Revisit if a full build takes more than about 5 minutes.
- Raw needs de-duplication in staging/intermediate, because the same post can arrive in several runs.
