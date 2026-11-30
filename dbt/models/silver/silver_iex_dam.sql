with src as (select * from {{ ref('stg_iex_dam') }}),

canonical as (
    select
        delivery_date,
        -- "00:00 - 00:15" -> "00:00-00:15"
        replace(time_period, ' ', '')                    as time_period,
        -- Only the start is parsed: the end of the last period is the literal
        -- "24:00", which no time cast accepts. interval_end_ist is always
        -- start + 15 minutes instead.
        split_part(replace(time_period, ' ', ''), '-', 1) as start_hhmm,
        purchase_bid,
        sell_bid,
        mcv,
        final_scheduled_volume,
        mcp,
        congestion,
        source_file,
        published_ist,
        published_source,
        revision,
        first_ingested_at,
        last_ingested_at,
        sha256
    from src
),

stamped as (
    select
        *,
        delivery_date::timestamp + to_minutes(
            cast(split_part(start_hhmm, ':', 1) as integer) * 60
            + cast(split_part(start_hhmm, ':', 2) as integer)
        ) as interval_start_ist
    from canonical
)

select
    delivery_date,
    time_period,
    interval_start_ist,
    interval_start_ist + interval 15 minute as interval_end_ist,
    -- MW sustained over a 15-minute period -> MWh
    purchase_bid * 0.25                    as purchase_bid_mwh,
    sell_bid * 0.25                        as sell_bid_mwh,
    mcv * 0.25                             as mcv_mwh,
    final_scheduled_volume * 0.25          as final_scheduled_volume_mwh,
    mcp                                    as mcp_rs_mwh,
    congestion = 'YES'                     as is_congested,
    source_file,
    published_ist,
    published_source,
    revision,
    first_ingested_at,
    last_ingested_at,
    sha256,
    -- Convenience for non-as-of consumers only: the highest revision stored for
    -- this delivery date. Gold must select by published_ist, never by this flag.
    revision = max(revision) over (partition by delivery_date)
                                          as is_latest_revision
from stamped
