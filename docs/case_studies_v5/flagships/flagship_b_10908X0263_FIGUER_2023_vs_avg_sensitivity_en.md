# Explanation report — PARC DUCUP (`10908X0263/FIGUER`)

- **Well:** `10908X0263/FIGUER` (PARC DUCUP)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 46.789 m NGF (17 weeks); **change vs. reference:** +0.343 ± 0.034 m (= sum of contributions)
- **Mean observed head:** 46.987 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 47.198 | +0.04 (autour de la moyenne) | 47.096 | -0.12 (autour de la moyenne) |
| 2023-07 | 46.829 | +0.46 (modérément haut) | 46.670 | +0.37 (modérément haut) |
| 2023-08 | 46.900 | +0.65 (modérément haut) | 46.600 | +0.37 (modérément haut) |
| 2023-09 | 47.060 | +0.46 (modérément haut) | 46.819 | +0.29 (modérément haut) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 1.4 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.117 ± 0.005 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | +0.572 ± 0.032 | 100 % | qualified |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.020 ± 0.014 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | -0.132 ± 0.015 | 100 % | accepted |
| **Total (sum of contributions)** | **+0.343 ± 0.034** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.12 m of the simulated head at 10908X0263/FIGUER over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *qualified* (imputed routed pumping volume (0–10 %) (`imputed_pumping`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a rise of 0.57 m of the simulated head at 10908X0263/FIGUER over the period from 1 June to 30 September 2023 to the groundwater pumping on the well's knowledge-graph links. Caveat: 1.36 % of the routed pumping volume is imputed.
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.13 m of the simulated head at 10908X0263/FIGUER over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6440_17450` | 0.4159 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6440_17370` | 0.3912 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6360_17450` | 0.1688 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| local outcrop | `6360_17370` | 0.0242 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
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
| overlying leakage | `6440_17450` | 0.4208 | `671AB02` — Alluvions anciennes de la Têt |
| overlying leakage | `6360_17370` | 0.2386 | `671AB02` — Alluvions anciennes de la Têt |
| overlying leakage | `6360_17450` | 0.1817 | `671AB02` — Alluvions anciennes de la Têt |
| overlying leakage | `6440_17370` | 0.1589 | `671AB02` — Alluvions anciennes de la Têt |

### Pumping on the graph's links (`pumping_attributed`)

Showing top 5 of 13 linked facilities by declared 2023 volume (9/13 have a 2023 BNPE declaration; these 5 facilities carry 78.4 % of the routed attributed pumping volume):

| Label | BNPE code | Use | Unit / group | Distance (m) | Confidence | Declared volume (2023, m³) |
|---|---|---|---|---:|---|---:|
| FORAGE EN NAPPE ELS HORTS | `OPR0000059383` | drinking water | 671AA00 | 3,367 | probable | 489,203 |
| FORAGE DANS NAPPE F3 - CLAIRFONT | `OPR0000626028` | drinking water | 671AA00 | 1,682 | confident | 429,024 |
| FORAGE DANS NAPPE F2 LES CORONES | `OPR0000059545` | drinking water | 671AA00 | 4,115 | probable | 421,128 |
| FORAGE DANS NAPPE F2 LA COUMETTE | `OPR0000059381` | drinking water | 671AA00 | 3,367 | probable | 276,758 |
| FORAGE DANS NAPPE F3 A L'OUILLASTRE | `OPR0000059384` | drinking water | 671AA00 | 3,367 | probable | 273,652 |

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| La Têt [partielle] à Perpignan [Pont-Joffre] | `Y047403001` | on outcrop, over cover | `671AA00` | confident |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
