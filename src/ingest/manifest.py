"""The append-only manifest: reading it, and ranking its revisions.

Every feed keeps one ``manifest.jsonl``: one JSON object per line, one line per
*fetch event*. Bronze bytes are immutable and named for identity, so this log is
the only place observation time lives — a no-op refresh appends a row and never
touches a file.

``revision`` is a **snapshot, not the authority**. The rank is a dense ordering
of the key's distinct ``sha256`` values by ``(published_ist, first_ingested_at,
sha256)``, so a late-arriving older revision renumbers every later one. The log
cannot be rewritten, which means the stored field can go stale; every consumer
recomputes the rank from all rows for the key with :func:`revisions`.

Timestamps are naive IST wall clocks (``YYYY-MM-DDTHH:MM:SS``), matching
``published_ist``'s contract: a zone or offset in the value would let a reader
assume a precision the feed never gave us. The raw UTC ``fetched_at`` of a
fetch event is kept alongside them for audit and is *not* a publish clock.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import msgspec

TS_FMT = "%Y-%m-%dT%H:%M:%S"
_TS_FALLBACKS = (TS_FMT, "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%d %H:%M:%S")

# The feed's clock: a naive IST wall time is what every manifest timestamp is.
IST = ZoneInfo("Asia/Kolkata")

# Sort key for a revision whose publish time could not be read from the feed.
# It sorts *last* so an unknown cannot masquerade as the oldest known revision.
UNKNOWN_PUBLISH = datetime.max


class Revision(msgspec.Struct, frozen=True):
    """One distinct content revision of a key, merged from every fetch event.

    ``revision`` is the dense rank (1-based) among the key's distinct shas.
    ``first_ingested_at`` is the earliest observation of those bytes and
    ``last_ingested_at`` the latest confirmation; the latter may move without a
    new revision, which is exactly what makes a no-op refresh auditable.
    """

    sha256: str
    revision: int
    published_ist: datetime | None
    published_source: str
    first_ingested_at: datetime
    last_ingested_at: datetime
    local_path: str
    bytes: int
    events: int


def format_ts(value: datetime | None) -> str | None:
    """Naive IST datetime -> the manifest's wire form, or ``None``."""
    return None if value is None else value.strftime(TS_FMT)


def now_ist() -> datetime:
    """The current IST wall clock, truncated to whole seconds."""
    return datetime.now(IST).replace(tzinfo=None, microsecond=0)


def parse_ts(value: Any) -> datetime | None:
    """Read a manifest timestamp, or ``None`` when it is absent/garbled."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().removesuffix("Z")
    for fmt in _TS_FALLBACKS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def observed_at(row: Mapping[str, Any]) -> datetime:
    """Earliest observation of a fetch event, fallback chain ending at 1970.

    Rows are written in the current format, so the chain is defensive: it also
    reads a legacy row that only carried a UTC ``fetched_at``.
    """
    for field in ("first_ingested_at", "last_ingested_at"):
        stamp = parse_ts(row.get(field))
        if stamp is not None:
            return stamp

    raw = row.get("fetched_at")
    if isinstance(raw, str) and raw.strip():
        try:
            utc = datetime.strptime(raw.strip(), "%Y-%m-%dT%H:%M:%SZ").replace(
                tzinfo=UTC
            )
        except ValueError:
            pass
        else:
            return utc.astimezone(IST).replace(tzinfo=None)

    return datetime.min


def last_observed_at(row: Mapping[str, Any]) -> datetime:
    """Latest confirmation a fetch event carries.

    This is what a no-op refresh moves: ``first_ingested_at`` stays put, but
    ``last_ingested_at`` becomes the refresh clock. Reading the first field
    would make every refresh invisible downstream.
    """
    for field in ("last_ingested_at", "first_ingested_at"):
        stamp = parse_ts(row.get(field))
        if stamp is not None:
            return stamp
    return observed_at(row)



def read_rows(path: Path) -> list[dict[str, Any]]:
    """Every readable row of a manifest, in file order.

    A malformed line is skipped rather than fatal: the log is append-only and
    hand-editing it is a normal recovery move, so one torn write must not hide
    the rest of the history.
    """
    if not path.is_file():
        return []

    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def append_row(path: Path, row: Any) -> None:
    """Append one fetch event to the log, creating the file if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as handle:
        handle.write(msgspec.json.encode(row) + b"\n")


def select(rows: list[dict[str, Any]], **match: Any) -> list[dict[str, Any]]:
    """Rows whose ``match`` fields all equal the given values."""
    return [
        row
        for row in rows
        if all(row.get(field) == value for field, value in match.items())
    ]


def revisions(rows: list[dict[str, Any]]) -> list[Revision]:
    """Merge one key's fetch events into revisions, ordered by dense rank.

    Distinct ``sha256`` is the identity: repeated fetches of the same bytes are
    one revision whose ``last_ingested_at`` is the newest observation. The
    earliest publish time and the earliest observation win, so a re-listing of
    identical bytes never moves a revision's as-of instant.
    """
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        sha = row.get("sha256")
        if isinstance(sha, str) and sha:
            grouped.setdefault(sha, []).append(row)

    merged: list[Revision] = []
    for sha, events in grouped.items():
        ordered = sorted(events, key=observed_at)

        published: tuple[datetime, str] | None = None
        for event in ordered:
            stamp = parse_ts(event.get("published_ist"))
            if stamp is None:
                continue
            source = event.get("published_source") or "unknown"
            if published is None or stamp < published[0]:
                published = (stamp, str(source))

        first = observed_at(ordered[0])
        last = max(last_observed_at(event) for event in ordered)
        merged.append(
            Revision(
                sha256=sha,
                revision=0,
                published_ist=published[0] if published else None,
                published_source=published[1] if published else "unknown",
                first_ingested_at=first,
                last_ingested_at=last,
                local_path=str(ordered[0].get("local_path") or ""),
                bytes=int(ordered[0].get("bytes") or 0),
                events=len(events),
            )
        )

    merged.sort(
        key=lambda rev: (
            rev.published_ist is None,
            rev.published_ist or UNKNOWN_PUBLISH,
            rev.first_ingested_at,
            rev.sha256,
        )
    )
    return [
        msgspec.structs.replace(rev, revision=rank)
        for rank, rev in enumerate(merged, start=1)
    ]


def revision_for(rows: list[dict[str, Any]], sha256: str) -> Revision | None:
    """The ranked revision carrying ``sha256``, or ``None`` if not stored."""
    for rev in revisions(rows):
        if rev.sha256 == sha256:
            return rev
    return None


def latest(rows: list[dict[str, Any]]) -> Revision | None:
    """Highest ranked revision (``is_latest_revision``'s source of truth)."""
    ranked = revisions(rows)
    return ranked[-1] if ranked else None
