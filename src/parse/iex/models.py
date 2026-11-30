"""Types shared across the IEX parsing modules."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import msgspec

Status = Literal["written", "unchanged", "empty"]


class ParseError(Exception):
    """A single delivery date could not be parsed (unreadable payload or schema)."""


class FileResult(msgspec.Struct, frozen=True):
    """Outcome of parsing one delivery date."""

    delivery_date: date
    status: Status
    path: Path | None
    rows: int
    sha256: str


class Failure(msgspec.Struct, frozen=True):
    """A delivery date whose payload failed to parse, and why."""

    delivery_date: date
    reason: str


class ParseReport(msgspec.Struct):
    """What a parse run over a date range actually did."""

    files: int
    written: int
    unchanged: int
    empty: int
    failed: list[Failure]
