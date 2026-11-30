{{ config(severity='warn') }}

-- Warn-level only: NLDC assigns entities to regions differently from the
-- state-sum rollup, so a small mismatch is legitimate data, not a bug.
--
-- For each (delivery_date, region) the summed state-wise energy met must be
-- within 5 % of the zonal energy met. `TOTAL` is excluded because it is already
-- checked against the five regions inside silver_grid_zonal.
--
-- Returns the offending (delivery_date, grid_region, state_sum_mwh,
-- zonal_mwh, relative_diff) rows.

with state_sum as (

    select
        delivery_date,
        grid_region,
        sum(energy_met_mwh) as state_sum_mwh
    from {{ ref('silver_grid_state') }}
    group by delivery_date, grid_region

),

zonal as (

    select
        delivery_date,
        grid_region,
        energy_met_mwh as zonal_mwh
    from {{ ref('silver_grid_zonal') }}
    where not is_total

)

select
    z.delivery_date,
    z.grid_region,
    s.state_sum_mwh,
    z.zonal_mwh,
    abs(s.state_sum_mwh - z.zonal_mwh) / nullif(z.zonal_mwh, 0) as relative_diff
from zonal as z
inner join state_sum as s
    on s.delivery_date = z.delivery_date
   and s.grid_region = z.grid_region
where abs(s.state_sum_mwh - z.zonal_mwh) / nullif(z.zonal_mwh, 0) > 0.05
order by relative_diff desc, z.delivery_date, z.grid_region
