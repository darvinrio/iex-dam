with src as (select * from {{ source('silver', 'grid_state') }})

select
    delivery_date,
    state,
    region,
    try_cast(max_demand_met_mw as double)      as max_demand_met_mw,
    try_cast(max_demand_shortage_mw as double) as max_demand_shortage_mw,
    try_cast(energy_met_mu as double)          as energy_met_mu,
    try_cast(drawal_schedule_mu as double)     as drawal_schedule_mu,
    try_cast(od_ud_mu as double)               as od_ud_mu,
    try_cast(energy_shortage_mu as double)     as energy_shortage_mu,
    -- revision provenance, passed through untouched
    published_ist,
    published_source,
    revision,
    first_ingested_at,
    last_ingested_at,
    sha256,
    source_file
from src
