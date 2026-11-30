# IEX Day-Ahead Market Parsing

**Spec revision: 1** — see [Spec revisions](#spec-revisions).

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-29 | Initial spec: one parquet per bronze file, declared schema, bronze-hash staleness via parquet metadata, non-blocking failures, CLI and just targets. |

## Overall task

Replace the ad-hoc `prototype/parsing/iex.py` with a production parsing CLI at `src/parse/iex/`
that turns each bronze `.rsc` payload into **one parquet file** in the root silver layer
(`data/silver/iex/`).

Parsing is strictly per-file:

- One bronze file → one parquet file. **No concatenation.** `dbt` owns the concat of parquet files
  into the silver/staging model.
- Pure parsing only: read the payload's `reportData.records`, keep every value verbatim as text,
  add file provenance. No value validation, no casting of numbers, no dedupe, no
  completeness/96-row checks, no date/period reconciliation.
- Two failure classes only, both **non-blocking**: the payload cannot be read/decoded, or its
  records deviate from the declared schema. Each is logged at ERROR for that date and the run
  continues; the CLI exits `1` if any occurred. There is no external alert channel in the repo —
  the ERROR log + exit code is the alert.
- Informational outcomes (zero records, already up to date) are never alerts.

`prototype/` stays untouched. It remains the reference implementation.

## Why per-file, no concat

The bronze layer (`spec/001-iex-ingest.md`) is already `YYYY-MM/YYYY-MM-DD.rsc`, one delivery date
per file, with superseded bytes under `archive/<date>/`. Mirroring that shape in silver
(`data/silver/iex/YYYY-MM/YYYY-MM-DD.parquet`) gives:

- A 1:1 date → parquet mapping, so "is this date parsed?" needs no lookup.
- Concat and schema standardisation stay in `dbt` (`silver_staging`), per the repo convention
  (dbt aggregates/derives; backend filters; frontend formats). The parser must not pre-empt that.
- A bronze revision maps to exactly one parquet to rewrite, not a whole-month table.

## Change detection (stale parquet)

A live bronze file can be superseded by a newer revision. Silver is derived and reproducible, so it
does not keep its own archive; instead each parquet records the bronze content hash in its parquet
key-value metadata:

| Metadata key | Value |
|---|---|
| `source_sha256` | bronze content hash, computed by `ingest.iex.hashing.content_hash` |
| `source_path` | bronze path relative to the repo root |
| `parsed_at` | UTC ISO-8601 timestamp |

On every run, for each bronze date in range:

1. No parquet → parse and write.
2. Parquet exists, `source_sha256` equals the current bronze `content_hash` → `unchanged`, no write.
3. Parquet exists but metadata is missing/different (or the parquet/parquet metadata is unreadable,
   or the bronze `2:` row is absent) → stale, parse and atomically replace.
4. `--refresh` → parse every date in range regardless of (2).

Reusing `content_hash` (not raw sha256, not mtime) means a re-fetch that changes only the RSC render
clock / bundler ids does not trigger a reparse, and a superseded payload always does.

## Zero-record payloads

IEX returns a valid `200` body with zero records for dates that are not published yet, and ingest
stores it deliberately (`001` rev 4). Parse treats zero records as an informational `empty`
outcome, not a failure:

- Log at INFO (`0 records, skipped`), write no parquet.
- If a parquet already exists for that date (a superseded bronze replaced published data with an
  empty body), **remove it** — keeping a parquet whose source no longer contains those rows would
  be untruthful. Bronze archive + manifest still retain the old bytes.
- Consequence: an empty date is re-read on every run (≈62 KB, cheap) until bronze is refreshed with
  data. No parquet is the signal "nothing parsed yet".

## Starting point

- `prototype/parsing/iex.py` — month loop, `json.loads` of the `2:` RSC line, `reportData` walk,
  `pl.DataFrame(records, infer_schema_length=None)`, diagonal concat, CSV output.
- `src/ingest/iex/` — production ingest: per-day bronze files, `content_hash`, `bronze_path`,
  `existing_dates`, CLI conventions.
- `src/parse/` — empty.
- `src/pyproject.toml` — `httpx`, `loguru`, `msgspec`; polars not yet a dependency.
- `.gitignore` already ignores `*.rsc`, `*.parquet`, so `data/` stays untracked.

## Target layout

```
config.toml                     # add [paths] silver_dir = "data/silver"
src/config.py                   # add SILVER_DIR
src/pyproject.toml              # add polars
src/parse/__init__.py
src/parse/iex/__init__.py
src/parse/iex/constants.py      # COLUMNS, OUTPUT_SCHEMA, metadata keys; imports SOURCE/DEFAULT_START/TZ
src/parse/iex/models.py         # msgspec Structs (FileResult, Failure, ParseReport) + ParseError
src/parse/iex/extract.py        # RSC `2:` row -> reportData -> records; structural checks only
src/parse/iex/store.py          # silver path, stored hash, atomic parquet write/remove
src/parse/iex/parse.py          # one date: read bronze -> staleness -> extract -> write
src/parse/iex/sync.py           # bronze dates in range -> gap/stale loop -> report
src/parse/iex/cli.py            # argparse, defaults, summary, exit codes
src/parse/iex/__main__.py       # `python -m parse.iex`
justfile                        # parse, parse-backfill, parse-refresh, parse-gaps
```

Rules:

- Bronze discovery is reused, not reimplemented: `ingest.iex.sync.existing_dates()` decides which
  dates have a live bronze file (zero-byte files count as missing), and
  `ingest.iex.store.bronze_path(day)` resolves the path. Parse does not add its own gap rules.
- `content_hash` and `payload_row` come from `ingest.iex.hashing`, so "which bytes are the payload"
  is defined in exactly one place.
- CLI defaults and logging helpers (`DEFAULT_START`, `TZ`, `default_end`, `parse_cli_date`,
  `LOG_FORMAT`) are imported from `ingest.iex` where already defined, not duplicated.
- Paths come from root `config.toml` via `src/config.py`. Feed identity stays in constants.
- Parse never scans `archive/` and never reads the manifest.

### Silver layout

```
data/silver/iex/2026-08/2026-08-01.parquet
data/silver/iex/2026-08/2026-08-01.parquet.tmp      # transient, replaced atomically
```

Expected volume ≈ 92 files × ~96 rows × ~10 text columns, a few KB each compressed.

## Schema

Payload fields, all verbatim `Utf8` (no numeric casting — that belongs downstream):

| Column | Payload key | Example |
|---|---|---|
| `date` | `date` | `01-08-2026` |
| `period` | `period` | `00:00 - 00:15` |
| `purchase_bid` | `purchase_bid` | `16703.20` |
| `sell_bid` | `sell_bid` | `4911.50` |
| `mcv` | `mcv` | `4645.10` |
| `final_scheduled_volume` | `final_scheduled_volume` | `4645.10` |
| `mcp` | `mcp` | `10000.00` |
| `congestion` | `congestion` | `NO` |

Provenance, appended after the payload columns:

| Column | Type | Value |
|---|---|---|
| `delivery_date` | `Date` | from the bronze filename stem (`YYYY-MM-DD`) |
| `source_file` | `String` | bronze path relative to the repo root |

Schema deviation is any record whose key set differs from the eight payload columns (missing or
unexpected keys). It is a **structural** failure reported per file — never a value check. It is
non-blocking: ERROR log, no parquet written for that date, run continues.

The payload's own `date` and the filename-derived `delivery_date` are not compared: that would be
data validation.

## Key constants

```toml
[paths]
data_dir   = "data"
bronze_dir = "data/bronze"
silver_dir = "data/silver"
```

| Constant | Value |
|---|---|
| `SOURCE` | `iex` (from `ingest.iex.constants`) |
| `COLUMNS` | the eight payload columns above, in that order |
| `OUTPUT_SCHEMA` | `COLUMNS` as `pl.String`, `delivery_date: pl.Date`, `source_file: pl.String` |
| `SOURCE_SHA_KEY` | `source_sha256` |
| `SOURCE_PATH_KEY` | `source_path` |
| `PARSED_AT_KEY` | `parsed_at` |
| `DEFAULT_START` | `2026-08-01` (from `ingest.iex.constants`) |
| `TZ` | `Asia/Kolkata` (from `ingest.iex.constants`) |
| Compression | polars default (`zstd`) |
| `SILVER_DIR` | from `config.toml`, resolved against the repo root by `src/config.py` |

## Task 1 — Parse and write one file

Ships: `config.toml` (`silver_dir`), `src/config.py` (`SILVER_DIR`), `src/pyproject.toml` (polars),
`src/parse/__init__.py`, `src/parse/iex/{__init__,constants,models,extract,store,parse}.py`, plus a
temporary `python -m parse.iex.parse DATE` entrypoint used only for manual verification (removed in
Task 3).

Behaviour:

1. Read the bronze bytes. Read the `2:` row with `ingest.iex.hashing.payload_row`; `json.loads` it.
2. Walk the JSON for a dict with a `reportData` dict containing `records` (prototype walk, unchanged).
   A missing row, invalid JSON, missing `reportData`, or `records` not being a list of dicts raises
   `ParseError` with the date in the message.
3. Empty record list → `empty`: remove any existing parquet for the date, write nothing, INFO log.
4. Otherwise check the union of record keys against `COLUMNS`. Missing or unexpected keys →
   `ParseError("schema deviation: …")`.
5. Build `pl.DataFrame(records)` (all payload values `Utf8`, verbatim), append `delivery_date`
   (`pl.Date`, from `datetime`/`date.fromisoformat(path.stem)`) and `source_file` (relative path),
   then cast/select to `OUTPUT_SCHEMA`.
6. Write atomically: `frame.write_parquet(<path>.tmp, metadata=…)` then `os.replace`. Metadata holds
   `source_sha256`, `source_path`, `parsed_at` (UTC). Create the month directory first.
7. Return `FileResult(delivery_date, status, path, rows, sha256)` where status is
   `written | unchanged | empty`.

Human reviewer criterion:

- `uv run --directory src python -m parse.iex.parse 2026-08-01` writes
  `data/silver/iex/2026-08/2026-08-01.parquet`.
- `pl.read_parquet(path).shape` is `(96, 10)`; the eight payload columns are `String`, plus
  `delivery_date` (`Date`) and `source_file` (`String`).
- Values are verbatim: `date == "01-08-2026"`, `period == "00:00 - 00:15"`,
  `mcp == "10000.00"`; `delivery_date == date(2026, 8, 1)` and
  `source_file == "data/bronze/iex/2026-08/2026-08-01.rsc"`.
- `pl.read_parquet_metadata(path)["source_sha256"]` equals the latest manifest `sha256` for
  `2026-08-01`.
- Re-running the same date reports `unchanged` and does not rewrite the file.
- A payload with an unexpected record key fails that date with a schema-deviation ERROR and writes
  no parquet.

## Task 2 — Parse a range with gap and staleness detection

Ships: `src/parse/iex/sync.py`.

Interface:

- `parse_range(start, end, *, refresh=False, dry_run=False) -> ParseReport`.
- Candidate dates come from `ingest.iex.sync.existing_dates()` filtered to `start…end` inclusive.
  Missing bronze in the range is not parse's concern and is not reported as a failure.
- Per date: skip when the stored `source_sha256` matches the bronze `content_hash`; parse otherwise
  (or always on `--refresh`). A failing date is recorded and does not stop the range.
- `--dry-run` reports what each date would do (`parse` / `up to date` / `empty`) and writes nothing.
- `ParseReport` counts: `files`, `written`, `unchanged`, `empty`, `failed[(date, reason)]`.

Human reviewer criterion:

- `uv run --directory src python -m parse.iex.sync 2026-08-01 2026-08-31` writes one parquet per
  live bronze date and ends `31 bronze files, 31 written, 0 unchanged, 0 empty, 0 failed`.
- Re-running the same range ends `31 unchanged`, rewrites nothing (file mtimes unchanged).
- Stripping the metadata from one parquet (rewrite it without `metadata=`) and re-running rewrites
  exactly that date and leaves the rest unchanged.
- `--refresh` rewrites every date in range.
- A corrupt/malformed bronze payload is logged at ERROR, appears in `failed`, and the remaining
  dates still parse.

## Task 3 — CLI and just targets

Ships: `src/parse/iex/{cli,__main__}.py`, final `justfile` (temporary single-date entrypoint from
Task 1 removed).

Interface:

```
python -m parse.iex [start] [end] [--refresh] [--dry-run]
```

- `start` defaults to `2026-08-01`; `end` defaults to today in `Asia/Kolkata` (same as ingest).
- `YYYY-MM-DD` only; `start > end` is a usage error.
- Exit codes: `0` clean run (including empty/up-to-date), `1` one or more dates failed to parse,
  `2` bad arguments.
- Loguru to stderr, one INFO line per date, then a summary
  `files / written / unchanged / empty / failed` plus each failed date and reason at ERROR.

justfile:

```
parse:
    uv run --directory src python -m parse.iex

parse-backfill start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.iex {{start}} {{end}}

parse-refresh start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.iex {{start}} {{end}} --refresh

parse-gaps start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m parse.iex {{start}} {{end}} --dry-run
```

Human reviewer criterion:

- `just parse-backfill` on a fresh `data/silver/` writes the whole Aug–Oct window and exits 0.
- `just parse` immediately after prints `92 bronze files, 0 written, 92 unchanged`, exit 0.
- `just parse 2026-09-01 2026-08-01` prints a usage message, exits 2, writes nothing.
- `just parse-gaps` lists dates that would be parsed and touches nothing.
- Back up `data/bronze/iex/2026-08/2026-08-01.rsc`, replace it with a file lacking the `2:` row,
  and delete the matching parquet. `just parse` logs an ERROR for `2026-08-01`, still parses every
  other date, and exits 1. Restore the file and rerun; it exits 0.

## Adjacent tasks (deliberately out of scope)

- `dbt` `silver_staging`: concat `data/silver/iex/**/*.parquet`, cast types, standardise columns.
  The per-file parquet layout and schema are the contract for that model.
- Gold model and MCP forecast features.
- `src/parse/grid/` and `src/parse/iex_state/` — same per-file pattern on their bronze shapes.
- Orchestration: a cron/orchestrator that runs `just ingest` then `just parse` and alerts on a
  non-zero exit. Parse deliberately has no notifier of its own.
- README layer documentation and end-to-end tests; the repo has no test suite yet.

## Deferred / for review

- **Silver archive.** Superseded parquet is replaced in place, not archived. Silver is reproducible
  from bronze archive + manifest, so keeping a second revision history would duplicate provenance.
  Revisit only if a consumer needs historical parquet bytes.
- **Partial-run resume.** A failed date simply retries on the next run; there is no checkpoint file.
- **One-row-at-a-time streaming.** Files are ~96 rows; whole-file frames are fine.

## Decisions taken

- One parquet per bronze date under `data/silver/iex/YYYY-MM/`, mirroring the bronze tree; no
  concatenation in the parser.
- Declared eight-column `Utf8` payload schema plus `delivery_date: Date` and `source_file: String`.
  No value casting or validation.
- Staleness is bronze-hash based: `content_hash` (render clock and `$L` ids blanked, as in ingest)
  is stored in parquet metadata and compared on each run. Mtime is not used.
- Zero-record payloads write no parquet and are not failures; any previously written parquet for
  that date is removed.
- Failures are per-file and non-blocking: unreadable/undecodable payload or schema deviation →
  ERROR log, no parquet, keep going, exit 1 at the end. No webhook/notifier.
- `--refresh` and `--dry-run` mirror the ingest CLI semantics; dates default to `2026-08-01` and
  today in IST.
- File writes are atomic (`.tmp` + `os.replace`); parquet metadata is written in the same call.
- `silver_dir` is configuration (`config.toml`), resolved against the repo root by `src/config.py`.

## Prerequisites

- `uv sync --directory src` after adding polars.
- `just` on the machine (`brew install just`) if not already installed.

## TODO

Commit hashes are filled in after the human commits each step. Do not start a task until the
previous one is reviewed and committed.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed | `d949351` | done |
| 1 | One-file parse: config + extract + schema + atomic parquet write | `699004a` | done |
| 2 | Range parse: bronze discovery + staleness/gap/empty loop | `81ea6c6` | done |
| 3 | CLI + `just parse` / `parse-backfill` / `parse-refresh` / `parse-gaps` | — | pending commit |
