"""Silver layout for one revision of an IEX state-month page.

Silver mirrors bronze's revision tree one-for-one::

    data/bronze/iex_state/DAM/2026-10/N3_Punjab/20261129T1631_e5f6a7b8.html
    data/silver/iex_state/DAM/2026-10/N3_Punjab/1_e5f6a7b8.parquet

The directory is ``<month>/<state slug>``; the file is
``<revision>_<sha8>.parquet``. The page is the revision unit in this spec, so a
revised page stores a second parquet beside its predecessor and every delivery
date it contains is duplicated across the two.
"""

from __future__ import annotations

from pathlib import Path

from parse.iex_state.constants import SILVER_SOURCE_DIR


def revision_dir(month: str, state: str) -> Path:
    """Directory holding every parsed revision of a state-month page."""
    return SILVER_SOURCE_DIR / month / state


def silver_path(month: str, state: str, revision: int, sha256: str) -> Path:
    """``iex_state/DAM/YYYY-MM/<slug>/<revision>_<sha8>.parquet``."""
    return revision_dir(month, state) / f"{revision}_{sha256[:8]}.parquet"
