# Explanation report — THUIR (`10963X0090/CARRIE`)

- **Well:** `10963X0090/CARRIE` (THUIR)
- **Monitored unit:** `760AE09`
- **Aquifer group:** other
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 141.709 m NGF (17 weeks); **change vs. reference:** -0.174 ± 0.003 m (= sum of contributions)
- **Mean observed head:** 136.834 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 136.974 | -1.59 (très bas) | 144.108 | -0.14 (autour de la moyenne) |
| 2023-07 | 136.854 | -1.59 (très bas) | 142.154 | -0.14 (autour de la moyenne) |
| 2023-08 | 136.765 | -1.53 (très bas) | 140.367 | -0.32 (modérément bas) |
| 2023-09 | 136.739 | -1.59 (très bas) | 140.093 | +0.14 (autour de la moyenne) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 10.1 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | +0.000 ± 0.000 | 100 % | withheld |
| Pumping on the graph's links (`pumping_attributed`) | +0.000 ± 0.000 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | -0.174 ± 0.003 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.000 ± 0.000 | 100 % | withheld |
| **Total (sum of contributions)** | **-0.174 ± 0.003** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (high imputed pumping share (> 10 %) (`high_imputed_pumping_share`); small contribution (< 0.05 m) (`small_contribution`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (high imputed pumping share (> 10 %) (`high_imputed_pumping_share`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).

## Records behind each stated driver

No driver group has an accepted or qualified statement in this window, so no driver records are listed.

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
