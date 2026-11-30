-- Every observation of every video: the grain for engagement-over-time (attention decay, Q6).
select
    native_id as video_id,
    'tiktok:' || native_id as content_id,
    _ingested_at as observed_at,
    {{ j_int('playCount') }} as play_count,
    {{ j_int('diggCount') }} as like_count,
    {{ j_int('commentCount') }} as comment_count,
    {{ j_int('shareCount') }} as share_count,
    {{ j_int('collectCount') }} as save_count,
    {{ j_int('repostCount') }} as repost_count,
    {{ lineage_columns() }}
from {{ source('raw_tiktok', 'video') }}
where native_id is not null
