"""State-month gap detection and sync over a range of dates.

The feed's unit is a calendar month, so the range is rounded out to whole
months: a request for 2026-11-01…2026-11-03 covers all of November, and the
stored file is always the full month.

"Present" means *asked and stored*: a live bronze file exists and is not empty.
Ingest never parses the page, so a stored zero-row month still counts as present
— content quality is the parser's question.

A present state-month is still refreshed when it is **open** (the month has not
closed, so its page grows daily) or **closed but incomplete** (its last recorded
fetch predates the instant the month ended). Completeness is read from the
manifest, not the live file's inode: a ``cp`` or restore rewrites mtime but
cannot rewrite the manifest, so a half-fetched month stays stale until it is
actually completed. mtime is only the fallback for a key with no manifest row
(a hand-dropped file).
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

from loguru import logger

import config
from ingest.iex_state.constants import (
    SEGMENT,
    SEGMENT_NAMES,
    SOURCE,
    STATES,
    state_slug,
)
from ingest.iex_state.ingest import ingest_state_month
from ingest.iex_state.models import Failure, IngestError, SyncReport
from ingest.iex_state.store import (
    bronze_path,
    manifest_index,
    month_closed,
    month_end_instant,
    today_ist,
)

# Live bronze files only. The archive lives at ``<month>/archive/<state>/*.html``,
# one directory deeper, so a ``<month>/*.html`` glob cannot see it.
LIVE_NAME = re.compile(r".+\.html")

# ``state_slug`` -> form value, so a slug read off a path maps back to the key
# the manifest uses (``N1_J_K`` -> ``N1_J&K``).
STATE_BY_SLUG: dict[str, str] = {state_slug(state): state for state in STATES}


def expected_months(start: date, end: date) -> list[str]:
    """Every calendar month the range touches, inclusive, ascending."""
    if start > end:
        raise ValueError(f"start {start} is after end {end}")

    months: list[str] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + (month == 12), month % 12 + 1)
    return months


def expected_state_months(start: date, end: date) -> list[tuple[str, str]]:
    """Every ``(month, state)`` the range covers, month-major and deterministic."""
    return [
        (month, state)
        for month in expected_months(start, end)
        for state in STATES
    ]


def existing_state_months() -> set[tuple[str, str]]:
    """``(month, state_slug)`` for every non-empty live bronze file.

    A zero-byte file counts as missing: it is a failed write, not a fetch.
    Reading ``(month, slug)`` off the path excludes ``archive/`` by construction.
    """
    root = config.BRONZE_DIR / SOURCE / SEGMENT_NAMES.get(SEGMENT, SEGMENT)
    found: set[tuple[str, str]] = set()
    if not root.is_dir():
        return found

    for path in root.glob("*/*.html"):
        if not LIVE_NAME.fullmatch(path.name):
            continue
        if not path.is_file() or path.stat().st_size == 0:
            continue
        found.add((path.parent.name, path.stem))
    return found


def last_fetch_at(segment: str, month: str, state: str) -> str | None:
    """Newest ``fetched_at`` the manifest records for a key, or ``None``.

    Raises nothing: a key with no manifest row is a hand-dropped file, and its
    inode is the only record there is.
    """
    entry = manifest_index().get((segment, month, state))
    return entry[1] if entry else None


def _parse_fetched_at(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def _last_fetch_instant(month: str, state: str) -> datetime | None:
    """When this state-month was last asked for: manifest first, then mtime.

    The inode is only consulted when the key has no manifest row — otherwise a
    ``cp`` or restore that bumps mtime to "now" would hide a half-fetched month.
    """
    recorded = last_fetch_at(SEGMENT, month, state)
    if recorded:
        return _parse_fetched_at(recorded)
    path = bronze_path(month, state)
    if path.is_file():
        return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
    return None


def stale_state_months(
    start: date, end: date, *, today: date | None = None
) -> list[tuple[str, str]]:
    """Present state-months in the range that must be refreshed anyway.

    **Open** (the month has not closed) is always stale: its page grows daily.
    **Closed but incomplete** (the last fetch predates the instant the month
    ended) is stale once: the stored page cannot contain the whole month.
    """
    today = today or today_ist()
    present = existing_state_months()

    stale: list[tuple[str, str]] = []
    for month, state in expected_state_months(start, end):
        slug = state_slug(state)
        if (month, slug) not in present:
            continue
        if not month_closed(month, today):
            stale.append((month, state))
            continue
        last = _last_fetch_instant(month, state)
        if last is None or last < month_end_instant(month):
            stale.append((month, state))
    return stale


def sync(
    start: date,
    end: date,
    *,
    refresh: bool = False,
    dry_run: bool = False,
    today: date | None = None,
) -> SyncReport:
    """Fetch the missing (and stale) state-months in range, or all on refresh.

    Every state-month goes through the same one-month path, so ``--refresh``
    gets Task 1's revision rule for free: unchanged content is a no-op, changed
    content is archived before the live file is replaced. A failed state-month is
    recorded and does not stop the rest of the range.
    """
    today = today or today_ist()
    months = expected_months(start, end)
    expected = expected_state_months(start, end)
    present_set = existing_state_months()

    present = [(m, s) for (m, s) in expected if (m, state_slug(s)) in present_set]
    missing = [(m, s) for (m, s) in expected if (m, state_slug(s)) not in present_set]

    if refresh:
        targets = expected
    elif dry_run:
        targets = missing
    else:
        stale = stale_state_months(start, end, today=today)
        seen = set(missing)
        targets = missing + [target for target in stale if target not in seen]

    logger.info(
        f"{len(months)} month{'s' if len(months) != 1 else ''}, "
        f"{len(expected)} expected, {len(present)} present, {len(missing)} missing"
    )

    fetched = 0
    unchanged = 0
    failed: list[Failure] = []

    for month, state in targets:
        if dry_run:
            logger.info(f"{month} {state}: missing")
            continue
        try:
            result = ingest_state_month(month, state, today=today)
        except (IngestError, ValueError) as exc:
            logger.error(f"{month} {state}: failed — {exc}")
            failed.append(Failure(month=month, state=state, reason=str(exc)))
            continue

        if result.status == "unchanged":
            unchanged += 1
            logger.info(f"{month} {state}: unchanged")
        else:
            fetched += 1
            logger.info(f"{month} {state}: {result.status}")

    return SyncReport(
        months=len(months),
        expected=len(expected),
        present=len(present),
        missing=len(missing),
        fetched=fetched,
        unchanged=unchanged,
        failed=failed,
    )
