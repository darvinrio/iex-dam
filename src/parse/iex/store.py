"""Silver layout for one revision of an IEX delivery date.

Silver mirrors bronze's revision tree one-for-one::

    data/bronze/iex/2026-10/2026-10-15/20261129T1640_a1b2c3d4.rsc
    data/silver/iex/2026-10/2026-10-15/1_a1b2c3d4.parquet

The directory is the delivery date; the file is ``<revision>_<sha8>.parquet``.
Staleness, pruning and the atomic write live in :mod:`parse.revision`, because
all four trees share the same manifest contract.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from parse.iex.constants import SILVER_SOURCE_DIR


def revision_dir(day: date) -> Path:
    """Directory holding every parsed revision of a delivery date."""
    return SILVER_SOURCE_DIR / day.strftime("%Y-%m") / day.isoformat()


def silver_path(day: date, revision: int, sha256: str) -> Path:
    """``iex/YYYY-MM/YYYY-MM-DD/<revision>_<sha8>.parquet``."""
    return revision_dir(day) / f"{revision}_{sha256[:8]}.parquet"
