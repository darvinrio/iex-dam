"""Parse one state-month: bronze page -> silver parquet.

Pure transformation. The only decisions here are "is the existing parquet still
current?" and "did the payload have any rows?"; everything else is delegated to
:mod:`parse.iex_state.extract` and :mod:`parse.iex_state.store`.

Task 1 ships a temporary single-state-month entrypoint
(``python -m parse.iex_state.parse MONTH STATE``) for manual verification; the
range CLI replaces it in Task 3.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import polars as pl
from loguru import logger

from ingest.iex_state.constants import MONTH_FMT
from ingest.iex_state.hashing import content_hash
from ingest.iex_state.models import IngestError
from ingest.iex_state.store import bronze_path
from ingest.iex_state.sync import STATE_BY_SLUG
from parse.iex_state.constants import COLUMNS, OUTPUT_SCHEMA
from parse.iex_state.extract import extract_rows
from parse.iex_state.models import FileResult, ParseError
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


def _payload(month: str, state: str) -> tuple[str, Path, bytes, str]:
    """Resolve the live bronze page for a state-month and hash its payload.

    Shared by the real parse and the dry-run classifier, so "which bytes, and
    are they readable" is decided in one place. Raises ``ParseError`` for an
    unknown slug, an unreadable file, or a page with no usable table region.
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

    return form_value, bronze, data, sha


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

    Staleness is bronze-hash based: a parquet whose ``source_sha256`` equals the
    current ``content_hash`` is left untouched unless ``refresh`` is set. A
    zero-row payload writes nothing and removes any parquet left from an earlier
    revision. Structural failures raise :class:`ParseError`; the caller decides
    whether to continue.
    """
    label = f"{month} {state}"
    form_value, bronze, data, sha = _payload(month, state)

    existing = silver_path(month, state)
    prior_sha = stored_sha(existing) if existing.is_file() else None

    if not refresh and prior_sha == sha:
        logger.debug(f"{label}: up to date ({sha[:8]})")
        return FileResult(
            month=month,
            state=state,
            status="unchanged",
            path=existing,
            rows=0,
            sha256=sha,
        )

    rows = extract_rows(data, label)
    if not rows:
        removed = remove_parquet(month, state)
        note = " (removed stale parquet)" if removed else ""
        logger.info(f"{label}: 0 rows, skipped{note}")
        return FileResult(
            month=month,
            state=state,
            status="empty",
            path=None,
            rows=0,
            sha256=sha,
        )

    frame = _frame(rows, month, state, form_value, bronze)
    path = write_parquet(
        frame,
        month,
        state,
        source_sha=sha,
        source_path=relative_path(bronze),
    )
    if prior_sha is not None and prior_sha != sha:
        logger.warning(
            f"{label}: superseded bronze revision, rewrote "
            f"{frame.height} rows -> {relative_path(path)}"
        )
    else:
        logger.debug(
            f"{label}: written {frame.height} rows -> {relative_path(path)}"
        )
    return FileResult(
        month=month,
        state=state,
        status="written",
        path=path,
        rows=frame.height,
        sha256=sha,
    )


def classify_state_month(month: str, state: str, *, refresh: bool = False) -> str:
    """What :func:`parse_state_month` would do, without writing anything.

    Returns ``"up to date"``, ``"empty"``, or ``"parse"``. Extracting rows to
    tell ``empty`` from ``parse`` is cheap and keeps the dry run honest. Raises
    :class:`ParseError` for an unknown slug or an unreadable/deviant payload.
    """
    _, _, data, sha = _payload(month, state)
    existing = silver_path(month, state)
    if not refresh and existing.is_file() and stored_sha(existing) == sha:
        return "up to date"

    rows = extract_rows(data, f"{month} {state}")
    return "empty" if not rows else "parse"


def _main(argv: list[str] | None = None) -> int:
    """Temporary Task 1 entrypoint: ``python -m parse.iex_state.parse MONTH STATE``."""
    from ingest.iex.cli import configure_logging

    parser = argparse.ArgumentParser(
        prog="python -m parse.iex_state.parse",
        description="Parse one bronze state-month into silver (temporary, Task 1).",
    )
    parser.add_argument("month", metavar="MONTH", help="bronze month, YYYY-MM")
    parser.add_argument("state", metavar="STATE", help="state slug, e.g. N3_Punjab")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="re-parse even when the stored bronze hash matches",
    )
    args = parser.parse_args(argv)

    configure_logging()

    try:
        datetime.strptime(args.month, MONTH_FMT)
    except ValueError:
        parser.error(f"invalid month {args.month!r}, expected YYYY-MM")

    try:
        result = parse_state_month(args.month, args.state, refresh=args.refresh)
    except ParseError as exc:
        logger.error(str(exc))
        return 1

    detail = f"{result.rows} rows" if result.path is not None else "no parquet"
    logger.info(f"{args.month} {args.state}: {result.status} ({detail})")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
