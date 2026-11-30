-- content × game feature, multi-label (Lucia, Vice City/Leonida, driving, police…).
with patterns as (
    select feature, pattern from {{ ref('feature_keywords') }}
)

select distinct
    c.content_id,
    c.platform,
    c.content_type,
    c.created_date,
    p.feature
from {{ ref('int_content__unified') }} as c
inner join patterns as p
    on regexp_matches(lower(c.text), p.pattern)
