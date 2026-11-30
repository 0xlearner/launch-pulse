-- Q4 (b): for terms that emerge during the daily-collected period, which platform used them first?
-- lead_days > 0: Reddit first. Terms present at the start of the period are excluded (can't date them).
-- Period: launch onward, where both platforms were collected daily at similar volume. Before launch TikTok
-- has ~10x less data than Reddit, which would make almost every term look Reddit-first.
with daily_period as (
    select event_date as start_date from {{ ref('events') }} where event_id = 'launch'
),

tokens as (
    select c.platform, c.created_date, unnest(regexp_extract_all(lower(c.text), '[a-z][a-z0-9]{3,}')) as term
    from {{ ref('fct_content') }} as c
    where c.created_date >= (select start_date from daily_period)
),

firsts as (
    select
        term,
        min(created_date) filter (where platform = 'reddit') as first_reddit,
        min(created_date) filter (where platform = 'tiktok') as first_tiktok,
        count(*) filter (where platform = 'reddit') as n_reddit,
        count(*) filter (where platform = 'tiktok') as n_tiktok
    from tokens
    group by term
)

select
    term,
    first_reddit,
    first_tiktok,
    date_diff('day', first_reddit, first_tiktok) as lead_days,
    n_reddit,
    n_tiktok
from firsts
where n_reddit >= 5 and n_tiktok >= 5
  and least(first_reddit, first_tiktok) >= (select start_date + 3 from daily_period)
