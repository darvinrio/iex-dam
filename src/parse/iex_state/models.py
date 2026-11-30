"""Types shared across the IEX state-wise DSM parsing modules."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import msgspec

Status = Literal["written", "unchanged", "empty"]

# What a state-month needs before anything is written; ``parse`` means stale.
PlanStatus = Literal["unchanged", "empty", "parse"]


class ParseError(Exception):
    """A single state-month could not be parsed (payload, schema or identity)."""


class Plan(msgspec.Struct, frozen=True):
    """What one state-month needs, decided before anything is written.

    ``status`` is ``unchanged`` (the parquet already matches the bronze hash),
    ``empty`` (a valid page with zero data rows) or ``parse``. ``rows`` is only
    populated for the last two, because an up-to-date state-month never has its
    table read.
    """

    month: str
    state: str
    form_value: str
    bronze: Path
    existing: Path
    sha: str
    prior_sha: str | None
    status: PlanStatus
    rows: list[list[str]]


class FileResult(msgspec.Struct, frozen=True):
    """Outcome of parsing one state-month. ``state`` is the bronze slug."""

    month: str
    state: str
    status: Status
    path: Path | None
    rows: int
    sha256: str


class Failure(msgspec.Struct, frozen=True):
    """A state-month whose payload failed to parse, and why."""

    month: str
    state: str
    reason: str


class ParseReport(msgspec.Struct):
    """What a parse run over a state-month range actually did."""

    files: int
    written: int
    unchanged: int
    empty: int
    failed: list[Failure]
