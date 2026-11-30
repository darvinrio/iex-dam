"""RSC payload -> records. Structural checks only, no value validation.

The payload row (``2:``) is defined by ``ingest.iex.hashing.payload_row``, so
"which bytes are the payload" has exactly one definition in the repo. This
module walks that JSON looking for the ``reportData`` dict and returns its
records untouched; interpreting values is dbt's job, not the parser's.
"""

from __future__ import annotations

import json
from datetime import date

from ingest.iex.hashing import payload_row
from parse.iex.constants import COLUMNS
from parse.iex.models import ParseError


def _find_report_data(node: object) -> dict | None:
    """Depth-first walk for the first dict with a ``reportData.records`` child."""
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


def _check_schema(records: list[dict], day: date) -> None:
    """Every record must carry exactly the declared payload keys."""
    expected = set(COLUMNS)
    for index, record in enumerate(records):
        keys = set(record)
        missing = sorted(expected - keys)
        unexpected = sorted(keys - expected)
        if not missing and not unexpected:
            continue
        details = []
        if missing:
            details.append(f"missing {missing}")
        if unexpected:
            details.append(f"unexpected {unexpected}")
        raise ParseError(
            f"{day.isoformat()}: schema deviation in record {index}: "
            + ", ".join(details)
        )


def extract_records(data: bytes, day: date) -> list[dict]:
    """Decode the RSC payload row and return its records verbatim.

    Raises ``ParseError`` (with the date in the message) when the row is absent,
    not JSON, has no ``reportData.records`` list of objects, or when any record
    deviates from :data:`parse.iex.constants.COLUMNS`.
    """
    label = day.isoformat()

    try:
        row = payload_row(data)
    except ValueError as exc:
        raise ParseError(f"{label}: {exc}") from exc

    try:
        payload = json.loads(row)
    except json.JSONDecodeError as exc:
        raise ParseError(f"{label}: payload row is not valid JSON ({exc})") from exc

    report = _find_report_data(payload)
    if report is None:
        raise ParseError(f"{label}: reportData not found in payload")

    records = report["records"]
    if not isinstance(records, list) or not all(
        isinstance(record, dict) for record in records
    ):
        raise ParseError(f"{label}: reportData.records is not a list of objects")

    _check_schema(records, day)
    return records
