"""Types shared across the IEX state-wise DSM ingestion modules."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import msgspec

# ``written`` means bytes were written for a content hash not seen before for
# this state-month page, including restoring a file that had gone missing;
# ``unchanged`` means the bytes were already stored and only the observation
# time moved. Bronze keeps every distinct page revision, so there is no
# ``replaced`` / ``superseded`` any more.
Status = Literal["written", "unchanged"]


class IngestError(Exception):
    """A single state-month could not be fetched or is not a DSM page."""


class ManifestRow(msgspec.Struct):
    """One line of ``manifest.jsonl``: the append-only fetch log.

    One row per *fetch event*, not per revision: a refresh of already-stored
    bytes appends a row with a fresh ``last_ingested_at``. ``published_ist`` is
    the page-level synthetic anchor (naive IST) and ``published_source`` is
    always ``assumed``: a month page cannot refine a per-date publish instant.
    ``fetched_at`` is the raw UTC observation and is audit only.
    """

    segment: str
    state: str
    state_label: str
    month: str
    from_date: str
    to_date: str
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


class StateMonthResult(msgspec.Struct, frozen=True):
    """Outcome of storing one page revision of one state-month."""

    segment: str
    month: str
    state: str
    state_label: str
    status: Status
    path: Path
    revision: int
    sha256: str
    size: int


class Failure(msgspec.Struct, frozen=True):
    """A state-month whose request failed, and why."""

    month: str
    state: str
    reason: str


class SyncReport(msgspec.Struct):
    """What a sync run over a range of months actually did.

    ``present`` counts state-months in the requested range that already had a
    stored page revision when the run started, so ``expected - present`` is the
    hole the run set out to fill (before ``--refresh`` or the tail widened the
    set). ``missing`` is that hole; ``fetched``/``unchanged`` are what the run
    actually got.
    """

    months: int
    expected: int
    present: int
    missing: int
    fetched: int
    unchanged: int
    failed: list[Failure]
