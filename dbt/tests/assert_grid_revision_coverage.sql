-- Both GRID trees are parsed from the same bronze revisions, so they must store
-- exactly the same set of files: one parquet per (delivery_date, sha256).
--
-- This is the coverage half of assert_grid_region_reconciliation: that test
-- joins the two trees on `sha256`, so a revision present on only one side
-- produces no row there and would go unnoticed. Here it is reported instead.
--
--   state_only: the state tree parsed a workbook the zonal tree did not.
--   zonal_only: the zonal tree parsed a workbook the state tree did not.
--
-- Either way a feed is missing a revision (a parse failure, a crashed run, or a
-- tree built against a different manifest), so this fails rather than warns.
--
-- Returns (failure, delivery_date, sha256).

with state_files as (

    select distinct delivery_date, sha256
    from {{ ref('silver_grid_state') }}

),

zonal_files as (

    select distinct delivery_date, sha256
    from {{ ref('silver_grid_zonal') }}

),

state_only as (

    select 'state_only' as failure, s.delivery_date, s.sha256
    from state_files as s
    anti join zonal_files as z
        on z.delivery_date = s.delivery_date
       and z.sha256 = s.sha256

),

zonal_only as (

    select 'zonal_only' as failure, z.delivery_date, z.sha256
    from zonal_files as z
    anti join state_files as s
        on s.delivery_date = z.delivery_date
       and s.sha256 = z.sha256

)

select * from state_only
union all
select * from zonal_only
order by failure, delivery_date, sha256
