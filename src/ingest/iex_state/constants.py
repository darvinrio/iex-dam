"""Feed identity for the IEX state-wise DSM cleared volume / price endpoint.

Everything that describes *the feed* lives here. Everything that is a path or an
environment-tunable value lives in the root ``config.toml`` (see ``src/config.py``).

The feed is a form POST, not a query endpoint: one request returns one state's
15-minute blocks for a delivery-date window, and the window is capped at a month
(a longer range silently returns an empty table). Bronze therefore stores one
file per state-month.
"""

from __future__ import annotations

import re

from config import BRONZE_DIR, IEX_STATE_TIMEOUT_SECONDS

SOURCE = "iex_state"

BASE_URL = "https://iexrtmprice.com/DSM_Data/"
HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
}

# The ``segment`` form value actually posted, and its readable directory name.
SEGMENT = "1"
SEGMENT_NAMES = {"1": "DAM", "2": "GDAM", "3": "RTM"}

# State options from the ``area_code[]`` select on https://iexrtmprice.com/DSM_Data/.
# Keys are the form values; values are the labels shown on the page.
STATES: dict[str, str] = {
    "N1_J&K": "J&K",
    "N1_Himachal Pradesh": "Himachal Pradesh",
    "N1_Chandigarh": "Chandigarh",
    "N1_Haryana": "Haryana",
    "N2_Uttar Pradesh": "UP",
    "N2_Uttarakhand": "Uttarakhand",
    "N2_Rajasthan": "Rajasthan",
    "N2_Delhi": "Delhi",
    "N3_Punjab": "Punjab",
    "E1_West Bengal": "West Bengal",
    "E1_Sikkim": "Sikkim",
    "E1_Bihar": "Bihar",
    "E1_Jharkhand": "Jharkhand",
    "E2_Odisha": "Odisha",
    "W1_MP": "MP",
    "W2_Maharashtra": "Maharashtra",
    "W2_Gujarat": "Gujarat",
    "W2_Daman and Diu": "Daman and Diu",
    "W2_Dadar and Nagar Haveli": "Dadar and Nagar Haveli",
    "W2_Goa (West)": "Goa (West)",
    "W3_Chhattisgarh": "Chhattisgarh",
    "S1_AP": "AP",
    "S1_Telangana": "Telangana",
    "S1_Karnataka": "Karnataka",
    "S1_Goa (South)": "Goa (South)",
    "S2_Tamil Nadu": "Tamil Nadu",
    "S2_Puducherry": "Puducherry",
    "A1_Tripura": "Tripura",
    "A1_Meghalaya": "Meghalaya",
    "A1_Manipur": "Manipur",
    "A1_Mizoram": "Mizoram",
    "A1_Nagaland": "Nagaland",
    "A2_Assam": "Assam",
    "A2_Arunachal Pradesh": "Arunachal Pradesh",
    "S3_Kerala": "Kerala",
}

# The data table is the payload; the rest of the document is site shell carrying
# a per-response WAF fingerprint (``var __uzdbm_N = "…"``). A response without
# this marker is a WAF interstitial or an error page, not a month's data.
TABLE_MARKER = b'<table id="example"'
TABLE_END = b"</table>"

MONTH_FMT = "%Y-%m"
WIRE_DATE_FMT = "%Y-%m-%d"
CLI_DATE_FMT = "%Y-%m-%d"

# A page revision is named for its first observation and content: the DSM feed
# carries no publisher clock. ``unknown`` stands in when no observation exists.
REVISION_TS_FMT = "%Y%m%dT%H%M"
UNKNOWN_STAMP = "unknown"

# Declared downstream contract: every published delivery date has 96 blocks.
# Ingest never reads it.
INTERVALS_PER_DAY = 96

DEFAULT_START = "2026-08-01"
TZ = "Asia/Kolkata"

# Every daily run re-checks the last N calendar days even when their month page
# is already stored: a revision published after the first fetch is invisible to
# a missing-only cron. ``iex-state-backfill`` stays missing-only; ``--refresh``
# still means the whole requested range.
TAIL_REFRESH_DAYS = 3

RETRY_ATTEMPTS = 3
RETRY_BACKOFF = 2.0
DELAY_SECONDS = 1.0

MANIFEST = BRONZE_DIR / SOURCE / "manifest.jsonl"

# Configuration owns the number; there is no in-code timeout default.
TIMEOUT_SECONDS = IEX_STATE_TIMEOUT_SECONDS


def state_slug(state: str) -> str:
    """Make a state form value safe for a file name: ``N3_Punjab``, ``N1_J_K``."""
    return re.sub(r"[^A-Za-z0-9]+", "_", state).strip("_")
