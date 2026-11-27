# GRID-INDIA daily PSP report — notes

Source: https://grid-india.in → Daily Reports → Power Supply Position.
Ingest: `prototype/ingest/grid.py` → `prototype/data/bronze/grid/`.

Report type = `DAILY_PSP_REPORT`, published as a pdf + xls pair per delivery day,
usually by ~11:00 IST the next morning. The curl for the file list lives in
[`data.md`](data.md).

Only `Accept`, `Content-Type`, `Origin` and `Referer` are actually needed on the
list endpoint — no cookies, no session, no UA spoofing. `FilePath` in the
response is relative to `https://webcdn.grid-india.in/`, and the CDN itself needs
no headers at all.

## Gotchas (all verified 2026-11-27)

1. **`_fileDate` is the financial year, Apr→Mar.** March 2026 is `_fileDate
   "2025-26"` with `_month "03"`, not `2026-03`. `_month "00"` returns the whole
   financial year in a single response (481 rows for FY2026-27, 731 for a closed
   year), so no month arithmetic is needed. A plain calendar year (`"2026"`)
   returns nothing.

2. **The year inside `FilePath` is the calendar year, not the FY.** `_fileDate
   2025-26` + `_month 03` returns `files/grdw/2026/03/01.03.26_...`. Never derive
   dates from the path.

3. **`PeriodMonth` is not the report month.** `31.10.26_NLDC_PSP` is filed under
   `PeriodMonth "11"` — it looks keyed off `Field1`, which is the report date + 1
   day. Filter on the date in `Title_`, never on `PeriodMonth`.

4. **`Title_` is dirty.** It sometimes carries the extension
   (`15.04.26_NLDC_PSP.pdf`, `17.06.25_NLDC_PSP.PDF`) or a trailing space. Match
   the leading `dd.mm.yy` with a regex; splitting on `_` breaks.

5. **Empty is not an error.** A bogus `_type` (or an unavailable year) returns
   `retData: []` together with `"retMessage": "Operation completed successfully."`
   Always assert on row count, not on the message.

6. **Revised files are listed alongside the originals, and stay live.** `15.10.26`
   returns both `..._269.xls` (Id 48900, 10:47) and `..._269_611.xls` (Id 48908,
   16:39). Both download with 200. They are **the same byte size (296448) but
   different content** (sha256 `cf05c825…` vs `bffdc8e1…`), so size is not a
   version discriminator — use `Id` / `ModifiedOn` / sha256. Keeping the CDN
   basename verbatim is what allows both versions to coexist in bronze.
   Consequence: **90 report days ≠ 90 files** (91 in the 2026-08-29 → 2026-11-26
   window); count distinct report dates, not files.

7. **The xls format only exists from ~Apr 2025.** FY2026-27 has an xls for every
   day except `14.04.26` (pdf only); FY2025-26 has ~341 of 365 days; FY2024-25
   has **1**; FY2023-24 has **0** (pdf only). An xls-only pipeline cannot reach
   back before April 2025.

8. **Two different dates in one document.** `Title_`/`FilePath` carry the
   *delivery* date (e.g. 24.11.26); the workbook header says
   `Date of Reporting: 25-Nov-2026` and `MOP_E` row 3 says "Report for previous
   day". The delivery date is the one to join on.

9. **`SizeInKb` is rounded KiB** (296448 bytes → 290), good for a sanity check,
   useless as an identity key.

10. **Older files live under a different path scheme.** Pre-2026 entries are at
    `files/grdw/uploads/daily-reports/psp-reports/<FY>/01.04.25_NLDC_PSP.pdf` — no
    year/month directories and no `_<seq>` suffix. Only relevant for backfill.

11. **The CDN is slow.** 91 sequential requests took over 2 minutes (~1.3 s per
    file), so a 90-file pull is a ~2-3 minute job. Sequential with a 1 s delay is
    fine; don't expect a few-second ingest.

12. **Some CDN basenames are URL-encoded or contain `&`.** `23.11.26` is published
    as `23.11.26_NLDC_PSP_H&E%20v3_913.xls`. It downloads fine (the `%20` decodes
    server-side) but the local filename keeps the literal `%20`, so any tool that
    rebuilds a URL or a shell command from a bronze filename needs quoting.

13. **The sheet set changes mid-year.** All 91 files have 96 intervals in
    `TimeSeries`, but `MOP_E1` only appears from **2026-09-29** onward — the 31
    files from 2026-08-29 to 2026-09-28 have just
    `MOP_E, IR-Line, CrossBorder, TimeSeries`. A parse step must not assume
    `MOP_E1` exists.

## Workbook format (for the parse step)

The xls is OLE2 (`d0cf11e0`) — `xlrd` reads it, polars/openpyxl do not. Five
sheets, on the 24.11.26 file:

- `MOP_E` — all-India + NR/WR/SR/ER/NER: demand met, energy met (MU), energy
  shortage (MU), peak demand. Row 3 carries the reporting date.
- `MOP_E1` — ISTS bulk consumers (~7 entities), not states. **Missing entirely
  before 2026-09-29** (see gotcha 13).
- `IR-Line` — inter-regional exchange, per line.
- `CrossBorder` — export/import by country.
- `TimeSeries` — 96 rows of 15-min all-India frequency, demand met and fuel-wise
  generation. Footnote text sits in row 100, after the data.

The report is **regional**, not state-level, and has no "energy required" column
— it cannot satisfy the state-level demand/supply option on its own.

## Not yet explored

- Other `_type` values on the same endpoint (unknown ones return empty silently,
  so probing them is guesswork).
- Whether a revised file ever appears for a day that previously had none.
- Sheet layout drift across years (only 2026-27 files inspected; the one
  mid-year change found is gotcha 13).
- Why `Field1` is a day ahead of `Title_` — assumed "report date", not confirmed
  against the site UI.
