"""Shared, source-agnostic paths for the prototype data lake."""

from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
BRONZE_DIR = DATA_DIR / "bronze"
SILVER_DIR = DATA_DIR / "silver"

# The GRID-INDIA PSP state block also lists entities that are not states/UTs:
# DVC, the Railways ISTS rows, three private/industrial consumers, and — from
# 2026-09-29 — their replacement, the five ``Bulk Consumer_* ISTS`` rows. Their
# taxonomy changes mid-period, so any panel over time must drop them.
NON_STATE_ENTITIES = [
    "DVC",
    "Railways_NR ISTS",
    "Railways_ER ISTS",
    "AMNSIL",
    "BALCO",
    "RIL JAMNAGAR",
    "RIL Jamnagar",
    "Bulk Consumer_NR ISTS",
    "Bulk Consumer_WR ISTS",
    "Bulk Consumer_SR ISTS",
    "Bulk Consumer_ER ISTS",
    "Bulk Consumer_NER ISTS",
]
