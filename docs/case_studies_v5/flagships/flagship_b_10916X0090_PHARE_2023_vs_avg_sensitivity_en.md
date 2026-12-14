# Explanation report — CANET PHARE (`10916X0090/PHARE`)

- **Well:** `10916X0090/PHARE` (CANET PHARE)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 0.904 m NGF (17 weeks); **change vs. reference:** +0.183 ± 0.004 m (= sum of contributions)
- **Mean observed head:** 0.932 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 1.274 | +0.75 (modérément haut) | 1.009 | -0.75 (modérément bas) |
| 2023-07 | 0.873 | +0.55 (modérément haut) | 0.850 | +0.55 (modérément haut) |
| 2023-08 | 0.607 | +1.11 (haut) | 0.832 | +1.50 (très haut) |
| 2023-09 | 0.989 | +0.86 (haut) | 0.939 | +0.75 (modérément haut) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 3.2 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.124 ± 0.005 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | +0.139 ± 0.009 | 100 % | qualified |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.005 ± 0.004 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.162 ± 0.009 | 100 % | accepted |
| **Total (sum of contributions)** | **+0.183 ± 0.004** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.12 m of the simulated head at 10916X0090/PHARE over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *qualified* (imputed routed pumping volume (0–10 %) (`imputed_pumping`); knowledge-graph path rests only on probable links (`probable_only`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a rise of 0.14 m of the simulated head at 10916X0090/PHARE over the period from 1 June to 30 September 2023 to the groundwater pumping on the well's knowledge-graph links. Caveat: 3.21 % of the routed pumping volume is imputed. Caveat: the knowledge-graph path rests only on probable links.
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a rise of 0.16 m of the simulated head at 10916X0090/PHARE over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6520_17450` | 0.9146 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6600_17450` | 0.0854 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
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
| overlying leakage | `6520_17450` | 0.5327 | `718BP02` — Alluvions récentes de la Têt |
| overlying leakage | `6600_17450` | 0.3369 | `718BP02` — Alluvions récentes de la Têt |
| overlying leakage | `6600_17530` | 0.0877 | `718BP02` — Alluvions récentes de la Têt |
| overlying leakage | `6520_17530` | 0.0426 | `718BP02` — Alluvions récentes de la Têt |

### Pumping on the graph's links (`pumping_attributed`)

Showing top 5 of 12 linked facilities by declared 2023 volume (12/12 have a 2023 BNPE declaration; these 5 facilities carry 62.4 % of the routed attributed pumping volume):

| Label | BNPE code | Use | Unit / group | Distance (m) | Confidence | Declared volume (2023, m³) |
|---|---|---|---|---:|---|---:|
| FORAGE EN NAPPE PROFONDE  F10 | `OPR0000645432` | drinking water | 671AA00 | 3,987 | probable | 281,990 |
| FORAGE EN NAPPE PROFONDE L'OLIOUL | `OPR0000059489` | drinking water | 671AA00 | 2,647 | probable | 246,597 |
| FORAGE EN NAPPE PROFONDE  F8 | `OPR0000058851` | drinking water | 671AA00 | 3,987 | probable | 213,464 |
| FORAGE EN NAPPE PROFONDE F4 | `OPR0000645436` | drinking water | 671AA00 | 3,987 | probable | 213,453 |
| FORAGE EN NAPPE PROFONDE SOURIBE | `OPR0000059488` | drinking water | 671AA00 | 2,647 | probable | 205,076 |

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| La Têt [partielle] à Perpignan [Pont-Joffre] | `Y047403001` | over cover | `671AA00` | confident |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
