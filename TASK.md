# **Take-Home Assignment** 

## Task Summary
```
Building a dataset for an IEX day-ahead electricity price forecast. 
Collect 90 days of market clearing price and volume data.
Supplement it with seven days of state-level demand and supply data or weather data.
Organize it into Bronze, Silver, and Gold tables.
```

```
Assignment Description: You'll build a small data lake for forecasting the market clearing price in the Indian Energy Exchange day-ahead market, using public sources. You'll collect 90 days of 15-minute price and volume data. You'll add either seven days of state-level demand and supply data or seven days of weather data. Then you'll organise it into Bronze, Silver and Gold tables. The full brief is attached.

Time and tools: Plan on 6 to 8 hours spread over three calendar days. Work locally or on Google Colab. Manual downloads are fine. Coding agents are welcome, but please read and understand everything you submit because we'll ask you to explain your design choices in the next round.

Grading Criteria: We care less about volume and more about how you handle messy data. That includes tracing values back to their source, keeping revised files, and knowing what data was actually available at a given time. It also includes clearly stating where something is uncertain or didn't work.

How to submit:. Share a GitHub repository with a short README explaining your choices. A private repository is fine: add the GitHub user vineet-arborum as a collaborator and email the link to vineet@arborum.ai by end of day Sunday, 29 November 2026 (IST). If you can't use GitHub, a zip file is fine. If you need a short extension, please tell us before the deadline.

If your submission is selected, the next step is a technical interview that starts from your own work, followed by a research and training round and a team conversation. If anything in the brief is unclear, reply to this email and we'll try to answer within a day.
```

## Task Expanded 

We want to forecast the **market clearing price (MCP)** in the Indian Energy Exchange (IEX) **DayAhead Market (DAM)** . You’ll build a small data lake for the forecast, then use it to forecast the MCP. 

**Parts A and B** are the take-home and the basis for Interview 1. Plan to spend **6–8 hours over three calendar days** on them. Work locally (or on google colab) and use public sources. Manual downloads are fine. **Part C** is the working session in Interview 2. We’ll provide the starter and compute for that session. 

## **Part A · Collect 90 days of IEX MCP and MCV** 

Collect both market clearing price (MCP) and market clearing volume (MCV) for **90 consecutive delivery days** at the **national (all-India) level** for the IEX Day-Ahead Market. If area-level data is available, collect it for the same dates and identify each area. 

Keep the original 15-minute intervals. There are **96 intervals per day** (24 hours × 4 intervals per hour), so a complete 90-day national series has **8,640 intervals** (90 × 96). Each interval should have both an MCP and an MCV value. Flag missing values and missing or duplicate intervals in each series. 

[IEX Day-Ahead Market Snapshot](https://www.iexindia.com/market-data/day-ahead-market/market-snapshot)

## **Part B · Choose one additional input** 

Use seven consecutive days within your 90-day IEX window. Choose one option below. 

### **Option 1: State-level demand and supply** 

Choose three Indian states and collect **seven days of daily electricity data** for each. For each state and date, record: 

- **Energy required** — how much electricity the state needed over the day, as reported by the source. 

- **Energy supplied** — how much electricity was actually supplied over the day. A report may call this _energy met_ or _availability_ . Check what the report means before using the figure. 

- **Energy shortfall** — how much of the reported requirement went unmet. Keep the reported shortfall, where available, and calculate a separate value by subtracting energy supplied from energy required. 

When more than one public source or report type covers the same state and date, compare the figures and explain which values were used and why. Keep the original figures and units, then convert them to a common unit for comparison. 

These are daily totals for **energy** , so use an energy unit such as MWh. If a report gives a figure in MW, check what it measures before using it. A peak demand figure in MW cannot be converted into a daily energy total on its own. If the reported shortfall differs from the calculated value, keep both and flag the difference. For example, if a report lists 1,000 MWh required, 980 MWh supplied, and a shortfall of 21 MWh, the calculated shortfall is 20 MWh. Check whether rounding or a difference in definitions explains the gap. If the reason is unclear, say so. 

Finally, explain how these figures could be used in a **15-minute day-ahead price forecast** . A daily shortfall can show that a state was short of electricity overall, but it cannot show which 15-minute blocks were affected. Record the date the figures describe and, where verifiable, when they were first published. If Monday’s final figures were published after the forecast for Tuesday was made, they could only be used for a later forecast. 

### **Option 2: Weather** 

Use **seven consecutive days within the 90-day IEX window** . Choose three Indian states, including one with a major coastal city and one that is small or hilly. 

Collect two kinds of hourly weather data. Both should report values on a geographic grid. 

- **Reanalysis** estimates past weather conditions using observations and a weather model. 

- **Archived forecasts** show what a weather model predicted when each forecast was issued. Keep at least two runs that predict some of the same hours. For example, a 6 a.m. run and a noon run might both predict the temperature at 6 p.m. Record when each run was issued, when it became available if verifiable, and the hour each prediction is for. 

For both datasets, collect air temperature at **2 metres** above ground, dew point or humidity at **2 metres** , and wind at **10 metres and 100 metres** . 

Produce hourly summaries for each district and state, and show one example of looking up weather at a specific latitude and longitude. Explain how grid cells were assigned to districts and how the summaries were calculated. Describe how coastal cells that cover both land and water were handled, and what was done for districts with few or no grid-cell centres. Record the source and date of the district and state boundaries. 

Briefly describe how the same process could cover more weather variables or forecast runs in a later pass. 

## **Build one data lake for Parts A and B** 

Put the IEX market data and the selected demand or weather data in the same data lake. Use three layers: Bronze, Silver, and Gold. Local files and tables are enough. 

- **Bronze – source files.** Save each file as it was received. Record where it came from and when it was retrieved. If a source publishes a revised file, keep both versions. 

- **Silver – cleaned tables.** Explain what one row represents in each table and which columns uniquely identify it. Document how units and time zones were standardized and how missing or overlapping records were handled. Keep enough information to trace a value back to its source file and reconstruct which version of the data was available at a given time. 

- **Gold – one table for predicting MCP.** Build a single table with one row per 15-minute IEX delivery interval across all 90 days. A complete table has **8,640 rows** (4 intervals per hour × 24 hours × 90 days). The table will be used to train a model to predict the national market clearing price (MCP). Choose the columns and explain what each one represents. 

   - The IEX data covers 90 days, while the demand or weather data collected for the assignment covers seven days. Decide how to align the daily or hourly data with the 15-minute rows and how to handle the remaining dates. Explain both choices. 

**Note** : Use of coding agents is encouraged. Review and understand the code before submitting, and be ready to explain how it works and why each major design choice was made. 

## **What we’ll discuss in Interview 1** 

We’ll start with an example from the submission. Walk us through how the IEX Day-Ahead Market works, from bidding and clearing through delivery. Explain what MCP and MCV represent, when the results are published, and what information is available before the auction clears. 

We’ll also discuss the sources and table design. Be ready to explain why those sources were chosen, how differences between reports were handled, and what went into each table. We’ll ask about the columns in the Gold table and how demand or weather data was matched to the 15minute market intervals. 

Finally, suppose the data lake needs to be updated every day. Walk us through how the pipeline would check for new files and update the Gold table. We’ll discuss how it would detect a missing delivery interval, recover from a failed run, and apply a correction while keeping earlier forecasts reproducible.
