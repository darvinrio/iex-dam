# IEX State-wise DSM Ingest

**Spec revision: 2** — see [Spec revisions](#spec-revisions).

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-29 | Initial spec. Mirrors `001-iex-ingest.md` and `002-grid-ingest.md`: one code path for `just iex-state-ingest` and `just iex-state-backfill`, dumb ingest, per-key revision counter, archive of superseded bytes. Differs where the feed differs: the remote unit is a **state + segment + date range** page, not a date, and the page carries a per-response WAF fingerprint. Bronze is therefore **one state-month file**, and the change detector hashes the **data table only**, not the document. |
| 2 | 2026-11-29 | **Completeness is read from the manifest, not the inode.** Rev 1 decided "closed but stale" from the live file's mtime. mtime is only a proxy for "when we last asked" and is rewritten by a `cp`, a restore or a worktree checkout, which would make a half-fetched month look complete forever. The primary signal is now the latest `fetched_at` the manifest records for that `(segment, month, state)`, with mtime used **only** as the fallback when the key has no manifest row (a hand-dropped file). This adds a one-pass `manifest_index()` in `store.py`, built lazily per process and updated on append — which also removes the whole-file rescan `store_payload` would otherwise do per stored key. Amends "Why monthly", "Task 1" step 6, "Task 2", "Decisions taken" and "Adjacent tasks". |

## Overall task

Replace the monthly, ad-hoc `prototype/ingest/iex_state.py` with a production ingestion CLI at
`src/ingest/iex_state/` that pulls the **IEX state-wise DSM cleared volume and clearing price pages**
for every state into the root bronze layer (`data/bronze/iex_state/`).

One code path serves both jobs:

| Invocation | Range | Behaviour |
|---|---|---|
| `just iex-state-backfill` | `2026-08-01` → `2026-10-31` (inclusive, overridable) | fetch every missing state-month in range |
| `just iex-state-ingest` | `2026-08-01` → today (IST, inclusive) | fetch every missing state-month in range — the daily cron |

Both are gap-driven: they never re-fetch a state-month that already has a live bronze file unless
`--refresh` is passed or the month is **stale** (see "Why monthly"). "Present" means *asked and
stored*, not *has rows* — ingest does not parse the page (see "Deferred / for review").

`prototype/` stays untouched. It remains the reference implementation for parsing.

## Why monthly

Unlike `001`, this feed has no per-day endpoint: the form takes `dlvDate`/`tdlvDate` and the page is
one table of 15-minute blocks for the whole window. Live probes on 2026-11-29 established:

- `POST https://iexrtmprice.com/DSM_Data/` with `segment=1`, `area_code[]=<state>`,
  `dlvDate=2026-08-01`, `tdlvDate=2026-08-31`, `submitForm=` → `200`, the full document with the
  state dropdown, the echoed form and `table#example` holding **2 976 rows** (96 × 31 days), ~545 KB.
- **31-day cap is silent.** `2026-08-01` → `2026-10-31` (92 days) returns `200`, a ~14 KB shell and
  **zero rows** — indistinguishable from "nothing published". Whole calendar months are always
  ≤ 31 days, so month-sized requests are the only safe non-trivial window.
- An unpublished month and a state-month with no data both return `200`, `id="example"`, **zero
  rows**, ~14 KB. So an empty page is storable as a truthful record ("asked, nothing there"), exactly
  as `001` rev 4 decided.
- **Multiple `area_code[]` values are accepted but widen the same table** into positional column
  blocks per state, with the header row repeated and no state label on any row. One request per state
  is the only shape the existing parser (`prototype/parsing/iex_state.py`) can consume unchanged, so
  that is what ingest does.
- **The page carries a WAF fingerprint.** Every response embeds a Radware/stormcaster block in
  `<head>`: `var __uzdbm_1 = "<uuid>";var __uzdbm_2 = "<base64>";…`. Two fetches of the same
  state-month 90 s apart differ on **exactly one line** — that block — and on nothing else. A plain
  sha256 of the whole document would therefore report a revision on every re-fetch (the same trap as
  the RSC render clock in `001`), one that cannot be blanked away reliably because the surrounding
  shell is bundler output.
- Therefore the change detector is scoped to the **`table#example` byte range**: everything from
  `<table id="example"` through its first `</table>`, headers and rows verbatim. The table *is* the
  payload; the shell is not. Bronze still stores the response bytes exactly as received.
- `segment` is `1` DAM, `2` GDAM, `3` RTM. All three return complete, different 96-row days back to
  at least 2025-01. **This spec stores DAM only**, matching the prototype; GDAM/RTM are a
  `constants.py` change plus a rerun of the backfill (see "Deferred / for review").
- No weekend/holiday filtering is possible or wanted: every published calendar day has 96 blocks.

### Why a month, not a day

The feed's own unit is a month, and one state-month request costs what 31 state-day requests would
cost in page shell alone (35 states × 92 days would be 3 220 requests and ~100 MB of duplicated
shell for the backfill window, versus 105 requests and ~57 MB). Date-level precision is not lost
data — every row carries its delivery date, so the parser can slice days out of a month file; what is
lost is date-level *gap detection*, which this spec replaces with:

- **missing** — the state-month has no live file;
- **open** — the month has not closed yet (today ≤ last day of the month, IST): its page grows daily,
  so it is always re-fetched;
- **stale** — the month has closed, but the last fetch we have a record of happened **before the
  month ended**, so the stored page cannot contain the whole month: it is re-fetched once.

Open and stale cover the two holes month-granularity would otherwise hide: the current month, and
the run on 1 Dec that must complete November. "Closed" is derived from the clock — it is a fact about
the calendar, not about the fetch, so it is never stored. "When did we last ask" is read from the
manifest: the newest `fetched_at` for that key, falling back to the live file's mtime only when the
key has no manifest row (a hand-dropped file). Neither check makes a network call.

The scenario that motivates it: a month's page is captured through 28 Nov, then the runs on 29 and
30 Nov fail and write nothing. On 1 Dec the month has closed and the latest `fetched_at` is 28 Nov,
which is earlier than the instant the month ended, so November counts as stale and is refetched in
full — 35 state-months, per state, so a partially-successful 30 Nov run only refetches the states
that actually missed out. A later `cp` or restore that bumps mtime to December cannot mask that,
because the manifest still says 28 Nov.

## Starting point

- `prototype/ingest/iex_state.py` — monthly puller. Names files by query params
  (`DAM_N3_Punjab_01-10-2026_31-10-2026.html`), keys cache on the presence of that name, overwrites
  on refresh, restarts from scratch on every run, DAM only.
- `prototype/data/bronze/iex_state/` — 105 files (35 states × 2026-08/09/10), all DAM, ~545 KB each.
  Not migrated; the new ingest starts from an empty `data/bronze/iex_state/` and the prototype tree
  stays as a reference corpus.
- `prototype/parsing/iex_state.py` — reads `table#example tbody tr`, five `<td>`s per row, and derives
  the state from the page's `selectpicker('val',[…])` line. Canonical per-state month files keep that
  contract intact.
- `src/ingest/iex/` and `src/ingest/grid/` — the finished ingests. This spec copies their module
  split, retry policy, manifest and CLI conventions.
- `.gitignore` already excludes `*.html` and `/data/`, so bronze stays untracked.

## Target layout

```
config.toml                          # [paths] ...; [ingest.iex_state] timeout_seconds=30
justfile                             # iex-state-ingest, -backfill, -refresh, -gaps
src/config.py                        # + IEX_STATE_TIMEOUT_SECONDS
src/ingest/iex_state/__init__.py
src/ingest/iex_state/constants.py    # feed identity: endpoint, headers, segment, states, formats, defaults
src/ingest/iex_state/models.py       # msgspec structs + IngestError
src/ingest/iex_state/fetch.py        # form construction + retrying POST
src/ingest/iex_state/hashing.py      # table region + content hash; no parsing
src/ingest/iex_state/store.py        # bronze layout, atomic write, archive, manifest + its index
src/ingest/iex_state/ingest.py       # one state-month: fetch -> store
src/ingest/iex_state/sync.py         # expected/present/missing/stale state-months, gap-fill loop
src/ingest/iex_state/cli.py          # argparse, defaults, summary, exit codes
src/ingest/iex_state/__main__.py     # `python -m ingest.iex_state`
```

Rules (unchanged from `001`/`002`):

- `src/config.py` locates `config.toml` by walking up from its own `__file__` and resolves `data_dir`
  **relative to the repo root**.
- Runtime-tunable values live in `config.toml`; feed identity lives in
  `src/ingest/iex_state/constants.py`. No in-code timeout default.
- Entrypoint is `uv run --directory src python -m ingest.iex_state`.

### Bronze layout

```
data/bronze/iex_state/DAM/2026-08/N3_Punjab.html                                # live file
data/bronze/iex_state/DAM/2026-08/archive/N3_Punjab/20261201T050011Z_a1b2c3d4.html
data/bronze/iex_state/manifest.jsonl                                            # append-only fetch log
```

The live path is `iex_state/<SEGMENT_NAME>/<YYYY-MM>/<state_slug>.html`, derived from the **segment,
the calendar month and the state form value**, never from the request's `dlvDate`/`tdlvDate`. A range
that starts mid-month still fetches and stores the whole month; the file is always the month.

- `state_slug` is the prototype's slug of the form value: `N3_Punjab`, `N1_J_K`,
  `N1_Himachal_Pradesh` — `re.sub(r"[^A-Za-z0-9]+", "_", state).strip("_")`. The raw form value and
  the display label are kept in the manifest, so nothing is lost to the slug.
- `DAM/` is a directory even though DAM is the only segment in scope, so adding GDAM/RTM later is a
  constants change, not a migration of the tree.
- Superseded bytes of a **closed** month move to
  `archive/<state_slug>/<mtime-in-UTC>_<sha8>.html` inside the month directory. The timestamp sorts,
  the hash disambiguates two writes in the same second.
- The archive is a nested directory, so a `<segment>/<month>/*.html` glob can never pick it up.
- `manifest.jsonl` carries a per-`(segment, month, state)` `revision` counter that increments only
  when the table bytes actually change, plus `archive_path` for the superseded copy. Its newest
  `fetched_at` per key is also the completeness signal sync reads (see "Why monthly").

Expected volume ≈ 105 files × ~545 KB ≈ 57 MB for the backfill window.

### The four store outcomes

| status | when | archive | revision |
|---|---|---|---|
| `written` | no live file existed | — | 1 |
| `replaced` | live file existed, **month still open** (rewritten in place) | none | +1 |
| `superseded` | live file existed, **month closed** (old bytes archived) | `archive/<state_slug>/<mtimeZ>_<sha8>.html` | +1 |
| `unchanged` | table bytes identical to the live file | — | unchanged |

A month's live file only becomes archive-worthy once it has closed; until then it is a work in
progress that is overwritten in place, with the revision counter and a manifest row recording every
change. Archiving the open month instead would cost ~1 050 copies (~525 MB) per open month for a page
that is by definition incomplete. The run on 1 Dec that completes November is the one that produces
November's single `superseded` copy — which is correct, because that run is what completes it.

## Key constants

Paths and environment-tunable values live in root `config.toml`, read by `src/config.py`:

```toml
[paths]
data_dir   = "data"
bronze_dir = "data/bronze"

[ingest.iex]
timeout_seconds = 30

[ingest.grid]
timeout_seconds = 30

[ingest.iex_state]
timeout_seconds = 30
```

Feed identity lives in `src/ingest/iex_state/constants.py`:

| Constant | Value |
|---|---|
| `SOURCE` | `iex_state` |
| `BASE_URL` | `https://iexrtmprice.com/DSM_Data/` |
| `HEADERS` | `{"accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}` |
| `SEGMENT` | `"1"` — the form value actually posted |
| `SEGMENT_NAMES` | `{"1": "DAM", "2": "GDAM", "3": "RTM"}` |
| `STATES` | the 35-entry `area_code[]` → label map, moved verbatim from the prototype |
| `TABLE_MARKER` | `b'<table id="example"'` |
| `TABLE_END` | `b"</table>"` |
| `MONTH_FMT` | `%Y-%m` — bronze month key |
| `WIRE_DATE_FMT` | `%Y-%m-%d` — what the form posts and the page echoes |
| `CLI_DATE_FMT` | `%Y-%m-%d` |
| `INTERVALS_PER_DAY` | `96` — declared downstream contract; ingest never reads it |
| `DEFAULT_START` | `2026-08-01` |
| `TZ` | `Asia/Kolkata` |
| `RETRY_ATTEMPTS` | `3` |
| `RETRY_BACKOFF` | `2.0` s, doubling (2 s, 4 s) |
| `DELAY_SECONDS` | `1.0` between outbound requests |
| `MANIFEST` | `<BRONZE_DIR>/iex_state/manifest.jsonl` |
| `TIMEOUT_SECONDS` | `30`, from `[ingest.iex_state] timeout_seconds` — config only, no code default |

## Task 1 — Ingestion (one state-month, end to end)

Ships: `config.toml` (adds `[ingest.iex_state]`), `src/config.py` (adds
`IEX_STATE_TIMEOUT_SECONDS`), `src/ingest/iex_state/{constants,models,fetch,hashing,store,ingest}.py`,
and a temporary `just iex-state-fetch MONTH STATE` target used only for manual verification (removed
in Task 3).

Behaviour of a one-state-month fetch:

1. Validate the arguments: `month` matches `%Y-%m`, `state` is a key of `STATES`. A bad value is an
   error, not a 200-row fetch.
2. Build the form: `segment=SEGMENT`, `area_code[]=state`, `dlvDate` = first of the month,
   `tdlvDate` = last of the month (`calendar.monthrange`), `submitForm=""` — all dates in
   `WIRE_DATE_FMT`.
3. POST with the configured 30 s timeout, redirects followed. Retry up to 3 attempts with 2 s / 4 s
   backoff on timeout, transport error, 5xx or 429 (honouring `Retry-After`). Fail fast on other 4xx.
   Sleep `DELAY_SECONDS` after every successful request, before returning.
4. Reject a response that is not the DSM page: `hashing.table_region` raises `IngestError` when
   `TABLE_MARKER` or its terminating `TABLE_END` is missing. That is a WAF interstitial or an error
   page, not a payload for this month, so the state-month is reported failed rather than stored. A
   page whose table has **zero rows** is accepted and stored: "asked, nothing published" is a fact.
5. Compute the content hash over the table region only, then write the bytes **verbatim** and append
   one manifest row: `segment, state, state_label, month, from_date, to_date, url, fetched_at (UTC),
   bytes, sha256, revision, local_path, status, archive_path`. Ingest does not parse rows, count
   records or read dates — completeness is the parser's question.
6. Revision rule: compare the new table hash against the **hash of the live file on disk**, not the
   manifest (so a hand-dropped file is still handled). Identical → `status="unchanged"`, no write, no
   revision bump. Different → write the new bytes atomically (`.tmp` then replace), increment the
   revision, and:
   - month still open → `status="replaced"`, no archive copy;
   - month closed → move the existing live file to
     `archive/<state_slug>/<mtimeZ>_<sha8>.html`, `status="superseded"`, record `archive_path`.

   The revision comes from `store.manifest_index()`: the manifest is parsed **once per process** into
   `{(segment, month, state): (revision, last_fetched_at)}` and updated in memory on every append, so
   the per-key lookup is a dict access rather than a full-file rescan per stored state-month.
   `last_fetched_at` is what sync reads for staleness; it is always the newest row for the key.

Human reviewer criterion:

- `uv run --directory src python -m ingest.iex_state.ingest 2026-08 N3_Punjab` prints the path;
  `data/bronze/iex_state/DAM/2026-08/N3_Punjab.html` is ~545 KB and `manifest.jsonl` holds exactly
  one line with `status: written`, `revision: 1`, `from_date: 2026-08-01`,
  `to_date: 2026-08-31`, `state: N3_Punjab`, `state_label: Punjab`.
- Re-running the same state-month reports `unchanged`, creates no second file, appends one manifest
  row and does not bump the revision — this is the check that the table-only hash really is stable
  across the WAF fingerprint.
- `uv run --directory src python -m ingest.iex_state.ingest 2026-11 N3_Punjab` stores the open
  month's partial page with `status: written`, `revision: 1`.
- Appending a byte **inside** the table of that live file and re-running reports `replaced`,
  `revision: 2`, `archive_path: null`, and no `archive/` directory exists.
- Truncating the closed `2026-08` file and re-fetching reports `superseded`, writes `revision: 2`,
  moves the truncated bytes to `data/bronze/iex_state/DAM/2026-08/archive/N3_Punjab/`, and the
  manifest line for that state-month shows the archive path.
- A state-month with no data (e.g. `2026-06 A1_Mizoram`) succeeds: the ~14 KB zero-row page is
  stored at revision 1 and exits 0. It is a stored fact, not a failure.
- A month far outside the published range still returns a page with a table and is stored; a request
  the WAF answers without the table raises `IngestError` and leaves no file.
- `store.manifest_index()` returns one entry per key with the newest `revision` and `fetched_at`, and
  a run that writes 35 state-months leaves the index consistent with the file on disk (35 extra
  lines, revisions as expected on a second run).

## Task 2 — Sync (gap detection over a range)

Ships: `src/ingest/iex_state/sync.py`.

Interface:

- `expected_months(start, end)` — every calendar month the range touches, inclusive, ascending,
  as `YYYY-MM` strings. A range inside one month yields one month.
- `expected_state_months(start, end)` — `expected_months` × every key of `STATES`, deterministic.
- `existing_state_months()` — glob `data/bronze/iex_state/<SEGMENT_NAME>/*/*.html` and read
  `(month, state_slug)` off the path, so `archive/` is excluded by construction. A **zero-byte file
  counts as missing**.
- `month_closed(month, today)` — `today` (IST) is after the month's last day.
- `month_end_instant(month)` — 00:00 IST on the 1st of the following month, the earliest moment a
  fetch can be known to cover the whole month.
- `last_fetch_at(segment, month, state_slug)` — the newest `fetched_at` the manifest index holds for
  the key, or `None` when the key has no row.
- `stale_state_months(start, end)` — state-months present on disk that must be refreshed anyway:
  - **open**: the month has not closed yet (`today` in IST ≤ its last day), or
  - **closed but incomplete**: the month has closed and the last fetch we have a record of is earlier
    than `month_end_instant(month)`. The record is the manifest's `fetched_at`; only when the key has
    no manifest row is the live file's mtime used instead (a hand-dropped file).
- `sync(start, end, refresh, dry_run)` — returns a report with `months`, `expected`, `present`,
  `missing`, `fetched`, `unchanged`, `failed[(month, state, reason)]`.

`--refresh` re-fetches every state-month in range through the same ingestion path, so Task 1's
revision rule handles versioning. Without it, targets are `missing ∪ stale`. `--dry-run` lists the
**missing** state-months and fetches nothing; it makes no network call, because gap detection is
path-based and staleness is manifest-plus-clock.

A failed state-month is recorded and does not stop the rest of the range.

Human reviewer criterion:

- `uv run --directory src python -m ingest.iex_state.sync 2026-08-01 2026-08-31` logs
  `1 month, 35 expected, 0 present, 35 missing`, fetches exactly those, and ends
  `35 fetched, 0 unchanged, 0 failed`.
- Delete `data/bronze/iex_state/DAM/2026-08/N3_Punjab.html` and re-run: `1 missing`, only
  `N3_Punjab` is refetched.
- Re-run again: `0 missing, 0 fetched` — August is closed and its last fetch is after the month
  ended, so nothing is stale.
- `--dry_run` on a range with holes prints exactly the holes and writes nothing.
- With `end` at today, the open month is always refetched even with `0 missing`, and its stored files
  come back `replaced` only when the page actually grew.
- **A closed month whose last fetch predates its end is stale.** Copy the August rows, rewrite their
  `fetched_at` to `2026-08-15T00:00:00Z`, re-run: all 35 August state-months are refetched even
  though none is missing.
- **The inode does not decide.** `touch` the August live files to a December mtime (or `cp` them over
  themselves without `-p`): the manifest still says mid-August, so they stay stale and are refetched.
  Conversely, backdating October's files with `touch -t 202610150000` changes nothing, because their
  manifest rows already say `2026-11-01T…Z` — after the month ended.
- A key with no manifest row (a hand-dropped file) falls back to mtime: drop a page into place without
  touching the manifest and a mid-month mtime marks it stale, an after-month-end mtime does not.
- A state-month whose POST fails (transport error, retries exhausted, non-429 4xx, no table) appears
  in `failed` with a reason and does not block the rest of the range.

## Task 3 — CLI and just targets

Ships: `src/ingest/iex_state/{cli,__main__}.py`, final `justfile`.

Interface:

```
python -m ingest.iex_state [start] [end] [--refresh] [--dry-run]
```

- `start` defaults to `2026-08-01`; `end` defaults to **today in Asia/Kolkata** via `zoneinfo`.
- `YYYY-MM-DD` only; anything else is a usage error. A mid-month `start` is not an error: the range
  is rounded out to whole months, because a month file is the unit.
- `start > end` is a usage error.
- Exit codes: `0` clean run (including "nothing missing"), `1` one or more state-months failed,
  `2` bad arguments.
- One INFO line per state-month, then a summary line:
  `months / expected / present / missing / fetched / unchanged / failed` plus failed state-months and
  reasons. Loguru to stderr, INFO level.

justfile additions (existing IEX and grid targets stay as they are):

```
iex-state-ingest:
    uv run --directory src python -m ingest.iex_state

iex-state-backfill start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m ingest.iex_state {{start}} {{end}}

iex-state-refresh start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m ingest.iex_state {{start}} {{end}} --refresh

iex-state-gaps start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m ingest.iex_state {{start}} {{end}} --dry-run
```

Human reviewer criterion:

- `just iex-state-backfill` on a fresh `data/bronze/iex_state/` fills 2026-08…10 for all 35 states
  (105 files, ~57 MB, ~5 min at 1 s pacing), exits 0, and logs `3 months, 105 expected, 0 present,
  105 missing`.
- `just iex-state-ingest` straight after prints `0 missing` and refetches only the open month (and
  any stale month), not the 105.
- `just iex-state-backfill 2026-11-01 2026-11-03` fetches 35 state-months — the whole of November,
  not three days.
- `just iex-state-backfill 2026-09-01 2026-08-01` prints a usage message, exits 2, makes no network
  calls.
- `uv run --directory src python -m ingest.iex_state --dry-run` prints any gaps and touches nothing.

## Adjacent tasks (deliberately out of scope here)

- Port `prototype/parsing/iex_state.py` to `src/parse/iex_state/`. The canonical
  `<SEGMENT>/<YYYY-MM>/<state_slug>.html` layout keeps the prototype parser's contract: one state per
  file, state readable from `selectpicker('val',[…])`, 96 rows per delivery date, dates in every row.
  The parser, not ingest, decides whether a stored month is empty, short or complete.
- The parse/orchestrator layer owns availability: a state-month stored as a zero-row page is a
  question for it, and driving a re-fetch is `--refresh`.
- GDAM/RTM ingest: change `SEGMENT` in `constants.py` (the layout already carries the segment), or
  extend the CLI with `--segment` and store all three side by side. Deferred because the prototype
  and the current analysis need DAM only.
- Silver/gold layers, `dbt/`, and the same treatment for the IEX "overall" snapshot feed.
- Optional `--verify` that re-reads existing pages and flags a month whose rows do not cover every
  published day.
- Adopt `manifest_index()`'s parse-once idiom in `iex/store.py` and `grid/store.py`. Both still rescan
  the whole manifest per stored key to find the last revision, which is O(keys × lines) per run and
  grows without bound as the append-only log does. Left alone here so this spec changes one feed.

## Deferred / for review

- **Within-month gaps cannot be seen by sync.** A month file is one unit, so a page that silently
  stops mid-month after a bad publish stays "present" until it is stale or refreshed. The parser's
  per-day row count is the authority; closing this in ingest would mean parsing, which ingest
  deliberately does not do.
- **Only DAM.** GDAM and RTM exist for every state and differ in value; adding them is a constants
  change plus a backfill rerun, cheap when wanted, noise until then.
- **Publication lag.** If a delivery date is published late (after the month closed) and after the
  month's completing fetch, the month is closed and not stale, so nothing picks the late day up until
  `--refresh`. Deliberately not built: one observation of the feed showed no such lag.

## Decisions taken

- Bronze unit is the **state-month page**: `iex_state/<SEGMENT_NAME>/<YYYY-MM>/<state_slug>.html`,
  because the feed's own unit is a month and the existing parser consumes exactly that shape.
- A requested range is rounded out to whole months; the stored file is always the full calendar
  month, whatever `dlvDate`/`tdlvDate` the caller asked for.
- **Ingest is a dumb tool.** It validates transport success and the presence of the data table, and
  nothing else: it never parses rows, counts records, or reads dates. A zero-row page is stored with
  a revision as a truthful record of "asked, nothing published".
- The only content check is `table_region`: a response without `table#example` is a WAF interstitial
  or an error page, reported as a failed state-month rather than stored as bronze.
- Content hash is **sha256 of the `<table id="example">…</table>` region only**. The surrounding
  shell carries a per-response WAF fingerprint (`var __uzdbm_N = "…"`) that changes on every
  response, so hashing the document would report a revision on every re-fetch. Bronze still stores
  the bytes exactly as received.
- Revision rule compares against the **live file on disk**, not the manifest, so a hand-dropped or
  truncated file is handled.
- Four store outcomes: `written`, `replaced` (open month, rewritten in place, no archive),
  `superseded` (closed month, old bytes archived), `unchanged`.
- **Completeness is manifest-plus-clock, not the inode.** "Closed" is derived from the clock
  (`month_end < today` IST) and never stored, because it is a fact about the calendar, not about a
  fetch. "When did we last ask" is the newest `fetched_at` the manifest records for the key; only a
  key with no manifest row falls back to the live file's mtime. mtime is a proxy that a `cp` or a
  restore silently rewrites to "now", which would leave a half-fetched month looking complete
  forever; the manifest is the record of what was actually asked.
- **Open** months are always refetched; **closed but incomplete** months are refetched once. This is
  the only tail refresh this feed needs.
- `store.manifest_index()` parses the manifest once per process into
  `{(segment, month, state): (revision, last_fetched_at)}` and maintains it on append, replacing the
  per-key whole-file rescan that `001`/`002` do.
- `--dry-run` lists missing state-months only and makes no network call; staleness is not reported as
  a gap because it is not one.
- DAM only for now (`SEGMENT = "1"`), with the segment as a directory so GDAM/RTM are additive.
- `INTERVALS_PER_DAY = 96` stays in `constants.py` as a declared downstream contract even though
  ingest never reads it.
- Runner types are `msgspec.Struct`, manifest rows written with `msgspec.json`, as in `001`/`002`.
- New just targets are `iex-state-ingest` / `-backfill` / `-refresh` / `-gaps`; the existing IEX and
  grid targets are unchanged.

## Prerequisites

- `brew install just` — `just` is absent on this machine.
- `uv sync --directory src` before the first run; the justfile does not do this implicitly.
- No new Python dependencies: `httpx`, `loguru`, `msgspec` already cover it.

## TODO

Commit hashes are filled in after the human commits each step. Do not start a task until the
previous one is reviewed and committed.

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed | `da7ca87` | done |
| 1 | Ingestion: config + one state-month fetch + manifest + archive rules | — | pending |
| 2 | Sync: month/state gap detection, staleness, gap-fill loop | — | pending |
| 3 | CLI + `just iex-state-ingest` / `just iex-state-backfill` | — | pending |
