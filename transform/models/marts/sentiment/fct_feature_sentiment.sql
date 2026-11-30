-- Q5: which game features get the most positive and negative conversation.
with base as (
    select f.feature, c.*
    from {{ ref('int_content__features') }} as f
    inner join {{ ref('fct_content') }} as c using (content_id)
)

select
    feature,
    any_value(coalesce(l.feature_label, feature)) as feature_label,
    coalesce(platform, 'all') as platform,
    count(*) as mentions,
    count(*) filter (where is_scored) as n_scored,
    avg(sentiment_compound) as avg_compound,
    avg((sentiment_label = 'positive')::int) filter (where is_scored) as pct_positive,
    avg((sentiment_label = 'negative')::int) filter (where is_scored) as pct_negative,
    avg((sentiment_label = 'positive')::int - (sentiment_label = 'negative')::int) filter (where is_scored)
        as net_sentiment,
    count(*) filter (where is_scored) >= 20 as is_reliable
from base
left join {{ ref('feature_labels') }} as l using (feature)
group by grouping sets ((feature, platform), (feature))
