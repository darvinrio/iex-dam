-- Exactly one `is_latest_revision` row per analysis key and delivery date.
--
-- `is_latest_revision` is computed with a window over the analysis key, so a
-- grain mismatch (for example a state that only exists in an older revision)
-- can either fan the flag out over several revisions or leave a key with no
-- latest row at all. Both break the convenience filter used by reconciliation
-- and ad-hoc queries, so each counts as a failure.
--
-- `partition_columns` is the key plus the date, e.g. `[delivery_date, state_raw]`
-- for grid state and `[delivery_date]` for the national IEX tree, which has one
-- key per date.
--
-- Attached in _silver.yml, e.g.:
--   - single_latest_revision:
--       arguments:
--         partition_columns: [delivery_date, state_raw]

{% test single_latest_revision(model, partition_columns) %}

{%- set groups = partition_columns | join(', ') -%}

with grouped as (

    select
        {{ groups }},
        sum(case when is_latest_revision then 1 else 0 end) as latest_rows
    from {{ model }}
    group by {{ groups }}

)

select *
from grouped
where latest_rows <> 1

{% endtest %}
