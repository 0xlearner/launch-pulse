-- Analysis-ready content: relevant rows only (excluding each platform's incomplete last collection day),
-- with sentiment, launch phase and engagement.
select
    u.content_id,
    u.platform,
    u.content_type,
    u.parent_content_id,
    u.community,
    u.author_id,
    u.created_at,
    u.created_date,
    u.days_from_launch,
    {{ launch_phase('u.days_from_launch') }} as launch_phase,
    u.text,
    u.text_length,
    u.likes,
    u.replies,
    u.plays,
    u.shares,
    case
        when u.platform = 'tiktok' and u.content_type = 'video' and u.plays > 0
            then (coalesce(u.likes, 0) + coalesce(u.replies, 0) + coalesce(u.shares, 0))::double / u.plays
    end as engagement_rate,
    s.sentiment_compound,
    s.sentiment_label,
    coalesce(s.is_scored, false) as is_scored,
    u.discovered_via,
    u.collection_mode,
    r.collection_step,
    r.sort_mode,
    u.apify_run_id,
    u.pipeline_run_id
from {{ ref('int_content__unified') }} as u
left join {{ ref('int_content__sentiment') }} as s using (content_id)
left join {{ ref('stg_ops__ingestion_runs') }} as r using (apify_run_id)
where u.is_relevant and not u.is_on_last_collection_day
