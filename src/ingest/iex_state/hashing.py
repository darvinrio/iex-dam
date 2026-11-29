"""Content hashing for DSM pages.

Ingest stores the response bytes verbatim; this file is the only place that
looks at them, and it does not interpret the table. The hash covers the
``<table id="example">…</table>`` region and nothing else.

Every response embeds a WAF fingerprint in ``<head>``
(``var __uzdbm_1 = "…";var __uzdbm_2 = "…";…``) that changes on every fetch.
Hashing the whole document would therefore report a revision on every re-fetch,
so the comparison is scoped to the table: the payload, not the shell.

The same function is the content check. A response without the marker, or
without a terminating ``</table>``, is a WAF interstitial or an error page and
raises ``IngestError`` — it is not bronze.
"""

from __future__ import annotations

import hashlib

from ingest.iex_state.constants import TABLE_END, TABLE_MARKER
from ingest.iex_state.models import IngestError


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def table_region(data: bytes) -> bytes:
    """The ``<table id="example">…</table>`` bytes, marker to closing tag."""
    start = data.find(TABLE_MARKER)
    if start < 0:
        raise IngestError(
            f"response has no {TABLE_MARKER.decode()} table ({len(data):,} bytes)"
        )

    end = data.find(TABLE_END, start)
    if end < 0:
        raise IngestError(
            f"data table is not terminated by {TABLE_END.decode()} ({len(data):,} bytes)"
        )

    return data[start : end + len(TABLE_END)]


def content_hash(data: bytes) -> str:
    """SHA-256 of the data table, shell and WAF fingerprint excluded."""
    return sha256_hex(table_region(data))
