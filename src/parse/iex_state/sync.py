"""Gap and staleness detection over a range of state-months.

The feed's unit is a calendar month, so the range is rounded out to whole months
exactly as ingest does: a request for ``2026-10-15…2026-10-16`` parses every
October state-month, not two days' worth.

Candidate state-months are exactly the live bronze files in those months
(``ingest.iex_state.sync.existing_state_months``). Missing bronze is ingest's
concern, not parse's, so it is never a failure here — but the state-months with
no live bronze file are reported as a WARNING when a range run starts. Each
candidate is parsed independently: a failing state-month is recorded (including
a stray file whose slug is not a known state) and does not stop the range, and a
parquet whose stored bronze hash still matches is skipped.
"""

from __future__ import annotations

import argparse
from datetime import date

from loguru import logger

from ingest.iex_state.constants import state_slug
from ingest.iex_state.sync import (
    existing_state_months,
    expected_months,
    expected_state_months,
)
from parse.iex_state.models import Failure, ParseError, ParseReport
from parse.iex_state.parse import classify_state_month, parse_state_month


def _missing_state_months(start: date, end: date) -> list[tuple[str, str]]:
    """Expected ``(month, state)`` pairs that have no live bronze file.

    ``existing_state_months`` is keyed by slug, so the expected form values are
    mapped through ``state_slug`` before the lookup.
    """
    present = existing_state_months()
    return [
        (month, state)
        for month, state in expected_state_months(start, end)
        if (month, state_slug(state)) not in present
    ]


def parse_range(
    start: date,
    end: date,
    *,
    refresh: bool = False,
    dry_run: bool = False,
) -> ParseReport:
    """Parse every live bronze state-month in ``start…end`` (months rounded out).

    State-months without a live bronze file are ignored and reported as a
    WARNING. ``refresh`` ignores the stored hash and re-parses everything.
    ``dry_run`` reports each state-month's outcome (``parse`` / ``up to date`` /
    ``empty``) and writes nothing. A failed state-month is recorded in
    ``failed`` and the run continues.
    """
    months = set(expected_months(start, end))
    candidates = sorted(
        (month, state) for month, state in existing_state_months() if month in months
    )
    month_count = len(months)
    logger.info(
        f"{month_count} month{'s' if month_count != 1 else ''}, "
        f"{len(candidates)} bronze files in range"
    )

    missing = _missing_state_months(start, end)
    if missing:
        logger.warning(
            f"{len(missing)} bronze state-months missing in range: "
            + ", ".join(f"{month} {state}" for month, state in missing)
        )

    written = 0
    unchanged = 0
    empty = 0
    failed: list[Failure] = []

    for month, state in candidates:
        if dry_run:
            try:
                action = classify_state_month(month, state, refresh=refresh)
            except ParseError as exc:
                logger.error(str(exc))
                failed.append(Failure(month=month, state=state, reason=str(exc)))
                continue
            if action == "up to date":
                unchanged += 1
                logger.info(f"{month} {state}: up to date")
            elif action == "empty":
                empty += 1
                logger.info(f"{month} {state}: would be empty (0 rows)")
            else:
                written += 1
                logger.info(f"{month} {state}: would parse")
            continue

        try:
            result = parse_state_month(month, state, refresh=refresh)
        except ParseError as exc:
            logger.error(str(exc))
            failed.append(Failure(month=month, state=state, reason=str(exc)))
            continue

        if result.status == "written":
            written += 1
        elif result.status == "unchanged":
            unchanged += 1
        else:
            empty += 1
        logger.info(f"{month} {state}: {result.status}")

    return ParseReport(
        files=len(candidates),
        written=written,
        unchanged=unchanged,
        empty=empty,
        failed=failed,
    )


def _log_summary(report: ParseReport, *, dry_run: bool) -> None:
    logger.info(
        f"{report.files} bronze files, {report.written} written, "
        f"{report.unchanged} unchanged, {report.empty} empty, "
        f"{len(report.failed)} failed"
        + (" (dry run)" if dry_run else "")
    )


def _main(argv: list[str] | None = None) -> int:
    """Temporary Task 2 entrypoint: ``python -m parse.iex_state.sync START END``."""
    from ingest.iex.cli import configure_logging, default_end, parse_cli_date
    from parse.iex_state.constants import DEFAULT_START, TZ

    parser = argparse.ArgumentParser(
        prog="python -m parse.iex_state.sync",
        description="Parse every live bronze state-month in a range (temporary).",
    )
    parser.add_argument(
        "start",
        metavar="START",
        nargs="?",
        default=DEFAULT_START,
        help=f"first date, YYYY-MM-DD (default {DEFAULT_START})",
    )
    parser.add_argument(
        "end",
        metavar="END",
        nargs="?",
        default=None,
        help=f"last date, YYYY-MM-DD (default today in {TZ})",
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
    args = parser.parse_args(argv)

    configure_logging()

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
    _log_summary(report, dry_run=args.dry_run)
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(_main())
