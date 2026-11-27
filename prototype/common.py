"""Shared, source-agnostic paths for the prototype data lake."""

from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
BRONZE_DIR = DATA_DIR / "bronze"
SILVER_DIR = DATA_DIR / "silver"
