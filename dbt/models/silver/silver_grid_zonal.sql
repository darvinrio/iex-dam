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
    -- NLDC prints '-' for ER and NER on every date (182 of 546 rows). The
    -- source's own TOTAL already equals NR+SR+WR to MU rounding, i.e. it treats
    -- those regions as zero wind, so 0 is the faithful value and keeps the
    -- downstream ML feature numeric and non-null.
    coalesce(wind_gen_mu, 0) * 1000       as wind_gen_mwh,
    solar_gen_mu * 1000                   as solar_gen_mwh,
    energy_shortage_mu * 1000             as energy_shortage_mwh,
    source_file,
    published_ist,
    published_source,
    revision,
    first_ingested_at,
    last_ingested_at,
    sha256,
    -- Convenience for non-as-of consumers only: the highest revision of this
    -- region on this date. Gold must select by published_ist, never by this flag.
    revision = max(revision) over (partition by delivery_date, grid_region)
                                          as is_latest_revision
from src
