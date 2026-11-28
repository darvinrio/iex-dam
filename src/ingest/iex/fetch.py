"""Request construction and transport for the snapshot endpoint."""

from __future__ import annotations

import time
from datetime import date
from urllib.parse import urlencode

import httpx
from loguru import logger

import config
from ingest.iex.constants import (
    BASE_URL,
    DP,
    HEADERS,
    INTERVAL,
    RETRY_ATTEMPTS,
    RETRY_BACKOFF,
    URL_DATE_FMT,
)
from ingest.iex.models import IngestError


def build_snapshot_url(day: date) -> str:
    """Snapshot URL for a single delivery date (the API wants ``dd-mm-yyyy``)."""
    query = urlencode(
        {
            "interval": INTERVAL,
            "dp": DP,
            "fromDate": day.strftime(URL_DATE_FMT),
            "toDate": day.strftime(URL_DATE_FMT),
        }
    )
    return f"{BASE_URL}?{query}"


def _retry_after_seconds(response: httpx.Response) -> float | None:
    try:
        return max(0.0, float(response.headers["retry-after"]))
    except (KeyError, TypeError, ValueError):
        return None


def fetch_payload(url: str, *, timeout: float = config.IEX_TIMEOUT_SECONDS) -> bytes:
    """GET the snapshot, retrying timeouts, transport errors, 5xx and 429.

    Other 4xx responses fail immediately: they are our fault, not the server's.
    """
    delay = RETRY_BACKOFF
    reason = "no attempt was made"

    for attempt in range(1, RETRY_ATTEMPTS + 1):
        wait = delay
        try:
            response = httpx.get(
                url, headers=HEADERS, timeout=timeout, follow_redirects=True
            )
        except httpx.TimeoutException:
            reason = f"timeout after {timeout:g}s"
        except httpx.TransportError as exc:
            reason = f"transport error: {exc}"
        else:
            if response.status_code < 400:
                return response.content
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
