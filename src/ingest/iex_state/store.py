"""Versioned bronze storage: live file, archive and the manifest log.

Layout::

    data/bronze/iex_state/DAM/2026-08/N3_Punjab.html
    data/bronze/iex_state/DAM/2026-08/archive/N3_Punjab/20261201T050011Z_a1b2c3d4.html
    data/bronze/iex_state/manifest.jsonl

The live file is named for the *segment, month and state*, never for the
request's date range: a range that starts mid-month still stores the whole
month, and "which file is latest" needs no lookup — for a human, for gap
detection, or for the parser.

A month still open is a work in progress, so it is rewritten in place
(``replaced``). Once the month has closed its bytes can no longer change, so the
copy being replaced is archived (``superseded``). The difference is what keeps a
35-state open month at 35 files instead of ~1 050 archived ones.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import msgspec
from loguru import logger

import config
from ingest.iex_state.constants import (
    MANIFEST,
    SEGMENT,
    SEGMENT_NAMES,
    SOURCE,
    STATES,
    TZ,
    WIRE_DATE_FMT,
    state_slug,
)
from ingest.iex_state.fetch import month_bounds
from ingest.iex_state.hashing import content_hash, sha256_hex
from ingest.iex_state.models import IngestError, ManifestRow, StateMonthResult, Status

# Newest revision and fetch time per ``(segment, month, state)``, parsed from the
# manifest once per process. Every stored key is a dict access rather than a
# rescan of the whole append-only log.
ManifestIndex = dict[tuple[str, str, str], tuple[int, str]]
_INDEX: ManifestIndex | None = None


def today_ist() -> date:
    """Today in the feed's timezone, not the machine's."""
    return datetime.now(ZoneInfo(TZ)).date()


def month_closed(month: str, today: date) -> bool:
    """True when ``today`` is past the month's last day: its page can no longer grow."""
    _, end = month_bounds(month)
    return today > end


def month_end_instant(month: str) -> datetime:
    """00:00 IST on the 1st of the following month.

    The earliest moment at which a fetch can be known to cover the whole month:
    a fetch recorded before this instant may have missed its last days.
    """
    start, _ = month_bounds(month)
    following = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return datetime.combine(following, time.min, tzinfo=ZoneInfo(TZ))


def bronze_path(month: str, state: str, segment: str = SEGMENT) -> Path:
    """Live bronze file: ``iex_state/<SEGMENT>/<YYYY-MM>/<state_slug>.html``."""
    segment_name = SEGMENT_NAMES.get(segment, segment)
    return config.BRONZE_DIR / SOURCE / segment_name / month / f"{state_slug(state)}.html"


def _relative(path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return str(path.relative_to(config.REPO_ROOT))
    except ValueError:
        return str(path)


def _file_digest(path: Path) -> str:
    """Content hash of a file already on disk.

    A hand-dropped or truncated file may not contain a complete table, so a
    plain digest of the bytes is the fallback: the archive only needs a stable
    name, not a comparison key.
    """
    raw = path.read_bytes()
    try:
        return content_hash(raw)
    except IngestError:
        return sha256_hex(raw)


def _archive_live_file(path: Path) -> Path:
    """Move the current live file under ``archive/<state_slug>/<mtimeZ>_<sha8>.html``.

    The timestamp sorts, the hash disambiguates two writes in one second, and
    the nested directory keeps the archive out of any ``<month>/*.html`` glob.
    """
    stat = path.stat()
    sha8 = _file_digest(path)[:8]
    stamp = datetime.fromtimestamp(stat.st_mtime, tz=UTC).strftime("%Y%m%dT%H%M%SZ")

    archive_dir = path.parent / "archive" / path.stem
    archive_dir.mkdir(parents=True, exist_ok=True)

    target = archive_dir / f"{stamp}_{sha8}.html"
    collision = 1
    while target.exists():
        target = archive_dir / f"{stamp}_{sha8}-{collision}.html"
        collision += 1

    os.replace(path, target)
    return target


def manifest_index() -> ManifestIndex:
    """Newest ``revision`` and ``fetched_at`` per key, parsed once per process.

    The newest ``fetched_at`` is what sync reads for staleness — it is the
    record of when a state-month was actually asked for. The live file's mtime
    is not: a ``cp``, a restore or a worktree checkout rewrites it to "now".
    """
    global _INDEX
    if _INDEX is not None:
        return _INDEX

    index: ManifestIndex = {}
    if MANIFEST.is_file():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            key = (row.get("segment"), row.get("month"), row.get("state"))
            if not all(isinstance(part, str) and part for part in key):
                continue
            revision = int(row.get("revision") or 0)
            fetched_at = str(row.get("fetched_at") or "")
            prior_revision, prior_fetched = index.get(key, (0, ""))
            index[key] = (max(prior_revision, revision), max(prior_fetched, fetched_at))

    _INDEX = index
    return _INDEX


def _append_manifest(row: ManifestRow) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("ab") as handle:
        handle.write(msgspec.json.encode(row) + b"\n")

    index = manifest_index()
    key = (row.segment, row.month, row.state)
    revision, fetched_at = index.get(key, (0, ""))
    index[key] = (max(revision, row.revision), max(fetched_at, row.fetched_at))


def store_payload(
    month: str,
    state: str,
    raw: bytes,
    *,
    url: str,
    today: date | None = None,
) -> StateMonthResult:
    """Write the fetched bytes, versioning them against the live file on disk.

    Hashing the live file (rather than the manifest) means a hand-dropped or
    truncated file is still handled: identical content is a no-op, different
    content is archived — if the month has closed — before it is replaced.

    The revision comes from the manifest index, so it counts every recorded
    change for the key even when the live file has since been deleted.
    """
    path = bronze_path(month, state)
    label = STATES.get(state, state)
    payload_sha = content_hash(raw)

    live_present = path.is_file() and path.stat().st_size > 0
    live_sha: str | None = None
    if live_present:
        try:
            live_sha = content_hash(path.read_bytes())
        except IngestError:
            live_sha = None

    revision = manifest_index().get((SEGMENT, month, state), (0, ""))[0]
    archive_path: Path | None = None

    if live_present and live_sha == payload_sha:
        status: Status = "unchanged"
        revision = revision or 1
        logger.debug(f"{month} {state}: unchanged ({payload_sha[:8]})")
    else:
        revision += 1

        tmp_path = path.with_name(path.name + ".tmp")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_bytes(raw)

        if live_present:
            if month_closed(month, today or today_ist()):
                status = "superseded"
                archive_path = _archive_live_file(path)
            else:
                status = "replaced"
        else:
            status = "written"

        os.replace(tmp_path, path)

        log = logger.warning if status == "superseded" else logger.debug
        log(
            f"{month} {state}: {status} {_relative(path)} "
            f"({len(raw):,} bytes, revision {revision})"
        )

    start, end = month_bounds(month)
    _append_manifest(
        ManifestRow(
            segment=SEGMENT,
            state=state,
            state_label=label,
            month=month,
            from_date=start.strftime(WIRE_DATE_FMT),
            to_date=end.strftime(WIRE_DATE_FMT),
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

    return StateMonthResult(
        segment=SEGMENT,
        month=month,
        state=state,
        state_label=label,
        status=status,
        path=path,
        revision=revision,
        sha256=payload_sha,
        size=len(raw),
        archive_path=archive_path,
    )
