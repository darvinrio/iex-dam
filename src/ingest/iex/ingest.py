"""Fetch and version one delivery day of IEX Day-Ahead Market data.

One request per delivery date keeps the ``date -> file`` mapping 1:1, which is
what gap detection and repair are built on.

Ingest is a dumb tool: it stores the response bytes verbatim and makes no claim
about their content. Whether the day is published, complete or usable is the
downstream orchestrator's call.

The pieces live next door: ``fetch`` (transport), ``hashing`` (content hash),
``store`` (bronze layout, archiving, manifest) and ``models`` (shared types).
This module wires them together for a single day.
"""

from __future__ import annotations

import argparse
import time
from datetime import date, datetime

from loguru import logger

from ingest.iex.constants import CLI_DATE_FMT, DELAY_SECONDS
from ingest.iex.fetch import build_snapshot_url, fetch_payload
from ingest.iex.models import DayResult, IngestError
from ingest.iex.store import store_payload


def parse_cli_date(value: str) -> date:
    """Parse a ``YYYY-MM-DD`` CLI date, raising ``ValueError`` on anything else."""
    return datetime.strptime(value, CLI_DATE_FMT).date()


def ingest_day(day: date) -> DayResult:
    """Fetch and store one delivery date, whatever the response contains.

    Raises ``IngestError`` only when the request itself fails; a ``200`` with an
    empty or unexpected body is written as-is, with its revision history.
    """
    url = build_snapshot_url(day)
    logger.info(f"{day.isoformat()}: fetching {url}")

    raw = fetch_payload(url)
    time.sleep(DELAY_SECONDS)

    return store_payload(day, raw, url=url)


# --------------------------------------------------------------------------- #
# Temporary entrypoint (Task 1 verification; replaced by the CLI in Task 3)
# --------------------------------------------------------------------------- #


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m ingest.iex.ingest",
        description="Fetch one delivery date of the IEX day-ahead market snapshot.",
    )
    parser.add_argument("date", metavar="YYYY-MM-DD", help="delivery date to fetch")
    args = parser.parse_args(argv)

    try:
        day = parse_cli_date(args.date)
    except ValueError:
        parser.error(f"invalid date {args.date!r}, expected YYYY-MM-DD")

    try:
        result = ingest_day(day)
    except IngestError as exc:
        logger.error(f"{day.isoformat()}: failed — {exc}")
        return 1

    print(result.path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
