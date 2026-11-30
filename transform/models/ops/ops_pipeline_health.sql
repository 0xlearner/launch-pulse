-- One row per pipeline run (one id shared by ingestion, dbt and export): what ingestion collected and
-- spent, how the dbt build went, and an overall status. Ingestion-only runs (e.g. backfill steps) and
-- dbt-only runs (local rebuilds) appear too.
with ingestion as (
    select
        pipeline_run_id,
        min(started_at) as ingestion_started_at,
        max(finished_at) as ingestion_finished_at,
        count(*) as actor_runs,
        count(*) filter (where status = 'succeeded') as actor_runs_succeeded,
        count(*) filter (where status = 'partial') as actor_runs_partial,
        count(*) filter (where status = 'empty') as actor_runs_empty,
        count(*) filter (where status = 'failed') as actor_runs_failed,
        sum(rows_reported) as rows_ingested,
        count(*) filter (where status in ('succeeded', 'partial') and rows_in_raw <> rows_reported)
            as runs_with_row_mismatch,
        sum(charged_cost_usd) as charged_cost_usd,
        sum(estimated_cost_usd) as estimated_cost_usd,
        string_agg(distinct collection_mode, ',') as collection_modes
    from {{ ref('ops_ingestion_runs') }}
    group by 1
),

-- the last dbt build of each pipeline run
builds as (
    select *
    from {{ ref('stg_ops__dbt_node_results') }}
    where command = 'build'
    qualify dense_rank() over (partition by pipeline_run_id order by invocation_started_at desc) = 1
),

dbt as (
    select
        pipeline_run_id,
        any_value(invocation_id) as dbt_invocation_id,
        min(invocation_started_at) as dbt_started_at,
        max(completed_at) as dbt_finished_at,
        count(*) filter (where resource_type in ('model', 'seed')) as dbt_nodes_built,
        count(*) filter (where resource_type in ('model', 'seed') and status = 'error') as dbt_nodes_errored,
        count(*) filter (where status = 'skipped') as dbt_nodes_skipped,
        count(*) filter (where resource_type = 'test') as dbt_tests,
        count(*) filter (where resource_type = 'test' and status = 'pass') as dbt_tests_passed,
        count(*) filter (where resource_type = 'test' and status = 'warn') as dbt_tests_warned,
        count(*) filter (where resource_type = 'test' and status in ('fail', 'error')) as dbt_tests_failed
    from builds
    group by 1
)

select
    pipeline_run_id,
    coalesce(i.ingestion_started_at, d.dbt_started_at) as started_at,
    greatest(i.ingestion_finished_at, d.dbt_finished_at) as finished_at,
    i.collection_modes,
    coalesce(i.actor_runs, 0) as actor_runs,
    coalesce(i.actor_runs_succeeded, 0) as actor_runs_succeeded,
    coalesce(i.actor_runs_partial, 0) as actor_runs_partial,
    coalesce(i.actor_runs_empty, 0) as actor_runs_empty,
    coalesce(i.actor_runs_failed, 0) as actor_runs_failed,
    coalesce(i.rows_ingested, 0) as rows_ingested,
    coalesce(i.runs_with_row_mismatch, 0) as runs_with_row_mismatch,
    coalesce(i.charged_cost_usd, 0) as charged_cost_usd,
    coalesce(i.estimated_cost_usd, 0) as estimated_cost_usd,
    d.dbt_invocation_id,
    d.dbt_nodes_built,
    d.dbt_nodes_errored,
    d.dbt_nodes_skipped,
    d.dbt_tests,
    d.dbt_tests_passed,
    d.dbt_tests_warned,
    d.dbt_tests_failed,
    case
        when coalesce(i.actor_runs_failed, 0) > 0 or coalesce(d.dbt_nodes_errored, 0) > 0
            or coalesce(d.dbt_tests_failed, 0) > 0 then 'failed'
        when coalesce(i.actor_runs_partial, 0) > 0 or coalesce(i.runs_with_row_mismatch, 0) > 0
            or coalesce(d.dbt_tests_warned, 0) > 0 or coalesce(d.dbt_nodes_skipped, 0) > 0 then 'degraded'
        else 'healthy'
    end as health_status
from ingestion as i
full outer join dbt as d using (pipeline_run_id)
