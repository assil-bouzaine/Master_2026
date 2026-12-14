# Explanation report — 10906X0061/BOIS (`10906X0061/BOIS`)

- **Well:** `10906X0061/BOIS` (10906X0061/BOIS)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** an average year at the same time (2005–2019 forcing)

## Simulated and observed

- **Mean simulated head:** 105.034 m NGF (17 weeks); **change vs. reference:** -0.224 ± 0.011 m (= sum of contributions)
- **Mean observed head:** 105.317 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 105.405 | +0.43 (modérément haut) | 105.133 | -1.38 (très bas) |
| 2023-07 | 105.313 | +0.18 (autour de la moyenne) | 105.032 | -1.47 (très bas) |
| 2023-08 | 105.279 | +0.57 (modérément haut) | 104.986 | -1.47 (très bas) |
| 2023-09 | 105.272 | +0.18 (autour de la moyenne) | 104.985 | -1.47 (très bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 5.4 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.035 ± 0.012 | 100 % | withheld |
| Pumping on the graph's links (`pumping_attributed`) | +0.001 ± 0.000 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.006 ± 0.001 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | -0.195 ± 0.009 | 100 % | accepted |
| **Total (sum of contributions)** | **-0.224 ± 0.011** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *accepted*: Compared with an average year at the same time (2005–2019 forcing), the model attributes a lowering of 0.20 m of the simulated head at 10906X0061/BOIS over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge).

## Records behind each stated driver

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| La Têt [partielle] à Rodès | `Y046403001` | over cover | `671AA00` | confident |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
