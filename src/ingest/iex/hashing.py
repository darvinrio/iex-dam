"""Content hashing for RSC payloads.

Ingest stores whatever came back; this file is the only place that reads the
payload, and it does not interpret it. The hash covers the page payload row
(``2:``) only. Every other row is React Flight shell — module ids, chunk names,
layout props — and the bundler renumbers all of it on redeploy, so hashing the
whole response reports a revision whenever the site is rebuilt, data or no data.

Inside that row one thing is blanked: the references to layout components
(``"$L12"``). Their numeric ids are bundler artefacts and shift between builds.
Everything else — keys, values, record count, array order — is hashed verbatim,
so a change in data, structure or ordering is a revision.
"""

from __future__ import annotations

import hashlib
import re

# The page payload row. The response is line-oriented and every other row is the
# flight shell (``<id>:I[...]``) or layout props; the records the silver layer
# parses live here and only here.
_PAYLOAD_ROW = b"2:"

# Flight references to layout components, e.g. ``"$L12"``. The number is a
# bundler artefact, so only the reference kind survives.
_FLIGHT_REF = re.compile(rb'"\$L\d+"')


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def payload_row(data: bytes) -> bytes:
    """The ``2:`` row of an RSC response, without the row-id prefix."""
    for line in data.splitlines():
        if line.startswith(_PAYLOAD_ROW):
            return line[len(_PAYLOAD_ROW) :]
    raise ValueError("RSC payload has no '2:' row")


def content_hash(data: bytes) -> str:
    """SHA-256 of the page payload, with layout component ids blanked."""
    return sha256_hex(_FLIGHT_REF.sub(b'"$L"', payload_row(data)))
