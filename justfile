# IEX day-ahead ingest into the root bronze layer.
#
# One code path, two windows: `iex-ingest` is the daily cron (today in IST),
# `iex-backfill` is the same sync over an explicit range. Both are gap-driven and
# safe to re-run. `iex-ingest` adds a 3-day tail so a revision published after
# the first fetch is still picked up.

iex-ingest:
    # ingest iex data since last update, re-checking the last 3 days for revisions
    uv run --directory src python -m ingest.iex --tail

iex-backfill start="2026-08-01" end="2026-10-31":
    # backfill data since between range, doesnt repull
    uv run --directory src python -m ingest.iex {{start}} {{end}}

iex-refresh start="2026-08-01" end="2026-10-31":
    # backfill data since between range, repulls and checks sha match
    uv run --directory src python -m ingest.iex {{start}} {{end}} --refresh

iex-gaps start="2026-08-01" end="2026-10-31":
    # check range for data gaps
    uv run --directory src python -m ingest.iex {{start}} {{end}} --dry-run

# IEX day-ahead parse of the bronze layer into per-date silver parquet.
#
# One code path, four windows: `parse` is the daily run (today in IST),
# `parse-backfill` / `parse-refresh` are the same sync over an explicit range,
# `parse-gaps` reports without writing. All are gap- and hash-driven, safe to
# re-run.

parse:
    # parse every stale or missing bronze date since last update
    uv run --directory src python -m parse.iex

parse-backfill start="2026-08-01" end="2026-10-31":
    # parse bronze data between range, skips dates already up to date
    uv run --directory src python -m parse.iex {{start}} {{end}}

parse-refresh start="2026-08-01" end="2026-10-31":
    # re-parse every date in range regardless of stored hash
    uv run --directory src python -m parse.iex {{start}} {{end}} --refresh

parse-gaps start="2026-08-01" end="2026-10-31":
    # report dates that would be parsed, writes nothing
    uv run --directory src python -m parse.iex {{start}} {{end}} --dry-run

# GRID-INDIA NLDC daily PSP ingest into the root bronze layer.
#
# Same one-code-path split as IEX: `grid-ingest` is the daily cron (today in
# IST), `grid-backfill` / `grid-refresh` are the same sync over an explicit
# range. All are gap-driven and safe to re-run.

grid-ingest:
    # ingest grid data since last update, re-checking the last 3 days for revisions
    uv run --directory src python -m ingest.grid --tail

grid-backfill start="2026-08-01" end="2026-10-31":
    # backfill grid data between range, doesnt repull
    uv run --directory src python -m ingest.grid {{start}} {{end}}

grid-refresh start="2026-08-01" end="2026-10-31":
    # backfill grid data between range, repulls and checks sha match
    uv run --directory src python -m ingest.grid {{start}} {{end}} --refresh

grid-gaps start="2026-08-01" end="2026-10-31":
    # check range for grid data gaps
    uv run --directory src python -m ingest.grid {{start}} {{end}} --dry-run

# GRID-INDIA NLDC daily PSP parse of the bronze layer into per-date silver parquet.
#
# Same one-code-path split as the ingest and the IEX parsers:
# `grid-state-parse` is the daily run (today in IST), `grid-state-parse-backfill` /
# `-refresh` are the same sync over an explicit range, `grid-state-parse-gaps`
# reports without writing. All are gap- and hash-driven, safe to re-run.
# `start`/`end` default to empty so Python's own defaults (2026-08-01 .. today in
# IST) apply.

grid-state-parse start="" end="":
    # parse every stale or missing live bronze delivery date since last update
    uv run --directory src python -m parse.grid.state {{start}} {{end}}

grid-state-parse-backfill start="2026-08-01" end="2026-10-31":
    # parse bronze dates between range, skips dates already up to date
    uv run --directory src python -m parse.grid.state {{start}} {{end}}

grid-state-parse-refresh start="2026-08-01" end="2026-10-31":
    # re-parse every date in range regardless of stored hash
    uv run --directory src python -m parse.grid.state {{start}} {{end}} --refresh

grid-state-parse-gaps start="2026-08-01" end="2026-10-31":
    # report dates that would be parsed, writes nothing
    uv run --directory src python -m parse.grid.state {{start}} {{end}} --dry-run

# GRID-INDIA NLDC daily PSP parse of MOP_E Section A (Power Supply Position) into
# per-date regional silver parquet.
#
# Same shape as `grid-state-parse`: `grid-zonal-parse` is the daily run (today in
# IST), `-backfill` / `-refresh` are the same sync over an explicit range,
# `-gaps` reports without writing. All are gap- and hash-driven, safe to re-run.

grid-zonal-parse start="" end="":
    # parse every stale or missing live bronze delivery date since last update
    uv run --directory src python -m parse.grid.zonal {{start}} {{end}}

grid-zonal-parse-backfill start="2026-08-01" end="2026-10-31":
    # parse bronze dates between range, skips dates already up to date
    uv run --directory src python -m parse.grid.zonal {{start}} {{end}}

grid-zonal-parse-refresh start="2026-08-01" end="2026-10-31":
    # re-parse every date in range regardless of stored hash
    uv run --directory src python -m parse.grid.zonal {{start}} {{end}} --refresh

grid-zonal-parse-gaps start="2026-08-01" end="2026-10-31":
    # report dates that would be parsed, writes nothing
    uv run --directory src python -m parse.grid.zonal {{start}} {{end}} --dry-run

# IEX state-wise DSM ingest into the root bronze layer.
#
# Same one-code-path split as IEX/grid: `iex-state-ingest` is the daily cron
# (today in IST), `iex-state-backfill` / `-refresh` are the same sync over an
# explicit range. All are gap-driven and safe to re-run.

iex-state-ingest:
    # ingest iex state data since last update, re-checking the last 3 days for revisions
    uv run --directory src python -m ingest.iex_state --tail

iex-state-backfill start="2026-08-01" end="2026-10-31":
    # backfill iex state data between range, doesnt repull
    uv run --directory src python -m ingest.iex_state {{start}} {{end}}

iex-state-refresh start="2026-08-01" end="2026-10-31":
    # backfill iex state data between range, repulls and checks sha match
    uv run --directory src python -m ingest.iex_state {{start}} {{end}} --refresh

iex-state-gaps start="2026-08-01" end="2026-10-31":
    # check range for iex state data gaps
    uv run --directory src python -m ingest.iex_state {{start}} {{end}} --dry-run

# IEX state-wise DSM parse of the bronze layer into per-state-month silver parquet.
#
# Same one-code-path split as the other parsers: `iex-state-parse` is the daily
# run (today in IST), `iex-state-parse-backfill` / `-refresh` are the same sync
# over an explicit range, `iex-state-parse-gaps` reports without writing. All are
# gap- and hash-driven, safe to re-run. `start`/`end` default to empty so Python's
# own defaults (2026-08-01 .. today in IST) apply.

iex-state-parse start="" end="":
    # parse every stale or missing live bronze state-month since last update
    uv run --directory src python -m parse.iex_state {{start}} {{end}}

iex-state-parse-backfill start="2026-08-01" end="2026-10-31":
    # parse bronze state-months between range, skips state-months already up to date
    uv run --directory src python -m parse.iex_state {{start}} {{end}}

iex-state-parse-refresh start="2026-08-01" end="2026-10-31":
    # re-parse every state-month in range regardless of stored hash
    uv run --directory src python -m parse.iex_state {{start}} {{end}} --refresh

iex-state-parse-gaps start="2026-08-01" end="2026-10-31":
    # report state-months that would be parsed, writes nothing
    uv run --directory src python -m parse.iex_state {{start}} {{end}} --dry-run

# dbt staging layer over the silver parquet.
#
# `data/` is gitignored, so the warehouse directory is recreated each run.
# SILVER_ROOT is absolute (from justfile_directory(), not the invoking cwd) because
# DuckDB freezes the glob text into the view: a relative path would break every
# query outside dbt/. --profiles-dir . pins the profile to dbt/profiles.yml and
# never the stale ~/.dbt/profiles.yml.

dbt-deps:
    # create the warehouse dir, sync the dbt venv and fetch packages.
    # Run once per checkout: staging tests reference dbt_utils, so `dbt parse`
    # fails until dbt/package-lock.yml has been resolved.
    mkdir -p data/silver_gold
    uv sync --directory dbt
    uv run --directory dbt dbt deps

dbt-build:
    # build models and run tests
    mkdir -p data/silver_gold
    SILVER_ROOT="{{justfile_directory()}}/data/silver" uv run --directory dbt dbt build --profiles-dir .

dbt-run:
    # build models only, no tests
    mkdir -p data/silver_gold
    SILVER_ROOT="{{justfile_directory()}}/data/silver" uv run --directory dbt dbt run --profiles-dir .

dbt-test:
    # run tests only
    SILVER_ROOT="{{justfile_directory()}}/data/silver" uv run --directory dbt dbt test --profiles-dir .

dbt-docs:
    # generate docs/catalog into dbt/target
    SILVER_ROOT="{{justfile_directory()}}/data/silver" uv run --directory dbt dbt docs generate --profiles-dir .

# Seed the whole local lake (bronze -> silver -> gold) for the default Aug-Oct window.
#
# One script, dependency order, gap-driven: a re-run is a fast no-op. Logs land in
# logs/; the newest ends with a step/status/seconds summary. See scripts/seed.sh for
# the optional cron line.

seed start="2026-08-01" end="2026-10-31":
    # seed bronze, silver and gold end-to-end for the default window
    ./scripts/seed.sh {{start}} {{end}}
