"""Gap detection and sync over a range of delivery dates.

"Present" means *asked and stored*: at least one non-empty revision file exists
under the date's directory. Content quality is not this module's business — a
stored zero-record payload for an unpublished date still counts as present.

The range is every calendar date, inclusive. There is no weekend or holiday
filtering: the IEX Day-Ahead Market clears 365 days a year.

Two windows, not one job: the **tail** re-checks the last ``TAIL_REFRESH_DAYS``
calendar days even when they are already stored, because a revision published
after the first fetch is invisible to a missing-only cron. ``iex-backfill``
leaves the tail off and remains missing-only; ``--refresh`` still means the whole
requested range.
"""

from __future__ import annotations

from datetime import date, timedelta

from loguru import logger

import config
from ingest.iex.ingest import ingest_day
from ingest.iex.models import Failure, IngestError, SyncReport


def expected_dates(start: date, end: date) -> list[date]:
    """Every calendar date from ``start`` to ``end``, inclusive, ascending."""
    if start > end:
        raise ValueError(f"start {start} is after end {end}")
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def existing_dates() -> set[date]:
    """Delivery dates with at least one non-empty revision file.

    The date lives in the directory name, not the file name, so the glob is
    ``<month>/<date>/*.rsc`` and a zero-byte file counts as missing (a failed
    write, not a fetch).
    """
    root = config.BRONZE_DIR / "iex"
    found: set[date] = set()
    if not root.is_dir():
        return found

    for path in root.glob("*/*/*.rsc"):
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
    file alone. A failed date is recorded and does not stop the rest of the range.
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
    failed: list[Failure] = []

    for day in targets:
        if dry_run:
            logger.info(f"{day.isoformat()}: would fetch")
            continue
        try:
            result = ingest_day(day)
        except IngestError as exc:
            logger.error(f"{day.isoformat()}: failed — {exc}")
            failed.append(Failure(delivery_date=day, reason=str(exc)))
            continue

        if result.status == "unchanged":
            unchanged += 1
        else:
            fetched += 1

    return SyncReport(
        expected=len(expected),
        present=sum(1 for day in expected if day in present),
        fetched=fetched,
        unchanged=unchanged,
        failed=failed,
    )
