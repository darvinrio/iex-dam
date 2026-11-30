"""Parse one stored revision of a delivery date: bronze workbook -> silver parquet.

Pure transformation. The only decisions here are "is this revision's parquet
still current?" and "did Section C hold any entity rows?"; everything else is
delegated to :mod:`parse.grid.state.extract` and :mod:`parse.revision`.
"""

from __future__ import annotations

from datetime import date

import polars as pl
from loguru import logger

from ingest.grid.constants import MANIFEST
from ingest.grid.store import content_hash
from parse.grid.state.constants import COLUMNS, OUTPUT_SCHEMA, STATE_REGION, normalize
from parse.grid.state.extract import extract_rows
from parse.grid.state.models import FileResult, ParseError, Plan
from parse.grid.state.store import revision_dir, silver_path
from parse.revision import (
    RevisionPlan,
    is_current,
    plan_revisions,
    provenance_columns,
    prune,
    relative_path,
    write_parquet,
)


def _revisions(day: date) -> list[RevisionPlan]:
    """Every stored revision of ``day`` from the manifest, dense-ranked."""
    revisions = plan_revisions(MANIFEST, delivery_date=day.isoformat())
    if not revisions:
        raise ParseError(f"{day.isoformat()}: no stored revision in the manifest")
    return revisions


def plan_revision(
    day: date, revision: RevisionPlan, *, refresh: bool = False
) -> Plan:
    """Decide what one stored revision needs, reading its workbook only if stale.

    Raises :class:`ParseError` for a missing bronze file, a manifest/revision
    hash mismatch, an unreadable workbook, a missing header or an entity name the
    region map does not know.
    """
    label = f"{day.isoformat()} r{revision.revision}"
    if revision.published_ist is None:
        raise ParseError(f"{label}: manifest has no published_ist")
    if not revision.bronze.is_file():
        raise ParseError(f"{label}: no bronze revision file at {revision.bronze}")

    existing = silver_path(day, revision.revision, revision.sha256)
    if not refresh and is_current(existing, revision):
        return Plan(
            delivery_date=day,
            revision=revision,
            existing=existing,
            status="unchanged",
            rows=[],
        )

    try:
        data = revision.bronze.read_bytes()
    except OSError as exc:
        raise ParseError(f"{label}: cannot read bronze ({exc})") from exc

    sha = content_hash(data)
    if sha != revision.sha256:
        raise ParseError(
            f"{label}: bronze hash {sha[:8]} does not match manifest "
            f"{revision.sha256[:8]}"
        )

    rows = extract_rows(data, day)
    return Plan(
        delivery_date=day,
        revision=revision,
        existing=existing,
        status="empty" if not rows else "parse",
        rows=rows,
    )


def plan_date(day: date, *, refresh: bool = False) -> list[Plan]:
    """Every revision of ``day`` and what it needs, decided before any write."""
    return [
        plan_revision(day, revision, refresh=refresh)
        for revision in _revisions(day)
    ]


def _frame(plan: Plan) -> pl.DataFrame:
    """Verbatim payload columns as Utf8, plus the provenance columns appended."""
    rows = plan.rows
    frame = pl.DataFrame(rows, schema=COLUMNS, orient="row").with_columns(
        pl.Series(
            "region",
            [STATE_REGION[normalize(row[0])] for row in rows],
            dtype=pl.String,
        ),
        pl.lit(plan.delivery_date, dtype=pl.Date).alias("delivery_date"),
        pl.lit(relative_path(plan.revision.bronze)).alias("source_file"),
    )
    frame = frame.select(
        *[pl.col(column).cast(dtype) for column, dtype in OUTPUT_SCHEMA.items()]
    )
    return frame.with_columns(
        **provenance_columns(
            height=frame.height,
            published_ist=plan.revision.published_ist,
            published_source=plan.revision.published_source,
            revision=plan.revision.revision,
            first_ingested_at=plan.revision.first_ingested_at,
            last_ingested_at=plan.revision.last_ingested_at,
            sha256=plan.revision.sha256,
        )
    )


def parse_date(day: date, *, refresh: bool = False) -> list[FileResult]:
    """Parse every stored revision of ``day`` into its own silver parquet.

    An up-to-date revision is left untouched, a Section C with no entity rows
    writes nothing (and removes any parquet left from an earlier parse), anything
    else is written atomically. After every revision is handled, parquet files
    whose ``(revision, sha)`` is no longer in the manifest are removed, so a
    renumbered dense rank cannot leave a stranded file for the source glob.
    Structural failures raise :class:`ParseError` from the plan; the caller
    decides whether to continue.
    """
    plans = plan_date(day, refresh=refresh)
    label = day.isoformat()
    results: list[FileResult] = []

    for plan in plans:
        revision = plan.revision

        if plan.status == "unchanged":
            logger.debug(f"{label} r{revision.revision}: up to date ({revision.sha256[:8]})")
            results.append(
                FileResult(
                    delivery_date=day,
                    revision=revision.revision,
                    status="unchanged",
                    path=plan.existing,
                    rows=0,
                    sha256=revision.sha256,
                )
            )
            continue

        if plan.status == "empty":
            if plan.existing.is_file():
                plan.existing.unlink()
            logger.info(f"{label} r{revision.revision}: 0 rows, skipped")
            results.append(
                FileResult(
                    delivery_date=day,
                    revision=revision.revision,
                    status="empty",
                    path=None,
                    rows=0,
                    sha256=revision.sha256,
                )
            )
            continue

        frame = _frame(plan)
        path = write_parquet(
            frame,
            plan.existing,
            revision=revision,
            source_path=relative_path(revision.bronze),
        )
        logger.debug(
            f"{label} r{revision.revision}: written {frame.height} rows -> "
            f"{relative_path(path)}"
        )
        results.append(
            FileResult(
                delivery_date=day,
                revision=revision.revision,
                status="written",
                path=path,
                rows=frame.height,
                sha256=revision.sha256,
            )
        )

    keep = {silver_path(day, plan.revision.revision, plan.revision.sha256).name for plan in plans}
    for stranded in prune(revision_dir(day), keep):
        logger.warning(f"{label}: removed stranded {relative_path(stranded)}")

    return results
