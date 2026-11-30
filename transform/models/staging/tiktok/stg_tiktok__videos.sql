with source as (
    select * from {{ source('raw_tiktok', 'video') }}
),

parsed as (
    select
        native_id as video_id,
        'tiktok:' || native_id as content_id,
        {{ j_str('url') }} as video_url,
        {{ j_str('desc') }} as description,
        cast(coalesce(
            try_cast(_raw -> '$.hashtags' as varchar[]), []
        ) as varchar[]) as hashtags,
        {{ hash_pii("_raw ->> '$.authorUniqueId'") }} as author_id,
        coalesce({{ j_bool('authorVerified') }}, false) as author_is_verified,
        {{ j_ts('createdAt') }} as created_at,
        {{ j_int('playCount') }} as play_count,
        {{ j_int('diggCount') }} as like_count,
        {{ j_int('commentCount') }} as comment_count,
        {{ j_int('shareCount') }} as share_count,
        {{ j_int('collectCount') }} as save_count,
        {{ j_int('repostCount') }} as repost_count,
        {{ j_dbl('videoDuration') }} as duration_s,
        {{ j_str('musicId') }} as music_id,
        coalesce({{ j_bool('musicOriginal') }}, false) as is_original_sound,
        coalesce({{ j_bool('isAd') }}, false) as is_ad,
        coalesce({{ j_str('searchQuery') }}, '#' || {{ j_str('hashtag') }}) as discovered_via,
        {{ lineage_columns() }}
    from source
    where native_id is not null
)

select
    *,
    count(*) over (partition by video_id) as observation_count,
    min(ingested_at) over (partition by video_id) as first_ingested_at
from parsed
{{ latest_observation('video_id') }}
