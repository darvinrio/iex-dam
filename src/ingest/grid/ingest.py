"""Fetch and version one delivery date of the GRID-INDIA NLDC PSP report.

The pieces live next door: ``catalogue`` (which entry to take), ``fetch``
(transport), ``store`` (bronze layout, archiving, manifest) and ``models``
(shared types). This module wires them together for a single day.

Ingest is a dumb tool: it stores the workbook bytes verbatim and makes no claim
about their content. Whether the day is complete or readable is the parser's
question, not ours.

Run one date by hand::

    uv run --directory src python -m ingest.grid.ingest 2026-10-15
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime

from loguru import logger

from ingest.grid.catalogue import latest_entry
from ingest.grid.constants import CLI_DATE_FMT
from ingest.grid.fetch import fetch_workbook
from ingest.grid.models import (
    CatalogueError,
    DayOutcome,
    IngestError,
    Unpublished,
)
from ingest.grid.store import store_payload


def ingest_day(day: date) -> DayOutcome:
    """Fetch and store one delivery date, whatever the workbook contains.

    A date the catalogue does not list is ``unpublished``: no file, no manifest
    row, no exception. Raises ``IngestError`` only when the request itself
    fails, and ``CatalogueError`` when the catalogue cannot be read.
    """
    entry = latest_entry(day)
    if entry is None:
        logger.info(f"{day.isoformat()}: unpublished")
        return Unpublished(delivery_date=day)

    raw = fetch_workbook(entry.FilePath)
    return store_payload(day, raw, entry=entry)


def _main(argv: list[str] | None = None) -> int:
    """Temporary single-date entrypoint for manual verification (Task 1 only)."""
    parser = argparse.ArgumentParser(
        prog="python -m ingest.grid.ingest",
        description="Fetch and store one delivery date of the NLDC PSP report.",
    )
    parser.add_argument("date", metavar="DATE", help="delivery date, YYYY-MM-DD")
    args = parser.parse_args(argv)

    try:
        day = datetime.strptime(args.date, CLI_DATE_FMT).date()
    except ValueError:
        parser.error(f"invalid date {args.date!r}, expected YYYY-MM-DD")

    logger.remove()
    logger.add(sys.stderr, level="INFO")

    try:
        result = ingest_day(day)
    except (IngestError, CatalogueError) as exc:
        logger.error(f"{day.isoformat()}: failed — {exc}")
        return 1

    if isinstance(result, Unpublished):
        print("unpublished")
        return 0

    print(result.path)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
