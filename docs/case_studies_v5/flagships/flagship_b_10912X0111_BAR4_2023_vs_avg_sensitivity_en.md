# Explanation report — BARCARES/ Plage N4 (`10912X0111/BAR4`)

- **Well:** `10912X0111/BAR4` (BARCARES/ Plage N4)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 0.553 m NGF (17 weeks); **change vs. reference:** +0.065 ± 0.018 m (= sum of contributions)
- **Mean observed head:** 1.064 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 1.275 | -0.20 (autour de la moyenne) | 0.818 | -1.30 (très bas) |
| 2023-07 | 1.153 | +0.20 (autour de la moyenne) | 0.598 | -1.13 (bas) |
| 2023-08 | 0.923 | +0.86 (haut) | 0.402 | -0.04 (autour de la moyenne) |
| 2023-09 | 0.882 | +0.86 (haut) | 0.384 | +0.12 (autour de la moyenne) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 7.0 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.414 ± 0.017 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | +0.114 ± 0.008 | 100 % | qualified |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.036 ± 0.014 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.328 ± 0.019 | 100 % | accepted |
| **Total (sum of contributions)** | **+0.065 ± 0.018** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.41 m of the simulated head at 10912X0111/BAR4 over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *qualified* (imputed routed pumping volume (0–10 %) (`imputed_pumping`); knowledge-graph path rests only on probable links (`probable_only`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a rise of 0.11 m of the simulated head at 10912X0111/BAR4 over the period from 1 June to 30 September 2023 to the groundwater pumping on the well's knowledge-graph links. Caveat: 7.02 % of the routed pumping volume is imputed. Caveat: the knowledge-graph path rests only on probable links.
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a rise of 0.33 m of the simulated head at 10912X0111/BAR4 over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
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
| overlying leakage | `6520_17530` | 0.5468 | `718BP01` — Alluvions récentes de l'Agly |
| overlying leakage | `6600_17530` | 0.2562 | `718BP01` — Alluvions récentes de l'Agly |
| overlying leakage | `6600_17610` | 0.1081 | `718BP01` — Alluvions récentes de l'Agly |
| overlying leakage | `6520_17610` | 0.0889 | `718BP01` — Alluvions récentes de l'Agly |

### Pumping on the graph's links (`pumping_attributed`)

Showing top 5 of 12 linked facilities by declared 2023 volume (8/12 have a 2023 BNPE declaration; these 5 facilities carry 80.8 % of the routed attributed pumping volume):

| Label | BNPE code | Use | Unit / group | Distance (m) | Confidence | Declared volume (2023, m³) |
|---|---|---|---|---:|---|---:|
| FORAGE DS NAPPE F2 LA SALANQUE LIEU-DIT LA VILLE | `OPR0000612274` | drinking water | 671AA00 | 3,726 | probable | 405,676 |
| FORAGE F1 EN NAPPE PROFONDE LE STADE | `OPR0000059605` | drinking water | 671AA00 | 4,285 | probable | 269,315 |
| FORAGE DANS NAPPE PROFONDE F4 CAMP MILITAIRE | `OPR0000059474` | drinking water | 671AA00 | 3,726 | probable | 260,613 |
| FORAGE DANS NAPPE PROFONDE F3 D'AL PRATS | `OPR0000059473` | drinking water | 671AA00 | 3,726 | probable | 210,381 |
| FORAGE DANS NAPPE F2 NAPPE 3 LIEU-DIT CAMPS DE LA MARIA | `OPR0000059472` | drinking water | 671AA00 | 3,726 | probable | 159,162 |

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| L'Agly à Estagel [Mas de Jau] | `Y066404001` | over cover | `671AA00` | confident |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
