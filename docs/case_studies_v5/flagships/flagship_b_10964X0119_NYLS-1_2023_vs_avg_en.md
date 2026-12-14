# Explanation report — NYLS PONTEILLA (`10964X0119/NYLS-1`)

- **Well:** `10964X0119/NYLS-1` (NYLS PONTEILLA)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** an average year at the same time (2005–2019 forcing)

## Simulated and observed

- **Mean simulated head:** 51.647 m NGF (17 weeks); **change vs. reference:** -0.555 ± 0.509 m (= sum of contributions)
- **Mean observed head:** 51.458 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 51.725 | -1.94 (très bas) | 52.231 | -1.94 (très bas) |
| 2023-07 | 51.498 | -1.94 (très bas) | 51.828 | -1.94 (très bas) |
| 2023-08 | 51.339 | -1.96 (très bas) | 51.382 | -1.96 (très bas) |
| 2023-09 | 51.261 | -1.94 (très bas) | 51.102 | -1.94 (très bas) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 0/17 weeks (0.0 % of window, 0.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 5.3 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.011 ± 0.457 | 30 % | withheld |
| Pumping on the graph's links (`pumping_attributed`) | +0.018 ± 0.006 | 100 % | withheld |
| Unattributed pumping nearby (`pumping_unattributed`) | -0.562 ± 0.069 | 100 % | qualified |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | +0.000 ± 0.000 | 100 % | withheld |
| **Total (sum of contributions)** | **-0.555 ± 0.509** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *withheld* (low sign agreement across starts (< 80 %) (`low_sign_agreement`); small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)).
- **Pumping on the graph's links** (`pumping_attributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Unattributed pumping nearby** (`pumping_unattributed`) — *qualified* (low share of validated observed weeks (< 50 %) (`low_validated_observation_share`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)): Compared with an average year at the same time (2005–2019 forcing), the model attributes a lowering of 0.56 m of the simulated head at 10964X0119/NYLS-1 over the period from 1 June to 30 September 2023 to the groundwater pumping nearby that no link attributes to the well's unit. Caveat: none of the observed weeks is validated. Caveat: 5.3 % of the routed pumping volume is imputed.
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)).
- **River stage proxy** (`river`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); low share of validated observed weeks (< 50 %) (`low_validated_observation_share`)).

## Records behind each stated driver

### Unattributed pumping nearby (`pumping_unattributed`)

- **Facilities:** 139 groundwater facilities within 5 km (89 with a declared 2023 BNPE volume); **total declared 2023 volume:** 2,440,745 m³.
- These facilities' link to the well's unit is not selected by the `main` export policy (possible or unattributed links).

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
