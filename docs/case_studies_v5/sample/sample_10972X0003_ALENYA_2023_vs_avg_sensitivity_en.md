# Explanation report — ALENYA (`10972X0003/ALENYA`)

- **Well:** `10972X0003/ALENYA` (ALENYA)
- **Monitored unit:** `718BP03` — Alluvions récentes du Reart
- **Aquifer group:** recent alluvium (Têt, Agly, Réart, Tech)
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 4.905 m NGF (17 weeks); **change vs. reference:** -0.753 ± 0.004 m (= sum of contributions)
- **Mean observed head:** 4.545 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 4.730 | -2.05 (très bas) | 5.021 | -2.05 (très bas) |
| 2023-07 | 4.585 | -2.05 (très bas) | 4.895 | -2.05 (très bas) |
| 2023-08 | 4.455 | -2.05 (très bas) | 4.847 | -2.05 (très bas) |
| 2023-09 | 4.401 | -2.04 (très bas) | 4.861 | -1.73 (très bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 3.1 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.763 ± 0.002 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | -0.005 ± 0.004 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.015 ± 0.001 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.000 ± 0.000 | 100 % | withheld |
| **Total (sum of contributions)** | **-0.753 ± 0.004** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.76 m of the simulated head at 10972X0003/ALENYA over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`); knowledge-graph path rests only on probable links (`probable_only`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6520_17370` | 0.8581 | `718BP03` — Alluvions récentes du Reart |
| local outcrop | `6520_17450` | 0.0769 | `718BP03` — Alluvions récentes du Reart |
| local outcrop | `6600_17370` | 0.0581 | `718BP03` — Alluvions récentes du Reart |
| local outcrop | `6600_17450` | 0.0069 | `718BP03` — Alluvions récentes du Reart |
| regional outcrop | `6520_17370` | 0.5836 | `718BP03` — Alluvions récentes du Reart |
| regional outcrop | `6520_17450` | 0.1070 | `718BP03` — Alluvions récentes du Reart |
| regional outcrop | `6600_17450` | 0.1023 | `718BP03` — Alluvions récentes du Reart |
| regional outcrop | `6440_17370` | 0.0942 | `718BP03` — Alluvions récentes du Reart |
| regional outcrop | `6600_17370` | 0.0447 | `718BP03` — Alluvions récentes du Reart |
| regional outcrop | `6360_17370` | 0.0403 | `718BP03` — Alluvions récentes du Reart |
| regional outcrop | `6440_17290` | 0.0227 | `718BP03` — Alluvions récentes du Reart |
| regional outcrop | `6360_17290` | 0.0052 | `718BP03` — Alluvions récentes du Reart |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
