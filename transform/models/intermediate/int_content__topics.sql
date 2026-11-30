-- content × topic, multi-label: one row per topic whose keyword pattern matches the text.
with patterns as (
    select topic, pattern from {{ ref('topic_keywords') }}
)

select distinct
    c.content_id,
    c.platform,
    c.content_type,
    c.created_date,
    p.topic
from {{ ref('int_content__unified') }} as c
inner join patterns as p
    on regexp_matches(lower(c.text), p.pattern)
