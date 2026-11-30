"""Feed identity and declared schema for parsed GRID-INDIA zonal power supply rows.

Feed identity (``SOURCE``, ``DEFAULT_START``, ``TZ``) is reused from ingest so the
parser and the fetcher can never disagree about which feed they describe.
Everything that is a path lives in the root ``config.toml`` (see ``src/config.py``).

The payload is text on arrival and stays text here: numbers are cast in dbt, not
in the parser.
"""

from __future__ import annotations

import polars as pl

from config import SILVER_DIR
from ingest.grid.constants import DEFAULT_START, SOURCE, TZ

DATASET = "zonal"

# ``MOP_E`` carries several sections; this parser reads Section A only.
SHEET_NAME = "MOP_E"

# Section A is anchored on its exact title: the blank rows above it move between
# files (row 3 in 63 of the 91 live workbooks, row 4 in the other 28), so a fixed
# row number is not usable, and a renamed section must fail the date rather than
# silently shift or truncate the metric block.
SECTION_A = "A. Power Supply Position at All India and Regional level"

# The section that follows ends the block, matched exactly for the same reason:
# a renamed or reordered section is a reviewable failure, not a shorter block.
SECTION_B = "B. Frequency Profile (%)"

# The published column block, in publication order. ``TOTAL`` is a row like any
# other: it is not a geographic region, and downstream may filter it.
REGIONS = ("NR", "WR", "SR", "ER", "NER", "TOTAL")

# Column indices of those six labels in the region header row.
REGION_INDICES = (2, 3, 4, 5, 6, 7)

# Payload metric names come from row position, never from the labels: the first
# two labels drift across five spellings (``Shoratge``, 19:00 vs 20:00 hrs,
# trailing notes, an embedded newline). This order is the parquet column order
# and the dbt contract.
METRICS = (
    "demand_met_mw",
    "peak_shortage_mw",
    "energy_met_mu",
    "hydro_gen_mu",
    "wind_gen_mu",
    "solar_gen_mu",
    "energy_shortage_mu",
    "max_demand_met_mw",
)

# Eight metric rows plus ``Time of Maximum Demand Met`` (clock values, excluded
# by position). Any other height means a row was inserted or dropped, which would
# shift the positional metric names, so it fails the date.
BLOCK_ROWS = 9

# Payload cells plus provenance, in parquet order.
COLUMNS = ("delivery_date", "region", *METRICS, "source_file")

PROVENANCE = (
    "delivery_date",
    "source_file",
    "published_ist",
    "published_source",
    "revision",
    "first_ingested_at",
    "last_ingested_at",
    "sha256",
)

# Nine Utf8 columns and one Date.
OUTPUT_SCHEMA = pl.Schema(
    {
        "delivery_date": pl.Date,
        "region": pl.String,
        **{metric: pl.String for metric in METRICS},
        "source_file": pl.String,
    }
)

# Parquet key-value metadata keys recording which bronze bytes a file came from.
SOURCE_SHA_KEY = "source_sha256"
SOURCE_PATH_KEY = "source_path"
PARSED_AT_KEY = "parsed_at"

# Silver mirrors the bronze revision tree: ``grid/zonal/YYYY-MM/YYYY-MM-DD/<rev>_<sha8>.parquet``.
SILVER_SOURCE_DIR = SILVER_DIR / SOURCE / DATASET

__all__ = [
    "BLOCK_ROWS",
    "COLUMNS",
    "DATASET",
    "DEFAULT_START",
    "METRICS",
    "OUTPUT_SCHEMA",
    "PARSED_AT_KEY",
    "PROVENANCE",
    "REGIONS",
    "REGION_INDICES",
    "SECTION_A",
    "SECTION_B",
    "SHEET_NAME",
    "SILVER_SOURCE_DIR",
    "SOURCE",
    "SOURCE_PATH_KEY",
    "SOURCE_SHA_KEY",
    "TZ",
]
