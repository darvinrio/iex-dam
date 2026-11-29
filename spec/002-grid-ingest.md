# GRID-INDIA Daily PSP Ingest

**Spec revision: 1**

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-29 | Initial spec. Mirrors `001-iex-ingest.md`: one code path for `just grid-ingest` and `just grid-backfill`, gap-driven, dumb ingest, per-date revision counter. Differs where the feed differs: the remote side is a **catalogue plus CDN**, not a query URL, and a report date can be listed more than once (revisions arrive under new filenames). Bronze is therefore canonicalised to `YYYY-MM/YYYY-MM-DD.xls` with superseded bytes archived. |

## Overall task

Replace the monthly, ad-hoc `prototype/ingest/grid.py` with a production ingestion CLI at
`src/ingest/grid/` that pulls the **GRID-INDIA NLDC daily power supply position (PSP) report** for
each delivery date into the root bronze layer (`data/bronze/grid/`).

One code path serves both jobs:

| Invocation | Range | Behaviour |
|---|---|---|
| `just grid-backfill` | `2026-08-01` → `2026-10-31` (inclusive, overridable) | fetch every missing date in range |
| `just grid-ingest` | `2026-08-01` → today (IST, inclusive) | fetch every missing date in range — the daily cron |

Both are gap-driven: they never re-fetch a date that already has a live bronze file unless
`--refresh` is passed. "Present" means *asked and stored*, not *has a usable report* — ingest does
not open the workbook (see "Deferred / for review").

`prototype/` stays untouched. It remains the reference implementation for parsing.

## Why not one request per day

`001` was built around a `fromDate=toDate` query, so one request = one delivery date. GRID-INDIA
exposes no such endpoint: it publishes a **file catalogue per financial year** and serves the
workbooks from a CDN. Probes on 2026-11-29 established:

- `POST https://webapi.grid-india.in/api/v1/file` with
  `{"_source":"GRDW","_type":"DAILY_PSP_REPORT","_fileDate":"2026-27","_month":"00"}` → `200`,
  485 entries covering **2026-04-01 → 2026-11-28**. `_month: "00"` means the whole FY, so the
  catalogue is one request per financial year, not per date.
- Every report date has **two entries with the same content in two formats**: one
  `application/vnd.ms-excel` (~283 KB, the file the parser reads) and one `application/pdf`
  (~1.6 MB). Different `Id`, different filename.
- A revised report is published **under a new filename next to the original**, and both stay
  listed: `2026-10-15` lists `15.10.26_NLDC_PSP_269.xls` (10:47) and
  `15.10.26_NLDC_PSP_269_611.xls` (16:39), with different sha256. The catalogue is append-only as
  far as we have observed.
- `Title_` is dirty: it sometimes carries `.xls` / `.pdf` or a trailing space
  (`15.04.26_NLDC_PSP.xls`), so the report date comes from the leading `dd.mm.yy`, exactly as the
  prototype does. `Field1` / `Field2` are **publish** timestamps (one day after the report date),
  not the delivery date — never use them for the key.
- Unlike IEX's RSC shell, **CDN bytes are stable**: two downloads of the same URL returned
  identical 296 448 bytes and sha256
  `bffdc8e19580ead197c543c3828f619069259fdf93624d160353e0ba788e5009`. A plain sha256 of the raw
  bytes is therefore a truthful change detector; there is no render clock to blank.
- No weekend/holiday filtering is possible or wanted: the catalogue is unbroken. Coverage is
  242 consecutive report dates for FY 2026-27.

Because the catalogue is per FY, a date range costs **one POST per financial year it touches**
(two only across an April boundary). An in-process cache makes that hold for the whole run.

## Starting point

- `prototype/ingest/grid.py` — monthly puller. Names files by remote basename
  (`01.08.26_NLDC_PSP_136.xls`), keeps original and revision side by side, keys cache on
  `(Id, FilePath)`, and re-lists the FY on every invocation.
- `prototype/data/bronze/grid/` — 94 files across 2026-08…10 with a 119-row manifest, written by
  that prototype. Not migrated; the new ingest starts from an empty `data/bronze/grid/` and the
  prototype tree stays as a reference corpus.
- `src/ingest/iex/` — the finished IEX ingest. This spec copies its module split, retry policy,
  manifest and CLI conventions.
- `.gitignore` already excludes `*.xls`, `*.pdf` and `/data/`, so bronze stays untracked.

## Target layout

```
config.toml                     # [paths] ...; [ingest.grid] timeout_seconds=60
justfile                        # grid-ingest, grid-backfill, grid-refresh, grid-gaps
src/config.py                   # + GRID_TIMEOUT_SECONDS
src/ingest/grid/__init__.py
src/ingest/grid/constants.py    # feed identity: endpoints, headers, mime, date formats, defaults
src/ingest/grid/models.py       # msgspec structs + IngestError / CatalogueError
src/ingest/grid/fetch.py        # transport only: POST catalogue, GET workbook, retries
src/ingest/grid/catalogue.py    # FY label, cached listing, date -> newest entry
src/ingest/grid/store.py        # bronze layout, atomic write, archive, manifest
src/ingest/grid/ingest.py       # one day: select entry -> fetch -> store
src/ingest/grid/sync.py         # expected vs existing dates, gap-fill loop
src/ingest/grid/cli.py          # argparse, defaults, summary, exit codes
src/ingest/grid/__main__.py     # `python -m ingest.grid`
```

Rules (unchanged from `001`):

- `src/config.py` locates `config.toml` by walking up from its own `__file__` and resolves
  `data_dir` **relative to the repo root**.
- Runtime-tunable values live in `config.toml`; feed identity lives in
  `src/ingest/grid/constants.py`. No in-code timeout default.
- Entrypoint is `uv run --directory src python -m ingest.grid`.

### Bronze layout

```
data/bronze/grid/2026-08/2026-08-01.xls                                       # live file
data/bronze/grid/2026-08/archive/2026-08-01/20260802T050011Z_a1b2c3d4.xls     # superseded bytes
data/bronze/grid/manifest.jsonl                                               # append-only fetch log
```

The live filename is the contract: `YYYY-MM-DD.xls`, derived from the **delivery date** parsed off
`Title_`, never from the remote basename. It is always unsuffixed, so "which file is latest" needs
no lookup — for a human, for gap detection, or for the future parser.

The remote publisher names files, and names revisions separately; bronze deliberately does not
mirror that. The manifest keeps `remote_path` / `remote_id` / `modified_on`, so provenance survives
the canonicalisation.

- Superseded bytes move to `archive/<date>/<mtime-in-UTC>_<sha8>.xls`. The timestamp sorts, the
  hash disambiguates two writes in the same second.
- The archive is a nested directory, so a `<month>/*.xls` glob can never pick it up.
- `manifest.jsonl` carries a per-date `revision` counter (1, 2, 3…) that increments only when the
  bytes actually change, plus `archive_path` for the superseded copy.

Expected volume ≈ 92 files × ~283 KB ≈ 26 MB for the backfill window (xls only; pdfs are ignored).

### Catalogue cache

`catalogue.list_files(fy_label)` is memoised for the life of the process
(`functools.lru_cache(maxsize=None)`), keyed by FY label, returning a **tuple** of raw entries:

- one POST per FY per run, no matter how many dates the run fetches;
- a new invocation starts cold and re-reads the catalogue, so a report published since the last
  run is visible;
- failures are not memoised (`lru_cache` stores only successful returns), so a failed POST retries
  on the next call;
- a tuple, not a list, so a caller cannot sort or filter the cached catalogue in place.

Filtering by date and MIME (`catalogue.entries_between`, `catalogue.latest_entry`) is pure and
runs outside the cache. `--refresh` does not clear the cache: it is about payload staleness, not
catalogue staleness, and the catalogue is seconds old within a run.

## Key constants

Paths and environment-tunable values live in root `config.toml`, read by `src/config.py`:

```toml
[paths]
data_dir   = "data"
bronze_dir = "data/bronze"

[ingest.iex]
timeout_seconds = 30

[ingest.grid]
timeout_seconds = 60
```

Feed identity lives in `src/ingest/grid/constants.py`:

| Constant | Value |
|---|---|
| `SOURCE` | `grid` |
| `API_URL` | `https://webapi.grid-india.in/api/v1/file` |
| `CDN_URL` | `https://webcdn.grid-india.in/` |
| `FILE_TYPE` | `DAILY_PSP_REPORT` |
| `SOURCE_CODE` | `GRDW` |
| `XLS_MIME` | `application/vnd.ms-excel` |
| `HEADERS` | `Accept: application/json, text/plain, */*`, `Content-Type: application/json`, `Origin: https://grid-india.in`, `Referer: https://grid-india.in/` |
| `TITLE_DATE_RE` | `^(\d{2})\.(\d{2})\.(\d{2})` → 2000 + yy |
| `MODIFIED_FMT` | `%d-%m-%Y %H:%M` |
| `CLI_DATE_FMT` | `%Y-%m-%d` |
| `FY_START_MONTH` | `4` (Apr–Mar; `2026-11-24` → `2026-27`, `2026-03-31` → `2025-26`) |
| `DEFAULT_START` | `2026-08-01` |
| `TZ` | `Asia/Kolkata` |
| `RETRY_ATTEMPTS` | `3` |
| `RETRY_BACKOFF` | `2.0` s, doubling (2 s, 4 s) |
| `DELAY_SECONDS` | `1.0` between outbound requests, catalogue POST included |
| `MANIFEST` | `<BRONZE_DIR>/grid/manifest.jsonl` |
| `TIMEOUT_SECONDS` | `60`, from `[ingest.grid] timeout_seconds` — config only, no code default |

There is no `INTERVALS_PER_DAY`-style downstream contract here: the PSP workbook is a daily
snapshot with per-sheet blocks, and completeness is the parser's question.

## Task 1 — Ingestion (one day, end to end)

Ships: `src/config.py` (adds `GRID_TIMEOUT_SECONDS`), root `config.toml` (adds `[ingest.grid]`),
`src/ingest/grid/{constants,models,fetch,catalogue,store,ingest}.py`, and a temporary
`just grid-fetch DATE` target used only for manual verification (removed in Task 3).

Behaviour of a one-day fetch:

1. `catalogue.list_files(fy(day))` — one POST per process per FY: `_source: GRDW`, `_type:
   DAILY_PSP_REPORT`, `_fileDate: <FY label>`, `_month: "00"`. Retry timeouts, transport errors,
   5xx and 429 (honouring `Retry-After`) with 2 s / 4 s backoff; other 4xx fail fast. A catalogue
   that cannot be read raises `CatalogueError`; the run stops rather than guessing.
2. Filter to `MimeType == XLS_MIME` and `report_date(entry) == day`. If nothing matches, the day is
   **unpublished**: no file, no manifest row, no error — reported as such (Task 2/3).
3. Pick **one** entry: newest `ModifiedOn` (`%d-%m-%Y %H:%M`), tie-break highest `Id`. This is
   publisher metadata, not content sniffing, and it is what makes an `_269_611` revision win over
   its `_269` original. An unparseable `ModifiedOn` sorts as oldest.
4. GET `CDN_URL + FilePath`, with the same retry policy, redirects followed. Store the bytes
   **verbatim**: ingest does not open, parse, validate or count anything in the workbook.
5. Write bytes atomically (`.tmp` then replace) and append one manifest row:
   `delivery_date, title, remote_path, remote_id, mime_type, size_kb, modified_on, created_on,
   period_year, period_month, url, fetched_at (UTC), bytes, sha256, revision, local_path, status,
   archive_path`.
6. Revision rule, identical to `001`: compare the new payload's sha256 against the **hash of the
   live file on disk**, not the manifest. Identical → `status="unchanged"`, no write, no revision
   bump. Different → move the existing live file to `<mtimeZ>_<sha8>.xls` under
   `archive/<date>/`, atomically write the new bytes, increment `revision`, record
   `status="superseded"` with `archive_path`. First write is `status="written"`, `revision: 1`.
7. Sleep 1 s between outbound requests. Cached/skipped days and unpublished dates do not sleep.

Known quirk, accepted: the catalogue is append-only as observed, but if the publisher ever
*withdraws* a revision entry, the next `--refresh` will legitimately supersede the live file with
the older version. Bronze mirrors what the catalogue currently says.

Human reviewer criterion:

- `uv run --directory src python -m ingest.grid.ingest 2026-10-15` prints the path;
  `data/bronze/grid/2026-10/2026-10-15.xls` is 296 448 bytes with sha256
  `bffdc8e1…e5009`, and its manifest line records `remote_path=…/15.10.26_NLDC_PSP_269_611.xls`,
  `revision: 1`, `status: written`. The `_269.xls` original is **not** stored as a second live
  file.
- `uv run --directory src python -m ingest.grid.ingest 2026-08-01` writes
  `data/bronze/grid/2026-08/2026-08-01.xls` (~283 KB) and one manifest line.
- Re-running either date reports `unchanged`, creates no archive directory, and appends one
  manifest row without bumping the revision.
- `uv run --directory src python -m ingest.grid.ingest 2026-11-29` (not yet published) reports
  `unpublished`, writes no file, appends no manifest row, and exits 0.
- Truncating `2026-08-01.xls` by hand and re-running with refresh: the live file is replaced, the
  truncated bytes appear under `2026-08/archive/2026-08-01/`, and the manifest line shows
  `revision: 2` plus the archive path.

## Task 2 — Sync (gap detection over a range)

Ships: `src/ingest/grid/sync.py`.

Interface:

- `expected_dates(start, end)` — every calendar date, inclusive, ascending.
- `existing_dates()` — glob `data/bronze/grid/*/????-??-??.xls` and fullmatch the basename, so
  `archive/` is excluded by construction. A **zero-byte file counts as missing**.
- `missing_dates(start, end)` — deterministic, ascending.
- `catalogue_for(start, end)` — the distinct FY labels covering the range, at most two, each
  served by the cached `list_files`.
- `sync(start, end, refresh, dry_run)` — returns a report with `expected`, `present`, `fetched`,
  `unchanged`, `unpublished[(date)]`, `failed[(date, reason)]`.

`--refresh` re-fetches every date in range through the same ingestion path, so Task 1's revision
rule handles versioning. `--dry-run` lists missing dates **without any network call** — gap
detection is filename-based, so the catalogue is not needed; the consequence is that a dry run
cannot distinguish "not published" from "published but never fetched", and does not claim to.

Unpublished dates are a first-class, non-fatal outcome: `just grid-ingest` at 00:30 IST will
usually find today's report not yet published, and that must not be an error. Unlike IEX, no
"tail refresh" is needed for first publication — an unpublished date has no live file, so it stays
missing and the next run picks it up. Revisions to an already-stored date are the only thing that
needs `--refresh`.

Human reviewer criterion:

- `uv run --directory src python -m ingest.grid.sync 2026-08-01 2026-08-31` logs
  `31 expected, 31 missing`, fetches exactly those, and ends `31 fetched, 0 unpublished, 0 failed`.
- Delete `data/bronze/grid/2026-08/2026-08-14.xls` and re-run: `31 expected, 1 missing`, only
  `2026-08-14` is refetched.
- Re-run with nothing missing: `0 missing`, zero workbook GETs (one catalogue POST at most).
- `--dry-run` on a range with holes prints the holes, touches nothing, and makes no HTTP request.
- `2026-11-28 2026-11-30` → `2 fetched, 1 unpublished`, exit 0.
- A day whose CDN GET fails (transport error, retries exhausted, non-429 4xx) appears in `failed`
  with a reason and does not block the rest of the range.
- A range crossing April 1 (`2026-03-30 2026-04-02`) issues exactly **two** catalogue POSTs for
  the whole run, visible at DEBUG.

## Task 3 — CLI and just targets

Ships: `src/ingest/grid/{cli,__main__}.py`, final `justfile`.

Interface:

```
python -m ingest.grid [start] [end] [--refresh] [--dry-run]
```

- `start` defaults to `2026-08-01`; `end` defaults to **today in Asia/Kolkata** via `zoneinfo`.
- `YYYY-MM-DD` only; anything else is a usage error.
- `start > end` is a usage error.
- Exit codes: `0` clean run (including "nothing missing" and "unpublished"), `1` one or more dates
  failed or the catalogue could not be read, `2` bad arguments.
- One INFO line per date, then a summary line:
  `expected / present / fetched / unchanged / unpublished / failed` plus unspecified dates and
  reasons. Loguru to stderr, INFO level.

justfile additions (existing IEX targets stay as they are):

```
grid-ingest:
    uv run --directory src python -m ingest.grid

grid-backfill start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m ingest.grid {{start}} {{end}}

grid-refresh start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m ingest.grid {{start}} {{end}} --refresh

grid-gaps start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m ingest.grid {{start}} {{end}} --dry-run
```

Human reviewer criterion:

- `just grid-backfill` on a fresh `data/bronze/grid/` fills Aug 1 → Oct 31 (92 files), exits 0,
  and issues at most two catalogue POSTs.
- `just grid-ingest` straight after prints `92 expected, 92 present, 0 fetched`, exit 0.
- `just grid-backfill 2026-11-01 2026-11-03` fetches exactly three days (all published today).
- `just grid-backfill 2026-09-01 2026-08-01` prints a usage message, exits 2, makes no network
  calls.
- `uv run --directory src python -m ingest.grid --dry-run` prints any gaps and touches nothing.

## Adjacent tasks (deliberately out of scope here)

- Port `prototype/parsing/grid_state.py` and `grid_zonal.py` to `src/parse/grid/`. Canonical
  `YYYY-MM/YYYY-MM-DD.xls` naming removes the need for their `files_by_date` "revised files sort
  last" heuristic — the live file is simply the date.
- The parse/orchestrator layer owns completeness: whether the MOP_E sheet has all 41 entity rows,
  and whether a stored workbook is actually readable. Ingest only guarantees bytes.
- Silver/gold layers, `dbt/`, and the same canonical-layout treatment for `iex_state` and for the
  PDF variant of this report.
- Optional `--verify` that re-opens existing bronze workbooks and flags truncated files.
- A pdf ingest (`application/pdf`), if a downstream consumer ever needs the rendered report. The
  MIME filter in `constants.py` is the only switch.

## Deferred / for review

- **Revision discovery.** A revised report published under a new filename is invisible to plain
  `just grid-ingest`, because the date is already present. Closing that needs a periodic
  `just grid-refresh 2026-08-01 today` or a bounded tail window. Deliberately **not built now**:
  there is exactly one revision in six months of catalogue, and a full-range refresh costs 242
  workbook GETs.
- **Catalogue retention.** `_month: "00"` returns the current FY only. A backfill into FY 2025-26
  requires the catalogue's per-FY listing to still hold those files; unverified for closed FYs.
  If a range predates the available catalogue, its dates report `unpublished` rather than error,
  which is a truthful if coarse signal.

## Decisions taken

- Bronze is canonicalised: live file `grid/YYYY-MM/YYYY-MM-DD.xls`, superseded bytes under
  `grid/YYYY-MM/archive/<date>/<mtimeZ>_<sha8>.xls`, provenance (`remote_path`, `remote_id`,
  `modified_on`) in the manifest. The remote basename is not the local name.
- One entry per date: newest `ModifiedOn`, tie-break highest `Id`, xls MIME only.
- **Ingest is a dumb tool.** It validates transport success and nothing else; it never opens the
  workbook, never checks sheets or row counts, and never rejects a surprising payload.
- The FY catalogue is memoised in-process per FY label as a tuple; one POST per FY per run, fresh
  on each invocation. Failures are not memoised.
- A date absent from the catalogue is `unpublished`: no file, no manifest row, non-fatal, exit 0.
- `--dry-run` makes no network calls at all and reports only filename gaps.
- Content hash is plain sha256 of the raw bytes — the CDN is byte-stable and there is no render
  clock to blank.
- Runner types are `msgspec.Struct`, manifest rows written with `msgspec.json`, as in `001`.
- New just targets are `grid-ingest` / `grid-backfill` / `grid-refresh` / `grid-gaps`; the
  existing IEX targets are unchanged.
- Defaults: `DEFAULT_START = 2026-08-01` (matches the IEX window rather than the FY floor), so the
  two feeds cover the same reporting period; end defaults to today IST for the cron.
- `timeout_seconds` for this feed is 60 in `config.toml` (catalogue 250 KB, workbooks ~290 KB).

## Prerequisites

- `brew install just` — `just` is absent on this machine.
- `uv sync --directory src` before the first run; the justfile does not do this implicitly.
- No new Python dependencies: `httpx`, `loguru`, `msgspec` already cover it.

## TODO

Commit hashes are filled in after the human commits each step. Do not start a task until the
previous one is reviewed and committed.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed | `738cc97` | done |
| 1 | Ingestion: catalogue + one-day fetch + manifest + archive | `bf95941` | done |
| 2 | Sync: expected/present/missing dates, unpublished, gap-fill loop | `c5a9e6e` | done |
| 3 | CLI + `just grid-ingest` / `just grid-backfill` | `6645917` | done |
