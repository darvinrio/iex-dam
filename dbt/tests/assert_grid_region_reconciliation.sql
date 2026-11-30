{{ config(severity='warn') }}

-- Warn-level only: NLDC assigns entities to regions differently from the
-- state-sum rollup, so a small mismatch is legitimate data, not a bug.
--
-- For each (delivery_date, sha256, region) the summed state-wise energy met must
-- be within 5 % of the zonal energy met. `TOTAL` is excluded because it is
-- already checked against the five regions inside silver_grid_zonal.
--
-- The file hash is the key, not `revision` and not `is_latest_revision`:
-- `revision` is a dense rank that renumbers when an older revision arrives late,
-- and the two models compute `is_latest_revision` at different grains (per
-- state vs per region), so a state that disappeared from a newer revision would
-- otherwise be summed against a zonal row from a different file. `sha256` is the
-- content identity of the single workbook both trees were parsed from.
--
-- Every stored revision is checked, not just the newest: reconciliation is a
-- property of one file, so an older revision must sum up too.
--
-- Returns the offending (delivery_date, sha256, grid_region, state_sum_mwh,
-- zonal_mwh, relative_diff) rows.

with state_sum as (

    select
        delivery_date,
        sha256,
        grid_region,
        sum(energy_met_mwh) as state_sum_mwh
    from {{ ref('silver_grid_state') }}
    group by delivery_date, sha256, grid_region

),

zonal as (

    select
        delivery_date,
        sha256,
        grid_region,
        energy_met_mwh as zonal_mwh
    from {{ ref('silver_grid_zonal') }}
    where not is_total

)

select
    z.delivery_date,
    z.sha256,
    z.grid_region,
    s.state_sum_mwh,
    z.zonal_mwh,
    abs(s.state_sum_mwh - z.zonal_mwh) / nullif(z.zonal_mwh, 0) as relative_diff
from zonal as z
inner join state_sum as s
    on s.delivery_date = z.delivery_date
   and s.sha256 = z.sha256
   and s.grid_region = z.grid_region
where abs(s.state_sum_mwh - z.zonal_mwh) / nullif(z.zonal_mwh, 0) > 0.05
order by relative_diff desc, z.delivery_date, z.grid_region
