-- Row-count funnel for this build, raw → staging → intermediate → marts, per platform and content type.
-- Raw counts every observation; staging keeps one row per entity; intermediate drops out-of-scope rows;
-- marts keep relevant content only. A sudden drop at one step shows where data was lost.
with counts as (
    {% set raw = [('reddit', 'post', 'raw_reddit', 'post'), ('reddit', 'comment', 'raw_reddit', 'comment'),
                  ('tiktok', 'video', 'raw_tiktok', 'video'), ('tiktok', 'comment', 'raw_tiktok', 'comment')] %}
    {% for platform, ctype, src, tbl in raw %}
    select 1 as step, 'raw' as layer, '{{ src }}.{{ tbl }}' as node, '{{ platform }}' as platform,
        '{{ ctype }}' as content_type, count(*) as row_count
    from {{ source(src, tbl) }}
    union all
    {% endfor %}

    {% set stg = [('reddit', 'post', 'stg_reddit__posts'), ('reddit', 'comment', 'stg_reddit__comments'),
                  ('tiktok', 'video', 'stg_tiktok__videos'), ('tiktok', 'comment', 'stg_tiktok__comments')] %}
    {% for platform, ctype, model in stg %}
    select 2, 'staging', '{{ model }}', '{{ platform }}', '{{ ctype }}', count(*) from {{ ref(model) }}
    union all
    {% endfor %}

    select 3, 'intermediate', 'int_content__unified', platform, content_type, count(*)
    from {{ ref('int_content__unified') }} group by all
    union all
    select 4, 'intermediate', 'int_content__unified (relevant)', platform, content_type, count(*)
    from {{ ref('int_content__unified') }} where is_relevant group by all
    union all
    select 5, 'intermediate', 'int_content__unified (relevant, complete days)', platform, content_type, count(*)
    from {{ ref('int_content__unified') }} where is_relevant and not is_on_last_collection_day group by all
    union all
    select 6, 'marts', 'fct_content', platform, content_type, count(*)
    from {{ ref('fct_content') }} group by all
)

select
    step,
    layer,
    node,
    platform,
    content_type,
    row_count,
    row_count::double / nullif(lag(row_count) over (partition by platform, content_type order by step), 0)
        as share_of_previous_step,
    '{{ var("pipeline_run_id") }}' as pipeline_run_id,
    now() as measured_at
from counts
