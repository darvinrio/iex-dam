"""Feed identity and declared schema for parsed IEX day-ahead market rows.

Feed identity (``SOURCE``, ``DEFAULT_START``, ``TZ``) is reused from ingest so
the parser and the fetcher can never disagree about which feed they describe.
Everything that is a path lives in the root ``config.toml`` (see ``src/config.py``).
"""

from __future__ import annotations

import polars as pl

from config import SILVER_DIR
from ingest.iex.constants import DEFAULT_START, SOURCE, TZ

# Payload keys, kept verbatim as text. Order is the parquet column order.
COLUMNS = (
    "date",
    "period",
    "purchase_bid",
    "sell_bid",
    "mcv",
    "final_scheduled_volume",
    "mcp",
    "congestion",
)

# Eight payload columns as Utf8, plus provenance appended by the parser.
OUTPUT_SCHEMA = pl.Schema(
    {
        **{column: pl.String for column in COLUMNS},
        "delivery_date": pl.Date,
        "source_file": pl.String,
    }
)

# Parquet key-value metadata keys recording which bronze bytes a file came from.
SOURCE_SHA_KEY = "source_sha256"
SOURCE_PATH_KEY = "source_path"
PARSED_AT_KEY = "parsed_at"

SILVER_SOURCE_DIR = SILVER_DIR / SOURCE

__all__ = [
    "COLUMNS",
    "DEFAULT_START",
    "OUTPUT_SCHEMA",
    "PARSED_AT_KEY",
    "SILVER_SOURCE_DIR",
    "SOURCE",
    "SOURCE_PATH_KEY",
    "SOURCE_SHA_KEY",
    "TZ",
]
