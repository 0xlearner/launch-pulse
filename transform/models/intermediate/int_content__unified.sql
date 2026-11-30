-- One row per piece of content (post, comment, video, comment) from every platform, in one schema.
-- This is the spine every analysis model builds on.
with reddit_posts as (
    select
        content_id, 'reddit' as platform, 'post' as content_type, cast(null as varchar) as parent_content_id,
        concat_ws(E'\n', title, body) as text, cast(null as varchar) as context_text,
        created_at, author_id, subreddit as community,
        cast(null as varchar) as language,
        score as likes, num_comments as replies, cast(null as bigint) as plays, cast(null as bigint) as shares,
        discovered_via, collection_mode, apify_run_id, pipeline_run_id, ingested_at, observation_count
    from {{ ref('stg_reddit__posts') }}
),

reddit_comments as (
    select
        content_id, 'reddit', 'comment', parent_content_id,
        body, post_title, created_at, author_id, subreddit,
        null,
        score, null, null, null,
        discovered_via, collection_mode, apify_run_id, pipeline_run_id, ingested_at, observation_count
    from {{ ref('stg_reddit__comments') }}
),

tiktok_videos as (
    select
        content_id, 'tiktok', 'video', null,
        description, array_to_string(hashtags, ' '), created_at, author_id, null,
        null,
        like_count, comment_count, play_count, share_count,
        discovered_via, collection_mode, apify_run_id, pipeline_run_id, ingested_at, observation_count
    from {{ ref('stg_tiktok__videos') }}
),

tiktok_comments as (
    select
        content_id, 'tiktok', 'comment', parent_content_id,
        body, null, created_at, author_id, null,
        language,
        like_count, reply_count, null, null,
        null, collection_mode, apify_run_id, pipeline_run_id, ingested_at, observation_count
    from {{ ref('stg_tiktok__comments') }}
),

unioned as (
    select * from reddit_posts
    union all
    select * from reddit_comments
    union all
    select * from tiktok_videos
    union all
    select * from tiktok_comments
),

own_relevance as (
    select
        *,
        regexp_matches(lower(coalesce(community, '')), '{{ var("relevance_community_pattern") }}')
        or regexp_matches(
            lower(coalesce(text, '') || ' ' || coalesce(context_text, '')), '{{ var("relevance_pattern") }}'
        ) as is_relevant_own
    from unioned
)

select
    c.* exclude (is_relevant_own, context_text),
    c.is_relevant_own or coalesce(p.is_relevant_own, false) as is_relevant,
    c.created_at::date as created_date,
    date_diff('day', (select max(event_date) from {{ ref('events') }} where event_id = 'launch'), c.created_at::date)
        as days_from_launch,
    length(coalesce(c.text, '')) as text_length,
    -- The day of a platform's latest collection run is incomplete, and newest-first runs (sort new/latest,
    -- capped) over-sample it. Marts leave it out until a later run completes it.
    c.created_at::date >= max(c.ingested_at::date) over (partition by c.platform) as is_on_last_collection_day
from own_relevance as c
left join own_relevance as p
    on c.parent_content_id = p.content_id
where c.created_at >= cast('{{ var("min_created_at") }}' as timestamptz)
