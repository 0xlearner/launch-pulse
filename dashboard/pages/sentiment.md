---
title: "Q1: Sentiment before and after launch"
sidebar_position: 2
---

{@partial "banner.md"}

**Net sentiment** is the share of positive items minus the share of negative ones (−100% to +100%). Items are
scored with VADER plus a gaming lexicon. Only English text that is about the game is scored.

```sql window
select
    case platform when 'reddit' then 'Reddit' when 'tiktok' then 'TikTok' else 'Both' end as platform,
    case launch_phase
        when 'pre_launch_30d' then '30 days before'
        when 'launch_week' then 'Launch week'
        when 'post_launch_30d' then 'After launch week'
    end as phase,
    phase_order,
    n_scored,
    net_sentiment,
    net_sentiment_ci_low,
    net_sentiment_ci_high,
    pct_positive,
    pct_negative,
    avg_compound
from launch_pulse.fct_launch_window_sentiment
order by platform, phase_order
```

## Net sentiment by launch phase

```sql window_platforms
select * from ${window} where platform != 'Both'
```

<BarChart
    echartsOptions={{animation: false}}
    data={window_platforms}
    x=phase
    y=net_sentiment
    series=platform
    type=grouped
    sort=false
    yFmt=pct0
    yAxisTitle="Net sentiment"
    seriesColors={{"Reddit": "primary", "TikTok": "accent"}}
/>

<DataTable data={window} rows=all>
    <Column id=platform />
    <Column id=phase />
    <Column id=n_scored title="Items scored" fmt=num0 />
    <Column id=net_sentiment title="Net sentiment" fmt=pct1 />
    <Column id=net_sentiment_ci_low title="95% CI low" fmt=pct1 />
    <Column id=net_sentiment_ci_high title="95% CI high" fmt=pct1 />
    <Column id=pct_positive title="Positive" fmt=pct0 />
    <Column id=pct_negative title="Negative" fmt=pct0 />
</DataTable>

On Reddit the dip after launch week is smaller than the uncertainty around it: the intervals overlap. TikTok
had few relevant items before launch, so its "before" figure is the least certain number on this page.

## Daily trend around launch

7-day rolling net sentiment, weighted by the number of scored items. The line marks launch day.

```sql daily
select
    date_day,
    case platform when 'reddit' then 'Reddit' else 'TikTok' end as platform,
    n_scored,
    sum(net_sentiment * n_scored) over w / nullif(sum(n_scored) over w, 0) as net_sentiment_7d
from launch_pulse.fct_daily_sentiment
where platform in ('reddit', 'tiktok') and days_from_launch between -45 and 60
window w as (partition by platform order by date_day range between interval 6 days preceding and current row)
order by date_day
```

```sql launch
select event_date from launch_pulse.dim_events where event_id = 'launch'
```

<LineChart
    echartsOptions={{animation: false}}
    data={daily}
    x=date_day
    y=net_sentiment_7d
    series=platform
    yFmt=pct0
    yAxisTitle="Net sentiment (7-day)"
    seriesColors={{"Reddit": "primary", "TikTok": "accent"}}
>
    <ReferenceLine data={launch} x=event_date label="Launch" hideValue=true />
</LineChart>

Items scored per day, for scale:

<BarChart
    echartsOptions={{animation: false}}
    data={daily}
    x=date_day
    y=n_scored
    series=platform
    yAxisTitle="Items scored"
    seriesColors={{"Reddit": "primary", "TikTok": "accent"}}
>
    <ReferenceLine data={launch} x=event_date hideValue=true />
</BarChart>

{@partial "footer.md"}
