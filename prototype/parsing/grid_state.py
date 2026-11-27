"""Parse GRID-INDIA NLDC daily reports (MOP_E) into state silver.

Section C lists each state/UT/consumer with six power-supply metrics. The
in-file region label sits mid-block (on the block's centre row), so it cannot be
forward-filled; ``region`` is attached from a constant map instead.

Usage:
    uv run parsing/grid_state.py
"""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

import polars as pl
import xlrd as xl
from loguru import logger

# Allow ``uv run parsing/grid_state.py`` to import the sibling packages.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import BRONZE_DIR, SILVER_DIR
from ingest.grid import SOURCE

STATE_REGION = {
    "Punjab": "NR",
    "Haryana": "NR",
    "Rajasthan": "NR",
    "Delhi": "NR",
    "UP": "NR",
    "Uttarakhand": "NR",
    "HP": "NR",
    "J&K(UT) & Ladakh(UT)": "NR",
    "Chandigarh": "NR",
    "Railways_NR ISTS": "NR",
    "Bulk Consumer_NR ISTS": "NR",
    "Chhattisgarh": "WR",
    "Gujarat": "WR",
    "MP": "WR",
    "Maharashtra": "WR",
    "Goa": "WR",
    "DNHDDPDCL": "WR",
    "AMNSIL": "WR",
    "BALCO": "WR",
    "RIL JAMNAGAR": "WR",
    "RIL Jamnagar": "WR",
    "Bulk Consumer_WR ISTS": "WR",
    "Andhra Pradesh": "SR",
    "Telangana": "SR",
    "Karnataka": "SR",
    "Kerala": "SR",
    "Tamil Nadu": "SR",
    "Puducherry": "SR",
    "Bulk Consumer_SR ISTS": "SR",
    "Bihar": "ER",
    "DVC": "ER",
    "Jharkhand": "ER",
    "Odisha": "ER",
    "West Bengal": "ER",
    "Sikkim": "ER",
    "Railways_ER ISTS": "ER",
    "Bulk Consumer_ER ISTS": "ER",
    "Arunachal Pradesh": "NER",
    "Assam": "NER",
    "Manipur": "NER",
    "Meghalaya": "NER",
    "Mizoram": "NER",
    "Nagaland": "NER",
    "Tripura": "NER",
    "Bulk Consumer_NER ISTS": "NER",
}
METRICS = [
    "max_demand_met_mw",
    "max_demand_shortage_mw",
    "energy_met_mu",
    "drawal_schedule_mu",
    "od_ud_mu",
    "energy_shortage_mu",
]
COLUMNS = ["delivery_date", "region", "state", *METRICS]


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
    # state block always starts at the same filtered index (row 18).
    block = (
        pl.DataFrame(rows, orient="row")
        .filter(~pl.all_horizontal(pl.all() == ""))
        .slice(18, 41)
        .drop("column_0", "column_7")  # region (mid-block) and "a/ -b" OD/UD
    )
    block.columns = ["state", *METRICS]

    return (
        block.filter(pl.col("state") != "")
        .with_columns(
            pl.col("state").replace_strict(STATE_REGION, default=None).alias("region"),
            pl.lit(delivery_date).alias("delivery_date"),
        )
        .select(COLUMNS)
        .with_columns(pl.col(METRICS).cast(pl.Float64, strict=False))
    )


def load_all(folder: Path) -> pl.DataFrame:
    frames = [
        parse_file(path, day) for day, path in sorted(files_by_date(folder).items())
    ]
    return pl.concat(frames).sort("delivery_date", "region", "state")


def silver_path() -> Path:
    return SILVER_DIR / SOURCE / "day_ahead_demand_state.csv"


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
