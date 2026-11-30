{{ config(materialized='table') }}

-- One row per (delivery_date, time_period). The label is the national IEX DAM
-- clearing for delivery day D; features are lagged under the uniform D-1 12:00
-- IST as-of rule (spec 012).
--
-- Label: newest stored revision per block. A day-D result is publishable only
-- after the gate closes (assumed D-1 13:00), so revisions are corrections to the
-- realised label, not leakage. `revision` breaks ties on equal `published_ist`.
--
-- Features: for target day D, a feature is drawn from reference day R (D-1 for
-- DAM, D-2 for GRID) using the newest revision whose `published_ist` is at or
-- before D-1 12:00. For both DAM lags R = D-1, so that cutoff is exactly
-- `R 12:00` and can be filtered on the reference row itself. Never
-- `is_latest_revision`.

with label_src as (

    select
        delivery_date,
        time_period,
        interval_start_ist,
        -- 96 blocks/day: hour * 4 + quarter-hour index, 1-based
        cast(
            cast(extract(hour from interval_start_ist) as integer) * 4
            + cast(extract(minute from interval_start_ist) as integer) // 15
            + 1
            as integer
        ) as period_index,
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

),

-- National DAM at R = D-1, same block. Published at R-1 13:00 (assumed), so it
-- is always knowable at the R 12:00 cutoff; the filter only guards revisions.
national_d1 as (

    select
        delivery_date,
        time_period,
        mcv_mwh   as national_mcv_d1_mwh,
        mcp_rs_mwh as national_mcp_d1_rs_mwh
    from (
        select
            *,
            row_number() over (
                partition by delivery_date, time_period
                order by published_ist desc, revision desc
            ) as revision_rank
        from {{ ref('silver_iex_dam') }}
        where published_ist <= delivery_date::timestamp + interval 12 hour
    )
    where revision_rank = 1

),

-- State DSM at R = D-1, same block, pivoted to one row per (date, block).
state_d1 as (

    select
        delivery_date,
        time_period,
        max(price_rs_mwh) filter (where state_canonical = 'Tamil Nadu') as tamil_nadu_price_d1_rs_mwh,
        max(cleared_buy_mwh) filter (where state_canonical = 'Tamil Nadu') as tamil_nadu_buy_d1_mwh,
        max(cleared_sell_mwh) filter (where state_canonical = 'Tamil Nadu') as tamil_nadu_sell_d1_mwh,
        max(price_rs_mwh) filter (where state_canonical = 'Kerala') as kerala_price_d1_rs_mwh,
        max(cleared_buy_mwh) filter (where state_canonical = 'Kerala') as kerala_buy_d1_mwh,
        max(cleared_sell_mwh) filter (where state_canonical = 'Kerala') as kerala_sell_d1_mwh,
        max(price_rs_mwh) filter (where state_canonical = 'Karnataka') as karnataka_price_d1_rs_mwh,
        max(cleared_buy_mwh) filter (where state_canonical = 'Karnataka') as karnataka_buy_d1_mwh,
        max(cleared_sell_mwh) filter (where state_canonical = 'Karnataka') as karnataka_sell_d1_mwh
    from (
        select
            *,
            row_number() over (
                partition by state_canonical, delivery_date, time_period
                order by published_ist desc, revision desc
            ) as revision_rank
        from {{ ref('silver_iex_state_dam') }}
        where state_canonical in ('Tamil Nadu', 'Kerala', 'Karnataka')
          and published_ist <= delivery_date::timestamp + interval 12 hour
    )
    where revision_rank = 1
    group by delivery_date, time_period

)

select
    l.delivery_date,
    l.time_period,
    l.interval_start_ist,
    l.period_index,
    l.mcv_mwh,
    l.mcp_rs_mwh,
    l.mcp_rs_mwh >= 10000 as is_capped,
    n.national_mcv_d1_mwh,
    n.national_mcp_d1_rs_mwh,
    s.tamil_nadu_price_d1_rs_mwh,
    s.tamil_nadu_buy_d1_mwh,
    s.tamil_nadu_sell_d1_mwh,
    s.kerala_price_d1_rs_mwh,
    s.kerala_buy_d1_mwh,
    s.kerala_sell_d1_mwh,
    s.karnataka_price_d1_rs_mwh,
    s.karnataka_buy_d1_mwh,
    s.karnataka_sell_d1_mwh
from label_src as l
left join national_d1 as n
    on n.delivery_date = l.delivery_date - 1
   and n.time_period = l.time_period
left join state_d1 as s
    on s.delivery_date = l.delivery_date - 1
   and s.time_period = l.time_period
