"""Feed identity for the GRID-INDIA NLDC daily power supply position report.

Everything that describes *the feed* lives here. Everything that is a path or an
environment-tunable value lives in the root ``config.toml`` (see ``src/config.py``).

The feed is a catalogue plus a CDN, not a query endpoint: one POST lists a whole
financial year, and each listed entry carries a ``FilePath`` served from
``CDN_URL``. A report date can appear more than once because a revision is
published under a new filename next to the original.
"""

from __future__ import annotations

import re

from config import BRONZE_DIR, GRID_TIMEOUT_SECONDS

SOURCE = "grid"

API_URL = "https://webapi.grid-india.in/api/v1/file"
CDN_URL = "https://webcdn.grid-india.in/"

FILE_TYPE = "DAILY_PSP_REPORT"
SOURCE_CODE = "GRDW"

# The workbook, not the rendered pdf: one entry per report date for each. Only
# this MIME is stored; switching it is the whole of a pdf ingest.
XLS_MIME = "application/vnd.ms-excel"

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
    "Origin": "https://grid-india.in",
    "Referer": "https://grid-india.in/",
}

# ``Title_`` is dirty (``.xls`` / ``.pdf`` suffixes, trailing space), so the
# report date is the leading ``dd.mm.yy`` and nothing else.
TITLE_DATE_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{2})")

# ``ModifiedOn`` / ``CreatedOn`` are publish timestamps, one day after the
# report date. ``dd-mm-yyyy HH:MM``, no seconds.
MODIFIED_FMT = "%d-%m-%Y %H:%M"

# A revision file is named for its publish clock and content, never for the
# delivery date: identity, not observation time, so a no-op refresh keeps the
# same name. ``unknown`` stands in when the catalogue gives no parseable time.
REVISION_TS_FMT = "%Y%m%dT%H%M"
UNKNOWN_STAMP = "unknown"

CLI_DATE_FMT = "%Y-%m-%d"

# Financial year runs Apr-Mar: 2026-11-24 -> "2026-27", 2026-03-31 -> "2025-26".
FY_START_MONTH = 4

DEFAULT_START = "2026-08-01"
TZ = "Asia/Kolkata"

# Every daily run re-checks the last N calendar days even when they are already
# stored: a revision published after the first fetch is invisible to a
# missing-only cron. ``grid-backfill`` stays missing-only; ``--refresh`` still
# means the whole requested range.
TAIL_REFRESH_DAYS = 3

RETRY_ATTEMPTS = 3
RETRY_BACKOFF = 2.0
DELAY_SECONDS = 1.0

MANIFEST = BRONZE_DIR / SOURCE / "manifest.jsonl"

# Configuration owns the number; there is no in-code timeout default.
TIMEOUT_SECONDS = GRID_TIMEOUT_SECONDS
