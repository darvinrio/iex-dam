"""Silver file layout, stored bronze hash, and atomic parquet writes.

Silver mirrors the bronze tree one-for-one::

    data/bronze/iex_state/DAM/2026-10/N3_Punjab.html
    data/silver/iex_state/DAM/2026-10/N3_Punjab.parquet

Each parquet records the bronze content hash in its key-value metadata, so
"is this state-month parsed?" is answered by comparing that hash with the live
bronze file. Silver keeps no archive: it is reproducible from bronze + manifest.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

import config
from parse.iex_state.constants import (
    PARSED_AT_KEY,
    SILVER_SOURCE_DIR,
    SOURCE_PATH_KEY,
    SOURCE_SHA_KEY,
)


def silver_path(month: str, state: str) -> Path:
    """Parquet path for a state-month: ``iex_state/DAM/YYYY-MM/<slug>.parquet``."""
    return SILVER_SOURCE_DIR / month / f"{state}.parquet"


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
    month: str,
    state: str,
    *,
    source_sha: str,
    source_path: str,
    parsed_at: datetime | None = None,
) -> Path:
    """Write the frame atomically with provenance metadata, returning its path."""
    path = silver_path(month, state)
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


def remove_parquet(month: str, state: str) -> bool:
    """Delete the parquet for a state-month if it exists; report whether it did."""
    path = silver_path(month, state)
    if not path.is_file():
        return False
    path.unlink()
    return True
