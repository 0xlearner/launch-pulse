-- Q1 (time series): daily sentiment per platform and overall.
select
    created_date as date_day,
    coalesce(platform, 'all') as platform,
    any_value(days_from_launch) as days_from_launch,
    count(*) as n_content,
    count(*) filter (where is_scored) as n_scored,
    avg(sentiment_compound) as avg_compound,
    avg((sentiment_label = 'positive')::int) filter (where is_scored) as pct_positive,
    avg((sentiment_label = 'negative')::int) filter (where is_scored) as pct_negative,
    avg((sentiment_label = 'positive')::int - (sentiment_label = 'negative')::int) filter (where is_scored)
        as net_sentiment
from {{ ref('fct_content') }}
group by grouping sets ((created_date, platform), (created_date))
