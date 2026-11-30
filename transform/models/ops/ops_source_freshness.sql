-- How current each raw source is: last landing time, newest content, and a status using the same
-- thresholds as the dbt source freshness check (vars freshness_warn_hours / freshness_error_hours).
with raw as (
    {% set raw = [('reddit', 'post', 'raw_reddit', 'post'), ('reddit', 'comment', 'raw_reddit', 'comment'),
                  ('tiktok', 'video', 'raw_tiktok', 'video'), ('tiktok', 'comment', 'raw_tiktok', 'comment')] %}
    {% for platform, ctype, src, tbl in raw %}
    select
        '{{ platform }}' as platform,
        '{{ ctype }}' as content_type,
        max(_ingested_at) as last_ingested_at,
        count(distinct _apify_run_id) as runs,
        count(*) as raw_rows
    from {{ source(src, tbl) }}
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

newest as (
    select platform, content_type, max(created_at) as newest_content_at
    from {{ ref('int_content__unified') }}
    group by all
)

select
    r.platform,
    r.content_type,
    r.last_ingested_at,
    n.newest_content_at,
    r.runs,
    r.raw_rows,
    date_diff('minute', r.last_ingested_at, now()) / 60.0 as hours_since_ingest,
    case
        when date_diff('minute', r.last_ingested_at, now()) / 60.0 > {{ var('freshness_error_hours') }} then 'error'
        when date_diff('minute', r.last_ingested_at, now()) / 60.0 > {{ var('freshness_warn_hours') }} then 'warn'
        else 'pass'
    end as freshness_status,
    now() as checked_at
from raw as r
left join newest as n using (platform, content_type)
