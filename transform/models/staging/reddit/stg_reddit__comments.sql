with source as (
    select * from {{ source('raw_reddit', 'comment') }}
),

parsed as (
    select
        native_id as comment_id,
        'reddit:' || native_id as content_id,
        {{ j_str('post_id') }} as post_id,
        {{ j_str('post_title') }} as post_title,
        'reddit:' || {{ j_str('post_id') }} as parent_content_id,
        {{ j_str('parent_id') }} as parent_fullname,
        {{ j_int('depth') }} as depth,
        {{ j_str('subreddit') }} as subreddit,
        {{ j_str('body') }} as body,
        {{ hash_pii("_raw ->> '$.author'") }} as author_id,
        {{ j_int('score') }} as score,
        coalesce({{ j_bool('is_submitter') }}, false) as is_submitter,
        {{ j_ts('created_at') }} as created_at,
        {{ j_str('permalink') }} as permalink,
        {{ j_str('source') }} as discovered_via,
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
