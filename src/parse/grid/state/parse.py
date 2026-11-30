"""Parse one delivery date: bronze workbook -> silver parquet.

Pure transformation. The only decisions here are "is the existing parquet still
current?" and "did Section C hold any entity rows?"; everything else is delegated
to :mod:`parse.grid.state.extract` and :mod:`parse.grid.state.store`.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import polars as pl
from loguru import logger

from ingest.grid.store import bronze_path, content_hash
from parse.grid.state.constants import COLUMNS, OUTPUT_SCHEMA, STATE_REGION, normalize
from parse.grid.state.extract import extract_rows
from parse.grid.state.models import FileResult, ParseError, Plan
from parse.grid.state.store import (
    relative_path,
    remove_parquet,
    silver_path,
    stored_sha,
    write_parquet,
)


def plan_date(day: date, *, refresh: bool = False) -> Plan:
    """Decide what a delivery date needs by reading its bronze file exactly once.

    Hashes the workbook and, only when the parquet is stale, extracts Section C.
    Both the real parse and the dry-run preview branch on this one decision, so
    they cannot drift apart.

    Raises :class:`ParseError` for an unreadable file, an unreadable workbook, a
    missing header or an entity name the region map does not know.
    """
    label = day.isoformat()
    bronze = bronze_path(day)

    try:
        data = bronze.read_bytes()
    except OSError as exc:
        raise ParseError(f"{label}: cannot read bronze ({exc})") from exc

    sha = content_hash(data)
    existing = silver_path(day)
    prior_sha = stored_sha(existing) if existing.is_file() else None

    if not refresh and prior_sha == sha:
        return Plan(
            delivery_date=day,
            bronze=bronze,
            existing=existing,
            sha=sha,
            prior_sha=prior_sha,
            status="unchanged",
            rows=[],
        )

    rows = extract_rows(data, day)
    return Plan(
        delivery_date=day,
        bronze=bronze,
        existing=existing,
        sha=sha,
        prior_sha=prior_sha,
        status="empty" if not rows else "parse",
        rows=rows,
    )


def _frame(rows: list[list[str]], day: date, bronze: Path) -> pl.DataFrame:
    """Verbatim payload columns as Utf8, plus provenance appended last."""
    frame = pl.DataFrame(rows, schema=COLUMNS, orient="row").with_columns(
        pl.Series(
            "region",
            [STATE_REGION[normalize(row[0])] for row in rows],
            dtype=pl.String,
        ),
        pl.lit(day, dtype=pl.Date).alias("delivery_date"),
        pl.lit(relative_path(bronze)).alias("source_file"),
    )
    return frame.select(
        *[pl.col(column).cast(dtype) for column, dtype in OUTPUT_SCHEMA.items()]
    )


def parse_date(day: date, *, refresh: bool = False) -> FileResult:
    """Parse one live bronze workbook into ``silver/grid/state/YYYY-MM/DD.parquet``.

    Applies :func:`plan_date`: an unchanged hash is left untouched, a Section C
    with no entity rows writes nothing (and removes any parquet left from an
    earlier revision), anything else is written atomically. Structural failures
    raise :class:`ParseError` from the plan; the caller decides whether to
    continue.
    """
    plan = plan_date(day, refresh=refresh)
    label = plan.delivery_date.isoformat()

    if plan.status == "unchanged":
        logger.debug(f"{label}: up to date ({plan.sha[:8]})")
        return FileResult(
            delivery_date=plan.delivery_date,
            status="unchanged",
            path=plan.existing,
            rows=0,
            sha256=plan.sha,
        )

    if plan.status == "empty":
        removed = remove_parquet(plan.delivery_date)
        note = " (removed stale parquet)" if removed else ""
        logger.info(f"{label}: 0 rows, skipped{note}")
        return FileResult(
            delivery_date=plan.delivery_date,
            status="empty",
            path=None,
            rows=0,
            sha256=plan.sha,
        )

    frame = _frame(plan.rows, plan.delivery_date, plan.bronze)
    path = write_parquet(
        frame,
        plan.delivery_date,
        source_sha=plan.sha,
        source_path=relative_path(plan.bronze),
    )
    if plan.prior_sha is not None and plan.prior_sha != plan.sha:
        logger.warning(
            f"{label}: superseded bronze revision, rewrote "
            f"{frame.height} rows -> {relative_path(path)}"
        )
    else:
        logger.debug(f"{label}: written {frame.height} rows -> {relative_path(path)}")
    return FileResult(
        delivery_date=plan.delivery_date,
        status="written",
        path=path,
        rows=frame.height,
        sha256=plan.sha,
    )


# Temporary single-date entrypoint for Task 1 verification; Task 3 replaces it
# with ``python -m parse.grid.state``.
if __name__ == "__main__":
    import sys

    from ingest.grid.cli import configure_logging, parse_cli_date

    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m parse.grid.state.parse YYYY-MM-DD")
    configure_logging()
    print(parse_date(parse_cli_date(sys.argv[1])))
