# Explanation report — BAIXAS (`10904X0104/PIEZO`)

- **Well:** `10904X0104/PIEZO` (BAIXAS)
- **Monitored unit:** `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly)
- **Aquifer group:** Corbières karst
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 23.501 m NGF (17 weeks); **change vs. reference:** -10.790 ± 0.162 m (= sum of contributions)
- **Mean observed head:** 22.568 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 21.117 | -1.91 (très bas) | 23.654 | -1.91 (très bas) |
| 2023-07 | 25.085 | -1.94 (très bas) | 23.813 | -1.94 (très bas) |
| 2023-08 | 21.404 | -1.96 (très bas) | 23.142 | -1.64 (très bas) |
| 2023-09 | 22.036 | -1.56 (très bas) | 23.316 | -1.56 (très bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 1.0 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -4.454 ± 0.221 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | +0.000 ± 0.000 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | -0.021 ± 0.009 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | -6.315 ± 0.331 | 100 % | accepted |
| **Total (sum of contributions)** | **-10.790 ± 0.162** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 4.45 m of the simulated head at 10904X0104/PIEZO over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 6.31 m of the simulated head at 10904X0104/PIEZO over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6360_17530` | 0.9440 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| local outcrop | `6440_17530` | 0.0560 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6440_17610` | 0.2208 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6360_17530` | 0.2135 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6440_17690` | 0.1620 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6360_17610` | 0.1003 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6280_17530` | 0.0898 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6520_17690` | 0.0826 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6520_17610` | 0.0757 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6200_17530` | 0.0246 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6360_17690` | 0.0166 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6440_17530` | 0.0081 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| regional outcrop | `6600_17690` | 0.0060 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| overlying leakage | `6440_17530` | 0.3771 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| overlying leakage | `6440_17450` | 0.2838 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| overlying leakage | `6360_17450` | 0.2142 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| overlying leakage | `6360_17530` | 0.1250 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| L'Agly à Estagel [Mas de Jau] | `Y066404001` | on outcrop, over cover | `681AM00` | confident |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
