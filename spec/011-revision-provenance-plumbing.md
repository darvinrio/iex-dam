# Revision Provenance Plumbing

**Spec revision: 3**

## Spec revisions

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-30 | Initial spec. Voids `010-gold-dam-features.md` as its source of truth for revisions. Stores every distinct workbook revision in bronze, attaches a publish timestamp and an ingest timestamp through parse into all four silver trees, and makes lag/grouping tests revision-aware. Gold is deferred to a follow-up spec. |
| 2 | 2026-11-30 | No archive migration: bronze is rebuilt by clean re-ingest for all three sources, so the manual-test archives are discarded. IEX revision order breaks ties on `first_ingested_at`. Adds the IEX silver path layout, revision-aware uniqueness for `interval_start_ist`, the extra source glob segment, and stale-parquet cleanup when a dense rank renumbers. |
| 3 | 2026-11-30 | `2026-10-06` is not an upstream hole: the catalogue lists it (`Id 48713`, `ModifiedOn 07-10-2026 10:45`, sha256 `782e9e87…`) and the manifest already records it as `written`; only the local file was deleted. A clean refetch restores it (39 state / 6 zonal rows), so the post-rebuild counts rise and the `tag:gap` fixture is repaired. Corrects `EXPECTED_GRID_DATES`, `EXPECTED_GRID_ROWS`, `EXPECTED_GRID_ZONAL_ROWS` and the Task 3a/4/5 criteria, drops `--exclude tag:gap` from the green checks. Records that the manifest `revision` field is an append-time snapshot (parsers recompute the dense rank) and that `iex_state.published_source` is always `assumed`. |

## Overall task

Make every layer of the pipeline revision-aware so that a delivery date can carry more than one
stored version of its source, each with a timestamp that says when that version became available.
No gold table, no model work.

The trigger: on 2026-10-16 the GRID workbook for report date 2026-10-15 was published twice —
`..._269.xls` at 10:47 IST and `..._269_611.xls` at 16:38/16:39 IST. Current ingest asks the
catalogue for the newest entry only, and current parse reads only the live bronze file. The older
revision is therefore unreachable downstream, and a row's existence implies "latest known" rather
than "knowable at a particular instant".

The deliverables:

1. **Ingest keeps every distinct revision.** Bronze becomes a set of immutable, content-addressed
   files per delivery date (per state-month for the IEX state tree), never a single "live" file
   that overwrites its predecessor. The existing tree is rebuilt by clean re-ingest for every
   source; there is no in-place migration.
2. **Two timestamps are recorded.** `published_ist` is when the publisher made that revision
   available (GRID: catalogue `ModifiedOn`; IEX: observed fetch or a documented default).
   `last_ingested_at` is when we last confirmed those bytes. Only `published_ist` may drive an
   as-of join; `last_ingested_at` is audit.
3. **Both reach silver**, as real columns, for `grid_state`, `grid_zonal`, `iex` and
   `iex_state_dam`.
4. **Every grouping and gap test is revision-aware.** Grouping is per `(key, delivery_date,
   revision)`; gap checks deduplicate revisions before comparing spacing.

Scope ends at a dbt build where each silver tree has one row set per stored revision and the
existing tests still pass. No gold table, no as-of selection logic, no backend/frontend change.

## Adjacent tasks (out of scope)

- `gold_dam_features` (the voided spec 010). It is re-specified after this lands, and its GRID join
  becomes "newest revision with `published_ist <= D-1 12:00`" instead of "latest manifest row".
- Per-delivery-date revision hashing for the IEX state tree. This spec keeps the state-month page
  as the revision unit; the consequence (a page revision duplicates the month's dates in silver) is
  accepted and documented.
- Verifying IEX publication timing. The 13:00 default is an assumption, not a measured fact.
- Any aggregation, feature derivation, censoring logic, or backend exposure.

## Data reality (verified against the live catalogue, 2026-11-30)

| quantity | value |
|---|---|
| GRID dates in the target window | 92 (`2026-08-01` → `2026-10-31`) |
| GRID dates with two xls revisions in the catalogue | **1** — `2026-10-15` |
| `2026-10-15` revision A | Id 48900, created 16-10 10:47, modified 16-10 10:47, `..._269.xls`, sha256 `cf05c825…` |
| `2026-10-15` revision B | Id 48908, created 16-10 16:38, modified 16-10 16:39, `..._269_611.xls`, sha256 `bffdc8e1…` |
| Both files | 296 448 bytes each, different content, both still downloadable |
| Parsed difference in Section C | one skipped column only (`MOP_E` row 39 col 7, Telangana od/ud); state and zonal extracts are byte-identical |
| Current `silver_grid_state` | 3 608 rows, 91 dates, 39 rows on `2026-10-15` (`2026-10-06`'s bronze file was deleted locally; the catalogue and manifest both carry that date, so a clean re-ingest yields 92 dates) |
| Current `silver_grid_zonal` | 546 rows, 91 dates, 6 rows each |
| `2026-10-06` workbook | Id 48713, modified 07-10-2026 10:45, sha256 `782e9e87…`, 295 936 bytes, parses to 39 state / 6 zonal rows |
| Current `silver_iex_dam` | 8 832 rows, 92 dates × 96 periods |
| Current `silver_iex_state_dam` | 309 120 rows, 92 dates × 96 periods × 35 raw states |
| Current GRID manifest | 92 rows, all `revision = 1`, no `published_ist` |
| Current IEX manifests | `sha256` values were written under an older hashing definition and no longer match the bytes; the clean re-ingest replaces them outright |
| Existing archive | GRID has none. The IEX/IEX state archives are manual-test artifacts, not publisher revisions; they are discarded and every source is re-ingested clean |

Two consequences follow directly:

- Spec 010's claim "GRID revisions in corpus: none" was a property of the de-duplicated corpus,
  not the feed. The catalogue always had two entries for `2026-10-15`; ingest only ever fetched
  the newest.
- Because the differing cell is in a column the parser skips, this particular revision will not
  change any state or zonal value. The plumbing is still mandatory: the next revision that changes
  a parsed column must not silently overwrite its predecessor.

## Target layout

### Bronze (one directory per key, one immutable file per revision)

```
data/bronze/grid/2026-10/2026-10-15/20261016T1047_cf05c825.xls
data/bronze/grid/2026-10/2026-10-15/20261016T1639_bffdc8e1.xls
data/bronze/iex/2026-10/2026-10-15/20261129T1640_a1b2c3d4.rsc
data/bronze/iex_state/DAM/2026-10/N3_Punjab/20261129T1631_e5f6a7b8.html
```

- GRID filename time = the catalogue `ModifiedOn`, compact, interpreted as IST.
- IEX filename time = the revision's first observation (`first_ingested_at`), compact IST. There is
  no publisher clock in the IEX feed.
- `_<sha8>` is the first eight hex characters of the content sha256; it disambiguates two
  revisions published in the same minute and makes the file name immutable.
- Files are never renamed, never overwritten. A no-op refresh appends a manifest row and does not
  touch bytes.
- An unparseable or absent publish time yields `unknown_<sha8>` in the filename; the manifest keeps
  the raw value.

### Manifest (append-only, still the index)

One row per **fetch event**, not per revision. New/changed fields:

| field | meaning |
|---|---|
| `published_ist` | naive IST timestamp when this revision became available |
| `published_source` | `catalogue` (GRID `ModifiedOn`), `observed` (IEX live fetch), `assumed` (IEX default) |
| `first_ingested_at` | earliest observation of this `(key, sha256)`, naive IST |
| `last_ingested_at` | this row's fetch time, naive IST (replaces the semantics of `fetched_at` downstream; the raw UTC `fetched_at` stays) |
| `revision` | dense rank of distinct `sha256` within the key, ordered by `(published_ist, first_ingested_at, sha256)` |
| `sha256`, `local_path`, `status` | unchanged in meaning |

`status` remains `written` / `unchanged`; `written` means a sha not seen before for this key,
`unchanged` means the bytes are already stored and only the observation time moved. IEX synthetic
publish times tie by construction, so `first_ingested_at` is the tiebreaker that restores
chronological order.

### Silver (one parquet per revision)

```
data/silver/grid/state/2026-10/2026-10-15/1_cf05c825.parquet
data/silver/grid/state/2026-10/2026-10-15/2_bffdc8e1.parquet
data/silver/iex/2026-10/2026-10-15/1_a1b2c3d4.parquet
data/silver/iex_state/DAM/2026-10/N3_Punjab/1_e5f6a7b8.parquet
```

Silver mirrors bronze: one `<revision>_<sha8>.parquet` under the key's directory. IEX state writes
one parquet per state-month page revision.

Every tree appends the same provenance columns to its payload:

| column | type | meaning |
|---|---|---|
| `published_ist` | TIMESTAMP (naive IST) | availability instant of this revision |
| `published_source` | VARCHAR | `catalogue` / `observed` / `assumed` |
| `revision` | INTEGER | dense rank within `(tree, delivery_date)`, 1-based |
| `first_ingested_at` | TIMESTAMP (naive IST) | earliest observation |
| `last_ingested_at` | TIMESTAMP (naive IST) | latest confirmation (can move without a new revision) |
| `sha256` | VARCHAR | content identity |
| `source_file` | VARCHAR | existing provenance, now points at the revision file |

`silver_grid_state` gains the same for `state` and `zonal`; `silver_iex_dam` and
`silver_iex_state_dam` gain them too. No column is dropped and no derivation changes.

## Key constants

| constant | value | meaning |
|---|---|---|
| `TAIL_REFRESH_DAYS` | 3 | every daily ingest re-checks the last 3 calendar days, including already-present ones |
| `IEX_PUBLISH_OFFSET` | `delivery_date - 1 day`, 13:00 IST | synthetic publish for IEX rows not observed live |
| `IEX_OBSERVATION_WINDOW_HOURS` | 48 | a fetch within this window of the synthetic instant is `observed`; otherwise `assumed` |
| `EXPECTED_GRID_DATES` | 92 | `2026-08-01` → `2026-10-31` |
| `EXPECTED_GRID_FILES` | 93 | 92 dates, one of which has two revisions |
| `EXPECTED_GRID_ROWS` | 3 686 | 3 608 + 39 (`2026-10-06`) + 39 (the second `2026-10-15` revision) |
| `EXPECTED_GRID_ZONAL_ROWS` | 558 | 546 + 6 + 6 |
| `EXPECTED_IEX_ROWS` | 8 832 | one revision per key after the clean re-ingest |
| `EXPECTED_IEX_STATE_ROWS` | 309 120 | one revision per key after the clean re-ingest |
| `REVISION_GRID_DATE` | `2026-10-15` | the one date with two stored revisions today |

## TODO list

Reviewer queries run against `data/silver_gold/iex.duckdb` from the repo root with the `duckdb`
CLI. Builds use the raw command, not `just`:

```
SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir . [--select …] [--exclude …]
```

| # | Task | Commit | Status |
|---|---|---|---|
| 0 | Spec reviewed and committed (rev 3) | `7acf499` | Committed |
| 1 | GRID ingest: per-date revision dirs, all catalogue entries, timestamps, tail refresh | `8acfc06` | Committed |
| 2 | IEX / IEX state ingest: revision layout, timestamps, tail refresh, clean re-ingest | `a65924f` | Committed |
| 3a | GRID parse: one parquet per revision, provenance columns | `04ac273` | Committed |
| 3b | IEX / IEX state parse: same columns, page-level revision | `04ac273` | Committed |
| 4 | dbt staging: pass-through + revision-aware uniqueness | `97e85fa` | Committed |
| 5 | dbt silver: grain, `is_latest_revision`, existing tests migrated | `1c27a3f` | Committed |
| 6 | New invariants, docs, clean rebuild | `a8e439c` | Done — proof run 2026-12-01 from empty `data/{bronze,silver,silver_gold}`: 93 grid files reproduced byte-identical, 92 iex / 105 iex state refetched, 0 manifest sha mismatches, `dbt build` PASS=163, counts 3 686 / 558 / 8 832 / 309 120, latest-only 3 647 / 552 |

### Task 1 — GRID ingest

Ships: `catalogue` gains "all entries for a date"; `store` writes the per-date revision layout and
the extended manifest row; `ingest` loops every entry and dedupes on sha256; `sync` adds the tail
refresh to the daily path; `existing_dates` reads the new layout.

Rules:

- For a date, fetch **every** xls catalogue entry, oldest first by `(ModifiedOn, Id)`.
- Download and hash each; if the sha is already stored for that date, do not write a file, but do
  append a manifest row with a fresh `last_ingested_at`.
- If the sha is new, write `<YYYYMMDDTHHMM>_<sha8>.xls` under `YYYY-MM/YYYY-MM-DD/`.
- `revision` is the dense rank of distinct shas for the date by
  `(published_ist, first_ingested_at, sha256)`.
- `published_ist` is `ModifiedOn` parsed as naive IST; `published_source = 'catalogue'`.
- `grid-ingest` targets = missing dates **plus** the last `TAIL_REFRESH_DAYS` calendar days.
  `grid-backfill` remains missing-only; `--refresh` remains the whole requested range.
- The old `archive/` directory and "supersede the live file" rule are removed for GRID.
- `2026-10-06` is fetched like any other date. Its earlier absence was a local file deletion, not a
  catalogue hole; a clean refetch restores it.

Reviewer criterion:

- `find data/bronze/grid -name '*.xls' | wc -l` -> **93** after a clean refetch.
- `find data/bronze/grid/2026-10/2026-10-15 -type f` -> exactly two files, ending `cf05c825.xls`
  and `bffdc8e1.xls`.
- `grep 2026-10-15 data/bronze/grid/manifest.jsonl` shows both revisions with
  `published_ist` **10:47** and **16:39**, `published_source = catalogue`, `revision` 1 and 2.
- `just grid-gaps` -> `92 expected, 92 present`.
- Re-running `just grid-refresh 2026-10-15 2026-10-15` creates no new files, appends two
  `unchanged` manifest rows, and moves `last_ingested_at` while `revision` stays 1 and 2.
- A rebuild from scratch (wipe `data/bronze/grid`, `just grid-backfill`) reproduces the same 93
  files; this is the approved destructive step and `data/` is gitignored.

### Task 2 — IEX and IEX state ingest

Ships: the same manifest fields and per-key revision directories as GRID, a tail refresh, and a
clean re-ingest into the new layout. There is no archive migration and no offline move.

Rules:

- IEX unit is one delivery date (`iex`), one state-month page (`iex_state`).
- `published_ist` per row follows the synthetic rule: `delivery_date - 1 day, 13:00 IST`. If the
  first observation falls inside `IEX_OBSERVATION_WINDOW_HOURS` of that instant, use the
  observation and set `published_source = 'observed'`; otherwise `assumed`.
- The state-month page is the revision unit for `iex_state`. One page revision stamps every date
  in the page. Per-date hashing is explicitly deferred.
- Rebuild is destructive and approved (`data/` is gitignored): remove `data/bronze/iex` and
  `data/bronze/iex_state` outright, then `just iex-backfill` and `just iex-state-backfill` into the
  new layout. The `archive/` directories are manual-test churn and are not carried forward.
- The fresh ingest writes a fresh manifest; historical rows are not reused, because their
  `sha256` values were computed under an older hashing definition.

Reviewer criterion:

- `find data/bronze/iex -name '*.rsc' | wc -l` -> **92**;
  `find data/bronze/iex_state -name '*.html' | wc -l` -> **105**; no `archive/` directory exists.
- Every manifest row's `sha256` equals the recomputed content hash of its file, and
  `select count(*) from (select distinct sha256 from manifest where source='iex')` equals the
  number of files on disk.
- A new IEX manifest row carries `published_ist = delivery_date - 1 day 13:00`,
  `published_source` in `observed`/`assumed`, and a non-null `last_ingested_at`.
- `just iex-gaps` and `just iex-state-gaps` report the same missing dates as before the change.
- `just iex-ingest` re-checks the last 3 days and does not refetch older present dates.

### Task 3a — GRID parse

Ships: one shared manifest reader under `src/parse/` (used by all trees), revision-aware planning,
and per-revision parquet output with the provenance columns.

Rules:

- Candidate revisions come from the manifest, not a `*/*.xls` glob.
- One parquet per `(delivery_date, revision)` for state and zonal.
- Staleness is per revision: the parquet exists and its stored `sha256` and `last_ingested_at`
  match the manifest. A newer `last_ingested_at` rewrites only that revision's parquet.
- A date with no revision file stays a WARNING. After the clean re-ingest no date in the window is
  missing, so the path exists but does not fire.
- A late-arriving older revision renumbers the dense ranks, so parse removes parquet files for a
  date that are not in the current `(revision, sha256)` set; the source glob must never pick up a
  stranded file.

Reviewer criterion:

- `select count(*), count(distinct delivery_date), count(distinct revision) from silver_grid_state`
  -> **3 686 | 92 | 2**.
- `select delivery_date, revision, published_ist, count(*) from silver_grid_state where delivery_date = '2026-10-15' group by all order by revision`
  -> **2026-10-15 | 1 | 2026-10-16 10:47 | 39** and **2026-10-15 | 2 | 2026-10-16 16:39 | 39**.
- `select count(*) from silver_grid_zonal` -> **558**; `2026-10-15` has 12 rows across 2
  revisions.
- `select published_ist from silver_grid_state where delivery_date = '2026-10-06' limit 1`
  -> **2026-10-07 10:45**.
- `select count(*) from silver_grid_state where published_source <> 'catalogue'` -> **0**.
- Every row has non-null `first_ingested_at` and `last_ingested_at`, with
  `first_ingested_at <= last_ingested_at`.
- `describe silver_grid_state` contains all seven provenance columns.

### Task 3b — IEX and IEX state parse

Ships: the same columns and the same manifest-driven candidate set for the two IEX trees, with
page-level revisions preserved.

Rules:

- National IEX is parsed per delivery-date revision.
- IEX state is parsed per state-month page revision; every row carries the page's `revision` and
  the row's own synthetic `published_ist`.
- Silver files are `iex/YYYY-MM/YYYY-MM-DD/<revision>_<sha8>.parquet` and
  `iex_state/DAM/YYYY-MM/<slug>/<revision>_<sha8>.parquet`.
- Existing derivations (`interval_start_ist`, MW→MWh, alias joins) are untouched.

Reviewer criterion:

- `select count(*) from silver_iex_dam` -> **8 832**; `select count(*) from silver_iex_state_dam`
  -> **309 120** (no IEX revisions today, so no row growth).
- `select distinct published_ist, published_source from silver_iex_dam where delivery_date = '2026-10-05'`
  -> **2026-10-04 13:00 | assumed**.
- `select count(*) from silver_iex_state_dam where revision <> 1` -> **0**.
- `select count(*) from silver_iex_state_dam where published_ist <> delivery_date - interval 1 day + interval 13 hour` -> **0**.
- The existing `no_gaps` tests on both trees still pass.

### Task 4 — dbt staging

Ships: the seven provenance columns passed through all four staging models, and schema tests
updated so staging is valid at the new grain.

Rules:

- No casting or filtering changes beyond passing columns through.
- `unique_combination_of_columns` keys gain `revision` (the revision is unique within a date; the
  date is not unique within a tree any more).
- All four `models/sources.yml` globs gain one path segment for the per-revision directory:
  `iex/*/*/*.parquet`, `iex_state/DAM/*/*/*.parquet`, `grid/state/*/*/*.parquet`,
  `grid/zonal/*/*/*.parquet`.

Reviewer criterion:

- `dbt build --select staging` exits 0.
- `select count(*) from stg_grid_state` -> **3 686**; staging and silver row counts agree for all
  four trees (`equal_rowcount`).
- `select count(*) from stg_grid_state where revision is null` -> **0**.
- Duplicate `(delivery_date, state)` pairs exist **only** on `2026-10-15`, and only with distinct
  `revision` values: `select delivery_date, count(*) from stg_grid_state group by 1 having count(*) > 39`
  -> one row, `2026-10-15`, **78**.

### Task 5 — dbt silver

Ships: provenance columns in all four silver models, `is_latest_revision`, and the existing
grouping/gap tests migrated to the revision-aware grain. This task must end green, not defer its
test fallout to task 6.

Rules:

- `is_latest_revision` = TRUE for the row with the highest `revision` per analysis key and
  delivery date. It is a convenience for non-as-of consumers only; gold will use `published_ist`
  against a decision instant.
- `rows_per_group_between` and `distinct_per_group_between` group by `(delivery_date, revision)`.
- `assert_grid_region_reconciliation` filters `is_latest_revision` so the duplicate `2026-10-15`
  revision cannot double-count.
- Gap tests keep their existing `select distinct` step and must **not** add `revision` to
  `partition_columns`. A duplicate revision sharing a date must not be reported as a gap.
- `silver_iex_dam.interval_start_ist`'s plain `unique` test becomes revision-aware, e.g.
  `unique_combination_of_columns` on `[interval_start_ist, revision]`.
- `dbt_utils.equal_rowcount` against staging remains attached.

Reviewer criterion:

- `SILVER_ROOT="$PWD/data/silver" uv run --directory dbt dbt build --profiles-dir .`
  exits 0 — no `--exclude tag:gap`: restoring `2026-10-06` repairs the fixture.
- Latest-only counts: `select count(*) from silver_grid_state where is_latest_revision`
  -> **3 647**; zonal -> **552**; iex -> **8 832**; iex state -> **309 120**.
- Duplicate rows exist only for `2026-10-15` and only across revisions:
  `select state_raw, delivery_date, count(*) from silver_grid_state group by all having count(*) > 1`
  returns only `2026-10-15` pairs with 2 rows.
- `select count(*) from silver_grid_state where is_latest_revision and revision <> 2 and delivery_date = '2026-10-15'` -> **0**.
- The two `tag:gap` silver tests now pass (the `2026-10-06` hole is filled). The tag stays on them
  as a real date-gap invariant; the green build needs no exclusion.

### Task 6 — New invariants, docs, clean rebuild

Ships: tests that only make sense once revisions exist, full column documentation, and a from-empty
rebuild proof.

New invariants:

| test | what it proves |
|---|---|
| `revision` is dense and gapless per `(tree, delivery_date)` | no missing or duplicated revision ranks |
| exactly one `is_latest_revision` per `(key, delivery_date)` | the latest flag cannot fan out |
| `published_ist` is not null on every row | availability is always recorded |
| GRID: `published_ist > delivery_date` | a GRID report is never published on or before its own day |
| IEX: `published_ist = delivery_date - 1 day + 13:00` when `published_source = 'assumed'` | the default is applied consistently |
| duplicate-revision gap safety | the `2026-10-15` duplicate does not produce a date-gap failure |

Reviewer criterion:

- Full build from an empty `data/silver_gold`: `dbt build` exits 0.
- `dbt docs generate` writes every column of all four silver models into
  `dbt/target/catalog.json`; no column is undocumented.
- Deleting one `(delivery_date, revision)` row from a scratch copy makes the uniqueness test fail;
  setting two rows to the same revision makes the dense-rank test fail; the duplicate date alone
  does **not** make `no_gaps` fail.
- `just grid-backfill` on an empty bronze directory reproduces 93 files and the silver counts in
  this spec.

## Decisions taken

- **The manifest is the revision index.** Bronze bytes stay immutable; the `last ingest timestamp`
  lives in the append-only manifest, not in a filename or file metadata. A filename is identity,
  not observation time, so a no-op refresh never renames or rewrites a file.
- **Revision identity is distinct sha256 per delivery date**, not catalogue `Id`. A re-listing of
  identical bytes refreshes `last_ingested_at` without creating an as-of revision.
- **`published_ist` is `ModifiedOn`, not `CreatedOn`.** For the 16:38/16:39 file the two differ by
  one minute; `ModifiedOn` is the conservative "bytes last changed" instant and cannot leak a
  revision published after a decision.
- **IEX publish is a documented assumption.** `delivery_date - 1 day 13:00 IST`, matching the
  day-ahead gate close at `D-1 12:00` and the observed `D-2` publication of `DAM(D-1)`.
  `published_source` makes the assumption visible rather than hiding it in prose.
- **IEX state revisions are page-level in this spec.** Per-date hashing is deferred. The known cost
  is duplicate month rows in silver when a page is revised; there are no such revisions in the
  re-ingested corpus today.
- **`iex_state.published_source` is always `assumed`.** A month page's observation clock cannot
  refine a per-date publish instant without breaking the `published_ist = delivery_date - 1 day
  13:00` contract, so the assumption is uniform and visible rather than partially "observed" on a
  timestamp that was never observed.
- **The manifest's `revision` is a snapshot, not the authority.** The dense rank is defined over
  the key's distinct shas, and a late-arriving older revision renumbers every later one. The log is
  append-only, so every ingest and parser recomputes the rank from the full key through one shared
  reader; the stored value exists so a human can `grep` it.
- **`revision` is the grain key, not `published_ist`.** Two synthetic IEX timestamps can collide by
  construction; the dense rank cannot. `published_ist` remains the as-of column for the follow-up.
- **IEX revision order uses `first_ingested_at` as the tiebreaker.** Synthetic publish times are
  identical by construction, so `(published_ist, sha256)` is hash order; the first-observation
  clock restores chronological order and makes `is_latest_revision` select the live bytes.
- **`is_latest_revision` is for analytics only.** It prevents double-counting in reconciliation and
  ad-hoc queries; it is not an as-of rule and must not be used by a future gold model.
- **Every source is rebuilt by clean re-ingest.** No archive is migrated: the IEX/IEX state
  archives are manual-test churn, not publisher revisions, so they are discarded. The re-ingest
  also rewrites the manifest, because the historical IEX `sha256` values were computed under an
  older hashing definition and no longer match the bytes.
- **The daily ingest gains a tail refresh.** A revision published after the first fetch is
  invisible to a missing-only cron; three days is the window. `--refresh` still means the whole
  requested range.

## Deferred / for review

- **Gold as-of selection.** The voided 010's GRID join must become: choose the revision with the
  greatest `published_ist <= (delivery_date - 1 day 12:00 IST)`; if none, the row is incomplete,
  never back-filled from a later revision. Under a strict D-2 lag, `GRID(2026-10-15)` feeds only
  delivery `2026-10-17`, whose noon decision sees the 10:47 revision — the 16:39 revision is not
  consumed by any D-2 noon row. A D-1 or later-day consumer would see it.
- **IEX publication timing is still unverified in-repo.** The 13:00 default is a proxy, not a
  measurement. `published_source` is the hook for replacing it with a real tail-refresh log.
- **IEX state per-date revisions.** If a DSM correction ever lands mid-month, page-level
  duplication becomes a real cost; the fix is to hash each delivery date's row set at parse time.
- **Same-content republication.** This spec keeps the earliest `published_ist` for a sha; a later
  identical re-listing does not create a new as-of revision. If IEX ever re-publishes identical
  bytes after a correction, this rule must be revisited.
- **`2026-10-06` is restored by the clean re-ingest.** It was never an upstream hole: the catalogue
  and the manifest both carried it and only the local file had been deleted. Its return adds 39
  state and 6 zonal rows and repairs the spec-009 gap fixture, so the green gate is a plain
  `dbt build`.
- **Storage growth.** One extra GRID file today. IEX state page-snapshot growth is unbounded in
  theory but zero in the current corpus.
