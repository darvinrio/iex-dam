"""Fetch and version one delivery date of the GRID-INDIA NLDC PSP report.

The pieces live next door: ``catalogue`` (which entry to take), ``fetch``
(transport), ``store`` (bronze layout, archiving, manifest) and ``models``
(shared types). This module wires them together for a single day.

Ingest is a dumb tool: it stores the workbook bytes verbatim and makes no claim
about their content. Whether the day is complete or readable is the parser's
question, not ours.

An unpublished date is reported by the caller's summary, not logged here, so a
run does not print it twice.
"""

from __future__ import annotations

from datetime import date

from ingest.grid.catalogue import latest_entry
from ingest.grid.fetch import fetch_workbook
from ingest.grid.models import DayOutcome, Unpublished
from ingest.grid.store import store_payload


def ingest_day(day: date) -> DayOutcome:
    """Fetch and store one delivery date, whatever the workbook contains.

    A date the catalogue does not list is ``unpublished``: no file, no manifest
    row, no exception. Raises ``IngestError`` only when the request itself
    fails, and ``CatalogueError`` when the catalogue cannot be read.
    """
    entry = latest_entry(day)
    if entry is None:
        return Unpublished(delivery_date=day)

    raw = fetch_workbook(entry.FilePath)
    return store_payload(day, raw, entry=entry)
