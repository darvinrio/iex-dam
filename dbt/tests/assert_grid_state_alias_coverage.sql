-- The `grid_state` half of the seed must be a total, used and truthful mapping:
--
--   1. uncovered_raw_state: every raw entity name in stg_grid_state has a seed
--      row, so the silver left join can never produce a NULL label.
--   2. dead_alias: every `grid_state` seed row is actually used by the source.
--   3. region_mismatch: for every grid_state row the seed's `grid_region` equals
--      the staging `region`, so a typo in the seed cannot silently move an
--      entity between regions (silver takes the region from the seed).
--
-- Returns (failure, raw_state) for every violation.

with seed as (

    select raw_state, grid_region
    from {{ ref('state_aliases') }}
    where source = 'grid_state'

),

raw_states as (

    select distinct state as raw_state
    from {{ ref('stg_grid_state') }}

),

uncovered as (

    select 'uncovered_raw_state' as failure, r.raw_state
    from raw_states as r
    anti join seed as s
        on s.raw_state = r.raw_state

),

dead as (

    select 'dead_alias' as failure, s.raw_state
    from seed as s
    anti join raw_states as r
        on r.raw_state = s.raw_state

),

region_mismatch as (

    select distinct 'region_mismatch' as failure, g.state as raw_state
    from {{ ref('stg_grid_state') }} as g
    inner join seed as s
        on s.raw_state = g.state
    where s.grid_region is distinct from g.region

)

select * from uncovered
union all
select * from dead
union all
select * from region_mismatch
order by failure, raw_state
