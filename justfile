# IEX day-ahead ingest into the root bronze layer.
#
# One code path, two windows: `ingest` is the daily cron (today in IST),
# `backfill` is the same sync over an explicit range. Both are gap-driven and
# safe to re-run.

ingest:
    # ingest data since last update
    uv run --directory src python -m ingest.iex

backfill start="2026-08-01" end="2026-10-31":
    # backfill data since between range, doesnt repull
    uv run --directory src python -m ingest.iex {{start}} {{end}}

refresh start="2026-08-01" end="2026-10-31":
    # backfill data since between range, repulls and checks sha match
    uv run --directory src python -m ingest.iex {{start}} {{end}} --refresh

gaps start="2026-08-01" end="2026-10-31":
    # check range for data gaps
    uv run --directory src python -m ingest.iex {{start}} {{end}} --dry-run

# GRID-INDIA NLDC daily PSP ingest into the root bronze layer.
#
# Same one-code-path split as IEX: `grid-ingest` is the daily cron (today in
# IST), `grid-backfill` / `grid-refresh` are the same sync over an explicit
# range. All are gap-driven and safe to re-run.

grid-ingest:
    # ingest grid data since last update
    uv run --directory src python -m ingest.grid

grid-backfill start="2026-08-01" end="2026-10-31":
    # backfill grid data between range, doesnt repull
    uv run --directory src python -m ingest.grid {{start}} {{end}}

grid-refresh start="2026-08-01" end="2026-10-31":
    # backfill grid data between range, repulls and checks sha match
    uv run --directory src python -m ingest.grid {{start}} {{end}} --refresh

grid-gaps start="2026-08-01" end="2026-10-31":
    # check range for grid data gaps
    uv run --directory src python -m ingest.grid {{start}} {{end}} --dry-run

# IEX state-wise DSM ingest into the root bronze layer.
#
# Same one-code-path split as IEX/grid: `iex-state-ingest` is the daily cron
# (today in IST), `iex-state-backfill` / `-refresh` are the same sync over an
# explicit range. All are gap-driven and safe to re-run.

iex-state-ingest:
    # ingest iex state data since last update
    uv run --directory src python -m ingest.iex_state

iex-state-backfill start="2026-08-01" end="2026-10-31":
    # backfill iex state data between range, doesnt repull
    uv run --directory src python -m ingest.iex_state {{start}} {{end}}

iex-state-refresh start="2026-08-01" end="2026-10-31":
    # backfill iex state data between range, repulls and checks sha match
    uv run --directory src python -m ingest.iex_state {{start}} {{end}} --refresh

iex-state-gaps start="2026-08-01" end="2026-10-31":
    # check range for iex state data gaps
    uv run --directory src python -m ingest.iex_state {{start}} {{end}} --dry-run
