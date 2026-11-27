"""Parse GRID-INDIA NLDC daily reports (MOP_E) into zonal silver.

Section A lists eight power-supply metrics across the
``NR | WR | SR | ER | NER | TOTAL`` columns. Blocks are spliced per file,
concatenated wide, then unpivoted (regions) and pivoted (metrics) into one row
per region per delivery day.

Usage:
    uv run parsing/grid_zonal.py
"""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

import polars as pl
import xlrd as xl
from loguru import logger

# Allow ``uv run parsing/grid_zonal.py`` to import the sibling packages.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import BRONZE_DIR, SILVER_DIR
from ingest.grid import SOURCE

REGIONS = ["NR", "WR", "SR", "ER", "NER", "TOTAL"]
METRICS = [
    "demand_met_mw",
    "peak_shortage_mw",
    "energy_met_mu",
    "hydro_gen_mu",
    "wind_gen_mu",
    "solar_gen_mu",
    "energy_shortage_mu",
    "max_demand_met_mw",
]
COLUMNS = ["delivery_date", "metric", *REGIONS]


def files_by_date(folder: Path) -> dict[date, Path]:
    """One file per delivery date; revised files (``..._269_611.xls``) sort last."""
    files: dict[date, Path] = {}
    for path in sorted(folder.rglob("*.xls")):
        day = datetime.strptime(path.name.split("_")[0], "%d.%m.%y").date()
        files[day] = path
    return files


def parse_file(path: Path, delivery_date: date) -> pl.DataFrame:
    sheet = xl.open_workbook_xls(path).sheet_by_name("MOP_E")
    rows = [[str(cell).strip() for cell in sheet.row_values(r)] for r in range(sheet.nrows)]

    # Dropping fully-empty rows normalises the variable leading blanks, so the
    # metric block always starts at the same filtered index (row 3).
    block = (
        pl.DataFrame(rows, orient="row")
        .filter(~pl.all_horizontal(pl.all() == ""))
        .slice(3, len(METRICS))
        .select(pl.nth(2, 3, 4, 5, 6, 7))  # region columns only
    )
    block.columns = REGIONS

    # Metric names are assigned by row position (the in-file labels drift:
    # "Shoratge", 19:00 vs 20:00 hrs, trailing notes).
    return block.with_columns(
        pl.Series("metric", METRICS),
        pl.lit(delivery_date).alias("delivery_date"),
    ).select(COLUMNS)


def load_all(folder: Path) -> pl.DataFrame:
    frames = [
        parse_file(path, day) for day, path in sorted(files_by_date(folder).items())
    ]
    wide = pl.concat(frames).with_columns(
        pl.col(REGIONS).cast(pl.Float64, strict=False)
    )
    long = wide.unpivot(
        index=["delivery_date", "metric"], variable_name="region", value_name="value"
    )

    return (
        long.pivot(on="metric", index=["delivery_date", "region"], values="value")
        .select("delivery_date", "region", *METRICS)
        .sort("delivery_date", "region")
    )


def silver_path() -> Path:
    return SILVER_DIR / SOURCE / "day_ahead_demand_zonal.csv"


def write_silver(frame: pl.DataFrame) -> Path:
    path = silver_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    tmp_path = path.with_name(path.name + ".tmp")
    frame.write_csv(tmp_path)
    tmp_path.replace(path)

    logger.info("wrote {:,} rows to {}", frame.height, path)
    return path


def main() -> None:
    frame = load_all(BRONZE_DIR / SOURCE)
    write_silver(frame)
    print(frame)


if __name__ == "__main__":
    main()
