"""Transport for the GRID-INDIA catalogue and CDN.

No interpretation happens here: one POST returns a financial year of entries,
one GET returns workbook bytes. Both share the retry policy, and both pace
themselves so consecutive outbound requests are at least ``DELAY_SECONDS``
apart.
"""

from __future__ import annotations

import time
from typing import Any

import httpx
from loguru import logger

from ingest.grid.constants import (
    API_URL,
    CDN_URL,
    DELAY_SECONDS,
    FILE_TYPE,
    HEADERS,
    RETRY_ATTEMPTS,
    RETRY_BACKOFF,
    SOURCE_CODE,
    TIMEOUT_SECONDS,
)
from ingest.grid.models import CatalogueError, IngestError

# ``_month`` "00" asks for the whole financial year, so the catalogue is one
# request per FY rather than one per date.
WHOLE_YEAR = "00"


def _retry_after_seconds(response: httpx.Response) -> float | None:
    try:
        return max(0.0, float(response.headers["retry-after"]))
    except (KeyError, TypeError, ValueError):
        return None


def _pace() -> None:
    """Keep successive outbound requests apart, whatever they are for."""
    if DELAY_SECONDS:
        time.sleep(DELAY_SECONDS)


def _send(
    method: str,
    url: str,
    *,
    error: type[Exception],
    timeout: float,
    **kwargs: Any,
) -> bytes:
    """One request, retrying timeouts, transport errors, 5xx and 429.

    Other 4xx responses fail immediately: they are our fault, not the server's.
    ``error`` is the exception the caller's layer wants to see.
    """
    delay = RETRY_BACKOFF
    reason = "no attempt was made"

    for attempt in range(1, RETRY_ATTEMPTS + 1):
        wait = delay
        try:
            response = httpx.request(
                method, url, timeout=timeout, follow_redirects=True, **kwargs
            )
        except httpx.TimeoutException:
            reason = f"timeout after {timeout:g}s"
        except httpx.TransportError as exc:
            reason = f"transport error: {exc}"
        else:
            if response.status_code < 400:
                content: bytes = response.content
                _pace()
                return content
            if response.status_code != 429 and response.status_code < 500:
                raise error(f"HTTP {response.status_code}")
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

    raise error(f"giving up after {RETRY_ATTEMPTS} attempts: {reason}")


def fetch_catalogue(fy_label: str, *, timeout: float = TIMEOUT_SECONDS) -> bytes:
    """Raw JSON body of one financial year's file catalogue."""
    logger.debug(f"catalogue: POST {API_URL} for {fy_label}")
    return _send(
        "POST",
        API_URL,
        headers=HEADERS,
        json={
            "_source": SOURCE_CODE,
            "_type": FILE_TYPE,
            "_fileDate": fy_label,
            "_month": WHOLE_YEAR,
        },
        timeout=timeout,
        error=CatalogueError,
    )


def fetch_workbook(remote_path: str, *, timeout: float = TIMEOUT_SECONDS) -> bytes:
    """Workbook bytes for one catalogue entry, verbatim."""
    url = CDN_URL + remote_path.lstrip("/")
    logger.debug(f"workbook: GET {url}")
    return _send("GET", url, timeout=timeout, error=IngestError)
