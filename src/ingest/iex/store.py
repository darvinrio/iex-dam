"""Immutable, content-addressed bronze storage for the IEX day-ahead feed.

Layout::

    data/bronze/iex/2026-08/2026-08-01/20260801T143012_a1b2c3d4.rsc
    data/bronze/iex/2026-10/2026-10-15/20261129T1640_a1b2c3d4.rsc
    data/bronze/iex/manifest.jsonl

The file name is identity, not observation-time *at read time*: it is the compact
first observation of this content plus the first eight hex characters of the
content hash. A no-op refresh appends a manifest row and never renames or
rewrites a file, and two revisions observed in the same minute are still distinct
names.

There is no live file and no archive. A revised response is a second file beside
its predecessor; which one is newest is a dense rank computed from the manifest,
not a property of the directory.
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime
from pathlib import Path

from loguru import logger

import config
from ingest import manifest
from ingest.iex.constants import (
    DP,
    INTERVAL,
    MANIFEST,
    REVISION_TS_FMT,
    UNKNOWN_STAMP,
    URL_DATE_FMT,
)
from ingest.iex.hashing import content_hash
from ingest.iex.models import DayResult, ManifestRow
from ingest.publish import resolve_publish


def revision_dir(day: date) -> Path:
    """Directory holding every revision of one delivery date's payload."""
    return config.BRONZE_DIR / "iex" / day.strftime("%Y-%m") / day.isoformat()


def revision_path(day: date, first: datetime | None, sha256: str) -> Path:
    """``<YYYYMMDDTHHMM>_<sha8>.rsc`` under the date's directory."""
    stamp = first.strftime(REVISION_TS_FMT) if first else UNKNOWN_STAMP
    return revision_dir(day) / f"{stamp}_{sha256[:8]}.rsc"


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


def bronze_path(day: date) -> Path:
    """The newest stored revision file for ``day``.

    A compatibility hook for the parser, which still reads one file per date.
    Revision-aware parsing arrives with Task 3b; until then this resolves the
    manifest's latest revision rather than assuming a live file.
    """
    rows = manifest.select(manifest.read_rows(MANIFEST), delivery_date=day.isoformat())
    latest = manifest.latest(rows)
    if latest is not None and latest.local_path:
        return _absolute(latest.local_path)
    return revision_dir(day) / f"{UNKNOWN_STAMP}.rsc"


def store_payload(day: date, raw: bytes, *, url: str) -> DayResult:
    """Store the fetched bytes as a revision of ``day``, deduped on sha256.

    The bytes are written only when this sha is not already on disk: a
    re-fetch of identical content appends a manifest row with a fresh
    ``last_ingested_at`` and leaves the file untouched. If the recorded file has
    gone missing (a hand delete, a half-restored tree), the same bytes are
    rewritten under the same identity name — identity is the sha, not the inode.

    ``published_ist`` follows the synthetic rule over this revision's *first*
    observation, so it is stable across refreshes: a re-fetch moves
    ``last_ingested_at`` only.
    """
    sha = content_hash(raw)
    now = manifest.now_ist()
    rows = manifest.select(manifest.read_rows(MANIFEST), delivery_date=day.isoformat())
    stored_revision = manifest.revision_for(rows, sha)

    if stored_revision is not None:
        # Identity, not observation time: the recorded path is the name this sha
        # already has. Fall back to the computed name only if the record is bare.
        path = (
            _absolute(stored_revision.local_path)
            if stored_revision.local_path
            else revision_path(day, stored_revision.first_ingested_at, sha)
        )
        first = stored_revision.first_ingested_at
    else:
        first = now
        path = revision_path(day, first, sha)

    present = path.is_file() and path.stat().st_size > 0
    status = "unchanged" if present else "written"
    if not present:
        _write(path, raw)
        log = logger.info if stored_revision is None else logger.warning
        log(
            f"{day.isoformat()}: {status} {_relative(path)} "
            f"({len(raw):,} bytes)"
            + ("" if stored_revision is None else " (file was missing)")
        )
    else:
        logger.debug(f"{day.isoformat()}: unchanged {_relative(path)} ({sha[:8]})")

    published, source = resolve_publish(first, day)

    # Rank this fetch event together with everything already recorded, because a
    # later-arriving older revision renumbers the rest.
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
            delivery_date=day.isoformat(),
            from_date=day.strftime(URL_DATE_FMT),
            to_date=day.strftime(URL_DATE_FMT),
            interval=INTERVAL,
            dp=DP,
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

    return DayResult(
        delivery_date=day,
        status=status,
        path=path,
        revision=revision,
        sha256=sha,
        size=len(raw),
    )
