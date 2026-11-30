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

We use D-1 DAM data, since at 11 AM, we only have D-1 clearing price and cleared volumes. 
We use D-2 Energy data, since at 11 AM, we only have the previous day's values.

## Data Sources:

1. IEX Market Data - [IEX Data](https://www.iexindia.com/market-data/day-ahead-market/market-snapshot)
    - We grab national level, 15 minute granualar Clearing Price, Clearing Volume
    - The data is scraped as a `.rsc`(React Server Component) from the API powering the website
    - The `.rsc` contains a content JSON, which stores the data
    - Volume is in MW, and it need to be multiplied by 4 to get MWh (Power is steady through 15 minutes)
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
