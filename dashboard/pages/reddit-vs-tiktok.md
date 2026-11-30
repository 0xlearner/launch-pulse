---
title: "Q4: Does Reddit predict TikTok?"
sidebar_position: 5
---

{@partial "banner.md"}

<Alert status=warning>
<b>Not answerable yet.</b> Only about two weeks of days have dense data on both platforms, and the best lag flips
direction from topic to topic. The scheduled pipeline adds a day of data per run, so this page becomes useful
after a few weeks of daily collection.
</Alert>

For each topic, the daily share on Reddit on day *d* is correlated with the daily share on TikTok on day
*d + lag*. A peak at a **positive lag** would mean Reddit moves first. Days before launch are excluded because
TikTok has too little data there.

```sql topics
select distinct topic from launch_pulse.fct_reddit_tiktok_lead_lag where topic is not null order by topic
```

<Dropdown name=topic data={topics} value=topic defaultValue="story" />

```sql lags
select lag_days, correlation, n_days
from launch_pulse.fct_reddit_tiktok_lead_lag
where topic = '${inputs.topic.value}'
order by lag_days
```

<BarChart
    echartsOptions={{animation: false}}
    data={lags}
    x=lag_days
    y=correlation
    xAxisTitle="Lag in days (positive = Reddit first)"
    yAxisTitle="Correlation"
    yFmt='0.00'
    yMin=-1
    yMax=1
/>

<DataTable data={lags} rows=all>
    <Column id=lag_days title="Lag (days)" />
    <Column id=correlation fmt='0.00' />
    <Column id=n_days title="Overlapping days" />
</DataTable>

## New terms: where do they appear first?

Words that were new after launch and later common on both platforms, with the day each platform first used them.

```sql terms
select term, first_reddit, first_tiktok, lead_days, n_reddit, n_tiktok
from launch_pulse.fct_term_emergence
where term is not null
order by lead_days desc
```

<DataTable data={terms} rows=all emptySet=pass emptyMessage="No term qualifies yet.">
    <Column id=term />
    <Column id=first_reddit title="First on Reddit" />
    <Column id=first_tiktok title="First on TikTok" />
    <Column id=lead_days title="Reddit lead (days)" />
    <Column id=n_reddit title="Reddit uses" />
    <Column id=n_tiktok title="TikTok uses" />
</DataTable>

{@partial "footer.md"}
