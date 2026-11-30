-- Grouped row-count bound, e.g. "exactly 33 state rows per delivery date".
--
-- The group spine comes from the model itself (`select distinct ... group
-- columns`) and is left-joined to the counted groups, so a group whose
-- qualifying rows are all absent (0, not just 32) is reported rather than
-- silently skipped.
--
-- `row_condition` narrows what is counted without changing the spine, e.g.
-- `row_condition: "is_state"`. `max_rows` defaults to none (lower bound only).
--
-- Attached in _silver.yml, e.g.:
--   - rows_per_group_between:
--       arguments:
--         group_by_columns: [delivery_date]
--         min_rows: 33
--         max_rows: 33
--         row_condition: "is_state"

{% test rows_per_group_between(model, group_by_columns, min_rows, max_rows=none, row_condition=none) %}

{%- set groups = group_by_columns | join(', ') -%}
{%- set groups_g = namespace(value='') -%}
{%- for column in group_by_columns -%}
    {%- set groups_g.value = groups_g.value ~ 'g.' ~ column ~ (', ' if not loop.last else '') -%}
{%- endfor -%}
{%- set groups_c = namespace(value='') -%}
{%- for column in group_by_columns -%}
    {%- set groups_c.value = groups_c.value ~ 'c.' ~ column ~ (', ' if not loop.last else '') -%}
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

    select {{ groups }}, count(*) as row_count
    from {{ model }}
    {% if row_condition %}where {{ row_condition }}{% endif %}
    group by {{ groups }}

),

checked as (

    select
        {{ groups_g.value }},
        coalesce(c.row_count, 0) as row_count
    from groups as g
    left join counts as c on{{ join_on.value }}

)

select *
from checked
where row_count < {{ min_rows }}
{% if max_rows is not none %}   or row_count > {{ max_rows }}{% endif %}

{% endtest %}
