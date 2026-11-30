select
    event_id,
    event_date,
    event_type,
    description,
    confidence,
    date_diff('day', (select max(event_date) from {{ ref('events') }} where event_id = 'launch'), event_date)
        as days_from_launch
from {{ ref('events') }}
