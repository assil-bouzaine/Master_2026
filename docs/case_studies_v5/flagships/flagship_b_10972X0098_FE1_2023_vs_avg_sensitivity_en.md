# Explanation report — SAINT-NAZAIRE (`10972X0098/FE1`)

- **Well:** `10972X0098/FE1` (SAINT-NAZAIRE)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 0.875 m NGF (17 weeks); **change vs. reference:** -0.109 ± 0.006 m (= sum of contributions)
- **Mean observed head:** 1.017 m NGF (16/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 1.249 | -0.43 (modérément bas) | 0.996 | -1.67 (très bas) |
| 2023-07 | 1.024 | -0.18 (autour de la moyenne) | 0.889 | -1.07 (bas) |
| 2023-08 | 0.886 | +0.88 (haut) | 0.801 | +0.30 (modérément haut) |
| 2023-09 | 0.873 | +1.67 (très haut) | 0.796 | +1.31 (très haut) |

- **Data quality:** observed 16/17 weeks (94.1 %); strictly validated 16/17 weeks (94.1 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 0.5 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.182 ± 0.003 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | +0.072 ± 0.005 | 100 % | qualified |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.000 ± 0.000 | 90 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.000 ± 0.000 | 100 % | withheld |
| **Total (sum of contributions)** | **-0.109 ± 0.006** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.18 m of the simulated head at 10972X0098/FE1 over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *qualified* (imputed routed pumping volume (0–10 %) (`imputed_pumping`); knowledge-graph path rests only on probable links (`probable_only`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a rise of 0.07 m of the simulated head at 10972X0098/FE1 over the period from 1 June to 30 September 2023 to the groundwater pumping on the well's knowledge-graph links. Caveat: 0.515 % of the routed pumping volume is imputed. Caveat: the knowledge-graph path rests only on probable links.
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6520_17370` | 0.7857 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6520_17450` | 0.1719 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6600_17370` | 0.0423 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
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
| overlying leakage | `6520_17370` | 0.6079 | `718BP04` — Alluvions récentes du Tech |
| overlying leakage | `6600_17370` | 0.3690 | `718BP04` — Alluvions récentes du Tech |
| overlying leakage | `6600_17290` | 0.0128 | `718BP04` — Alluvions récentes du Tech |
| overlying leakage | `6520_17290` | 0.0104 | `718BP04` — Alluvions récentes du Tech |

### Pumping on the graph's links (`pumping_attributed`)

Showing top 5 of 17 linked facilities by declared 2023 volume (15/17 have a 2023 BNPE declaration; these 5 facilities carry 55.1 % of the routed attributed pumping volume):

| Label | BNPE code | Use | Unit / group | Distance (m) | Confidence | Declared volume (2023, m³) |
|---|---|---|---|---:|---|---:|
| FORAGE DANS NAPPE F5 CAM DE LA FOUN | `OPR0000059377` | drinking water | 671AA00 | 2,354 | probable | 364,040 |
| FORAGE DANS NAPPE LIEU-DIT DE LA NEGADE | `OPR0000612215` | drinking water | 671AA00 | 4,277 | probable | 351,761 |
| FORAGE EN NAPPE PROFONDE  F10 | `OPR0000645432` | drinking water | 671AA00 | 4,575 | probable | 281,990 |
| FORAGE EN NAPPE PROFONDE  F8 | `OPR0000058851` | drinking water | 671AA00 | 4,575 | probable | 213,464 |
| FORAGE EN NAPPE PROFONDE F4 | `OPR0000645436` | drinking water | 671AA00 | 4,575 | probable | 213,453 |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
