-- Q2 (time series): share of relevant content per day that touches each topic (multi-label, so shares
-- across topics can add up to more than 1).
with totals as (
    select created_date, platform, count(*) as n_content
    from {{ ref('fct_content') }}
    group by all
),

topic_counts as (
    select c.created_date, c.platform, t.topic, count(*) as n_topic
    from {{ ref('int_content__topics') }} as t
    inner join {{ ref('fct_content') }} as c using (content_id)
    group by all
)

select
    t.created_date as date_day,
    t.platform,
    tp.topic,
    coalesce(tc.n_topic, 0) as n_topic,
    t.n_content,
    coalesce(tc.n_topic, 0)::double / t.n_content as topic_share
from totals as t
cross join (select distinct topic from {{ ref('topic_keywords') }}) as tp
left join topic_counts as tc
    on t.created_date = tc.created_date and t.platform = tc.platform and tp.topic = tc.topic
