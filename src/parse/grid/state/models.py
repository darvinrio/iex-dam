"""Types shared across the GRID-INDIA state parsing modules."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import msgspec

from parse.revision import RevisionPlan

Status = Literal["written", "unchanged", "empty"]

# What one stored revision needs before anything is written; ``parse`` is stale.
PlanStatus = Literal["unchanged", "empty", "parse"]


class ParseError(Exception):
    """A single revision of a delivery date could not be parsed."""


class Plan(msgspec.Struct, frozen=True):
    """What one revision of a delivery date needs, decided before anything is written.

    ``status`` is ``unchanged`` (the parquet already matches the revision's
    hash and observation time), ``empty`` (a valid Section C with zero entity
    rows) or ``parse``. ``rows`` is only populated for the last two, because an
    up-to-date revision never has its workbook read.
    """

    delivery_date: date
    revision: RevisionPlan
    existing: Path
    status: PlanStatus
    rows: list[list[str]]


class FileResult(msgspec.Struct, frozen=True):
    """Outcome of parsing one stored revision."""

    delivery_date: date
    revision: int
    status: Status
    path: Path | None
    rows: int
    sha256: str


class Failure(msgspec.Struct, frozen=True):
    """A revision whose workbook failed to parse, and why."""

    delivery_date: date
    reason: str


class ParseReport(msgspec.Struct):
    """What a parse run over a date range actually did."""

    revisions: int
    written: int
    unchanged: int
    empty: int
    failed: list[Failure]
