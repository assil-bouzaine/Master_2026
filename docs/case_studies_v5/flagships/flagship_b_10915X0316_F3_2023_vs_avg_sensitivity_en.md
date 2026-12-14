# Explanation report — F3 PIA (`10915X0316/F3`)

- **Well:** `10915X0316/F3` (F3 PIA)
- **Monitored unit:** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Aquifer group:** Pliocene multilayer
- **Run:** `p5_M2_D_r1` (dataset `v5`, regime `R1`, arm `D`, export policy `main`, pumping reconstruction 1 (current; reconstructions 1, 2, 3 checked for sign agreement), protocol `stageB_gate3_ep486+296`, signs `gate3`, residual `none`, 10 starts)
- **Target period:** from 1 June to 30 September 2023 (`2023-06-01` to `2023-09-30`, 17 weeks)
- **Reference condition:** the seasonal mean of the model's contributions (2005–2019 training period)

## Simulated and observed

- **Mean simulated head:** 9.037 m NGF (17 weeks); **change vs. reference:** -0.637 ± 0.103 m (= sum of contributions)
- **Mean observed head:** 7.895 m NGF (17/17 non-placeholder observed weeks)

Monthly SGI and BRGM IPS class (frozen observed training reference up to 2019):

| Month | Observed head (m NGF) | Observed SGI (IPS class) | Simulated head (m NGF) | Simulated SGI (IPS class) |
|---|---:|---|---:|---|
| 2023-06 | 8.444 | -0.28 (modérément bas) | 9.546 | -0.28 (modérément bas) |
| 2023-07 | 8.144 | -0.34 (modérément bas) | 8.844 | -0.20 (autour de la moyenne) |
| 2023-08 | 7.621 | -0.28 (modérément bas) | 8.753 | +0.00 (autour de la moyenne) |
| 2023-09 | 7.310 | -0.32 (modérément bas) | 9.052 | +0.00 (autour de la moyenne) |

- **Data quality:** observed 17/17 weeks (100.0 %); strictly validated 17/17 weeks (100.0 % of window, 100.0 % of observed); suspect placeholders 0/17 (0.0 %); imputed routed pumping 4.1 %.

## What the model credits

| Report group | Contribution (m) | Sign agreement | Status |
|---|---:|---:|---|
| Recharge proxy (`recharge`) | -0.033 ± 0.005 | 100 % | withheld |
| Pumping on the graph's links (`pumping_attributed`) | -0.175 ± 0.050 | 100 % | qualified |
| Unattributed pumping nearby (`pumping_unattributed`) | +0.037 ± 0.038 | 100 % | withheld |
| Canal diversions (`canal`) | +0.000 ± 0.000 | 100 % | withheld |
| River stage proxy (`river`) | -0.466 ± 0.020 | 100 % | accepted |
| **Total (sum of contributions)** | **-0.637 ± 0.103** | 100 % | — |

### Statements

- **Recharge proxy** (`recharge`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **Pumping on the graph's links** (`pumping_attributed`) — *qualified* (imputed routed pumping volume (0–10 %) (`imputed_pumping`)): Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.17 m of the simulated head at 10915X0316/F3 over the period from 1 June to 30 September 2023 to the groundwater pumping on the well's knowledge-graph links. Caveat: 4.12 % of the routed pumping volume is imputed.
- **Unattributed pumping nearby** (`pumping_unattributed`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`); imputed routed pumping volume (0–10 %) (`imputed_pumping`)).
- **Canal diversions** (`canal`) — *withheld* (small contribution (< 0.05 m) (`small_contribution`)).
- **River stage proxy** (`river`) — *accepted*: Compared with the seasonal mean of the model's contributions (2005–2019 training period), the model attributes a lowering of 0.47 m of the simulated head at 10915X0316/F3 over the period from 1 June to 30 September 2023 to the river stage proxy (discharge at the nearest pool gauge).

## Records behind each stated driver

### Pumping on the graph's links (`pumping_attributed`)

Showing top 5 of 14 linked facilities by declared 2023 volume (10/14 have a 2023 BNPE declaration; these 5 facilities carry 68.0 % of the routed attributed pumping volume):

| Label | BNPE code | Use | Unit / group | Distance (m) | Confidence | Declared volume (2023, m³) |
|---|---|---|---|---:|---|---:|
| PUITS DANS NAPPE F6 | `OPR0000059276` | drinking water | 671AA00 | 716 | probable | 613,989 |
| FORAGE DANS NAPPE F3 - MAS ROMBAUD | `OPR0000059349` | drinking water | 671AA00 | 4,932 | confident | 408,698 |
| FORAGE DANS NAPPE F1 LES VIGNES | `OPR0000058807` | drinking water | 671AA00 | 2,616 | probable | 270,030 |
| FORAGE EN NAPPE PROFONDE MOULIN A SOUFRE F1 BIS | `OPR0000059351` | drinking water | 671AA00 | 4,932 | confident | 224,645 |
| PUITS DANS NAPPE DU CHATEAU D'EAU | `OPR0000638906` | drinking water | 671AA00 | 2,925 | probable | 185,301 |

### River stage proxy (`river`)

| Gauge | Code | Path type | Unit | Confidence |
|---|---|---|---|---|
| La Têt [partielle] à Perpignan [Pont-Joffre] | `Y047403001` | over cover | `671AA00` | confident |
| L'Agly à Estagel [Mas de Jau] | `Y066404001` | over cover | `671AA00` | confident |

> These numbers explain the model's computation (an exact decomposition); they are not measured physical effects.
