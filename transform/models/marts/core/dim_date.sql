-- Calendar spanning all relevant content, with launch-relative day and the nearest preceding event.
with bounds as (
    select min(created_date) as lo, max(created_date) as hi from {{ ref('fct_content') }}
),

days as (
    select unnest(generate_series(lo, hi, interval 1 day))::date as date_day from bounds
)

select
    d.date_day,
    date_diff('day', (select max(event_date) from {{ ref('events') }} where event_id = 'launch'), d.date_day)
        as days_from_launch,
    {% set launch_date = "(select max(event_date) from " ~ ref('events') ~ " where event_id = 'launch')" %}
    {{ launch_phase("date_diff('day', " ~ launch_date ~ ", d.date_day)") }}
        as launch_phase,
    (
        select arg_max(e.event_id, e.event_date) from {{ ref('events') }} as e where e.event_date <= d.date_day
    ) as last_event_id,
    date_trunc('week', d.date_day)::date as week_start
from days as d
