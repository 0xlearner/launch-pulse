-- Q6: how quickly attention decays after an event. Daily relevant-content volume from the event day:
-- peak (within 7 days), half-life (first day after the peak at ≤ 50% of it) and the exponential decay
-- rate from a log-linear fit over the 14 days after the peak. Older events were collected through
-- top-post listings in fixed windows, so their volumes are relative (not a census) and curves stop at
-- `observed_days`. `is_confounded`: another event in the 7 days after (it would prop up the curve, e.g. trailer 2 after delay 1).
with daily as (
    select e.event_id, e.event_date, c.platform, date_diff('day', e.event_date, c.created_date) as day_offset,
        count(*) as volume
    from {{ ref('dim_events') }} as e
    inner join {{ ref('fct_content') }} as c
        on c.created_date between e.event_date and e.event_date + 30
    group by all
),

peaks as (
    select event_id, platform, arg_max(day_offset, volume) as peak_day, max(volume) as peak_volume
    from daily where day_offset <= 7
    group by all
),

half as (
    select d.event_id, d.platform, min(d.day_offset) as half_life_day
    from daily as d inner join peaks as p using (event_id, platform)
    where d.day_offset > p.peak_day and d.volume <= 0.5 * p.peak_volume
    group by all
),

fit as (
    select d.event_id, d.platform,
        -regr_slope(ln(d.volume), d.day_offset) as decay_rate_per_day,
        regr_r2(ln(d.volume), d.day_offset) as fit_r2,
        count(*) as fit_days
    from daily as d inner join peaks as p using (event_id, platform)
    where d.day_offset between p.peak_day and p.peak_day + 14
    group by all
)

select
    p.event_id,
    e.event_date,
    e.event_type,
    p.platform,
    p.peak_day,
    p.peak_volume,
    h.half_life_day - p.peak_day as half_life_days,
    f.decay_rate_per_day,
    case when f.decay_rate_per_day > 0 and not isnan(f.decay_rate_per_day) then ln(2) / f.decay_rate_per_day end
        as fitted_half_life_days,
    f.fit_r2,
    f.fit_days,
    (select sum(volume) from daily as d where d.event_id = p.event_id and d.platform = p.platform) as total_volume_30d,
    (select max(day_offset) from daily as d where d.event_id = p.event_id and d.platform = p.platform)
        as observed_days,
    exists (
        select 1 from {{ ref('dim_events') }} as o
        where o.event_id != p.event_id and o.event_date > e.event_date and o.event_date <= e.event_date + 7
    ) as is_confounded
from peaks as p
inner join {{ ref('dim_events') }} as e using (event_id)
left join half as h using (event_id, platform)
left join fit as f using (event_id, platform)
