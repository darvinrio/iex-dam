"""Types shared across the GRID-INDIA ingestion modules."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import msgspec

# What a stored day did. ``unpublished`` is not a store outcome — a date the
# catalogue does not list never reaches ``store`` — so it is not a ``Status``.
# ``written`` means bytes were (re)written, including restoring a file that had
# gone missing from disk; ``unchanged`` means the bytes were already stored and
# only the observation time moved.
Status = Literal["written", "unchanged"]


class IngestError(Exception):
    """A single delivery date could not be fetched (transport failure only)."""


class CatalogueError(Exception):
    """The financial-year catalogue could not be listed or understood."""


class CatalogueEntry(msgspec.Struct):
    """One file as the catalogue lists it.

    Field names mirror the feed's JSON verbatim so there is no rename map to get
    wrong; only the fields bronze needs are declared, the rest are ignored.
    """

    Id: int
    Title_: str
    FilePath: str
    MimeType: str
    ModifiedOn: str | None = None
    CreatedOn: str | None = None
    SizeInKb: int | None = None
    PeriodYear: str | None = None
    PeriodMonth: str | None = None


class CatalogueResponse(msgspec.Struct):
    """Envelope of the catalogue POST."""

    retData: list[CatalogueEntry] | None = None


class ManifestRow(msgspec.Struct):
    """One line of ``manifest.jsonl``: the append-only fetch log.

    One row per *fetch event*, not per revision: a refresh of already-stored
    bytes appends a row with a fresh ``last_ingested_at`` and nothing else
    changes. ``published_ist`` is the publisher's clock (catalogue
    ``ModifiedOn``, naive IST); ``fetched_at`` is the raw UTC observation and is
    audit only.
    """

    delivery_date: str
    title: str
    remote_path: str
    remote_id: int
    mime_type: str
    size_kb: int | None
    modified_on: str | None
    created_on: str | None
    period_year: str | None
    period_month: str | None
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


class Unpublished(msgspec.Struct, frozen=True):
    """The catalogue lists no workbook for this delivery date (yet)."""

    delivery_date: date


# What ``ingest_day`` returns: one stored result per catalogue entry, or a date
# with nothing to store. A date can carry more than one entry when the
# publisher revises it, so the stored side is a list.
DayOutcome = list[DayResult] | Unpublished


class Failure(msgspec.Struct, frozen=True):
    """A delivery date whose request failed, and why."""

    delivery_date: date
    reason: str


class SyncReport(msgspec.Struct):
    """What a sync run over a date range actually did.

    ``present`` counts dates in the requested range that already had at least
    one stored revision when the run started, so ``expected - present`` is the
    hole the run set out to fill (before ``--refresh`` or the tail widened the
    set). ``fetched``/``unchanged`` count *dates*: a date is ``fetched`` when any
    of its entries wrote bytes. ``unpublished`` is a first-class, non-fatal
    outcome: the catalogue lists no workbook for that date yet.
    """

    expected: int
    present: int
    fetched: int
    unchanged: int
    unpublished: list[date]
    failed: list[Failure]
