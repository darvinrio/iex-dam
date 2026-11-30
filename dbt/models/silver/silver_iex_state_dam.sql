with src as (select * from {{ ref('stg_iex_state_dam') }}),

aliases as (
    select
        raw_state,
        state_canonical,
        entity_kind,
        is_state,
        grid_region
    from {{ ref('state_aliases') }}
    where source = 'iex_state'
),

canonical as (
    select
        s.delivery_date,
        -- Canonical "HH:MM-HH:MM"; this tree already ships without spaces, but the
        -- contract is spacing-independent so strip them anyway.
        replace(s.time_period, ' ', '')                    as time_period,
        -- Only the start is parsed: the last period's end is the literal "24:00",
        -- which no time cast accepts. interval_end_ist is always start + 15 minutes.
        split_part(replace(s.time_period, ' ', ''), '-', 1) as start_hhmm,
        s.state                                            as state_raw,
        a.state_canonical,
        a.entity_kind,
        a.is_state,
        a.grid_region,
        s.bid_area,
        s.cleared_buy_mw,
        s.cleared_sell_mw,
        s.price_rs_mwh,
        s.source_file,
        s.published_ist,
        s.published_source,
        s.revision,
        s.first_ingested_at,
        s.last_ingested_at,
        s.sha256
    from src as s
    -- Left join on purpose: a missing seed row must surface as a NULL
    -- state_canonical and fail the not_null test, never silently drop rows.
    left join aliases as a
        on a.raw_state = s.state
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
    state_raw,
    state_canonical,
    entity_kind,
    is_state,
    grid_region,
    bid_area,
    -- MW sustained over a 15-minute period -> MWh
    cleared_buy_mw * 0.25                 as cleared_buy_mwh,
    cleared_sell_mw * 0.25                as cleared_sell_mwh,
    price_rs_mwh,
    source_file,
    published_ist,
    published_source,
    revision,
    first_ingested_at,
    last_ingested_at,
    sha256,
    -- Convenience for non-as-of consumers only. Revisions are page-level in this
    -- tree, so the flag is computed per state on a date: the highest page
    -- revision that reported this state. Gold must select by published_ist.
    revision = max(revision) over (partition by delivery_date, state_raw)
                                          as is_latest_revision
from stamped
