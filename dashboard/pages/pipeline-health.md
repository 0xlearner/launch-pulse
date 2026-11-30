---
title: Pipeline health
sidebar_position: 8
---

{@partial "banner.md"}

Every layer records its runs under one pipeline run id: Apify Actor runs (ingestion), dbt builds (transform)
and the export. Figures below are as of the snapshot.

```sql freshness
select
    case platform when 'reddit' then 'Reddit' else 'TikTok' end as platform,
    content_type,
    last_ingested_at,
    newest_content_at,
    hours_since_ingest,
    freshness_status,
    runs,
    raw_rows
from launch_pulse.ops_source_freshness
order by platform, content_type
```

```sql runs_summary
select
    count(*) as actor_runs,
    count(*) filter (where status = 'succeeded') as succeeded,
    count(*) filter (where status = 'partial') as partial,
    count(*) filter (where status = 'failed') as failed,
    sum(rows_reported) as rows,
    sum(charged_cost_usd) as usd,
    count(*) filter (where status in ('succeeded', 'partial') and rows_in_raw <> rows_reported) as mismatches
from launch_pulse.ops_ingestion_runs
```

```sql last_build
select
    count(*) filter (where status = 'pass') as passed,
    count(*) as tests,
    count(*) filter (where status = 'pass')::double / count(*) as pass_rate
from launch_pulse.ops_dbt_test_results
where invocation_id = (
    select invocation_id from launch_pulse.ops_dbt_test_results
    where command = 'build' order by invocation_started_at desc limit 1
)
```

<BigValue data={runs_summary} value=actor_runs title="Apify Actor runs" />
<BigValue data={runs_summary} value=rows title="Rows collected" fmt=num0 />
<BigValue data={runs_summary} value=usd title="Charged by the Actors" fmt=usd2 />
<BigValue data={runs_summary} value=mismatches title="Runs with missing rows" />
<BigValue data={last_build} value=pass_rate title="dbt tests passing (last build)" fmt=pct0 />

## Freshness

Warn after 36 hours without new data, error after 72. A frozen snapshot is expected to go stale.

<DataTable data={freshness} rows=all>
    <Column id=platform />
    <Column id=content_type title="Type" />
    <Column id=last_ingested_at title="Last landed" fmt="yyyy-mm-dd H:MM" />
    <Column id=newest_content_at title="Newest item" fmt="yyyy-mm-dd H:MM" />
    <Column id=freshness_status title="Status at snapshot" />
    <Column id=runs title="Runs" />
    <Column id=raw_rows title="Raw rows" fmt=num0 />
</DataTable>

## Rows through the layers

Raw keeps every observation. Staging keeps one row per post, comment or video. Intermediate drops
out-of-scope rows and then off-topic ones. The marts keep what is relevant.

```sql funnel
select
    case platform when 'reddit' then 'Reddit' else 'TikTok' end as platform,
    content_type,
    layer,
    node,
    row_count,
    share_of_previous_step
from launch_pulse.ops_layer_row_counts
order by platform, content_type, step
```

<DataTable data={funnel} rows=all groupBy=platform subtotals=false>
    <Column id=content_type title="Type" />
    <Column id=node title="Step" />
    <Column id=row_count title="Rows" fmt=num0 />
    <Column id=share_of_previous_step title="Kept from previous step" fmt=pct0 />
</DataTable>

## Actor runs

```sql runs
select
    coalesce(started_at, finished_at) as started_at,
    source,
    collection_mode,
    collection_step,
    sort_mode,
    status,
    rows_reported,
    estimated_cost_usd,
    charged_cost_usd,
    duration_secs / 60 as minutes
from launch_pulse.ops_ingestion_runs
order by started_at desc
```

<DataTable data={runs} rows=10>
    <Column id=started_at title="Started" fmt="yyyy-mm-dd" />
    <Column id=source />
    <Column id=collection_step title="Step" />
    <Column id=sort_mode title="Sort" />
    <Column id=status />
    <Column id=rows_reported title="Rows" fmt=num0 />
    <Column id=estimated_cost_usd title="Max est." fmt='$0.00' />
    <Column id=charged_cost_usd title="Charged" fmt='$0.000' />
</DataTable>

## Pipeline runs

```sql health
select
    started_at,
    pipeline_run_id,
    coalesce(collection_modes, 'dbt only') as what,
    actor_runs,
    rows_ingested,
    charged_cost_usd,
    dbt_tests,
    dbt_tests_failed,
    health_status
from launch_pulse.ops_pipeline_health
order by started_at desc
```

<DataTable data={health} rows=10>
    <Column id=started_at title="Started" fmt="yyyy-mm-dd H:MM" />
    <Column id=pipeline_run_id title="Run id" />
    <Column id=what title="Modes" />
    <Column id=actor_runs title="Actor runs" />
    <Column id=rows_ingested title="Rows" fmt=num0 />
    <Column id=health_status title="Health" />
</DataTable>

The first backfill attempt shows as failed: its Actor runs stopped when an access token expired. The rows they
had already delivered were kept, and the missing windows were collected again.

## Slowest dbt models (last build)

```sql slowest
select node_name, layer, materialized, execution_time_s
from launch_pulse.ops_dbt_model_runs
where invocation_id = (
    select invocation_id from launch_pulse.ops_dbt_model_runs
    where command = 'build' order by invocation_started_at desc limit 1
)
order by execution_time_s desc
limit 8
```

<BarChart echartsOptions={{animation: false}} data={slowest} x=node_name y=execution_time_s swapXY=true yAxisTitle="Seconds" yFmt='0.0' sort=false />

Full model and column documentation with the lineage graph: [dbt docs](/dbt/index.html).

{@partial "footer.md"}
