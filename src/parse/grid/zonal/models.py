"""Types shared across the GRID-INDIA zonal parsing modules."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import msgspec

Status = Literal["written", "unchanged", "empty"]

# What a delivery date needs before anything is written; ``parse`` means stale.
PlanStatus = Literal["unchanged", "empty", "parse"]


class ParseError(Exception):
    """A single delivery date could not be parsed (workbook, section or block)."""


class Plan(msgspec.Struct, frozen=True):
    """What one delivery date needs, decided before anything is written.

    ``status`` is ``unchanged`` (the parquet already matches the bronze hash),
    ``empty`` (a valid Section A with zero metric rows) or ``parse``. ``rows`` is
    only populated for the last two, because an up-to-date date never has its
    workbook read.
    """

    delivery_date: date
    bronze: Path
    existing: Path
    sha: str
    prior_sha: str | None
    status: PlanStatus
    rows: list[list[str]]


class FileResult(msgspec.Struct, frozen=True):
    """Outcome of parsing one delivery date."""

    delivery_date: date
    status: Status
    path: Path | None
    rows: int
    sha256: str


class Failure(msgspec.Struct, frozen=True):
    """A delivery date whose workbook failed to parse, and why."""

    delivery_date: date
    reason: str


class ParseReport(msgspec.Struct):
    """What a parse run over a date range actually did."""

    files: int
    written: int
    unchanged: int
    empty: int
    failed: list[Failure]
