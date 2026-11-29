"""Versioned bronze storage: live file, archive and the manifest log.

Layout::

    data/bronze/grid/2026-08/2026-08-01.xls
    data/bronze/grid/2026-08/archive/2026-08-01/20260802T050011Z_a1b2c3d4.xls
    data/bronze/grid/manifest.jsonl

The live file is named for the *delivery date* and always unsuffixed, never for
the remote basename: the publisher names revisions separately, bronze does not
mirror it. "Which file is latest" therefore needs no lookup — for a human, for
gap detection, or for the parser. Provenance (remote path, id, publish time)
survives in the manifest.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, date, datetime
from pathlib import Path

import msgspec
from loguru import logger

import config
from ingest.grid.constants import CDN_URL, MANIFEST, SOURCE
from ingest.grid.models import CatalogueEntry, DayResult, ManifestRow, Status


def content_hash(data: bytes) -> str:
    """Plain sha256 of the raw bytes.

    The CDN is byte-stable — two downloads of one URL return identical bytes —
    so there is no render clock or bundler artefact to blank, unlike the RSC
    shell in the IEX feed.
    """
    return hashlib.sha256(data).hexdigest()


def bronze_path(day: date) -> Path:
    """Live bronze file for a delivery date: ``grid/YYYY-MM/YYYY-MM-DD.xls``."""
    return config.BRONZE_DIR / SOURCE / day.strftime("%Y-%m") / f"{day.isoformat()}.xls"


def _relative(path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return str(path.relative_to(config.REPO_ROOT))
    except ValueError:
        return str(path)


def _archive_live_file(path: Path) -> Path:
    """Move the current live file under ``archive/<date>/<mtimeZ>_<sha8>.xls``.

    The timestamp sorts and the hash disambiguates two writes in one second; the
    nested directory keeps the archive out of any ``<month>/*.xls`` glob.
    """
    stat = path.stat()
    sha8 = content_hash(path.read_bytes())[:8]
    stamp = datetime.fromtimestamp(stat.st_mtime, tz=UTC).strftime("%Y%m%dT%H%M%SZ")

    archive_dir = path.parent / "archive" / path.stem
    archive_dir.mkdir(parents=True, exist_ok=True)

    target = archive_dir / f"{stamp}_{sha8}.xls"
    collision = 1
    while target.exists():
        target = archive_dir / f"{stamp}_{sha8}-{collision}.xls"
        collision += 1

    os.replace(path, target)
    return target


def _last_revision(day: date) -> int:
    """Highest revision already recorded for this delivery date."""
    if not MANIFEST.is_file():
        return 0

    revision = 0
    key = day.isoformat()
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("delivery_date") == key:
            revision = max(revision, int(row.get("revision") or 0))
    return revision


def _append_manifest(row: ManifestRow) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("ab") as handle:
        handle.write(msgspec.json.encode(row) + b"\n")


def store_payload(day: date, raw: bytes, *, entry: CatalogueEntry) -> DayResult:
    """Write the fetched bytes, versioning them against the live file on disk.

    Hashing the live file (rather than the manifest) means a hand-dropped or
    truncated file is still handled: identical content is a no-op, different
    content is archived before it is replaced.
    """
    path = bronze_path(day)
    payload_sha = content_hash(raw)

    live_sha: str | None = None
    if path.is_file() and path.stat().st_size > 0:
        live_sha = content_hash(path.read_bytes())

    revision = _last_revision(day)
    archive_path: Path | None = None

    if live_sha == payload_sha:
        status: Status = "unchanged"
        revision = revision or 1
        logger.debug(f"{day.isoformat()}: unchanged ({payload_sha[:8]})")
    else:
        status = "superseded" if live_sha is not None else "written"
        revision += 1

        tmp_path = path.with_name(path.name + ".tmp")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_bytes(raw)
        if live_sha is not None:
            archive_path = _archive_live_file(path)
        os.replace(tmp_path, path)

        log = logger.warning if status == "superseded" else logger.debug
        log(
            f"{day.isoformat()}: {status} {_relative(path)} "
            f"({len(raw):,} bytes, revision {revision})"
        )

    _append_manifest(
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
            bytes=len(raw),
            sha256=payload_sha,
            revision=revision,
            local_path=_relative(path),
            status=status,
            archive_path=_relative(archive_path) or None,
        )
    )

    return DayResult(
        delivery_date=day,
        status=status,
        path=path,
        revision=revision,
        sha256=payload_sha,
        size=len(raw),
        archive_path=archive_path,
    )
