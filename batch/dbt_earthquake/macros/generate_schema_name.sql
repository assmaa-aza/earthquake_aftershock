{# Utilise exactement le schéma du profil (ANALYTICS) au lieu de ANALYTICS_<custom> #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ target.schema }}
{%- endmacro %}
