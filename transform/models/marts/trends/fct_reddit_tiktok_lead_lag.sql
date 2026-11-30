-- Q4 (a): does Reddit topic share lead TikTok's? Pearson correlation between Reddit's daily topic share
-- on day d and TikTok's on day d + lag, for lags -7…+7. A positive best lag means Reddit moves first.
-- Only days both platforms were collected daily are used (launch -30 onward). A lead indicator, not causation.
{% set max_lag = 7 %}
with share as (
    select date_day, platform, topic, topic_share, n_content
    from {{ ref('fct_daily_topic_share') }}
    where date_day >= (select event_date - 30 from {{ ref('events') }} where event_id = 'launch')
      and n_content >= 5
),

reddit as (select * from share where platform = 'reddit'),

tiktok as (select * from share where platform = 'tiktok'),

lags as (select unnest(range(-{{ max_lag }}, {{ max_lag }} + 1)) as lag_days)

select
    r.topic,
    l.lag_days,
    count(*) as n_days,
    case when isnan(corr(r.topic_share, t.topic_share)) then null
        else corr(r.topic_share, t.topic_share) end as correlation
from reddit as r
cross join lags as l
inner join tiktok as t
    on t.topic = r.topic and t.date_day = r.date_day + l.lag_days::int
group by r.topic, l.lag_days
having count(*) >= 7
