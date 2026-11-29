"""Content hashing for RSC payloads.

Ingest never parses the payload: it stores whatever came back. The one exception
is this file, and it does not look at the data either — it only blanks the RSC
render clock before hashing so that an unchanged day is not reported as revised
on every re-fetch.
"""

from __future__ import annotations

import hashlib
import re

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
