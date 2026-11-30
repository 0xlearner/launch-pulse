-- One row per Apify Actor run, reconciled against what actually landed in the raw layer.
with raw_rows as (
    {% for src, tbl in [('raw_reddit', 'post'), ('raw_reddit', 'comment'), ('raw_tiktok', 'video'), ('raw_tiktok', 'comment')] %}
    select _apify_run_id as apify_run_id, count(*) as n from {{ source(src, tbl) }} group by 1
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

landed as (
    select apify_run_id, sum(n) as rows_in_raw from raw_rows group by 1
)

select
    r.apify_run_id,
    r.pipeline_run_id,
    r.source,
    r.collection_mode,
    r.collection_step,
    r.backfill_plan,
    r.sort_mode,
    r.status,
    r.status in ('succeeded', 'empty') as is_success,
    r.status_message,
    r.error,
    r.was_adopted,
    coalesce(r.started_at, r.written_at)::date as run_date,
    r.started_at,
    r.finished_at,
    r.duration_secs,
    r.rows_total as rows_reported,
    coalesce(l.rows_in_raw, 0) as rows_in_raw,
    r.estimated_cost_usd,
    r.charged_cost_usd,
    r.platform_usage_usd,
    r.charged_cost_usd - r.estimated_cost_usd as cost_vs_estimate_usd,
    case when r.rows_total > 0 then 1000 * r.charged_cost_usd / r.rows_total end as charged_usd_per_1k_rows
from {{ ref('stg_ops__ingestion_runs') }} as r
left join landed as l using (apify_run_id)
