# Explanation report — TERRATS (`10963X0059/MEDALU`)

- **Well:** `10963X0059/MEDALU` (TERRATS)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** an average year at the same time (2005–2019 forcing)

## Simulated and observed

- **Mean simulated head:** 102.410 m NGF (17 weeks); **change vs. reference:** +0.148 ± 0.814 m (= sum of contributions)
- **Mean observed head:** 102.209 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 102.431 | -2.11 (très bas) | 102.726 | -1.82 (très bas) |
| 2023-07 | 102.309 | -2.10 (très bas) | 102.512 | -2.10 (très bas) |
| 2023-08 | 102.078 | -2.09 (très bas) | 102.277 | -2.09 (très bas) |
| 2023-09 | 101.991 | -2.09 (très bas) | 102.101 | -2.09 (très bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 8.9 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | +0.118 ± 0.820 | 70 % | withheld |
| Pumping on the graph's links (`pumping_attributed`) | -0.001 ± 0.001 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.031 ± 0.008 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.000 ± 0.000 | 100 % | withheld |
| **Total (sum of contributions)** | **+0.148 ± 0.814** | 80 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *withheld* (low sign agreement across starts (< 80 %) (`low_sign_agreement`)).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).

## Records behind each stated driver

No driver group has an accepted or qualified statement in this window, so no driver records are listed.

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
