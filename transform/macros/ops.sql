{# Root of the landed data (local dir or r2://bucket) and the project, as used by sources.yml. #}
{% macro lp_raw_root() -%} {{ env_var('LP_RAW_ROOT', 'sample_data') }} {%- endmacro %}
{% macro lp_project_id() -%} {{ env_var('LP_PROJECT_ID', 'gta6') }} {%- endmacro %}

{# True when at least one file matches `pattern`. Lets a model read an optional history (e.g. earlier
   dbt runs) without failing on a fresh fork where nothing has been written yet. #}
{% macro lp_files_exist(pattern) -%}
    {%- if not execute -%}{{ return(false) }}{%- endif -%}
    {%- set result = run_query("select count(*) from glob('" ~ pattern ~ "')") -%}
    {{ return(result.columns[0].values()[0] > 0) }}
{%- endmacro %}
