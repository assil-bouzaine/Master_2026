# Explanation report — NYLS PONTEILLA (`10964X0119/NYLS-1`)

- **Well:** `10964X0119/NYLS-1` (NYLS PONTEILLA)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 51.647 m NGF (17 weeks); **change vs. reference:** -2.067 ± 0.116 m (= sum of contributions)
- **Mean observed head:** 51.458 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 51.725 | -1.94 (très bas) | 52.231 | -1.94 (très bas) |
| 2023-07 | 51.498 | -1.94 (très bas) | 51.828 | -1.94 (très bas) |
| 2023-08 | 51.339 | -1.96 (très bas) | 51.382 | -1.96 (très bas) |
| 2023-09 | 51.261 | -1.94 (très bas) | 51.102 | -1.94 (très bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 0/17 weeks (0.0 % of window, 0.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 5.3 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -1.520 ± 0.081 | 100 % | qualified |
| Pumping on the graph's links (`pumping_attributed`) | +0.018 ± 0.006 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | -0.565 ± 0.070 | 100 % | qualified |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.000 ± 0.000 | 100 % | withheld |
| **Total (sum of contributions)** | **-2.067 ± 0.116** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *qualified* (low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 1.52 m of the simulated head at 10964X0119/NYLS-1 over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage). Caveat: none of the observed weeks is validated.
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *qualified* (low share of validated observed weeks (< 50 %) (`low_validated_observation_share`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.57 m of the simulated head at 10964X0119/NYLS-1 over the period from 1 June to 30 September 2023 to the groundwater pumping nearby that no link attributes to the well's unit. Caveat: none of the observed weeks is validated. Caveat: 5.3 % of the routed pumping volume is imputed.
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)).
- **River stage proxy** (`river`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6440_17370` | 0.6681 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6360_17370` | 0.2011 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6440_17290` | 0.1052 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6360_17290` | 0.0253 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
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

### Unattributed pumping nearby (`pumping_unattributed`)

- **Facilities:** 139 groundwater facilities within 5 km (89 with a declared 2023 BNPE volume); **total declared 2023 volume:** 2,440,745 m³.
- These facilities' link to the well's unit is not selected by the `main` export policy (possible or unattributed links).

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
