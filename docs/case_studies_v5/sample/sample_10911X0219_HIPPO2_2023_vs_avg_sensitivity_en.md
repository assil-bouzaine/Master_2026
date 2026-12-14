# Explanation report — HIPPO2 (`10911X0219/HIPPO2`)

- **Well:** `10911X0219/HIPPO2` (HIPPO2)
- **Monitored unit:** `671AB01` — Alluvions anciennes de l'Agly
- **Aquifer group:** ancient alluvium
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 1.220 m NGF (17 weeks); **change vs. reference:** -0.712 ± 0.010 m (= sum of contributions)
- **Mean observed head:** 1.092 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 1.273 | -2.11 (très bas) | 1.367 | -2.11 (très bas) |
| 2023-07 | 1.147 | -2.11 (très bas) | 1.238 | -2.11 (très bas) |
| 2023-08 | 1.014 | -2.11 (très bas) | 1.147 | -2.11 (très bas) |
| 2023-09 | 0.919 | -2.13 (très bas) | 1.123 | -2.13 (très bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 6.4 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.673 ± 0.010 | 100 % | accepted |
| Pumping on the graph's links (`pumping_attributed`) | +0.000 ± 0.000 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | -0.039 ± 0.003 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.000 ± 0.000 | 100 % | withheld |
| **Total (sum of contributions)** | **-0.712 ± 0.010** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.67 m of the simulated head at 10911X0219/HIPPO2 over the period from 1 June to 30 September 2023 to the recharge proxies (local outcrop, regional outcrop and overlying-unit leakage).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).

## Records behind each stated driver

### Recharge proxy (`recharge`)

| Channel | Weather cell | Weight | Outcrop unit |
|---|---|---:|---|
| local outcrop | `6520_17530` | 0.5559 | `671AB01` — Alluvions anciennes de l'Agly |
| local outcrop | `6440_17530` | 0.3256 | `671AB01` — Alluvions anciennes de l'Agly |
| local outcrop | `6520_17610` | 0.1139 | `671AB01` — Alluvions anciennes de l'Agly |
| local outcrop | `6440_17610` | 0.0046 | `671AB01` — Alluvions anciennes de l'Agly |
| regional outcrop | `6440_17530` | 0.4996 | `671AB01` — Alluvions anciennes de l'Agly |
| regional outcrop | `6520_17530` | 0.2166 | `671AB01` — Alluvions anciennes de l'Agly |
| regional outcrop | `6520_17610` | 0.1728 | `671AB01` — Alluvions anciennes de l'Agly |
| regional outcrop | `6440_17610` | 0.1089 | `671AB01` — Alluvions anciennes de l'Agly |
| regional outcrop | `6360_17530` | 0.0021 | `671AB01` — Alluvions anciennes de l'Agly |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
