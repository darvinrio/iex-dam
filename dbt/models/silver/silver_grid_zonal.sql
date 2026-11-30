with src as (select * from {{ ref('stg_grid_zonal') }})

select
    delivery_date,
    region                                as grid_region,
    -- The redundant aggregate row is kept, just labelled: excluding it is
    -- gold's job.
    region = 'TOTAL'                      as is_total,
    demand_met_mw,
    peak_shortage_mw,
    max_demand_met_mw,
    -- MU -> MWh
    energy_met_mu * 1000                  as energy_met_mwh,
    hydro_gen_mu * 1000                   as hydro_gen_mwh,
    -- Deliberately nullable: NLDC reports '-' for ER and NER on every date
    -- (182 of 546 rows), so the MWh column must stay NULL rather than become 0.
    wind_gen_mu * 1000                    as wind_gen_mwh,
    solar_gen_mu * 1000                   as solar_gen_mwh,
    energy_shortage_mu * 1000             as energy_shortage_mwh,
    source_file
from src
