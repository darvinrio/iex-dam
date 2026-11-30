"""Types shared across the IEX ingestion modules."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import msgspec

# ``written`` means bytes were written for a content hash not seen before for
# this delivery date, including restoring a file that had gone missing;
# ``unchanged`` means the bytes were already stored and only the observation
# time moved. Bronze keeps every distinct revision, so there is no
# ``superseded`` any more.
Status = Literal["written", "unchanged"]


class IngestError(Exception):
    """A single delivery date could not be fetched (transport failure only)."""


class ManifestRow(msgspec.Struct):
    """One line of ``manifest.jsonl``: the append-only fetch log.

    One row per *fetch event*, not per revision: a refresh of already-stored
    bytes appends a row with a fresh ``last_ingested_at`` and nothing else
    changes. ``published_ist`` is the synthetic publish clock (or a live
    observation inside the window), naive IST; ``fetched_at`` is the raw UTC
    observation and is audit only.
    """

    delivery_date: str
    from_date: str
    to_date: str
    interval: str
    dp: str
    url: str
    fetched_at: str
    published_ist: str | None
    published_source: str
    first_ingested_at: str
    last_ingested_at: str
    bytes: int
    sha256: str
    revision: int
    local_path: str
    status: Status


class DayResult(msgspec.Struct, frozen=True):
    """Outcome of storing one revision of one delivery date."""

    delivery_date: date
    status: Status
    path: Path
    revision: int
    sha256: str
    size: int


class Failure(msgspec.Struct, frozen=True):
    """A delivery date whose request failed, and why."""

    delivery_date: date
    reason: str


class SyncReport(msgspec.Struct):
    """What a sync run over a date range actually did.

    ``present`` counts dates in the requested range that already had at least
    one stored revision when the run started, so ``expected - present`` is the
    hole the run set out to fill (before ``--refresh`` or the tail widened the
    set).
    """

    expected: int
    present: int
    fetched: int
    unchanged: int
    failed: list[Failure]
