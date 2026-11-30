---
title: GTA VI launch pulse
sidebar_position: 1
---

{@partial "banner.md"}

How did Reddit and TikTok react to the launch of GTA VI on 19 November 2026? Posts, comments and videos from
before the first trailer to today, scored for sentiment and tagged by topic and game feature.

```sql content
select
    sum(row_count) filter (where node = 'fct_content') as relevant_items,
    sum(row_count) filter (where node = 'fct_content' and platform = 'reddit') as reddit_items,
    sum(row_count) filter (where node = 'fct_content' and platform = 'tiktok') as tiktok_items
from launch_pulse.ops_layer_row_counts
```

```sql sentiment_shift
select
    max(net_sentiment) filter (where launch_phase = 'pre_launch_30d') as pre,
    max(net_sentiment) filter (where launch_phase = 'post_launch_30d') as post,
    max(net_sentiment) filter (where launch_phase = 'post_launch_30d')
        - max(net_sentiment) filter (where launch_phase = 'pre_launch_30d') as change
from launch_pulse.fct_launch_window_sentiment
where platform = 'reddit'
```

```sql spend
select sum(charged_cost_usd) as usd, count(*) as actor_runs from launch_pulse.ops_ingestion_runs
```

```sql top_feature
select feature_label as feature, net_sentiment
from launch_pulse.fct_feature_sentiment
where platform = 'all' and is_reliable
order by net_sentiment desc
limit 1
```

```sql bottom_feature
select feature_label as feature, net_sentiment
from launch_pulse.fct_feature_sentiment
where platform = 'all' and is_reliable
order by net_sentiment
limit 1
```

```sql engagement_leaders
select
    max(topic) filter (where sample_mode = 'latest') as latest_topic,
    max(plays_lift_vs_mode) filter (where sample_mode = 'latest') as latest_lift,
    max(topic) filter (where sample_mode = 'likes') as likes_topic,
    max(plays_lift_vs_mode) filter (where sample_mode = 'likes') as likes_lift
from (
    select *, row_number() over (partition by sample_mode order by plays_lift_vs_mode desc) as rn
    from launch_pulse.fct_tiktok_topic_engagement
    where is_reliable and topic != '(any)'
)
where rn = 1
```

```sql story_share
select
    max(topic_share) filter (where launch_phase = 'pre_launch_30d') as pre,
    max(topic_share) filter (where launch_phase = 'post_launch_30d') as post
from launch_pulse.fct_topic_share_by_phase
where platform = 'all' and topic = 'story'
```

<BigValue data={content} value=relevant_items title="Posts, comments and videos" fmt=num0 />
<BigValue data={sentiment_shift} value=post title="Reddit net sentiment, 30 days after launch" fmt=pct0 comparison=change comparisonTitle="vs 30 days before" comparisonFmt=pct0 />
<BigValue data={story_share} value=post title="Share talking about the story, after launch" fmt=pct0 comparison=pre comparisonTitle="before launch" comparisonDelta=false comparisonFmt=pct0 />
<BigValue data={spend} value=usd title="Apify cost of the whole dataset" fmt=usd2 />

## Six questions

1. **[Did sentiment change after launch?](/sentiment)** Reddit's net sentiment went from <Value data={sentiment_shift} column=pre fmt=pct0 /> before launch to <Value data={sentiment_shift} column=post fmt=pct0 /> after: a mild dip, not a backlash. The confidence intervals overlap.
2. **[What do people talk about?](/topics)** The story took over after launch, and bug reports grew.
3. **[Which topics drive TikTok engagement?](/tiktok-engagement)** Among the newest videos, <Value data={engagement_leaders} column=latest_topic /> videos get <Value data={engagement_leaders} column=latest_lift fmt='0.0"×"' /> the typical plays; among the most-liked, <Value data={engagement_leaders} column=likes_topic /> videos lead (<Value data={engagement_leaders} column=likes_lift fmt='0.0"×"' />). Gameplay clips get a small fraction.
4. **[Does Reddit predict TikTok?](/reddit-vs-tiktok)** Not answerable yet: too few overlapping days.
5. **[Which features do people like?](/features)** The most positive is <Value data={top_feature} column=feature /> (net <Value data={top_feature} column=net_sentiment fmt=pct0 />), the least is <Value data={bottom_feature} column=feature /> (net <Value data={bottom_feature} column=net_sentiment fmt=pct0 />).
6. **[How fast does attention fade?](/attention-decay)** On Reddit it halves within about two days after a trailer
   or delay, and about six days after launch.

The dataset covers <Value data={content} column=reddit_items fmt=num0 /> Reddit posts and comments and <Value data={content} column=tiktok_items fmt=num0 /> TikTok videos and comments, collected in <Value data={spend} column=actor_runs /> Actor runs.

How it was collected and what it can't tell you: [Methodology](/methodology). How the pipeline is doing: [Pipeline health](/pipeline-health) · [dbt docs and lineage](/dbt/index.html).

{@partial "footer.md"}
