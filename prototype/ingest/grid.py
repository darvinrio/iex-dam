"""Pull GRID-INDIA NLDC daily power supply position reports (xls) into bronze.

The workbook carries five sheets (MOP_E, MOP_E1, IR-Line, CrossBorder, TimeSeries);
parsing happens elsewhere. Raw bytes are stored verbatim and recorded in an
append-only manifest so revised files stay traceable.

Usage:
    uv run ingest/grid.py       # default 90-day window
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
from loguru import logger

# Allow ``uv run ingest/grid.py`` to import the sibling ``common`` module.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import BRONZE_DIR

SOURCE = "grid"
API_URL = "https://webapi.grid-india.in/api/v1/file"
CDN_URL = "https://webcdn.grid-india.in/"
FILE_TYPE = "DAILY_PSP_REPORT"
XLS_MIME = "application/vnd.ms-excel"
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
    "Origin": "https://grid-india.in",
    "Referer": "https://grid-india.in/",
}
DATE_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{2})")
MANIFEST_FIELDS = (
    "Id",
    "PeriodYear",
    "PeriodMonth",
    "Title_",
    "FilePath",
    "MimeType",
    "SizeInKb",
    "Field1",
    "Field2",
    "CreatedOn",
    "ModifiedOn",
)
DELAY_SECONDS = 1.0
MANIFEST = BRONZE_DIR / SOURCE / "manifest.jsonl"


def fy(d: date) -> str:
    """Financial year label for a report date: Apr-Mar.

    ``2026-11-24`` -> ``"2026-27"``, ``2026-03-31`` -> ``"2025-26"``.
    """
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{str(start + 1)[2:]}"


def report_date(entry: dict) -> date:
    """Report (delivery) date from ``Title_``.

    The field is dirty: it sometimes carries ``.pdf`` / ``.PDF`` or a trailing
    space, so match the leading ``dd.mm.yy`` instead of splitting on ``_``.
    """
    match = DATE_RE.match(entry["Title_"])
    if match is None:
        raise ValueError(f"no date in title {entry['Title_']!r}")
    day, month, year = match.groups()
    return date(2000 + int(year), int(month), int(day))


def list_files(fy_label: str) -> list[dict]:
    """Every file GRID-INDIA lists for a financial year.

    ``_month`` "00" means the whole year, so one request covers Apr-Mar.
    """
    response = httpx.post(
        API_URL,
        headers=HEADERS,
        json={
            "_source": "GRDW",
            "_type": FILE_TYPE,
            "_fileDate": fy_label,
            "_month": "00",
        },
        timeout=60.0,
    )
    response.raise_for_status()
    return response.json().get("retData") or []


def bronze_path(entry: dict) -> Path:
    """Bronze path for one remote file.

    The CDN basename is kept as-is: revised files are published under a new
    ``..._269_611.xls`` name while the original ``..._269.xls`` stays live, so
    both versions land side by side.
    """
    name = Path(entry["FilePath"]).name
    return BRONZE_DIR / SOURCE / f"{report_date(entry):%Y-%m}" / name


def manifest_keys() -> set[tuple[int, str]]:
    """``(Id, FilePath)`` pairs already recorded."""
    if not MANIFEST.exists():
        return set()

    with MANIFEST.open() as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    return {(row["Id"], row["FilePath"]) for row in rows}


def append_manifest(entry: dict, content: bytes, path: Path) -> None:
    row = {field: entry.get(field) for field in MANIFEST_FIELDS}
    row |= {
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "local_path": str(path.relative_to(BRONZE_DIR.parent)),
    }

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("a") as fh:
        fh.write(json.dumps(row) + "\n")


def fetch(entry: dict, path: Path) -> bytes:
    response = httpx.get(
        CDN_URL + entry["FilePath"], timeout=60.0, follow_redirects=True
    )
    response.raise_for_status()

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_bytes(response.content)
    tmp_path.replace(path)
    return response.content


def entries_between(from_date: date, to_date: date) -> list[dict]:
    """xls entries for a report-date window, oldest first.

    One financial year can hold several report dates per title because revised
    files are listed alongside the originals, so this is not 1:1 with days.
    """
    fys = sorted({fy(from_date), fy(to_date)})
    entries = [entry for label in fys for entry in list_files(label)]

    wanted = [
        entry
        for entry in entries
        if entry["MimeType"] == XLS_MIME and from_date <= report_date(entry) <= to_date
    ]
    wanted.sort(key=report_date)
    return wanted


def pull(from_date: date, to_date: date, refresh: bool = False) -> list[Path]:
    wanted = entries_between(from_date, to_date)
    logged = manifest_keys()
    logger.info(
        f"{from_date} -> {to_date}: {len(wanted)} files, "
        f"{len({report_date(e) for e in wanted})} report days"
    )

    paths: list[Path] = []
    for index, entry in enumerate(wanted, start=1):
        path = bronze_path(entry)
        key = (entry["Id"], entry["FilePath"])

        if path.exists() and key in logged and not refresh:
            logger.info(f"[{index}/{len(wanted)}] cached {path.name}")
            paths.append(path)
            continue

        logger.info(f"[{index}/{len(wanted)}] {entry['Title_']} {path.name}")
        content = fetch(entry, path)
        append_manifest(entry, content, path)
        paths.append(path)

        if DELAY_SECONDS:
            time.sleep(DELAY_SECONDS)

    return paths


def main() -> None:
    from_date = date(2026, 8, 1)
    to_date = date(2026, 10, 31)
    refresh = False

    paths = pull(from_date, to_date, refresh=refresh)
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
