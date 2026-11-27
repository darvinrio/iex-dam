from datetime import date, datetime
from pathlib import Path

import polars as pl
import xlrd as xl
from loguru import logger

# file = "data/bronze/grid/2026-08/01.08.26_NLDC_PSP_136.xls"
# wb = xl.open_workbook_xls(file)
# assert "MOP_E" in wb.sheet_names()
# mop_sheet = wb.sheet_by_name("MOP_E")

xls_list = sorted(Path("data/bronze/grid").rglob("*.xls"))
logger.info(f"total files {len(xls_list)}")

mop_e_miss = []
mop_e_miss_count = 0

len_miss = []
len_miss_count = 0

# structure checking
# structure_map = [
#     # row, col, expected string
#     [2, 0, "Report for previous day"],
#     # [5, 0, "Demand Met during Evening Peak hrs(MW) (at 20:00 hrs; from RLDCs)"],
#     [7, 0, "Energy Met (MU)"],
#     [11, 0, "Energy Shortage (MU)"],
#     [16, 0, "All India"],
# ]
#
# structure_miss = [[]] * len(structure_map)
# structure_miss_count = [0] * len(structure_map)

for file in xls_list:
    wb = xl.open_workbook_xls(file)
    # logger.debug(file.name)
    if not ("MOP_E" in wb.sheet_names()):
        # mop_e_miss.append(file.name)
        mop_e_miss_count += 1
    mop_sheet = wb.sheet_by_name("MOP_E")

    file_date_str = file.name.split("_")[0]
    file_date = datetime.strptime(file_date_str, "%d.%m.%y").date()
    row_adjust = 1 if file_date >= date(2026, 10, 2) else 0

    rows_list = []
    for row_idx in range(mop_sheet.nrows):
        rows_list.append([str(cell) for cell in mop_sheet.row_values(row_idx)])
    df = pl.DataFrame(rows_list, orient="row")

    # expect 95 rows with data
    df = df.filter(~pl.all_horizontal(pl.all() == ""))

    df_height = df.height
    if not (df_height == 95 or df_height == 87):
        # after oct we have some extra end of doc notes
        len_miss_count += 1
        logger.error(f"<{df_height}> not matching expected height in <{file.name}>")

    # state data
    state_breakdown_df = df.slice(18, 41).drop("column_0", "column_7")
    # column 0 is region, we get it from a constant map
    #
    state_breakdown_df.columns = [
        "state",
        "day_max_demand_mw",
        "day_max_demand_shortage_mw",
        "energy_met_mu",
        "drawal_schedule_mu",
        "od_ud_mu",
        # "max_od_mw",
        "shortage_mu",
    ]

    total_breakdown_df = df.slice(3, 9).drop("column_1", "column_8")
    total_breakdown_df.columns = ["metric", "NR", "WR", "SR", "ER", "NER", "ALL"]
    total_breakdown_df = total_breakdown_df.transpose(
        include_header=True, column_names="metric"
    )
    logger.info(total_breakdown_df)

    break

    # for idx, (row, col, expected_string) in enumerate(structure_map):
    #     cell_value = mop_sheet.cell_value(row + row_adjust, col)
    #     if cell_value != expected_string:
    #         # structure_miss[idx].append(file.name)
    #         structure_miss_count[idx] = structure_miss_count[idx] + 1
    #         logger.error(
    #             f"<{cell_value}> not matching <{expected_string}> in <{file.name}>"
    #         )
    #         break

logger.info("mop_e_miss_count")
logger.info(mop_e_miss_count)
logger.info("####################")
logger.info("len_miss_count")
logger.info(len_miss_count)

# for row_idx in range(mop_sheet.nrows):
#     print(mop_sheet.row_values(row_idx))
