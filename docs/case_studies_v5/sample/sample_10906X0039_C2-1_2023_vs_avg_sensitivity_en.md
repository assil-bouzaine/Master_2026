# Explanation report — MILLAS C2-1 (`10906X0039/C2-1`)

- **Well:** `10906X0039/C2-1` (MILLAS C2-1)
- **Monitored unit:** `718BP02` — Alluvions récentes de la Têt
- **Aquifer group:** recent alluvium (Têt, Agly, Réart, Tech)
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 102.702 m NGF (17 weeks); **change vs. reference:** -1.324 ± 0.052 m (= sum of contributions)
- **Mean observed head:** 102.091 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 100.881 | -1.98 (très bas) | 102.392 | -1.67 (très bas) |
| 2023-07 | 101.837 | -1.96 (très bas) | 102.709 | -1.96 (très bas) |
| 2023-08 | 102.669 | -1.96 (très bas) | 102.876 | -1.96 (très bas) |
| 2023-09 | 103.040 | -1.96 (très bas) | 102.831 | -1.96 (très bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 2.5 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.379 ± 0.072 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | +0.015 ± 0.006 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.001 ± 0.000 | 100 % | withheld |
| Canal diversions (`canal`) | -0.717 ± 0.008 | 100 % | accepted |
| River stage proxy (`river`) | -0.244 ± 0.019 | 100 % | accepted |
| **Total (sum of contributions)** | **-1.324 ± 0.052** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.38 m of the simulated head at 10906X0039/C2-1 over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.72 m of the simulated head at 10906X0039/C2-1 over the period from 1 June to 30 September 2023 to the canal diversions (return-flow proxy).
- **River stage proxy** (`river`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.24 m of the simulated head at 10906X0039/C2-1 over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6280_17450` | 0.7651 | `718BP02` — Alluvions récentes de la Têt |
| local outcrop | `6360_17450` | 0.1314 | `718BP02` — Alluvions récentes de la Têt |
| local outcrop | `6280_17370` | 0.0876 | `718BP02` — Alluvions récentes de la Têt |
| local outcrop | `6200_17450` | 0.0151 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6520_17450` | 0.2430 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6280_17450` | 0.1779 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6360_17450` | 0.1620 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6440_17450` | 0.1440 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6520_17530` | 0.0736 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6200_17370` | 0.0701 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6600_17450` | 0.0598 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6600_17530` | 0.0351 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6280_17370` | 0.0225 | `718BP02` — Alluvions récentes de la Têt |
| regional outcrop | `6200_17450` | 0.0121 | `718BP02` — Alluvions récentes de la Têt |

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| La Têt [partielle] à Rodès | `Y046403001` | on outcrop | `718BP02` | confident |

### Canal diversions (`canal`)

- **Intake group:** Tet basin canal diversions (surface-water irrigation and canal intakes of the plain (the canal input of the models)) (`canal:Tet`; unit `718BP02`, confidence: confident).

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
