---
title: "Q2: What people talk about"
sidebar_position: 3
---

{@partial "banner.md"}

Every item is tagged with the topics its text mentions (keyword rules, an item can have several). The **share**
of a topic is the fraction of relevant items in that period that mention it.

<ButtonGroup name=platform>
    <ButtonGroupItem valueLabel="Both" value="all" default />
    <ButtonGroupItem valueLabel="Reddit" value="reddit" />
    <ButtonGroupItem valueLabel="TikTok" value="tiktok" />
</ButtonGroup>

```sql by_phase
select
    topic,
    case launch_phase
        when 'earlier' then '1 · Earlier'
        when 'pre_launch_30d' then '2 · 30 days before'
        when 'launch_week' then '3 · Launch week'
        when 'post_launch_30d' then '4 · After launch week'
        else '5 · ' || launch_phase
    end as phase,
    topic_share,
    n_topic,
    n_content
from launch_pulse.fct_topic_share_by_phase
where platform = '${inputs.platform}'
order by phase, topic
```

## Topic share by phase

<Heatmap
    data={by_phase}
    x=phase
    y=topic
    value=topic_share
    valueFmt=pct1
    xSort=phase
/>

<DataTable data={by_phase} rows=10>
    <Column id=topic />
    <Column id=phase />
    <Column id=topic_share title="Share" fmt=pct1 />
    <Column id=n_topic title="Items with topic" fmt=num0 />
    <Column id=n_content title="All items" fmt=num0 />
</DataTable>

## One topic over time

```sql topics
select distinct topic from launch_pulse.fct_topic_share_by_phase order by topic
```

<Dropdown name=topic data={topics} value=topic defaultValue="story" />

```sql topic_daily
select
    date_day,
    case platform when 'reddit' then 'Reddit' else 'TikTok' end as platform,
    sum(n_topic) over w::double / nullif(sum(n_content) over w, 0) as share_7d
from launch_pulse.fct_daily_topic_share
where topic = '${inputs.topic.value}'
  and platform in ('reddit', 'tiktok')
  and date_day >= (select event_date - interval 45 day from launch_pulse.dim_events where event_id = 'launch')
window w as (partition by platform order by date_day range between interval 6 days preceding and current row)
order by date_day
```

```sql launch
select event_date from launch_pulse.dim_events where event_id = 'launch'
```

<LineChart
    echartsOptions={{animation: false}}
    data={topic_daily}
    x=date_day
    y=share_7d
    series=platform
    yFmt=pct0
    yAxisTitle="Share of items (7-day)"
    seriesColors={{"Reddit": "primary", "TikTok": "accent"}}
>
    <ReferenceLine data={launch} x=event_date label="Launch" hideValue=true />
</LineChart>

{@partial "footer.md"}
