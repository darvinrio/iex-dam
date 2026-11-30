"""Silver layout for one revision of a GRID delivery date.

Silver mirrors bronze's revision tree one-for-one::

    data/bronze/grid/2026-10/2026-10-15/20261016T1047_cf05c825.xls
    data/silver/grid/state/2026-10/2026-10-15/1_cf05c825.parquet

The directory is the delivery date; the file is ``<revision>_<sha8>.parquet``.
Staleness, pruning and the atomic write live in :mod:`parse.revision`, because
all four trees share the same manifest contract.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from parse.grid.state.constants import SILVER_SOURCE_DIR


def revision_dir(day: date) -> Path:
    """Directory holding every parsed revision of a delivery date."""
    return SILVER_SOURCE_DIR / day.strftime("%Y-%m") / day.isoformat()


def silver_path(day: date, revision: int, sha256: str) -> Path:
    """``grid/state/YYYY-MM/YYYY-MM-DD/<revision>_<sha8>.parquet``."""
    return revision_dir(day) / f"{revision}_{sha256[:8]}.parquet"
