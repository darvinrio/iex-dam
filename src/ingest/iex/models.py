"""Types shared across the IEX ingestion modules."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import msgspec

Status = Literal["written", "superseded", "unchanged"]


class IngestError(Exception):
    """A single delivery date could not be fetched (transport failure only)."""


class ManifestRow(msgspec.Struct):
    """One line of ``manifest.jsonl``: the append-only fetch log."""

    delivery_date: str
    from_date: str
    to_date: str
    interval: str
    dp: str
    url: str
    fetched_at: str
    bytes: int
    sha256: str
    revision: int
    local_path: str
    status: Status
    archive_path: str | None


class DayResult(msgspec.Struct, frozen=True):
    """Outcome of ingesting one delivery date."""

    delivery_date: date
    status: Status
    path: Path
    revision: int
    sha256: str
    size: int
    archive_path: Path | None = None
