{# Timestamps must not be in the future (allowing small clock skew). Catches epoch/unit parsing bugs. #}
{% test not_future_dated(model, column_name, tolerance_hours=1) %}
select {{ column_name }}
from {{ model }}
where {{ column_name }} > now() + interval {{ tolerance_hours }} hour
{% endtest %}
