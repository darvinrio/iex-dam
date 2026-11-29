"""Form construction and transport for the DSM endpoint.

The feed takes a form POST: one segment, one state, one delivery-date window.
The window is capped at a calendar month by the server (a longer range comes
back with zero rows and no error), so callers pass ``YYYY-MM`` and the last day
is derived here.
"""

from __future__ import annotations

import calendar
import time
from datetime import date, datetime

import httpx
from loguru import logger

from ingest.iex_state.constants import (
    BASE_URL,
    DELAY_SECONDS,
    HEADERS,
    MONTH_FMT,
    RETRY_ATTEMPTS,
    RETRY_BACKOFF,
    SEGMENT,
    STATES,
    TIMEOUT_SECONDS,
    WIRE_DATE_FMT,
)
from ingest.iex_state.models import IngestError


def month_bounds(month: str) -> tuple[date, date]:
    """First and last day of a ``YYYY-MM`` month, raising ``ValueError`` otherwise.

    ``strptime`` is lenient about zero padding (``2026-8`` parses), and the raw
    string becomes a directory name and a manifest key, so the round-trip check
    is what makes "matches YYYY-MM" strict: ``2026-8`` must not grow its own tree.
    """
    try:
        start = datetime.strptime(month, MONTH_FMT).date()
    except ValueError as exc:
        raise ValueError(f"invalid month {month!r}, expected YYYY-MM") from exc
    if start.strftime(MONTH_FMT) != month:
        raise ValueError(f"invalid month {month!r}, expected YYYY-MM")

    last_day = calendar.monthrange(start.year, start.month)[1]
    return start, start.replace(day=last_day)


def build_form_data(
    state: str, month: str, segment: str = SEGMENT
) -> dict[str, str]:
    """The POST body for one state-month, dates in the wire format."""
    if state not in STATES:
        raise ValueError(f"unknown state {state!r}")
    start, end = month_bounds(month)
    return {
        "segment": segment,
        "area_code[]": state,
        "dlvDate": start.strftime(WIRE_DATE_FMT),
        "tdlvDate": end.strftime(WIRE_DATE_FMT),
        "submitForm": "",
    }


def _retry_after_seconds(response: httpx.Response) -> float | None:
    try:
        return max(0.0, float(response.headers["retry-after"]))
    except (KeyError, TypeError, ValueError):
        return None


def fetch_page(
    form: dict[str, str], *, timeout: float = TIMEOUT_SECONDS
) -> bytes:
    """POST the form, retrying timeouts, transport errors, 5xx and 429.

    Other 4xx responses fail immediately: they are our fault, not the server's.
    A successful request is followed by ``DELAY_SECONDS`` of pacing, so
    consecutive outbound requests never run back to back.
    """
    delay = RETRY_BACKOFF
    reason = "no attempt was made"

    for attempt in range(1, RETRY_ATTEMPTS + 1):
        wait = delay
        try:
            response = httpx.post(
                BASE_URL,
                headers=HEADERS,
                data=form,
                timeout=timeout,
                follow_redirects=True,
            )
        except httpx.TimeoutException:
            reason = f"timeout after {timeout:g}s"
        except httpx.TransportError as exc:
            reason = f"transport error: {exc}"
        else:
            if response.status_code < 400:
                content: bytes = response.content
                if DELAY_SECONDS:
                    time.sleep(DELAY_SECONDS)
                return content
            if response.status_code != 429 and response.status_code < 500:
                raise IngestError(f"HTTP {response.status_code}")
            reason = f"HTTP {response.status_code}"
            retry_after = _retry_after_seconds(response)
            if retry_after is not None:
                wait = max(wait, retry_after)

        if attempt < RETRY_ATTEMPTS:
            logger.warning(
                f"attempt {attempt}/{RETRY_ATTEMPTS} failed ({reason}); "
                f"retrying in {wait:g}s"
            )
            time.sleep(wait)
            delay *= RETRY_BACKOFF

    raise IngestError(f"giving up after {RETRY_ATTEMPTS} attempts: {reason}")
