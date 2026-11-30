"""Command-line entrypoint: ``python -m ingest.iex_state [start] [end] [--refresh] [--tail] [--dry-run]``.

One code path for both jobs. ``just iex-state-backfill`` is this same sync over
an explicit window; ``just iex-state-ingest`` is the daily cron, with ``end``
defaulting to today in Asia/Kolkata and ``--tail`` re-checking the last
``TAIL_REFRESH_DAYS`` calendar days.

Dates are ``YYYY-MM-DD`` only. A mid-month ``start`` is not an error: the range
is rounded out to whole months, because a month file is the unit.

Exit codes: ``0`` clean run (including "nothing missing"), ``1`` one or more
state-months failed, ``2`` bad arguments.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

from loguru import logger

from ingest.iex_state.constants import (
    CLI_DATE_FMT,
    DEFAULT_START,
    TAIL_REFRESH_DAYS,
    TZ,
)
from ingest.iex_state.models import SyncReport
from ingest.iex_state.sync import sync

LOG_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | "
    "<level>{message}</level>"
)


def configure_logging() -> None:
    """One INFO line per state-month on stderr; DEBUG (the fetch URL) stays off."""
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
        prog="python -m ingest.iex_state",
        description="Fetch every missing (and stale) state-month in a range into bronze.",
    )
    parser.add_argument(
        "start",
        metavar="START",
        nargs="?",
        default=DEFAULT_START,
        help=f"first date in range, YYYY-MM-DD (default {DEFAULT_START})",
    )
    parser.add_argument(
        "end",
        metavar="END",
        nargs="?",
        default=None,
        help=f"last date in range, YYYY-MM-DD (default today in {TZ})",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="re-fetch every state-month in range, not only the missing/stale ones",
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
        help="list the state-months that would be fetched and fetch nothing",
    )
    return parser


def log_summary(report: SyncReport, *, dry_run: bool) -> None:
    logger.info(
        f"{report.months} month{'s' if report.months != 1 else ''}, "
        f"{report.expected} expected, {report.present} present, "
        f"{report.missing} missing, {report.fetched} fetched, "
        f"{report.unchanged} unchanged, {len(report.failed)} failed"
        + (" (dry run)" if dry_run else "")
    )
    for failure in report.failed:
        logger.error(f"{failure.month} {failure.state}: {failure.reason}")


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

    report = sync(
        start,
        end,
        refresh=args.refresh,
        tail_days=0 if args.refresh or not args.tail else TAIL_REFRESH_DAYS,
        dry_run=args.dry_run,
    )
    log_summary(report, dry_run=args.dry_run)

    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
