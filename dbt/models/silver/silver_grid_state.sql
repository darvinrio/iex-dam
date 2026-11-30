with src as (select * from {{ ref('stg_grid_state') }}),

aliases as (
    select
        raw_state,
        state_canonical,
        entity_kind,
        is_state,
        grid_region
    from {{ ref('state_aliases') }}
    where source = 'grid_state'
),

canonical as (
    select
        s.delivery_date,
        s.state                                    as state_raw,
        a.state_canonical,
        a.entity_kind,
        a.is_state,
        -- The seed's region replaces the source region: the seed is the single
        -- region source of truth and assert_state_alias_coverage proves the two
        -- agree, so a typo cannot silently move an entity between regions.
        a.grid_region,
        s.max_demand_met_mw,
        s.max_demand_shortage_mw,
        s.energy_met_mu,
        s.drawal_schedule_mu,
        s.od_ud_mu,
        s.energy_shortage_mu,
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
)

select
    delivery_date,
    state_raw,
    state_canonical,
    entity_kind,
    is_state,
    grid_region,
    max_demand_met_mw,
    max_demand_shortage_mw,
    -- MU -> MWh
    energy_met_mu * 1000                  as energy_met_mwh,
    drawal_schedule_mu * 1000             as drawal_schedule_mwh,
    -- Signed on purpose: over-drawal is negative and is legitimate data.
    od_ud_mu * 1000                       as od_ud_mwh,
    energy_shortage_mu * 1000             as energy_shortage_mwh,
    source_file,
    published_ist,
    published_source,
    revision,
    first_ingested_at,
    last_ingested_at,
    sha256,
    -- Convenience for non-as-of consumers only: the highest revision of this
    -- entity on this date. Gold must select by published_ist, never by this flag.
    revision = max(revision) over (partition by delivery_date, state_raw)
                                          as is_latest_revision
from canonical
