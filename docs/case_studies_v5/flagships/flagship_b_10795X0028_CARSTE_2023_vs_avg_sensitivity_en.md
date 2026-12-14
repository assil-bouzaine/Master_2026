# Explanation report — P102 FONTDAME (`10795X0028/CARSTE`)

- **Well:** `10795X0028/CARSTE` (P102 FONTDAME)
- **Monitored unit:** `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly)
- **Aquifer group:** Corbières karst
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 1.862 m NGF (17 weeks); **change vs. reference:** -0.241 ± 0.016 m (= sum of contributions)
- **Mean observed head:** 1.755 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 1.722 | -2.02 (très bas) | 1.889 | -2.02 (très bas) |
| 2023-07 | 1.795 | -2.02 (très bas) | 1.838 | -2.02 (très bas) |
| 2023-08 | 1.745 | -2.02 (très bas) | 1.851 | -2.02 (très bas) |
| 2023-09 | 1.745 | -1.71 (très bas) | 1.875 | -1.71 (très bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 2.9 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.241 ± 0.016 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | +0.000 ± 0.000 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.000 ± 0.000 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.000 ± 0.000 | 100 % | withheld |
| **Total (sum of contributions)** | **-0.241 ± 0.016** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.24 m of the simulated head at 10795X0028/CARSTE over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6440_17610` | 0.4962 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| local outcrop | `6520_17610` | 0.3992 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| local outcrop | `6520_17690` | 0.0761 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| local outcrop | `6440_17690` | 0.0285 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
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

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
