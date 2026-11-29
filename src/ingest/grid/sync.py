"""Gap detection and sync over a range of delivery dates.

"Present" means *asked and stored*: a live bronze file exists and is not empty.
Ingest never opens the workbook, so a stored file that turns out to be
unreadable still counts as present — content quality is the parser's question.

The range is every calendar date, inclusive. There is no weekend or holiday
filtering: the catalogue is unbroken.

A date the catalogue does not list is ``unpublished``, not a failure. The daily
cron usually finds today's report not yet published, and that must not be an
error. Unlike IEX, no tail refresh is needed for first publication: an
unpublished date has no live file, so it stays missing and the next run picks it
up. Only revisions to an already-stored date need ``--refresh``.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import date, datetime, timedelta

from loguru import logger

import config
from ingest.grid.catalogue import entries_between
from ingest.grid.constants import CLI_DATE_FMT, SOURCE
from ingest.grid.ingest import ingest_day
from ingest.grid.models import (
    CatalogueEntry,
    CatalogueError,
    Failure,
    IngestError,
    SyncReport,
    Unpublished,
)

# Live bronze files only. The archive lives at ``<month>/archive/<date>/``, one
# directory deeper, so a ``<month>/*.xls`` glob cannot see it — and the name
# check keeps anything else out of the set.
LIVE_NAME = re.compile(r"\d{4}-\d{2}-\d{2}\.xls")


def expected_dates(start: date, end: date) -> list[date]:
    """Every calendar date from ``start`` to ``end``, inclusive, ascending."""
    if start > end:
        raise ValueError(f"start {start} is after end {end}")
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def existing_dates() -> set[date]:
    """Delivery dates with a non-empty live bronze file.

    A zero-byte file counts as missing: it is a failed write, not a fetch.
    """
    root = config.BRONZE_DIR / SOURCE
    found: set[date] = set()
    if not root.is_dir():
        return found

    for path in root.glob("*/*.xls"):
        if not LIVE_NAME.fullmatch(path.name):
            continue
        if not path.is_file() or path.stat().st_size == 0:
            continue
        try:
            found.add(date.fromisoformat(path.stem))
        except ValueError:
            continue
    return found


def missing_dates(start: date, end: date) -> list[date]:
    """Expected dates in the range that have no live bronze file, ascending."""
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
    dry_run: bool = False,
) -> SyncReport:
    """Fetch every date in the range that is missing, or every date on refresh.

    Each date goes through the same one-day path, so ``--refresh`` gets Task 1's
    revision rule for free: unchanged content is a no-op, changed content is
    archived before the live file is replaced. A failed date is recorded and does
    not stop the rest of the range; an unpublished one is recorded and is not a
    failure.

    ``dry_run`` makes no network call at all — gap detection is filename-based —
    so it cannot tell "not published" from "published but never fetched" and
    does not claim to.
    """
    expected = expected_dates(start, end)
    present = existing_dates()
    missing = [day for day in expected if day not in present]
    targets = expected if refresh else missing

    logger.info(f"{len(expected)} expected, {len(missing)} missing")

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
        elif result.status == "unchanged":
            unchanged += 1
        else:
            fetched += 1

    return SyncReport(
        expected=len(expected),
        present=sum(1 for day in expected if day in present),
        fetched=fetched,
        unchanged=unchanged,
        unpublished=unpublished,
        failed=failed,
    )


LOG_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | "
    "<level>{message}</level>"
)


def _main(argv: list[str] | None = None) -> int:
    """Temporary range entrypoint for manual verification (Task 2 only)."""
    parser = argparse.ArgumentParser(
        prog="python -m ingest.grid.sync",
        description="Fetch every missing delivery date in a range into bronze.",
    )
    parser.add_argument("start", metavar="START", help="first delivery date, YYYY-MM-DD")
    parser.add_argument("end", metavar="END", help="last delivery date, YYYY-MM-DD")
    parser.add_argument("--refresh", action="store_true", help="re-fetch every date in range")
    parser.add_argument(
        "--dry-run",
        "--dry_run",
        dest="dry_run",
        action="store_true",
        help="list the dates that would be fetched and fetch nothing",
    )
    args = parser.parse_args(argv)

    try:
        start = datetime.strptime(args.start, CLI_DATE_FMT).date()
        end = datetime.strptime(args.end, CLI_DATE_FMT).date()
    except ValueError:
        parser.error("dates must be YYYY-MM-DD")
    if start > end:
        parser.error(f"start {start.isoformat()} is after end {end.isoformat()}")

    logger.remove()
    logger.add(
        sys.stderr,
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format=LOG_FORMAT,
    )

    try:
        report = sync(start, end, refresh=args.refresh, dry_run=args.dry_run)
    except CatalogueError as exc:
        logger.error(f"catalogue unreadable — {exc}")
        return 1

    logger.info(
        f"{report.expected} expected, {report.present} present, "
        f"{report.fetched} fetched, {report.unchanged} unchanged, "
        f"{len(report.unpublished)} unpublished, {len(report.failed)} failed"
        + (" (dry run)" if args.dry_run else "")
    )
    for day in report.unpublished:
        logger.warning(f"{day.isoformat()}: unpublished")
    for failure in report.failed:
        logger.error(f"{failure.delivery_date.isoformat()}: {failure.reason}")

    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(_main())
