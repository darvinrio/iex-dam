"""Gap and staleness detection over a range of delivery dates.

Candidate dates are exactly the dates with a live bronze file
(``ingest.grid.sync.existing_dates``) inside the window. Missing bronze is
ingest's concern, not parse's, so it is never a failure here — but the dates with
no live bronze file are reported as a WARNING when a range run starts. Each
candidate is parsed independently: a failing date is recorded and does not stop
the range, and a parquet whose stored bronze hash still matches is skipped.

Unlike ``parse/iex_state`` the feed's unit is a single delivery date, so there is
no month rounding: ``2026-10-15…2026-10-16`` parses two dates, not a month.

Staleness is decided only by :func:`parse.grid.state.parse.plan_date`, never by a
second helper, so ``--dry-run`` and a real run cannot disagree.
"""

from __future__ import annotations

from datetime import date

from loguru import logger

from ingest.grid.sync import existing_dates, missing_dates
from parse.grid.state.models import Failure, ParseError, ParseReport
from parse.grid.state.parse import parse_date, plan_date


def parse_range(
    start: date,
    end: date,
    *,
    refresh: bool = False,
    dry_run: bool = False,
) -> ParseReport:
    """Parse every live bronze date in ``start…end`` (inclusive), ascending.

    Dates without a live bronze file are ignored and reported as a WARNING.
    ``refresh`` ignores the stored hash and re-parses everything. ``dry_run``
    reports each date's outcome (``parse`` / ``up to date`` / ``empty``) and
    writes nothing. A failed date is recorded in ``failed`` and the run
    continues.
    """
    candidates = sorted(day for day in existing_dates() if start <= day <= end)
    logger.info(f"{len(candidates)} bronze files in range")

    missing = missing_dates(start, end)
    if missing:
        logger.warning(
            f"{len(missing)} bronze dates missing in range: "
            + ", ".join(day.isoformat() for day in missing)
        )

    written = 0
    unchanged = 0
    empty = 0
    failed: list[Failure] = []

    for day in candidates:
        label = day.isoformat()
        if dry_run:
            try:
                action = plan_date(day, refresh=refresh).status
            except ParseError as exc:
                failed.append(Failure(delivery_date=day, reason=str(exc)))
                continue
            if action == "unchanged":
                unchanged += 1
                logger.debug(f"{label}: up to date")
            elif action == "empty":
                empty += 1
                logger.info(f"{label}: would be empty (0 rows)")
            else:
                written += 1
                logger.info(f"{label}: would parse")
            continue

        try:
            result = parse_date(day, refresh=refresh)
        except ParseError as exc:
            failed.append(Failure(delivery_date=day, reason=str(exc)))
            continue

        if result.status == "written":
            written += 1
            logger.info(f"{label}: written {result.rows} rows")
        elif result.status == "unchanged":
            unchanged += 1
            logger.debug(f"{label}: unchanged")
        else:
            empty += 1
            logger.info(f"{label}: empty")

    return ParseReport(
        files=len(candidates),
        written=written,
        unchanged=unchanged,
        empty=empty,
        failed=failed,
    )
