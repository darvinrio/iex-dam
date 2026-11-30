-- The `iex_state` half of the seed must be a total, used and truthful mapping:
--
--   1. uncovered_raw_state: every raw state name in stg_iex_state_dam has a seed
--      row, so the silver left join can never produce a NULL label.
--   2. dead_alias: every `iex_state` seed row is actually used by the source, so
--      a stale or mistyped raw name cannot linger unnoticed.
--
-- Returns (failure, raw_state) for every violation.

with seed as (

    select raw_state
    from {{ ref('state_aliases') }}
    where source = 'iex_state'

),

raw_states as (

    select distinct state as raw_state
    from {{ ref('stg_iex_state_dam') }}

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

)

select * from uncovered
union all
select * from dead
order by failure, raw_state
