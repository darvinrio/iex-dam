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

# Temporary: single-date GRID fetch for manual verification (removed in Task 3).
grid-fetch date:
    uv run --directory src python -m ingest.grid.ingest {{date}}
