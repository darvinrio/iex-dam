"""Feed identity and declared schema for parsed IEX state-wise DSM rows.

Feed identity (``SOURCE``, ``SEGMENT``, ``DEFAULT_START``, ``TZ``) is reused from
ingest so the parser and the fetcher can never disagree about which feed they
describe. Everything that is a path lives in the root ``config.toml`` (see
``src/config.py``).

The payload is text on arrival and stays text here: numbers and dates are cast in
dbt, not in the parser.
"""

from __future__ import annotations

import polars as pl

from config import SILVER_DIR
from ingest.iex_state.constants import (
    DEFAULT_START,
    SEGMENT,
    SEGMENT_NAMES,
    SOURCE,
    TZ,
)

# Payload cells, kept verbatim as text. Order is the parquet column order.
COLUMNS = (
    "delivery_date",
    "time_period",
    "cleared_buy_mw",
    "cleared_sell_mw",
    "price_rs_mwh",
)

# Appended after the payload cells, derived from the bronze path.
PROVENANCE = ("bid_area", "state", "month", "source_file")

# Five payload cells plus four provenance columns, all Utf8.
OUTPUT_SCHEMA = pl.Schema(
    {
        **{column: pl.String for column in COLUMNS},
        **{column: pl.String for column in PROVENANCE},
    }
)

# Parquet key-value metadata keys recording which bronze bytes a file came from.
SOURCE_SHA_KEY = "source_sha256"
SOURCE_PATH_KEY = "source_path"
PARSED_AT_KEY = "parsed_at"

# Silver mirrors the bronze tree: ``iex_state/DAM/YYYY-MM/<state_slug>.parquet``.
SILVER_SOURCE_DIR = SILVER_DIR / SOURCE / SEGMENT_NAMES[SEGMENT]

__all__ = [
    "COLUMNS",
    "DEFAULT_START",
    "OUTPUT_SCHEMA",
    "PARSED_AT_KEY",
    "PROVENANCE",
    "SILVER_SOURCE_DIR",
    "SOURCE",
    "SOURCE_PATH_KEY",
    "SOURCE_SHA_KEY",
    "TZ",
]
