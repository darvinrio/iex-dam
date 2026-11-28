"""Decoding, validation and content hashing of RSC payloads.

The endpoint answers ``200`` with an *empty* record list for delivery dates it
has not published yet, so every payload is validated before anything is written
and "the file exists" is never treated as proof that the day is good.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime
from typing import Any

from ingest.iex.constants import INTERVALS_PER_DAY, URL_DATE_FMT
from ingest.iex.models import IngestError

# The RSC shell stamps each response with the server's render time. It is not
# market data and it changes on every request, so hashing raw bytes would make an
# identical day look revised forever.
_RENDER_CLOCK = re.compile(
    rb'"now":"\$D\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z"'
)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def content_hash(data: bytes) -> str:
    """SHA-256 of the payload with the volatile render clock blanked out."""
    return sha256_hex(_RENDER_CLOCK.sub(b'"now":"$D0"', data))


def _find_report_data(node: Any) -> dict[str, Any] | None:
    """Depth-first search for the ``reportData`` table inside the RSC payload."""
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


def _record_date(record: dict[str, Any]) -> date | None:
    raw = record.get("date")
    if not isinstance(raw, str):
        return None
    try:
        return datetime.strptime(raw, URL_DATE_FMT).date()
    except ValueError:
        return None


def decode_payload(raw: bytes) -> Any:
    """Return the JSON carried on the RSC ``2:`` line."""
    text = raw.decode("utf-8", errors="replace")
    payload_line = next(
        (line for line in text.splitlines() if line.startswith("2:")), None
    )
    if payload_line is None:
        raise IngestError("response has no line starting with '2:'")

    try:
        return json.loads(payload_line[2:])
    except json.JSONDecodeError as exc:
        raise IngestError(
            f"line '2:' is not valid JSON ({exc.msg} at column {exc.colno})"
        ) from exc


def validate_payload(raw: bytes, day: date) -> list[dict[str, Any]]:
    """Check the payload is a complete day of this feed before anything is written."""
    report = _find_report_data(decode_payload(raw))
    if report is None:
        raise IngestError("payload has no reportData.records")

    records = report["records"]
    if not isinstance(records, list):
        raise IngestError("payload reportData.records is not a list")
    if not records:
        raise IngestError(
            f"no records for {day.isoformat()} (delivery date not published yet?)"
        )
    if len(records) != INTERVALS_PER_DAY:
        raise IngestError(f"expected {INTERVALS_PER_DAY} records, got {len(records)}")

    bad = sorted(
        {str(record.get("date")) for record in records if _record_date(record) != day}
    )
    if bad:
        raise IngestError(
            f"records carry date(s) {', '.join(bad)}, "
            f"expected {day.strftime(URL_DATE_FMT)}"
        )

    return records
