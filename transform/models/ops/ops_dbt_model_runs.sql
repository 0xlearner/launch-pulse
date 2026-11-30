-- One row per model/seed per dbt invocation: status, duration and rows written, for trend and slowest-model views.
select
    invocation_id,
    pipeline_run_id,
    command,
    target_name,
    invocation_started_at,
    unique_id,
    resource_type,
    name as node_name,
    layer,
    materialized,
    status,
    execution_time_s,
    started_at,
    completed_at,
    message
from {{ ref('stg_ops__dbt_node_results') }}
where resource_type in ('model', 'seed', 'snapshot')
