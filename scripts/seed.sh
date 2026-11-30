#!/usr/bin/env bash
# Seed the local data lake end-to-end for the default 2026-08-01 .. 2026-10-31 window.
#
# One code path, dependency order, gap-driven and safe to re-run:
#   ingest (iex, grid, iex-state)
#     -> parse (iex-state, iex, grid-state, grid-zonal)
#       -> dbt build
#
# Usage:  scripts/seed.sh [START] [END]        # defaults 2026-08-01 2026-10-31
# Exit:   0 every step clean, 1 a step failed, 2 bad arguments or a live run holds the lock
#
# A run is a no-op once seeded: every ingest/parse step reports 0 fetched / 0 parsed.
# Logs go to logs/seed-<utc>.log (newest 30 kept); the newest one always ends with a
# step/status/seconds summary.
#
# One-shot for now, cron-ready. To run it daily at 01:30 IST:
#   30 1 * * * cd /Users/darvin/Documents/iex && ./scripts/seed.sh >> logs/cron.log 2>&1
# On macOS, cron may need Full Disk Access to write under ~/Documents.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEFAULT_START="2026-08-01"
DEFAULT_END="2026-10-31"
LOGS="$ROOT/logs"
LOCK="$LOGS/.seed.lock"
KEEP_LOGS=30

# cron starts with a bare PATH; uv and just live in homebrew here.
PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export PATH

START="${1:-$DEFAULT_START}"
END="${2:-$DEFAULT_END}"

fail() {
    echo "seed: $*" >&2
    exit 2
}

[[ "$START" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || fail "invalid START '$START', expected YYYY-MM-DD"
[[ "$END" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || fail "invalid END '$END', expected YYYY-MM-DD"
[[ "$START" > "$END" ]] && fail "START $START is after END $END"

mkdir -p "$LOGS" "$ROOT/data/silver_gold"

# Bronze writes are not concurrency-safe: two runs fetching the same key race on
# the shared <file>.tmp. mkdir is atomic, so it doubles as the mutex.
if ! mkdir "$LOCK" 2>/dev/null; then
    holder="$(cat "$LOCK/pid" 2>/dev/null || true)"
    if [[ -n "$holder" ]] && kill -0 "$holder" 2>/dev/null; then
        echo "seed: another run holds $LOCK (pid $holder)" >&2
        exit 2
    fi
    echo "seed: reclaiming stale lock $LOCK" >&2
    rm -rf "$LOCK"
    mkdir "$LOCK"
fi
echo $$ > "$LOCK/pid"
trap 'rm -rf "$LOCK"' EXIT

LOG="$LOGS/seed-$(date -u +%Y%m%dT%H%M%SZ).log"
exec > >(tee -a "$LOG") 2>&1

RESULTS=()

run() {
    local label="$1"
    shift
    local began=$SECONDS status=0

    printf '\n== %s  (%s)\n' "$label" "$(date +%H:%M:%S)"
    "$@" || status=$?

    if ((status == 0)); then
        printf '== %s: ok (%ds)\n' "$label" "$((SECONDS - began))"
    else
        printf '== %s: FAILED exit %d (%ds)\n' "$label" "$status" "$((SECONDS - began))"
    fi
    RESULTS+=("$label|$status|$((SECONDS - began))")
    return "$status"
}

summary() {
    local row label status seconds

    printf '\n== summary  (%s .. %s)\n' "$START" "$END"
    for row in "${RESULTS[@]}"; do
        IFS='|' read -r label status seconds <<<"$row"
        printf '   %-28s %-6s %4ds\n' "$label" \
            "$( ((status == 0)) && echo ok || echo "FAIL($status)")" "$seconds"
    done
    printf '   log: %s\n' "$LOG"
}

# Ingest first: parse reads bronze, dbt reads the parsed silver parquet.
run "iex-ingest"          just --justfile "$ROOT/justfile" iex-backfill "$START" "$END"
run "grid-ingest"         just --justfile "$ROOT/justfile" grid-backfill "$START" "$END"
run "iex-state-ingest"    just --justfile "$ROOT/justfile" iex-state-backfill "$START" "$END"

run "iex-state-parse"     just --justfile "$ROOT/justfile" iex-state-parse-backfill "$START" "$END"
run "iex-parse"           just --justfile "$ROOT/justfile" parse-backfill "$START" "$END"
run "grid-state-parse"    just --justfile "$ROOT/justfile" grid-state-parse-backfill "$START" "$END"
run "grid-zonal-parse"    just --justfile "$ROOT/justfile" grid-zonal-parse-backfill "$START" "$END"

# Called directly, not via `just dbt-build`: just will not forward --exclude, and
# the deliberate 2026-10-06 GRID hole is tagged `gap`, so an unfiltered build can
# never go green. SILVER_ROOT is absolute because DuckDB freezes the glob text.
run "dbt-build"           env SILVER_ROOT="$ROOT/data/silver" \
    uv run --directory "$ROOT/dbt" dbt build --profiles-dir . --exclude tag:gap

summary

# Keep the newest KEEP_LOGS logs; never prune the one this run just wrote.
ls -1t "$LOGS"/seed-*.log 2>/dev/null | tail -n "+$((KEEP_LOGS + 1))" |
    while read -r old; do
        [[ "$old" == "$LOG" ]] || rm -f "$old"
    done

exit 0
