with source as (
    select * from {{ source('raw_tiktok', 'comment') }}
),

parsed as (
    select
        native_id as comment_id,
        'tiktok:' || native_id as content_id,
        {{ j_str('awemeId') }} as video_id,
        'tiktok:' || {{ j_str('awemeId') }} as parent_content_id,
        nullif({{ j_str('replyId') }}, '0') as reply_to_comment_id,
        {{ j_str('text') }} as body,
        {{ j_str('language') }} as language,
        {{ hash_pii("_raw ->> '$.authorUniqueId'") }} as author_id,
        {{ j_int('diggCount') }} as like_count,
        {{ j_int('replyCount') }} as reply_count,
        coalesce({{ j_bool('isPinned') }}, false) as is_pinned,
        coalesce({{ j_bool('authorDigged') }}, false) as is_liked_by_creator,
        {{ j_ts('createdAt') }} as created_at,
        {{ lineage_columns() }}
    from source
    where native_id is not null
)

select
    *,
    count(*) over (partition by comment_id) as observation_count,
    min(ingested_at) over (partition by comment_id) as first_ingested_at
from parsed
{{ latest_observation('comment_id') }}
