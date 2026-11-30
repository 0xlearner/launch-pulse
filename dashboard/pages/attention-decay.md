---
title: "Q6: How fast attention fades"
sidebar_position: 7
---

{@partial "banner.md"}

Daily volume of relevant items around each event, as a share of the peak after the event (days before it can
exceed 100%). **Half-life** is the number of days until volume first drops below half that peak.

```sql events
select e.event_id, e.description, e.event_date
from launch_pulse.dim_events as e
where e.event_id in (select event_id from launch_pulse.fct_attention_decay)
order by e.event_date desc
```

<Dropdown name=event data={events} value=event_id label=description defaultValue="launch" />

```sql curve
select
    d.day_offset,
    case d.platform when 'reddit' then 'Reddit' else 'TikTok' end as platform,
    d.volume,
    d.volume::double / nullif(a.peak_volume, 0) as share_of_peak
from launch_pulse.fct_attention_decay_daily as d
join launch_pulse.fct_attention_decay as a using (event_id, platform)
where d.event_id = '${inputs.event.value}'
order by d.day_offset
```

<LineChart
    echartsOptions={{animation: false}}
    data={curve}
    x=day_offset
    y=share_of_peak
    series=platform
    yFmt=pct0
    xAxisTitle="Days after the event"
    yAxisTitle="Volume, share of peak"
    markers=true
    seriesColors={{"Reddit": "primary", "TikTok": "accent"}}
>
    <ReferenceLine y=0.5 label="Half of peak" hideValue=true />
</LineChart>

```sql half_lives
select
    a.event_id,
    e.description,
    case a.platform when 'reddit' then 'Reddit' else 'TikTok' end as platform,
    a.peak_volume,
    a.half_life_days,
    a.fitted_half_life_days,
    a.observed_days,
    a.is_confounded
from launch_pulse.fct_attention_decay as a
join launch_pulse.dim_events as e using (event_id)
order by e.event_date, a.platform
```

<DataTable data={half_lives} rows=all>
    <Column id=description title="Event" />
    <Column id=platform />
    <Column id=half_life_days title="Half-life (days)" />
    <Column id=observed_days title="Days seen" />
    <Column id=is_confounded title="Overlaps another event" />
</DataTable>

When another event follows within a week (the first delay and Trailer 2, the pre-launch patches and launch),
the curve measures both, so those rows are flagged. Older events were collected through "top" listings, which
favour the biggest posts. Their curves are a sample of what stayed visible. TikTok's launch curve keeps
rising because its launch-period videos come from a newest-first search, which favours the most recent days:
it has no half-life yet.

{@partial "footer.md"}
