"""Pull IEX Day Ahead Market snapshot RSC payloads into the bronze layer.

The raw response is stored verbatim; parsing happens in ``parsing/iex.py``.

Usage:
    uv run ingest/iex.py                               # default months
    uv run ingest/iex.py 08-26 09-26 10-26             # specific months
    uv run ingest/iex.py 08-26 09-26 10-26 --refresh   # re-fetch existing months
"""

from __future__ import annotations

import calendar
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

import httpx
from loguru import logger

# Allow ``uv run ingest/iex.py`` to import the sibling ``common`` module.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import BRONZE_DIR

SOURCE = "iex"
BASE_URL = "https://www.iexindia.com/market-data/day-ahead-market/market-snapshot"
HEADERS = {"rsc": "1"}
DEFAULT_INTERVAL = "ONE_FOURTH_HOUR"
DEFAULT_DP = "SELECT_RANGE"
DELAY_SECONDS = 1.0


def month_bounds(mm_yy: str) -> tuple[str, str]:
    """Turn "10-26" into ("01-10-2026", "31-10-2026").

    IEX expects dd-mm-yyyy strings in the query string.
    """
    try:
        start = datetime.strptime(mm_yy, "%m-%y")
    except ValueError as exc:
        raise ValueError(
            f"invalid month {mm_yy!r}, expected 'MM-YY' (e.g. '10-26')"
        ) from exc

    last_day = calendar.monthrange(start.year, start.month)[1]
    return (
        start.strftime("01-%m-%Y"),
        f"{last_day:02d}-{start.month:02d}-{start.year}",
    )


def bronze_path(
    interval: str,
    dp: str,
    from_date: str,
    to_date: str,
) -> Path:
    """Bronze file name derived from the snapshot URL params."""
    name = f"{interval}_{dp}_{from_date}_{to_date}.rsc"
    return BRONZE_DIR / SOURCE / name


def build_snapshot_url(
    interval: str,
    from_date: str,
    to_date: str,
    dp: str = DEFAULT_DP,
) -> str:
    query = urlencode(
        {"interval": interval, "dp": dp, "toDate": to_date, "fromDate": from_date}
    )
    return f"{BASE_URL}?{query}"


def fetch_rsc(url: str, timeout: float = 60.0) -> bytes:
    response = httpx.get(url, headers=HEADERS, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    return response.content


def pull_month(
    month: str,
    interval: str = DEFAULT_INTERVAL,
    dp: str = DEFAULT_DP,
    refresh: bool = False,
) -> tuple[Path, bool]:
    from_date, to_date = month_bounds(month)
    path = bronze_path(interval, dp, from_date, to_date)
    cache_read = False

    if path.exists() and not refresh:
        logger.info(f"{month}: cached {path.name}")
        cache_read = True

    url = build_snapshot_url(interval, from_date, to_date, dp)
    logger.info(f"{month}: fetching {from_date} -> {to_date}")

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_bytes(fetch_rsc(url))
    tmp_path.replace(path)

    logger.info(f"{month}: wrote {path.name} ({path.stat().st_size:,} bytes)")
    return path, cache_read


def pull_months(
    months: list[str],
    interval: str = DEFAULT_INTERVAL,
    dp: str = DEFAULT_DP,
    refresh: bool = False,
) -> list[Path]:
    paths: list[Path] = []

    for month in months:
        path, cache_read = pull_month(
            month=month, interval=interval, dp=dp, refresh=refresh
        )

        if not (cache_read) and DELAY_SECONDS:
            time.sleep(DELAY_SECONDS)

        paths.append(path)

    return paths


def main() -> None:
    months = ["08-26", "09-26", "10-26"]
    paths = pull_months(months)
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
