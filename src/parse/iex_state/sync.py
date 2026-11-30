"""Gap and staleness detection over a range of state-months.

The feed's unit is a calendar month, so the range is rounded out to whole months
exactly as ingest does: a request for ``2026-10-15…2026-10-16`` parses every
October state-month, not two days' worth.

Candidate state-months are exactly the stored bronze pages in those months
(``ingest.iex_state.sync.existing_state_months``). Missing bronze is ingest's
concern, not parse's, so it is never a failure here — but the state-months with
no stored revision are reported as a WARNING when a range run starts. Each
candidate is parsed independently: a failing state-month is recorded (including
a stray file whose slug is not a known state) and does not stop the range, and a
page revision whose parquet already matches its hash and observation time is
skipped.

A state-month can carry more than one stored page revision, so the counts below
are revisions, not state-months.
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
    """Expected ``(month, state)`` pairs that have no stored bronze revision.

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
    """Parse every stored page revision of every state-month in ``start…end``.

    State-months without a stored revision are ignored and reported as a
    WARNING. ``refresh`` ignores the stored hash/observation and re-parses
    everything. ``dry_run`` reports each revision's outcome (``parse`` /
    ``up to date`` / ``empty``) and writes nothing. A failed state-month is
    recorded in ``failed`` and the run continues.
    """
    months = set(expected_months(start, end))
    candidates = sorted(
        (month, state) for month, state in existing_state_months() if month in months
    )
    month_count = len(months)
    logger.info(
        f"{month_count} month{'s' if month_count != 1 else ''}, "
        f"{len(candidates)} bronze state-months in range"
    )

    missing = _missing_state_months(start, end)
    if missing:
        logger.warning(
            f"{len(missing)} bronze state-months missing in range: "
            + ", ".join(f"{month} {state}" for month, state in missing)
        )

    revisions = 0
    written = 0
    unchanged = 0
    empty = 0
    failed: list[Failure] = []

    for month, state in candidates:
        label = f"{month} {state}"

        if dry_run:
            try:
                plans = plan_state_month(month, state, refresh=refresh)
            except ParseError as exc:
                logger.error(str(exc))
                failed.append(Failure(month=month, state=state, reason=str(exc)))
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
            results = parse_state_month(month, state, refresh=refresh)
        except ParseError as exc:
            logger.error(str(exc))
            failed.append(Failure(month=month, state=state, reason=str(exc)))
            continue

        for result in results:
            revisions += 1
            if result.status == "written":
                written += 1
                logger.info(f"{label} r{result.revision}: written {result.rows} rows")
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
