-- One row per data test per dbt invocation: what it checks, outcome and failing-row count.
select
    invocation_id,
    pipeline_run_id,
    command,
    target_name,
    invocation_started_at,
    unique_id,
    name as test_node_name,
    test_name,
    split_part(tested_node, '.', 3) as tested_model,
    tested_column,
    severity,
    status,
    failures,
    execution_time_s,
    message
from {{ ref('stg_ops__dbt_node_results') }}
where resource_type = 'test'
