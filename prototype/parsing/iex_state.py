import re
import sys
from pathlib import Path

import polars as pl
from loguru import logger
from selectolax.lexbor import LexborHTMLParser

# Allow ``uv run parsing/iex.py`` to import the sibling packages.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import SILVER_DIR
from ingest.iex_state import SOURCE

STATE_RE = re.compile(r"""selectpicker\('val',\s*\["([^"]+)"\]""")
COLUMNS = [
    "delivery_date",
    "time_period",
    "cleared_buy_mw",
    "cleared_sell_mw",
    "price_rs_mwh",
]


def parse_file(path: Path) -> pl.DataFrame | None:
    html = path.read_text(encoding="utf-8")
    tree = LexborHTMLParser(html)

    rows: list[list[str]] = [
        [td.text(strip=True) for td in tr.css("td")]
        for tr in tree.css("table#example tbody tr")
    ]
    rows = [r for r in rows if len(r) == len(COLUMNS)]
    if not rows:
        logger.warning("No rows in {}", path.name)
        return None

    match = STATE_RE.search(html)
    area, _, state = (match.group(1) if match else "").partition("_")

    return (
        pl.DataFrame(rows, schema=COLUMNS, orient="row")
        .with_columns(
            # pl.col("delivery_date").str.to_date("%d/%m/%Y"),
            # pl.col("cleared_buy_mw", "cleared_sell_mw", "price_rs_mwh").cast(
            #     pl.Float64
            # ),
        )
        .with_columns(
            # pl.concat_str(
            #     pl.col("delivery_date").dt.to_string("%d/%m/%Y"),
            #     pl.col("time_period").str.slice(0, 5),
            #     separator=" ",
            # )
            # .str.to_datetime("%d/%m/%Y %H:%M")
            # .alias("block_start"),
            pl.lit(area).alias("bid_area"),
            pl.lit(state).alias("state"),
            # pl.lit(path.name).alias("source_file"),
        )
    )


def silver_path() -> Path:
    return SILVER_DIR / SOURCE / "day_ahead_market_state.csv"


def write_silver(frame: pl.DataFrame) -> Path:
    path = silver_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    tmp_path = path.with_name(path.name + ".tmp")
    frame.write_csv(tmp_path)
    tmp_path.replace(path)

    logger.info(f"wrote {frame.height:,} rows to {path}")
    return path


def load_all(folder: Path) -> pl.DataFrame:
    files = sorted(Path("data/bronze/iex_state").rglob("*.html"))
    frames = [df for p in files if (df := parse_file(p)) is not None]
    logger.info("Parsed {} files", len(frames))
    return pl.concat(frames)


def main() -> None:
    # file = Path(
    #     "data/bronze/iex_state/2026-08/DAM_A1_Manipur_01-08-2026_31-08-2026.html"
    # )
    # df = parse_file(file)

    folder = Path("data/bronze/iex_state")
    df = load_all(folder)

    write_silver(df)

    print(df)


if __name__ == "__main__":
    main()
