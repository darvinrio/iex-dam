-- Grouped distinct-value bound, e.g. "exactly 33 canonical states per delivery
-- date". Like rows_per_group_between, the group spine comes from the model so a
-- group with zero distinct values is reported rather than skipped.
--
-- Attached in _silver.yml, e.g.:
--   - distinct_per_group_between:
--       arguments:
--         group_by_columns: [delivery_date]
--         column_name: state_canonical
--         min_count: 33
--         max_count: 33

{% test distinct_per_group_between(model, group_by_columns, column_name, min_count, max_count=none) %}

{%- set groups = group_by_columns | join(', ') -%}
{%- set groups_g = namespace(value='') -%}
{%- for column in group_by_columns -%}
    {%- set groups_g.value = groups_g.value ~ 'g.' ~ column ~ (', ' if not loop.last else '') -%}
{%- endfor -%}
{%- set join_on = namespace(value='') -%}
{%- for column in group_by_columns %}
    {%- set join_on.value = join_on.value ~ ' g.' ~ column ~ ' = c.' ~ column -%}
    {%- if not loop.last %}{% set join_on.value = join_on.value ~ ' and' %}{% endif -%}
{%- endfor -%}

with groups as (

    select distinct {{ groups }}
    from {{ model }}

),

counts as (

    select {{ groups }}, count(distinct {{ column_name }}) as value_count
    from {{ model }}
    group by {{ groups }}

),

checked as (

    select
        {{ groups_g.value }},
        coalesce(c.value_count, 0) as value_count
    from groups as g
    left join counts as c on{{ join_on.value }}

)

select *
from checked
where value_count < {{ min_count }}
{% if max_count is not none %}   or value_count > {{ max_count }}{% endif %}

{% endtest %}
