-- Q3: which topics drive TikTok engagement. Medians and p90 because virality is heavy-tailed.
-- Compared *within* a sampling mode: "most liked" searches return far bigger videos than "latest" ones,
-- so mixing them would compare collection methods instead of topics.
with videos as (
    select *, coalesce(sort_mode, 'daily') as sample_mode
    from {{ ref('fct_content') }}
    where platform = 'tiktok' and content_type = 'video' and plays is not null
),

tagged as (
    select t.topic, v.*
    from {{ ref('int_content__topics') }} as t
    inner join videos as v using (content_id)
    union all
    select '(any)' as topic, v.* from videos as v
),

mode_baseline as (
    select sample_mode, median(plays) as mode_median_plays from videos group by 1
)

select
    t.sample_mode,
    t.topic,
    count(*) as n_videos,
    median(t.plays) as median_plays,
    quantile_cont(t.plays, 0.9) as p90_plays,
    median(t.likes) as median_likes,
    median(t.shares) as median_shares,
    median(t.engagement_rate) as median_engagement_rate,
    avg(t.sentiment_compound) as avg_compound,
    median(t.plays) / nullif(any_value(b.mode_median_plays), 0) as plays_lift_vs_mode,
    count(*) >= 15 as is_reliable
from tagged as t
inner join mode_baseline as b using (sample_mode)
group by t.sample_mode, t.topic
