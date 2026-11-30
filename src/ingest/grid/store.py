"""Immutable, content-addressed bronze storage for the GRID-INDIA workbook.

Layout::

    data/bronze/grid/2026-08/2026-08-01/20260802T1021_a1b2c3d4.xls
    data/bronze/grid/2026-10/2026-10-15/20261016T1047_cf05c825.xls
    data/bronze/grid/2026-10/2026-10-15/20261016T1639_bffdc8e1.xls
    data/bronze/grid/manifest.jsonl

The filename is *identity*, not observation: the compact ``ModifiedOn`` and the
first eight hex characters of the content hash. That means a no-op refresh
appends a manifest row and never renames or rewrites a file, and two revisions
published in the same minute are still distinct names.

There is no live file and no archive. A revised workbook is a second file beside
its predecessor; which one is newest is a rank computed from the manifest, not a
property of the directory.
"""

from __future__ import annotations

import hashlib
import os
from datetime import UTC, date, datetime
from pathlib import Path

from loguru import logger

import config
from ingest import manifest
from ingest.grid.constants import (
    CDN_URL,
    MANIFEST,
    MODIFIED_FMT,
    REVISION_TS_FMT,
    SOURCE,
    UNKNOWN_STAMP,
)
from ingest.grid.models import CatalogueEntry, DayResult, ManifestRow


def content_hash(data: bytes) -> str:
    """Plain sha256 of the raw bytes.

    The CDN is byte-stable — two downloads of one URL return identical bytes —
    so there is no render clock or bundler artefact to blank, unlike the RSC
    shell in the IEX feed.
    """
    return hashlib.sha256(data).hexdigest()


def revision_dir(day: date) -> Path:
    """Directory holding every revision of a delivery date's workbook."""
    return config.BRONZE_DIR / SOURCE / day.strftime("%Y-%m") / day.isoformat()


def revision_path(day: date, published: datetime | None, sha256: str) -> Path:
    """``<YYYYMMDDTHHMM>_<sha8>.xls`` under the date's directory."""
    stamp = published.strftime(REVISION_TS_FMT) if published else UNKNOWN_STAMP
    return revision_dir(day) / f"{stamp}_{sha256[:8]}.xls"


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(config.REPO_ROOT))
    except ValueError:
        return str(path)


def _absolute(local_path: str) -> Path:
    """A manifest ``local_path`` (repo-relative by contract) -> absolute path."""
    candidate = Path(local_path)
    return candidate if candidate.is_absolute() else config.REPO_ROOT / candidate


def _published_ist(entry: CatalogueEntry) -> datetime | None:
    """Catalogue ``ModifiedOn`` as a naive IST datetime, or ``None`` if garbled."""
    try:
        return datetime.strptime(entry.ModifiedOn or "", MODIFIED_FMT)
    except ValueError:
        return None


def _write(path: Path, raw: bytes) -> None:
    """Write bytes atomically: a torn write is never a stored revision."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(raw)
    os.replace(tmp, path)


def store_payload(day: date, raw: bytes, *, entry: CatalogueEntry) -> DayResult:
    """Store one catalogue entry as a revision of ``day``, deduped on sha256.

    The bytes are written only when this sha is not already on disk: a
    re-listing of identical content appends a manifest row with a fresh
    ``last_ingested_at`` and leaves the file untouched. If the recorded file has
    gone missing (a hand delete, a half-restored tree), the same bytes are
    rewritten under the same identity name — identity is the sha, not the inode.
    """
    sha = content_hash(raw)
    published = _published_ist(entry)
    now = manifest.now_ist()
    rows = manifest.select(manifest.read_rows(MANIFEST), delivery_date=day.isoformat())
    stored_revision = manifest.revision_for(rows, sha)

    if stored_revision is not None:
        # Identity, not observation time: the recorded path is the name this sha
        # already has. Fall back to the computed name only if the record is bare.
        path = (
            _absolute(stored_revision.local_path)
            if stored_revision.local_path
            else revision_path(day, published or stored_revision.published_ist, sha)
        )
        first = stored_revision.first_ingested_at
        if published is None:
            published = stored_revision.published_ist
    else:
        path = revision_path(day, published, sha)
        first = now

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

    # Rank this fetch event together with everything already recorded, because a
    # later-arriving older revision renumbers the rest.
    probe = {
        "sha256": sha,
        "published_ist": manifest.format_ts(published),
        "published_source": "catalogue",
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
            title=entry.Title_,
            remote_path=entry.FilePath,
            remote_id=entry.Id,
            mime_type=entry.MimeType,
            size_kb=entry.SizeInKb,
            modified_on=entry.ModifiedOn,
            created_on=entry.CreatedOn,
            period_year=entry.PeriodYear,
            period_month=entry.PeriodMonth,
            url=CDN_URL + entry.FilePath.lstrip("/"),
            fetched_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            published_ist=manifest.format_ts(published),
            published_source="catalogue",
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
