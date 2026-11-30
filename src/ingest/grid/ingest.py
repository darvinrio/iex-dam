"""Fetch and store every revision of one delivery date of the NLDC PSP report.

The pieces live next door: ``catalogue`` (which entries exist for a date),
``fetch`` (transport), ``store`` (bronze layout, manifest) and ``models``
(shared types). This module wires them together for a single day.

Ingest is a dumb tool: it stores the workbook bytes verbatim and makes no claim
about their content. Whether the day is complete or readable is the parser's
question, not ours.

A date can carry more than one catalogue entry — the publisher revises a report
under a new filename — so a stored date is a *list* of results, oldest publish
first. An unpublished date is reported by the caller's summary, not logged here.
"""

from __future__ import annotations

from datetime import date

from ingest.grid.catalogue import entries_for
from ingest.grid.fetch import fetch_workbook
from ingest.grid.models import DayOutcome, DayResult, Unpublished
from ingest.grid.store import store_payload


def ingest_day(day: date) -> DayOutcome:
    """Fetch and store every listed revision of one delivery date.

    A date the catalogue does not list is ``unpublished``: no file, no manifest
    row, no exception. Raises ``IngestError`` when a request fails (after that
    entry, the day is abandoned) and ``CatalogueError`` when the catalogue
    cannot be read.
    """
    entries = entries_for(day)
    if not entries:
        return Unpublished(delivery_date=day)

    results: list[DayResult] = []
    for entry in entries:
        raw = fetch_workbook(entry.FilePath)
        results.append(store_payload(day, raw, entry=entry))
    return results
