# Explanation report — ORTAFFA (`10971X0198/LAFAR`)

- **Well:** `10971X0198/LAFAR` (ORTAFFA)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 23.954 m NGF (17 weeks); **change vs. reference:** -0.077 ± 0.017 m (= sum of contributions)
- **Mean observed head:** 23.867 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 23.992 | -1.67 (très bas) | 24.053 | -1.67 (très bas) |
| 2023-07 | 23.873 | -1.67 (très bas) | 23.950 | -1.67 (très bas) |
| 2023-08 | 23.764 | -1.96 (très bas) | 23.881 | -1.28 (bas) |
| 2023-09 | 23.838 | -1.31 (très bas) | 23.935 | -0.71 (modérément bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 6.1 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.008 ± 0.001 | 100 % | withheld |
| Pumping on the graph's links (`pumping_attributed`) | +0.000 ± 0.000 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | -0.021 ± 0.027 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | -0.049 ± 0.013 | 100 % | withheld |
| **Total (sum of contributions)** | **-0.077 ± 0.017** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`); knowledge-graph path rests only on probable links (`probable_only`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).

## Records behind each stated driver

No driver group has an accepted or qualified statement in this window, so no driver records are listed.

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
