"""Parse IEX Day Ahead Market bronze RSC payloads into the silver layer.

Parsing is local-first: bronze files are read from disk. Missing months are
pulled automatically, and ``--refresh`` re-fetches before parsing.

Usage:
    uv run parsing/iex.py                               # parse local bronze
    uv run parsing/iex.py 08-26 09-26 10-26             # specific months
    uv run parsing/iex.py 08-26 09-26 10-26 --refresh   # re-fetch, then parse
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import polars as pl
from loguru import logger

# Allow ``uv run parsing/iex.py`` to import the sibling packages.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import SILVER_DIR
from ingest.iex import (
    DEFAULT_DP,
    DEFAULT_INTERVAL,
    SOURCE,
    pull_months,
)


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


def parse_file(path: Path) -> list[dict]:
    return extract_records(path.read_text(encoding="utf-8"))


def parse_months(
    months: list[str],
    interval: str = DEFAULT_INTERVAL,
    dp: str = DEFAULT_DP,
    refresh: bool = False,
) -> pl.DataFrame:
    paths = pull_months(months, interval, dp, refresh)
    frames: list[pl.DataFrame] = []

    for month, path in zip(months, paths):
        records = parse_file(path)
        if not records:
            logger.warning(f"no records in {path.name}, skipping")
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


def silver_path(interval: str = DEFAULT_INTERVAL) -> Path:
    return SILVER_DIR / SOURCE / f"day_ahead_market_{interval}.csv"


def write_silver(frame: pl.DataFrame, interval: str = DEFAULT_INTERVAL) -> Path:
    path = silver_path(interval)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.write_csv(path)
    return path


def main() -> None:
    months = ["08-26", "09-26", "10-26"]
    frame = parse_months(months)
    output = write_silver(frame)

    logger.info(f"wrote {frame.height} rows to {output}")
    print(frame.group_by("month").len().sort("month"))
    print(frame.head(5))


if __name__ == "__main__":
    main()
