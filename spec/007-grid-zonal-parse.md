# GRID-INDIA Zonal Power Supply Parsing

**Spec revision: 1**

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-30 | Initial spec: one parquet per bronze date under `silver/grid/zonal/`, `A.`-anchored Section A extraction, wide 6-row text schema (8 metrics per region, `TOTAL` included), nine-row block guard, bronze-hash staleness, empty-block handling, non-blocking failures, CLI and just targets. |

## Overall task

Replace the ad-hoc `prototype/parsing/grid_zonal.py` with a production parsing CLI at
`src/parse/grid/zonal/` that turns each bronze NLDC daily PSP workbook into **one parquet file** in
`data/silver/grid/zonal/`.

Parsing is strictly per-file:

- One bronze `.xls` → one parquet file. **No concatenation.** `dbt` owns the concat of parquet
  files into the silver/staging model (repo convention: dbt aggregates/derives, backend filters,
  frontend formats).
- Pure parsing only: read `MOP_E` Section A, keep every region's eight metric cells verbatim as
  text, add provenance. No numeric casting, no value validation, no dedupe, no completeness checks,
  no reconciliation of `TOTAL` against `NR+WR+SR+ER+NER`, no comparison with the workbook's
  "Date of Reporting".
- Structural failure classes only, all **non-blocking**: the workbook cannot be read (corrupt
  `.xls`, missing `MOP_E`), the Section A title/header/end anchor cannot be found, or the metric
  block is not the expected nine rows. Each is logged at ERROR for that date and the run continues;
  the CLI exits `1` if any occurred. The ERROR log + exit code is the alert; there is no external
  notifier in the repo.
- Informational outcomes (zero metric rows, already up to date) are never alerts.

`prototype/` stays untouched. It remains the reference implementation.

This is the sibling of `spec/006-grid-state-parse.md`, which parses `MOP_E` Section C into
`data/silver/grid/state/`. The two share the same workbooks, bronze feed, workbook reader, parquet
write/staleness rule and CLI shape, but not the schema or the row shape. `006` explicitly reserved
`src/parse/grid/zonal/` and `data/silver/grid/zonal/` for this dataset.

## Why per-file, no concat

The bronze layer (`spec/002-grid-ingest.md`) is already `grid/YYYY-MM/YYYY-MM-DD.xls` — one live
workbook per delivery date, with superseded bytes under `archive/<date>/`. Mirroring that shape in
silver (`data/silver/grid/zonal/YYYY-MM/YYYY-MM-DD.parquet`) gives:

- A 1:1 date → parquet mapping, so "is this date parsed?" needs no lookup.
- Concat and schema standardisation stay in `dbt`, per the repo convention. The parser must not
  pre-empt that.
- A bronze revision maps to exactly one parquet to rewrite, not a whole-month table.

## Change detection (stale parquet)

Identical to `spec/006`: a live bronze file can be superseded by a newer revision (`002`: a revised
CDN file replaces the live `.xls`). Silver is derived and reproducible, so it does not keep its own
archive; instead each parquet records the bronze content hash in its parquet key-value metadata:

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

The GRID CDN is byte-stable, so the hash is the plain sha256 of the raw bytes. Mtime is not used.

## Zero-row payloads

A workbook whose Section A header is present but contains no metric rows between the header and the
`B.` anchor is treated as an informational `empty` outcome, not a failure:

- Log at INFO (`0 rows, skipped`), write no parquet.
- If a parquet already exists for that date (a superseded bronze replaced published data with an
  empty block), **remove it** — keeping a parquet whose source no longer contains those rows would
  be untruthful. Bronze archive + manifest still retain the old bytes.
- No parquet is the signal "nothing parsed yet".

In the observed window this outcome never occurs (all 91 workbooks carry all six regions). It exists
for symmetry with `006` and as a truthful sentinel if a future revision publishes a header-only
Section A.

## Starting point

- `prototype/parsing/grid_zonal.py` — `xlrd.open_workbook_xls`, `sheet_by_name("MOP_E")`, a
  `filter(~all cells empty).slice(3, 8)` fixed window, `select(nth(2..7))`, a positional metric list,
  `Float64` cast (so `-` becomes null), unpivot/pivot, one concatenated CSV, no staleness.
- `prototype/data/silver/grid/day_ahead_demand_zonal.csv` — the prototype's final wide table
  (`delivery_date, region, 8 metrics`), 6 rows per date. This spec keeps the same row shape and
  metric names.
- `src/parse/grid/state/` — the finished sibling: module split, schema style, metadata keys,
  staleness rule, empty-block rule, non-blocking failures and CLI conventions. This spec copies all
  of them and changes only the workbook anchors, the schema and the payload shape.
- `src/ingest/grid/` — production ingest: canonical live `.xls` per date, `content_hash`,
  `bronze_path`, `existing_dates`, `missing_dates`, CLI helpers.
- `src/pyproject.toml` — **already carries `xlrd>=2.0.2`** (added by `006`), so this spec needs no
  dependency change. `.xls` is OLE2; polars/openpyxl cannot read it.
- `.gitignore` already ignores `*.xls`, `*.parquet`, `/data/`.
- `docs/grid/ai_notes.md` — workbook gotchas (sheet set changes mid-year, delivery vs reporting
  date, `MOP_E` layout).

## Workbook shape (verified against all 91 live files)

`MOP_E` Section A opens every workbook:

```
row 3/4   A. Power Supply Position at All India and Regional level
row 4/5   (blank) (blank) NR    | WR    | SR    | ER    | NER   | TOTAL | (blank)
row 5/6   Demand Met ... (MW)  | … six region values …            | …
row 6/7   Peak Shortage (MW)   | …
row 7/8   Energy Met (MU)      | …
row 8/9   Hydro Gen (MU)       | …
row 9/10  Wind Gen (MU)        | …                                  | …
row 10/11 Solar Gen (MU)*      | …
row 11/12 Energy Shortage (MU) | …
row 12/13 Maximum Demand Met During the Day (MW) | …
row 13/14 Time of Maximum Demand Met | …                           | …
row 14/15 B. Frequency Profile (%)
```

Verified over all 91 live workbooks (Aug–Oct 2026, 31/30/30, with **2026-10-06 the only missing
date**):

- The `A.` title is present in every file and is exactly
  `A. Power Supply Position at All India and Regional level`. It moves between row 3 and row 4
  (some files carry one extra blank row above it).
- The region header is **always the row immediately after the `A.` title**, with columns
  `2..7 == NR | WR | SR | ER | NER | TOTAL` and column 8 empty. `MOP_E` has 9 columns in every
  file.
- The title of the next section is exactly `B. Frequency Profile (%)` in every file, and it always
  sits immediately after the nine-row block (ten rows below the region header).
- The nine rows between the header and `B.` are eight metrics followed by a ninth
  `Time of Maximum Demand Met` row that carries clock values (`18:21`, …). That ninth row is **not a
  metric and is not in the schema**.
- The first two metric labels drift across five observed spellings while the values stay in the same
  rows: `Shoratge` (typo), `Peak Shortage` vs peak-shortage, `19:00hrs` vs `20:00hrs`, trailing
  notes, and `\n` inside the maximum-demand label. Metric names therefore come from **row position**,
  not from the label text — the same decision `006` made for Section C.
- `-` appears as a cell value only in `Wind Gen (MU)` (182 cells, all `ER`/`NER`). It is preserved
  verbatim as `-`, never nulled: dbt decides what "not reported" means.
- The workbook header carries `Date of Reporting: <next day>` ("Report for previous day"), so it is
  never compared to the bronze delivery date.

## Target layout

```
src/parse/grid/zonal/__init__.py
src/parse/grid/zonal/constants.py        # REGIONS, METRICS, COLUMNS, OUTPUT_SCHEMA, section anchors
src/parse/grid/zonal/models.py           # Plan, FileResult, Failure, ParseReport, ParseError
src/parse/grid/zonal/extract.py          # MOP_E Section A -> six region rows; structural checks
src/parse/grid/zonal/store.py            # silver path, stored hash, atomic parquet write/remove
src/parse/grid/zonal/parse.py            # one date: read bronze -> staleness -> extract -> write
src/parse/grid/zonal/sync.py             # live bronze dates in range -> gap/stale loop -> report
src/parse/grid/zonal/cli.py              # argparse, defaults, summary, exit codes
src/parse/grid/zonal/__main__.py         # `python -m parse.grid.zonal`
justfile                                 # grid-zonal-parse{,-backfill,-refresh,-gaps}
```

Rules:

- `src/parse/grid/__init__.py` already exists (`006`); no changes to the state package.
- Bronze discovery is reused, not reimplemented: `ingest.grid.sync.existing_dates()` decides which
  dates have a non-empty live bronze file (`archive/` is one directory deeper and excluded by
  construction), and `ingest.grid.store.bronze_path(day)` resolves the path.
- `content_hash` comes from `ingest.grid.store`, so "which bytes are the payload" is defined in
  exactly one place (plain sha256 of the raw workbook bytes).
- CLI defaults and logging helpers (`DEFAULT_START`, `TZ`, `default_end`, `parse_cli_date`,
  `configure_logging`) are imported from `ingest.grid.cli` / `ingest.grid.constants`, not
  duplicated (`parse/grid/state` sets this precedent).
- Paths come from root `config.toml` via `src/config.py`. Feed identity (`SOURCE`, `DEFAULT_START`,
  `TZ`) stays in `ingest.grid.constants`.
- Parse never scans `archive/` and never reads the manifest.
- `models.py`, `store.py`, `sync.py` and `cli.py` are duplicated into this package rather than
  factored into a shared `parse/grid/` module. This follows the existing `parse/iex` ↔
  `parse/iex_state` precedent and keeps each dataset package readable end to end; the only
  differences from `parse/grid/state` are the dataset directory, docstrings and the two anchors.

### Silver layout

```
data/silver/grid/zonal/2026-10/2026-10-27.parquet
data/silver/grid/zonal/2026-10/2026-10-27.parquet.tmp   # transient, replaced atomically
```

Expected volume: 91 files × 6 regions = **546 region-day rows**, 11 columns, a few KB per file
compressed.

## Schema

Payload: one row per published region, eight metric cells verbatim `Utf8`. No numeric casting —
that belongs downstream.

| Column | Source | Example |
|---|---|---|
| `delivery_date` | bronze filename stem (`YYYY-MM-DD`), `pl.Date` | `2026-10-27` |
| `region` | validated header label | `NR` |
| `demand_met_mw` | metric row 1, cols 2..7 | `64789.0` |
| `peak_shortage_mw` | metric row 2 | `0.0` |
| `energy_met_mu` | metric row 3 | `1300.0` |
| `hydro_gen_mu` | metric row 4 | `142.8` |
| `wind_gen_mu` | metric row 5 | `30.84`, `-` |
| `solar_gen_mu` | metric row 6 | `211.33` |
| `energy_shortage_mu` | metric row 7 | `1.0` |
| `max_demand_met_mw` | metric row 8 | `66448.0` |
| `source_file` | bronze path relative to the repo root | `data/bronze/grid/2026-10/2026-10-27.xls` |

- `region` is the published column label and takes exactly one of
  `NR`, `WR`, `SR`, `ER`, `NER`, `TOTAL`. **`TOTAL` is included** because the workbook publishes it
  in the same six-column block; it is not a geographic region and downstream may filter it.
- Rows are emitted in publication order `NR, WR, SR, ER, NER, TOTAL`, six per parquet.
- Metric names are the prototype's (`prototype/parsing/grid_zonal.py`), kept as the dbt contract.
  Note `demand_met_mw` is the *evening-peak* demand, while `max_demand_met_mw` is the day's maximum.
- `COLUMNS` is the eleven names in parquet order (above). `OUTPUT_SCHEMA` is `delivery_date` as
  `pl.Date`, `source_file` and `region` as `pl.String`, and the eight metrics as `pl.String`.
- Values are `str()` of the xlrd cell: numeric cells arrive as `64789.0`, `0.0`-style text; `-`
  stays text. dbt casts to numbers.

Structural deviation is a missing/undecodable `MOP_E` sheet, a missing/renamed `A.` or `B.` section
title, a region header that does not carry the six expected labels, or a metric block that is not
nine rows. It is reported per file. It is non-blocking: ERROR log, no parquet written for that date,
run continues. Cell values are never validated.

## Key constants

| Constant | Value |
|---|---|
| `SOURCE` | `grid` (from `ingest.grid.constants`) |
| `DATASET` | `zonal` |
| `SHEET_NAME` | `MOP_E` |
| `SECTION_A` | `A. Power Supply Position at All India and Regional level` — exact title (whitespace-collapsed) of the row that starts the block |
| `SECTION_B` | `B. Frequency Profile (%)` — exact title (whitespace-collapsed) of the row that ends the block |
| `REGIONS` | `("NR", "WR", "SR", "ER", "NER", "TOTAL")` |
| `REGION_INDICES` | `(2, 3, 4, 5, 6, 7)` |
| `METRICS` | `demand_met_mw`, `peak_shortage_mw`, `energy_met_mu`, `hydro_gen_mu`, `wind_gen_mu`, `solar_gen_mu`, `energy_shortage_mu`, `max_demand_met_mw` |
| `BLOCK_ROWS` | `9` — eight metric rows plus the excluded `Time of Maximum Demand Met` row |
| `COLUMNS` | `delivery_date`, `region`, `METRICS`, `source_file` |
| `PROVENANCE` | `delivery_date` (`pl.Date`), `source_file` |
| `SOURCE_SHA_KEY` | `source_sha256` |
| `SOURCE_PATH_KEY` | `source_path` |
| `PARSED_AT_KEY` | `parsed_at` |
| `DEFAULT_START` | `2026-08-01` (from `ingest.grid.constants`) |
| `TZ` | `Asia/Kolkata` (from `ingest.grid.constants`) |
| Compression | polars default (`zstd`) |
| `SILVER_DIR` | from `config.toml`, resolved by `src/config.py` |
| `SILVER_SOURCE_DIR` | `SILVER_DIR / SOURCE / DATASET` → `data/silver/grid/zonal` |

No new `config.toml` values and no new dependencies are needed.

## Task 1 — Parse and write one date

Ships: `src/parse/grid/zonal/{__init__,constants,models,extract,store,parse}.py`, plus a temporary
`python -m parse.grid.zonal.parse DATE` entrypoint used only for manual verification (removed in
Task 3).

Behaviour:

1. Resolve `bronze = bronze_path(day)`; read its bytes. A read error is a `ParseError`.
2. `sha = content_hash(data)` from `ingest.grid.store`.
3. Compare against the parquet's stored `source_sha256`; equal and not `refresh` → `unchanged`.
4. Extract with `xlrd.open_workbook_xls(file_contents=data)`:
   - `sheet_by_name("MOP_E")`; a missing sheet or an unreadable workbook is a `ParseError` with the
     date in the message. The open is wrapped in
     `(XLRDError, IndexError, TypeError, struct.error, ValueError)` — xlrd 2.x raises `XLRDError`
     for a non-OLE2/HTML file but `IndexError` for a truncated OLE2 sector table and `TypeError` for
     zero bytes, and all must be per-date failures (see `006` rev 3).
   - Require `sheet.ncols >= 8` (the widest column read is index 7).
   - Find the row whose col 0 whitespace-collapses to `SECTION_A`; absent → `ParseError`.
   - The **next row** is the region header: require `cells[2:8] == REGIONS`, else `ParseError`.
   - Scan forward to the next row whose col 0 starts with `B.`; its whitespace-collapsed title must
     equal `SECTION_B`, and a renamed/missing `B.` row is a `ParseError`.
   - Take the rows strictly between the region header and that `B.` row, dropping fully-empty rows.
     Zero rows is `empty`. Exactly `BLOCK_ROWS` (9) rows is the only valid shape; anything else is
     a `ParseError` (this catches a dropped/inserted metric row, which would otherwise shift the
     positional metric names).
   - The first eight kept rows are the metrics; the ninth (`Time of Maximum Demand Met`) is excluded
     by position. Every metric row is trimmed to its six region cells (indices 2..7); a row narrower
     than 8 cells is a structural deviation.
5. Build `pl.DataFrame` from six `[region, metric1..metric8]` rows as `pl.String`, prepend
   `delivery_date` (`pl.Date`, from the filename stem) and append `source_file` (relative path),
   then select to `OUTPUT_SCHEMA` in `COLUMNS` order.
6. Write atomically: `frame.write_parquet(<path>.tmp, metadata=…)` then `os.replace`. Metadata holds
   `source_sha256`, `source_path`, `parsed_at` (UTC). Create the month directory first.
7. Return `FileResult(delivery_date, status, path, rows, sha256)` where status is
   `written | unchanged | empty`.

Human reviewer criterion:

- `uv run --directory src python -m parse.grid.zonal.parse 2026-10-27` writes
  `data/silver/grid/zonal/2026-10/2026-10-27.parquet`.
- `pl.read_parquet(path).shape` is `(6, 11)`; `delivery_date` is `Date`, the other ten columns are
  `String`.
- Row order is `NR, WR, SR, ER, NER, TOTAL`; the `NR` row is
  `('NR', '64789.0', '0.0', '1300.0', '142.8', '30.84', '211.33', '1.0', '66448.0')`, the `TOTAL`
  row has `demand_met_mw == "219283.0"` and `energy_met_mu == "4865.17"`, and the `ER` row's
  `wind_gen_mu == "-"` (text, not null — the prototype would have produced null here).
- `delivery_date == date(2026, 10, 27)` and
  `source_file == "data/bronze/grid/2026-10/2026-10-27.xls"`.
- `pl.read_parquet_metadata(path)["source_sha256"]` equals
  `content_hash(Path("data/bronze/grid/2026-10/2026-10-27.xls").read_bytes())` — the live bytes, not
  the manifest row.
- Re-running the same date reports `unchanged` and does not rewrite the file.
- `python -m parse.grid.zonal.parse 2026-08-01` writes `(6, 11)` rows with `NR`
  `demand_met_mw == "84846.0"` — proving the `A.`-anchored header works when there is an extra blank
  row above `A.` (title at row 3 instead of 4).
- `python -m parse.grid.zonal.parse 2026-09-29` writes `(6, 11)` with `NR`
  `demand_met_mw == "69056.0"` — the `Shoratge`/`19:00hrs`-style label drift does not change the
  mapping.
- Deleting the `A.` title row (or the `B.` title row) from a hand-made bronze copy makes that date
  fail with an ERROR and write no parquet; so does deleting one metric row (the block is then eight
  rows).
- A hand-made bronze file that is not a valid `.xls` fails that date with an ERROR and writes no
  parquet.

## Task 2 — Parse a range with staleness detection

Ships: `src/parse/grid/zonal/sync.py`.

Interface:

- `parse_range(start, end, *, refresh=False, dry_run=False) -> ParseReport`.
- Candidate dates are `ingest.grid.sync.existing_dates()` filtered to `start…end` inclusive. The
  unit is a delivery date, so there is no month rounding (unlike `iex_state`).
- Missing bronze in the range is ingest's concern and is not a failure, but the missing dates are
  logged as one WARNING at the start of a range run. In the Aug–Oct window that is exactly
  **2026-10-06**.
- Per date: skip when the stored `source_sha256` matches the bronze `content_hash`; parse otherwise
  (or always on `--refresh`). A failing date is recorded and does not stop the range.
- `--dry-run` reports what each date would do (`parse` / `up to date` / `empty`) and writes nothing.
- `ParseReport` counts: `files`, `written`, `unchanged`, `empty`, `failed[(date, reason)]`.

Human reviewer criterion:

- `uv run --directory src python -m parse.grid.zonal.sync 2026-08-01 2026-10-31` writes one parquet
  per live bronze date and ends `91 bronze files, 91 written, 0 unchanged, 0 empty, 0 failed`
  (plus one WARNING naming 2026-10-06 as missing bronze — not a failure). The 91 parquets total
  **546 rows**, six each.
- Re-running the same range ends `91 unchanged`, rewrites nothing (file mtimes unchanged).
- Stripping the metadata from one parquet (rewrite it without `metadata=`) and re-running rewrites
  exactly that date and leaves the rest unchanged.
- `--refresh` rewrites every date in range.
- `--dry-run` lists 91 dates it would parse and touches nothing.
- A corrupt/malformed bronze workbook is logged at ERROR, appears in `failed`, and the remaining
  dates still parse.

## Task 3 — CLI and just targets

Ships: `src/parse/grid/zonal/{cli,__main__}.py`, final `justfile` (temporary single-date entrypoint
from Task 1 removed).

Interface:

```
python -m parse.grid.zonal [start] [end] [--refresh] [--dry-run]
```

- `start` defaults to `2026-08-01`; `end` defaults to today in `Asia/Kolkata` (same as ingest).
- `YYYY-MM-DD` only; `start > end` is a usage error.
- Exit codes: `0` clean run (including empty/up-to-date), `1` one or more dates failed to parse,
  `2` bad arguments.
- Loguru to stderr, one INFO line per date, then a summary
  `files / written / unchanged / empty / failed` plus each failed date and reason at ERROR.

justfile additions (existing targets unchanged):

```
grid-zonal-parse start="" end="":
    uv run --directory src python -m parse.grid.zonal {{start}} {{end}}

grid-zonal-parse-backfill start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.grid.zonal {{start}} {{end}}

grid-zonal-parse-refresh start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.grid.zonal {{start}} {{end}} --refresh

grid-zonal-parse-gaps start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.grid.zonal {{start}} {{end}} --dry-run
```

`start`/`end` default to empty so Python's own defaults apply and extra CLI arguments reach
argparse instead of `just` treating them as recipe names (see `PAPERCUTS.md`).

Human reviewer criterion:

- `just grid-zonal-parse-backfill` on a fresh `data/silver/grid/zonal/` writes the whole Aug–Oct
  window (91 parquets, 546 rows total) and exits 0, with the single 2026-10-06 missing-bronze
  WARNING.
- `just grid-zonal-parse` immediately after prints `91 bronze files, 0 written, 91 unchanged`,
  exit 0.
- `just grid-zonal-parse 2026-09-01 2026-08-01` prints a usage message, exits 2, writes nothing.
- `just grid-zonal-parse-gaps` lists the dates that would be parsed and touches nothing.
- Replace one live workbook with a non-`.xls` file, delete its parquet, and run
  `just grid-zonal-parse`: it logs an ERROR for that date, still parses every other one, and exits
  1. Restore the file and rerun; it exits 0.

## Adjacent tasks (deliberately out of scope)

- `dbt` `silver_staging`: concat `data/silver/grid/zonal/**/*.parquet`, cast `delivery_date`, cast
  the eight measures to numbers (including the `-` sentinel), and decide whether `TOTAL` is kept as
  a region or separated. The per-file layout and eleven-column schema are the contract.
- `dbt` state/zonal joins: `grid/state` is per-entity, `grid/zonal` per region; relating them
  (sum of states vs regional totals) is a modelling decision, not parsing.
- A shared `parse/grid/{models,store,sync,cli}.py` that both `state` and `zonal` import, removing
  the deliberate duplication this spec accepts. A separate cleanup across both packages.
- MOP_E1 (ISTS bulk consumers) and the other sheets (`IR-Line`, `CrossBorder`, `TimeSeries`); the
  sheet set itself changes mid-year, so a parser for them must not assume a fixed sheet list.
- Orchestration: a cron/orchestrator that runs `just grid-ingest` → `just grid-state-parse` →
  `just grid-zonal-parse` after the IEX chain, and alerts on a non-zero exit.
- README layer documentation and end-to-end tests; the repo has no test suite yet.

## Deferred / for review

- **`TOTAL` reconciliation.** `TOTAL` is parsed as published. Asserting
  `TOTAL == NR + WR + SR + ER + NER` would be a consistency check, not a structural one, and it
  risks failing valid data when a region is revised; not done.
- **The ninth row (`Time of Maximum Demand Met`).** Excluded by position because nothing consumes
  it. Adding `time_of_max_demand_met` (text) is a one-column schema change. Its label is not
  validated; only the nine-row shape is.
- **Metric label drift.** Five label spellings are observed for the first two rows. Names are
  positional and the labels are never matched, so a reordered metric row would silently shift
  names; the nine-row guard catches insertions/deletions but not reordering. Reordering has not
  been observed and would need a label-based guard if it ever occurs.
- **`-` cells.** Preserved as text in `wind_gen_mu`; dbt decides whether it means null or zero.
- **Silver archive.** Superseded parquet is replaced in place, not archived; silver is reproducible
  from bronze archive + manifest.
- **Partial-run resume.** A failed date simply retries on the next run; there is no checkpoint.
- **Completeness checks.** The parser writes whatever the valid block holds (always six regions); it
  does not assert that `TOTAL` is present or that the values are non-empty.

## Decisions taken

- One parquet per bronze date under `data/silver/grid/zonal/YYYY-MM/`, mirroring the bronze tree;
  no concatenation in the parser.
- The package is `src/parse/grid/zonal/`, beside `src/parse/grid/state/`, and silver keeps one root
  per dataset (`silver/grid/state`, `silver/grid/zonal`) so a dbt glob cannot mix schemas.
- Table extraction is anchored on the exact `A.` title, then the adjacent region header, then the
  exact `B. Frequency Profile (%)` title, not on the prototype's `slice(3, 8)`: the blank rows above
  `A.` move the title between rows 3 and 4, and a renamed/reordered section must fail the date
  rather than silently truncate or over-run the metrics.
- Metric names come from row position, not labels, because the labels drift (typos, clock-time
  notes, embedded newlines). The block must be exactly nine rows: eight metrics plus the excluded
  time row.
- Row shape is wide: one row per published region (six rows per parquet), eight metric columns, plus
  provenance. This matches the prototype's final table and the sibling state dataset's wide style.
- Payload cells are verbatim `Utf8`; no numeric casting, no value validation. `-` stays text.
- `TOTAL` is a row like any other region, in publication order last.
- `region` is validated against the six published labels rather than mapped from a constant: the
  header row is the only place the labels appear, so a new/renamed column fails the date loudly.
- The parser package duplicates `models`/`store`/`sync`/`cli` from `parse/grid/state` (the
  `parse/iex` ↔ `parse/iex_state` precedent) instead of introducing a shared `parse/grid` module.
- Staleness is bronze-hash based: `ingest.grid.store.content_hash` stored in parquet metadata under
  the same keys as `parse/iex` and `parse/grid/state`. Mtime is not used.
- Zero-row payloads write no parquet and are not failures; any previously written parquet for that
  date is removed.
- Ranges are plain delivery dates (no month rounding); missing bronze is ingest's concern and not a
  failure. `--refresh` / `--dry-run` mirror ingest and the other parsers.
- File writes are atomic (`.tmp` + `os.replace`); parquet metadata is written in the same call.
- `xlrd` is already a dependency (`006`); no `pyproject.toml` or `config.toml` change.

## Prerequisites

- `uv sync --directory src` (already satisfied: `xlrd>=2.0.2` landed with `006`).
- `just` on the machine (`brew install just`) if not already installed.

## TODO

Commit hashes are filled in after the human commits each step. Do not start a task until the previous
one is reviewed and committed.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed | c4ee117 | done |
| 1 | One-date parse: A/B anchors + positional metrics + atomic parquet write | ac14aae | done |
| 2 | Range parse: bronze date discovery + staleness/empty loop | fdd1ce6 | done |
| 3 | CLI + `just grid-zonal-parse*` | `d58023e` | done |

## Completion

Closed 2026-11-30. The design did not change after rev 1, so the revision table is unchanged.

Verified against the live data that ships with this repo:

- `data/silver/grid/zonal/` holds 91 parquets and **546 rows**, six per date, the count the spec
  predicted.
- `2026-10/2026-10-27.parquet` is `(6, 11)`: `delivery_date` is `Date`, the other ten columns are
  `String`. Rows are `NR, WR, SR, ER, NER, TOTAL`; the `NR` row is
  `('NR', '64789.0', '0.0', '1300.0', '142.8', '30.84', '211.33', '1.0', '66448.0')`, `TOTAL` has
  `demand_met_mw == "219283.0"` / `energy_met_mu == "4865.17"`, and `ER` / `NER` keep
  `wind_gen_mu == "-"` as text.
- `source_file == "data/bronze/grid/2026-10/2026-10-27.xls"` and the parquet's `source_sha256`
  equals `content_hash()` of the live bronze bytes.
- A full `2026-08-01 … 2026-10-31` run ends `91 bronze files, 0 written, 91 unchanged, 0 empty,
  0 failed`, with the one WARNING naming `2026-10-06` as missing bronze, exit 0. Re-running rewrote
  nothing.
- `just grid-zonal-parse 2026-09-01 2026-08-01` prints the usage error and exits 2 without writing.
- `just grid-zonal-parse-gaps` on the populated window reports `91 unchanged` (all up to date) and
  writes nothing; on a date with a bad workbook it reports that date as failed and exits 1 without
  touching silver.
- Replacing `2026-10-30.xls` with a non-`.xls` file and deleting its parquet makes that date log an
  ERROR (`unreadable workbook … Expected BOF record`), write no parquet and exit 1, while the rest
  of the range still parses; restoring the workbook rewrites exactly that date and the range returns
  to 91 unchanged.

Known deviation, accepted rather than fixed here: `parse/grid/zonal/{models,store,sync,cli}.py`
duplicate their `parse/grid/state` counterparts, exactly as the spec decided; collapsing both into a
shared `parse/grid/` module is the separate cleanup already listed under adjacent tasks.

Out of scope as listed: the dbt `silver_staging` concat/cast, state/zonal joins, MOP_E1 and the
other sheets, orchestration, README layer docs and tests.
