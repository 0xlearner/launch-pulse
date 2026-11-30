-- One row per Actor run: the latest manifest wins (re-adopted runs get a newer, corrected manifest).
with manifests as (
    select json as m from {{ source('raw_ops', 'manifests') }}
),

parsed as (
    select
        coalesce(m ->> '$.apify_run.run_id', 'norun-' || (m ->> '$.input_hash')) as apify_run_id,
        m ->> '$.pipeline_run_id' as pipeline_run_id,
        m ->> '$.project_id' as project_id,
        m ->> '$.source' as source,
        m ->> '$.mode' as collection_mode,
        m ->> '$.actor_id' as actor_id,
        m ->> '$.budget_profile' as budget_profile,
        m ->> '$.status' as status,
        m ->> '$.error' as error,
        m ->> '$.apify_run.status_message' as status_message,
        try_cast(m ->> '$.rows_total' as bigint) as rows_total,
        m -> '$.rows_by_entity' as rows_by_entity,
        try_cast(m ->> '$.estimated_cost_usd' as double) as estimated_cost_usd,
        try_cast(m ->> '$.charged_cost_usd' as double) as charged_cost_usd,
        try_cast(m ->> '$.platform_usage_usd' as double) as platform_usage_usd,
        try_cast(m ->> '$.duration_secs' as double) as duration_secs,
        try_cast(m ->> '$.apify_run.started_at' as timestamptz) as started_at,
        try_cast(m ->> '$.apify_run.finished_at' as timestamptz) as finished_at,
        try_cast(m ->> '$.written_at' as timestamptz) as written_at,
        m ->> '$.input_hash' as input_hash,
        m ->> '$.labels.backfill_plan' as backfill_plan,
        m ->> '$.labels.step_id' as collection_step,
        coalesce(m ->> '$.input.sortBy', m ->> '$.input.searchSort') as sort_mode,
        try_cast(m ->> '$.input.postedWithinDays' as integer) as posted_within_days,
        coalesce(try_cast(m ->> '$.labels.adopted' as boolean), false) as was_adopted
    from manifests
)

select *
from parsed
qualify row_number() over (partition by apify_run_id order by written_at desc) = 1
