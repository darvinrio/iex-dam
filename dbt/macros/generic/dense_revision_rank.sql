-- Revision ranks inside a partition must be a dense, gapless rank of the
-- distinct content shas: `1..n`, one rank per sha, no rank shared by two shas.
--
-- The three failure modes this catches:
--   * min_revision <> 1: the first revision is missing (a parquet was dropped).
--   * max_revision <> distinct_revisions: the ranks have a hole (renumbering
--     broke after a late-arriving revision).
--   * distinct_shas <> distinct_revisions: two different files were labelled
--     with the same rank, so `revision` no longer identifies the content.
--
-- A per-row `unique`/grain test cannot see the last case: a delivery date
-- legitimately carries 39 rows per rank, so a duplicated rank is invisible at
-- row level and only the sha count reveals it.
--
-- `partition_columns` is the grain without `revision`: `[delivery_date]` for
-- every tree, including the IEX state page (the page revision stamps every date
-- in the page). Null ranks are caught by the separate `not_null` test.
--
-- Attached in _silver.yml, e.g.:
--   - dense_revision_rank:
--       arguments:
--         partition_columns: [delivery_date]

{% test dense_revision_rank(model, partition_columns) %}

{%- set groups = partition_columns | join(', ') -%}

with grouped as (

    select
        {{ groups }},
        count(distinct revision) as distinct_revisions,
        count(distinct sha256) as distinct_shas,
        min(revision) as min_revision,
        max(revision) as max_revision
    from {{ model }}
    group by {{ groups }}

)

select *
from grouped
where min_revision <> 1
   or max_revision <> distinct_revisions
   or distinct_revisions <> distinct_shas

{% endtest %}
