{{ config(materialized='table') }}

-- One row per (delivery_date, time_period). The label is the national IEX DAM
-- clearing for delivery day D; every feature is added in later tasks under the
-- uniform D-1 12:00 IST as-of rule.
--
-- The label is taken from the newest stored revision per block: a day-D result
-- is publishable only after the gate closes, so revisions are corrections to the
-- realised label, not leakage. `revision` is the tie-breaker when two rows share
-- a `published_ist`.

with label_src as (

    select
        delivery_date,
        time_period,
        interval_start_ist,
        cast(
            extract(hour from interval_start_ist) * 4
            + extract(minute from interval_start_ist) / 15
            + 1
            as integer
        ) as period_index
        mcv_mwh,
        mcp_rs_mwh
    from (
        select
            *,
            row_number() over (
                partition by delivery_date, time_period
                order by published_ist desc, revision desc
            ) as revision_rank
        from {{ ref('silver_iex_dam') }}
    )
    where revision_rank = 1

)

select
    delivery_date,
    time_period,
    interval_start_ist,
    period_index,
    mcv_mwh,
    mcp_rs_mwh,
    mcp_rs_mwh >= 10000 as is_capped
from label_src
