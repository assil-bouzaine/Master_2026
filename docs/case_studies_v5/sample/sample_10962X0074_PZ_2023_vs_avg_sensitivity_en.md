# Explanation report — CORBERE (`10962X0074/PZ`)

- **Well:** `10962X0074/PZ` (CORBERE)
- **Monitored unit:** `671AB02` — Alluvions anciennes de la Têt
- **Aquifer group:** ancient alluvium
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 135.639 m NGF (17 weeks); **change vs. reference:** -1.158 ± 0.167 m (= sum of contributions)
- **Mean observed head:** 137.043 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 137.019 | n/a | 135.905 | n/a |
| 2023-07 | 137.091 | n/a | 135.809 | n/a |
| 2023-08 | 136.996 | n/a | 135.564 | n/a |
| 2023-09 | 137.053 | n/a | 135.234 | n/a |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 1.7 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.321 ± 0.038 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | +0.091 ± 0.188 | 100 % | qualified |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.079 ± 0.023 | 100 % | qualified |
| Canal diversions (`canal`) | -0.655 ± 0.047 | 100 % | accepted |
| River stage proxy (`river`) | -0.352 ± 0.027 | 100 % | accepted |
| **Total (sum of contributions)** | **-1.158 ± 0.167** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.32 m of the simulated head at 10962X0074/PZ over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *qualified* (imputed routed pumping volume (0–10 %) (`imputed_pumping`); knowledge-graph path rests only on probable links (`probable_only`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a rise of 0.09 m of the simulated head at 10962X0074/PZ over the period from 1 June to 30 September 2023 to the groundwater pumping on the well's knowledge-graph links. Caveat: 1.68 % of the routed pumping volume is imputed. Caveat: the knowledge-graph path rests only on probable links.
- **Unattributed pumping nearby** (`pumping_unattributed`) — *qualified* (imputed routed pumping volume (0–10 %) (`imputed_pumping`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a rise of 0.08 m of the simulated head at 10962X0074/PZ over the period from 1 June to 30 September 2023 to the groundwater pumping nearby that no link attributes to the well's unit. Caveat: 1.68 % of the routed pumping volume is imputed.
- **Canal diversions** (`canal`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.65 m of the simulated head at 10962X0074/PZ over the period from 1 June to 30 September 2023 to the canal diversions (return-flow proxy).
- **River stage proxy** (`river`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.35 m of the simulated head at 10962X0074/PZ over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6280_17370` | 0.5806 | `671AB02` — Alluvions anciennes de la Têt |
| local outcrop | `6360_17370` | 0.2542 | `671AB02` — Alluvions anciennes de la Têt |
| local outcrop | `6280_17450` | 0.1164 | `671AB02` — Alluvions anciennes de la Têt |
| local outcrop | `6360_17450` | 0.0477 | `671AB02` — Alluvions anciennes de la Têt |
| local outcrop | `6200_17370` | 0.0011 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6360_17370` | 0.3720 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6440_17450` | 0.2167 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6280_17370` | 0.1759 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6360_17450` | 0.1068 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6440_17370` | 0.0501 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6280_17450` | 0.0353 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6520_17450` | 0.0234 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6440_17530` | 0.0141 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6200_17370` | 0.0031 | `671AB02` — Alluvions anciennes de la Têt |
| regional outcrop | `6520_17530` | 0.0027 | `671AB02` — Alluvions anciennes de la Têt |

### Pumping on the graph's links (`pumping_attributed`)

Showing top 4 of 4 linked facilities by declared 2023 volume (3/4 have a 2023 BNPE declaration; these 4 facilities carry 100.0 % of the routed attributed pumping volume):

| Label | BNPE code | Use | Unit / group | Distance (m) | Confidence | Declared volume (2023, m³) |
|---|---|---|---|---:|---|---:|
| PUITS DANS NAPPE MAS DEL CONTE - LE SOLER | `OPR0000059398` | drinking water | alluvium | 3,104 | probable | 2,326,894 |
| FORAGE DANS NAPPE C3-1 | `OPR0000059404` | drinking water | alluvium | 3,104 | probable | 330,937 |
| FORAGE DANS NAPPE FONT DE LA MILLE | `OPR0000600002` | drinking water | alluvium | 4,454 | probable | 318,527 |
| FORAGE DANS NAPPE FONT DE LA MILLE | `OPR0000059104` | drinking water | alluvium | 4,454 | probable | n/a |

### Unattributed pumping nearby (`pumping_unattributed`)

- **Facilities:** 146 groundwater facilities within 5 km (101 with a declared 2023 BNPE volume); **total declared 2023 volume:** 6,630,802 m³.
- These facilities' link to the well's unit is not selected by the `main` export policy (possible or unattributed links).

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| La Têt [partielle] à Rodès | `Y046403001` | documented lateral | `671AB02` | confident |

### Canal diversions (`canal`)

- **Intake group:** Tet basin canal diversions (surface-water irrigation and canal intakes of the plain (the canal input of the models)) (`canal:Tet`; unit `671AB02`, confidence: confident).

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
