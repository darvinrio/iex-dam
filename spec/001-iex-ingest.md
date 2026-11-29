# IEX Daily Ingest

**Spec revision: 5** — see [Spec revisions](#spec-revisions).

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-28 | Initial spec: per-day ingest, bronze layout, repair, CLI. |
| 2 | 2026-11-28 | **Revision rule ignores the RSC render clock.** Live probes during Task 1 showed every response embeds a fresh `"now":"$D<iso8601>Z"` render timestamp, so two fetches of the same unchanged day differ byte-for-byte. Hashing raw bytes therefore recorded every re-fetch as `superseded` — a duplicate archive copy and a `revision` bump with no change in market data — and made Task 1's "unchanged" criterion unreachable. `sha256` in the manifest and `<sha8>` in archive names are now taken over the payload with that one field blanked; bronze still stores the bytes exactly as received. Amends "Task 1" step 5 and "Decisions taken". |
| 3 | 2026-11-28 | **Module split and `msgspec`.** `ingest.py` is now wiring only; transport (`fetch.py`), payload decoding/validation/hashing (`payload.py`), bronze writes and the manifest (`store.py`) and the shared types (`models.py`) are separate modules. Runner types (`ManifestRow`, `DayResult`) are `msgspec.Struct`s, and the manifest line is encoded with `msgspec.json`. Amends "Target layout" and "Task 1 — Ships". |
| 4 | 2026-11-28 | **Ingest validates nothing but transport success.** Bronze is a dumb fetch-and-store tool: it writes the response bytes verbatim and makes no claim about their content. `decode_payload`, `validate_payload`, the `reportData` walk and the 96-record/date checks are deleted; `payload.py` becomes `hashing.py`, holding only `sha256_hex`/`content_hash` (whose render-clock regex is a byte-level substitution, not parsing). An empty `200` payload (an unpublished date) is now **written** with a revision — a truthful record that the day was asked for and nothing was published — and a later fetch supersedes it. Whether a payload is complete or usable is the downstream orchestrator's decision. `INTERVALS_PER_DAY` stays in `constants.py` as a declared downstream contract (ingest does not read it). `IngestError` now covers transport failures only. Also records a **deferred** idea: `just ingest` re-fetching `today-1 … today` unconditionally so empty payloads self-heal. Amends "Why daily", "Target layout", "Task 1", "Task 2", "Adjacent tasks" and "Decisions taken". |
| 5 | 2026-11-29 | **`repair.py` is now `sync.py`.** The range layer is not a mode you reach for when something is broken — it is what *every* invocation runs through, the daily `just ingest` included — so the module, its entrypoint, the function and the report type are renamed `sync.py`, `python -m ingest.iex.sync`, `sync()` and `SyncReport`. Behaviour is unchanged. Amends "Target layout", "Task 2" and the TODO table. |

## Overall task

Replace the monthly, ad-hoc `prototype/ingest/iex.py` with a production ingestion CLI at
`src/ingest/iex/` that pulls **one `.rsc` payload per delivery date** from the IEX Day-Ahead
Market snapshot endpoint into the root bronze layer (`data/bronze/iex/`).

One code path serves both jobs:

| Invocation | Range | Behaviour |
|---|---|---|
| `just backfill` | `2026-08-01` → `2026-10-31` (inclusive, overridable) | fetch every missing date in range |
| `just ingest` | `2026-08-01` → today (IST, inclusive) | fetch every missing date in range — the daily cron |

Both invocations are gap-driven: they never re-fetch a day that already has a bronze file unless
`--refresh` is passed. `just backfill` is not a separate mode — it is the same sync over an
explicit window, which is what makes it safe to re-run. "Present" means *asked and stored*, not
*has data* — ingest does not inspect payload content (see "Deferred / for review" for the tail
refresh that closes the gap for the newest day).

`prototype/` stays untouched. It remains the reference implementation for parsing.

## Why daily

`docs/iex/data.md` caps a single request at 31 days. Per-day requests sidestep that cap and give a
1:1 date→file mapping, which is the entire basis of gap detection and sync.

Live probes against the endpoint on 2026-11-28 established:

- `fromDate=toDate=2026-11-01` → `200`, 96 records, every record carrying `date="01-11-2026"`.
- `2026-12-15` (not yet published) → **`200 OK`, ~44 KB body, zero records**. Bronze stores it as a
  normal file at `revision: 1`: presence is not proof that a day has data. Refreshing the date once
  it is published supersedes that file, archive included. Deciding whether a stored payload is
  usable belongs to the downstream orchestrator, not to ingest.
- `2025-01-01` → 96 records, so history predates the Aug 2026 window. `2026-08-01` is a product
  default, not an API limit.

## Starting point

- `prototype/ingest/iex.py` — monthly puller. Names files by query params
  (`ONE_FOURTH_HOUR_SELECT_RANGE_01-08-2026_31-08-2026.rsc`), overwrites on refresh, restarts
  from scratch on every run.
- `src/` — empty. `data/` — empty. No `justfile`. No root `pyproject.toml`.
- `just` is not installed on this machine.
- `.gitignore` already excludes `*.rsc`, `*.csv`, `*.parquet`, so `data/` stays untracked.

## Target layout

```
config.toml                     # [paths] data_dir="data", bronze_dir="data/bronze"
                                # [ingest.iex] timeout_seconds=30
justfile                        # ingest, backfill
src/pyproject.toml              # project "ingest", python 3.12, httpx + loguru
src/config.py                   # loads root config.toml; DATA_DIR, BRONZE_DIR, settings
src/ingest/__init__.py
src/ingest/iex/__init__.py
src/ingest/iex/constants.py     # feed definition (endpoint, headers, interval, dp, formats, defaults)
src/ingest/iex/models.py        # msgspec structs (ManifestRow, DayResult, SyncReport, Failure) + IngestError
src/ingest/iex/fetch.py         # URL construction + retrying GET
src/ingest/iex/hashing.py      # content hash (blanks the RSC render clock); no parsing
src/ingest/iex/store.py         # bronze layout, atomic write, archive, manifest
src/ingest/iex/ingest.py        # one day: fetch -> store
src/ingest/iex/sync.py          # expected vs existing dates, gap-fill loop
src/ingest/iex/cli.py           # argparse, defaults, summary, exit codes
src/ingest/iex/__main__.py      # `python -m ingest.iex`
```

Rules:

- `src/config.py` locates `config.toml` by walking up from its own `__file__` and resolves
  `data_dir` **relative to the repo root**, so behaviour never depends on the working directory.
  It loads once at import; a missing or malformed file is a hard startup error.
- Runtime-tunable values (`timeout_seconds` today, most likely more later) live in `config.toml`.
  Feed identity lives in `src/ingest/iex/constants.py`. There is no in-code timeout default to
  silently fall back to.
- `src` is its own uv project. Because `just` runs recipes from the repo root, the entrypoint is
  `uv run --directory src python -m ingest.iex` — `src` has to be the working directory for
  `import ingest` and `import config` to resolve. Nothing is installed into the repo root.

### Bronze layout

```
data/bronze/iex/2026-08/2026-08-01.rsc                                      # live file
data/bronze/iex/2026-08/archive/2026-08-01/2026-08-01T143012Z_a1b2c3d4.rsc  # superseded bytes
data/bronze/iex/manifest.jsonl                                              # append-only fetch log
```

The live filename is the contract: `YYYY-MM-DD.rsc`, derived from the **delivery date**, never from
the query string. It is always the unsuffixed name, so "which is latest" needs no lookup — for a
human or for gap detection.

- Superseded bytes move to `archive/<date>/<mtime-in-UTC>_<sha8>.rsc`. The timestamp sorts; the
  hash disambiguates two writes in the same second.
- The archive is a nested directory, so a `<month>/*.rsc` glob can never pick it up.
- `manifest.jsonl` carries a per-date `revision` counter (1, 2, 3…) that increments only when the
  bytes actually change, plus `archive_path` for the superseded copy.

Expected volume ≈ 92 files × ~62 KB ≈ 5.6 MB for the backfill window.

## Key constants

Feed identity lives in `src/ingest/iex/constants.py`. Paths and environment-tunable values live in
root `config.toml`, read by `src/config.py`:

```toml
[paths]
data_dir   = "data"
bronze_dir = "data/bronze"

[ingest.iex]
timeout_seconds = 30
```

| Constant | Value |
|---|---|
| `SOURCE` | `iex` |
| `BASE_URL` | `https://www.iexindia.com/market-data/day-ahead-market/market-snapshot` |
| `HEADERS` | `{"rsc": "1"}` |
| `INTERVAL` | `ONE_FOURTH_HOUR` |
| `DP` | `SELECT_RANGE` |
| `URL_DATE_FMT` | `%d-%m-%Y` |
| `CLI_DATE_FMT` | `%Y-%m-%d` |
| `INTERVALS_PER_DAY` | `96` |
| `DEFAULT_START` | `2026-08-01` |
| `TZ` | `Asia/Kolkata` |
| `RETRY_ATTEMPTS` | `3` |
| `RETRY_BACKOFF` | `2.0` s, doubling (2 s, 4 s) |
| `DELAY_SECONDS` | `1.0` between outbound requests |
| `MANIFEST` | `<BRONZE_DIR>/iex/manifest.jsonl` |
| `TIMEOUT_SECONDS` | `30`, from `[ingest.iex] timeout_seconds` — config only, no code default |
| `DATA_DIR` / `BRONZE_DIR` | from `config.toml`, resolved against the repo root by `src/config.py` |

## Task 1 — Ingestion (one day, end to end)

Ships: `config.toml`, `src/pyproject.toml`, `src/config.py`,
`src/ingest/iex/{constants,models,fetch,hashing,store,ingest}.py`, and a temporary `just fetch DATE`
target used only for manual verification (removed in Task 3).

Behaviour of a one-day fetch:

1. Build the URL from `INTERVAL`, `DP`, and `fromDate = toDate = dd-mm-yyyy` (URL format differs
   from CLI format).
2. GET with `rsc: 1`, the configured 30 s timeout, redirects followed. Retry up to 3 attempts with
   2 s / 4 s backoff on timeout, transport error, 5xx, or 429 (honouring `Retry-After`). Fail fast
   on other 4xx.
3. Store the bytes **verbatim**. Ingest does not decode, parse, validate or count anything — not
   even the zero-record response for an unpublished date. Whatever the server returned for that
   delivery date, with its HTTP status having been accepted, becomes the bronze payload.
4. Write bytes atomically (`.tmp` then replace) and append one manifest row:
   `delivery_date, from_date, to_date, interval, dp, url, fetched_at (UTC), bytes, sha256,
   revision, local_path, status, archive_path`.
5. Revision rule: compare the new payload's sha256 against the **hash of the live file on disk**,
   not the manifest (so a hand-dropped file is still handled). Both hashes blank the RSC shell's
   render clock (`"now":"$D<iso8601>Z"`), which changes on every response even when the market data
   is identical — without that, no re-fetch could ever read as unchanged. Identical →
   `status="unchanged"`, no write, no revision bump. Different → create `archive/<date>/`, move the
   existing live file to `<mtimeZ>_<sha8>.rsc`, atomically write the new bytes to the live name,
   increment `revision`, and record `status="superseded"` with `archive_path`. No bytes are ever lost
   on refresh, and the live filename never changes shape.
6. Sleep 1 s between outbound requests. Cached/skipped days do not sleep.

Human reviewer criterion:

- `uv run --directory src python -m ingest.iex.ingest 2026-08-01` prints the path;
  `data/bronze/iex/2026-08/2026-08-01.rsc` is ≈62 KB and `manifest.jsonl` holds exactly one line
  with a sha256 and `revision: 1`.
- Re-running the same date reports `unchanged`, creates no second file, and appends one manifest
  row without bumping the revision.
- Requesting `2026-12-15` succeeds: it writes the ~44 KB zero-record payload at
  `data/bronze/iex/2026-12/2026-12-15.rsc`, appends a manifest row with `revision: 1`, and exits 0.
  It is a stored fact ("asked, not published yet"), not a failure.
- Re-fetching `2026-12-15` while still unpublished reports `unchanged` (the render clock is blanked,
  so the empty body is stable) and does not create an archive copy.
- Re-fetching a day after its content changes updates the live file, moves the old bytes to
  `data/bronze/iex/2026-08/archive/2026-08-01/`, and the manifest line for that date shows
  `revision: 2` plus the archive path.

## Task 2 — Sync (gap detection over a range)

Ships: `src/ingest/iex/sync.py`.

Interface:

- `expected_dates(start, end)` — every calendar date, inclusive. No weekend/holiday filtering;
  IEX DAM clears 365 days a year.
- `existing_dates()` — glob `data/bronze/iex/*/????-??-??.rsc` and fullmatch the basename, so
  `archive/` is excluded by construction. A **zero-byte file counts as missing**. A stored
  zero-record payload still counts as present: content quality is not sync's business either.
- `missing_dates(start, end)` — deterministic, ascending.
- `sync(start, end, refresh, dry_run)` — returns a report with `expected`, `present`, `fetched`,
  `unchanged`, and `failed[(date, reason)]`.

`--refresh` re-fetches every date in range through the same ingestion path, so Task 1's revision
rule handles versioning. `--dry-run` lists missing dates and fetches nothing.

Human reviewer criterion:

- `uv run --directory src python -m ingest.iex.sync 2026-08-01 2026-08-31` logs
  `31 expected, 31 missing`, fetches exactly those, and ends `31 fetched, 0 failed`.
- Delete `data/bronze/iex/2026-08/2026-08-14.rsc` and re-run: `31 expected, 1 missing`, only
  `2026-08-14` is refetched.
- Re-run with nothing missing: `0 missing`, zero HTTP calls.
- `--dry_run` on a range with holes prints the holes and writes nothing.
- A day whose request fails (transport error, retries exhausted, non-429 4xx) appears in `failed`
  with a reason and does not block the rest of the range.

## Task 3 — CLI and just targets

Ships: `src/ingest/iex/{cli,__main__}.py`, final `justfile`.

Interface:

```
python -m ingest.iex [start] [end] [--refresh] [--dry-run]
```

- `start` defaults to `2026-08-01`; `end` defaults to **today in Asia/Kolkata** via `zoneinfo`,
  so a 00:30 IST cron run does not resolve "today" in UTC.
- `YYYY-MM-DD` only; anything else is a usage error.
- `start > end` is a usage error.
- Exit codes: `0` clean run (including "nothing missing"), `1` one or more dates failed, `2` bad
  arguments.
- One INFO line per date, then a summary line:
  `expected / present / fetched / unchanged / failed` plus failed dates and reasons. Loguru to
  stderr.

justfile:

```
ingest:
    uv run --directory src python -m ingest.iex

backfill start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m ingest.iex {{start}} {{end}}
```

Human reviewer criterion:

- `just ingest` after the backfill prints `92 expected, 92 present, 0 fetched`, exit 0.
- `just backfill` on a fresh `data/` fills Aug 1 → Oct 31 and exits 0.
- `just backfill 2026-11-01 2026-11-03` fetches exactly three days.
- `just backfill 2026-09-01 2026-08-01` prints a usage message, exits 2, makes no network calls.
- `uv run --directory src python -m ingest.iex --dry-run` prints any gaps and touches nothing.

## Adjacent tasks (deliberately out of scope here)

- Port `prototype/parsing/iex.py` to `src/parse/iex/`. The bronze contract
  (`YYYY-MM/YYYY-MM-DD.rsc`, 96 records/day) is designed so this is a drop-in.
- The parse/orchestrator layer, not ingest, is where a stored zero-record payload gets detected and
  flagged: it owns availability and completeness, and drives re-fetch through `--refresh`.
- Silver/gold layers, `dbt/`, and reusing this layout for `grid` / `iex_state`.
- Optional `--verify` that re-parses existing bronze files and flags truncated days. v1 checks
  presence and zero-byte files only.

Bronze and silver share one versioning convention — live file unsuffixed, superseded bytes under
`archive/<key>/` — so the future parse stage will version parquet the same way. Stated here as a
convention, not implemented in this spec.

## Deferred / for review

- **Tail refresh.** `just ingest` could re-fetch `today-1 … today` on every run regardless of
  presence, so a payload stored for a date before its data was published is superseded
  automatically within a day, with no decoding anywhere and only two extra requests. Deliberately
  **not built now**: dumb ingest is the current preference, and the 00:30 IST cron will therefore
  leave an empty `today.rsc` in place until someone passes `--refresh`. Revisit if downstream starts
  reporting holes on the newest day.

## Decisions taken

- Root `config.toml` (stdlib `tomllib`) parsed by `src/config.py`, paths resolved against the repo
  root; only `timeout_seconds` is environment-configurable and it has no code default.
- Feed identity (endpoint, headers, interval, `dp`, date formats, defaults) stays in
  `src/ingest/iex/constants.py`.
- `src/pyproject.toml` as its own uv project, invoked as `uv run --directory src`.
- Live bronze file is always `YYYY-MM/YYYY-MM-DD.rsc`; superseded bytes move to
  `YYYY-MM/archive/<date>/<mtimeZ>_<sha8>.rsc`; `manifest.jsonl` tracks a per-date `revision`
  counter and `archive_path`.
- `just backfill` takes hardcoded defaults (`2026-08-01` → `2026-10-31`) but accepts overrides.
- **Ingest is a dumb tool.** It validates transport success (status code, retries) and nothing else;
  it never decodes, parses or counts records, and does not reject empty or surprising payloads. A
  payload with zero records is stored with a revision as a truthful record of "asked, nothing
  published". Data quality and availability are the downstream orchestrator's job.
- `INTERVALS_PER_DAY = 96` stays in `src/ingest/iex/constants.py` as a declared downstream contract
  even though ingest never reads it.
- Content hashes (`sha256` in the manifest, `<sha8>` in archive names) are taken over the payload
  with the RSC render clock (`"now":"$D<iso8601>Z"`) blanked. Bronze still stores the bytes exactly
  as received — the clock is only excluded from change detection.
- Runner types are `msgspec.Struct` (not dataclasses), and manifest rows are written with
  `msgspec.json`, so the log format is defined once in `src/ingest/iex/models.py`.

## Prerequisites

- `brew install just` — `just` is absent on this machine.
- `uv sync --directory src` before the first run; the justfile does not do this implicitly.

## TODO

Commit hashes are filled in after the human commits each step. Do not start a task until the
previous one is reviewed and committed.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed | — | pending |
| 1 | Ingestion: config + one-day fetch + manifest + archive | — | pending |
| 2 | Sync: expected/present/missing dates + gap-fill loop | — | pending |
| 3 | CLI + `just ingest` / `just backfill` | — | pending |
