"""Types shared across the IEX state-wise DSM parsing modules."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import msgspec

from parse.revision import RevisionPlan

Status = Literal["written", "unchanged", "empty"]

# What one page revision needs before anything is written; ``parse`` is stale.
PlanStatus = Literal["unchanged", "empty", "parse"]


class ParseError(Exception):
    """A single page revision could not be parsed (payload, schema or identity)."""


class Plan(msgspec.Struct, frozen=True):
    """What one page revision needs, decided before anything is written.

    ``status`` is ``unchanged`` (the parquet already matches the page's hash and
    observation time), ``empty`` (a valid page with zero data rows) or
    ``parse``. ``rows`` is only populated for the last two, because an
    up-to-date page never has its table read.
    """

    month: str
    state: str
    form_value: str
    revision: RevisionPlan
    existing: Path
    status: PlanStatus
    rows: list[list[str]]


class FileResult(msgspec.Struct, frozen=True):
    """Outcome of parsing one page revision. ``state`` is the bronze slug."""

    month: str
    state: str
    revision: int
    status: Status
    path: Path | None
    rows: int
    sha256: str


class Failure(msgspec.Struct, frozen=True):
    """A page revision whose payload failed to parse, and why."""

    month: str
    state: str
    reason: str


class ParseReport(msgspec.Struct):
    """What a parse run over a state-month range actually did."""

    revisions: int
    written: int
    unchanged: int
    empty: int
    failed: list[Failure]
