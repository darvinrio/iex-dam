"""Types shared across the IEX state-wise DSM parsing modules."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import msgspec

Status = Literal["written", "unchanged", "empty"]


class ParseError(Exception):
    """A single state-month could not be parsed (payload, schema or identity)."""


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
