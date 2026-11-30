"""Feed identity for the IEX Day-Ahead Market snapshot endpoint.

Everything that describes *the feed* lives here. Everything that is a path or an
environment-tunable value lives in the root ``config.toml`` (see ``src/config.py``).
"""

from __future__ import annotations

from config import BRONZE_DIR

SOURCE = "iex"

BASE_URL = "https://www.iexindia.com/market-data/day-ahead-market/market-snapshot"
HEADERS = {"rsc": "1"}

INTERVAL = "ONE_FOURTH_HOUR"
DP = "SELECT_RANGE"

URL_DATE_FMT = "%d-%m-%Y"
CLI_DATE_FMT = "%Y-%m-%d"

# A revision file is named for its *first observation* and content: the IEX feed
# carries no publisher clock, and the observation is the only ordering the bytes
# give us. ``unknown`` stands in when no observation could be read.
REVISION_TS_FMT = "%Y%m%dT%H%M"
UNKNOWN_STAMP = "unknown"

INTERVALS_PER_DAY = 96
DEFAULT_START = "2026-08-01"
TZ = "Asia/Kolkata"

# Every daily run re-checks the last N calendar days even when they are already
# stored: a revision published after the first fetch is invisible to a
# missing-only cron. ``iex-backfill`` stays missing-only; ``--refresh`` still
# means the whole requested range.
TAIL_REFRESH_DAYS = 3

RETRY_ATTEMPTS = 3
RETRY_BACKOFF = 2.0
DELAY_SECONDS = 1.0

MANIFEST = BRONZE_DIR / SOURCE / "manifest.jsonl"
