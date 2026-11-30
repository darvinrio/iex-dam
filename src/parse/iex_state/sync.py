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

from datetime import date

from loguru import logger

from ingest.iex_state.constants import state_slug
from ingest.iex_state.sync import (
    existing_state_months,
    expected_months,
    expected_state_months,
)
from parse.iex_state.models import Failure, ParseError, ParseReport
from parse.iex_state.parse import parse_state_month, plan_state_month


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
                status = plan_state_month(month, state, refresh=refresh).status
            except ParseError as exc:
                logger.error(str(exc))
                failed.append(Failure(month=month, state=state, reason=str(exc)))
                continue
            if status == "unchanged":
                unchanged += 1
                logger.debug(f"{month} {state}: up to date")
            elif status == "empty":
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
            logger.info(f"{month} {state}: written")
        elif result.status == "unchanged":
            unchanged += 1
            logger.debug(f"{month} {state}: unchanged")
        else:
            empty += 1
            logger.info(f"{month} {state}: empty")

    return ParseReport(
        files=len(candidates),
        written=written,
        unchanged=unchanged,
        empty=empty,
        failed=failed,
    )
