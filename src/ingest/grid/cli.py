"""Command-line entrypoint: ``python -m ingest.grid [start] [end] [--refresh] [--tail] [--dry-run]``.

One code path for both jobs. ``just grid-backfill`` is this same sync over an
explicit window; ``just grid-ingest`` is the daily cron, with ``end`` defaulting
to today in Asia/Kolkata and ``--tail`` adding the last
``TAIL_REFRESH_DAYS`` calendar days so a revision published after the first
fetch is still picked up.

Exit codes: ``0`` clean run (including "nothing missing" and "unpublished"),
``1`` one or more dates failed or the catalogue could not be read, ``2`` bad
arguments.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

from loguru import logger

from ingest.grid.constants import CLI_DATE_FMT, DEFAULT_START, TAIL_REFRESH_DAYS, TZ
from ingest.grid.models import CatalogueError, SyncReport
from ingest.grid.sync import sync

LOG_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | "
    "<level>{message}</level>"
)


def configure_logging() -> None:
    """One INFO line per date on stderr; DEBUG (the fetch URL) stays off."""
    logger.remove()
    logger.add(sys.stderr, level="INFO", format=LOG_FORMAT)


def parse_cli_date(value: str) -> date:
    """Parse a ``YYYY-MM-DD`` CLI date, raising ``ValueError`` on anything else."""
    return datetime.strptime(value, CLI_DATE_FMT).date()


def default_end() -> date:
    """Today in the feed's timezone, not the machine's."""
    return datetime.now(ZoneInfo(TZ)).date()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ingest.grid",
        description="Fetch every missing delivery date in a range into bronze.",
    )
    parser.add_argument(
        "start",
        metavar="START",
        nargs="?",
        default=DEFAULT_START,
        help=f"first delivery date, YYYY-MM-DD (default {DEFAULT_START})",
    )
    parser.add_argument(
        "end",
        metavar="END",
        nargs="?",
        default=None,
        help=f"last delivery date, YYYY-MM-DD (default today in {TZ})",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="re-fetch every date in range, not only the missing ones",
    )
    parser.add_argument(
        "--tail",
        action="store_true",
        help=(
            f"also re-check the last {TAIL_REFRESH_DAYS} calendar days of the range "
            "(the daily cron; catches revisions published after the first fetch)"
        ),
    )
    parser.add_argument(
        "--dry-run",
        "--dry_run",
        dest="dry_run",
        action="store_true",
        help="list the dates that would be fetched and fetch nothing",
    )
    return parser


def log_summary(report: SyncReport, *, dry_run: bool) -> None:
    logger.info(
        f"{report.expected} expected, {report.present} present, "
        f"{report.fetched} fetched, {report.unchanged} unchanged, "
        f"{len(report.unpublished)} unpublished, {len(report.failed)} failed"
        + (" (dry run)" if dry_run else "")
    )
    for day in report.unpublished:
        logger.warning(f"{day.isoformat()}: unpublished")
    for failure in report.failed:
        logger.error(f"{failure.delivery_date.isoformat()}: {failure.reason}")


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        start = parse_cli_date(args.start)
    except ValueError:
        parser.error(f"invalid start {args.start!r}, expected YYYY-MM-DD")

    try:
        end = default_end() if args.end is None else parse_cli_date(args.end)
    except ValueError:
        parser.error(f"invalid end {args.end!r}, expected YYYY-MM-DD")

    if start > end:
        parser.error(f"start {start.isoformat()} is after end {end.isoformat()}")

    try:
        report = sync(
            start,
            end,
            refresh=args.refresh,
            tail_days=0 if args.refresh or not args.tail else TAIL_REFRESH_DAYS,
            dry_run=args.dry_run,
        )
    except CatalogueError as exc:
        logger.error(f"catalogue unreadable — {exc}")
        return 1

    log_summary(report, dry_run=args.dry_run)

    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
