"""``MOP_E`` Section C -> payload rows. Structural checks only, no value validation.

The block is anchored on the ``Region | States`` header rather than on a row
number: the ``C. Power Supply Position in States`` title above it is absent on
some dates, the leading blank count moves, and there are 39 or 40 entity rows
depending on the date. It ends at the next ``^[A-Z]\\.`` section header
(``D. Transnational Exchanges``), which tolerates blank rows *inside* the block
(2026-09-29 has three).

Every entity's six metric cells are returned verbatim as text; interpreting them
is dbt's job. Region is not read from the workbook (the label sits mid-block and
xlrd reports no merged cells) but resolved from the constant map.
"""

from __future__ import annotations

import re
import struct
from datetime import date

import xlrd
from xlrd.biffh import XLRDError

from parse.grid.state.constants import (
    HEADER_LABELS,
    METRIC_INDICES,
    SECTION_RE,
    SHEET_NAME,
    STATE_REGION,
    normalize,
)
from parse.grid.state.models import ParseError

# The widest column this parser reads is ``METRIC_INDICES[-1]`` (column 8), so a
# row needs nine cells to be a Section C entity row.
_REQUIRED_CELLS = max(METRIC_INDICES) + 1

_SECTION = re.compile(SECTION_RE)

# xlrd surfaces different exceptions per corruption mode: ``XLRDError`` for a
# non-OLE2/HTML file, ``IndexError`` for a truncated sector table, ``TypeError``
# for zero bytes. All of them are a per-date failure, never a crashed range.
_OPEN_ERRORS = (XLRDError, IndexError, TypeError, struct.error, ValueError)


def _open(data: bytes, label: str) -> xlrd.Book:
    if not data:
        raise ParseError(f"{label}: unreadable workbook (empty file)")
    try:
        return xlrd.open_workbook_xls(file_contents=data)
    except _OPEN_ERRORS as exc:
        raise ParseError(f"{label}: unreadable workbook ({exc})") from exc


def _sheet(workbook: xlrd.Book, label: str) -> xlrd.sheet.Sheet:
    try:
        return workbook.sheet_by_name(SHEET_NAME)
    except XLRDError as exc:
        raise ParseError(f"{label}: no {SHEET_NAME} sheet") from exc


def _cells(sheet: xlrd.sheet.Sheet) -> list[list[str]]:
    """Every row as ``str()`` of its cells; numeric cells arrive as ``8476.0``."""
    return [
        [str(value).strip() for value in sheet.row_values(index)]
        for index in range(sheet.nrows)
    ]


def _header_row(rows: list[list[str]], label: str) -> int:
    for index, cells in enumerate(rows):
        if len(cells) > 1 and (
            cells[0] == HEADER_LABELS[0] and cells[1] == HEADER_LABELS[1]
        ):
            return index
    raise ParseError(
        f"{label}: {SHEET_NAME} has no {'/'.join(HEADER_LABELS)} header"
    )


def _section_start(rows: list[list[str]], header: int) -> int:
    """The ``A.``/``B.``/... row that ends Section C, or the end of the sheet."""
    for index in range(header + 1, len(rows)):
        if rows[index] and _SECTION.match(rows[index][0]):
            return index
    return len(rows)


def extract_rows(data: bytes, day: date) -> list[list[str]]:
    """Return Section C's entity rows as seven-cell payload rows.

    Each row is ``[state, max_demand_met_mw, max_demand_shortage_mw,
    energy_met_mu, drawal_schedule_mu, od_ud_mu, energy_shortage_mu]`` verbatim
    (column order of :data:`parse.grid.state.constants.COLUMNS`). Rows whose
    entity cell is blank are skipped; zero surviving rows is an empty block, not
    a failure.

    Raises ``ParseError`` (with ``day`` in the message) when the workbook cannot
    be opened, has no ``MOP_E`` sheet or ``Region | States`` header, a kept row
    is narrower than nine cells, or an entity name is absent from the region map.
    """
    label = day.isoformat()
    sheet = _sheet(_open(data, label), label)

    if sheet.ncols < _REQUIRED_CELLS:
        raise ParseError(
            f"{label}: schema deviation: {SHEET_NAME} has {sheet.ncols} columns, "
            f"expected at least {_REQUIRED_CELLS}"
        )

    rows = _cells(sheet)
    header = _header_row(rows, label)
    end = _section_start(rows, header + 1)

    payload: list[list[str]] = []
    unknown: list[str] = []
    for index, cells in enumerate(rows[header + 1 : end], start=header + 2):
        if len(cells) < 2 or not cells[1]:
            continue
        if len(cells) < _REQUIRED_CELLS:
            raise ParseError(
                f"{label}: schema deviation: row {index} has {len(cells)} cells, "
                f"expected at least {_REQUIRED_CELLS}"
            )
        if STATE_REGION.get(normalize(cells[1])) is None:
            if cells[1] not in unknown:
                unknown.append(cells[1])
            continue
        payload.append([cells[1], *(cells[column] for column in METRIC_INDICES)])

    if unknown:
        raise ParseError(f"{label}: unknown entity: " + ", ".join(sorted(unknown)))
    return payload
