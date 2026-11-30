---
title: "Q5: Which features people like"
sidebar_position: 6
---

{@partial "banner.md"}

Items that mention a game feature (keyword rules), ranked by net sentiment: share positive minus share negative.
Features with fewer than 20 scored mentions are left out of the chart.

```sql features
select
    feature_label as feature,
    mentions,
    n_scored,
    net_sentiment,
    pct_positive,
    pct_negative,
    is_reliable
from launch_pulse.fct_feature_sentiment
where platform = 'all'
order by net_sentiment desc
```

```sql features_reliable
select * from ${features} where is_reliable
```

<BarChart
    echartsOptions={{animation: false}}
    data={features_reliable}
    x=feature
    y=net_sentiment
    swapXY=true
    yFmt=pct0
    yAxisTitle="Net sentiment, both platforms"
    sort=false
/>

```sql by_platform
select
    any_value(feature_label) as feature,
    max(net_sentiment) filter (where platform = 'reddit') as reddit,
    max(n_scored) filter (where platform = 'reddit') as reddit_n,
    max(net_sentiment) filter (where platform = 'tiktok') as tiktok,
    max(n_scored) filter (where platform = 'tiktok') as tiktok_n,
    max(net_sentiment) filter (where platform = 'all') as both_platforms
from launch_pulse.fct_feature_sentiment
group by fct_feature_sentiment.feature
order by both_platforms desc
```

<DataTable data={by_platform} rows=all>
    <Column id=feature />
    <Column id=both_platforms title="Net, both" fmt=pct0 />
    <Column id=reddit title="Net, Reddit" fmt=pct0 />
    <Column id=reddit_n title="Reddit n" fmt=num0 />
    <Column id=tiktok title="Net, TikTok" fmt=pct0 />
    <Column id=tiktok_n title="TikTok n" fmt=num0 />
</DataTable>

Net sentiment of feature talk is positive almost everywhere: people mostly mention features they like.
Read the ranking, not the level.

{@partial "footer.md"}
