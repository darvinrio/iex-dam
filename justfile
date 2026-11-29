# IEX day-ahead ingest into the root bronze layer.
#
# One code path, two windows: `ingest` is the daily cron (today in IST),
# `backfill` is the same sync over an explicit range. Both are gap-driven and
# safe to re-run.

ingest:
    uv run --directory src python -m ingest.iex

backfill start="2026-08-01" end="2026-10-31":
    uv run --directory src python -m ingest.iex {{start}} {{end}}
