{# Launch phase buckets used across marts (days relative to the `launch` event). #}
{% macro launch_phase(days_col) -%}
    case
        when {{ days_col }} < -30 then 'earlier'
        when {{ days_col }} < 0 then 'pre_launch_30d'
        when {{ days_col }} <= 3 then 'launch_week'
        when {{ days_col }} <= 30 then 'post_launch_30d'
        else 'later'
    end
{%- endmacro %}
