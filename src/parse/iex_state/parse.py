"""Parse one state-month: bronze page -> silver parquet.

Pure transformation. The only decisions here are "is the existing parquet still
current?" and "did the payload have any rows?"; everything else is delegated to
:mod:`parse.iex_state.extract` and :mod:`parse.iex_state.store`.
"""

from __future__ import annotations

import polars as pl
from loguru import logger

from ingest.iex_state.hashing import content_hash
from ingest.iex_state.models import IngestError
from ingest.iex_state.store import bronze_path
from ingest.iex_state.sync import STATE_BY_SLUG
from parse.iex_state.constants import COLUMNS, OUTPUT_SCHEMA
from parse.iex_state.extract import extract_rows
from parse.iex_state.models import FileResult, ParseError, Plan
from parse.iex_state.store import (
    relative_path,
    remove_parquet,
    silver_path,
    stored_sha,
    write_parquet,
)


def _form_value(month: str, state: str) -> str:
    """The ingest form value behind a bronze slug (``N3_Punjab`` -> ``N3_Punjab``).

    A stray ``*.html`` in the live directory has no entry; that is a per-file
    failure, not a ``KeyError`` that aborts the run.
    """
    form_value = STATE_BY_SLUG.get(state)
    if form_value is None:
        raise ParseError(f"{month} {state}: unknown state slug")
    return form_value


def plan_state_month(month: str, state: str, *, refresh: bool = False) -> Plan:
    """Decide what a state-month needs by reading its bronze page exactly once.

    Resolves the slug to the live bronze path, hashes the payload and, only when
    the parquet is stale, extracts the table rows. Both the real parse and the
    dry-run preview branch on this one decision, so they cannot drift apart.

    Raises :class:`ParseError` for an unknown slug, an unreadable file, a page
    with no usable table region, or a row with the wrong number of cells.
    """
    label = f"{month} {state}"
    form_value = _form_value(month, state)
    bronze = bronze_path(month, form_value)

    try:
        data = bronze.read_bytes()
    except OSError as exc:
        raise ParseError(f"{label}: cannot read bronze ({exc})") from exc

    try:
        sha = content_hash(data)
    except IngestError as exc:
        # No ``table#example`` payload region: unreadable page, a per-file failure.
        raise ParseError(f"{label}: {exc}") from exc

    existing = silver_path(month, state)
    prior_sha = stored_sha(existing) if existing.is_file() else None

    if not refresh and prior_sha == sha:
        return Plan(
            month=month,
            state=state,
            form_value=form_value,
            bronze=bronze,
            existing=existing,
            sha=sha,
            prior_sha=prior_sha,
            status="unchanged",
            rows=[],
        )

    rows = extract_rows(data, label)
    return Plan(
        month=month,
        state=state,
        form_value=form_value,
        bronze=bronze,
        existing=existing,
        sha=sha,
        prior_sha=prior_sha,
        status="empty" if not rows else "parse",
        rows=rows,
    )


def _frame(
    rows: list[list[str]],
    month: str,
    state: str,
    form_value: str,
    bronze,
) -> pl.DataFrame:
    """Verbatim payload columns as Utf8, plus provenance appended last."""
    bid_area, _, state_name = form_value.partition("_")
    frame = pl.DataFrame(rows, schema=COLUMNS, orient="row").with_columns(
        pl.lit(bid_area).alias("bid_area"),
        pl.lit(state_name).alias("state"),
        pl.lit(month).alias("month"),
        pl.lit(relative_path(bronze)).alias("source_file"),
    )
    return frame.select(
        *[pl.col(column).cast(dtype) for column, dtype in OUTPUT_SCHEMA.items()]
    )


def parse_state_month(
    month: str, state: str, *, refresh: bool = False
) -> FileResult:
    """Parse one live bronze page into ``silver/iex_state/DAM/<month>/<slug>.parquet``.

    Applies :func:`plan_state_month`: an unchanged hash is left untouched, a
    zero-row payload writes nothing (and removes any parquet left from an earlier
    revision), anything else is written atomically. Structural failures raise
    :class:`ParseError` from the plan; the caller decides whether to continue.
    """
    plan = plan_state_month(month, state, refresh=refresh)
    label = f"{plan.month} {plan.state}"

    if plan.status == "unchanged":
        logger.debug(f"{label}: up to date ({plan.sha[:8]})")
        return FileResult(
            month=plan.month,
            state=plan.state,
            status="unchanged",
            path=plan.existing,
            rows=0,
            sha256=plan.sha,
        )

    if plan.status == "empty":
        removed = remove_parquet(plan.month, plan.state)
        note = " (removed stale parquet)" if removed else ""
        logger.info(f"{label}: 0 rows, skipped{note}")
        return FileResult(
            month=plan.month,
            state=plan.state,
            status="empty",
            path=None,
            rows=0,
            sha256=plan.sha,
        )

    frame = _frame(plan.rows, plan.month, plan.state, plan.form_value, plan.bronze)
    path = write_parquet(
        frame,
        plan.month,
        plan.state,
        source_sha=plan.sha,
        source_path=relative_path(plan.bronze),
    )
    if plan.prior_sha is not None and plan.prior_sha != plan.sha:
        logger.warning(
            f"{label}: superseded bronze revision, rewrote "
            f"{frame.height} rows -> {relative_path(path)}"
        )
    else:
        logger.debug(
            f"{label}: written {frame.height} rows -> {relative_path(path)}"
        )
    return FileResult(
        month=plan.month,
        state=plan.state,
        status="written",
        path=path,
        rows=frame.height,
        sha256=plan.sha,
    )
