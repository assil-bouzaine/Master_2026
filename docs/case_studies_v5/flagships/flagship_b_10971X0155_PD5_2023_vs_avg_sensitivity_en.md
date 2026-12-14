# Explanation report — CORNEILLA (`10971X0155/PD5`)

- **Well:** `10971X0155/PD5` (CORNEILLA)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 7.532 m NGF (17 weeks); **change vs. reference:** -1.033 ± 0.013 m (= sum of contributions)
- **Mean observed head:** n/a m NGF (0/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | n/a | n/a | 8.111 | -0.88 (bas) |
| 2023-07 | n/a | n/a | 7.755 | -0.43 (modérément bas) |
| 2023-08 | n/a | n/a | 7.077 | -0.18 (autour de la moyenne) |
| 2023-09 | n/a | n/a | 7.131 | -0.06 (autour de la moyenne) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 0/17 weeks (0.0 % of window, 0.0 % of observed); suspect placeholders 17/17 (100.0 %); imputed routed pumping 5.4 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.209 ± 0.052 | 100 % | qualified |
| Pumping on the graph's links (`pumping_attributed`) | -0.006 ± 0.001 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | -0.004 ± 0.001 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | -0.814 ± 0.049 | 100 % | qualified |
| **Total (sum of contributions)** | **-1.033 ± 0.013** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *qualified* (low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.21 m of the simulated head at 10971X0155/PD5 over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage). Caveat: none of the observed weeks is validated.
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)).
- **River stage proxy** (`river`) — *qualified* (low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.81 m of the simulated head at 10971X0155/PD5 over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge). Caveat: none of the observed weeks is validated.

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6440_17370` | 0.5148 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6520_17370` | 0.1902 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6440_17290` | 0.1560 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6520_17290` | 0.1390 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6440_17370` | 0.1777 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6360_17290` | 0.1571 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6440_17290` | 0.1284 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6520_17450` | 0.0938 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6440_17450` | 0.0907 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6360_17450` | 0.0891 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6360_17370` | 0.0817 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6440_17530` | 0.0453 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6360_17210` | 0.0365 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6520_17370` | 0.0336 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6280_17450` | 0.0254 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6520_17290` | 0.0164 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6360_17530` | 0.0129 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6280_17370` | 0.0042 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6600_17290` | 0.0023 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6600_17450` | 0.0022 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| regional outcrop | `6200_17370` | 0.0013 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| overlying leakage | `6520_17370` | 0.9279 | `718BP03` — Alluvions récentes du Reart |
| overlying leakage | `6440_17370` | 0.0721 | `718BP03` — Alluvions récentes du Reart |

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| Le Tech à Argelès-sur-Mer - Pont d'Elne | `Y028406001` | over cover | `671AA00` | confident |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
