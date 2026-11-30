---
title: "Q3: Which topics drive TikTok engagement"
sidebar_position: 4
---

{@partial "banner.md"}

TikTok search returns different videos depending on how it is sorted, so topics are compared **within one
sampling mode** only: the median plays of videos on a topic, divided by the median plays of every video
collected the same way. 1× means a typical video. Topics with fewer than 15 videos are shown in grey: treat
them as anecdotes.

<ButtonGroup name=mode>
    <ButtonGroupItem valueLabel="Newest videos (launch period)" value="latest" default />
    <ButtonGroupItem valueLabel="Most-liked videos" value="likes" />
</ButtonGroup>

```sql engagement
select
    topic,
    n_videos,
    plays_lift_vs_mode,
    median_plays,
    p90_plays,
    median_likes,
    median_engagement_rate,
    avg_compound,
    is_reliable
from launch_pulse.fct_tiktok_topic_engagement
where sample_mode = '${inputs.mode}' and topic != '(any)'
order by plays_lift_vs_mode desc
```

```sql engagement_chart
select
    topic,
    plays_lift_vs_mode,
    case when is_reliable then '15+ videos' else 'Fewer than 15 videos' end as sample_size
from ${engagement}
order by plays_lift_vs_mode desc
```

<BarChart
    echartsOptions={{animation: false}}
    data={engagement_chart}
    x=topic
    y=plays_lift_vs_mode
    series=sample_size
    swapXY=true
    sort=false
    yFmt='0.0"×"'
    yAxisTitle="Median plays vs a typical video (1× = typical)"
    seriesColors={{"15+ videos": "primary", "Fewer than 15 videos": ["#b9b8b2", "#6b6a64"]}}
/>

<DataTable data={engagement} rows=all>
    <Column id=topic />
    <Column id=n_videos title="Videos" fmt=num0 />
    <Column id=plays_lift_vs_mode title="Plays vs typical" fmt='0.00"×"' />
    <Column id=median_plays title="Median plays" fmt=num0 />
    <Column id=p90_plays title="90th pct plays" fmt=num0 />
    <Column id=median_engagement_rate title="Median engagement rate" fmt=pct1 />
    <Column id=is_reliable title="15+ videos" />
</DataTable>

Engagement rate = (likes + comments + shares) / plays. Medians, because a few viral videos dominate any average.

{@partial "footer.md"}
