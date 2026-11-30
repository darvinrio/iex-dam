# dbt Silver Layer

**Spec revision: 4**

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-30 | Initial spec: four conformed silver views, state-alias seed, canonical IST interval timestamps, unit normalisation, gap/coverage/uniqueness tests. The grid `2026-10-06` hole is deliberately left unfilled so the date-gap test has a known failing case. |
| 2 | 2026-11-30 | Corrected Task 1 reviewer counts (`distinct raw_state` is 53, not 80 — 27 names are byte-identical across the two sources; `is_state` is 68, not 66 — `iex_state` has 35 state/UT rows that collapse to 33 canonical labels). Reviewer commands now use the raw `SILVER_ROOT=… uv run --directory dbt dbt …` form because `just` does not forward trailing `--exclude`/`--select` args. Seed types pinned via `+column_types`. `assert_state_alias_coverage` also asserts seed `grid_region` agrees with staging `region`. Added a Task/Commit/Status table. |
| 3 | 2026-11-30 | Corrected the Task 5 `TOTAL` parity criterion: a `> 1` MWh tolerance is impossible because GRID rounds the `TOTAL` row to whole MU (4 dates differ by 0.06–0.46 MU = 60–460 MWh). The check is now 0.05 % relative. Recorded Task 4's commit. |
| 4 | 2026-11-30 | `silver_grid_zonal.wind_gen_mwh` is `coalesce(x, 0)`, not nullable. The source's own `TOTAL` equals `NR + SR + WR` to MU rounding on all but two dates (residual 0.40 / 0.44 MU), so ER/NER `-` already means zero wind. Keeps the ML feature column non-null. |

## Overall task

Turn the four staging views (`stg_iex_dam`, `stg_iex_state_dam`, `stg_grid_state`, `stg_grid_zonal`) into four **conformed silver views** under `dbt/models/silver/`. Silver does derivation only:

1. Build a canonical IST interval timestamp from `delivery_date` + `time_period` (IEX sources).
2. Standardise state/entity names into one canonical label via a reviewed seed, with every chosen combination documented.
3. Convert energy units to MWh everywhere and make every measure's unit explicit in its column name.
4. Standardise small categoricals (`congestion` -> boolean, region -> `grid_region`).
5. Run data-quality tests that make **date gaps, 15-minute gaps, duplicate keys and missing states** loud.

Scope ends at all silver tests green **except** the deliberate date-gap failure on `2026-10-06`. No joins to gold, no aggregations, no row filtering.

## Deliberate failing gap

`grid_state` and `grid_zonal` have no `2026-10-06` row (the bronze file is absent). That hole is left in place on purpose: it is the fixture that proves `assert_no_missing_dates` works.

- `dbt build` is **expected to exit non-zero** with exactly one failing test (`assert_no_missing_dates`) and exactly two result rows: `2026-10-06` for `grid_state` and `2026-10-06` for `grid_zonal`.
- `dbt build --exclude assert_no_missing_dates` must exit 0. That is the check that everything else is green.
- There is no allowlist and no gap-exemption seed. The red build stays red until upstream restores the day; that is the intended signal.

## Adjacent tasks (out of scope)

- **Gold** aggregation tables (including one-row-per-`state_canonical` rollups).
- **Backend** filters/casts; **frontend** formatting.
- **Freshness** checks and dbt orchestration after parse.
- Restoring grid `2026-10-06` upstream. This spec intentionally does not do it.

## Data reality (verified against the silver parquet)

| Fact | Value |
|---|---|
| `iex_dam` | 8 832 rows, 92 dates x 96 periods, no gaps |
| `iex_state_dam` | 309 120 rows, 35 raw states x 92 dates x 96 periods, no gaps |
| `grid_state` | 3 608 rows, 91 dates, 45 raw entities, **39 or 40 entities per date**, 33 state/UT entities every date |
| `grid_zonal` | 546 rows, 91 dates x 6 regions (`5 + TOTAL`) |
| Missing grid date | `2026-10-06` only (all grid entities); deliberate failing fixture |
| `24:00` end | `try_strptime('24:00','%H:%M')` is NULL; interval end must be `start + 15 min` |
| Grid `state` churn | Bulk Consumer_* start 2026-09-29; AMNSIL/BALCO/Railways_* end 2026-09-28; `RIL JAMNAGAR` -> `RIL Jamnagar` on 2026-09-24 |
| IEX state variants | `AP`, `MP`, `J&K`, `Goa (South)`, `Goa (West)`, `Dadar and Nagar Haveli`, `Daman and Diu` |
| Grid state variants | `HP`, `UP`, `MP`, `J&K(UT) & Ladakh(UT)`, `DNHDDPDCL`, `RIL JAMNAGAR` |
| Region reconciliation | `sum(grid_state.energy_met_mu)` vs `grid_zonal.energy_met_mu` differs up to **2.3 % relative / 38.5 MU absolute** (NLDC region assignment differs), so reconciliation is a warn-level <=5 % test, not an error |
| Domain ranges | `mcp` / `price_rs_mwh` 99.65-10 000; `mcv` >= 331; `od_ud_mu` legitimately negative (-28.9) |

## Key constants

| Constant | Value |
|---|---|
| Timezone | `Asia/Kolkata`, fixed +05:30, no DST |
| Interval length (IEX) | 15 minutes, 96 per delivery date |
| Timestamp columns | `interval_start_ist`, `interval_end_ist`, **naive `TIMESTAMP`** (IST wall clock, no zone in the type) |
| MU -> MWh | `x 1000` |
| MW over 15 min -> MWh | `x 0.25` |
| Canonical state style | Official full names; explicit exceptions `DNHDD`, `J&K`, `RIL Jamnagar` |
| `grid_region` domain | `ER`, `NER`, `NR`, `SR`, `WR` (+ `TOTAL` on zonal only) |
| Silver materialisation | `view` (derivation layer, per `AGENTS.md`) |
| Seed materialisation | `table` (dbt seed default) |
| Grid state/UT invariant | exactly **33** `is_state` entities per delivery date |
| IEX canonical-state invariant | exactly **33** canonical states/UTs per delivery date |

## Target layout

```
dbt/
  dbt_project.yml                 # add silver: +materialized: view; pin seed column types
  seeds/
    state_aliases.csv             # (source, raw_state) -> canonical + attributes
  models/
    silver/
      _silver.yml                 # docs + generic tests
      silver_iex_dam.sql
      silver_iex_state_dam.sql
      silver_grid_state.sql
      silver_grid_zonal.sql
  tests/
    assert_no_missing_dates.sql
    assert_no_period_gaps.sql
    assert_complete_state_coverage.sql
    assert_state_alias_coverage.sql
    assert_row_count_parity.sql
    assert_grid_region_reconciliation.sql
```

No `dim_state` model in this spec: the seed is the dimension. Gold can wrap it later.

## Canonicalisation groups

These are the combinations we deliberately choose. They are documented in the spec **and** in the seed via `combination_group` + `notes`.

| `combination_group` | Members | Canonical |
|---|---|---|
| `goa` | iex_state: `Goa (South)`, `Goa (West)`; grid_state: `Goa` | `Goa` |
| `dnhdd` | iex_state: `Dadar and Nagar Haveli`, `Daman and Diu`; grid_state: `DNHDDPDCL` | `DNHDD` |
| `jandk` | iex_state: `J&K`; grid_state: `J&K(UT) & Ladakh(UT)` | `J&K` |

Rationale, recorded per row in `notes`:

- **Goa** — IEX DSM splits Goa into south/west bid areas; GRID reports one `Goa`. Both IEX rows stay; both carry `state_canonical = 'Goa'`.
- **DNHDD** — IEX reports Dadra & Nagar Haveli and Daman & Diu as separate UTs; GRID reports one merged `DNHDDPDCL`. Both IEX rows stay; both carry `state_canonical = 'DNHDD'`.
- **J&K** — GRID's `J&K(UT) & Ladakh(UT)` includes Ladakh; IEX's `J&K` does not. They share the analysis label `J&K`; the Ladakh inclusion is recorded in `notes`, not split or allocated.

Consequence for gold: `silver_iex_state_dam` can have 2 rows per date/period for `Goa` and 2 for `DNHDD`, so any one-row-per-state aggregate must `GROUP BY state_canonical` and choose its own aggregation rule. Silver keeps raw grain and does not merge.

## Seed: `seeds/state_aliases.csv`

One row per `(source, raw_state)`; 35 `iex_state` rows + 45 `grid_state` rows = 80 rows.

| Column | Meaning |
|---|---|
| `source` | `iex_state` or `grid_state` |
| `raw_state` | Verbatim source string (the join key) |
| `state_canonical` | Single standard label |
| `combination_group` | `goa`, `dnhdd`, `jandk`, or empty |
| `entity_kind` | `state`, `union_territory`, `private_genco`, `central_sector`, `bulk_consumer`, `railways` |
| `is_state` | TRUE for states + UTs — all 35 `iex_state` rows (they collapse to 33 canonical labels) and the 33 `grid_state` state/UT rows; FALSE for the 12 grid non-state entities |
| `grid_region` | `ER` / `NER` / `NR` / `SR` / `WR` |
| `notes` | Free text; must explain every non-empty `combination_group` |

Variant rules that must be present:

| Source | Raw | Canonical |
|---|---|---|
| iex_state | `AP` | `Andhra Pradesh` |
| iex_state | `MP` | `Madhya Pradesh` |
| iex_state | `J&K` | `J&K` |
| iex_state | `Goa (South)` | `Goa` |
| iex_state | `Goa (West)` | `Goa` |
| iex_state | `Dadar and Nagar Haveli` | `DNHDD` |
| iex_state | `Daman and Diu` | `DNHDD` |
| grid_state | `HP` | `Himachal Pradesh` |
| grid_state | `UP` | `Uttar Pradesh` |
| grid_state | `MP` | `Madhya Pradesh` |
| grid_state | `J&K(UT) & Ladakh(UT)` | `J&K` |
| grid_state | `DNHDDPDCL` | `DNHDD` |
| grid_state | `RIL JAMNAGAR` | `RIL Jamnagar` |

Everything else keeps its existing name. **No rows are merged**: grain tests use `raw_state`, never `state_canonical`.

## Model contracts

### `silver_iex_dam`

| Column | Type | Rule |
|---|---|---|
| `delivery_date` | DATE | passthrough |
| `time_period` | VARCHAR | canonical `HH:MM-HH:MM`, no spaces |
| `interval_start_ist` | TIMESTAMP | `delivery_date + start_time`, naive IST |
| `interval_end_ist` | TIMESTAMP | `interval_start_ist + 15 minutes` (never parses the `24:00` end) |
| `purchase_bid_mwh` | DOUBLE | `purchase_bid x 0.25` |
| `sell_bid_mwh` | DOUBLE | `sell_bid x 0.25` |
| `mcv_mwh` | DOUBLE | `mcv x 0.25` |
| `final_scheduled_volume_mwh` | DOUBLE | `final_scheduled_volume x 0.25` |
| `mcp_rs_mwh` | DOUBLE | `mcp` |
| `is_congested` | BOOLEAN | `congestion = 'YES'` |
| `source_file` | VARCHAR | passthrough |

Grain: `interval_start_ist` unique (8 832 rows).

### `silver_iex_state_dam`

| Column | Type | Rule |
|---|---|---|
| `delivery_date` | DATE | passthrough |
| `time_period` | VARCHAR | canonical, no spaces |
| `interval_start_ist` | TIMESTAMP | as above |
| `interval_end_ist` | TIMESTAMP | as above |
| `state_raw` | VARCHAR | source `state` verbatim |
| `state_canonical` | VARCHAR | from seed |
| `entity_kind` | VARCHAR | from seed |
| `is_state` | BOOLEAN | from seed |
| `grid_region` | VARCHAR | from seed |
| `bid_area` | VARCHAR | passthrough (`S1`, `N2`, ...) |
| `cleared_buy_mwh` | DOUBLE | `cleared_buy_mw x 0.25` |
| `cleared_sell_mwh` | DOUBLE | `cleared_sell_mw x 0.25` |
| `price_rs_mwh` | DOUBLE | passthrough |
| `source_file` | VARCHAR | passthrough |

`month` is dropped: 100 % derivable from `delivery_date` (verified 0 mismatches).

Grain: `(state_raw, interval_start_ist)` unique (309 120 rows).

### `silver_grid_state`

| Column | Type | Rule |
|---|---|---|
| `delivery_date` | DATE | passthrough |
| `state_raw` | VARCHAR | source `state` verbatim |
| `state_canonical` | VARCHAR | from seed |
| `entity_kind` | VARCHAR | from seed |
| `is_state` | BOOLEAN | from seed |
| `grid_region` | VARCHAR | from seed (replaces source `region`) |
| `max_demand_met_mw` | DOUBLE | passthrough |
| `max_demand_shortage_mw` | DOUBLE | passthrough |
| `energy_met_mwh` | DOUBLE | `energy_met_mu x 1000` |
| `drawal_schedule_mwh` | DOUBLE | `drawal_schedule_mu x 1000` |
| `od_ud_mwh` | DOUBLE | `od_ud_mu x 1000` (may be negative) |
| `energy_shortage_mwh` | DOUBLE | `energy_shortage_mu x 1000` |
| `source_file` | VARCHAR | passthrough |

Grain: `(state_raw, delivery_date)` unique.

### `silver_grid_zonal`

| Column | Type | Rule |
|---|---|---|
| `delivery_date` | DATE | passthrough |
| `grid_region` | VARCHAR | source `region`, including `TOTAL` |
| `is_total` | BOOLEAN | `region = 'TOTAL'` |
| `demand_met_mw` | DOUBLE | passthrough |
| `peak_shortage_mw` | DOUBLE | passthrough |
| `max_demand_met_mw` | DOUBLE | passthrough |
| `energy_met_mwh` | DOUBLE | `x 1000` |
| `hydro_gen_mwh` | DOUBLE | `x 1000` |
| `wind_gen_mwh` | DOUBLE | coalesce(`wind_gen_mu`, 0) `x 1000`; NLDC's `-` for ER/NER means 0 wind |
| `solar_gen_mwh` | DOUBLE | `x 1000` |
| `energy_shortage_mwh` | DOUBLE | `x 1000` |
| `source_file` | VARCHAR | passthrough |

Grain: `(grid_region, delivery_date)` unique. `TOTAL` stays.

## Checks

### Generic tests (`models/silver/_silver.yml`, error severity)

| Model | Test |
|---|---|
| `state_aliases` | unique `(source, raw_state)`; not_null `state_canonical`, `entity_kind`, `grid_region`; accepted_values `entity_kind`, `grid_region` |
| `silver_iex_dam` | unique `interval_start_ist`; not_null `delivery_date`, `time_period`, `interval_start_ist`, `interval_end_ist`, `mcp_rs_mwh`, `mcv_mwh`; accepted_range `mcp_rs_mwh` >= 0 |
| `silver_iex_state_dam` | unique_combination `(state_raw, interval_start_ist)`; not_null all keys + `price_rs_mwh`, `cleared_buy_mwh`; accepted_range `price_rs_mwh` >= 0 |
| `silver_grid_state` | unique_combination `(state_raw, delivery_date)`; not_null `state_canonical`, `is_state`, `grid_region`, `energy_met_mwh`; `dbt_utils.expression_is_true` `energy_met_mwh >= 0`, `energy_shortage_mwh >= 0`, `max_demand_shortage_mw >= 0` (not `od_ud_mwh` — it is signed) |
| `silver_grid_zonal` | unique_combination `(grid_region, delivery_date)`; not_null `demand_met_mw`, `energy_met_mwh`, `wind_gen_mwh`; `expression_is_true` energy/generation >= 0 |

`state_aliases.is_state` is pinned to `boolean` with `+column_types` in `dbt_project.yml`, so the column contract does not depend on CSV type inference.

### Singular tests (`dbt/tests/`)

1. **`assert_no_missing_dates`** (error) — per model, generate a daily spine from `min(delivery_date)` to `max(delivery_date)` and anti-join present dates. Returns `source` + missing `delivery_date`. No allowlist. **This test is expected to fail.**
2. **`assert_no_period_gaps`** (error) — `silver_iex_dam`: each delivery date x 96 15-minute starts, anti-join actual; `silver_iex_state_dam`: same per `state_raw x delivery_date`.
3. **`assert_complete_state_coverage`** (error) — per date: grid_state must have 33 `is_state` rows; iex_state must have 33 distinct canonical states; grid_zonal must have exactly the five non-TOTAL regions plus TOTAL.
4. **`assert_state_alias_coverage`** (error) — three branches: every `state_raw` in staging appears in `state_aliases`; every seed row is used by its declared source (no dead aliases); and for every `grid_state` row the seed's `grid_region` equals the staging `region`, so a typo in the seed cannot silently move an entity between regions.
5. **`assert_row_count_parity`** (error) — staging vs silver row counts equal for all four models (silver must not silently drop rows).
6. **`assert_grid_region_reconciliation`** (`severity: warn`) — per date x region, `abs(sum(grid_state.energy_met_mwh) - grid_zonal.energy_met_mwh) / zonal <= 5 %`, excluding `TOTAL`.

## TODO list

Reviewer queries run against `data/silver_gold/iex.duckdb` from the repo root with the `duckdb` CLI. Builds use the raw command, not `just`:

```
SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir . [--select …] [--exclude …]
```

`just dbt-build --exclude …` does **not** work: `just` treats the trailing flag as a second recipe and exits with `justfile does not contain recipe '--exclude'` before running anything.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed (rev 1, rev 2) | `42c6e94` (rev 1), `f944185` (rev 2) | Done |
| 1 | State alias seed + seed tests | `f944185` | Done |
| 2 | `silver_iex_dam` | `e038237` | Done |
| 3 | `silver_iex_state_dam` | `4cbaab6` | Done |
| 4 | `silver_grid_state` | `00e25f3` | Done |
| 5 | `silver_grid_zonal` | | Done, awaiting commit |
| 6 | Singular quality tests | | |
| 7 | Docs and final state | | |

### Task 1 — State alias seed + seed tests

Ships `dbt/seeds/state_aliases.csv`, `dbt/models/silver/_silver.yml` (seed tests only), and the `seeds: transform: state_aliases: +column_types` block in `dbt_project.yml`. No silver models yet.

Reviewer criterion:

- `select count(*), count(distinct raw_state) from state_aliases` -> **80 | 53** (27 raw names are byte-identical across the two sources, so they appear twice).
- `select source, count(*), count(*) filter (where is_state) from state_aliases group by 1` -> `iex_state 35 | 35`, `grid_state 45 | 33`; total `is_state` -> **68**.
- `select combination_group, count(*) from state_aliases where combination_group <> '' group by 1` -> `goa 3`, `dnhdd 3`, `jandk 2`.
- `select raw_state, state_canonical from state_aliases where raw_state <> state_canonical` shows the variant list above minus `J&K` (**12** rows; `J&K -> J&K` is an identity map).
- `select distinct entity_kind from state_aliases order by 1` -> all six kinds; `select distinct grid_region` -> `ER, NER, NR, SR, WR`.
- `SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir . --select state_aliases` passes.

### Task 2 — `silver_iex_dam`

Reviewer criterion:

- `select count(*), count(distinct delivery_date), count(distinct time_period) from silver_iex_dam` -> **8 832 | 92 | 96**.
- `select min(interval_start_ist), max(interval_start_ist), max(interval_end_ist) from silver_iex_dam` -> `2026-08-01 00:00 | 2026-10-31 23:45 | 2026-11-01 00:00`.
- `select count(*) from silver_iex_dam where interval_end_ist - interval_start_ist <> interval 15 minute` -> **0**.
- `select count(*) from silver_iex_dam where mcv_mwh <= 0` -> **0**.
- `select distinct is_congested from silver_iex_dam order by 1` -> `false, true`.
- `describe silver_iex_dam` contains `interval_start_ist TIMESTAMP` and `purchase_bid_mwh DOUBLE`; no `_mu` and no bare `mcv`.

### Task 3 — `silver_iex_state_dam`

Reviewer criterion:

- `select count(*), count(distinct state_raw), count(distinct state_canonical) from silver_iex_state_dam` -> **309 120 | 35 | 33**.
- `select state_raw, state_canonical from silver_iex_state_dam where state_raw in ('Goa (South)','Goa (West)','Dadar and Nagar Haveli','Daman and Diu') group by 1,2` -> `Goa` x2, `DNHDD` x2.
- `select count(*) from silver_iex_state_dam where state_canonical is null` -> **0**.
- `select count(*) from silver_iex_state_dam where is_state and state_canonical in ('Ladakh','Andaman and Nicobar Islands','Lakshadweep')` -> **0** (not present in this source).
- `select count(*) from silver_iex_state_dam where not is_state` -> **0** (this source has states/UTs only).

### Task 4 — `silver_grid_state`

Reviewer criterion:

- `select count(*), count(distinct delivery_date), count(distinct state_raw), count(distinct state_canonical) from silver_grid_state` -> **3 608 | 91 | 45 | 44**.
- `select count(*) from silver_grid_state where is_state and delivery_date = '2026-08-01'` -> **33**.
- `select count(*) from silver_grid_state where is_state` grouped by delivery_date returns exactly 33 on all 91 dates.
- `select count(*) from silver_grid_state where state_raw = 'RIL JAMNAGAR' and delivery_date >= '2026-09-24'` -> **0**.
- `select distinct entity_kind from silver_grid_state order by 1` -> `bulk_consumer, central_sector, private_genco, railways, state, union_territory`.
- `select count(*) from silver_grid_state where delivery_date = '2026-10-06'` -> **0** (expected gap).

### Task 5 — `silver_grid_zonal`

Reviewer criterion:

- `select count(*), count(distinct delivery_date), count(distinct grid_region) from silver_grid_zonal` -> **546 | 91 | 6**.
- `select count(*) from silver_grid_zonal where is_total` -> **91**.
- `select count(*) from silver_grid_zonal where wind_gen_mwh is null` -> **0**.
- `select count(*) from silver_grid_zonal where grid_region in ('ER','NER') and wind_gen_mwh <> 0` -> **0** (182 rows, all coalesced `-`).
- `select count(*) from silver_grid_zonal where grid_region = 'TOTAL' and abs(energy_met_mwh - (select sum(energy_met_mwh) from silver_grid_zonal z2 where z2.delivery_date = silver_grid_zonal.delivery_date and z2.grid_region <> 'TOTAL')) / energy_met_mwh > 0.0005` -> **0**.
- `select count(*) from silver_grid_zonal where delivery_date = '2026-10-06'` -> **0** (expected gap).

### Task 6 — Singular quality tests

Ships all six tests and wires them into `dbt build`.

Reviewer criterion:

- `SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir .` exits **non-zero** with exactly one failing test, `assert_no_missing_dates`, returning exactly two rows: `grid_state | 2026-10-06` and `grid_zonal | 2026-10-06`.
- The same command with `--exclude assert_no_missing_dates` exits **0**; the other five singular tests and all generic tests PASS.
- `SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt test --profiles-dir . --exclude assert_no_missing_dates` standalone exits 0.
- Deliberately filtering one extra date out of a scratch copy makes `assert_no_missing_dates` return that date too.
- Deleting the `HP` seed row makes `silver_grid_state.state_canonical` not-null fail and `assert_state_alias_coverage` fail.
- Editing `HP`'s `grid_region` in the seed to `SR` makes `assert_state_alias_coverage` fail on region parity.
- `assert_grid_region_reconciliation` is warn-level, so a marginal mismatch does not block the build.

### Task 7 — Docs and final state

`dbt docs generate`, descriptions on every silver column, and a `dbt_project.yml` `silver: +materialized: view` entry.

Reviewer criterion:

- `SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt docs generate --profiles-dir .` writes `dbt/target/catalog.json`; `silver_*` appears with the documented columns.
- The `--exclude assert_no_missing_dates` build is green from a clean `data/silver_gold/iex.duckdb` and is idempotent.
- The full build still fails on exactly `2026-10-06` for the two grid sources — the deliberate proof that the gap test works.

## Decisions taken

- Naive IST `TIMESTAMP` columns named `*_ist`; no `TIMESTAMPTZ`, no +05:30 offset stored.
- `interval_start_ist` is built with integer minute arithmetic (`delivery_date::timestamp + to_minutes(hh*60+mm)`), because DuckDB does not bind `TIMESTAMP + TIME` (only `DATE + TIME`), and this DuckDB build has no `str_split_part`.
- All energy/volume measures renamed to `*_mwh`; raw `_mu`/`_mw` names live only in staging. Bids are converted too (`purchase_bid_mwh`, `sell_bid_mwh`).
- State canonicalisation adds a label and attributes; **no row merging or aggregation**.
- Canonicalisation groups are documented in this spec and in the seed: `goa`, `dnhdd`, `jandk`.
- Gap tests hard-fail; the `2026-10-06` hole is intentionally left as the failing fixture. No allowlist.
- `grid_state` region is replaced by the seed's `grid_region`; `grid_zonal` keeps the source region plus `is_total`.
- `grid_state`/`grid_zonal` keep daily grain and `delivery_date`; no synthetic daily timestamp.
- `iex_state_dam.month` dropped as derived.
- Reconciliation is a warn-level test because NLDC region assignment legitimately differs from the state-sum by up to ~2.3 %.
- Within `silver_grid_zonal`, the `TOTAL` row is compared to the sum of the five regions at 0.05 % relative, not an absolute MWh tolerance: GRID reports `TOTAL` rounded to whole MU, so 4 dates legitimately differ by up to 0.46 MU (460 MWh).
- `silver_grid_zonal.wind_gen_mwh` coalesces the source `-` to 0 instead of NULL. Evidence: `TOTAL` wind equals `NR + SR + WR` on 89 of 91 dates and differs by 0.40 / 0.44 MU (whole-MU rounding) on the other two, so the feed already counts ER/NER as zero wind. Tradeoff accepted: a genuine reporting outage would look like 0; revisit only if NLDC starts publishing ER/NER wind.
- `state_aliases.is_state` is pinned with `+column_types` rather than relying on CSV type inference.
- `assert_state_alias_coverage` also checks seed `grid_region` == staging `region` for `grid_state`, so the seed cannot silently reassign a region.
- The `justfile` is left unchanged; reviewer builds use the raw `uv run --directory dbt dbt …` form because `just` does not forward trailing flags.

## Deferred / for review

- `J&K(UT) & Ladakh(UT)` maps to `J&K`; Ladakh inclusion is recorded in `notes`, not split into a separate row.
- Canonical labels use full names except `DNHDD`, `J&K`, `RIL Jamnagar`; revisit if a state-code column is wanted.
- `silver_grid_state` still contains non-state entities (`is_state = false`); filtering stays in gold/backend per `AGENTS.md`.
- Boundary completeness (a missing first/last day) is not covered by the `min..max` spine tests; that needs a run-window variable later.
- No `dim_state` model yet; the seed is the dimension until gold needs a keyed table.
- The build remains red until upstream restores `2026-10-06`; removing the deliberate fixture is a separate, explicit decision.
