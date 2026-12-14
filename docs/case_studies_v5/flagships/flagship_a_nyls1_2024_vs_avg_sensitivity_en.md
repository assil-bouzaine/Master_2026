# Explanation report — NYLS PONTEILLA (`10964X0119/NYLS-1`)

- **Well:** `10964X0119/NYLS-1` (NYLS PONTEILLA)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2024 (`2024-06-01` to `2024-09-30`, 18 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 51.052 m NGF (18 weeks); **change vs. reference:** -2.626 ± 0.097 m (= sum of contributions)
- **Mean observed head:** 50.455 m NGF (18/18 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2024-06 | 50.653 | -1.94 (très bas) | 51.672 | -1.94 (très bas) |
| 2024-07 | 50.506 | -1.94 (très bas) | 51.301 | -1.94 (très bas) |
| 2024-08 | 50.375 | -1.96 (très bas) | 50.855 | -1.96 (très bas) |
| 2024-09 | 50.278 | -1.94 (très bas) | 50.391 | -1.94 (très bas) |

- **Data quality:** observed 18/18 weeks (100.0 %); strictly validated 0/18 weeks (0.0 % of window, 0.0 % of observed); suspect placeholders 0/18 (0.0 %); imputed routed pumping 8.7 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -2.132 ± 0.057 | 100 % | qualified |
| Pumping on the graph's links (`pumping_attributed`) | +0.018 ± 0.006 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | -0.512 ± 0.068 | 100 % | qualified |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.000 ± 0.000 | 100 % | withheld |
| **Total (sum of contributions)** | **-2.626 ± 0.097** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *qualified* (low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 2.13 m of the simulated head at 10964X0119/NYLS-1 over the period from 1 June to 30 September 2024 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage). Caveat: none of the observed weeks is validated.
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *qualified* (low share of validated observed weeks (< 50 %) (`low_validated_observation_share`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.51 m of the simulated head at 10964X0119/NYLS-1 over the period from 1 June to 30 September 2024 to the groundwater pumping nearby that no link attributes to the well's unit. Caveat: none of the observed weeks is validated. Caveat: 8.69 % of the routed pumping volume is imputed.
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

- **Facilities:** 139 groundwater facilities within 5 km (100 with a declared 2024 BNPE volume); **total declared 2024 volume:** 2,535,423 m³.
- These facilities' link to the well's unit is not selected by the `main` export policy (possible or unattributed links).

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
