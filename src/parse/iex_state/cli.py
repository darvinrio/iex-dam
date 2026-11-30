"""Command-line entrypoint: ``python -m parse.iex_state [start] [end] [--refresh] [--dry-run]``.

Mirrors ``parse.iex.cli`` and ``ingest.iex_state.cli``: one code path for both
jobs. ``just iex-state-parse-backfill`` is this same sync over an explicit
window; ``just iex-state-parse`` is the daily run, with ``end`` defaulting to
today in Asia/Kolkata so the range matches ingest.

The unit is a state-month, so any window is rounded out to whole months; the CLI
still takes and validates ``YYYY-MM-DD`` boundaries to stay symmetric with
ingest and with the date-based parse.

Exit codes: ``0`` clean run (including empty/up-to-date), ``1`` one or more
state-months failed to parse, ``2`` bad arguments.
"""

from __future__ import annotations

import argparse

from loguru import logger

from ingest.iex.cli import configure_logging, default_end, parse_cli_date
from ingest.iex.constants import DEFAULT_START, TZ
from parse.iex_state.models import ParseReport
from parse.iex_state.sync import parse_range


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m parse.iex_state",
        description="Parse every stored bronze page revision of a state-month in a range into silver.",
    )
    parser.add_argument(
        "start",
        metavar="START",
        nargs="?",
        default=DEFAULT_START,
        help=f"first date, YYYY-MM-DD; the whole month is parsed (default {DEFAULT_START})",
    )
    parser.add_argument(
        "end",
        metavar="END",
        nargs="?",
        default=None,
        help=f"last date, YYYY-MM-DD; the whole month is parsed (default today in {TZ})",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="re-parse every state-month in range, not only the stale ones",
    )
    parser.add_argument(
        "--dry-run",
        "--dry_run",
        dest="dry_run",
        action="store_true",
        help="report what each state-month would do and write nothing",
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
