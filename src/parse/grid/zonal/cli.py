"""Command-line entrypoint: ``python -m parse.grid.zonal [start] [end] [--refresh] [--dry-run]``.

Mirrors ``parse.iex.cli`` and ``parse.iex_state.cli``: one code path for both
jobs. ``just grid-zonal-parse-backfill`` is this same sync over an explicit
window; ``just grid-zonal-parse`` is the daily run, with ``end`` defaulting to
today in Asia/Kolkata so the range matches ingest.

The unit is a delivery date, so the window is not rounded: a range is exactly the
dates it names.

Exit codes: ``0`` clean run (including empty/up-to-date), ``1`` one or more dates
failed to parse, ``2`` bad arguments.
"""

from __future__ import annotations

import argparse

from loguru import logger

from ingest.grid.cli import configure_logging, default_end, parse_cli_date
from ingest.grid.constants import DEFAULT_START, TZ
from parse.grid.zonal.models import ParseReport
from parse.grid.zonal.sync import parse_range


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m parse.grid.zonal",
        description="Parse every stored bronze revision of a date in a range into silver.",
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
        help="re-parse every date in range, not only the stale ones",
    )
    parser.add_argument(
        "--dry-run",
        "--dry_run",
        dest="dry_run",
        action="store_true",
        help="report what each date would do and write nothing",
    )
    return parser


def log_summary(report: ParseReport, *, dry_run: bool) -> None:
    logger.info(
        f"{report.revisions} revisions, {report.written} written, "
        f"{report.unchanged} unchanged, {report.empty} empty, "
        f"{len(report.failed)} failed"
        + (" (dry run)" if dry_run else "")
    )
    for failure in report.failed:
        logger.error(failure.reason)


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

    report = parse_range(start, end, refresh=args.refresh, dry_run=args.dry_run)
    log_summary(report, dry_run=args.dry_run)

    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
