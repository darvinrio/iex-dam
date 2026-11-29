"""Versioned bronze storage: live file, archive and the manifest log.

Layout::

    data/bronze/iex/2026-08/2026-08-01.rsc
    data/bronze/iex/2026-08/archive/2026-08-01/20260801T143012Z_a1b2c3d4.rsc
    data/bronze/iex/manifest.jsonl

The live file name is derived from the delivery date, never from the query
string, and is always unsuffixed: "which file is latest" needs no lookup.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from pathlib import Path

import msgspec
from loguru import logger

import config
from ingest.iex.constants import (
    DP,
    INTERVAL,
    MANIFEST,
    URL_DATE_FMT,
)
from ingest.iex.hashing import content_hash
from ingest.iex.models import DayResult, ManifestRow, Status


def bronze_path(day: date) -> Path:
    """Live bronze file for a delivery date: ``iex/YYYY-MM/YYYY-MM-DD.rsc``."""
    return config.BRONZE_DIR / "iex" / day.strftime("%Y-%m") / f"{day.isoformat()}.rsc"


def _relative(path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return str(path.relative_to(config.REPO_ROOT))
    except ValueError:
        return str(path)


def _archive_live_file(path: Path) -> Path:
    """Move the current live file under ``archive/<date>/<mtimeZ>_<sha8>.rsc``."""
    stat = path.stat()
    sha8 = content_hash(path.read_bytes())[:8]
    stamp = datetime.fromtimestamp(stat.st_mtime, tz=UTC).strftime("%Y%m%dT%H%M%SZ")

    archive_dir = path.parent / "archive" / path.stem
    archive_dir.mkdir(parents=True, exist_ok=True)

    target = archive_dir / f"{stamp}_{sha8}.rsc"
    collision = 1
    while target.exists():
        target = archive_dir / f"{stamp}_{sha8}-{collision}.rsc"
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


def store_payload(day: date, raw: bytes, *, url: str) -> DayResult:
    """Write the fetched bytes, versioning them against the live file on disk.

    Hashing the live file (rather than the manifest) means a hand-dropped file is
    still handled: identical content is a no-op, different content is archived
    before it is replaced.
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
            from_date=day.strftime(URL_DATE_FMT),
            to_date=day.strftime(URL_DATE_FMT),
            interval=INTERVAL,
            dp=DP,
            url=url,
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
