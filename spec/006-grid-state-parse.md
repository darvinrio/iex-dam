# GRID-INDIA State Power Supply Parsing

**Spec revision: 2** — see [Spec revisions](#spec-revisions).

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-30 | Initial spec: one parquet per bronze date under `silver/grid/state/`, header-anchored Section C extraction, verbatim text schema, constant state→region map, bronze-hash staleness via parquet metadata, non-blocking failures, CLI and just targets. |
| 2 | 2026-11-30 | Corrected against a re-verification of all 91 live workbooks: 2026-10-27 is a 39-row file (not 40), the 39-row `Bulk Consumer_*` layout starts at 2026-09-29 (not 09-30) and 08-01's last row is `Tripura`; `STATE_REGION` is 44 normalized keys from 45 raw spellings; 2026-10-06 has no live bronze, so a range run legitimately logs one missing-date WARNING; the Task 1 hash check compares against the live bytes, not the manifest. |
| 3 | 2026-11-30 | The workbook open is clamped to a broad exception tuple, not `XLRDError` alone: xlrd 2.x raises `IndexError` on a truncated OLE2 sector table and `TypeError` on zero bytes, and both must be non-blocking per-date failures rather than a crashed range. The temporary Task 1 `python -m parse.grid.state.parse DATE` entrypoint stays as written. |
| 4 | 2026-11-30 | Section C's end anchor is the exact `D. Transnational Exchanges (MU) - Import(+ve)/Export(-ve)` title (located by the `D.` prefix, then compared whitespace-collapsed), replacing the generic `^[A-Z]\.\s` rule. A renamed, reordered or missing `D.` section now fails that date instead of silently truncating or over-running the entity block. The `Region \| States` start anchor is unchanged (first two cells only); the header row is not matched as a whole. |

## Overall task

Replace the ad-hoc `prototype/parsing/grid_state.py` with a production parsing CLI at
`src/parse/grid/state/` that turns each bronze NLDC daily PSP workbook into **one parquet file** in
the root silver layer (`data/silver/grid/state/`).

Parsing is strictly per-file:

- One bronze `.xls` → one parquet file. **No concatenation.** `dbt` owns the concat of parquet
  files into the silver/staging model.
- Pure parsing only: read `MOP_E` Section C, keep every entity's six metric cells verbatim as text,
  add provenance. No numeric casting, no value validation, no dedupe, no completeness checks
  (39/40 entity rows, the mid-year entity-set change), no reconciliation against the workbook's
  "Date of Reporting".
- Structural failure classes only, all **non-blocking**: the workbook cannot be read (corrupt
  `.xls`, missing `MOP_E`), the Section C header cannot be found, a data row is too narrow, or an
  entity name is not in the `STATE_REGION` map. Each is logged at ERROR for that date and the run
  continues; the CLI exits `1` if any occurred. The ERROR log + exit code is the alert; there is no
  external notifier in the repo.
- Informational outcomes (zero entity rows, already up to date) are never alerts.

`prototype/` stays untouched. It remains the reference implementation.

The sibling dataset from the same workbooks (`MOP_E` Section A, regional/zonal) is deliberately
**not** part of this spec. `src/parse/grid/state/` is one package under `src/parse/grid/` so that
`src/parse/grid/zonal/` can land later and share the source root
(`data/silver/grid/{state,zonal}/`) without mixing schemas in a dbt glob.

## Why per-file, no concat

The bronze layer (`spec/002-grid-ingest.md`) is already `grid/YYYY-MM/YYYY-MM-DD.xls` — one live
workbook per delivery date, with superseded bytes under `archive/<date>/`. Mirroring that shape in
silver (`data/silver/grid/state/YYYY-MM/YYYY-MM-DD.parquet`) gives:

- A 1:1 date → parquet mapping, so "is this date parsed?" needs no lookup.
- Concat and schema standardisation stay in `dbt` (`silver_staging`), per the repo convention
  (dbt aggregates/derives; backend filters; frontend formats). The parser must not pre-empt that.
- A bronze revision maps to exactly one parquet to rewrite, not a whole-month table.

## Change detection (stale parquet)

A live bronze file can be superseded by a newer revision (`002`: a revised CDN file replaces the
live `.xls`). Silver is derived and reproducible, so it does not keep its own archive; instead each
parquet records the bronze content hash in its parquet key-value metadata:

| Metadata key | Value |
|---|---|
| `source_sha256` | bronze content hash, computed by `ingest.grid.store.content_hash` |
| `source_path` | bronze path relative to the repo root |
| `parsed_at` | UTC ISO-8601 timestamp |

On every run, for each candidate date:

1. No parquet → parse and write.
2. Parquet exists, `source_sha256` equals the current bronze `content_hash` → `unchanged`, no write.
3. Parquet exists but metadata is missing/different (or the parquet/metadata is unreadable) → stale,
   parse and atomically replace.
4. `--refresh` → parse every date in range regardless of (2).

`content_hash` is the plain sha256 of the raw bytes — the GRID CDN is byte-stable, so unlike IEX
there is no render clock or bundler artefact to blank. Mtime is not used.

## Zero-row payloads

A workbook whose Section C header is present but contains no entity rows is treated as an
informational `empty` outcome, not a failure:

- Log at INFO (`0 rows, skipped`), write no parquet.
- If a parquet already exists for that date (a superseded bronze replaced published data with an
  empty block), **remove it** — keeping a parquet whose source no longer contains those rows would
  be untruthful. Bronze archive + manifest still retain the old bytes.
- No parquet is the signal "nothing parsed yet".

## Starting point

- `prototype/parsing/grid_state.py` — `xlrd.open_workbook_xls`, `sheet_by_name("MOP_E")`, a
  `filter(~all cells empty).slice(18, 41)` fixed window, drop columns 0 and 7, a 45-entry
  `STATE_REGION` constant, metric `Float64` cast, CSV output, no staleness.
- `prototype/parsing/grid_zonal.py` — the same workbook, Section A; out of scope here.
- `src/ingest/grid/` — production ingest: canonical live `.xls` per date, `content_hash`,
  `bronze_path`, `existing_dates`, `expected_dates`, CLI conventions.
- `src/parse/iex/` and `src/parse/iex_state/` — the finished date-based and state-month parses.
  This spec copies their module split, schema style, metadata keys, staleness rule and CLI
  conventions, and adapts them to this workbook's shape.
- `src/pyproject.toml` — `polars`, `msgspec`, `loguru`, `selectolax`; **`xlrd` not yet a
  dependency** (only the prototype env has it). `.xls` is OLE2; polars/openpyxl cannot read it.
- `.gitignore` already ignores `*.xls`, `*.parquet`, `/data/`.
- `docs/grid/ai_notes.md` — workbook gotchas (sheet set changes mid-year, delivery vs reporting date).

## Workbook shape (verified against all 91 live files)

`MOP_E` Section C lists one row per state/UT/consumer with nine columns:

| Index | Column |
|---|---|
| 0 | region label (`NR`/`WR`/`SR`/`ER`/`NER`), present on **one row per region only** |
| 1 | entity name (`States`) |
| 2 | Max.Demand Met during the day (MW) |
| 3 | Shortage at Maximum Demand (MW) |
| 4 | Energy Met (MU) |
| 5 | Drawal Schedule (MU) |
| 6 | OD(+)/UD(-) (MU) |
| 7 | Max OD(+)/UD(-) (MW), a two-value string like `787/ -1069` |
| 8 | Energy Shortage (MU) |

- The region label sits **mid-block** (e.g. `NR` on the `UP` row, `WR` on the `Maharashtra` row) at
  four different offsets, and `xlrd` reports **no merged cells**, so it cannot be filled down or up.
  Region comes from a constant map (below).
- The number of entity rows varies mid-window: **40** for 2026-08-01 → 2026-09-28 (includes
  `Railways_NR/ER ISTS`, `AMNSIL`, `BALCO`, `RIL JAMNAGAR`) and **39** from 2026-09-29 onward (the
  `Bulk Consumer_{WR,SR,ER,NER} ISTS` rows replace them; `Bulk Consumer_NR ISTS` was always there).
  Over the 91 live files that is 59 × 40-row and 32 × 39-row workbooks. In the 40-row layout the
  last entity row is `Tripura`; in the 39-row layout it is `Bulk Consumer_NER ISTS`.
- Entity rows are not contiguous: 2026-09-29 has three blank rows *inside* the block (rows 36–38),
  then `Bulk Consumer_WR ISTS` resumes. Every file also carries two blank rows before the `D.` header.
  Extraction must tolerate internal blanks and run to the next section header.
- The `C. Power Supply Position in States` title row is present on some dates but absent on others
  (2026-08-01 has no `C.` row, so the `Region | States` header is at row 19; 2026-10-27 has one, so the
  header is at row 20). Anchor on the `Region | States` header, not the title.
- Section C is followed by `D. Transnational Exchanges…`; that header is the end anchor (row 64 in
  2026-09-29, data rows only up to 61).
- The live bronze set has **one gap**: 2026-10-06 has no `.xls`, so a range run over Aug–Oct reports
  one missing date. That is ingest's concern (a WARNING), never a parse failure.
- The workbook header carries `Date of Reporting: <next day>` ("Report for previous day"), so it is
  never compared to the bronze delivery date.

## Target layout

```
src/pyproject.toml                       # add xlrd>=2.0.2
src/parse/grid/__init__.py
src/parse/grid/state/__init__.py
src/parse/grid/state/constants.py        # COLUMNS, OUTPUT_SCHEMA, STATE_REGION, sheet/header anchors
src/parse/grid/state/models.py           # Plan, FileResult, Failure, ParseReport, ParseError
src/parse/grid/state/extract.py          # MOP_E Section C -> rows; structural checks + region map
src/parse/grid/state/store.py            # silver path, stored hash, atomic parquet write/remove
src/parse/grid/state/parse.py            # one date: read bronze -> staleness -> extract -> write
src/parse/grid/state/sync.py             # live bronze dates in range -> gap/stale loop -> report
src/parse/grid/state/cli.py              # argparse, defaults, summary, exit codes
src/parse/grid/state/__main__.py         # `python -m parse.grid.state`
justfile                                 # grid-state-parse{,-backfill,-refresh,-gaps}
```

Rules:

- Bronze discovery is reused, not reimplemented: `ingest.grid.sync.existing_dates()` decides which
  dates have a non-empty live bronze file (`archive/` is one directory deeper and excluded by
  construction), and `ingest.grid.store.bronze_path(day)` resolves the path.
- `content_hash` comes from `ingest.grid.store`, so "which bytes are the payload" is defined in
  exactly one place (plain sha256 of the raw workbook bytes).
- CLI defaults and logging helpers (`DEFAULT_START`, `TZ`, `default_end`, `parse_cli_date`,
  `LOG_FORMAT`, `configure_logging`) are imported from `ingest.iex.cli` / `ingest.iex.constants`
  where already defined, not duplicated (`parse/iex_state` sets this precedent).
- Paths come from root `config.toml` via `src/config.py`. Feed identity (`SOURCE`, `DEFAULT_START`,
  `TZ`) stays in `ingest.grid.constants` / `ingest.iex.constants`.
- Parse never scans `archive/` and never reads the manifest.

### Silver layout

```
data/silver/grid/state/2026-10/2026-10-27.parquet
data/silver/grid/state/2026-10/2026-10-27.parquet.tmp   # transient, replaced atomically
```

Expected volume ≈ 91 files × 39–40 rows × 10 columns for the Aug–Oct window (3,608 state-day rows
today: 59 × 40 + 32 × 39), a few KB each compressed. `data/silver/grid/zonal/` is reserved for the
sibling dataset.

## Schema

Payload cells, all verbatim `Utf8` (no numeric casting — that belongs downstream). Order is the
parquet column order:

| Column | Source cell | Example |
|---|---|---|
| `state` | `States` (col 1) | `Punjab` |
| `max_demand_met_mw` | col 2 | `8476.0` |
| `max_demand_shortage_mw` | col 3 | `0.0` |
| `energy_met_mu` | col 4 | `170.59` |
| `drawal_schedule_mu` | col 5 | `95.81` |
| `od_ud_mu` | col 6 | `-2.33` |
| `energy_shortage_mu` | col 8 | `0.43` |

Column 7 (`Max OD(+)/UD(-) (MW)`, a `"787/ -1069"` pair) is **deliberately not in the schema** and
col 0 (the region label) is not carried as payload.

Provenance, appended after the payload columns:

| Column | Type | Value |
|---|---|---|
| `region` | `String` | `NR` / `WR` / `SR` / `ER` / `NER`, from the `STATE_REGION` map |
| `delivery_date` | `Date` | from the bronze filename stem (`YYYY-MM-DD`) |
| `source_file` | `String` | bronze path relative to the repo root |

`COLUMNS` is the seven payload columns, in that order. `OUTPUT_SCHEMA` is those seven plus `region`
and `source_file` as `pl.String`, and `delivery_date` as `pl.Date` (ten columns total).

Values are `str()` of the xlrd cell: numeric cells therefore arrive as `8476.0`, `0.0`,
`-2.33`. That is intentional — dbt casts to numbers. A non-numeric cell such as `-` (which occurs in
Section A but not in Section C in the observed window) is preserved as text, never nulled.

Structural deviation is a missing/undecodable `MOP_E` sheet, a missing `Region`/`States` header, a
kept row with fewer than nine cells, or an entity name absent from `STATE_REGION`. It is reported
per file. It is non-blocking: ERROR log, no parquet written for that date, run continues. Cell values
are never validated.

> The payload's own "Date of Reporting" and the filename-derived `delivery_date` are not compared:
> that would be data validation, and the workbook date is deliberately the *next* day.

## State region map

`STATE_REGION` is a constant in `constants.py`, keyed by a **normalized** entity name
(`" ".join(name.split()).casefold()`), so `RIL JAMNAGAR` and `RIL Jamnagar` share one entry while
the parquet keeps the payload spelling verbatim. It covers exactly the 45 raw spellings seen in the
window, which normalize to **44 keys** (the two RIL spellings collapse):

| Region | Entity names |
|---|---|
| `NR` | Punjab, Haryana, Rajasthan, Delhi, UP, Uttarakhand, HP, J&K(UT) & Ladakh(UT), Chandigarh, Railways_NR ISTS, Bulk Consumer_NR ISTS |
| `WR` | Chhattisgarh, Gujarat, MP, Maharashtra, Goa, DNHDDPDCL, AMNSIL, BALCO, RIL JAMNAGAR, RIL Jamnagar, Bulk Consumer_WR ISTS |
| `SR` | Andhra Pradesh, Telangana, Karnataka, Kerala, Tamil Nadu, Puducherry, Bulk Consumer_SR ISTS |
| `ER` | Bihar, DVC, Jharkhand, Odisha, West Bengal, Sikkim, Railways_ER ISTS, Bulk Consumer_ER ISTS |
| `NER` | Arunachal Pradesh, Assam, Manipur, Meghalaya, Mizoram, Nagaland, Tripura, Bulk Consumer_NER ISTS |

The entity set changes mid-window: `Railways_NR/ER ISTS`, `AMNSIL`, `BALCO` and `RIL JAMNAGAR` are
present through 2026-09-28; from 2026-09-29 the `Bulk Consumer_{WR,SR,ER,NER} ISTS` rows appear in
their place (`Bulk Consumer_NR ISTS` was always there). The map is the union. A name missing from it
is a per-date failure, not a `region = null` row: the daily run must break loudly when the feed adds
an entity, and the fix is a one-line map entry.

## Key constants

| Constant | Value |
|---|---|
| `SOURCE` | `grid` (from `ingest.grid.constants`) |
| `DATASET` | `state` |
| `SHEET_NAME` | `MOP_E` |
| `HEADER_LABELS` | `("Region", "States")` |
| `SECTION_D` | `D. Transnational Exchanges (MU) - Import(+ve)/Export(-ve)` — the exact title of the row that ends the block |
| `METRIC_INDICES` | `(2, 3, 4, 5, 6, 8)` |
| `COLUMNS` | `state`, `max_demand_met_mw`, `max_demand_shortage_mw`, `energy_met_mu`, `drawal_schedule_mu`, `od_ud_mu`, `energy_shortage_mu` |
| `PROVENANCE` | `region`, `delivery_date` (`pl.Date`), `source_file` |
| `STATE_REGION` | the 44-entry normalized map above (45 raw spellings) |
| `SOURCE_SHA_KEY` | `source_sha256` |
| `SOURCE_PATH_KEY` | `source_path` |
| `PARSED_AT_KEY` | `parsed_at` |
| `DEFAULT_START` | `2026-08-01` (from `ingest.grid.constants`) |
| `TZ` | `Asia/Kolkata` (from `ingest.grid.constants`) |
| Compression | polars default (`zstd`) |
| `SILVER_DIR` | from `config.toml`, resolved by `src/config.py` |
| `SILVER_SOURCE_DIR` | `SILVER_DIR / SOURCE / DATASET` → `data/silver/grid/state` |

No new `config.toml` values are needed; `[paths] silver_dir` already exists.

## Task 1 — Parse and write one date

Ships: `src/pyproject.toml` (add `xlrd>=2.0.2`), `src/parse/grid/__init__.py`,
`src/parse/grid/state/{__init__,constants,models,extract,store,parse}.py`, plus a temporary
`python -m parse.grid.state.parse DATE` entrypoint used only for manual verification (removed in
Task 3).

Behaviour:

1. Resolve `bronze = bronze_path(day)`; read its bytes. A read error is a `ParseError`.
2. `sha = content_hash(data)` from `ingest.grid.store`.
3. Compare against the parquet's stored `source_sha256`; equal and not `refresh` → `unchanged`.
4. Extract with `xlrd.open_workbook_xls(file_contents=data)`:
   - `sheet_by_name("MOP_E")`; a missing sheet or an unreadable workbook is a `ParseError`
     with the date in the message. The open is wrapped in
     `(XLRDError, IndexError, TypeError, struct.error, ValueError)`: xlrd 2.x raises
     `XLRDError` for a non-OLE2/HTML file, but `IndexError` for a truncated OLE2 sector
     table and `TypeError` for zero bytes, and all three must be per-date failures.
   - Find the header row where col 0 is `Region` and col 1 is `States`. Absent → `ParseError`.
   - Scan forward to the row whose col 0 starts with `D.`; its whitespace-collapsed title must
     equal `SECTION_D` exactly, and a renamed/reordered title or a missing `D.` row is a
     `ParseError`. Keep every row between the header and that row whose col 1 (entity) is
     non-empty, which tolerates the 2026-09-29 internal blank rows and both 39- and 40-row
     layouts.
   - Require `sheet.ncols >= 9`; a kept row shorter than 9 cells is a structural deviation.
     Zero kept rows is `empty`, not a failure.
   - Resolve `region` through the normalized `STATE_REGION` map. Collect every unknown name and
     raise one `ParseError("unknown entity: …")` listing them.
5. Build `pl.DataFrame` from `[state, metric2, metric3, metric4, metric5, metric6, metric8]` as
   `pl.String`, append `region`, `delivery_date` (`pl.Date`, from the filename stem) and
   `source_file` (relative path), then cast/select to `OUTPUT_SCHEMA`.
6. Write atomically: `frame.write_parquet(<path>.tmp, metadata=…)` then `os.replace`. Metadata holds
   `source_sha256`, `source_path`, `parsed_at` (UTC). Create the month directory first.
7. Return `FileResult(delivery_date, status, path, rows, sha256)` where status is
   `written | unchanged | empty`.

Human reviewer criterion:

- `uv run --directory src python -m parse.grid.state.parse 2026-10-27` writes
  `data/silver/grid/state/2026-10/2026-10-27.parquet`.
- `pl.read_parquet(path).shape` is `(39, 10)`; the nine text columns are `String`,
  `delivery_date` is `Date`.
- Values are verbatim: first row `state == "Punjab"`, `region == "NR"`,
  `max_demand_met_mw == "8476.0"`, `max_demand_shortage_mw == "0.0"`,
  `energy_met_mu == "170.59"`, `drawal_schedule_mu == "95.81"`, `od_ud_mu == "-2.33"`,
  `energy_shortage_mu == "0.43"`; last row `state == "Bulk Consumer_NER ISTS"` (the 10-27 file is a
  39-row `Bulk Consumer_*` workbook);
  `delivery_date == date(2026, 10, 27)` and
  `source_file == "data/bronze/grid/2026-10/2026-10-27.xls"`.
- `pl.read_parquet_metadata(path)["source_sha256"]` equals
  `content_hash(Path("data/bronze/grid/2026-10/2026-10-27.xls").read_bytes())` — the live bytes, not
  the manifest row (the `2026-08-01` manifest row predates the content-hash change, see
  `PAPERCUTS.md`).
- Re-running the same date reports `unchanged` and does not rewrite the file.
- `python -m parse.grid.state.parse 2026-09-29` writes `(39, 10)` rows — the block with three blank
  rows in the middle (rows 36–38) is parsed through to `Bulk Consumer_NER ISTS`, not truncated at 16
  rows and not polluted by the Section D rows. The file already has the 39-row set (no
  `Railways_*`/`AMNSIL`/`BALCO`/`RIL` rows).
- 2026-08-01 (no `C.` title row) yields `(40, 10)` rows ending in `Tripura`, proving the header
  anchor works when the title row is absent.
- Temporarily deleting one map entry (e.g. `Goa`) makes that date fail with an unknown-entity ERROR
  and write no parquet; restoring it makes the next run succeed.
- A hand-made bronze file that is not a valid `.xls` fails that date with an ERROR and writes no
  parquet.

## Task 2 — Parse a range with staleness detection

Ships: `src/parse/grid/state/sync.py`.

Interface:

- `parse_range(start, end, *, refresh=False, dry_run=False) -> ParseReport`.
- Candidate dates are `ingest.grid.sync.existing_dates()` filtered to `start…end` inclusive. The
  unit is a delivery date, so there is no month rounding (unlike `iex_state`).
- Missing bronze in the range is ingest's concern and is not a failure (same rule as `parse/iex`),
  but the missing dates are logged as one WARNING at the start of a range run. In the Aug–Oct window
  that is exactly **2026-10-06**.
- Per date: skip when the stored `source_sha256` matches the bronze `content_hash`; parse otherwise
  (or always on `--refresh`). A failing date is recorded and does not stop the range.
- `--dry-run` reports what each date would do (`parse` / `up to date` / `empty`) and writes nothing.
- `ParseReport` counts: `files`, `written`, `unchanged`, `empty`, `failed[(date, reason)]`.

Human reviewer criterion:

- `uv run --directory src python -m parse.grid.state.sync 2026-08-01 2026-10-31` writes one parquet
  per live bronze date and ends `91 bronze files, 91 written, 0 unchanged, 0 empty, 0 failed`
  (plus one WARNING naming 2026-10-06 as missing bronze — not a failure).
- Re-running the same range ends `91 unchanged`, rewrites nothing (file mtimes unchanged).
- Stripping the metadata from one parquet (rewrite it without `metadata=`) and re-running rewrites
  exactly that date and leaves the rest unchanged.
- `--refresh` rewrites every date in range.
- A range entirely inside October parses every October date present in bronze, not just a handful.
- A corrupt/malformed bronze workbook is logged at ERROR, appears in `failed`, and the remaining
  dates still parse.

## Task 3 — CLI and just targets

Ships: `src/parse/grid/state/{cli,__main__}.py`, final `justfile` (temporary single-date entrypoint
from Task 1 removed).

Interface:

```
python -m parse.grid.state [start] [end] [--refresh] [--dry-run]
```

- `start` defaults to `2026-08-01`; `end` defaults to today in `Asia/Kolkata` (same as ingest).
- `YYYY-MM-DD` only; `start > end` is a usage error.
- Exit codes: `0` clean run (including empty/up-to-date), `1` one or more dates failed to parse,
  `2` bad arguments.
- Loguru to stderr, one INFO line per date, then a summary
  `files / written / unchanged / empty / failed` plus each failed date and reason at ERROR.

justfile additions (existing targets unchanged):

```
grid-state-parse start="" end="":
    uv run --directory src python -m parse.grid.state {{start}} {{end}}

grid-state-parse-backfill start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.grid.state {{start}} {{end}}

grid-state-parse-refresh start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.grid.state {{start}} {{end}} --refresh

grid-state-parse-gaps start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.grid.state {{start}} {{end}} --dry-run
```

`start`/`end` default to empty so Python's own defaults apply and extra CLI arguments reach
argparse instead of `just` treating them as recipe names (see `PAPERCUTS.md`).

Human reviewer criterion:

- `just grid-state-parse-backfill` on a fresh `data/silver/grid/state/` writes the whole Aug–Oct
  window (91 parquets, 3,608 rows total) and exits 0, with the single 2026-10-06 missing-bronze
  WARNING.
- `just grid-state-parse` immediately after prints `91 bronze files, 0 written, 91 unchanged`,
  exit 0.
- `just grid-state-parse 2026-09-01 2026-08-01` prints a usage message, exits 2, writes nothing.
- `just grid-state-parse-gaps` lists dates that would be parsed and touches nothing.
- Replace one live workbook with a non-`.xls` file, delete its parquet, and run
  `just grid-state-parse`: it logs an ERROR for that date, still parses every other one, and exits
  1. Restore the file and rerun; it exits 0.

## Adjacent tasks (deliberately out of scope)

- `src/parse/grid/zonal/`: the same workbooks' `MOP_E` Section A (regional metrics, columns
  `NR | WR | SR | ER | NER | TOTAL`) into `data/silver/grid/zonal/YYYY-MM/YYYY-MM-DD.parquet`. It
  shares only the bronze feed and the workbook reader; its schema and row shape differ (metrics are
  rows, not columns).
- `dbt` `silver_staging`: concat `data/silver/grid/state/**/*.parquet`, cast `delivery_date`,
  cast the six measures to numbers, normalise entity names, and separate states/UTs from
  `Bulk Consumer_*` / `Railways_*` consumers. The per-file layout and ten-column schema are the
  contract for that model.
- MOP_E1 (ISTS bulk consumers) and the other sheets (`IR-Line`, `CrossBorder`, `TimeSeries`); the
  sheet set itself changes mid-year, so a parser for them must not assume a fixed sheet list.
- Orchestration: a cron/orchestrator that runs `just grid-ingest` → `just grid-state-parse` after
  the IEX chain, and alerts on a non-zero exit.
- README layer documentation and end-to-end tests; the repo has no test suite yet.

## Deferred / for review

- **Completeness checks.** The parser writes whatever Section C holds (39, 40, or fewer rows); it
  does not assert an expected entity count or a 5-region minimum. The entity set genuinely changes
  mid-window (40 rows for 2026-08-01 → 2026-09-28, 39 from 2026-09-29), so a fixed expectation would
  fail valid data. Row coverage is dbt's/consumer's question.
- **In-file region cross-check.** For each non-empty region label, the label's row entity is in the
  map; validating that `STATE_REGION[label_state] == label` would catch map drift, but it is a
  consistency check rather than a structural one and is not done now.
- **Column 7 (`Max OD(+)/UD(-) (MW)`).** A composite `"787/ -1069"` pair. Not in the schema because
  nothing consumes it and splitting it is dbt's job if it ever is. Adding `od_ud_max_mw` (text) is a
  one-column schema change.
- **Silver archive.** Superseded parquet is replaced in place, not archived; silver is reproducible
  from bronze archive + manifest.
- **Partial-run resume.** A failed date simply retries on the next run; there is no checkpoint.

## Decisions taken

- One parquet per bronze date under `data/silver/grid/state/YYYY-MM/`, mirroring the bronze tree; no
  concatenation in the parser.
- The parser package is `src/parse/grid/state/`, not `src/parse/grid_state/`, because the same
  workbooks feed a second dataset: `grid/zonal` will sit beside it, and silver keeps one root per
  dataset (`silver/grid/state`, `silver/grid/zonal`) so a dbt glob cannot mix schemas.
- Table extraction is header-anchored (`Region | States`) and ends at the exact `D. Transnational
  Exchanges (MU) - Import(+ve)/Export(-ve)` row, not a fixed `slice(18, 41)` and not the next
  `^[A-Z]\.` header: the leading blank count, the 39/40 entity counts and the 2026-09-29 internal
  blank rows all move the block, and a renamed/reordered `D.` section must fail the date rather
  than silently truncate or over-run the entity list.
- Declared ten-column schema: seven payload cells verbatim `Utf8` plus `region: String`,
  `delivery_date: Date`, `source_file: String`. No numeric casting, no value validation.
- `xlrd` (added to `src/pyproject.toml`) is the only reader: the file is OLE2 `.xls`, which
  polars/openpyxl cannot open and which `xlrd` 2.x supports. Workbook bytes are read once, hashed,
  then passed to xlrd as `file_contents`. The open is wrapped in a broad exception tuple because
  xlrd surfaces different exception types per corruption mode (`IndexError` on a truncated sector
  table, `TypeError` on zero bytes), and every one of them is a non-blocking per-date failure.
- Staleness/structure is decided once in `plan_date(day)` (the `parse/iex_state` pattern), not
  duplicated into a `_classify` helper, so a `--dry-run` and a real run cannot disagree.
- Region comes from a constant state→region map (normalized key, verbatim payload spelling), not
  from the in-file label, because that label is mid-block and xlrd reports no merged cells.
- An entity name missing from the map is a per-file failure (ERROR, no parquet, exit 1), not a
  `region = null` row — feed changes must be loud.
- Staleness is bronze-hash based: `ingest.grid.store.content_hash` stored in parquet metadata under
  the same keys as `parse/iex`. Mtime is not used.
- Zero-row payloads write no parquet and are not failures; any previously written parquet for that
  date is removed.
- Ranges are plain delivery dates (no month rounding); missing bronze is ingest's concern and not a
  failure. `--refresh` / `--dry-run` mirror the ingest and IEX parse semantics.
- File writes are atomic (`.tmp` + `os.replace`); parquet metadata is written in the same call.

## Prerequisites

- `uv sync --directory src` after adding `xlrd`.
- `just` on the machine (`brew install just`) if not already installed.

## TODO

Commit hashes are filled in after the human commits each step. Do not start a task until the previous
one is reviewed and committed.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed | `368a453` | done |
| 1 | One-date parse: xlrd + header-anchored extract + region map + atomic parquet write | `6b13f96`, `d83e06b` | done |
| 2 | Range parse: bronze date discovery + staleness/empty loop | `d84fccf` | done |
| 3 | CLI + `just grid-state-parse*` | `a0cb7f1` | done |

## Completion

Closed 2026-11-30. The design did not change after rev 4, so the revision table is unchanged.

Verified against the live data that ships with this repo:

- `data/silver/grid/state/` holds 91 parquets and 3,608 rows (59 × 40 + 32 × 39), the count the
  spec predicted.
- `2026-10/2026-10-27.parquet` is `(39, 10)`, seven payload columns plus `region` / `source_file`
  as `String` and `delivery_date` as `Date`; first row
  `('Punjab', '8476.0', '0.0', '170.59', '95.81', '-2.33', '0.43', 'NR', 2026-10-27, …)`, last row
  `Bulk Consumer_NER ISTS`.
- A full `2026-08-01 … 2026-10-31` run ends `91 bronze files, 0 written, 91 unchanged, 0 empty,
  0 failed`, with the one WARNING naming `2026-10-06` as missing bronze, exit 0. Parquet mtimes are
  byte-for-byte unchanged across the rerun, so nothing was rewritten.
- `2026-09-01 2026-08-01` prints the usage error and exits 2 without writing.
- `--dry-run` lists the dates it would parse and touches nothing.

Known deviation, recorded rather than fixed here: `parse/grid/state/cli.py` imports
`configure_logging`, `default_end` and `parse_cli_date` from `ingest.grid.cli`, which duplicates the
same helpers in `ingest.iex.cli`; the spec asked for them to be shared. Behaviour is correct, and
collapsing the two copies is a separate cleanup across both ingest packages.

Out of scope as listed: `grid/zonal`, the dbt `silver_staging` concat/cast, orchestration, README
layer docs.
