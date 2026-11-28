# GRID-INDIA state power supply position — monthly aggregates

Source: `prototype/data/silver/grid/day_ahead_demand_state.csv` (parsed from the NLDC daily PSP xls reports).

3,036 state-day rows · 33 states/UTs · 92 delivery dates · 2026-08-01 → 2026-10-31

Units: MU = million units (GWh) for monthly energy; MU/day for daily schedule drawal. Rounding is display-only, from unrounded aggregates.

## Method

- Rows: one delivery date × one state, filtered to the 33 states/UTs.
- Monthly energy metrics: sum of daily values.
- Monthly schedule drawal: sum, mean, min and max of the daily values.
- Energy requirement: monthly energy met + monthly energy shortage.
- `All states` row: sum across states for sums and totals, min/max across states for min/max, and a day-weighted mean for the average.

## Sum energy met

*MU*

| Region | State | Aug 2026 | Sep 2026 | Oct 2026 |
|:--|:--|--:|--:|--:|
| NR | Chandigarh | 226.21 | 195.46 | 140.03 |
| NR | Delhi | 4,367.19 | 3,962.07 | 3,199.70 |
| NR | HP | 1,077.89 | 1,112.45 | 1,120.09 |
| NR | Haryana | 8,587.66 | 7,944.37 | 6,172.15 |
| NR | J&K(UT) & Ladakh(UT) | 1,558.23 | 1,491.76 | 1,492.29 |
| NR | Punjab | 10,441.37 | 9,743.39 | 6,368.71 |
| NR | Rajasthan | 10,443.32 | 10,430.41 | 10,014.18 |
| NR | UP | 17,956.67 | 15,239.07 | 13,283.90 |
| NR | Uttarakhand | 1,573.60 | 1,459.15 | 1,321.59 |
| WR | Chhattisgarh | 3,700.23 | 3,453.10 | 3,986.43 |
| WR | DNHDDPDCL | 972.93 | 956.00 | 967.86 |
| WR | Goa | 466.97 | 456.20 | 502.76 |
| WR | Gujarat | 14,809.85 | 14,777.90 | 16,270.50 |
| WR | MP | 8,169.46 | 7,855.30 | 10,084.97 |
| WR | Maharashtra | 17,681.29 | 18,267.70 | 20,356.19 |
| SR | Andhra Pradesh | 8,306.59 | 7,870.65 | 7,832.73 |
| SR | Karnataka | 9,072.38 | 9,777.76 | 9,701.02 |
| SR | Kerala | 2,597.14 | 2,796.09 | 2,858.02 |
| SR | Puducherry | 324.18 | 320.13 | 309.31 |
| SR | Tamil Nadu | 12,672.27 | 12,246.68 | 11,637.18 |
| SR | Telangana | 9,063.39 | 8,927.79 | 9,806.69 |
| ER | Bihar | 5,818.04 | 4,901.20 | 4,492.73 |
| ER | Jharkhand | 1,530.96 | 1,391.00 | 1,411.02 |
| ER | Odisha | 4,150.51 | 3,940.05 | 4,169.31 |
| ER | Sikkim | 42.35 | 38.79 | 31.75 |
| ER | West Bengal | 7,425.37 | 6,901.14 | 6,838.35 |
| NER | Arunachal Pradesh | 115.56 | 110.06 | 97.82 |
| NER | Assam | 1,590.88 | 1,488.65 | 1,231.23 |
| NER | Manipur | 113.28 | 105.98 | 109.34 |
| NER | Meghalaya | 197.20 | 177.26 | 172.25 |
| NER | Mizoram | 67.57 | 65.94 | 69.97 |
| NER | Nagaland | 107.54 | 99.97 | 94.50 |
| NER | Tripura | 195.59 | 194.80 | 196.14 |
| | **All states** | **165,423.67** | **158,698.27** | **156,340.71** |

## Energy shortage

*MU*

| Region | State | Aug 2026 | Sep 2026 | Oct 2026 |
|:--|:--|--:|--:|--:|
| NR | Chandigarh | 0.00 | 0.00 | 0.00 |
| NR | Delhi | 0.00 | 0.00 | 0.00 |
| NR | HP | 0.00 | 0.00 | 16.71 |
| NR | Haryana | 11.80 | 70.37 | 19.69 |
| NR | J&K(UT) & Ladakh(UT) | 6.41 | 12.80 | 17.89 |
| NR | Punjab | 54.96 | 91.15 | 35.99 |
| NR | Rajasthan | 0.00 | 37.13 | 0.00 |
| NR | UP | 0.00 | 43.05 | 0.00 |
| NR | Uttarakhand | 12.18 | 15.02 | 7.27 |
| WR | Chhattisgarh | 0.32 | 31.28 | 87.58 |
| WR | DNHDDPDCL | 0.00 | 0.00 | 0.00 |
| WR | Goa | 0.07 | 8.81 | 6.84 |
| WR | Gujarat | 0.00 | 20.08 | 53.08 |
| WR | MP | 0.00 | 0.00 | 0.00 |
| WR | Maharashtra | 0.25 | 43.27 | 15.21 |
| SR | Andhra Pradesh | 0.00 | 19.89 | 0.00 |
| SR | Karnataka | 0.90 | 41.64 | 0.00 |
| SR | Kerala | 0.33 | 48.14 | 0.93 |
| SR | Puducherry | 0.00 | 0.45 | 0.96 |
| SR | Tamil Nadu | 0.00 | 9.59 | 0.00 |
| SR | Telangana | 0.00 | 0.51 | 17.01 |
| ER | Bihar | 5.62 | 20.12 | 29.00 |
| ER | Jharkhand | 0.98 | 20.61 | 7.49 |
| ER | Odisha | 0.00 | 0.00 | 0.79 |
| ER | Sikkim | 0.00 | 0.00 | 0.00 |
| ER | West Bengal | 0.00 | 0.54 | 0.09 |
| NER | Arunachal Pradesh | 0.00 | 0.00 | 0.00 |
| NER | Assam | 0.00 | 0.09 | 4.56 |
| NER | Manipur | 1.73 | 4.30 | 1.45 |
| NER | Meghalaya | 0.00 | 0.00 | 0.00 |
| NER | Mizoram | 0.00 | 0.00 | 0.00 |
| NER | Nagaland | 0.00 | 0.00 | 0.00 |
| NER | Tripura | 0.00 | 0.00 | 0.00 |
| | **All states** | **95.55** | **538.83** | **322.54** |

## Energy requirement (met + shortage)

*MU*

| Region | State | Aug 2026 | Sep 2026 | Oct 2026 |
|:--|:--|--:|--:|--:|
| NR | Chandigarh | 226.21 | 195.46 | 140.03 |
| NR | Delhi | 4,367.19 | 3,962.07 | 3,199.70 |
| NR | HP | 1,077.89 | 1,112.45 | 1,136.80 |
| NR | Haryana | 8,599.46 | 8,014.74 | 6,191.84 |
| NR | J&K(UT) & Ladakh(UT) | 1,564.64 | 1,504.56 | 1,510.18 |
| NR | Punjab | 10,496.33 | 9,834.54 | 6,404.70 |
| NR | Rajasthan | 10,443.32 | 10,467.54 | 10,014.18 |
| NR | UP | 17,956.67 | 15,282.12 | 13,283.90 |
| NR | Uttarakhand | 1,585.78 | 1,474.17 | 1,328.86 |
| WR | Chhattisgarh | 3,700.55 | 3,484.38 | 4,074.01 |
| WR | DNHDDPDCL | 972.93 | 956.00 | 967.86 |
| WR | Goa | 467.04 | 465.01 | 509.60 |
| WR | Gujarat | 14,809.85 | 14,797.98 | 16,323.58 |
| WR | MP | 8,169.46 | 7,855.30 | 10,084.97 |
| WR | Maharashtra | 17,681.54 | 18,310.97 | 20,371.40 |
| SR | Andhra Pradesh | 8,306.59 | 7,890.54 | 7,832.73 |
| SR | Karnataka | 9,073.28 | 9,819.40 | 9,701.02 |
| SR | Kerala | 2,597.47 | 2,844.23 | 2,858.95 |
| SR | Puducherry | 324.18 | 320.58 | 310.27 |
| SR | Tamil Nadu | 12,672.27 | 12,256.27 | 11,637.18 |
| SR | Telangana | 9,063.39 | 8,928.30 | 9,823.70 |
| ER | Bihar | 5,823.66 | 4,921.32 | 4,521.73 |
| ER | Jharkhand | 1,531.94 | 1,411.61 | 1,418.51 |
| ER | Odisha | 4,150.51 | 3,940.05 | 4,170.10 |
| ER | Sikkim | 42.35 | 38.79 | 31.75 |
| ER | West Bengal | 7,425.37 | 6,901.68 | 6,838.44 |
| NER | Arunachal Pradesh | 115.56 | 110.06 | 97.82 |
| NER | Assam | 1,590.88 | 1,488.74 | 1,235.79 |
| NER | Manipur | 115.01 | 110.28 | 110.78 |
| NER | Meghalaya | 197.20 | 177.26 | 172.25 |
| NER | Mizoram | 67.57 | 65.94 | 69.97 |
| NER | Nagaland | 107.54 | 99.97 | 94.50 |
| NER | Tripura | 195.59 | 194.80 | 196.14 |
| | **All states** | **165,519.23** | **159,237.10** | **156,663.25** |

## Total schedule drawal

*MU*

| Region | State | Aug 2026 | Sep 2026 | Oct 2026 |
|:--|:--|--:|--:|--:|
| NR | Chandigarh | 227.04 | 199.85 | 144.11 |
| NR | Delhi | 4,022.50 | 3,456.47 | 2,807.26 |
| NR | HP | -503.00 | 42.43 | 493.39 |
| NR | Haryana | 6,838.91 | 6,092.75 | 4,292.95 |
| NR | J&K(UT) & Ladakh(UT) | 933.16 | 1,021.81 | 1,195.80 |
| NR | Punjab | 7,196.81 | 6,335.50 | 3,368.66 |
| NR | Rajasthan | 3,412.50 | 3,579.08 | 3,259.73 |
| NR | UP | 8,206.27 | 6,463.52 | 3,271.79 |
| NR | Uttarakhand | 798.29 | 728.32 | 776.36 |
| WR | Chhattisgarh | 1,960.92 | 1,601.30 | 2,082.32 |
| WR | DNHDDPDCL | 962.42 | 954.00 | 964.25 |
| WR | Goa | 445.20 | 445.30 | 502.55 |
| WR | Gujarat | 5,889.87 | 5,998.70 | 7,184.44 |
| WR | MP | 4,266.16 | 3,821.60 | 5,986.04 |
| WR | Maharashtra | 5,925.58 | 6,548.20 | 7,787.25 |
| SR | Andhra Pradesh | 2,373.74 | 2,679.43 | 2,754.94 |
| SR | Karnataka | 2,650.22 | 3,615.27 | 4,333.66 |
| SR | Kerala | 1,760.30 | 2,062.04 | 2,406.98 |
| SR | Puducherry | 319.17 | 313.11 | 304.17 |
| SR | Tamil Nadu | 4,939.88 | 5,458.90 | 6,891.29 |
| SR | Telangana | 4,417.65 | 4,645.49 | 5,051.75 |
| ER | Bihar | 5,075.16 | 4,265.03 | 3,813.57 |
| ER | Jharkhand | 1,109.26 | 1,011.77 | 1,062.06 |
| ER | Odisha | 1,334.16 | 923.82 | 1,052.78 |
| ER | Sikkim | 38.03 | 38.34 | 35.10 |
| ER | West Bengal | 3,210.27 | 2,875.01 | 2,324.32 |
| NER | Arunachal Pradesh | 100.00 | 102.11 | 98.57 |
| NER | Assam | 1,356.65 | 1,183.28 | 953.82 |
| NER | Manipur | 111.67 | 104.34 | 111.14 |
| NER | Meghalaya | 66.16 | 68.77 | 109.59 |
| NER | Mizoram | 40.87 | 25.20 | 32.62 |
| NER | Nagaland | 96.79 | 89.59 | 86.86 |
| NER | Tripura | 272.94 | 223.53 | 211.14 |
| | **All states** | **79,855.54** | **76,973.86** | **75,751.27** |

## Average schedule drawal

*MU/day*

| Region | State | Aug 2026 | Sep 2026 | Oct 2026 |
|:--|:--|--:|--:|--:|
| NR | Chandigarh | 7.32 | 6.66 | 4.65 |
| NR | Delhi | 129.76 | 115.22 | 90.56 |
| NR | HP | -16.23 | 1.41 | 15.92 |
| NR | Haryana | 220.61 | 203.09 | 138.48 |
| NR | J&K(UT) & Ladakh(UT) | 30.10 | 34.06 | 38.57 |
| NR | Punjab | 232.16 | 211.18 | 108.67 |
| NR | Rajasthan | 110.08 | 119.30 | 105.15 |
| NR | UP | 264.72 | 215.45 | 105.54 |
| NR | Uttarakhand | 25.75 | 24.28 | 25.04 |
| WR | Chhattisgarh | 63.26 | 53.38 | 67.17 |
| WR | DNHDDPDCL | 31.05 | 31.80 | 31.10 |
| WR | Goa | 14.36 | 14.84 | 16.21 |
| WR | Gujarat | 190.00 | 199.96 | 231.76 |
| WR | MP | 137.62 | 127.39 | 193.10 |
| WR | Maharashtra | 191.15 | 218.27 | 251.20 |
| SR | Andhra Pradesh | 76.57 | 89.31 | 88.87 |
| SR | Karnataka | 85.49 | 120.51 | 139.80 |
| SR | Kerala | 56.78 | 68.73 | 77.64 |
| SR | Puducherry | 10.30 | 10.44 | 9.81 |
| SR | Tamil Nadu | 159.35 | 181.96 | 222.30 |
| SR | Telangana | 142.50 | 154.85 | 162.96 |
| ER | Bihar | 163.71 | 142.17 | 123.02 |
| ER | Jharkhand | 35.78 | 33.73 | 34.26 |
| ER | Odisha | 43.04 | 30.79 | 33.96 |
| ER | Sikkim | 1.23 | 1.28 | 1.13 |
| ER | West Bengal | 103.56 | 95.83 | 74.98 |
| NER | Arunachal Pradesh | 3.23 | 3.40 | 3.18 |
| NER | Assam | 43.76 | 39.44 | 30.77 |
| NER | Manipur | 3.60 | 3.48 | 3.59 |
| NER | Meghalaya | 2.13 | 2.29 | 3.54 |
| NER | Mizoram | 1.32 | 0.84 | 1.05 |
| NER | Nagaland | 3.12 | 2.99 | 2.80 |
| NER | Tripura | 8.80 | 7.45 | 6.81 |
| | **All states** | **78.06** | **77.75** | **74.05** |

## Min schedule drawal

*MU/day*

| Region | State | Aug 2026 | Sep 2026 | Oct 2026 |
|:--|:--|--:|--:|--:|
| NR | Chandigarh | 6.36 | 5.09 | 3.67 |
| NR | Delhi | 110.72 | 91.42 | 75.25 |
| NR | HP | -24.23 | -12.56 | 5.92 |
| NR | Haryana | 175.86 | 140.26 | 70.20 |
| NR | J&K(UT) & Ladakh(UT) | 22.59 | 25.51 | 33.94 |
| NR | Punjab | 195.13 | 137.94 | 76.89 |
| NR | Rajasthan | 66.13 | 90.94 | 85.30 |
| NR | UP | 228.59 | 87.28 | 64.29 |
| NR | Uttarakhand | 17.44 | 16.93 | 16.19 |
| WR | Chhattisgarh | 53.70 | 34.00 | 33.40 |
| WR | DNHDDPDCL | 25.49 | 29.30 | 25.40 |
| WR | Goa | 2.30 | 13.30 | 13.60 |
| WR | Gujarat | 155.20 | 163.80 | 190.50 |
| WR | MP | 84.50 | 94.30 | 160.60 |
| WR | Maharashtra | 152.30 | 187.50 | 226.30 |
| SR | Andhra Pradesh | 47.17 | 20.66 | 44.78 |
| SR | Karnataka | 58.89 | 98.32 | 85.89 |
| SR | Kerala | 45.48 | 59.93 | 70.35 |
| SR | Puducherry | 8.87 | 9.48 | 8.11 |
| SR | Tamil Nadu | 115.00 | 132.19 | 173.87 |
| SR | Telangana | 113.49 | 114.63 | 136.94 |
| ER | Bihar | 147.96 | 76.11 | 76.40 |
| ER | Jharkhand | 31.47 | 22.85 | 27.95 |
| ER | Odisha | 15.53 | 11.29 | 5.64 |
| ER | Sikkim | 0.85 | 0.72 | 0.62 |
| ER | West Bengal | 85.72 | 74.36 | 44.16 |
| NER | Arunachal Pradesh | 2.75 | 3.07 | 2.98 |
| NER | Assam | 37.11 | 33.73 | 21.77 |
| NER | Manipur | 3.42 | 3.26 | 3.39 |
| NER | Meghalaya | 1.13 | 1.08 | 2.48 |
| NER | Mizoram | 1.02 | 0.53 | 0.80 |
| NER | Nagaland | 2.73 | 2.52 | 2.71 |
| NER | Tripura | 7.83 | 4.79 | 6.04 |
| | **All states** | **-24.23** | **-12.56** | **0.62** |

## Max schedule drawal

*MU/day*

| Region | State | Aug 2026 | Sep 2026 | Oct 2026 |
|:--|:--|--:|--:|--:|
| NR | Chandigarh | 8.07 | 7.77 | 6.29 |
| NR | Delhi | 145.02 | 132.59 | 106.63 |
| NR | HP | -10.37 | 14.60 | 21.82 |
| NR | Haryana | 245.52 | 243.74 | 183.90 |
| NR | J&K(UT) & Ladakh(UT) | 43.73 | 38.98 | 44.12 |
| NR | Punjab | 259.14 | 237.01 | 154.88 |
| NR | Rajasthan | 151.01 | 148.20 | 120.23 |
| NR | UP | 301.88 | 274.50 | 161.01 |
| NR | Uttarakhand | 32.52 | 32.34 | 30.84 |
| WR | Chhattisgarh | 72.70 | 68.90 | 92.70 |
| WR | DNHDDPDCL | 32.70 | 33.80 | 32.30 |
| WR | Goa | 16.00 | 16.30 | 17.80 |
| WR | Gujarat | 227.80 | 238.50 | 267.70 |
| WR | MP | 168.80 | 162.10 | 214.10 |
| WR | Maharashtra | 215.40 | 256.70 | 282.70 |
| SR | Andhra Pradesh | 95.59 | 116.26 | 104.71 |
| SR | Karnataka | 110.50 | 157.65 | 167.92 |
| SR | Kerala | 64.90 | 83.75 | 84.02 |
| SR | Puducherry | 11.14 | 11.07 | 11.09 |
| SR | Tamil Nadu | 206.82 | 244.86 | 270.25 |
| SR | Telangana | 169.32 | 199.69 | 202.86 |
| ER | Bihar | 177.28 | 165.25 | 148.61 |
| ER | Jharkhand | 39.56 | 38.30 | 39.57 |
| ER | Odisha | 63.54 | 48.59 | 59.44 |
| ER | Sikkim | 1.48 | 1.59 | 1.41 |
| ER | West Bengal | 119.74 | 118.86 | 110.73 |
| NER | Arunachal Pradesh | 3.69 | 3.93 | 3.62 |
| NER | Assam | 47.85 | 44.30 | 40.65 |
| NER | Manipur | 3.84 | 3.71 | 3.83 |
| NER | Meghalaya | 3.76 | 3.37 | 5.01 |
| NER | Mizoram | 1.67 | 1.16 | 1.32 |
| NER | Nagaland | 3.57 | 3.22 | 2.96 |
| NER | Tripura | 10.00 | 9.42 | 7.33 |
| | **All states** | **301.88** | **274.50** | **282.70** |

## Notes

- Days observed per month: 2026-08 (31 days), 2026-09 (30 days), 2026-10 (31 days). Averages divide by days observed, not the calendar.
- `Bulk Consumer_* ISTS`, `Railways_* ISTS`, `DVC`, `AMNSIL`, `BALCO` and `RIL Jamnagar` are in the silver file but are not states/UTs. They are excluded here: from 2026-09-29 the report replaces the railway and industrial rows with the `Bulk Consumer_* ISTS` rows, so their totals are not comparable across months. All 33 states/UTs have the full 92 days.
- `drawal_schedule_mu` is negative for HP on 45 of 92 days (min -24.23 MU/day), while HP's energy met stays around 30-40 MU/day. The negative schedule is in the source itself (verified against `MOP_E` row for 2026-08-01), i.e. a net-exporter sign convention for a hydro-surplus state, not a parse error. It makes HP's monthly total and average schedule drawal negative in Aug/Sep. No other state/UT goes below zero.
- Energy requirement here is `energy met + energy shortage`, the requested definition. It is not the 'energy required' figure in the source PSP tables, which is not present at state level in the NLDC report.
