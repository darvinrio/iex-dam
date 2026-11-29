"""Gap detection and sync over a range of delivery dates.

"Present" means *asked and stored*: a live bronze file exists and is not empty.
Content quality is not this module's business — a stored zero-record payload for
an unpublished date still counts as present.

The range is every calendar date, inclusive. There is no weekend or holiday
filtering: the IEX Day-Ahead Market clears 365 days a year.
"""

from __future__ import annotations

import argparse
import re
from datetime import date, timedelta

from loguru import logger

import config
from ingest.iex.constants import SOURCE
from ingest.iex.ingest import ingest_day, parse_cli_date
from ingest.iex.models import Failure, IngestError, SyncReport

# Live bronze files only. The archive lives at ``<month>/archive/<date>/``, one
# directory deeper, so a ``<month>/*.rsc`` glob cannot see it — and the name
# check keeps anything else out of the set.
LIVE_NAME = re.compile(r"\d{4}-\d{2}-\d{2}\.rsc")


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

    for path in root.glob("*/*.rsc"):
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
    archived before the live file is replaced. A failed date is recorded and
    does not stop the rest of the range.
    """
    expected = expected_dates(start, end)
    present = existing_dates()
    missing = [day for day in expected if day not in present]
    targets = expected if refresh else missing

    logger.info(f"{len(expected)} expected, {len(missing)} missing")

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


# --------------------------------------------------------------------------- #
# Temporary entrypoint (Task 2 verification; replaced by the CLI in Task 3)
# --------------------------------------------------------------------------- #


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m ingest.iex.sync",
        description="Fetch every missing delivery date in a range.",
    )
    parser.add_argument("start", metavar="YYYY-MM-DD", help="first delivery date")
    parser.add_argument("end", metavar="YYYY-MM-DD", help="last delivery date")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="re-fetch every date in range, not only the missing ones",
    )
    parser.add_argument(
        "--dry_run",
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="list the dates that would be fetched and fetch nothing",
    )
    args = parser.parse_args(argv)

    try:
        start = parse_cli_date(args.start)
        end = parse_cli_date(args.end)
    except ValueError as exc:
        parser.error(str(exc))

    if start > end:
        parser.error(f"start {start.isoformat()} is after end {end.isoformat()}")

    report = sync(start, end, refresh=args.refresh, dry_run=args.dry_run)

    logger.info(
        f"{report.fetched} fetched, {report.unchanged} unchanged, "
        f"{len(report.failed)} failed"
    )
    for failure in report.failed:
        logger.error(f"{failure.delivery_date.isoformat()}: {failure.reason}")

    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
