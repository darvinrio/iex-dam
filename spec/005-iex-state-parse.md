# IEX State-wise DSM Parsing

**Spec revision: 2** — see [Spec revisions](#spec-revisions).

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-30 | Initial spec: one parquet per bronze state-month, `selectolax` table extraction, declared nine-column Utf8 schema, bronze-hash staleness via parquet metadata, non-blocking failures, month-rounded range, CLI and just targets. |
| 2 | 2026-11-30 | `iex-state-parse` takes optional `start`/`end` so the usage-error criterion reaches argparse instead of failing inside `just`. A live bronze slug that is not in `STATE_BY_SLUG` is an explicit per-file failure class rather than a `KeyError` that aborts the range. |

## Overall task

Replace the ad-hoc `prototype/parsing/iex_state.py` with a production parsing CLI at
`src/parse/iex_state/` that turns each bronze **state-month** page into **one parquet file** in the
root silver layer (`data/silver/iex_state/DAM/`).

Parsing is strictly per-file:

- One bronze file → one parquet file. **No concatenation.** `dbt` owns the concat of parquet files
  into the silver/staging model.
- Pure parsing only: read `table#example tbody tr`, keep every `<td>` value verbatim as text, add
  file provenance. No value validation, no casting of numbers or dates, no dedupe, no completeness
  checks (96-blocks-per-day, 28–31 days per month), no row-date-within-month reconciliation.
- Three failure classes only, all **non-blocking**: the payload cannot be read (missing/untagged
  `table#example`), a data row does not have the declared number of cells, or the bronze filename's
  slug is not a known state. Each is logged at ERROR for that state-month and the run continues; the
  CLI exits `1` if any occurred. The ERROR log + exit code is the alert; there is no external
  notifier in the repo.
- Informational outcomes (zero data rows, already up to date) are never alerts.

`prototype/` stays untouched. It remains the reference implementation.

## Why per-file, no concat

The bronze layer (`spec/003-iex-state-ingest.md`) is `DAM/YYYY-MM/<state_slug>.html` — one file per
state-month, with superseded bytes under `archive/<state_slug>/`. Mirroring that shape in silver
(`data/silver/iex_state/DAM/YYYY-MM/<state_slug>.parquet`) gives:

- A 1:1 state-month → parquet mapping, so "is this state-month parsed?" needs no lookup.
- Concat and schema standardisation stay in `dbt` (`silver_staging`), per the repo convention
  (dbt aggregates/derives; backend filters; frontend formats). The parser must not pre-empt that.
- A bronze revision maps to exactly one parquet to rewrite, not a whole-month table.

## Change detection (stale parquet)

A live bronze file can be superseded by a newer revision (`003`: `replaced` for an open month,
`superseded` for a closed one). Silver is derived and reproducible, so it does not keep its own
archive; instead each parquet records the bronze content hash in its parquet key-value metadata:

| Metadata key | Value |
|---|---|
| `source_sha256` | bronze content hash, computed by `ingest.iex_state.hashing.content_hash` |
| `source_path` | bronze path relative to the repo root |
| `parsed_at` | UTC ISO-8601 timestamp |

On every run, for each candidate state-month:

1. No parquet → parse and write.
2. Parquet exists, `source_sha256` equals the current bronze `content_hash` → `unchanged`, no write.
3. Parquet exists but metadata is missing/different (or the parquet/metadata is unreadable, or the
   file no longer contains a `table#example`) → stale, parse and atomically replace.
4. `--refresh` → parse every state-month in range regardless of (2).

Reusing `content_hash` (which already hashes only the `<table id="example">…</table>` region, so the
per-response WAF fingerprint in `<head>` is excluded) means a re-fetch that changes only site shell
does not trigger a reparse, and a superseded table always does. Mtime is not used.

## Zero-row payloads

IEX returns a valid `200` body with **zero data rows** for a state-month that is not published yet;
ingest stores it deliberately (`003` Task 1). Parse treats zero data rows as an informational `empty`
outcome, not a failure:

- Log at INFO (`0 rows, skipped`), write no parquet.
- If a parquet already exists for that state-month (a superseded bronze replaced published data with
  an empty body), **remove it** — keeping a parquet whose source no longer contains those rows would
  be untruthful. Bronze archive + manifest still retain the old bytes.
- Consequence: an empty state-month is re-read on every run (≈14 KB, cheap) until bronze is refreshed
  with data. No parquet is the signal "nothing parsed yet".

## Starting point

- `prototype/parsing/iex_state.py` — `LexborHTMLParser`, `table#example tbody tr`, five `<td>`s per
  row, state from the page's `selectpicker('val',[…])` line, rows filtered by `len(td) == 5`, CSV
  output, no staleness.
- `src/ingest/iex_state/` — production ingest: state-month bronze, `content_hash` / `table_region`,
  `bronze_path(month, state)`, `existing_state_months()`, `STATE_BY_SLUG`, `STATES`, CLI conventions.
- `src/parse/iex/` — the finished date-based parse. This spec copies its module split, schema style,
  metadata keys, staleness rule and CLI conventions, and adapts them from a date unit to a
  state-month unit.
- `src/pyproject.toml` — `httpx`, `loguru`, `msgspec`, `polars`; **`selectolax` not yet a dependency**
  (the prototype's env has it).
- `.gitignore` already ignores `*.html`, `*.parquet`, `/data/`.

## Target layout

```
src/pyproject.toml                     # add selectolax
src/parse/__init__.py
src/parse/iex_state/__init__.py
src/parse/iex_state/constants.py       # COLUMNS, OUTPUT_SCHEMA, metadata keys, silver layout
src/parse/iex_state/models.py          # msgspec Structs keyed by (month, state) + ParseError
src/parse/iex_state/extract.py         # table#example tbody tr -> rows; structural checks only
src/parse/iex_state/store.py           # silver path, stored hash, atomic parquet write/remove
src/parse/iex_state/parse.py           # one state-month: read bronze -> staleness -> extract -> write
src/parse/iex_state/sync.py            # live state-months in range -> gap/stale loop -> report
src/parse/iex_state/cli.py             # argparse, defaults, summary, exit codes
src/parse/iex_state/__main__.py        # `python -m parse.iex_state`
justfile                               # iex-state-parse, -backfill, -refresh, -gaps
```

Rules:

- Bronze discovery is reused, not reimplemented: `ingest.iex_state.sync.existing_state_months()`
  decides which state-months have a live bronze file (zero-byte files count as missing, `archive/` is
  excluded by construction), and `ingest.iex_state.store.bronze_path(month, state)` resolves the path.
  Parse does not scan `archive/` and never reads the manifest.
- `content_hash` and `table_region` come from `ingest.iex_state.hashing`, so "which bytes are the
  payload" is defined in exactly one place.
- State identity is read off the bronze **path**: `STATE_BY_SLUG` maps the slug back to the form value
  (`N3_Punjab`), which is split on the first `_` into `bid_area` (`N3`) and `state` (`Punjab`). Parse
  does not read the page's `selectpicker` shell.
- CLI defaults and logging helpers (`DEFAULT_START`, `TZ`, `default_end`, `parse_cli_date`,
  `LOG_FORMAT`, `configure_logging`) are imported from `ingest.iex` where already defined, not
  duplicated.
- Paths come from root `config.toml` via `src/config.py`. Feed identity (`SOURCE`, `SEGMENT`,
  `SEGMENT_NAMES`, `STATES`) stays in `ingest.iex_state.constants`.

### Silver layout

```
data/silver/iex_state/DAM/2026-10/N3_Punjab.parquet
data/silver/iex_state/DAM/2026-10/N3_Punjab.parquet.tmp   # transient, replaced atomically
```

Expected volume ≈ 105 state-months × ~2 880–2 976 rows × 9 text columns for the backfill window,
a few hundred KB each compressed.

## Schema

Payload cells, all verbatim `Utf8` (no numeric or date casting — that belongs downstream):

| Column | Source cell | Example |
|---|---|---|
| `delivery_date` | Delivery Date | `01/10/2026` |
| `time_period` | Time Period | `00:00-00:15` |
| `cleared_buy_mw` | Cleared Buy (MW) | `0.13` |
| `cleared_sell_mw` | Cleared Sell (MW) | `0` |
| `price_rs_mwh` | Price (Rs./MWh) | `10000` |

Provenance, appended after the payload columns, from the bronze path:

| Column | Type | Value |
|---|---|---|
| `bid_area` | `String` | region prefix of the state form value, e.g. `N3` |
| `state` | `String` | remainder of the form value, e.g. `Punjab`, `J&K`, `Goa (West)` |
| `month` | `String` | bronze month key, `YYYY-MM` |
| `source_file` | `String` | bronze path relative to the repo root |

`COLUMNS` is the five payload columns, in that order. `OUTPUT_SCHEMA` is those five as `pl.String`
plus the four provenance columns as `pl.String` (nine columns total).

Structural deviation is any **data row** whose `<td>` count differs from five (that is, 1–4 or 6+).
A `tr` with **zero** `<td>` cells is a blank/template node and is ignored, not a deviation. Deviation
is reported per file. It is non-blocking: ERROR log, no parquet written for that state-month, run
continues. Cell values are never validated.

> Note: unlike `parse/iex`, the payload's `delivery_date` is kept as the raw `dd/mm/YYYY` string, not
> a `Date` — the bronze filename here carries a state slug, not a date, and parsing dates is dbt's
> job. The two silver schemas are normalised in `silver_staging`.

## Key constants

| Constant | Value |
|---|---|
| `SOURCE` | `iex_state` (from `ingest.iex_state.constants`) |
| `SEGMENT` / `SEGMENT_NAMES` | `"1"` / `{"1": "DAM", ...}` (from ingest) |
| `STATE_BY_SLUG` | imported from `ingest.iex_state.sync` |
| `COLUMNS` | `delivery_date`, `time_period`, `cleared_buy_mw`, `cleared_sell_mw`, `price_rs_mwh` |
| `PROVENANCE` | `bid_area`, `state`, `month`, `source_file` (all `pl.String`) |
| `SOURCE_SHA_KEY` | `source_sha256` |
| `SOURCE_PATH_KEY` | `source_path` |
| `PARSED_AT_KEY` | `parsed_at` |
| `DEFAULT_START` | `2026-08-01` (from `ingest.iex.constants`) |
| `TZ` | `Asia/Kolkata` (from `ingest.iex.constants`) |
| Compression | polars default (`zstd`) |
| `SILVER_DIR` | from `config.toml`, resolved by `src/config.py` |
| `SILVER_SOURCE_DIR` | `SILVER_DIR / SOURCE / SEGMENT_NAMES[SEGMENT]` → `data/silver/iex_state/DAM` |

No new `config.toml` values are needed; `[paths] silver_dir` already exists.

## Task 1 — Parse and write one state-month

Ships: `src/pyproject.toml` (add `selectolax>=1.0.2`), `src/parse/__init__.py`,
`src/parse/iex_state/{__init__,constants,models,extract,store,parse}.py`, plus a temporary
`python -m parse.iex_state.parse MONTH STATE` entrypoint used only for manual verification (removed
in Task 3).

Behaviour:

1. Resolve `bronze = bronze_path(month, state)`; read its bytes. A read error is a `ParseError`.
2. `content_hash(data)` — raises `IngestError` (no `table#example`) → `ParseError` with the
   `month state` in the message.
3. Compare against the parquet's stored `source_sha256`; equal and not `refresh` → `unchanged`.
4. Extract rows with `LexborHTMLParser`: `tree.css("table#example tbody tr")`, each
   `td.text(strip=True)`. Ignore `tr` with zero `<td>`. Any remaining row with ≠ 5 cells →
   `ParseError("schema deviation: …")`.
5. Zero data rows → `empty`: remove any existing parquet, write nothing, INFO log.
6. Build `pl.DataFrame(rows, schema=COLUMNS, orient="row")`, append `bid_area` / `state` (from the
   path via `STATE_BY_SLUG` and a first-`_` split), `month`, and `source_file` (relative path), then
   cast/select to `OUTPUT_SCHEMA`. A slug with no `STATE_BY_SLUG` entry (a stray `*.html` in the live
   directory) is a `ParseError("unknown state slug: …")` before any frame is built — never a raw
   `KeyError`.
7. Write atomically: `frame.write_parquet(<path>.tmp, metadata=…)` then `os.replace`. Metadata holds
   `source_sha256`, `source_path`, `parsed_at` (UTC). Create the month directory first.
8. Return `FileResult(month, state, status, path, rows, sha256)` where status is
   `written | unchanged | empty`.

Human reviewer criterion:

- `uv run --directory src python -m parse.iex_state.parse 2026-10 N3_Punjab` writes
  `data/silver/iex_state/DAM/2026-10/N3_Punjab.parquet`.
- `pl.read_parquet(path).shape` is `(2976, 9)`; all nine columns are `String`.
- Values are verbatim: first row `delivery_date == "01/10/2026"`, `time_period == "00:00-00:15"`,
  `price_rs_mwh == "10000"`; last row `delivery_date == "31/10/2026"`,
  `time_period == "23:45-24:00"`; `bid_area == "N3"`, `state == "Punjab"`, `month == "2026-10"`,
  `source_file == "data/bronze/iex_state/DAM/2026-10/N3_Punjab.html"`.
- `pl.read_parquet_metadata(path)["source_sha256"]` equals the latest manifest `sha256` for
  `(2026-10, N3_Punjab)`.
- Re-running the same state-month reports `unchanged` and does not rewrite the file.
- A page with a zero-row table reports `empty`, writes no parquet, and removes any parquet already
  present for that state-month.
- A hand-made bronze file whose table has a 4-cell row fails that state-month with a
  schema-deviation ERROR and writes no parquet.

## Task 2 — Parse a range with gap and staleness detection

Ships: `src/parse/iex_state/sync.py`.

Interface:

- `parse_range(start, end, *, refresh=False, dry_run=False) -> ParseReport`.
- The range is rounded out to whole calendar months (`ingest.iex_state.sync.expected_months`), because
  the unit is a state-month. Candidate state-months are `existing_state_months()` filtered to those
  months — a mid-month `start`/`end` still covers the whole month, matching ingest.
- Missing bronze state-months in the range are reported as a WARNING (`expected_state_months` minus
  present) and are not failures; filling them is ingest's job.
- Per state-month: skip when the stored `source_sha256` matches the bronze `content_hash`; parse
  otherwise (or always on `--refresh`). A failing state-month is recorded and does not stop the range,
  and that includes an unknown state slug: a stray `*.html` in the live directory is a recorded
  failure, not an abort.
- `--dry-run` reports what each state-month would do (`parse` / `up to date` / `empty`) and writes
  nothing.
- `ParseReport` counts: `files`, `written`, `unchanged`, `empty`, `failed[(month, state, reason)]`.

Human reviewer criterion:

- `uv run --directory src python -m parse.iex_state.sync 2026-08-01 2026-10-31` writes one parquet per
  live bronze state-month and ends `105 bronze files, 105 written, 0 unchanged, 0 empty, 0 failed`.
- Re-running the same range ends `105 unchanged`, rewrites nothing (file mtimes unchanged).
- Stripping the metadata from one parquet (rewrite it without `metadata=`) and re-running rewrites
  exactly that state-month and leaves the rest unchanged.
- `--refresh` rewrites every state-month in range.
- A range entirely inside October (`2026-10-15 2026-10-16`) parses all 35 October state-months, not
  two days' worth.
- A corrupt/malformed bronze page is logged at ERROR, appears in `failed`, and the remaining
  state-months still parse.
- A hand-dropped `data/bronze/iex_state/DAM/2026-10/not_a_state.html` is logged at ERROR as an
  unknown state slug, appears in `failed`, writes no parquet, and the other 105 state-months still
  parse (exit 1).

## Task 3 — CLI and just targets

Ships: `src/parse/iex_state/{cli,__main__}.py`, final `justfile` (temporary single-state-month
entrypoint from Task 1 removed).

Interface:

```
python -m parse.iex_state [start] [end] [--refresh] [--dry-run]
```

- `start` defaults to `2026-08-01`; `end` defaults to today in `Asia/Kolkata` (same as ingest).
- `YYYY-MM-DD` only; `start > end` is a usage error.
- Exit codes: `0` clean run (including empty/up-to-date), `1` one or more state-months failed to
  parse, `2` bad arguments.
- Loguru to stderr, one INFO line per state-month, then a summary
  `files / written / unchanged / empty / failed` plus each failed state-month and reason at ERROR.

justfile additions (existing targets unchanged):

```
iex-state-parse start="" end="":
    uv run --directory src python -m parse.iex_state {{start}} {{end}}

iex-state-parse-backfill start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.iex_state {{start}} {{end}}

iex-state-parse-refresh start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.iex_state {{start}} {{end}} --refresh

iex-state-parse-gaps start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.iex_state {{start}} {{end}} --dry-run
```

Human reviewer criterion:

- `just iex-state-parse-backfill` on a fresh `data/silver/iex_state/` writes the whole Aug–Oct window
  and exits 0.
- `just iex-state-parse` immediately after prints `105 bronze files, 0 written, 105 unchanged`,
  exit 0.
- `just iex-state-parse 2026-09-01 2026-08-01` prints a usage message, exits 2, writes nothing.
- `just iex-state-parse-gaps` lists state-months that would be parsed and touches nothing.
- Remove the `table#example` block from one backed-up live file and delete its parquet. `just
  iex-state-parse` logs an ERROR for that state-month, still parses every other one, and exits 1.
  Restore the file and rerun; it exits 0.

## Adjacent tasks (deliberately out of scope)

- `dbt` `silver_staging`: concat `data/silver/iex_state/DAM/**/*.parquet`, cast `delivery_date` /
  `time_period` to dates/times, cast the three measures to numbers, standardise columns with the IEX
  day-ahead model. The per-file layout and nine-column schema are the contract for that model.
- GDAM/RTM: ingesting `SEGMENT=2/3` needs only a `constants.py` change; parse already keys off
  `<SEGMENT_NAME>/` in the path.
- `src/parse/grid/` and `src/parse/grid_state/` — the same per-file pattern on their bronze shapes.
- Orchestration: a cron/orchestrator that runs `just ingest` → `just parse` → `just iex-state-ingest`
  → `just iex-state-parse` and alerts on a non-zero exit.
- README layer documentation and end-to-end tests; the repo has no test suite yet.

## Deferred / for review

- **Per-delivery-date silver.** One parquet per state-month keeps the bronze→silver mapping 1:1 and
  lets dbt choose partitions. Splitting rows into per-day files would create ~92×35 files and moves a
  scheduling decision into the parser. Revisit only if a consumer needs date-partitioned parquet
  before dbt.
- **Silver archive.** Superseded parquet is replaced in place, not archived; silver is reproducible
  from bronze archive + manifest.
- **Within-month completeness.** A month file whose rows stop mid-month is written as-is; row counts
  and date coverage are dbt's/consumer's question, not a parse failure.
- **Partial-run resume.** A failed state-month simply retries on the next run; there is no checkpoint.

## Decisions taken

- One parquet per bronze state-month under `data/silver/iex_state/DAM/YYYY-MM/`, mirroring the bronze
  tree; no concatenation in the parser.
- Table extraction uses `selectolax.lexbor` (added to `src/pyproject.toml`) because the served HTML
  never closes `</tr>`; a regex row split collapses a whole month into one row.
- Declared nine-column `Utf8` schema: five payload cells verbatim plus `bid_area`, `state`, `month`,
  `source_file`. No value or date casting, no completeness checks.
- State provenance comes from the bronze **filename** (`STATE_BY_SLUG` → first-`_` split), not the
  page's `selectpicker` shell — the path is ingest's contract and `003` treats the shell as
  non-payload.
- A data row with ≠ 5 `<td>` cells is a structural failure for that file (no parquet, ERROR log);
  a `tr` with zero `<td>` is ignored as a blank node. No row is silently dropped.
- Staleness is bronze-hash based: `content_hash` (table region only) stored in parquet metadata under
  the same keys as `parse/iex`. Mtime is not used.
- Zero-row payloads write no parquet and are not failures; any previously written parquet for that
  state-month is removed.
- Ranges are rounded out to whole months, matching ingest; missing bronze is a WARNING, not a failure.
- Failures are per-file and non-blocking: unreadable payload, schema deviation, or an unknown state
  slug → ERROR log, no parquet, keep going, exit 1 at the end.
- A live bronze slug missing from `STATE_BY_SLUG` (a stray or hand-dropped `.html`) is a per-file
  failure, never a `KeyError` that aborts the range.
- `--refresh` and `--dry-run` mirror the ingest/parse CLI semantics; dates default to `2026-08-01`
  and today in IST.
- `iex-state-parse` takes optional `start`/`end` (both default to empty, so the placeholders vanish and
  Python's defaults apply). The usage-error criterion then reaches argparse instead of `just` treating
  the arguments as recipe names.
- File writes are atomic (`.tmp` + `os.replace`); parquet metadata is written in the same call.

## Prerequisites

- `uv sync --directory src` after adding `selectolax`.
- `just` on the machine (`brew install just`) if not already installed.

## TODO

Commit hashes are filled in after the human commits each step. Do not start a task until the previous
one is reviewed and committed.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed | `c7ef772` | done |
| 1 | One state-month parse: selectolax + extract + schema + atomic parquet write | `05849f9` | done |
| 2 | Range parse: state-month discovery + staleness/empty loop | `981970c`, `3abe490` | done |
| 3 | CLI + `just iex-state-parse*` | `a5ab984` | in review |
