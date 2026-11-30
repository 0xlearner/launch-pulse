-- Q2: what people discuss (gameplay, bugs, graphics, story, pricing, performance…) per launch phase.
with base as (
    select c.content_id, c.platform, c.launch_phase from {{ ref('fct_content') }} as c
),

totals as (
    select coalesce(platform, 'all') as platform, launch_phase, count(*) as n_content
    from base group by grouping sets ((platform, launch_phase), (launch_phase))
),

topic_counts as (
    select coalesce(b.platform, 'all') as platform, b.launch_phase, t.topic, count(*) as n_topic
    from {{ ref('int_content__topics') }} as t
    inner join base as b using (content_id)
    group by grouping sets ((b.platform, b.launch_phase, t.topic), (b.launch_phase, t.topic))
)

select
    tc.platform,
    tc.launch_phase,
    tc.topic,
    tc.n_topic,
    t.n_content,
    tc.n_topic::double / t.n_content as topic_share
from topic_counts as tc
inner join totals as t using (platform, launch_phase)
