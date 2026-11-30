"""``MOP_E`` Section A -> six regional payload rows. Structural checks only.

The block is anchored on the exact ``A.`` title, then on the region header row
that follows it, and it ends at the exact ``B. Frequency Profile (%)`` title.
The ``A.`` title moves between rows 3 and 4 (some files carry one extra blank row
above it), so neither a row number nor the prototype's ``slice(3, 8)`` window is
usable; and a renamed or reordered section must fail the date rather than
silently truncate or over-run the metrics.

The block must be exactly nine rows: eight metrics plus ``Time of Maximum Demand
Met``, which carries clock values and is dropped by position. Anything else means
a metric row was inserted or removed, which would shift the positional metric
names.

Every metric cell is returned verbatim as text; interpreting it is dbt's job.
``-`` (unreported) stays a string and is never nulled here.
"""

from __future__ import annotations

import struct
from datetime import date

import xlrd
from xlrd.biffh import XLRDError

from parse.grid.zonal.constants import (
    BLOCK_ROWS,
    METRICS,
    REGION_INDICES,
    REGIONS,
    SECTION_A,
    SECTION_B,
    SHEET_NAME,
)
from parse.grid.zonal.models import ParseError

# The widest column this parser reads is ``REGION_INDICES[-1]`` (column 7), so a
# metric block needs eight cells per row.
_REQUIRED_CELLS = max(REGION_INDICES) + 1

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
    """Every row as ``str()`` of its cells; numeric cells arrive as ``64789.0``."""
    return [
        [str(value).strip() for value in sheet.row_values(index)]
        for index in range(sheet.nrows)
    ]


def _collapse(text: str) -> str:
    """Whitespace-collapsed title, so stray spaces or a newline do not matter."""
    return " ".join(text.split())


def _section_a(rows: list[list[str]], label: str) -> int:
    """The row holding the exact ``A.`` title."""
    expected = _collapse(SECTION_A)
    for index, cells in enumerate(rows):
        if cells and _collapse(cells[0]) == expected:
            return index
    raise ParseError(f"{label}: {SHEET_NAME} has no {SECTION_A!r} title")


def _region_header(rows: list[list[str]], title: int, label: str) -> list[str]:
    """The six published region labels, validated against :data:`REGIONS`.

    They always sit in the row immediately after the ``A.`` title, indices 2..7,
    with column 8 empty. A renamed, reordered or extra column fails the date
    loudly instead of writing a row under the wrong name.
    """
    if title + 1 >= len(rows):
        raise ParseError(f"{label}: no region header after the Section A title")

    labels = rows[title + 1][2:8]
    if tuple(labels) != REGIONS:
        raise ParseError(
            f"{label}: unexpected region header {labels!r}, expected {list(REGIONS)!r}"
        )
    return labels


def _section_b(rows: list[list[str]], header: int, label: str) -> int:
    """The ``B. Frequency Profile (%)`` row that ends Section A.

    Located by the ``B.`` prefix, then required to carry exactly the expected
    title: a renamed section fails this date rather than letting the block grow
    into the frequency profile.
    """
    expected = _collapse(SECTION_B)
    for index in range(header + 1, len(rows)):
        cells = rows[index]
        if not cells or not cells[0].startswith("B."):
            continue
        if _collapse(cells[0]) != expected:
            raise ParseError(
                f"{label}: unexpected section header after Section A: "
                f"{cells[0]!r}, expected {SECTION_B!r}"
            )
        return index
    raise ParseError(f"{label}: no {SECTION_B!r} header after Section A")


def _labels(block: list[list[str]]) -> str:
    """First-column labels of a block, for a "wrong height" error message."""
    return " | ".join(_collapse(cells[0])[:40] if cells else "" for cells in block)


def extract_rows(data: bytes, day: date) -> list[list[str]]:
    """Return Section A's regional rows as nine-cell payload rows.

    Each row is ``[region, demand_met_mw, peak_shortage_mw, energy_met_mu,
    hydro_gen_mu, wind_gen_mu, solar_gen_mu, energy_shortage_mu,
    max_demand_met_mw]`` verbatim (column order of
    :data:`parse.grid.zonal.constants.COLUMNS`), in publication order
    ``NR, WR, SR, ER, NER, TOTAL``. A block with zero rows is an empty Section A,
    not a failure.

    Raises ``ParseError`` (with ``day`` in the message) when the workbook cannot
    be opened, has no ``MOP_E`` sheet, no exact ``A.`` title, a region header that
    is not the six published labels, no exact ``B.`` title after Section A, a
    block that is not exactly nine rows, or a metric row narrower than eight cells.
    """
    label = day.isoformat()
    sheet = _sheet(_open(data, label), label)

    if sheet.ncols < _REQUIRED_CELLS:
        raise ParseError(
            f"{label}: schema deviation: {SHEET_NAME} has {sheet.ncols} columns, "
            f"expected at least {_REQUIRED_CELLS}"
        )

    rows = _cells(sheet)
    title = _section_a(rows, label)
    regions = _region_header(rows, title, label)
    end = _section_b(rows, title + 1, label)

    block = [cells for cells in rows[title + 2 : end] if any(cells)]
    if not block:
        return []
    if len(block) != BLOCK_ROWS:
        raise ParseError(
            f"{label}: schema deviation: Section A has {len(block)} rows, "
            f"expected {BLOCK_ROWS} [{_labels(block)}]"
        )

    metrics = block[: len(METRICS)]
    for cells in metrics:
        if len(cells) < _REQUIRED_CELLS:
            raise ParseError(
                f"{label}: schema deviation: a Section A metric row has "
                f"{len(cells)} cells, expected at least {_REQUIRED_CELLS}"
            )

    # Transposed: one payload row per published region column, each carrying the
    # eight metric cells of that column in :data:`METRICS` order.
    return [
        [region, *(cells[column] for cells in metrics)]
        for region, column in zip(regions, REGION_INDICES, strict=True)
    ]
