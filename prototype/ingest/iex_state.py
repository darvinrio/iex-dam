"""Pull IEX state-wise DSM data HTML pages into the bronze layer.

The raw HTML response is stored verbatim; parsing happens elsewhere.

Usage:
    uv run ingest/iex_state.py                               # default months, all states
    uv run ingest/iex_state.py 10-26                         # specific months, all states
    uv run ingest/iex_state.py 08-26 09-26 10-26 --refresh   # re-fetch existing files
"""

from __future__ import annotations

import calendar
import re
import sys
import time
from datetime import date, datetime
from pathlib import Path

import httpx
from loguru import logger

# Allow ``uv run ingest/iex_state.py`` to import the sibling ``common`` module.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import BRONZE_DIR

SOURCE = "iex_state"
BASE_URL = "https://iexrtmprice.com/DSM_Data/"
HEADERS = {
    "accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8"
    )
}
DEFAULT_SEGMENT = "1"
SEGMENT_NAMES = {"1": "DAM", "2": "GDAM", "3": "RTM"}
DELAY_SECONDS = 1.0
DEFAULT_MONTHS = ["08-26", "09-26", "10-26"]

# State options from the ``area_code[]`` select on https://iexrtmprice.com/DSM_Data/.
# Keys are the form values; values are the labels shown on the page.
STATES: dict[str, str] = {
    "N1_J&K": "J&K",
    "N1_Himachal Pradesh": "Himachal Pradesh",
    "N1_Chandigarh": "Chandigarh",
    "N1_Haryana": "Haryana",
    "N2_Uttar Pradesh": "UP",
    "N2_Uttarakhand": "Uttarakhand",
    "N2_Rajasthan": "Rajasthan",
    "N2_Delhi": "Delhi",
    "N3_Punjab": "Punjab",
    "E1_West Bengal": "West Bengal",
    "E1_Sikkim": "Sikkim",
    "E1_Bihar": "Bihar",
    "E1_Jharkhand": "Jharkhand",
    "E2_Odisha": "Odisha",
    "W1_MP": "MP",
    "W2_Maharashtra": "Maharashtra",
    "W2_Gujarat": "Gujarat",
    "W2_Daman and Diu": "Daman and Diu",
    "W2_Dadar and Nagar Haveli": "Dadar and Nagar Haveli",
    "W2_Goa (West)": "Goa (West)",
    "W3_Chhattisgarh": "Chhattisgarh",
    "S1_AP": "AP",
    "S1_Telangana": "Telangana",
    "S1_Karnataka": "Karnataka",
    "S1_Goa (South)": "Goa (South)",
    "S2_Tamil Nadu": "Tamil Nadu",
    "S2_Puducherry": "Puducherry",
    "A1_Tripura": "Tripura",
    "A1_Meghalaya": "Meghalaya",
    "A1_Manipur": "Manipur",
    "A1_Mizoram": "Mizoram",
    "A1_Nagaland": "Nagaland",
    "A2_Assam": "Assam",
    "A2_Arunachal Pradesh": "Arunachal Pradesh",
    "S3_Kerala": "Kerala",
}
DEFAULT_STATES = list(STATES)


def month_dates(mm_yy: str) -> tuple[date, date]:
    """Turn "10-26" into (date(2026, 10, 1), date(2026, 10, 31))."""
    try:
        start = datetime.strptime(mm_yy, "%m-%y").date()
    except ValueError as exc:
        raise ValueError(
            f"invalid month {mm_yy!r}, expected 'MM-YY' (e.g. '10-26')"
        ) from exc

    last_day = calendar.monthrange(start.year, start.month)[1]
    return start, start.replace(day=last_day)


def state_slug(state: str) -> str:
    """Make a state value safe for a file name."""
    return re.sub(r"[^A-Za-z0-9]+", "_", state).strip("_")


def bronze_path(
    state: str,
    month: str,
    segment: str = DEFAULT_SEGMENT,
) -> Path:
    """Bronze file name derived from the state, month, and segment."""
    start, end = month_dates(month)
    segment_name = SEGMENT_NAMES.get(segment, segment)
    name = f"{segment_name}_{state_slug(state)}_{start:%d-%m-%Y}_{end:%d-%m-%Y}.html"
    return BRONZE_DIR / SOURCE / f"{start:%Y-%m}" / name


def build_form_data(
    state: str,
    month: str,
    segment: str = DEFAULT_SEGMENT,
) -> dict[str, str]:
    start, end = month_dates(month)
    return {
        "segment": segment,
        "area_code[]": state,
        "dlvDate": start.isoformat(),
        "tdlvDate": end.isoformat(),
        "submitForm": "",
    }


def fetch_html(data: dict[str, str], timeout: float = 60.0) -> bytes:
    response = httpx.post(
        BASE_URL,
        headers=HEADERS,
        data=data,
        timeout=timeout,
        follow_redirects=True,
    )
    response.raise_for_status()
    return response.content


def validate_html(content: bytes, state: str, month: str) -> None:
    """Reject WAF/error pages that do not contain the data table."""
    text = content.decode("utf-8", errors="replace")
    if 'id="example"' not in text:
        raise ValueError(
            f"{month} {state}: response is missing the data table "
            f"({len(content):,} bytes)"
        )


def pull_state_month(
    state: str,
    month: str,
    segment: str = DEFAULT_SEGMENT,
    refresh: bool = False,
) -> tuple[Path, bool]:
    """Pull one state for one month. Returns (path, was_cached)."""
    path = bronze_path(state, month, segment)

    if path.exists() and not refresh:
        logger.info(f"{month} {state}: cached {path.name}")
        return path, True

    data = build_form_data(state, month, segment)
    logger.info(f"{month} {state}: fetching {data['dlvDate']} -> {data['tdlvDate']}")

    content = fetch_html(data)
    validate_html(content, state, month)

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_bytes(content)
    tmp_path.replace(path)

    logger.info(f"{month} {state}: wrote {path.name} ({path.stat().st_size:,} bytes)")
    return path, False


def pull_states_months(
    states: list[str] | None = None,
    months: list[str] | None = None,
    segment: str = DEFAULT_SEGMENT,
    refresh: bool = False,
) -> list[Path]:
    """Pull every state for every month. Defaults to all states and default months."""
    states = list(states) if states is not None else list(DEFAULT_STATES)
    months = list(months) if months is not None else list(DEFAULT_MONTHS)

    unknown = [state for state in states if state not in STATES]
    if unknown:
        logger.warning(f"unknown states: {unknown}")

    paths: list[Path] = []
    total = len(states) * len(months)
    index = 0

    for month in months:
        for state in states:
            index += 1
            logger.info(f"[{index}/{total}] {month} {state}")

            path, cache_read = pull_state_month(
                state=state, month=month, segment=segment, refresh=refresh
            )

            if not cache_read and DELAY_SECONDS:
                time.sleep(DELAY_SECONDS)

            paths.append(path)

    return paths


def main() -> None:

    months = DEFAULT_MONTHS
    paths = pull_states_months(months=months, refresh=False)

    print(f"{len(paths)} files")
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
