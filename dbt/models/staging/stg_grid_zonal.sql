with src as (select * from {{ source('silver', 'grid_zonal') }})

select
    delivery_date,
    region,
    try_cast(demand_met_mw as double)       as demand_met_mw,
    try_cast(peak_shortage_mw as double)    as peak_shortage_mw,
    try_cast(energy_met_mu as double)       as energy_met_mu,
    try_cast(hydro_gen_mu as double)        as hydro_gen_mu,
    -- '-' for NER and ER on every date: NLDC does not report wind there
    try_cast(wind_gen_mu as double)         as wind_gen_mu,
    try_cast(solar_gen_mu as double)        as solar_gen_mu,
    try_cast(energy_shortage_mu as double)  as energy_shortage_mu,
    try_cast(max_demand_met_mw as double)   as max_demand_met_mw,
    -- revision provenance, passed through untouched
    published_ist,
    published_source,
    revision,
    first_ingested_at,
    last_ingested_at,
    sha256,
    source_file
from src
