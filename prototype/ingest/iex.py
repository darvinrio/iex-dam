"""Pull IEX Day Ahead Market snapshot data from the website's RSC endpoint.

Usage:
    uv run ingest/iex.py
"""

from __future__ import annotations

import calendar
import json
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

import httpx
import polars as pl
from loguru import logger

BASE_URL = "https://www.iexindia.com/market-data/day-ahead-market/market-snapshot"
HEADERS = {"rsc": "1"}
DEFAULT_INTERVAL = "ONE_FOURTH_HOUR"
DELAY_SECONDS = 1.0


def month_bounds(mm_yy: str) -> tuple[str, str]:
    """Turn "10-26" into ("01-10-2026", "31-10-2026")."""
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


def build_snapshot_url(
    interval: str,
    from_date: str,
    to_date: str,
    dp: str = "SELECT_RANGE",
) -> str:
    query = urlencode(
        {"interval": interval, "dp": dp, "toDate": to_date, "fromDate": from_date}
    )
    return f"{BASE_URL}?{query}"


def fetch_rsc(url: str, timeout: float = 60.0) -> str:
    response = httpx.get(url, headers=HEADERS, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    return response.text


def _find_report_data(node: object) -> dict | None:
    if isinstance(node, dict):
        report = node.get("reportData")
        if isinstance(report, dict) and "records" in report:
            return report
        for value in node.values():
            found = _find_report_data(value)
            if found is not None:
                return found
    elif isinstance(node, list):
        for value in node:
            found = _find_report_data(value)
            if found is not None:
                return found
    return None


def extract_records(rsc_text: str) -> list[dict]:
    """The RSC response is line-oriented; the JSON we need is on the line starting with "2:"."""
    payload_line = next(
        (line for line in rsc_text.splitlines() if line.startswith("2:")), None
    )
    if payload_line is None:
        raise ValueError("RSC payload line starting with '2:' not found")
    try:
        payload = json.loads(payload_line[2:])
    except json.JSONDecodeError as exc:
        raise ValueError("RSC payload line '2:' is not valid JSON") from exc

    report = _find_report_data(payload)
    if report is None:
        raise ValueError("reportData not found in RSC payload")
    return report["records"]


def fetch_months(
    months: list[str],
    interval: str = DEFAULT_INTERVAL,
    delay: float = DELAY_SECONDS,
) -> pl.DataFrame:
    frames: list[pl.DataFrame] = []

    for index, month in enumerate(months):
        if index and delay:
            time.sleep(delay)

        from_date, to_date = month_bounds(month)
        url = build_snapshot_url(interval, from_date, to_date)
        logger.info(f"fetching {month}: {from_date} -> {to_date}")
        records = extract_records(fetch_rsc(url))

        if not records:
            logger.warning(
                f"no records for {month} ({from_date} -> {to_date}), skipping"
            )
            continue

        frame = pl.DataFrame(records, infer_schema_length=None)
        frame = frame.with_columns(
            pl.lit(interval).alias("interval"),
            pl.lit(month).alias("month"),
        )
        frames.append(frame)
        logger.info(f"{month}: {frame.height} records")

    if not frames:
        raise RuntimeError(f"no records returned for {months}")

    return pl.concat(frames, how="diagonal_relaxed")


def main() -> None:
    frame = fetch_months(MONTHS)
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    frame.write_csv(OUTPUT_CSV)

    logger.info(f"wrote {frame.height} rows to {OUTPUT_CSV}")
    print(frame.group_by("month").len().sort("month"))
    print(frame.head(5))


MONTHS = ["08-26", "09-26", "10-26"]
OUTPUT_CSV = (
    Path(__file__).resolve().parents[2] / "data" / "iex" / "day_ahead_market.csv"
)


if __name__ == "__main__":
    main()
