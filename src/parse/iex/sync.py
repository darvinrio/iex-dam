"""Gap and staleness detection over a range of delivery dates.

Candidate dates are exactly the dates with a stored bronze revision
(``ingest.iex.sync.existing_dates``) inside the window. Missing bronze is
ingest's concern, not parse's, so it is never a failure here — but the dates with
no stored revision are reported as a WARNING when a range run starts. Each
delivery date is parsed independently: a failing date is recorded and does not
stop the range, and a revision whose parquet already matches both its hash and
its observation time is skipped.

A date can carry more than one stored revision, so the counts below are
revisions, not dates.
"""

from __future__ import annotations

from datetime import date

from loguru import logger

from ingest.iex.sync import existing_dates, missing_dates
from parse.iex.models import Failure, ParseError, ParseReport
from parse.iex.parse import parse_day, plan_day


def parse_range(
    start: date,
    end: date,
    *,
    refresh: bool = False,
    dry_run: bool = False,
) -> ParseReport:
    """Parse every stored revision of every bronze date in ``start…end``.

    Dates without a stored revision are ignored. ``refresh`` ignores the stored
    hash/observation and re-parses everything. ``dry_run`` reports each
    revision's outcome (``parse`` / ``up to date`` / ``empty``) and writes
    nothing.
    """
    candidates = sorted(day for day in existing_dates() if start <= day <= end)
    logger.info(f"{len(candidates)} bronze dates in range")

    missing = missing_dates(start, end)
    if missing:
        logger.warning(
            f"{len(missing)} bronze dates missing in range: "
            + ", ".join(day.isoformat() for day in missing)
        )

    revisions = 0
    written = 0
    unchanged = 0
    empty = 0
    failed: list[Failure] = []

    for day in candidates:
        label = day.isoformat()

        if dry_run:
            try:
                plans = plan_day(day, refresh=refresh)
            except ParseError as exc:
                logger.error(str(exc))
                failed.append(Failure(delivery_date=day, reason=str(exc)))
                continue
            for plan in plans:
                revisions += 1
                if plan.status == "unchanged":
                    unchanged += 1
                    logger.debug(f"{label} r{plan.revision.revision}: up to date")
                elif plan.status == "empty":
                    empty += 1
                    logger.info(f"{label} r{plan.revision.revision}: would be empty")
                else:
                    written += 1
                    logger.info(f"{label} r{plan.revision.revision}: would parse")
            continue

        try:
            results = parse_day(day, refresh=refresh)
        except ParseError as exc:
            logger.error(str(exc))
            failed.append(Failure(delivery_date=day, reason=str(exc)))
            continue

        for result in results:
            revisions += 1
            if result.status == "written":
                written += 1
                logger.info(
                    f"{label} r{result.revision}: written {result.rows} rows"
                )
            elif result.status == "unchanged":
                unchanged += 1
                logger.debug(f"{label} r{result.revision}: unchanged")
            else:
                empty += 1
                logger.info(f"{label} r{result.revision}: empty")

    return ParseReport(
        revisions=revisions,
        written=written,
        unchanged=unchanged,
        empty=empty,
        failed=failed,
    )
