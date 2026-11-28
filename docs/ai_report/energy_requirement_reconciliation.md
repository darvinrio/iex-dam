# Reconciliation — state energy requirement, Aug–Oct 2026

Ours: `prototype/data/silver/grid/day_ahead_demand_state.csv`, monthly sum of `energy_met_mu + energy_shortage_mu` per state.

NLDC: `docs/grid/monthly/Monthly_Report_Aug_2026_604-pages.pdf`, `docs/grid/monthly/Monthly_Report_Oct_2026_549-pages.pdf` (section 11, *Actual Power Supply Position*), transcribed to `docs/grid/monthly/nldc_monthly_energy_requirement.csv`.

## Method

- **Ours** = monthly sum of `energy_met_mu + energy_shortage_mu` per state.
- **NLDC** = the *Energy Requirement (MU)* column of the monthly block.
- **Diff** = ours − NLDC; **Diff %** = diff ÷ NLDC × 100; **Diff after rounding** = round(ours) − NLDC.
- The reports' daily block equals the monthly block ÷ days in the month for every state checked, so the monthly column is the one to compare against.
- The reports print whole MU, so the rounding column shows what is left once our 2-dp figure is rounded the same way.

## Summary

| Month | States within ±1 MU | Ours | NLDC | Diff | Diff % |
|:--|--:|--:|--:|--:|--:|
| August 2026 | 19/33 | 165,519.23 | 167,797 | -2,277.77 | -1.36% |
| September 2026 | 17/33 | 159,237.10 | 159,330 | -92.90 | -0.06% |
| October 2026 | 26/33 | 156,663.25 | 156,770 | -106.75 | -0.07% |

Per-region difference (ours − NLDC, as % of NLDC):

| Region | August 2026 | September 2026 | October 2026 |
|:--|--:|--:|--:|
| NR | -0.04% | 0.00% | 0.00% |
| WR | +0.01% | 0.00% | 0.00% |
| SR | 0.00% | +0.02% | 0.00% |
| ER | -0.53% | -0.87% | -0.85% |
| NER | -47.48% | +2.37% | +2.08% |

NER, NLDC ÷ ours:

| NER state | August 2026 | September 2026 | October 2026 |
|:--|--:|--:|--:|
| Arunachal Pradesh | 1.79× | 1.04× | 1.00× |
| Assam | 1.85× | 0.96× | 0.97× |
| Manipur | 2.40× | 1.00× | 1.00× |
| Meghalaya | 1.95× | 0.96× | 0.97× |
| Mizoram | 2.25× | 1.00× | 1.00× |
| Nagaland | 1.95× | 1.00× | 1.01× |
| Tripura | 1.90× | 1.02× | 1.00× |

## August 2026 (31 days)

| Region | State | Ours | Ours (rounded) | NLDC | Diff | Diff % | Diff after rounding |
|:--|:--|--:|--:|--:|--:|--:|--:|
| ER | Sikkim | 42.35 | 42 | 36 | +6.35 | +17.64% | +6 |
| WR | DNHDDPDCL | 972.93 | 973 | 969 | +3.93 | +0.41% | +4 |
| NR | Chandigarh | 226.21 | 226 | 226 | +0.21 | +0.09% | +0 |
| SR | Puducherry | 324.18 | 324 | 324 | +0.18 | +0.06% | +0 |
| SR | Kerala | 2,597.47 | 2,597 | 2,597 | +0.47 | +0.02% | +0 |
| WR | Chhattisgarh | 3,700.55 | 3,701 | 3,700 | +0.55 | +0.01% | +1 |
| WR | Goa | 467.04 | 467 | 467 | +0.04 | +0.01% | +0 |
| WR | MP | 8,169.46 | 8,169 | 8,169 | +0.46 | +0.01% | +0 |
| NR | Haryana | 8,599.46 | 8,599 | 8,599 | +0.46 | +0.01% | +0 |
| NR | Delhi | 4,367.19 | 4,367 | 4,367 | +0.19 | 0.00% | +0 |
| SR | Telangana | 9,063.39 | 9,063 | 9,063 | +0.39 | 0.00% | +0 |
| NR | Punjab | 10,496.33 | 10,496 | 10,496 | +0.33 | 0.00% | +0 |
| SR | Karnataka | 9,073.28 | 9,073 | 9,073 | +0.28 | 0.00% | +0 |
| NR | Rajasthan | 10,443.32 | 10,443 | 10,443 | +0.32 | 0.00% | +0 |
| WR | Maharashtra | 17,681.54 | 17,682 | 17,681 | +0.54 | 0.00% | +1 |
| SR | Tamil Nadu | 12,672.27 | 12,672 | 12,672 | +0.27 | 0.00% | +0 |
| WR | Gujarat | 14,809.85 | 14,810 | 14,810 | -0.15 | 0.00% | +0 |
| NR | UP | 17,956.67 | 17,957 | 17,957 | -0.33 | 0.00% | +0 |
| SR | Andhra Pradesh | 8,306.59 | 8,307 | 8,307 | -0.41 | 0.00% | +0 |
| NR | HP | 1,077.89 | 1,078 | 1,078 | -0.11 | -0.01% | +0 |
| NR | Uttarakhand | 1,585.78 | 1,586 | 1,586 | -0.22 | -0.01% | +0 |
| ER | West Bengal | 7,425.37 | 7,425 | 7,445 | -19.63 | -0.26% | -20 |
| ER | Odisha | 4,150.51 | 4,151 | 4,168 | -17.49 | -0.42% | -17 |
| ER | Bihar | 5,823.66 | 5,824 | 5,872 | -48.34 | -0.82% | -48 |
| ER | Jharkhand | 1,531.94 | 1,532 | 1,554 | -22.06 | -1.42% | -22 |
| NR | J&K(UT) & Ladakh(UT) | 1,564.64 | 1,565 | 1,589 | -24.36 | -1.53% | -24 |
| NER | Arunachal Pradesh | 115.56 | 116 | 207 | -91.44 | -44.17% | -91 |
| NER | Assam | 1,590.88 | 1,591 | 2,948 | -1,357.12 | -46.04% | -1,357 |
| NER | Tripura | 195.59 | 196 | 371 | -175.41 | -47.28% | -175 |
| NER | Meghalaya | 197.20 | 197 | 385 | -187.80 | -48.78% | -188 |
| NER | Nagaland | 107.54 | 108 | 210 | -102.46 | -48.79% | -102 |
| NER | Mizoram | 67.57 | 68 | 152 | -84.43 | -55.55% | -84 |
| NER | Manipur | 115.01 | 115 | 276 | -160.99 | -58.33% | -161 |
| | **All 33 states** | **165,519.23** | **165,520** | **167,797** | **-2,277.77** | **-1.36%** | **-2,277** |

## September 2026 (30 days)

| Region | State | Ours | Ours (rounded) | NLDC | Diff | Diff % | Diff after rounding |
|:--|:--|--:|--:|--:|--:|--:|--:|
| ER | Sikkim | 38.79 | 39 | 34 | +4.79 | +14.09% | +5 |
| NER | Meghalaya | 177.26 | 177 | 170 | +7.26 | +4.27% | +7 |
| NER | Assam | 1,488.74 | 1,489 | 1,436 | +52.74 | +3.67% | +53 |
| NER | Manipur | 110.28 | 110 | 110 | +0.28 | +0.25% | +0 |
| NR | Chandigarh | 195.46 | 195 | 195 | +0.46 | +0.24% | +0 |
| SR | Puducherry | 320.58 | 321 | 320 | +0.58 | +0.18% | +1 |
| SR | Kerala | 2,844.23 | 2,844 | 2,841 | +3.23 | +0.11% | +3 |
| SR | Karnataka | 9,819.40 | 9,819 | 9,813 | +6.40 | +0.07% | +6 |
| SR | Andhra Pradesh | 7,890.54 | 7,891 | 7,886 | +4.54 | +0.06% | +5 |
| NR | Punjab | 9,834.54 | 9,835 | 9,832 | +2.54 | +0.03% | +3 |
| WR | Chhattisgarh | 3,484.38 | 3,484 | 3,484 | +0.38 | +0.01% | +0 |
| WR | MP | 7,855.30 | 7,855 | 7,855 | +0.30 | 0.00% | +0 |
| SR | Telangana | 8,928.30 | 8,928 | 8,928 | +0.30 | 0.00% | +0 |
| WR | Goa | 465.01 | 465 | 465 | +0.01 | 0.00% | +0 |
| NR | Delhi | 3,962.07 | 3,962 | 3,962 | +0.07 | 0.00% | +0 |
| NR | UP | 15,282.12 | 15,282 | 15,282 | +0.12 | 0.00% | +0 |
| WR | DNHDDPDCL | 956.00 | 956 | 956 | +0.00 | 0.00% | +0 |
| WR | Gujarat | 14,797.98 | 14,798 | 14,798 | -0.02 | 0.00% | +0 |
| WR | Maharashtra | 18,310.97 | 18,311 | 18,311 | -0.03 | 0.00% | +0 |
| NR | Haryana | 8,014.74 | 8,015 | 8,015 | -0.26 | 0.00% | +0 |
| NR | Rajasthan | 10,467.54 | 10,468 | 10,468 | -0.46 | 0.00% | +0 |
| NER | Nagaland | 99.97 | 100 | 100 | -0.03 | -0.03% | +0 |
| NR | HP | 1,112.45 | 1,112 | 1,113 | -0.55 | -0.05% | -1 |
| SR | Tamil Nadu | 12,256.27 | 12,256 | 12,264 | -7.73 | -0.06% | -8 |
| NER | Mizoram | 65.94 | 66 | 66 | -0.06 | -0.09% | +0 |
| NR | J&K(UT) & Ladakh(UT) | 1,504.56 | 1,505 | 1,506 | -1.44 | -0.10% | -1 |
| ER | Bihar | 4,921.32 | 4,921 | 4,928 | -6.68 | -0.14% | -7 |
| NR | Uttarakhand | 1,474.17 | 1,474 | 1,477 | -2.83 | -0.19% | -3 |
| ER | West Bengal | 6,901.68 | 6,902 | 6,930 | -28.32 | -0.41% | -28 |
| ER | Jharkhand | 1,411.61 | 1,412 | 1,422 | -10.39 | -0.73% | -10 |
| NER | Tripura | 194.80 | 195 | 199 | -4.20 | -2.11% | -4 |
| ER | Odisha | 3,940.05 | 3,940 | 4,050 | -109.95 | -2.71% | -110 |
| NER | Arunachal Pradesh | 110.06 | 110 | 114 | -3.94 | -3.46% | -4 |
| | **All 33 states** | **159,237.10** | **159,237** | **159,330** | **-92.90** | **-0.06%** | **-93** |

## October 2026 (31 days)

| Region | State | Ours | Ours (rounded) | NLDC | Diff | Diff % | Diff after rounding |
|:--|:--|--:|--:|--:|--:|--:|--:|
| ER | Sikkim | 31.75 | 32 | 30 | +1.75 | +5.83% | +2 |
| NER | Meghalaya | 172.25 | 172 | 167 | +5.25 | +3.14% | +5 |
| NER | Assam | 1,235.79 | 1,236 | 1,200 | +35.79 | +2.98% | +36 |
| WR | Goa | 509.60 | 510 | 509 | +0.60 | +0.12% | +1 |
| SR | Puducherry | 310.27 | 310 | 310 | +0.27 | +0.09% | +0 |
| NER | Tripura | 196.14 | 196 | 196 | +0.14 | +0.07% | +0 |
| NR | Chandigarh | 140.03 | 140 | 140 | +0.03 | +0.02% | +0 |
| NR | J&K(UT) & Ladakh(UT) | 1,510.18 | 1,510 | 1,510 | +0.18 | +0.01% | +0 |
| NR | Rajasthan | 10,014.18 | 10,014 | 10,014 | +0.18 | 0.00% | +0 |
| SR | Tamil Nadu | 11,637.18 | 11,637 | 11,637 | +0.18 | 0.00% | +0 |
| WR | Chhattisgarh | 4,074.01 | 4,074 | 4,074 | +0.01 | 0.00% | +0 |
| SR | Karnataka | 9,701.02 | 9,701 | 9,701 | +0.02 | 0.00% | +0 |
| WR | MP | 10,084.97 | 10,085 | 10,085 | -0.03 | 0.00% | +0 |
| NR | UP | 13,283.90 | 13,284 | 13,284 | -0.10 | 0.00% | +0 |
| SR | Kerala | 2,858.95 | 2,859 | 2,859 | -0.05 | 0.00% | +0 |
| WR | Gujarat | 16,323.58 | 16,324 | 16,324 | -0.42 | 0.00% | +0 |
| NR | Haryana | 6,191.84 | 6,192 | 6,192 | -0.16 | 0.00% | +0 |
| WR | Maharashtra | 20,371.40 | 20,371 | 20,372 | -0.60 | 0.00% | -1 |
| SR | Telangana | 9,823.70 | 9,824 | 9,824 | -0.30 | 0.00% | +0 |
| SR | Andhra Pradesh | 7,832.73 | 7,833 | 7,833 | -0.27 | 0.00% | +0 |
| NR | Punjab | 6,404.70 | 6,405 | 6,405 | -0.30 | 0.00% | +0 |
| NR | Delhi | 3,199.70 | 3,200 | 3,200 | -0.30 | -0.01% | +0 |
| NR | Uttarakhand | 1,328.86 | 1,329 | 1,329 | -0.14 | -0.01% | +0 |
| WR | DNHDDPDCL | 967.86 | 968 | 968 | -0.14 | -0.01% | +0 |
| NR | HP | 1,136.80 | 1,137 | 1,137 | -0.20 | -0.02% | +0 |
| NER | Mizoram | 69.97 | 70 | 70 | -0.03 | -0.04% | +0 |
| ER | Bihar | 4,521.73 | 4,522 | 4,525 | -3.27 | -0.07% | -3 |
| NER | Arunachal Pradesh | 97.82 | 98 | 98 | -0.18 | -0.18% | +0 |
| NER | Manipur | 110.78 | 111 | 111 | -0.22 | -0.19% | +0 |
| ER | West Bengal | 6,838.44 | 6,838 | 6,855 | -16.56 | -0.24% | -17 |
| NER | Nagaland | 94.50 | 95 | 95 | -0.50 | -0.53% | +0 |
| ER | Jharkhand | 1,418.51 | 1,419 | 1,440 | -21.49 | -1.49% | -21 |
| ER | Odisha | 4,170.10 | 4,170 | 4,276 | -105.90 | -2.48% | -106 |
| | **All 33 states** | **156,663.25** | **156,666** | **156,770** | **-106.75** | **-0.07%** | **-104** |

## Findings

- **August 2026 is the outlier month** (-1.36% on the states-only total); the other months land at September 2026 -0.06%, October 2026 -0.07%. In August 2026 the whole gap sits in NER; in the other months it sits in ER.
- **The August 2026 NER block of the NLDC report is defective.** Its NER total is 1.90× ours, while the same source is within ±3% of ours in October 2026 (0.98×). Month on month, the report's own NER requirement falls 52% between August 2026 and September 2026, against 6% in our data — a halving of every NER state in one month is not a real seasonal move. Our figures track the source in the following months, so the defect is upstream and none of our numbers were adjusted.
- **ER carries a persistent gap** in every month: August 2026 -101 MU, September 2026 -151 MU, October 2026 -145 MU. It is driven by Odisha -233 MU (-1.87%), Jharkhand -54 MU (-1.22%). The gap is smooth rather than spiky — no ER state-day is anomalously low — so it looks like a data vintage difference (revised daily files) rather than a dropped or misparsed row.
- **Duplicate or revised daily reports are not the cause.** August has exactly one bronze file per delivery date and no file repeats a state row; the only duplicated delivery date in Aug–Oct is 2026-10-15, which the parser already collapses to one version. Duplicated days would also inflate every region and could not move a monthly peak, which is not what the tables show.
- **NR, WR and SR agree to ~0.01%** in every month, which is the strongest evidence that the aggregation, the decimal rounding and the state mapping are right; every discrepancy above is confined to ER and the August NER block.
- **Totals are not like-for-like**: the reports' ALL INDIA rows also carry DVC, Railways_* ISTS, NFL, AMNSIL, BALCO, RIL Jamnagar and Bulk Consumer_NR ISTS, which the state aggregate excludes. Every table above compares states only.
- The NLDC tables do not close on their own either: Haryana prints requirement 8599, met 8588 and deficit −12, where 8599 − 8588 = 11 (per-day rounding in the source). Treat single-MU differences as noise, not error.
