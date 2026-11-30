{# Salted, one-way pseudonym for user identifiers. The salt (PII_SALT) is a secret, so known usernames
   can't be hashed to find their rows. Null/[deleted] stay null.
   The column is parenthesised: DuckDB binds `->>` looser than `||`. #}
{% macro hash_pii(column) -%}
    case
        when ({{ column }}) is null or ({{ column }}) in ('', '[deleted]', '[removed]') then null
        else 'u_' || left(sha256('{{ env_var("PII_SALT", "") }}' || ':' || ({{ column }})), 16)
    end
{%- endmacro %}
