-- Q6 (curves): daily relevant-content volume around each event, for plotting decay curves.
select
    e.event_id,
    c.platform,
    date_diff('day', e.event_date, c.created_date) as day_offset,
    count(*) as volume
from {{ ref('dim_events') }} as e
inner join {{ ref('fct_content') }} as c
    on c.created_date between e.event_date - 3 and e.event_date + 30
group by all
