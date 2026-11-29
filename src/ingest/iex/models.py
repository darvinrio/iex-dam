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


class Failure(msgspec.Struct, frozen=True):
    """A delivery date whose request failed, and why."""

    delivery_date: date
    reason: str


class SyncReport(msgspec.Struct):
    """What a sync run over a date range actually did.

    ``present`` counts dates in the requested range that already had a live
    bronze file when the run started, so ``expected - present`` is the hole the
    run set out to fill (before ``--refresh`` widened the set).
    """

    expected: int
    present: int
    fetched: int
    unchanged: int
    failed: list[Failure]
