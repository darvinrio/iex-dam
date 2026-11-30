"""Immutable, content-addressed bronze storage for the IEX state-wise DSM feed.

Layout::

    data/bronze/iex_state/DAM/2026-08/N3_Punjab/20261129T1631_e5f6a7b8.html
    data/bronze/iex_state/manifest.jsonl

The file name is identity: the compact first observation of this page revision
plus the first eight hex characters of the table's content hash. A no-op refresh
appends a manifest row and never renames or rewrites a file.

There is no live file and no archive. A revised page is a second file beside its
predecessor; which one is newest is a dense rank computed from the manifest, not
a property of the directory. The page is the revision unit: per-date hashing is
deferred, so one revised page stamps every delivery date it contains.
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from loguru import logger

import config
from ingest import manifest
from ingest.iex_state.constants import (
    MANIFEST,
    REVISION_TS_FMT,
    SEGMENT,
    SEGMENT_NAMES,
    SOURCE,
    STATES,
    TZ,
    UNKNOWN_STAMP,
    WIRE_DATE_FMT,
    state_slug,
)
from ingest.iex_state.fetch import month_bounds
from ingest.iex_state.hashing import content_hash
from ingest.iex_state.models import ManifestRow, StateMonthResult
from ingest.publish import resolve_publish

# Newest observation per ``(segment, month, state)``, parsed from the manifest
# once per process. Every stored key is a dict access rather than a rescan of the
# whole append-only log.
ObservationIndex = dict[tuple[str, str, str], datetime]
_INDEX: ObservationIndex | None = None


def today_ist() -> date:
    """Today in the feed's timezone, not the machine's."""
    return datetime.now(ZoneInfo(TZ)).date()


def month_closed(month: str, today: date) -> bool:
    """True when ``today`` is past the month's last day: its page can no longer grow."""
    _, end = month_bounds(month)
    return today > end


def month_end_instant(month: str) -> datetime:
    """00:00 IST on the 1st of the following month, as a naive wall clock.

    Naive because every manifest observation is stored naive (see
    ``ingest.manifest``); mixing the two kinds raises on comparison. The
    earliest moment at which a fetch can be known to cover the whole month is
    this instant: a fetch recorded before it may have missed the last days.
    """
    start, _ = month_bounds(month)
    following = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return datetime.combine(following, time.min)


def revision_dir(month: str, state: str, segment: str = SEGMENT) -> Path:
    """Directory holding every revision of one state-month page."""
    segment_name = SEGMENT_NAMES.get(segment, segment)
    return (
        config.BRONZE_DIR / SOURCE / segment_name / month / state_slug(state)
    )


def revision_path(month: str, state: str, first: datetime | None, sha256: str) -> Path:
    """``<YYYYMMDDTHHMM>_<sha8>.html`` under the state-month's directory."""
    stamp = first.strftime(REVISION_TS_FMT) if first else UNKNOWN_STAMP
    return revision_dir(month, state) / f"{stamp}_{sha256[:8]}.html"


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(config.REPO_ROOT))
    except ValueError:
        return str(path)


def _absolute(local_path: str) -> Path:
    """A manifest ``local_path`` (repo-relative by contract) -> absolute path."""
    candidate = Path(local_path)
    return candidate if candidate.is_absolute() else config.REPO_ROOT / candidate


def _write(path: Path, raw: bytes) -> None:
    """Write bytes atomically: a torn write is never a stored revision."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(raw)
    os.replace(tmp, path)


def _last_observed(row: dict) -> datetime | None:
    """Latest observation of one fetch event, for staleness only.

    Prefers ``last_ingested_at`` (naive IST) and falls back to the raw UTC
    ``fetched_at`` of a legacy row. Ordering is all this needs, so a UTC value
    read as naive is acceptable on the fallback path.
    """
    stamp = manifest.parse_ts(row.get("last_ingested_at"))
    if stamp is not None:
        return stamp
    return manifest.parse_ts(row.get("fetched_at"))


def observation_index() -> ObservationIndex:
    """Newest observation per key, parsed once per process.

    The newest clock is what sync reads for staleness — it is the record of when
    a state-month was actually asked for. The live file's mtime is not: a ``cp``,
    a restore or a worktree checkout rewrites it to "now".
    """
    global _INDEX
    if _INDEX is not None:
        return _INDEX

    index: ObservationIndex = {}
    for row in manifest.read_rows(MANIFEST):
        key = (row.get("segment"), row.get("month"), row.get("state"))
        if not all(isinstance(part, str) and part for part in key):
            continue
        observed = _last_observed(row)
        if observed is None:
            continue
        prior = index.get(key)
        if prior is None or observed > prior:
            index[key] = observed

    _INDEX = index
    return _INDEX


def bronze_path(month: str, state: str, segment: str = SEGMENT) -> Path:
    """The newest stored page revision for a state-month.

    A compatibility hook for the parser, which still reads one file per page.
    Revision-aware parsing arrives with Task 3b; until then this resolves the
    manifest's latest revision rather than assuming a live file.
    """
    rows = manifest.select(
        manifest.read_rows(MANIFEST), segment=segment, month=month, state=state
    )
    latest = manifest.latest(rows)
    if latest is not None and latest.local_path:
        return _absolute(latest.local_path)
    return revision_dir(month, state, segment) / f"{UNKNOWN_STAMP}.html"


def store_payload(
    month: str,
    state: str,
    raw: bytes,
    *,
    url: str,
) -> StateMonthResult:
    """Store the fetched page as a revision of ``month``/``state``, deduped on sha.

    The bytes are written only when this sha is not already on disk: a re-fetch
    of identical content appends a manifest row with a fresh ``last_ingested_at``
    and leaves the file untouched. If the recorded file has gone missing, the
    same bytes are rewritten under the same identity name.

    ``published_ist`` is the page-level synthetic anchor. The page spans many
    delivery dates, so the row-level publish clock each date deserves is stamped
    at parse time; the manifest value only orders page revisions and is always
    ``assumed``.
    """
    sha = content_hash(raw)
    now = manifest.now_ist()
    rows = manifest.select(
        manifest.read_rows(MANIFEST), segment=SEGMENT, month=month, state=state
    )
    stored_revision = manifest.revision_for(rows, sha)

    if stored_revision is not None:
        path = (
            _absolute(stored_revision.local_path)
            if stored_revision.local_path
            else revision_path(month, state, stored_revision.first_ingested_at, sha)
        )
        first = stored_revision.first_ingested_at
    else:
        first = now
        path = revision_path(month, state, first, sha)

    present = path.is_file() and path.stat().st_size > 0
    status = "unchanged" if present else "written"
    if not present:
        _write(path, raw)
        log = logger.info if stored_revision is None else logger.warning
        log(
            f"{month} {state}: {status} {_relative(path)} ({len(raw):,} bytes)"
            + ("" if stored_revision is None else " (file was missing)")
        )
    else:
        logger.debug(f"{month} {state}: unchanged {_relative(path)} ({sha[:8]})")

    start, end = month_bounds(month)
    # A month page cannot refine a per-date publish instant, so the anchor is the
    # earliest delivery date the page covers and the source is always assumed.
    published, source = resolve_publish(first, start, observed=False)

    probe = {
        "sha256": sha,
        "published_ist": manifest.format_ts(published),
        "published_source": source,
        "first_ingested_at": manifest.format_ts(first),
        "last_ingested_at": manifest.format_ts(now),
        "local_path": _relative(path),
        "bytes": len(raw),
    }
    revision = next(
        rev.revision for rev in manifest.revisions([*rows, probe]) if rev.sha256 == sha
    )

    manifest.append_row(
        MANIFEST,
        ManifestRow(
            segment=SEGMENT,
            state=state,
            state_label=STATES.get(state, state),
            month=month,
            from_date=start.strftime(WIRE_DATE_FMT),
            to_date=end.strftime(WIRE_DATE_FMT),
            url=url,
            fetched_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            published_ist=manifest.format_ts(published),
            published_source=source,
            first_ingested_at=manifest.format_ts(first),
            last_ingested_at=manifest.format_ts(now),
            bytes=len(raw),
            sha256=sha,
            revision=revision,
            local_path=_relative(path),
            status=status,
        ),
    )

    return StateMonthResult(
        segment=SEGMENT,
        month=month,
        state=state,
        state_label=STATES.get(state, state),
        status=status,
        path=path,
        revision=revision,
        sha256=sha,
        size=len(raw),
    )
