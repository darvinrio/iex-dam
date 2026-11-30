# Gold National-MCP Feature Table

**Spec revision: 1**

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-12-01 | Initial spec: one `gold_mcp_features` table at `(delivery_date, time_period)` joining national IEX DAM (label + D-1 features), state IEX DAM for Tamil Nadu / Kerala / Karnataka (D-1), and state GRID for the same three (D-2), under a uniform `D-1 12:00 IST` as-of rule. All row-keeping; `is_complete` flags knowability. |

## Overall task

Ship one gold table, `gold_mcp_features`, in `data/silver_gold/iex.duckdb`, that joins the
national IEX day-ahead market (DAM), the state-wise IEX DSM clearing for three southern states, and
the GRID-INDIA state-wise power supply position for the same three states, aligned to the **D-1
12:00 IST** gate closure of the day-ahead auction for delivery day D.

The aim of the table is to train a machine-learning model to predict the **national per-block MCP**.
Scope ends at a buildable, tested table. **No model training, no feature selection, no scaling, no
holiday calendar.**

The three selected states are **Tamil Nadu (S2)**, **Kerala (S3)** and **Karnataka (S1)**.

## Adjacent tasks (out of scope)

- Any model, notebook, or feature selection.
- Backend exposure of the table and any frontend formatting.
- Recovering the 14 incomplete dates (no GRID `D-3` fallback, no back-filling from a later revision).
- Other states, zonal/regional GRID, and the national `mcv`/`mcp` beyond the columns listed.
- Any aggregation of the 96 blocks into daily or `burst`/time-of-day features; the table is per
  block by design.
- A holiday calendar, demand/temperature exogeny, GDAM/RTM segments.

## Data reality (verified against the current corpus, 2026-12-01)

| quantity | value |
|---|---|
| national IEX DAM | 8 832 rows, 92 dates `2026-08-01` → `2026-10-31`, 96 blocks each, no gaps |
| state IEX DAM | each of Tamil Nadu / Kerala / Karnataka present, 8 832 rows (92 × 96) |
| GRID state | 92 dates; the three states each present on every date |
| national MCP | min 99.65, mean 6 282.0, max 10 000, **46.0 % of blocks at the 10 000 Rs/MWh cap** |
| TN / KL / KA DAM **price** | **identical across the three states in all 8 832 blocks**; equals national MCP in ~92 % of blocks |
| TN / KL / KA DAM **volumes** | distinct: avg cleared buy 25.0 / 21.4 / 783.2 MWh, sell 180.8 / 2.2 / 75.0 MWh |
| complete dates under the as-of rule | **78** → 7 488 rows |
| incomplete dates | **14** → 1 344 rows |

The 14 incomplete dates (no GRID `D-2` knowable at `D-1 12:00`, or DAM-lag burn-in):

| delivery date | why |
|---|---|
| `2026-08-01` | no D-1 DAM and no D-2 GRID (burn-in) |
| `2026-08-02` | no D-2 GRID (burn-in) |
| `2026-08-08`, `2026-08-14`, `2026-08-18`, `2026-08-20`, `2026-08-22` | GRID D-2 published after D-1 12:00 |
| `2026-09-03`, `2026-09-05`, `2026-09-16`, `2026-09-23` | GRID D-2 published after D-1 12:00 |
| `2026-10-03`, `2026-10-12`, `2026-10-16` | GRID D-2 published after D-1 12:00 |

**Modelling caveat carried into the schema:** the three `{state}_price_d1_rs_mwh` columns are
perfectly collinear (one series). The three states add distinct information only through cleared
buy/sell volume and GRID. This is documented, not "fixed", in gold.

## As-of timeline

Auction for delivery day **D** closes at **D-1 12:00 IST**. Everything a model may see at that
instant is knowable; anything published later is not.

| artifact | reference day | first publication | knowable at D-1 12:00 |
|---|---|---|---|
| national DAM(D-1) MCP + MCV | D-1 | D-2 13:00 (`assumed`) | yes |
| state DAM(D-1) price / buy / sell | D-1 | D-2 13:00 (`assumed`) | yes |
| GRID(D-2) met / shortage | D-2 | D-1, 09:00–19:24 | only when `published_ist <= D-1 12:00` |
| GRID(D-1) | D-1 | D, 09:00–19:24 | no |
| national DAM(D) MCP + MCV | D | D-1 13:00 | no — this is the label |

## Key constants

| constant | value | meaning |
|---|---|---|
| `DECISION_OFFSET` | D-1, 12:00 IST | day-ahead gate closure for delivery day D |
| `GRID_LAG_DAYS` | 2 | GRID reference day used as a feature |
| `DAM_LAG_DAYS` | 1 | DAM reference day used as a feature, same block |
| `PRICE_CAP_RS_MWH` | 10000 | IEX price cap; `is_capped` threshold |
| `STATES` | `Tamil Nadu`, `Kerala`, `Karnataka` | the three selected states |
| `EXPECTED_ROWS` | 8832 | 92 × 96 |
| `EXPECTED_COMPLETE_ROWS` | 7488 | 78 × 96 |
| `PERIODS_PER_DAY` | 96 | 15-minute blocks; `period_index` 1 = `00:00-00:15` |

## Target layout

`dbt/models/gold/gold_mcp_features.sql`, materialised as a **table**, one row per
**(`delivery_date`, `time_period`)** = **8 832 rows**.

### Keys and calendar

| column | type | source / derivation |
|---|---|---|
| `delivery_date` | DATE | target day D, from `silver_iex_dam` (the "iex date") |
| `time_period` | VARCHAR | canonical `HH:MM-HH:MM`, e.g. `18:00-18:15` |
| `interval_start_ist` | TIMESTAMP | naive IST, `delivery_date` + block start |
| `period_index` | INTEGER | 1–96, derived from `interval_start_ist` |

### Label (national DAM, day D)

| column | source / derivation |
|---|---|
| `mcv_mwh` | national DAM `mcv_mwh`, day D (companion only — published with the label, never a feature) |
| `mcp_rs_mwh` | national DAM `mcp_rs_mwh`, day D — **the prediction target** |
| `is_capped` | `mcp_rs_mwh >= 10000` |

### National D-1 features (same block)

| column | source |
|---|---|
| `national_mcv_d1_mwh` | national DAM `mcv_mwh`, day D-1, same `time_period` |
| `national_mcp_d1_rs_mwh` | national DAM `mcp_rs_mwh`, day D-1, same `time_period` |

### State D-1 IEX features (per state `s` ∈ `tamil_nadu`, `kerala`, `karnataka`; same block)

| column | source column in `silver_iex_state_dam` |
|---|---|
| `{s}_price_d1_rs_mwh` | `price_rs_mwh` |
| `{s}_buy_d1_mwh` | `cleared_buy_mwh` |
| `{s}_sell_d1_mwh` | `cleared_sell_mwh` |

### State D-2 GRID features (per state; reference day D-2, broadcast over all 96 blocks)

| column | derivation from `silver_grid_state` |
|---|---|
| `{s}_energy_met_d2_mwh` | `energy_met_mwh` |
| `{s}_energy_required_d2_mwh` | `energy_met_mwh + energy_shortage_mwh` |
| `{s}_energy_shortage_d2_mwh` | `energy_shortage_mwh` |

### As-of audit

| column | derivation |
|---|---|
| `decided_at_ist` | `delivery_date - 1 day + 12 hours` (naive IST) |
| `grid_date_d2` | `delivery_date - 2 days` |
| `grid_published_ist` | `published_ist` of the GRID D-2 revision used; NULL if none was knowable |
| `is_grid_available` | TRUE only when `grid_published_ist <= decided_at_ist` |
| `is_complete` | TRUE only when the label, both national D-1 features, all three states' D-1 price/buy/sell, all three states' GRID D-2 met/required/shortfall are present and `is_grid_available` |

## Join and as-of rules

1. **Left spine is the label.** Every (`delivery_date`, `time_period`) in `silver_iex_dam` becomes
   one gold row. No inner join anywhere; a missing GRID date leaves the nine GRID columns NULL rather
   than deleting the row.
2. **Uniform `D-1 12:00` cutoff for every feature.** Select the newest revision with
   `published_ist <= delivery_date - 1 day + 12 hours`, never `is_latest_revision`:
   - **National D-1**: `silver_iex_dam` at `(delivery_date - 1, same time_period)`.
   - **State D-1**: `silver_iex_state_dam` per state at `(delivery_date - 1, same time_period)`.
   - **GRID D-2**: `silver_grid_state` per state at `(delivery_date - 2)`, then broadcast across the
     day's 96 blocks.
3. **Deduplicate revisions before pivoting.** After as-of selection each
   `(state, delivery_date, time_period)` (DAM) and `(state, delivery_date)` (GRID) has one row; pivot
   the three states into columns with `max(... ) filter (where state_canonical = '...')`.
4. **No same-day national feature.** `mcv_mwh`/`mcp_rs_mwh` for day D appear as the label only; they
   are published at D-1 13:00, after the close.
5. **Block alignment is by `time_period`,** never nearest-timestamp or row order. The GRID daily
   value is broadcast verbatim to all 96 blocks.

## Checks

### Generic tests (`dbt/models/gold/_gold.yml`)

| test | arguments | why |
|---|---|---|
| `dbt_utils.unique_combination_of_columns` | `[delivery_date, time_period]` | exactly one row per block |
| `rows_per_group_between` | `[delivery_date]`, 96, 96 | every date carries all 96 blocks |
| `no_gaps` | `interval_start_ist`, 900 | the block grid is intact |
| `dbt_utils.expression_is_true` | `grid_date_d2 = delivery_date - interval 2 day` | the lag is a calendar lag, not a row offset |
| `dbt_utils.expression_is_true` (filtered to `is_complete`) | `grid_published_ist <= decided_at_ist` | the as-of rule cannot be violated by a complete row |
| `dbt_utils.expression_is_true` | `is_capped = (mcp_rs_mwh >= 10000)` | the censoring flag cannot drift from the label |
| `dbt_utils.expression_is_true` | `mcp_rs_mwh >= 0` | prices are non-negative, capped above |
| `not_null` | `delivery_date`, `time_period`, `interval_start_ist`, `period_index`, `mcp_rs_mwh`, `decided_at_ist` | structural |

`is_complete` is **not** asserted at a fixed count: pinning 7 488 would make the test a data snapshot
rather than an invariant. The count is a reviewer query instead.

## TODO list

Reviewer queries run against `data/silver_gold/iex.duckdb` from the repo root with the `duckdb` CLI.
Builds use the raw command, not `just`:

```
SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir . [--select …] [--exclude …]
```

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed (rev 1) | | Pending |
| 1 | `gold_mcp_features` keys, calendar, label, `is_capped` | | Pending |
| 2 | National D-1 and state D-1 lags (3 states × price/buy/sell) | | Pending |
| 3 | GRID D-2 block (met / required / shortfall), as-of columns, `is_complete` | | Pending |
| 4 | Gold tests, docs, `_gold.yml` | | Pending |

### Task 1 — keys, calendar, label

Ships `dbt/models/gold/gold_mcp_features.sql` with only the keys, calendar columns and the day-D
national label, plus the `gold: +materialized: table` entry in `dbt_project.yml` and the source
refs. Left spine is `silver_iex_dam`.

Reviewer criterion:

- `select count(*), count(distinct delivery_date), count(distinct time_period), count(distinct period_index) from gold_mcp_features`
  -> **8 832 | 92 | 96 | 96**.
- `select count(*) from gold_mcp_features where mcp_rs_mwh is null` -> **0**.
- `select * from gold_mcp_features where delivery_date = '2026-10-05' and time_period = '18:00-18:15'`
  -> `mcv_mwh = 305.0475`, `mcp_rs_mwh = 10000`, `period_index = 73`, `is_capped = true`.
- `select count(*) from gold_mcp_features where period_index not between 1 and 96` -> **0**;
  `period_index = 1` maps to `time_period = '00:00-00:15'`.

### Task 2 — national D-1 and state D-1 lags

Adds the two national D-1 columns and the nine state D-1 columns (3 states × price/buy/sell), all
matched on the same `time_period` at `delivery_date - 1` under the as-of rule.

Reviewer criterion:

- `select count(*) from gold_mcp_features where national_mcp_d1_rs_mwh is null` -> **96** (only
  `2026-08-01` has no D-1).
- Lag integrity: self-join on `(delivery_date - 1, time_period)` yields
  `select count(*) from gold_mcp_features g join gold_mcp_features p on p.delivery_date = g.delivery_date - 1 and p.time_period = g.time_period where g.national_mcp_d1_rs_mwh is distinct from p.mcp_rs_mwh`
  -> **0**.
- Collinearity check: `select count(*) from gold_mcp_features where tamil_nadu_price_d1_rs_mwh is distinct from kerala_price_d1_rs_mwh or kerala_price_d1_rs_mwh is distinct from karnataka_price_d1_rs_mwh`
  -> **0** on non-null rows (documents the redundancy; not a bug).
- Spot row `2026-10-05 18:00-18:15`: `national_mcp_d1_rs_mwh` equals the national MCP of
  `2026-10-04 18:00-18:15`; `tamil_nadu_buy_d1_mwh = 9.5925`, `kerala_buy_d1_mwh = 0.0`,
  `karnataka_sell_d1_mwh = 7.725`.

### Task 3 — GRID D-2 block, as-of columns, `is_complete`

Adds the nine GRID columns (3 states × met/required/shortfall), `decided_at_ist`, `grid_date_d2`,
`grid_published_ist`, `is_grid_available` and `is_complete`.

Reviewer criterion:

- `select count(*) from gold_mcp_features where is_complete` -> **7 488**;
  `select count(*) from gold_mcp_features where not is_complete` -> **1 344**.
- `select delivery_date, count(*) from gold_mcp_features where not is_complete group by 1 order by 1`
  -> exactly the 14 dates listed above, each **96** rows.
- `select count(*) from gold_mcp_features where is_complete and grid_published_ist > decided_at_ist`
  -> **0**.
- `select count(*) from gold_mcp_features where delivery_date = '2026-10-08' and tamil_nadu_energy_met_d2_mwh is null`
  -> **0** (the restored `2026-10-06` GRID now feeds `2026-10-08`).
- Spot row `2026-10-05 18:00-18:15` (GRID D-2 = `2026-10-03`):
  `tamil_nadu_energy_met_d2_mwh = 393100`, `tamil_nadu_energy_shortage_d2_mwh = 0`,
  `tamil_nadu_energy_required_d2_mwh = 393100`, `is_complete = true`.
- `select count(*) from gold_mcp_features where delivery_date = '2026-10-17' and kerala_energy_met_d2_mwh is null`
  -> **0** (the `2026-10-15` revision A at 10:47 is knowable at the `2026-10-16 12:00` cutoff; the
  16:39 revision B is not, and neither is used to back-fill).

### Task 4 — gold tests, docs, `_gold.yml`

Attaches the checks listed above and documents every gold column.

Reviewer criterion:

- `SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir . --exclude tag:gap`
  exits 0; `select table_type from information_schema.tables where table_name = 'gold_mcp_features'`
  -> `BASE TABLE`.
- `dbt docs generate` writes `gold_mcp_features` into `dbt/target/catalog.json` with every column
  described; no column is undocumented.
- Deleting one `time_period` from a scratch copy of the label makes the uniqueness/row-count test
  fail; setting `is_complete = true` on one incomplete date makes the as-of expression test fail.

## Decisions taken

- **Per-block grain, not daily.** MCP is a per-block price; aggregating hides the modelling target.
- **Table, not view.** This doubles as an ML training snapshot and must stay stable when silver is
  re-parsed or a bronze revision lands. Deliberate exception to "derivations are views".
- **`is_complete` flag, no dropped rows.** Training filters; the serving path keeps parity and the
  14 blocked dates stay visible instead of disappearing.
- **Uniform `D-1 12:00` as-of across all three sources**, selected by `published_ist`, never
  `is_latest_revision`.
- **`energy_required` = `energy_met + energy_shortage`.** GRID has no literal "energy required"
  column; required energy is met plus the shortfall.
- **National D-1 features are included** (mcv + mcp) because the persistence baseline is the single
  strongest predictor of day-D MCP.
- **`mcv_mwh` for day D is a companion label, never a feature** — it is published with `mcp` at
  D-1 13:00, after the close.
- **`is_capped` is carried** because 46 % of blocks sit at the 10 000 Rs/MWh cap; the model may treat
  it as censored or two-stage.
- Column suffix `_d1` / `_d2` on every lagged feature so the reference day is never ambiguous; state
  slugs are `tamil_nadu`, `kerala`, `karnataka`.

## Deferred / for review

- **The three state prices are collinear.** If the model only needs price, two of the columns are
  dead weight; they are kept because the volume columns are genuinely distinct and the price columns
  document the source.
- **Recovering the 14 blocked dates.** A GRID `D-3` fallback block would make ~12 more dates usable.
  Deliberately not in rev 1: it doubles the GRID surface and hides late publishes.
- **IEX publication timing is assumed** (`delivery_date - 1 day 13:00 IST`) per spec 011; if IEX ever
  publishes after `D-1 12:00` the label leaks and there is no column that would reveal it.
- **Censoring.** `is_capped` is carried so the modelling step can choose; gold does not transform the
  label.
- **`burst`/block aggregation** is a downstream choice; gold stays at 15 minutes.
