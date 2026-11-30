"""The financial-year catalogue: listing, caching and date selection.

GRID-INDIA publishes a catalogue per financial year, not a query per date, so
one POST covers Apr-Mar. The POST is memoised for the life of the process: a
range costs one request per FY it touches, no matter how many dates it fetches.
A new invocation starts cold and re-reads the catalogue, so a report published
since the last run is visible.

Filtering by date and MIME is pure and runs *outside* the cache, so the cached
tuple is never sorted or trimmed in place.
"""

from __future__ import annotations

from datetime import date, datetime
from functools import cache

import msgspec
from loguru import logger

from ingest.grid.constants import (
    FY_START_MONTH,
    MODIFIED_FMT,
    TITLE_DATE_RE,
    XLS_MIME,
)
from ingest.grid.fetch import fetch_catalogue
from ingest.grid.models import CatalogueEntry, CatalogueError, CatalogueResponse


def fy_label(day: date) -> str:
    """Financial year label for a date: ``2026-11-24`` -> ``"2026-27"``."""
    start = day.year if day.month >= FY_START_MONTH else day.year - 1
    return f"{start}-{str(start + 1)[2:]}"


def fy_labels(start: date, end: date) -> list[str]:
    """Distinct FY labels covering a range, ascending: one, or two across April 1."""
    first = start.year if start.month >= FY_START_MONTH else start.year - 1
    last = end.year if end.month >= FY_START_MONTH else end.year - 1
    return [f"{year}-{str(year + 1)[2:]}" for year in range(first, last + 1)]


@cache
def list_files(fy: str) -> tuple[CatalogueEntry, ...]:
    """Every entry the catalogue lists for a financial year, unfiltered.

    Failures are not memoised: ``cache`` keeps only successful returns, so a
    failed POST is retried by the next caller.
    """
    raw = fetch_catalogue(fy)
    try:
        payload = msgspec.json.decode(raw, type=CatalogueResponse)
    except msgspec.DecodeError as exc:
        raise CatalogueError(f"{fy}: unreadable catalogue payload: {exc}") from exc

    entries = tuple(payload.retData or ())
    logger.debug(f"catalogue: {fy} lists {len(entries)} entries")
    return entries


def report_date(entry: CatalogueEntry) -> date:
    """Report (delivery) date from the leading ``dd.mm.yy`` of ``Title_``."""
    match = TITLE_DATE_RE.match(entry.Title_ or "")
    if match is None:
        raise ValueError(f"no date in title {entry.Title_!r}")
    day, month, year = (int(group) for group in match.groups())
    return date(2000 + year, month, day)


def entries_between(start: date, end: date) -> list[CatalogueEntry]:
    """xls entries whose report date falls in the window, oldest first.

    A report date can appear more than once: a revision is published under a new
    filename while the original stays listed.
    """
    found: list[CatalogueEntry] = []
    for label in fy_labels(start, end):
        for entry in list_files(label):
            if entry.MimeType != XLS_MIME:
                continue
            try:
                published = report_date(entry)
            except ValueError:
                logger.debug(f"catalogue: {entry.FilePath} carries no report date")
                continue
            if start <= published <= end:
                found.append(entry)

    found.sort(key=report_date)
    return found


def _revision_key(entry: CatalogueEntry) -> tuple[bool, datetime, int]:
    """Publish order: oldest ``ModifiedOn`` first, unparseable last, then ``Id``."""
    try:
        modified = datetime.strptime(entry.ModifiedOn or "", MODIFIED_FMT)
    except ValueError:
        return (True, datetime.min, entry.Id)
    return (False, modified, entry.Id)


def entries_for(day: date) -> list[CatalogueEntry]:
    """**Every** xls entry for a delivery date, oldest publish first.

    A report date can appear more than once: a revision is published under a new
    filename while the original stays listed. Ingest stores each distinct
    revision, so this returns all of them rather than the newest — ordering is
    publisher metadata, not content sniffing.
    """
    candidates = entries_between(day, day)
    candidates.sort(key=_revision_key)
    return candidates
