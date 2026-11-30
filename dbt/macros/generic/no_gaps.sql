-- Interval completeness by spacing, for any date or timestamp column.
--
-- Orders the model's distinct timestamps inside each partition and flags every
-- neighbour pair that is not exactly `gap_seconds` apart. One test covers both
-- grains: a daily date column with `gap_seconds: 86400` and a 15-minute column
-- with `gap_seconds: 900`. A whole missing date is just a `2 * gap` step, so no
-- bottom-up spine is built.
--
-- Scope: the first and last timestamp of a partition have no neighbour, so a
-- missing leading or trailing period is invisible (same bound the old
-- min/max-spine test had). Only spacing is asserted, not absolute grid
-- alignment: a uniformly shifted grid passes, an off-grid extra row fails.
--
-- Attached in _silver.yml, e.g.:
--   - no_gaps:
--       arguments:
--         timestamp_column: interval_start_ist
--         gap_seconds: 900
--         partition_columns: [state_raw]

{% test no_gaps(model, timestamp_column, gap_seconds, partition_columns=[]) %}

{%- set partitions = partition_columns | length -%}

with points as (

    select distinct
        {% for column in partition_columns %}{{ column }},{% endfor %}
        {{ timestamp_column }}
    from {{ model }}

),

lagged as (

    select
        *,
        lag({{ timestamp_column }}) over (
            {% if partitions > 0 %}partition by {{ partition_columns | join(', ') }} {% endif %}
            order by {{ timestamp_column }}
        ) as previous_timestamp
    from points

)

select
    *,
    date_diff('second', previous_timestamp, {{ timestamp_column }}) as delta_seconds,
    (date_diff('second', previous_timestamp, {{ timestamp_column }}) // {{ gap_seconds }}) - 1
        as missing_periods
from lagged
where previous_timestamp is not null
  and previous_timestamp + interval {{ gap_seconds }} second <> {{ timestamp_column }}

{% endtest %}
