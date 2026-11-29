"""Fetch and version one state-month of IEX state-wise DSM data.

One request per state-month keeps the ``(state, month) -> file`` mapping 1:1,
which is what gap detection and sync are built on.

Ingest is a dumb tool: it stores the response bytes verbatim and makes no claim
about their content beyond "the data table is present". Whether the month is
published, short or complete is the parser's question.

The pieces live next door: ``fetch`` (form, month bounds, transport),
``hashing`` (table region and content hash), ``store`` (bronze layout,
archiving, manifest) and ``models`` (shared types). This module wires them
together for a single state-month.
"""

from __future__ import annotations

from datetime import date

from loguru import logger

from ingest.iex_state.constants import BASE_URL
from ingest.iex_state.fetch import build_form_data, fetch_page
from ingest.iex_state.models import StateMonthResult
from ingest.iex_state.store import store_payload


def ingest_state_month(
    month: str, state: str, *, today: date | None = None
) -> StateMonthResult:
    """Fetch and store one state-month, whatever the page contains.

    Raises ``ValueError`` for an unparseable month or an unknown state, and
    ``IngestError`` when the request fails or the response has no data table
    (a WAF interstitial is not bronze). A page whose table is empty is stored:
    "asked, nothing published" is a fact.
    """
    form = build_form_data(state, month)
    logger.debug(f"{month} {state}: fetching {form['dlvDate']} -> {form['tdlvDate']}")

    raw = fetch_page(form)
    return store_payload(month, state, raw, url=BASE_URL, today=today)
