# dbt Staging Layer (`dbt init`)

**Spec revision: 3** — see [Spec revisions](#spec-revisions).

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-30 | Initial spec: a uv-pinned `dbt-duckdb` project at `dbt/`, four external sources over the silver parquet trees, four typed staging views, staging tests and just targets. |
| 2 | 2026-11-30 | Four corrections after verifying the spec against the data: (a) `grid_state` has **45** distinct states, not 39 — 39 is the *per-date* count; (b) `duckdb` must be pinned to `1.5.5` because `dbt-duckdb` allows `duckdb>=1.0` and 2.x writes storage format v69, which the installed CLI (v1.5.5) cannot open; (c) `silver_root` is resolved to an **absolute** path at build time via `env_var('SILVER_ROOT')`, because DuckDB freezes the glob text into the persisted view and relative paths break every query outside `dbt/`; (d) composite grain tests use `dbt_utils.unique_combination_of_columns`, since dbt-core ships only single-column `unique`. |
| 3 | 2026-11-30 | Two data corrections found while building Task 3: (a) `grid_zonal.wind_gen_mu` is not populated — it is the literal `-` on all 182 NER/ER rows, so `try_cast` yields `NULL` and *not* zero nulls; (b) `grid_zonal.region = 'TOTAL'` is a redundant aggregate row (equals the sum of the five real regions) and `grid_state`'s 45 "states" include non-state entities (DVC, BALCO, AMNSIL, `Bulk Consumer_* ISTS`) — both are gold-layer filters, not staging filters; (c) `drawal_schedule_mu` is kept verbatim — `drawal` is the source reports' own term, not a truncation to standardise away. |

## Overall task

Stand up a dbt project at `dbt/` (repo root) that reads the local silver parquet **in place**
through `dbt-duckdb`, and produces four typed, concatenated staging views — one per silver tree.

`dbt/` exists and is empty. This spec is only the staging layer: project skeleton, sources, the
four `stg_*` models, basic tests, and just targets. `spec/004`–`007` deliberately leave
concatenation to dbt ("`dbt` owns the concat of parquet files into the silver/staging model");
this spec is that concat.

Scope ends at `dbt build` green. Silver (standardisation/derivation) and gold (aggregation tables)
are later specifications.

## Why hand-written, not `dbt init`

`dbt init` is not usable here:

- The only `dbt` on PATH is `/Library/Frameworks/Python.framework/Versions/3.11/bin/dbt` —
  dbt-core **1.3.1** with `dbt-databricks` / `dbt-spark` only, and it crashes on import
  (`NotImplementedError` from `mashumaro.core.meta.helpers.is_generic`). It cannot scaffold
  anything. Current `dbt-duckdb` (1.11.x) requires core ≥ 1.8.
- `dbt init <dir>` refuses a directory that already exists, and generates `models/example/*`
  plus an interactive profile prompt, all of which we would delete.
- The project needs its own pinned, uv-managed environment like `src/` and `prototype/`, not a
  framework-wide install.

So Task 1 writes the ~8 skeleton files by hand. The result is the same project `dbt init` would
produce, minus the noise.

## Why `dbt-duckdb`

- `data/` is local parquet; there is no server to connect to.
- DuckDB reads parquet by glob with no load step, so dbt can expose the silver layer without a
  build-time copy. The DuckDB file only holds the dbt models (views + later, gold tables).
- The adapter is `dbt-duckdb~=1.11` (dbt-core ~1.12), pinned in `dbt/pyproject.toml` and run via
  `uv run --directory dbt`.
- `duckdb` itself is pinned to `1.5.5` alongside the adapter. The adapter only requires
  `duckdb>=1.0`, and PyPI now resolves **2.0.1**, which creates new database files in storage
  format v2.0.0 (version 69). DuckDB < 2.0 cannot open those, so the installed CLI (v1.5.5,
  storage 68) would fail with `Trying to read a database file with version number 69`. Pinning to
  the CLI's version keeps `just dbt-build` and the reviewer queries on the same storage format.

## Target layout

```
dbt/
  pyproject.toml                      # dbt-duckdb~=1.11, duckdb==1.5.5; package = false
  dbt_project.yml                     # name/profile `transform`, vars.silver_root, staging = view
  profiles.yml                        # duckdb, ../data/silver_gold/iex.duckdb
  .gitignore                          # target/ dbt_packages/ logs/ *.duckdb
  packages.yml                        # Task 4: dbt-labs/dbt_utils (composite grain tests)
  package-lock.yml                    # Task 4: committed, pins dbt_utils
  models/
    sources.yml                       # source `silver`, 4 external tables
    staging/
      _staging.yml                    # tests + descriptions
      stg_iex_dam.sql
      stg_iex_state_dam.sql
      stg_grid_state.sql
      stg_grid_zonal.sql
justfile                              # dbt-deps / dbt-build / dbt-run / dbt-test / dbt-docs
```

No `packages.yml` until Task 4: Tasks 1–3 do not need `dbt_utils`. Task 4 adds it for the
composite grain tests and nothing else (one integration at a time).

## Source contract

All columns arrive from the parsers as `varchar` except `delivery_date`, which is `DATE` on three
trees and `varchar` (`DD/MM/YYYY`) on `iex_state`. That inconsistency is exactly what staging fixes.

| Source table | Glob (under `data/silver`) | Rows | Files | Uniq. dates | Grain |
|---|---|---|---|---|---|
| `iex_dam` | `iex/*/*.parquet` | 8 832 | 92 | 92 | date × 15-min period |
| `iex_state_dam` | `iex_state/DAM/*/*.parquet` | 309 120 | 105 (35 states × 3 months) | 35 months | state × date × period |
| `grid_state` | `grid/state/*/*.parquet` | 3 608 | 91 | 91 | date × state |
| `grid_zonal` | `grid/zonal/*/*.parquet` | 546 | 91 | 91 | date × region |

(`grid` has 91 dates for Aug–Oct: `2026-10-06` has no live bronze, per `spec/002`.)

Column sets, verbatim from `describe`:

- `iex_dam`: `date` (`DD-MM-YYYY` text), `period` (`00:00 - 00:15`), `purchase_bid`, `sell_bid`,
  `mcv`, `final_scheduled_volume`, `mcp`, `congestion`, `delivery_date` (DATE), `source_file`
- `iex_state_dam`: `delivery_date` (`DD/MM/YYYY` text), `time_period` (`00:00-00:15`),
  `cleared_buy_mw`, `cleared_sell_mw`, `price_rs_mwh`, `bid_area`, `state`, `month`, `source_file`
- `grid_state`: `state`, `max_demand_met_mw`, `max_demand_shortage_mw`, `energy_met_mu`,
  `drawal_schedule_mu` (source typo, no leading `wi`), `od_ud_mu`, `energy_shortage_mu`,
  `region`, `delivery_date` (DATE), `source_file`
- `grid_zonal`: `delivery_date` (DATE), `region`, `demand_met_mw`, `peak_shortage_mw`,
  `energy_met_mu`, `hydro_gen_mu`, `wind_gen_mu`, `solar_gen_mu`, `energy_shortage_mu`,
  `max_demand_met_mw`, `source_file`

Verified today: every measure value in all four trees casts to `DOUBLE` with zero failures; every
candidate grain key above is unique. Nulls: none, except `grid_zonal.wind_gen_mu`, which is the
literal `-` for **NER and ER** on every date (182 of 546 rows) and therefore lands as `NULL`. That
is real source behaviour (NLDC does not report wind there), not a parse failure — Task 4 must not
`not_null` it.

Caveat for gold (not staging): `grid_zonal` carries a `region = 'TOTAL'` row per date that equals
the sum of the five real regions, and `grid_state`'s 45 "states" include non-state entities
(`DVC`, `BALCO`, `AMNSIL`, `Bulk Consumer_* ISTS`, …). Staging keeps all rows verbatim; gold must
exclude `TOTAL` and pick its state universe explicitly or it double-counts.

## Key constants

| Constant | Value |
|---|---|
| Adapter pin | `dbt-duckdb~=1.11` (`dbt/pyproject.toml`, `requires-python = ">=3.12"`) |
| Engine pin | `duckdb==1.5.5` — matches the CLI's storage format (68); 2.x writes 69 |
| Project / profile name | `transform` |
| `vars.silver_root` | `env_var('SILVER_ROOT')`, absolute, supplied by each just recipe |
| DuckDB file | `../data/silver_gold/iex.duckdb` (relative: connect-time only) |
| Run command | `SILVER_ROOT=<repo>/data/silver uv run --directory dbt dbt <cmd> --profiles-dir .` |
| `union_by_name` | `true` on all four globs |
| Materialization | staging = `view`; gold (later) = `table` |
| Target schema | default (`main`); no `+schema` per layer |

`uv run --directory dbt` sets the process cwd to `dbt/`, which is what makes
`../data/silver_gold/iex.duckdb` (profile, resolved at connect time) work. `--profiles-dir .` pins
the profile to `dbt/profiles.yml` rather than `~/.dbt/profiles.yml` (which has a stale, duplicated
`transform:` key from an earlier databricks experiment).

`silver_root` must be **absolute**, because DuckDB persists the view text verbatim: a view built
from `read_parquet('../data/silver/iex/*/*.parquet')` throws `IO Error: No files found that match
the pattern` the moment the same `.duckdb` file is opened from any other directory (relative paths
are resolved against the *query-time* cwd). That breaks the reviewer queries run from the repo root
and the future Litestar backend. The profile's `path` is different: it is only used when dbt
connects, so it can stay relative.

`env_var('SILVER_ROOT')` deliberately has **no default**: a bare `uv run --directory dbt dbt build`
then fails at parse time instead of silently baking a relative path into the views.

## Conventions applied

- **Views for staging.** No materialisation of copied data; the parquet is the source of truth.
- **Cast + rename only.** No joins, filters, aggregation or dedupe in staging — filtering belongs
  to the backend controller, aggregation to gold (`AGENTS.md`).
- **`try_cast(... as double)`** for measures, **not** `cast`. A future month with `-` or `NA`
  becomes `NULL` instead of failing the whole model; Task 4's `not_null` tests are what make the
  failure loud and attributed.
- **`delivery_date` is the authoritative date.** The `iex_dam` payload's own `date` column
  (`DD-MM-YYYY`) is dropped; it duplicates `delivery_date` and its format differs per source.
- **`month` is kept verbatim** on `iex_state_dam` (it is the DSM source month, not derived).

## Task 1 — Skeleton, sources, `stg_iex_dam`

Ships: `dbt/pyproject.toml`, `dbt/dbt_project.yml`, `dbt/profiles.yml`, `dbt/.gitignore`,
`dbt/models/sources.yml`, `dbt/models/staging/stg_iex_dam.sql`, and the `dbt-deps` / `dbt-build`
just recipes.

Sources use the adapter's function-call form (the `{name}` f-string template is not needed because
each table has a different glob):

```yaml
sources:
  - name: silver
    tables:
      - name: iex_dam
        config:
          external_location: "read_parquet('{{ env_var('SILVER_ROOT') }}/iex/*/*.parquet', union_by_name=true)"
```

`env_var`, not `var`: dbt-duckdb runs `str.format(name=...)` over `external_location` for its
`{name}` templating, which turns the surviving `{{ var('silver_root') }}` into literal braces and
DuckDB fails with a syntax error. `vars.silver_root` therefore exists only for SQL-side use, and
`sources.yml` reads the environment directly.

`stg_iex_dam.sql`:

```sql
with src as (select * from {{ source('silver', 'iex_dam') }})

select
    delivery_date,
    period                               as time_period,
    try_cast(purchase_bid as double)      as purchase_bid,
    try_cast(sell_bid as double)          as sell_bid,
    try_cast(mcv as double)               as mcv,
    try_cast(final_scheduled_volume as double) as final_scheduled_volume,
    try_cast(mcp as double)               as mcp,
    congestion,
    source_file
from src
```

`dbt/dbt_project.yml`:

```yaml
name: transform
version: '1.0.0'
config-version: 2
profile: transform
model-paths: ["models"]
models:
  transform:
    staging:
      +materialized: view
vars:
  silver_root: "{{ env_var('SILVER_ROOT') }}"
```

`dbt/profiles.yml`:

```yaml
transform:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: ../data/silver_gold/iex.duckdb
      threads: 4
```

justfile (repo root — `data/` is gitignored, so the warehouse directory must be created each run;
`SILVER_ROOT` uses `justfile_directory()` so the recipe does not depend on the invoking cwd):

```
dbt-deps:
    mkdir -p data/silver_gold
    uv sync --directory dbt

dbt-build:
    mkdir -p data/silver_gold
    SILVER_ROOT="{{justfile_directory()}}/data/silver" uv run --directory dbt dbt build --profiles-dir .

dbt-run:
    mkdir -p data/silver_gold
    SILVER_ROOT="{{justfile_directory()}}/data/silver" uv run --directory dbt dbt run --profiles-dir .

dbt-test:
    SILVER_ROOT="{{justfile_directory()}}/data/silver" uv run --directory dbt dbt test --profiles-dir .

dbt-docs:
    SILVER_ROOT="{{justfile_directory()}}/data/silver" uv run --directory dbt dbt docs generate --profiles-dir .
```

Human reviewer criterion:

- `just dbt-deps` creates `dbt/.venv` and `data/silver_gold/`; `uv run --directory dbt dbt --version`
  reports `dbt-duckdb` 1.11.x on dbt-core 1.12.x. (`--profiles-dir` is a subcommand option in dbt
  1.12, not a group option, so it cannot be combined with `--version`.)
- `just dbt-build` exits 0 and `data/silver_gold/iex.duckdb` exists.
- From the **repo root** (this is the check that proves the views are portable):
  `duckdb data/silver_gold/iex.duckdb -c "select count(*) from stg_iex_dam"` → **8 832**.
- `... -c "select sql from duckdb_views() where view_name='stg_iex_dam'"` shows an absolute
  `/Users/darvin/Documents/iex/data/silver/iex/*/*.parquet`, not `../data/silver/...`.
- `... -c "select count(distinct delivery_date), min(delivery_date), max(delivery_date) from
  stg_iex_dam"` → `92 | 2026-08-01 | 2026-10-31`.
- `... -c "describe stg_iex_dam"` shows `delivery_date DATE`, `time_period VARCHAR`,
  `mcp DOUBLE`, `congestion VARCHAR`, no `date` column.
- `cd dbt && uv run dbt parse --profiles-dir .` fails with a missing `SILVER_ROOT` — the env var is
  load-bearing, not shadowed by a default.
- Re-running `just dbt-build` is idempotent (same counts, exit 0).

## Task 2 — `stg_iex_state_dam`

Ships: `dbt/models/staging/stg_iex_state_dam.sql`.

- `delivery_date`: `try_strptime(delivery_date, '%d/%m/%Y')::date` — this is the only tree where
  the date is text.
- `time_period` kept as-is (`00:00-00:15`); canonicalising the spacing against `iex_dam` is silver
  work, not staging.
- `cleared_buy_mw`, `cleared_sell_mw`, `price_rs_mwh` → `try_cast(... as double)`.
- `bid_area`, `state`, `month`, `source_file` verbatim.

Human reviewer criterion:

- `select count(*), count(distinct state) from stg_iex_state_dam` → **309 120 | 35**.
- `select count(*) from stg_iex_state_dam where delivery_date is null` → `0` (every
  `DD/MM/YYYY` parsed).
- `describe stg_iex_state_dam` shows `delivery_date DATE` and three `DOUBLE` measures.
- `select min(delivery_date), max(delivery_date) from stg_iex_state_dam` → `2026-08-01 |
  2026-10-31`.

## Task 3 — `stg_grid_state` and `stg_grid_zonal`

Ships: `dbt/models/sources.yml` (two more tables), `dbt/models/staging/stg_grid_state.sql`,
`dbt/models/staging/stg_grid_zonal.sql`.

- All measures → `try_cast(... as double)`.
- `grid_state.drawal_schedule_mu` keeps its name — `drawal` is the term the source reports use (it
  is not a typo to fix); staging does not rename it.
- `delivery_date` already `DATE`; pass through unchanged.
- Columns are ordered `delivery_date` first, then the dimensions, then the measures in source order
  — matching `stg_iex_dam` / `stg_iex_state_dam`, so the grain key leads every staging model.
- `grid_zonal.wind_gen_mu` keeps its inline comment: `-` on NER/ER becomes `NULL`.
- `TOTAL` region and the non-state `grid_state` entities are kept: filtering is gold's job.

Human reviewer criterion:

- `select count(*), count(distinct delivery_date), count(distinct state) from stg_grid_state` →
  **3 608 | 91 | 45**. (45 distinct states across the whole tree; a single date carries 39–40, so
  `39` was the per-date count, not the tree total.)
- `select count(*), count(distinct delivery_date), count(distinct region) from stg_grid_zonal` →
  **546 | 91 | 6**.
- `describe stg_grid_state` contains `drawal_schedule_mu DOUBLE` and no `withdrawal_schedule_mu`.
- `select count(*) from stg_grid_state where region is null or state is null` → `0`.
- `select count(*) from stg_grid_zonal where wind_gen_mu is null` → **182**, all of them NER/ER
  (`select distinct region ... where wind_gen_mu is null` → only `ER`, `NER`). Every other zonal
  measure is null-free. This is the expected `-` → `NULL` behaviour, not a regression.
- `select region, count(*) from stg_grid_zonal group by 1` → `TOTAL 91` plus five regions × 91 —
  staging keeps the aggregate row on purpose.

## Task 4 — Staging tests and remaining just targets

Ships: `dbt/packages.yml`, `dbt/package-lock.yml`, `dbt/models/staging/_staging.yml`, `dbt-test` /
`dbt-docs` recipes, and `dbt deps` added to `dbt-deps`.

`packages.yml`:

```yaml
packages:
  - package: dbt-labs/dbt_utils
    version: [">=1.4.1", "<2.0.0"]
```

(dbt_utils 1.4.1 declares `require-dbt-version: [">=1.3.0", "<3.0.0"]`, so it is valid on
dbt-core 1.12.7. `dbt deps` writes `dbt_packages/` — gitignored — plus `package-lock.yml`, which is
committed so the version is reproducible.)

Tests per model — `not_null` on every dimension and measure, and a uniqueness test on the grain:

| Model | `unique` key | `not_null` |
|---|---|---|
| `stg_iex_dam` | `delivery_date` + `time_period` | both + `mcp`, `mcv` |
| `stg_iex_state_dam` | `delivery_date` + `state` + `time_period` | all three + `price_rs_mwh` |
| `stg_grid_state` | `delivery_date` + `state` | both + `region`, `energy_met_mu` |
| `stg_grid_zonal` | `delivery_date` + `region` | both + `demand_met_mw` |

Composite grain keys need `dbt_utils.unique_combination_of_columns`: dbt-core/dbt-adapters ship
only single-column `unique`, `not_null`, `accepted_values` and `relationships`. Shape:

```yaml
- name: stg_iex_dam
  data_tests:
    - dbt_utils.unique_combination_of_columns:
        arguments:
          combination_of_columns: [delivery_date, time_period]
  columns:
    - name: delivery_date
      data_tests: [not_null]
```

No `relationships` tests: there is no shared dimension model yet (that is silver/gold).

Human reviewer criterion:

- `just dbt-deps` also runs `dbt deps` and writes `dbt/dbt_packages/dbt_utils` +
  `dbt/package-lock.yml`.
- `just dbt-build` exits 0 with `PASS` on every test (today: grain keys are unique and no measure
  is null in any tree, so nothing should fail).
- `just dbt-test` runs standalone and exits 0.
- `just dbt-docs` writes `dbt/target/index.html` and `catalog.json`.
- Introducing one duplicate row in a scratch copy of a parquet (or editing `_staging.yml` to a
  wrong key) makes exactly the matching test fail and `dbt build` exit non-zero.

## Adjacent tasks (deliberately out of scope)

- **Silver models** (`models/silver/`): canonical `time_period` (spacing differs between `iex` and
  `iex_state`), a conformed date/region/state dimension, unit naming.
- **Gold models** (`models/gold/`): joins and aggregations, materialised as tables.
- **`sources.yml` freshness**: `loaded_at_field` cannot be computed from parquet globs without a
  metadata query; staleness stays with the ingest/parse CLIs.
- **Orchestration**: nothing here runs dbt after `just parse`; a cron/orchestrator is a later spec.
- **Cleaning up the broken global dbt 1.3.1 install** and the stale `~/.dbt/profiles.yml`.

## Deferred / for review

- **`source()` vs `read_parquet()` inline.** Sources use `external_location` with an explicit
  `read_parquet(...)` call, which is the adapter's documented escape hatch for non-`{name}`
  patterns. If a future adapter version changes that, fall back to calling `read_parquet()` in the
  staging SQL directly and keep `sources.yml` only for lineage/docs.
- **`threads: 4`.** Four views over local files; one thread would also do. Raise it when gold
  tables land.
- **`silver_gold/` naming.** `DIRECTORY.md` once described `data/silver_gold/` as the DuckDB home;
  the directory is new here. `data/` is gitignored, so it is created by the just recipes.
- **Absolute paths inside the views.** `silver_root` is resolved at build time, so the `.duckdb`
  file carries machine-specific paths and moving the checkout requires a `just dbt-build` to rewrite
  the views. That is the right trade for a gitignored, local warehouse — relative paths would break
  the backend, which opens the file from the repo root. If paths ever need to travel, the silver/gold
  spec can revisit with a macro that rebases at query time.
- **Pinned engine.** `duckdb==1.5.5` in `dbt/pyproject.toml` must move together with the `duckdb`
  CLI used for reviewer queries. Upgrading one without the other reintroduces the storage-format
  mismatch (v68 vs v69). Bump both, then rebuild the warehouse file.
- **No `dbt build --full-refresh` target.** Everything is a view, so there is nothing to refresh
  yet.

## Decisions taken

- Hand-written skeleton, no `dbt init` (broken global binary, existing directory, example models).
- `dbt-duckdb` pinned via `dbt/pyproject.toml`, run with `uv run --directory dbt`, with the engine
  pinned to `duckdb==1.5.5` to match the CLI's storage format.
- `silver_root` is passed as an absolute path through `env_var('SILVER_ROOT')` from the just
  recipes, so the persisted views work from any cwd; the profile path stays relative.
- Composite grain tests use `dbt_utils.unique_combination_of_columns` (dbt-core has no composite
  `unique`), added in Task 4 with a committed `package-lock.yml`.
- One source (`silver`) with four external tables resolved by `read_parquet(<glob>,
  union_by_name=true)`.
- Staging = views that concat and `try_cast` measures to `DOUBLE`; no column renames.
- The payload `date` column on `iex_dam` is dropped in favour of `delivery_date`.
- `iex_state_dam.delivery_date` is the only text→`DATE` parse (`%d/%m/%Y`).
- The DuckDB file lives at `data/silver_gold/iex.duckdb`, created by `mkdir -p` in each recipe.
- Profile is pinned with `--profiles-dir .` so `~/.dbt/profiles.yml` never applies.
- Staging columns lead with `delivery_date` in every model, then dimensions, then measures in source
  order, so the grain key is the first column everywhere.
- `grid_zonal.wind_gen_mu` is deliberately allowed to be `NULL` (NER/ER report `-`), and
  `region='TOTAL'` / non-state `grid_state` entities are deliberately kept in staging — both are
  excluded in gold, not here.

## Prerequisites

- `uv` on PATH (it is).
- `just` on PATH (it is) — note `PAPERCUTS.md` has an older entry claiming `just` is not installed.
- `duckdb` CLI for the reviewer queries (`/Users/darvin/.local/bin/duckdb`, v1.5.5). It must match
  the pinned Python `duckdb==1.5.5`; both write storage format 68.
- First `just dbt-deps` needs network access to install `dbt-duckdb` from PyPI; Task 4's
  `dbt deps` needs network access to fetch `dbt_utils` from the dbt hub.

## TODO

Commit hashes are filled in after the human commits each step. Do not start a task until the
previous one is reviewed and committed.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed (rev 1 `10743be`; rev 2 `a001dc8`; rev 3 `bcc9046`) | `bcc9046` | committed |
| 1 | Skeleton + sources + `stg_iex_dam` | `5380bee` | committed |
| 2 | `stg_iex_state_dam` | `fae2ed6` | committed |
| 3 | `stg_grid_state` + `stg_grid_zonal` | `bcc9046` | committed |
| 4 | Staging tests + `dbt-test` / `dbt-docs` | — | built, awaiting human review/commit |
