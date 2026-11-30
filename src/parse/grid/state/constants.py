"""Feed identity and declared schema for parsed GRID-INDIA state power supply rows.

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

DATASET = "state"

# ``MOP_E`` carries several sections; this parser reads Section C only.
SHEET_NAME = "MOP_E"

# The ``Region | States`` header row anchors the block. The ``C. Power Supply
# Position in States`` title above it is absent on some dates, so it is not used.
HEADER_LABELS = ("Region", "States")

# The ``D. Transnational Exchanges`` header row ends the block, and its title is
# matched exactly: a renamed or reordered section is a reviewable failure, not a
# silently truncated (or over-long) entity list.
SECTION_D = "D. Transnational Exchanges (MU) - Import(+ve)/Export(-ve)"

# Column indices of the six metric cells kept as payload, in schema order.
METRIC_INDICES = (2, 3, 4, 5, 6, 8)

# Payload cells, kept verbatim as text. Order is the parquet column order.
COLUMNS = (
    "state",
    "max_demand_met_mw",
    "max_demand_shortage_mw",
    "energy_met_mu",
    "drawal_schedule_mu",
    "od_ud_mu",
    "energy_shortage_mu",
)

# Appended after the payload cells.
PROVENANCE = (
    "region",
    "delivery_date",
    "source_file",
    "published_ist",
    "published_source",
    "revision",
    "first_ingested_at",
    "last_ingested_at",
    "sha256",
)

# Seven payload cells plus three provenance columns: nine Utf8 and one Date.
OUTPUT_SCHEMA = pl.Schema(
    {
        **{column: pl.String for column in COLUMNS},
        "region": pl.String,
        "delivery_date": pl.Date,
        "source_file": pl.String,
    }
)

# Parquet key-value metadata keys recording which bronze bytes a file came from.
SOURCE_SHA_KEY = "source_sha256"
SOURCE_PATH_KEY = "source_path"
PARSED_AT_KEY = "parsed_at"

# Silver mirrors the bronze revision tree: ``grid/state/YYYY-MM/YYYY-MM-DD/<rev>_<sha8>.parquet``.
SILVER_SOURCE_DIR = SILVER_DIR / SOURCE / DATASET


def normalize(entity: str) -> str:
    """Map key for an entity name: whitespace collapsed and case-folded.

    The payload spelling is kept verbatim in the parquet; only the map lookup is
    normalised, so ``RIL JAMNAGAR`` and ``RIL Jamnagar`` share one entry.
    """
    return " ".join(entity.split()).casefold()


# The in-file ``NR``/``WR``/... label sits mid-block on one row per region and
# xlrd reports no merged cells, so it cannot be filled up or down: region comes
# from this map instead. The entity set changes mid-window (``Railways_*``,
# ``AMNSIL``, ``BALCO``, ``RIL`` give way to ``Bulk Consumer_{WR,SR,ER,NER}``
# from 2026-09-29); this is the union of the 45 raw spellings, which normalise to
# 44 keys because the two ``RIL`` spellings collapse.
_REGION_ENTITIES: dict[str, tuple[str, ...]] = {
    "NR": (
        "Punjab",
        "Haryana",
        "Rajasthan",
        "Delhi",
        "UP",
        "Uttarakhand",
        "HP",
        "J&K(UT) & Ladakh(UT)",
        "Chandigarh",
        "Railways_NR ISTS",
        "Bulk Consumer_NR ISTS",
    ),
    "WR": (
        "Chhattisgarh",
        "Gujarat",
        "MP",
        "Maharashtra",
        "Goa",
        "DNHDDPDCL",
        "AMNSIL",
        "BALCO",
        "RIL JAMNAGAR",
        "RIL Jamnagar",
        "Bulk Consumer_WR ISTS",
    ),
    "SR": (
        "Andhra Pradesh",
        "Telangana",
        "Karnataka",
        "Kerala",
        "Tamil Nadu",
        "Puducherry",
        "Bulk Consumer_SR ISTS",
    ),
    "ER": (
        "Bihar",
        "DVC",
        "Jharkhand",
        "Odisha",
        "West Bengal",
        "Sikkim",
        "Railways_ER ISTS",
        "Bulk Consumer_ER ISTS",
    ),
    "NER": (
        "Arunachal Pradesh",
        "Assam",
        "Manipur",
        "Meghalaya",
        "Mizoram",
        "Nagaland",
        "Tripura",
        "Bulk Consumer_NER ISTS",
    ),
}

STATE_REGION: dict[str, str] = {
    normalize(name): region
    for region, names in _REGION_ENTITIES.items()
    for name in names
}

__all__ = [
    "COLUMNS",
    "DATASET",
    "DEFAULT_START",
    "HEADER_LABELS",
    "METRIC_INDICES",
    "OUTPUT_SCHEMA",
    "PARSED_AT_KEY",
    "PROVENANCE",
    "SECTION_D",
    "SHEET_NAME",
    "SILVER_SOURCE_DIR",
    "SOURCE",
    "SOURCE_PATH_KEY",
    "SOURCE_SHA_KEY",
    "STATE_REGION",
    "TZ",
    "normalize",
]
