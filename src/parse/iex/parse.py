"""Parse one delivery date: bronze bytes -> silver parquet.

Pure transformation. The only decisions here are "is the existing parquet still
current?" and "did the payload have any records?"; everything else is delegated
to :mod:`parse.iex.extract` and :mod:`parse.iex.store`.
"""

from __future__ import annotations

from datetime import date

import polars as pl
from loguru import logger

from ingest.iex.hashing import content_hash
from ingest.iex.store import bronze_path
from parse.iex.constants import COLUMNS
from parse.iex.extract import extract_records
from parse.iex.models import FileResult, ParseError
from parse.iex.store import (
    relative_path,
    remove_parquet,
    silver_path,
    stored_sha,
    write_parquet,
)


def _frame(records: list[dict], day: date, bronze) -> pl.DataFrame:
    """Verbatim payload columns as Utf8, plus provenance appended last."""
    frame = pl.DataFrame(records, infer_schema_length=None)
    return frame.select(
        *[pl.col(column).cast(pl.String) for column in COLUMNS],
        pl.lit(day, dtype=pl.Date).alias("delivery_date"),
        pl.lit(relative_path(bronze)).alias("source_file"),
    )


def parse_day(day: date, *, refresh: bool = False) -> FileResult:
    """Parse one live bronze file into ``data/silver/iex/YYYY-MM/YYYY-MM-DD.parquet``.

    Staleness is bronze-hash based: a parquet whose ``source_sha256`` equals the
    current ``content_hash`` is left untouched unless ``refresh`` is set. A
    zero-record payload writes nothing and removes any parquet left from an
    earlier revision. Structural failures raise :class:`ParseError`; the caller
    decides whether to continue.
    """
    bronze = bronze_path(day)
    data = bronze.read_bytes()
    try:
        sha = content_hash(data)
    except ValueError as exc:
        # No ``2:`` payload row: unreadable payload, a per-day failure.
        raise ParseError(f"{day.isoformat()}: {exc}") from exc
    existing = silver_path(day)

    if not refresh and existing.is_file() and stored_sha(existing) == sha:
        logger.debug(f"{day.isoformat()}: up to date ({sha[:8]})")
        return FileResult(
            delivery_date=day,
            status="unchanged",
            path=existing,
            rows=0,
            sha256=sha,
        )

    records = extract_records(data, day)
    if not records:
        removed = remove_parquet(day)
        note = " (removed stale parquet)" if removed else ""
        logger.info(f"{day.isoformat()}: 0 records, skipped{note}")
        return FileResult(
            delivery_date=day,
            status="empty",
            path=None,
            rows=0,
            sha256=sha,
        )

    frame = _frame(records, day, bronze)
    path = write_parquet(
        frame,
        day,
        source_sha=sha,
        source_path=relative_path(bronze),
    )
    logger.info(
        f"{day.isoformat()}: written {frame.height} rows -> {relative_path(path)}"
    )
    return FileResult(
        delivery_date=day,
        status="written",
        path=path,
        rows=frame.height,
        sha256=sha,
    )


if __name__ == "__main__":
    # Temporary single-date entrypoint for Task 1 verification; removed in Task 3.
    import argparse
    import sys

    from ingest.iex.cli import configure_logging, parse_cli_date

    configure_logging()
    parser = argparse.ArgumentParser(prog="python -m parse.iex.parse")
    parser.add_argument("date", metavar="DATE", help="delivery date, YYYY-MM-DD")
    args = parser.parse_args()

    try:
        result = parse_day(parse_cli_date(args.date))
    except ParseError as exc:
        logger.error(str(exc))
        raise SystemExit(1) from exc

    logger.info(f"{result.status}: {result.rows} rows")
    sys.exit(0)
