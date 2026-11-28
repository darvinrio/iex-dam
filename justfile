# Fetch one delivery date into bronze. Temporary: Task 1 verification only,
# replaced by `ingest` / `backfill` in Task 3.

fetch date:
    uv run --directory src python -m ingest.iex.ingest {{date}}
