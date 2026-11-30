"""Gap and staleness detection over a range of delivery dates.

Candidate dates are exactly the dates that have a live bronze file
(``ingest.iex.sync.existing_dates``) inside the window. Missing bronze is ingest's
concern, not parse's, so it is never a failure here — but the dates with no live
bronze file are reported as a WARNING when a range run starts. Each candidate is
parsed independently: a failing date is recorded and does not stop the range, and
a parquet whose stored bronze hash still matches is skipped.
"""

from __future__ import annotations

from datetime import date

from loguru import logger

from ingest.iex.hashing import content_hash
from ingest.iex.store import bronze_path
from ingest.iex.sync import existing_dates, missing_dates
from parse.iex.extract import extract_records
from parse.iex.models import Failure, ParseError, ParseReport
from parse.iex.parse import parse_day
from parse.iex.store import silver_path, stored_sha


def _classify(day: date, *, refresh: bool) -> str:
    """What ``parse_day`` would do for ``day``, without writing anything.

    Returns ``"up to date"``, ``"empty"``, or ``"parse"``. Reading the payload to
    tell ``empty`` from ``parse`` is cheap (~62 KB) and keeps the dry run honest.
    Raises ``ParseError`` for an unreadable or schema-deviant payload.
    """
    data = bronze_path(day).read_bytes()
    try:
        sha = content_hash(data)
    except ValueError as exc:
        raise ParseError(f"{day.isoformat()}: {exc}") from exc
    existing = silver_path(day)
    if not refresh and existing.is_file() and stored_sha(existing) == sha:
        return "up to date"
    records = extract_records(data, day)
    return "empty" if not records else "parse"


def parse_range(
    start: date,
    end: date,
    *,
    refresh: bool = False,
    dry_run: bool = False,
) -> ParseReport:
    """Parse every live bronze date in ``start…end`` (inclusive), ascending.

    Dates without a live bronze file are ignored. ``refresh`` ignores the stored
    hash and re-parses everything. ``dry_run`` reports each date's outcome
    (``parse`` / ``up to date`` / ``empty``) and writes nothing.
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
        if dry_run:
            try:
                action = _classify(day, refresh=refresh)
            except ParseError as exc:
                logger.error(str(exc))
                failed.append(Failure(delivery_date=day, reason=str(exc)))
                continue
            if action == "up to date":
                unchanged += 1
                logger.debug(f"{day.isoformat()}: up to date")
            elif action == "empty":
                empty += 1
                logger.warning(f"{day.isoformat()}: would be empty (0 records)")
            else:
                written += 1
                logger.warning(f"{day.isoformat()}: would parse")
            continue

        try:
            result = parse_day(day, refresh=refresh)
        except ParseError as exc:
            logger.error(str(exc))
            failed.append(Failure(delivery_date=day, reason=str(exc)))
            continue

        if result.status == "written":
            written += 1
        elif result.status == "unchanged":
            unchanged += 1
        else:
            empty += 1

    return ParseReport(
        files=len(candidates),
        written=written,
        unchanged=unchanged,
        empty=empty,
        failed=failed,
    )
