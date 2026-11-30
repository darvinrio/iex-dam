"""DSM page -> table rows. Structural checks only, no value validation.

"Which bytes are the payload" is defined by
:func:`ingest.iex_state.hashing.table_region`: everything from
``<table id="example"`` to ``</table>``. Within that table this module reads
``tbody tr`` and keeps every ``<td>`` as text; interpreting the cells is dbt's
job, not the parser's.

The served HTML never closes ``</tr>``, so rows must be split by a real HTML
parser (``selectolax``) rather than by tag text.
"""

from __future__ import annotations

from selectolax.lexbor import LexborHTMLParser

from parse.iex_state.constants import COLUMNS
from parse.iex_state.models import ParseError


def extract_rows(data: bytes, label: str) -> list[list[str]]:
    """Return the payload table's data rows as lists of five cell strings.

    A ``tr`` with no ``<td>`` is a blank/template node and is skipped; any
    remaining row whose cell count differs from :data:`parse.iex_state.constants.COLUMNS`
    is a structural failure for the whole file. Raises ``ParseError`` (with
    ``label`` — ``"<month> <state>"`` — in the message) when the table is absent
    or a data row is malformed.
    """
    tree = LexborHTMLParser(data.decode("utf-8", errors="replace"))
    if not tree.css("table#example"):
        raise ParseError(f"{label}: payload has no table#example")

    rows: list[list[str]] = []
    for index, tr in enumerate(tree.css("table#example tbody tr"), start=1):
        cells = [td.text(strip=True) for td in tr.css("td")]
        if not cells:
            continue
        if len(cells) != len(COLUMNS):
            raise ParseError(
                f"{label}: schema deviation: row {index} has {len(cells)} cells, "
                f"expected {len(COLUMNS)}"
            )
        rows.append(cells)
    return rows
