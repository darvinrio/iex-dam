"""The manifest as the parse layer's revision index, shared by all four trees.

Silver mirrors bronze: one parquet per stored revision, not one per key. The
candidate set therefore comes from the append-only manifest, never from a
``*/*.xls`` or ``*/*/*.html`` directory glob. A stranded file (an older revision
whose dense rank was renumbered by a late arrival) would otherwise be parsed
again and leak into the source glob.

A revision's parquet is current when both halves of its provenance match the
manifest: the content ``sha256`` (identity) and the ``last_ingested_at``
(observation). A no-op refresh moves only ``last_ingested_at``, so the same bytes
are rewritten once and then left alone.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import msgspec
import polars as pl

import config
from ingest import manifest

# The provenance columns every parsed tree carries, in parquet order. Payload
# columns and ``source_file`` precede them; ``source_file`` is built by each tree
# because only it knows which bronze file the row came from.
PROVENANCE_COLUMNS = (
    "published_ist",
    "published_source",
    "revision",
    "first_ingested_at",
    "last_ingested_at",
    "sha256",
    "source_file",
)

# Parquet key-value metadata keys. The hash and the observation together answer
# "is this revision parsed?"; either moving makes the parquet stale.
SOURCE_SHA_KEY = "source_sha256"
SOURCE_PATH_KEY = "source_path"
LAST_INGESTED_KEY = "last_ingested_at"
PARSED_AT_KEY = "parsed_at"

# Naive IST wall clocks, matching the manifest's timestamp contract.
_TIMESTAMP = pl.Datetime("us")


class RevisionPlan(msgspec.Struct, frozen=True):
    """One distinct stored revision of a key, as the manifest ranks it.

    ``published_ist`` is ``None`` only for a legacy row whose publish time could
    not be read; the parser treats that as a failure rather than inventing an
    availability instant.
    """

    sha256: str
    revision: int
    published_ist: datetime | None
    published_source: str
    first_ingested_at: datetime
    last_ingested_at: datetime
    bronze: Path


def absolute(local_path: str) -> Path:
    """A manifest ``local_path`` (repo-relative by contract) -> absolute path."""
    candidate = Path(local_path)
    return candidate if candidate.is_absolute() else config.REPO_ROOT / candidate


def relative_path(path: Path) -> str:
    """Path relative to the repo root, for provenance metadata."""
    try:
        return str(path.relative_to(config.REPO_ROOT))
    except ValueError:
        return str(path)


def plan_revisions(manifest_path: Path, **match: Any) -> list[RevisionPlan]:
    """Every distinct revision of the key selected by ``match``, dense-ranked.

    ``match`` is applied to the raw fetch events (``delivery_date=…``,
    ``segment=…, month=…, state=…``). The rank is recomputed from the full key
    every time, because a late-arriving older revision renumbers the rest.
    """
    rows = manifest.select(manifest.read_rows(manifest_path), **match)
    return [
        RevisionPlan(
            sha256=rev.sha256,
            revision=rev.revision,
            published_ist=rev.published_ist,
            published_source=rev.published_source,
            first_ingested_at=rev.first_ingested_at,
            last_ingested_at=rev.last_ingested_at,
            bronze=absolute(rev.local_path),
        )
        for rev in manifest.revisions(rows)
    ]


def stored_metadata(path: Path) -> tuple[str | None, str | None]:
    """``(sha256, last_ingested_at)`` a parquet was built from, or two ``None``."""
    try:
        metadata = pl.read_parquet_metadata(path)
    except Exception:  # corrupt/truncated parquet: treat as stale, not fatal
        return None, None
    sha = metadata.get(SOURCE_SHA_KEY)
    stamp = metadata.get(LAST_INGESTED_KEY)
    return (
        sha if isinstance(sha, str) else None,
        stamp if isinstance(stamp, str) else None,
    )


def is_current(path: Path, revision: RevisionPlan) -> bool:
    """True when this revision's parquet matches identity *and* observation."""
    if not path.is_file():
        return False
    sha, stamp = stored_metadata(path)
    return sha == revision.sha256 and stamp == manifest.format_ts(
        revision.last_ingested_at
    )


def prune(directory: Path, keep: Iterable[str]) -> list[Path]:
    """Delete parquet files in ``directory`` whose names are not in ``keep``.

    A late-arriving older revision renumbers every later dense rank, so those
    parquet names no longer exist in the manifest. Removing them keeps the
    source glob from reading a stranded revision beside its replacement.
    """
    wanted = set(keep)
    removed: list[Path] = []
    if not directory.is_dir():
        return removed
    for path in directory.glob("*.parquet"):
        if path.name in wanted:
            continue
        path.unlink()
        removed.append(path)
    return removed


def write_parquet(
    frame: pl.DataFrame,
    path: Path,
    *,
    revision: RevisionPlan,
    source_path: str,
) -> Path:
    """Write a revision's frame atomically with its provenance metadata."""
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    tmp = path.with_name(path.name + ".tmp")
    frame.write_parquet(
        tmp,
        metadata={
            SOURCE_SHA_KEY: revision.sha256,
            SOURCE_PATH_KEY: source_path,
            LAST_INGESTED_KEY: manifest.format_ts(revision.last_ingested_at),
            PARSED_AT_KEY: stamp,
        },
    )
    os.replace(tmp, path)
    return path


def provenance_columns(
    *,
    height: int,
    published_ist: datetime | Sequence[datetime],
    published_source: str,
    revision: int,
    first_ingested_at: datetime,
    last_ingested_at: datetime,
    sha256: str,
) -> dict[str, pl.Series]:
    """The six provenance columns other than ``source_file``.

    ``published_ist`` is scalar for a delivery-date revision and one value per
    row for the state-month page, whose rows each get their own synthetic
    delivery-date clock.
    """
    if isinstance(published_ist, datetime):
        stamps = [published_ist] * height
    else:
        stamps = list(published_ist)
        if len(stamps) != height:
            raise ValueError(
                f"published_ist has {len(stamps)} values for {height} rows"
            )

    return {
        "published_ist": pl.Series("published_ist", stamps, dtype=_TIMESTAMP),
        "published_source": pl.Series(
            "published_source", [published_source] * height, dtype=pl.String
        ),
        "revision": pl.Series("revision", [revision] * height, dtype=pl.Int32),
        "first_ingested_at": pl.Series(
            "first_ingested_at", [first_ingested_at] * height, dtype=_TIMESTAMP
        ),
        "last_ingested_at": pl.Series(
            "last_ingested_at", [last_ingested_at] * height, dtype=_TIMESTAMP
        ),
        "sha256": pl.Series("sha256", [sha256] * height, dtype=pl.String),
    }
