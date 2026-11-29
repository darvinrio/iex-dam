"""Types shared across the IEX state-wise DSM ingestion modules."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import msgspec

# What a stored state-month did. A month that is still open is rewritten in
# place (``replaced``) because it is a work in progress; once it has closed,
# superseded bytes are archived (``superseded``).
Status = Literal["written", "replaced", "superseded", "unchanged"]


class IngestError(Exception):
    """A single state-month could not be fetched or is not a DSM page."""


class ManifestRow(msgspec.Struct):
    """One line of ``manifest.jsonl``: the append-only fetch log."""

    segment: str
    state: str
    state_label: str
    month: str
    from_date: str
    to_date: str
    url: str
    fetched_at: str
    bytes: int
    sha256: str
    revision: int
    local_path: str
    status: Status
    archive_path: str | None


class StateMonthResult(msgspec.Struct, frozen=True):
    """Outcome of ingesting one state-month."""

    segment: str
    month: str
    state: str
    state_label: str
    status: Status
    path: Path
    revision: int
    sha256: str
    size: int
    archive_path: Path | None = None


class Failure(msgspec.Struct, frozen=True):
    """A state-month whose request failed, and why."""

    month: str
    state: str
    reason: str
