{# Typed accessors for the `_raw` JSON column of the raw layer. #}
{% macro j_str(path) -%} nullif(_raw ->> '$.{{ path }}', '') {%- endmacro %}
{% macro j_int(path) -%} try_cast(_raw ->> '$.{{ path }}' as bigint) {%- endmacro %}
{% macro j_dbl(path) -%} try_cast(_raw ->> '$.{{ path }}' as double) {%- endmacro %}
{% macro j_bool(path) -%} try_cast(_raw ->> '$.{{ path }}' as boolean) {%- endmacro %}
{% macro j_ts(path) -%} try_cast(_raw ->> '$.{{ path }}' as timestamptz) {%- endmacro %}

{# Lineage columns carried from raw into every staging model. #}
{% macro lineage_columns() -%}
    _apify_run_id as apify_run_id,
    _pipeline_run_id as pipeline_run_id,
    _collection_mode as collection_mode,
    _input_hash as input_hash,
    _ingested_at as ingested_at
{%- endmacro %}

{# Keep the latest observation of each entity; also expose how often and since when it was seen. #}
{% macro latest_observation(key) -%}
    qualify row_number() over (partition by {{ key }} order by ingested_at desc, apify_run_id desc) = 1
{%- endmacro %}
