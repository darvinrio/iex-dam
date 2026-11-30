"""Silver file layout, stored bronze hash, and atomic parquet writes.

Silver mirrors the bronze tree one-for-one::

    data/bronze/grid/2026-10/2026-10-27.xls
    data/silver/grid/state/2026-10/2026-10-27.parquet

Each parquet records the bronze content hash in its key-value metadata, so
"is this date parsed?" is answered by comparing that hash with the live bronze
file. Silver keeps no archive: it is reproducible from bronze + manifest.
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime
from pathlib import Path

import polars as pl

import config
from parse.grid.state.constants import (
    PARSED_AT_KEY,
    SILVER_SOURCE_DIR,
    SOURCE_PATH_KEY,
    SOURCE_SHA_KEY,
)


def silver_path(day: date) -> Path:
    """Parquet path for a delivery date: ``grid/state/YYYY-MM/YYYY-MM-DD.parquet``."""
    return SILVER_SOURCE_DIR / day.strftime("%Y-%m") / f"{day.isoformat()}.parquet"


def relative_path(path: Path) -> str:
    """Path relative to the repo root, for provenance metadata."""
    try:
        return str(path.relative_to(config.REPO_ROOT))
    except ValueError:
        return str(path)


def stored_sha(path: Path) -> str | None:
    """The bronze hash a parquet was built from, or ``None`` if unreadable."""
    try:
        metadata = pl.read_parquet_metadata(path)
    except Exception:  # corrupt/truncated parquet: treat as stale, not fatal
        return None
    value = metadata.get(SOURCE_SHA_KEY)
    return value if isinstance(value, str) else None


def write_parquet(
    frame: pl.DataFrame,
    day: date,
    *,
    source_sha: str,
    source_path: str,
    parsed_at: datetime | None = None,
) -> Path:
    """Write the frame atomically with provenance metadata, returning its path."""
    path = silver_path(day)
    path.parent.mkdir(parents=True, exist_ok=True)

    stamp = (parsed_at or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ")
    tmp = path.with_name(path.name + ".tmp")
    frame.write_parquet(
        tmp,
        metadata={
            SOURCE_SHA_KEY: source_sha,
            SOURCE_PATH_KEY: source_path,
            PARSED_AT_KEY: stamp,
        },
    )
    os.replace(tmp, path)
    return path


def remove_parquet(day: date) -> bool:
    """Delete the parquet for a date if it exists; report whether it did."""
    path = silver_path(day)
    if not path.is_file():
        return False
    path.unlink()
    return True
