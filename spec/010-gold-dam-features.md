# Gold DAM Feature Table

> **VOID.** This spec is void as of 2026-11-30 and is kept for reference only. It is superseded by
> `011-revision-provenance-plumbing.md`; `gold_dam_features` is re-specified in a follow-up spec
> after 011 lands. Do not implement from this document.

**Spec revision: 2**

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-30 | Initial spec: publish timestamp plumbed from the GRID manifest through parse into silver (state + zonal for symmetry), one `gold_dam_features` table at `(state_canonical, delivery_date, time_period)` with state-wise DAM D-1/D-2 lags, state GRID D-2 daily features broadcast over the 96 periods, and an explicit D-1 12:00 IST as-of rule with a late-arrival column and `is_complete`. |
| 2 | 2026-11-30 | **Void.** Superseded by `011-revision-provenance-plumbing.md`. The GRID join must become "newest revision with `published_ist <= D-1 12:00`" rather than "latest manifest row", so this spec is not implemented as written. |

## Overall task

Ship two things:

1. **The publish timestamp must reach silver.** GRID-INDIA workbooks are published one day after the
   report date, but the publish *time* is not reliably before noon (13 of 92 dates in the current
   corpus are after 12:00 on D+1). The only record of when a report became available is
   `modified_on` in `data/bronze/grid/manifest.jsonl`, and today it dies there: silver keeps only
   `source_file`. Parse them through to `silver_grid_state.published_ist` so a downstream join can
   prove what was knowable at trade time.

2. **One gold feature table** that joins GRID state-wise power supply position with IEX state-wise
   DAM clearing, labelled for the day-ahead auction of day D. The auction for delivery day D closes
   at **D-1 12:00 IST**, so the newest knowable inputs at that instant are `DAM(D-1)`, `DAM(D-2)` and
   `GRID(D-2)`. `DAM(D)` is the label.

Scope ends at a buildable `gold_dam_features` table in `data/silver_gold/iex.duckdb` where every row
is either provably knowable at D-1 12:00 (`is_complete = true`) or loudly flagged as not
(`is_complete = false`). **No row is dropped.** No model training, no feature selection, no
scaling, no holiday calendar.

## Adjacent tasks (out of scope)

- Recovering the 16 blocked target dates (D-3 GRID fallback, see "Deferred / for review").
- Zonal / regional GRID features. Rev 1 is state GRID only, by decision.
- Restoring the missing GRID `2026-10-06` bronze upstream. It stays missing; gold shows the
  consequence.
- A holiday calendar, demand/temperature exogeny, and any IEX GDAM/RTM segments (segment 2/3).
- Any aggregation of the 96 periods into daily or block features (block = 1 h, 4 periods) — the
  table is per period by design.
- Backend exposure of the table, and any frontend formatting.

## Data reality (verified against the current corpus)

| quantity | value |
|---|---|
| IEX DAM dates | 92 (`2026-08-01` → `2026-10-31`), 96 periods each, no gaps, 8 832 rows |
| IEX state DAM | 92 dates × 96 periods × 35 raw states = 309 120 rows, no gaps |
| IEX state DAM canonical labels | 33 (Goa pair and DNH+DD pair collapse) |
| GRID state | 91 dates, 3 608 rows, 45 distinct entities (33 `is_state`), **no `2026-10-06`** |
| `state_canonical` sets | identical between the two silver trees: 33 vs 33, zero difference either way |
| GRID publish lag | always 1 day; publish clock 09:00–19:24 |
| GRID publish after D-1 12:00 | 13 of 92 dates |
| GRID revisions in corpus | none (all `revision = 1`) — no "corrected later" leakage |
| IEX revisions in corpus | all same-day re-fetch churn during the 2026-11-29 backfill, no later corrections |
| state DAM price | min 99.65, mean 6 284.9, **46.0 % at the 10 000 Rs/MWh cap** |
| Goa (South) vs Goa (West) price | never differ (0 of 8 832 cells) |
| DNH vs DD price | never differ (0 of 8 832 cells) |
| GRID state metric nulls (states only) | 0 in every one of the six measures, all 3 003 rows |

13 late GRID publishes (the dates a naive `D-2` join would leak on), for manual review:

| GRID date (D-2) | published | late by | blocks target D |
|---|---|---|---|
| 2026-08-06 | 08-07 12:25 | 0.4 h | 2026-08-08 |
| 2026-08-12 | 08-13 14:16 | 2.3 h | 2026-08-14 |
| 2026-08-16 | 08-17 15:47 | 3.8 h | 2026-08-18 |
| 2026-08-18 | 08-19 19:24 | 7.4 h | 2026-08-20 |
| 2026-08-20 | 08-21 12:54 | 0.9 h | 2026-08-22 |
| 2026-09-01 | 09-02 13:43 | 1.7 h | 2026-09-03 |
| 2026-09-03 | 09-04 13:29 | 1.5 h | 2026-09-05 |
| 2026-09-14 | 09-15 12:41 | 0.7 h | 2026-09-16 |
| 2026-09-21 | 09-22 14:21 | 2.4 h | 2026-09-23 |
| 2026-10-01 | 10-02 17:58 | 6.0 h | 2026-10-03 |
| 2026-10-10 | 10-11 13:23 | 1.4 h | 2026-10-12 |
| 2026-10-14 | 10-15 13:25 | 1.4 h | 2026-10-16 |
| 2026-10-15 | 10-16 16:39 | 4.7 h | 2026-10-17 |

## As-of timeline

Auction for delivery day **D** closes at **D-1 12:00 IST**.

| artifact | reference day | first publication | knowable at D-1 12:00 |
|---|---|---|---|
| `DAM(D-1)` price + cleared volumes | D-1 | D-2, afternoon | yes |
| `DAM(D-2)` price + cleared volumes | D-2 | D-3, afternoon | yes |
| `GRID(D-2)` all six measures | D-2 | D-1, 09:00–19:24 | **79 of 92 dates** |
| `GRID(D-1)` | D-1 | D, 09:00–19:24 | no |
| `GRID(D-3)` | D-3 | D-2 | always (not used in rev 1) |
| `DAM(D)` | D | D-1, after 12:00 | no — this is the label |

IEX DAM result publication is **not** recorded anywhere in the repo (the `iex` manifest carries only
our own `fetched_at`), so "DAM(D-1) is published on D-2" rests on the market's gate closure at
D-2 12:00 plus same-day publication. It is treated as an assumption, not a verified fact — see
"Deferred / for review".

## Key constants

| constant | value | meaning |
|---|---|---|
| `DECISION_OFFSET` | D-1, 12:00 IST | day-ahead gate closure for delivery day D |
| `GRID_LAG_DAYS` | 2 | GRID reference day used as a feature |
| `DAM_LAG_DAYS` | 1 and 2 | DAM reference days used as features, same `time_period` |
| `PRICE_CAP_RS_MWH` | 10000 | IEX DAM price cap; `is_capped` threshold |
| `STATE_UNIVERSE` | `is_state = true` | 33 canonical states/UTs, gold filters; silver keeps all 45 entities |
| `EXPECTED_DATES` | 92 | `2026-08-01` → `2026-10-31` |
| `PERIODS_PER_DAY` | 96 | 15-minute blocks; `period_index` 1 = `00:00-00:15` |

## Target layout

`dbt/models/gold/gold_dam_features.sql`, materialised as a **table**, one row per
**(`state_canonical`, `delivery_date`, `time_period`)** = 33 × 92 × 96 = **291 456 rows**.

### Keys and calendar

| column | type | source / derivation |
|---|---|---|
| `state_canonical` | VARCHAR | seed label; gold collapses the 35 raw DAM names onto 33 |
| `grid_region` | VARCHAR | seed attribute (`ER`,`NER`,`NR`,`SR`,`WR`) |
| `delivery_date` | DATE | target day D |
| `time_period` | VARCHAR | canonical `HH:MM-HH:MM`, e.g. `18:00-18:15` |
| `interval_start_ist` | TIMESTAMP | naive IST, `delivery_date` + period start (same name and meaning as silver) |
| `period_index` | INTEGER | 1–96, derived from `interval_start_ist` |
| `day_of_week` | INTEGER | 1 = Monday … 7 = Sunday |
| `is_weekend` | BOOLEAN | Saturday or Sunday |
| `month` | INTEGER | 8, 9, 10 |

### Label (DAM day D)

| column | source / derivation |
|---|---|
| `dam_price_rs_mwh` | state area DAM clearing price for day D |
| `dam_cleared_buy_mwh` | state DAM cleared buy volume, day D |
| `dam_cleared_sell_mwh` | state DAM cleared sell volume, day D |
| `is_capped` | `dam_price_rs_mwh >= 10000` |

### DAM lags (same state, same `time_period`)

| column | reference day |
|---|---|
| `dam_price_d1_rs_mwh` | D-1 |
| `dam_price_d2_rs_mwh` | D-2 |
| `dam_cleared_buy_d1_mwh` | D-1 |
| `dam_cleared_buy_d2_mwh` | D-2 |

### GRID features (reference day D-2, one daily value broadcast across all 96 periods)

| column | source column in `silver_grid_state` |
|---|---|
| `grid_max_demand_met_mw_d2` | `max_demand_met_mw` |
| `grid_max_demand_shortage_mw_d2` | `max_demand_shortage_mw` |
| `grid_energy_met_mwh_d2` | `energy_met_mwh` |
| `grid_drawal_schedule_mwh_d2` | `drawal_schedule_mwh` |
| `grid_od_ud_mwh_d2` | `od_ud_mwh` |
| `grid_energy_shortage_mwh_d2` | `energy_shortage_mwh` |

### As-of audit

| column | derivation |
|---|---|
| `decided_at_ist` | `delivery_date - 1 day + 12 hours` (naive IST) |
| `grid_date_d2` | `delivery_date - 2 days` |
| `grid_published_ist` | `silver_grid_state.published_ist` for `grid_date_d2` and this state; NULL if the date is absent |
| `grid_late_hours` | hours from `decided_at_ist` to `grid_published_ist`, floored at 0; NULL when unpublished |
| `is_grid_available` | TRUE only when `grid_published_ist <= decided_at_ist` |
| `is_complete` | TRUE only when `dam_price_rs_mwh`, both DAM lag prices, `grid_energy_met_mwh_d2` (the sentinel: all six GRID measures are jointly present or jointly NULL) and `is_grid_available` are all present |

## Join and aggregation rules

1. **Grain of the left side is the label.** Every (`state_canonical`, `delivery_date`,
   `time_period`) present in `silver_iex_state_dam` becomes one gold row for all 92 dates. No inner
   join anywhere: the GRID side is a left join on (`state_canonical`, `grid_date_d2`), and a missing
   GRID date leaves the six GRID columns NULL rather than deleting the row.
2. **Collapse is required for two labels.** `silver_iex_state_dam` keeps 35 raw rows per date;
   `Goa (South)`/`Goa (West)` and the `Dadar and Nagar Haveli`/`Daman and Diu` pairs share one
   `state_canonical`. Gold aggregates per (`state_canonical`, date, period):
   - `dam_price_rs_mwh` = cleared-volume-weighted mean, weight = `cleared_buy_mwh + cleared_sell_mwh`.
   - `dam_cleared_buy_mwh` / `dam_cleared_sell_mwh` = sum.
   The two members never disagree on price and never have zero combined volume (verified over 8 832
   cells each), so the weighting rule changes no value today; it exists so the definition is
   unambiguous. The other 31 labels have exactly one raw row.
3. **State universe.** `silver_grid_state` is filtered to `is_state` before the join, so the 12
   non-state entities (DVC, BALCO, `Bulk Consumer_* ISTS`, railways) never reach gold.
4. **No same-day DAM.** `DAM(D)` appears only as the label. The national `silver_iex_dam` tree is
   deliberately not joined: it is published at the same instant as the label, and its history is
   redundant with the state lags (the two series differ in only 3.9 % of period-cells).
5. **`period_index` and `interval_start_ist`** are derived once from the label row; lags are matched
   on `time_period` (equivalently the same intraday slot), never on nearest-timestamp or row order.

## Publish timestamp plumbing (Task 1)

`modified_on` in the manifest is `DD-MM-YYYY HH:MM`, interpreted as **naive IST**. It is the CDN
catalogue's file-modified time and is the closest thing to a publish instant that exists; it is a
proxy and is recorded as such. The reader must take the **last** manifest row per `delivery_date`
(the file is append-only, so a later revision supersedes), and attach it as a column, not only as
parquet key-value metadata, because dbt reads the parquet through `read_parquet` and has no clean
per-row metadata access.

Two consequences worth stating up front:

- Adding a column requires re-parsing all 91 grid dates. Parse staleness is bronze-hash based, so a
  plain run will skip every existing parquet; the refresh flag is mandatory.
- `2026-10-06` has no bronze file, so the refresh run logs one missing-date WARNING for it and
  continues. That is expected, not a regression.

The zonal tree is amended in the same task even though gold does not consume it in rev 1: both trees
come from the same workbook and the same manifest row, and leaving one out guarantees drift.

## Checks

### Generic tests (`dbt/models/gold/_gold.yml`)

| test | arguments | why |
|---|---|---|
| `dbt_utils.unique_combination_of_columns` | `[state_canonical, delivery_date, time_period]` | the grain is exactly one row per label cell |
| `rows_per_group_between` | `[delivery_date]`, 33, 33 | every one of the 92 dates carries all 33 states |
| `distinct_per_group_between` | `[delivery_date]`, `is_complete`, 1, 1 | completeness is a property of the date, never half a day |
| `no_gaps` | `interval_start_ist`, 900 | the period grid is intact inside every state-day |
| `dbt_utils.expression_is_true` | `grid_published_ist <= decided_at_ist`, filtered to `is_complete` | the as-of rule cannot be violated by a complete row |
| `dbt_utils.expression_is_true` | `grid_date_d2 = delivery_date - interval 2 day` | the lag is a calendar lag, not a row offset |
| `dbt_utils.expression_is_true` | `is_capped = (dam_price_rs_mwh >= 10000)` | the censoring flag cannot drift from the label |
| `dbt_utils.expression_is_true` | `dam_price_rs_mwh >= 0` | prices are non-negative, capped above |
| `not_null` | keys, `dam_price_rs_mwh`, `decided_at_ist`, `period_index` | structural |

`is_grid_available` and `is_complete` are **not** asserted for a fixed count: 16 dates are incomplete
by construction and pinning the number would make the test a data snapshot rather than an invariant.
The count is a reviewer query instead.

### Silver additions (`dbt/models/silver/_silver.yml`)

- `silver_grid_state.published_ist`: `not_null`. A NULL means a parquet exists whose bronze date has
  no manifest row — the exact case where as-of cannot be proven, so it must fail loudly rather than
  pass silently. No `equal_rowcount` change: the column does not alter the grain.
- `silver_grid_zonal.published_ist`: same, for symmetry.

## TODO list

Reviewer queries run against `data/silver_gold/iex.duckdb` from the repo root with the `duckdb` CLI.
Builds use the raw command, not `just`:

```
SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir . [--select …] [--exclude …]
```

`just dbt-build --exclude …` does **not** work: `just` treats the trailing flag as a second recipe.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed (rev 1) | | Pending |
| 1 | Publish timestamp: manifest → parse → staging → silver (state + zonal) | | Pending |
| 2 | `gold_dam_features` keys, calendar and label | | Pending |
| 3 | DAM D-1 / D-2 lags | | Pending |
| 4 | GRID D-2 block, as-of columns, `is_complete` | | Pending |
| 5 | Gold tests, docs, `_gold.yml` | | Pending |

### Task 1 — Publish timestamp reaches silver

Ships a shared manifest reader under `src/parse/grid/`, attaches `published_ist` to both
`grid/state` and `grid/zonal` parquet writers, re-parses the full range with refresh, and passes the
column through `stg_grid_state` / `stg_grid_zonal` / `silver_grid_state` / `silver_grid_zonal`.
No gold model yet.

Reviewer criterion:

- `select count(*), count(published_ist), count(distinct published_ist) from silver_grid_state` ->
  **3 608 | 3 608 | 91** (one publish instant per date, shared by all 45 entities).
- `select delivery_date, published_ist from silver_grid_state where state_raw = 'Maharashtra' and delivery_date in ('2026-08-06','2026-10-15','2026-10-03') order by 1`
  -> `2026-08-06 2026-08-07 12:25`, `2026-10-03 2026-10-04 10:12`, `2026-10-15 2026-10-16 16:39`.
- `select count(*) from silver_grid_state where published_ist <= delivery_date` -> **0** (a report is
  never published on or before its own date).
- `select distinct delivery_date from silver_grid_state where published_ist::time >= time '12:00' order by 1`
  -> exactly the 13 dates in the late-publish table above. Entity rows per date vary (39/40/45), so
  this is asserted as a date set, not a row count.
- `select count(*), count(published_ist) from silver_grid_zonal` -> **546 | 546**.
- `describe silver_grid_state` contains `published_ist TIMESTAMP`; `silver_grid_state` row count is
  unchanged at **3 608** and `silver_grid_zonal` at **546**.
- `SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir . --exclude tag:gap`
  still exits 0.

### Task 2 — `gold_dam_features` keys, calendar and label

Ships `dbt/models/gold/gold_dam_features.sql` with only the keys, calendar columns and the day-D
label, plus the `gold: +materialized: table` entry in `dbt_project.yml`.

Reviewer criterion:

- `select count(*), count(distinct delivery_date), count(distinct state_canonical), count(distinct time_period) from gold_dam_features`
  -> **291 456 | 92 | 33 | 96**.
- `select count(*) from gold_dam_features where dam_price_rs_mwh is null` -> **0**.
- `select count(*) from gold_dam_features where state_canonical = 'Goa'` -> **8 832** (92 × 96), i.e.
  the collapse produced one label row, not two.
- `select count(*) from gold_dam_features where grid_region = 'SR' and state_canonical = 'Karnataka'` -> **8 832**.
- `select * from gold_dam_features where state_canonical = 'Maharashtra' and delivery_date = '2026-10-05' and time_period = '18:00-18:15'`
  -> `dam_price_rs_mwh = 10000`, `dam_cleared_buy_mwh = 48.3375`, `dam_cleared_sell_mwh = 149.0`,
  `period_index = 73`, `day_of_week = 1`, `month = 10`.
- `select count(*) from gold_dam_features where period_index not between 1 and 96` -> **0**; and
  `period_index = 1` maps to `time_period = '00:00-00:15'`.

### Task 3 — DAM D-1 / D-2 lags

Adds the four lag columns, matched on (`state_canonical`, `time_period`) against
`delivery_date - 1` and `delivery_date - 2`.

Reviewer criterion:

- `select delivery_date, dam_price_d2_rs_mwh, dam_price_d1_rs_mwh, dam_price_rs_mwh from gold_dam_features where state_canonical = 'Maharashtra' and time_period = '12:00-12:15' and delivery_date between '2026-08-01' and '2026-08-03' order by 1`
  -> `2026-08-01 | NULL | NULL | 1379.61`; `2026-08-02 | NULL | 1379.61 | 1410.23`;
  `2026-08-03 | 1379.61 | 1410.23 | 1603.66` — the burn-in is visible as the two leading NULLs and
  nothing else is empty.
- `select delivery_date, dam_price_d2_rs_mwh, dam_price_d1_rs_mwh, dam_price_rs_mwh from gold_dam_features where state_canonical = 'Maharashtra' and time_period = '12:00-12:15' and delivery_date = '2026-10-03'`
  -> `1750.0 | 1722.49 (10-02) | 2110.62 (10-01)`.
- `select count(*) from gold_dam_features where dam_price_d1_rs_mwh is null` -> **3 168**
  (1 date: only `2026-08-01` has no D-1).
- `select count(*) from gold_dam_features where dam_price_d2_rs_mwh is null` -> **6 336**
  (2 dates: `2026-08-01` and `2026-08-02`).
- `select count(*) from gold_dam_features g join gold_dam_features p on p.state_canonical = g.state_canonical and p.time_period = g.time_period and p.delivery_date = g.delivery_date - 1 where g.dam_price_d1_rs_mwh is distinct from p.dam_price_rs_mwh` -> **0** (the lag is the same slot one day earlier, verified against the table itself).

### Task 4 — GRID D-2 block, as-of columns, `is_complete`

Adds the six GRID measures, `decided_at_ist`, `grid_date_d2`, `grid_published_ist`,
`grid_late_hours`, `is_grid_available` and `is_complete`.

Reviewer criterion:

- `select count(*) from gold_dam_features where is_complete` -> **240 768** (76 dates × 96 × 33);
  `select count(*) from gold_dam_features where not is_complete` -> **50 688** (16 dates).
- `select delivery_date, count(*) from gold_dam_features where not is_complete group by 1 order by 1`
  -> exactly 16 dates: `2026-08-01`, `2026-08-02` (burn-in), `2026-08-08`, `2026-08-14`,
  `2026-08-18`, `2026-08-20`, `2026-08-22`, `2026-09-03`, `2026-09-05`, `2026-09-16`, `2026-09-23`,
  `2026-10-03`, `2026-10-08`, `2026-10-12`, `2026-10-16`, `2026-10-17` — each 3 168 rows.
- `select count(*) from gold_dam_features where delivery_date = '2026-10-08' and grid_energy_met_mwh_d2 is null` -> **3 168**
  (the `2026-10-06` hole, visible as NULLs rather than missing rows).
- `select count(*) from gold_dam_features where is_complete and grid_published_ist > decided_at_ist` -> **0**.
- `select distinct grid_late_hours from gold_dam_features where delivery_date = '2026-08-20'` -> **7.4**;
  `select distinct grid_late_hours from gold_dam_features where delivery_date = '2026-10-05'` -> **0.0**.
- `select count(*) from gold_dam_features where delivery_date = '2026-10-05' and state_canonical = 'Maharashtra' and time_period = '18:00-18:15'`
  -> **1**, with `grid_max_demand_met_mw_d2 = 31109`, `grid_energy_met_mwh_d2 = 647300`,
  `grid_drawal_schedule_mwh_d2 = 240000`, `grid_od_ud_mwh_d2 = 3600`,
  `grid_energy_shortage_mwh_d2 = 2090` (GRID for `2026-10-03`).

### Task 5 — Gold tests, docs, `_gold.yml`

Attaches the checks listed above and documents every gold column.

Reviewer criterion:

- `SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir . --exclude tag:gap`
  exits 0 with `gold_dam_features` built as a table (`select table_type from information_schema.tables where table_name = 'gold_dam_features'` -> `BASE TABLE`).
- `dbt docs generate` writes `gold_dam_features` into `dbt/target/catalog.json` with every column
  described; no column is undocumented.
- Deliberately breaking one row (e.g. deleting one `time_period` from a scratch copy of the label, or
  setting `is_complete = true` on a late date) makes the relevant gold test fail — the grain test and
  the `distinct_per_group_between` completeness test must both be shown to bite.
- The full build is still red only on the two `tag:gap` silver tests, unchanged from spec 009.

## Decisions taken

- **Label is the state area DAM price**, not the national MCP. The join is already at state grain and
  the area price is the price a state's participants actually paid; the national series is published
  at the same instant as the label and is redundant with the state lags.
- **The publish timestamp is plumbed as a real column through parse → silver**, not read from the
  manifest inside dbt. Gold reads silver only; the latest-revision rule lives in one place, in the
  parse layer, where the bronze hash already lives.
- **`modified_on` is assumed to be IST** and is treated as the publish instant. It is CDN file mtime,
  the only available proxy.
- **All 92 target dates are kept**, with `is_complete` carrying the verdict. Dropping rows would hide
  the 16 blocked dates and make the serving path diverge from the training path.
- **Table, not view.** This is a deliberate exception to "derivations are views": the table doubles
  as a training snapshot and must stay stable if silver is re-parsed or a bronze revision lands.
- **State GRID only** in rev 1. Zonal features are a follow-up.
- **`is_complete` is not asserted at a fixed count**; only the per-date coherence invariant is.
- Naming: silver keeps `interval_start_ist`, so gold keeps it too; `*_d1` / `*_d2` suffix every lag
  column so no reader has to infer which day a feature belongs to.

## Deferred / for review

- **Recovering the 16 blocked dates.** A `GRID(D-3)` fallback block (`grid_*_d3` columns plus an
  `is_complete_d3` tier) would make 15 of the 16 dates usable. Deliberately not in rev 1: it doubles
  the GRID surface and hides late publishes instead of surfacing them.
- **IEX DAM publication timing is unverifiable in-repo.** If IEX ever publishes a delivery day's
  results after D-1 12:00, `DAM(D-1)` becomes a leak and there is no column that would reveal it.
  A tail-refresh log with timestamps, or an archived first-seen time per IEX date, would close this.
  Until then it is an assumption.
- **Censoring.** 46 % of label cells sit exactly at the 10 000 Rs/MWh cap. `is_capped` is carried so
  the modelling step can treat it as censored or two-stage; the table does not.
- **The 33-label universe is the IEX/GRID intersection.** States absent from either source (Ladakh,
  A&N, Lakshadweep) are not rows. If a model needs them, it needs a spine, not a join.
- **`burst`/block aggregation** (1 h, 4 periods, or the 6 time-of-day blocks IEX reports) is a
  downstream choice; gold stays at 15 minutes.
- **Holiday calendar** absent; `is_weekend` is the only calendar signal in rev 1.
- **`silver_grid_zonal.published_ist` is unused** by gold but carried for symmetry; drop it if that
  symmetry turns out to be a maintenance cost rather than a guard.
