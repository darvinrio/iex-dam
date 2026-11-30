"""Gap detection and sync over a range of delivery dates.

"Present" means *asked and stored*: at least one non-empty revision file exists
under the date's directory. Ingest never opens the workbook, so a stored file
that turns out to be unreadable still counts as present — content quality is the
parser's question.

The range is every calendar date, inclusive. There is no weekend or holiday
filtering: the catalogue is unbroken.

A date the catalogue does not list is ``unpublished``, not a failure. The daily
cron usually finds today's report not yet published, and that must not be an
error.

Two windows, not one job: the **tail** re-checks the last
``TAIL_REFRESH_DAYS`` calendar days even when they are already stored, because a
revision published after the first fetch is invisible to a missing-only cron.
``grid-backfill`` leaves the tail off and remains missing-only; ``--refresh``
still means the whole requested range.
"""

from __future__ import annotations

from datetime import date, timedelta

from loguru import logger

import config
from ingest.grid.catalogue import entries_between
from ingest.grid.constants import SOURCE
from ingest.grid.ingest import ingest_day
from ingest.grid.models import (
    CatalogueEntry,
    Failure,
    IngestError,
    SyncReport,
    Unpublished,
)


def expected_dates(start: date, end: date) -> list[date]:
    """Every calendar date from ``start`` to ``end``, inclusive, ascending."""
    if start > end:
        raise ValueError(f"start {start} is after end {end}")
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def existing_dates() -> set[date]:
    """Delivery dates with at least one non-empty revision file.

    The date lives in the directory name, not the file name, so the glob is
    ``<month>/<date>/*.xls`` and a zero-byte file counts as missing (a failed
    write, not a fetch).
    """
    root = config.BRONZE_DIR / SOURCE
    found: set[date] = set()
    if not root.is_dir():
        return found

    for path in root.glob("*/*/*.xls"):
        if not path.is_file() or path.stat().st_size == 0:
            continue
        try:
            found.add(date.fromisoformat(path.parent.name))
        except ValueError:
            continue
    return found


def missing_dates(start: date, end: date) -> list[date]:
    """Expected dates in the range with no stored revision, ascending."""
    present = existing_dates()
    return [day for day in expected_dates(start, end) if day not in present]


def catalogue_for(start: date, end: date) -> list[CatalogueEntry]:
    """xls entries the catalogue lists for the range, oldest first.

    The range touches one financial year, or two across April 1; each year is one
    POST, served from the in-process cache after the first call.
    """
    return entries_between(start, end)


def sync(
    start: date,
    end: date,
    *,
    refresh: bool = False,
    tail_days: int = 0,
    dry_run: bool = False,
) -> SyncReport:
    """Fetch the missing dates in the range, every date on refresh, or the tail.

    ``tail_days`` adds the last N calendar days of the range to the missing set,
    which is how the daily cron notices a revision published after the first
    fetch. Every targeted date goes through the same one-day path, so a refresh
    of already-stored bytes appends an ``unchanged`` manifest row and leaves the
    file alone.

    A failed date is recorded and does not stop the rest of the range; an
    unpublished one is recorded and is not a failure. ``dry_run`` makes no
    network call at all — gap detection is filename-based — so it cannot tell
    "not published" from "published but never fetched" and does not claim to.
    """
    expected = expected_dates(start, end)
    present = existing_dates()
    missing = [day for day in expected if day not in present]

    if refresh:
        targets = expected
    else:
        wanted = set(missing)
        if tail_days > 0:
            tail_start = end - timedelta(days=tail_days - 1)
            wanted.update(day for day in expected if day >= tail_start)
        targets = [day for day in expected if day in wanted]

    logger.info(
        f"{len(expected)} expected, {len(missing)} missing"
        + (f", {len(targets)} targeted" if not refresh else "")
    )

    fetched = 0
    unchanged = 0
    unpublished: list[date] = []
    failed: list[Failure] = []

    if dry_run:
        for day in targets:
            logger.info(f"{day.isoformat()}: would fetch")
        return SyncReport(
            expected=len(expected),
            present=sum(1 for day in expected if day in present),
            fetched=fetched,
            unchanged=unchanged,
            unpublished=unpublished,
            failed=failed,
        )

    # Read the catalogue once up front: this warms the per-FY cache and makes an
    # unreadable catalogue stop the run before any workbook is fetched.
    catalogue_for(start, end)

    for day in targets:
        try:
            result = ingest_day(day)
        except IngestError as exc:
            logger.error(f"{day.isoformat()}: failed — {exc}")
            failed.append(Failure(delivery_date=day, reason=str(exc)))
            continue

        if isinstance(result, Unpublished):
            unpublished.append(day)
        elif any(entry.status == "written" for entry in result):
            fetched += 1
        else:
            unchanged += 1

    return SyncReport(
        expected=len(expected),
        present=sum(1 for day in expected if day in present),
        fetched=fetched,
        unchanged=unchanged,
        unpublished=unpublished,
        failed=failed,
    )
