# IEX Forecasting DAM

We aim to build a feature set table to predict National Clearing Price for Electricity Markets using DAM and GRID.

## Understanding DAM 

`Day Ahead Markets` are markets for trading Spot Electricity, 1 day ahead of the generation and delivery.
Its traded on 15 minute zones, and grouped in regional zones. 
Each zones, have sellers and bidders whos blind asks and bids are cleared at an algorithmic price, `Market Clearing Price`.

The timeline of DAMs:
- Previous day 10AM to 11AM - Receive Bids and Asks
- Previous day 11AM to 1PM - Report Obligations to bidders and sellers
- On the day - Physical electricity provided to bidders
- Next day - Audit of previous day settlements, with any revisions. 

So for a DAM of day D
- Trading and Obligations happen on D-1
- Settlement on D
- Reconcilation and Audit on D+1

DAM data for the next day and historical data is available in [IEX Data](https://www.iexindia.com/market-data/day-ahead-market/market-snapshot)

## Features

Selected Label:
* National Clearing Price

Selected features
* D-1 Clearing Price
* D-1 Cleared Volume
* D-1 State Clearing Price
* D-1 State Bid Volume
* D-1 State Sell Volume
* D-2 Energy Met
* D-2 Energy Shortage
* D-2 Energy requirement

We use D-1 DAM data, since at 11 AM on day D-1 we only have D-1 clearing price and cleared volumes. 
We use D-2 Energy data, since at 11 AM on day D-1 we only have the previous day's values.

## Running locally

Requires `uv` and `just`. Once per checkout (`dbt/dbt_packages/` is gitignored):

```sh
just dbt-deps        # creates data/silver_gold, syncs the dbt venv, fetches dbt_utils
```

Then seed the whole local lake for the default Aug–Oct window:

```sh
just seed                        # 2026-08-01 .. 2026-10-31
just seed 2026-09-01 2026-09-30  # explicit window
```

`just seed` (`scripts/seed.sh`) runs ingest -> parse -> `dbt build` in dependency order,
gap-driven, so a re-run is a fast no-op: nothing is refetched, no file is rewritten.
Each step appends to `logs/seed-<utc>.log` (newest 30 kept) and the run ends with a
step/status/seconds summary. The run takes `logs/.seed.lock`, so two seeds cannot race.
`dbt build` is invoked with `--exclude tag:gap`, since the pipeline deliberately leaves
one GRID hole (2026-10-06) and an unfiltered build can never go green. A daily cron line
lives in `scripts/seed.sh`.

Individual stages are addressable too: `just iex-ingest`, `just iex-state-parse`,
`just dbt-build`, and so on.

## Data Sources:

1. IEX Market Data - [IEX Data](https://www.iexindia.com/market-data/day-ahead-market/market-snapshot)
    - We grab national level, 15 minute granualar Clearing Price, Clearing Volume
    - The data is scraped as a `.rsc`(React Server Component) from the API powering the website
    - The `.rsc` contains a content JSON, which stores the data
    - Volume is in MW, and it need to be multiplied by 0.25 to get MWh (Power is steady through 15 minutes)
2. IEX Market Data State breakdown - [IEX RTM Price](https://iexrtmprice.com/DSM_Data/)
    - We grab state level, 15 minute granular Clearing Price, Cleared Buy, Cleared Sell
    - The data is scraped as `.html` as the web page can be pulled with the data as table
    - Volume is once again in MW, and its multiplied by 4 to get MWh
3. GRID Daily Report - [Grid Daily PSP report](https://grid-india.in/en/reports/daily-psp-report)
    - Previous days Energy demand and supply is audited reconciled and published as report
    - We grab, state level, daily Energy Met and Energy Shortfall
    - Data is available as `.xls`, from CDN
    - Energy Met and Energy Shortfall are in MU, so multiplied by 1000 to get MWh

## Architecture:

```mermaid
flowchart TB
    xls["Grid: XLS"] -->|ingest/grid| b_xls[("bronze/<br/>grid")]
    html["IEX State: HTML"] -->|ingest/iex_state| b_html[("bronze/<br/>iex_state")]
    rsc["IEX: RSC"] -->|ingest/iex| b_rsc[("bronze/<br/>iex")]

    b_xls -->|"parse/grid <br>(using xlrd)"| p_xls[("silver_staging/<br/>grid")]
    b_html -->|"parse/iex_state <br>(using selectolax)"| p_html[("silver_staging/<br/>iex_state")]
    b_rsc -->|parse/iex| p_rsc[("silver_staging/<br/>iex")]

    p_xls -->|"normalize,<br> tests"| s_xls[("dbt/silver/<br>grid")]
    p_html -->|"normalize,<br> tests"| s_html[("dbt/silver/<br>iex_state")]
    p_rsc -->|"normalize,<br> tests"| s_rsc[("dbt/silver/<br>iex")]
    
    s_xls -->|"combine features"| gold[("dbt/gold/mcp")]
    s_html -->|"combine features"| gold[("dbt/gold/mcp")]
    s_rsc -->|"combine features"| gold[("dbt/gold/mcp")]

    classDef python fill:#3776ab,stroke:#1e4f78,color:#fff
    classDef dbt fill:#ff694b,stroke:#b8412a,color:#fff
    class b_xls,b_html,b_rsc,stg python
    class silver,gold dbt
```

## Choices

- Data Sources:
    - `.xls` for GRID over `.pdf` since xls is easier to parse
    - `.rsc` over `.pdf` 
      1. `rsc` can be pulled programmatically, `pdf` downloads are manual
      2. has the data already parsed into a JSON, which most dataframes can handle
    - `html` over `.xls` since `html` can be pulled programmatically, `xls` downloads are manual
- We retain revised data. 
    - Both IEX data and GRID data are subject to revision time buffers.
    - GRID has an append log, where historical revisions can be fetched
    - IEX only has final data historically, and MCV can update as the data is revised for various reasons
- All bronze files are stored as it is. 
    - To differentiate between two versions, we hash the contents.
    - The contents to be hashed vary based on the file
    - GRID `.xls` - the entire file is hashed, as reports published are not editable and revised reports and new reports
    - IEX `.rsc` - only the json component is hashed, since the rsc contains timestamp and other signature components, that vary every pull, even if content is same
    - IEX State `html` - only table component is hashed, since html contains signature components, that change every pull
    - GRID and IEX are stored as daily
    - IEX State is stored monthly - Daily pull would result in a large number of html files (30 * 35) for a single month, half of which is html boiler plate. Moreover, the api has a 1 to 1.5s consistent response latency. So a script would take around an hours for a pull of 3 months worth of daily data
- Ingest automatically detects missing files, i.e daily or monthly gaps and tries to fill them. 
- Ingest only detects revisions when `--refresh` is passed, or the ingestion is within the buffer period passed as `--tail`. `tail` is set to default 3 days, so last 3 days of data is always checked for revisions. 
- Hash comparisons allow revisions to supersede. `--refresh` and `--tail` all ways pull new data. but a new file is appended, only when the content changes, and thus the content hash changes.
- Ingestion data is stored as a `manifest` which flows downstream, carrying `sha256, first_ingested_at, last_ingested_at, published_ist, published_source, revision`
- Parsing converts all files to parquets on a daily granularity. This allows DBT to auto concatenate the parquet files while setting source up.
- Parsing doesnt validate. A intra day gap, or empty file gets parsed as it is to the parquet file. DBT flags gaps.
- DBT chosen for post parsing analytics engineering, since all processing is SQL and has a strong suit of default tests.
- DuckDB is lightweight, and has a inbuilt SQL UI to quickly run queries
- DBT Silver layer performs first level of transformations, standardizing timestamps and state aliases.
- DBT Silver layer checks for expected row counts, missing gaps in 15 minute or daily data, missing state aliases
- All timestamps are in IST. Timezone is stripped to remove confusion.
- DBT Gold layer combines tables from DBT Silver to prepare Feature set. Every feature is cut at the D-1 11:00 IST gate (`published_ist` decides which revision is visible), never by `is_latest_revision`.
- All Energy units are standardized to `MWh` 
  - 1MU = 1000 MWh 
  - 1 MW in 15 min range = 0.25 MWh
- `Energy Required` is computed as `Energy Met + Energy shortfall` - This is reviewed by summing `Energy Met + Energy shortfall` on a monthly timeframe, and comparing it with Grid Monthly report. Comparison suggests, [Energy required calculation matches the explicity Energy required value in the Monthly Report, when accounted for rounding. However, certain states like Assam have double the expected value on August. Currently this is ignored for simplicity sake](docs/ai_report/energy_requirement_reconciliation.md)
- Published timestamp act as gate for which revision is used for building features. 
- Every silver model has the following metadata to trackback the values
  ```sql
    source_file,
    published_ist,
    published_source,
    revision,
    first_ingested_at,
    last_ingested_at,
    sha256,
    is_latest_revision
  ```
- Feature combination is done such as (psuedocode):
    ```sql
    IEX_DAM i join GRID g 
        -- GRID settlements from 2 days ago as feature
        on i.date=g.date+2 
        and i.date-1>g.published_at
    IEX_DAM i join IEX_DAM i_prev 
        -- previous day DAM as feature
        on i.date = i_prev.date+1 
        and i.date-1>is_prev.published_at
    IEX_DAM i join IEX_STATE is_prev 
        -- previous day DAM for states as feature
        on i.date = is_prev.date+1 
        and i.date-1>is_prev.published_at
    ```
    eg: 
    Label: 30th Nov DAM
    Features: at time of Nov 29th 11AM
        1. 29th Nov DAM - available from Nov 28th
        2. 28th Grid - available on Nov 29th morning
- 92 days of data (Aug 31, Sep 30, Oct 31) -> 8832 rows in the features table. Energy data for the full 92 days was pulled. 

## Gaps
* GRID data contains entities like Jamnagar. I havent handled how these instituitions are supposed to look like in GRID data. They exist in GRID data, but are not utilized downstream
* New file containing Empty data, supersedes previous file with data
* Changes to GRID report, will break pipeline and will require manual intervention
* Historical data for DAM published timing are not available. So the model assumes DAM is available by D-1 11:00 IST, and uses `published_ist <= delivery_date - 1 day + 11 hours` as the gate.


## Feature table

`just seed` materialises one table, `gold_mcp_features`
(`dbt/models/gold/gold_mcp_features.sql`), in `data/silver_gold/iex.duckdb`.
Grain is one row per `(delivery_date, time_period)` — 96 blocks x 92 dates = 8 832 rows.
The label is day D; every feature is cut at the D-1 11:00 IST gate (`decided_at_ist`)
by `published_ist`, never by `is_latest_revision`.

| Group | Columns | Definition |
| --- | --- | --- |
| Spine | `delivery_date` DATE, `time_period` VARCHAR, `interval_start_ist` TIMESTAMP, `period_index` INTEGER | Target day D and its 15-minute block (`HH:MM-HH:MM`, index 1–96, 1 = `00:00-00:15`). Every feature joins on this key, never on nearest timestamp or row order. |
| Label | `mcv_mwh`, `mcp_rs_mwh`, `is_capped` | Day-D national market clearing volume (MWh) and price (Rs/MWh — the target), plus `mcp_rs_mwh >= 10000`, the IEX cap hit by ~46 % of blocks. `mcv_mwh` is a label companion, published at D-1 13:00, so it is not usable as a feature. |
| National D-1 | `national_mcv_d1_mwh`, `national_mcp_d1_rs_mwh` | Same block on reference day D-1; the strongest predictor of day-D price. |
| State D-1 | `{tamil_nadu,kerala,karnataka}_{price_d1_rs_mwh,buy_d1_mwh,sell_d1_mwh}` | 9 columns: IEX state DSM clearing price and cleared buy/sell volume for D-1, same block. |
| Grid D-2 | `{tamil_nadu,kerala,karnataka}_{energy_met_d2_mwh,energy_required_d2_mwh,energy_shortage_d2_mwh}` | 9 columns from the GRID PSP report for D-2. Daily quantities broadcast verbatim over the day's 96 blocks. `energy_required` is derived (`energy_met + energy_shortage`); GRID publishes no such column. |
| Audit and flags | `decided_at_ist`, `grid_date_d2`, `grid_published_ist`, `is_grid_available`, `is_complete` | The as-of gate (`delivery_date - 1 day + 11 hours`), the GRID reference day (`delivery_date - 2`), the publish instant of the GRID revision actually used, and two booleans: was that revision knowable at the gate, and is every label + feature column present. |

Naming is mechanical: `_d1` / `_d2` is the reference-day lag, `_rs_mwh` is a price,
`_mwh` is an energy or volume quantity, and the state or `national_` prefix is the source.

Caveats this table carries: the three state price columns are collinear with each other
and equal the national MCP in ~92 % of blocks, so they contribute only through `buy` /
`sell` volumes and GRID. Rows are never dropped — a missing source leaves NULLs and
`is_complete` FALSE (30 of 92 dates, 2 880 rows: the two burn-in dates plus 28 whose GRID
D-2 page published after the gate). `is_complete` is intentionally not pinned to a row
count by a test; training selects on it while serving keeps full parity.
