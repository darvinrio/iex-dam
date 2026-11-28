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

INTERVALS_PER_DAY = 96
DEFAULT_START = "2026-08-01"
TZ = "Asia/Kolkata"

RETRY_ATTEMPTS = 3
RETRY_BACKOFF = 2.0
DELAY_SECONDS = 1.0

MANIFEST = BRONZE_DIR / SOURCE / "manifest.jsonl"
