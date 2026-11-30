with source as (
    select * from {{ source('raw_reddit', 'post') }}
),

parsed as (
    select
        native_id as post_id,
        'reddit:' || native_id as content_id,
        {{ j_str('subreddit') }} as subreddit,
        {{ j_str('title') }} as title,
        {{ j_str('selftext') }} as body,
        {{ hash_pii("_raw ->> '$.author'") }} as author_id,
        {{ j_int('score') }} as score,
        {{ j_dbl('upvote_ratio') }} as upvote_ratio,
        {{ j_int('num_comments') }} as num_comments,
        {{ j_ts('created_at') }} as created_at,
        {{ j_str('permalink') }} as permalink,
        {{ j_str('url') }} as link_url,
        {{ j_str('domain') }} as link_domain,
        {{ j_str('flair') }} as flair,
        {{ j_str('post_hint') }} as post_hint,
        coalesce({{ j_bool('is_self') }}, false) as is_self,
        coalesce({{ j_bool('is_video') }}, false) as is_video,
        coalesce({{ j_bool('over_18') }}, false) as is_nsfw,
        coalesce({{ j_bool('spoiler') }}, false) as is_spoiler,
        coalesce({{ j_bool('stickied') }}, false) as is_stickied,
        {{ j_str('source') }} as discovered_via,
        {{ lineage_columns() }}
    from source
    where native_id is not null
)

select
    *,
    count(*) over (partition by post_id) as observation_count,
    min(ingested_at) over (partition by post_id) as first_ingested_at
from parsed
{{ latest_observation('post_id') }}
