"""Parse one page revision of a state-month: bronze page -> silver parquet.

Pure transformation. The only decisions here are "is this revision's parquet
still current?" and "did the payload have any rows?"; everything else is
delegated to :mod:`parse.iex_state.extract` and :mod:`parse.revision`.

The page is the revision unit: one page revision stamps every delivery date it
contains with the same ``revision``, ``first_ingested_at`` and
``last_ingested_at``. ``published_ist`` is the one row-level value: each row
carries its own delivery date's synthetic ``D-1 13:00`` instant, and
``published_source`` is always ``assumed`` because a month page cannot refine a
per-date publish clock.
"""

from __future__ import annotations

from datetime import datetime

import polars as pl
from loguru import logger

from ingest.iex_state.constants import MANIFEST, SEGMENT
from ingest.iex_state.hashing import content_hash
from ingest.iex_state.models import IngestError
from ingest.iex_state.sync import STATE_BY_SLUG
from ingest.publish import synthetic_publish
from parse.iex_state.constants import COLUMNS, OUTPUT_SCHEMA
from parse.iex_state.extract import extract_rows
from parse.iex_state.models import FileResult, ParseError, Plan
from parse.iex_state.store import revision_dir, silver_path
from parse.revision import (
    RevisionPlan,
    is_current,
    plan_revisions,
    provenance_columns,
    prune,
    relative_path,
    write_parquet,
)

# The payload's delivery date is ``DD/MM/YYYY`` text; it is the only per-row
# clock available on a page that spans a month.
ROW_DATE_FMT = "%d/%m/%Y"


def _form_value(month: str, state: str) -> str:
    """The ingest form value behind a bronze slug (``N3_Punjab`` -> ``N3_Punjab``).

    A stray ``*.html`` in a slug directory has no entry; that is a per-file
    failure, not a ``KeyError`` that aborts the run.
    """
    form_value = STATE_BY_SLUG.get(state)
    if form_value is None:
        raise ParseError(f"{month} {state}: unknown state slug")
    return form_value


def _revisions(month: str, form_value: str) -> list[RevisionPlan]:
    """Every stored revision of the page from the manifest, dense-ranked."""
    revisions = plan_revisions(
        MANIFEST, segment=SEGMENT, month=month, state=form_value
    )
    if not revisions:
        raise ParseError(f"{month} {form_value}: no stored revision in the manifest")
    return revisions


def plan_revision(
    month: str,
    state: str,
    form_value: str,
    revision: RevisionPlan,
    *,
    refresh: bool = False,
) -> Plan:
    """Decide what one page revision needs, reading the page only if stale."""
    label = f"{month} {state} r{revision.revision}"
    if not revision.bronze.is_file():
        raise ParseError(f"{label}: no bronze revision file at {revision.bronze}")

    existing = silver_path(month, state, revision.revision, revision.sha256)
    if not refresh and is_current(existing, revision):
        return Plan(
            month=month,
            state=state,
            form_value=form_value,
            revision=revision,
            existing=existing,
            status="unchanged",
            rows=[],
        )

    try:
        data = revision.bronze.read_bytes()
    except OSError as exc:
        raise ParseError(f"{label}: cannot read bronze ({exc})") from exc

    try:
        sha = content_hash(data)
    except IngestError as exc:
        # No ``table#example`` payload region: unreadable page, a per-file failure.
        raise ParseError(f"{label}: {exc}") from exc

    if sha != revision.sha256:
        raise ParseError(
            f"{label}: bronze hash {sha[:8]} does not match manifest "
            f"{revision.sha256[:8]}"
        )

    rows = extract_rows(data, label)
    return Plan(
        month=month,
        state=state,
        form_value=form_value,
        revision=revision,
        existing=existing,
        status="empty" if not rows else "parse",
        rows=rows,
    )


def plan_state_month(
    month: str, state: str, *, refresh: bool = False
) -> list[Plan]:
    """Every revision of the state-month and what it needs, before any write."""
    form_value = _form_value(month, state)
    return [
        plan_revision(month, state, form_value, revision, refresh=refresh)
        for revision in _revisions(month, form_value)
    ]


def _row_publish_instants(rows: list[list[str]], label: str) -> list[datetime]:
    """The synthetic ``D-1 13:00`` publish instant for every row's delivery date."""
    instants: list[datetime] = []
    for index, row in enumerate(rows, start=1):
        try:
            day = datetime.strptime(row[0], ROW_DATE_FMT).date()
        except (ValueError, IndexError) as exc:
            raise ParseError(
                f"{label}: row {index} has no DD/MM/YYYY delivery date ({row[0]!r})"
            ) from exc
        instants.append(synthetic_publish(day))
    return instants


def _frame(plan: Plan) -> pl.DataFrame:
    """Verbatim payload columns as Utf8, plus the provenance columns appended."""
    bid_area, _, state_name = plan.form_value.partition("_")
    frame = pl.DataFrame(plan.rows, schema=COLUMNS, orient="row").with_columns(
        pl.lit(bid_area).alias("bid_area"),
        pl.lit(state_name).alias("state"),
        pl.lit(plan.month).alias("month"),
        pl.lit(relative_path(plan.revision.bronze)).alias("source_file"),
    )
    frame = frame.select(
        *[pl.col(column).cast(dtype) for column, dtype in OUTPUT_SCHEMA.items()]
    )
    return frame.with_columns(
        **provenance_columns(
            height=frame.height,
            published_ist=_row_publish_instants(
                plan.rows, f"{plan.month} {plan.state} r{plan.revision.revision}"
            ),
            published_source="assumed",
            revision=plan.revision.revision,
            first_ingested_at=plan.revision.first_ingested_at,
            last_ingested_at=plan.revision.last_ingested_at,
            sha256=plan.revision.sha256,
        )
    )


def parse_state_month(
    month: str, state: str, *, refresh: bool = False
) -> list[FileResult]:
    """Parse every stored revision of a state-month into its own silver parquet.

    An up-to-date revision is left untouched, a zero-row payload writes nothing
    (and removes any parquet left from an earlier parse), anything else is
    written atomically. After every revision is handled, parquet files whose
    ``(revision, sha)`` is no longer in the manifest are removed. Structural
    failures raise :class:`ParseError`; the caller decides whether to continue.
    """
    plans = plan_state_month(month, state, refresh=refresh)
    label = f"{month} {state}"
    results: list[FileResult] = []

    for plan in plans:
        revision = plan.revision

        if plan.status == "unchanged":
            logger.debug(f"{label} r{revision.revision}: up to date ({revision.sha256[:8]})")
            results.append(
                FileResult(
                    month=month,
                    state=state,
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
                    month=month,
                    state=state,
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
                month=month,
                state=state,
                revision=revision.revision,
                status="written",
                path=path,
                rows=frame.height,
                sha256=revision.sha256,
            )
        )

    keep = {
        silver_path(month, state, plan.revision.revision, plan.revision.sha256).name
        for plan in plans
    }
    for stranded in prune(revision_dir(month, state), keep):
        logger.warning(f"{label}: removed stranded {relative_path(stranded)}")

    return results
