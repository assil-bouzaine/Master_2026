# Explanation report — F3 TOR3 (`10912X0110/TOR3`)

- **Well:** `10912X0110/TOR3` (F3 TOR3)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** an average year at the same time (2005–2019 forcing)

## Simulated and observed

- **Mean simulated head:** 1.748 m NGF (17 weeks); **change vs. reference:** +0.292 ± 0.303 m (= sum of contributions)
- **Mean observed head:** 1.345 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 1.640 | -2.13 (très bas) | 2.014 | -1.11 (bas) |
| 2023-07 | 1.391 | -1.28 (bas) | 1.778 | -0.43 (modérément bas) |
| 2023-08 | 1.110 | -0.84 (modérément bas) | 1.592 | +0.08 (autour de la moyenne) |
| 2023-09 | 1.230 | -0.65 (modérément bas) | 1.602 | +0.04 (autour de la moyenne) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 11.1 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.367 ± 0.289 | 70 % | withheld |
| Pumping on the graph's links (`pumping_attributed`) | +0.094 ± 0.010 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.116 ± 0.014 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.449 ± 0.029 | 100 % | accepted |
| **Total (sum of contributions)** | **+0.292 ± 0.303** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *withheld* (low sign agreement across starts (< 80 %) (`low_sign_agreement`)).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (high imputed pumping share (> 10 %) (`high_imputed_pumping_share`); knowledge-graph path rests only on probable links (`probable_only`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (high imputed pumping share (> 10 %) (`high_imputed_pumping_share`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *accepted*: Compared with an average year at the same time (2005–2019 forcing), the model attributes a rise of 0.45 m of the simulated head at 10912X0110/TOR3 over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge).

## Records behind each stated driver

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| L'Agly à Estagel [Mas de Jau] | `Y066404001` | over cover | `671AA00` | confident |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
