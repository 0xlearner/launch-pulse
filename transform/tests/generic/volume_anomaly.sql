{#
  Flags a sudden drop (or spike) in volume: the latest day's value vs the median of the previous
  `lookback_days` days, per group. Needs `min_history_days` earlier days, so a new series never fails.
    date_column   day (or timestamp, truncated to day) of each row
    value_column  summed per day; omit to count rows
    group_by      list of columns to compare separately (e.g. [source])
    min_ratio / max_ratio   allowed band, as a multiple of the median
#}
{% test volume_anomaly(model, date_column, value_column=none, group_by=[], lookback_days=7,
                       min_history_days=3, min_ratio=0.3, max_ratio=5.0) %}
{% set groups = group_by | join(', ') %}
with daily as (
    select
        {% if groups %}{{ groups }},{% endif %}
        ({{ date_column }})::date as day,
        {% if value_column %}sum({{ value_column }}){% else %}count(*){% endif %}::double as volume
    from {{ model }}
    group by all
),

ranked as (
    select *, max(day) over ({% if groups %}partition by {{ groups }}{% endif %}) as latest_day
    from daily
),

latest as (
    select * from ranked where day = latest_day
),

history as (
    select
        {% if groups %}{{ groups }},{% endif %}
        median(volume) as median_volume,
        count(*) as history_days
    from ranked
    where day < latest_day and day >= latest_day - interval {{ lookback_days }} day
    group by all
)

select
    l.*,
    h.median_volume,
    h.history_days,
    l.volume / nullif(h.median_volume, 0) as ratio
from latest as l
join history as h {% if groups %}using ({{ groups }}){% else %}on true{% endif %}
where h.history_days >= {{ min_history_days }}
  and (l.volume < {{ min_ratio }} * h.median_volume or l.volume > {{ max_ratio }} * h.median_volume)
{% endtest %}
