-- One row per dbt node per invocation, from the results earlier builds published to storage
-- (`launch-pulse publish-dbt-artifacts`). The current build's results are published after it finishes,
-- so this always shows history up to the previous build. Empty (not failing) before the first publish.
{% set pattern = lp_raw_root() ~ '/_ops/dbt_runs/project=' ~ lp_project_id() ~ '/*/*.parquet' %}

{% if lp_files_exist(pattern) %}
select
    invocation_id,
    pipeline_run_id,
    command,
    target_name,
    dbt_version,
    invocation_started_at,
    generated_at,
    unique_id,
    resource_type,
    name,
    layer,
    materialized,
    status,
    execution_time_s,
    started_at,
    completed_at,
    rows_affected,
    failures,
    message,
    test_name,
    tested_node,
    tested_column,
    severity
from read_parquet('{{ pattern }}', union_by_name = true)
{% else %}
select
    null::varchar as invocation_id,
    null::varchar as pipeline_run_id,
    null::varchar as command,
    null::varchar as target_name,
    null::varchar as dbt_version,
    null::timestamptz as invocation_started_at,
    null::timestamptz as generated_at,
    null::varchar as unique_id,
    null::varchar as resource_type,
    null::varchar as name,
    null::varchar as layer,
    null::varchar as materialized,
    null::varchar as status,
    null::double as execution_time_s,
    null::timestamptz as started_at,
    null::timestamptz as completed_at,
    null::bigint as rows_affected,
    null::bigint as failures,
    null::varchar as message,
    null::varchar as test_name,
    null::varchar as tested_node,
    null::varchar as tested_column,
    null::varchar as severity
where false
{% endif %}
