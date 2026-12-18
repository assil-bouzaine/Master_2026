# Gate R5 explanation benchmark (`v5`)

> **Status:** exploratory: v5 was designed after seeing v4's test scores (plan v3 §0 point 2).

Gate R5 explanation benchmark (`docs/analysis_plan_v3.md` §9 item 11). This report covers both the **hybrid half** (`Hybrid-GNN v2`, replay only) and the **black-box half** (`Hetero-STGNN`, Integrated Gradients, input-space interventions, edge-mask GNNExplainer, and deterministic relation occlusion).

- **Main hybrid run:** `p5_M2_D_r1` (10 seeds: `0..9`)
- **Rewired arm-E runs:** `p5_M3_Edeg0_r1`, `p5_M3_Edeg1_r1`, `p5_M3_Edeg2_r1`, `p5_M3_Edeg3_r1`, `p5_M3_Edeg4_r1` (5 draws, 5 seeds per draw)
- **Black-box runs:** `hstgnn_D` (5 seeds) and `hstgnn_C` (5 seeds, graph comparison)
- **Black-box compute & precision:** `cuda (NVIDIA L4)`, torch `2.14.1+cu130`, `fp32` (autocast=False; max replay |Δ| over windows: D=4.96e-03 m, C=1.11e-02 m)
- **Wells:** 33 core wells
- **Windows:** Primary (summer 2023): `2023-06-01` to `2023-09-30`; Secondary (summer 2024): `2024-06-01` to `2024-09-30`
- **Reference:** `average_forcing` (average-year forcing over the training window)
- **Intervenable report groups:** `recharge`, `pumping_attributed`, `pumping_unattributed`, `canal`, `river` (residual never intervened on)
- **Random seed (randomisation & deletion baselines):** `0` (`n_random = 20`)
- **Generation commands:**
  - `PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.r5_xai hybrid --window both --allow-test-period`
  - `PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.r5_xai blackbox --window both --allow-test-period --device cuda`
  - `PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.r5_xai report`

## How to read this

Each table tests a different property of a model's explanations in input space, replacing a driver group's inputs with their average-year seasonal forcing over the full causal memory window:

- **Fidelity+/− (Table 1)** checks necessity and sufficiency of the largest attributed driver group for each well (Azzolin et al., arXiv:2406.15156). *Fidelity+* is the absolute shift in simulated head (m) when that top group is removed (set to its seasonal reference); *fidelity−* is the absolute shift when every other group is removed and only the top group is kept. The *largest superposition error* is the worst discrepancy between summing single-group removals and removing all groups together (exact up to float precision on the additive hybrid).
- **Deletion curves (Table 2)** rank each well's five intervenable driver groups by the magnitude of their attributed contribution, remove them one by one, and measure the fraction of the total head anomaly removed at each step. The area under that normalised curve (AUC) is compared against the median AUC of 20 seeded random removal orders; wells whose total head anomaly is near zero are excluded by the NaN guard. By plan v3 §9 item 11, a ranking reads *better than chance* when `AUC − median(random AUC) > 0` at more than half of the non-excluded wells.
- **Randomisation sanity check (Table 3)** tests whether attributions depend on learned weights rather than only on the input forcing anomalies (Adebayo et al. 2018, arXiv:1810.03292). Per-`(well, group)` attributions are compared using the Spearman rank correlation of `|attribution|`, sign agreement, and mean absolute change (m) for: (i) each trained seed against the same seed with its parameter encoder shuffled (`shuffled`), (ii) pairs of distinct trained seeds (`between_seed`, measuring normal seed-to-seed spread without randomisation), and (iii) the main run's seed-mean attributions against each refitted degree-preserving rewired arm-E draw (`rewired`, descriptive). By plan v3 §9 item 11, the check **passes** if `median(shuffled) < median(between_seed)`, else **fails**.
- **Black-box relations (Table 4, descriptive)** summarises the black box's edge-mask GNNExplainer (Ying et al. 2019, arXiv:1903.03894; mean 2-hop edge mask) and deterministic relation occlusion (head shift when removing every edge of a canonical relation and its reverse twin) per window.

## Table 1 — Fidelity+/−

| Model | Window | Wells | Fidelity+ median [IQR] (m) | Fidelity− median [IQR] (m) | Largest superposition error (m) |
|---|---|---:|---:|---:|---:|
| Hybrid-GNN v2 | Primary (summer 2023) | 33 | 0.541 [0.188, 0.739] | 0.073 [0.024, 0.425] | 4.98e-07 |
| Hybrid-GNN v2 | Secondary (summer 2024) | 33 | 0.504 [0.188, 0.842] | 0.079 [0.012, 0.347] | 4.57e-07 |
| Black-box Hetero-STGNN | Primary (summer 2023) | 33 | 0.180 [0.112, 0.566] | 0.104 [0.041, 0.205] | 5.0321 |
| Black-box Hetero-STGNN | Secondary (summer 2024) | 33 | 0.185 [0.085, 0.492] | 0.073 [0.017, 0.215] | 3.4050 |

## Table 2 — Deletion curves

| Model | Window | Median (AUC − random median AUC) | Share of wells > 0 | Excluded by guard | Item-11 reading |
|---|---|---:|---:|---:|---|
| Hybrid-GNN v2 | Primary (summer 2023) | +0.3715 | 31/33 (93.9 %) | 0/33 | better than chance |
| Hybrid-GNN v2 | Secondary (summer 2024) | +0.3960 | 31/33 (93.9 %) | 0/33 | better than chance |
| Black-box Hetero-STGNN (groups) | Primary (summer 2023) | +0.4550 | 31/33 (93.9 %) | 0/33 | better than chance |
| Black-box Hetero-STGNN (top-20 nodes) | Primary (summer 2023) | +0.3552 | 31/33 (93.9 %) | 0/33 | better than chance |
| Black-box Hetero-STGNN (groups) | Secondary (summer 2024) | +0.3802 | 31/33 (93.9 %) | 0/33 | better than chance |
| Black-box Hetero-STGNN (top-20 nodes) | Secondary (summer 2024) | +0.2906 | 28/33 (84.8 %) | 0/33 | better than chance |

## Table 3 — Randomisation sanity check

| Model | Window | Comparison | n | Spearman \|attr\| median [min, max] | Sign agreement (median) | Mean \|Δ\| median (m) | Verdict (item 11) |
|---|---|---|---:|---:|---:|---:|---|
| Hybrid-GNN v2 | Primary (summer 2023) | shuffled (encoder) | 10 | 0.915 [0.902, 0.924] | 0.918 | 0.2711 | **passes** (`shuffled < between_seed`) |
| Hybrid-GNN v2 | Primary (summer 2023) | between-seed (trained pairs) | 45 | 0.984 [0.973, 0.996] | 0.982 | 0.0360 | reference |
| Hybrid-GNN v2 | Primary (summer 2023) | rewired (arm E draws) | 5 | 0.914 [0.904, 0.916] | 0.903 | 0.0831 | descriptive |
| Hybrid-GNN v2 | Secondary (summer 2024) | shuffled (encoder) | 10 | 0.911 [0.896, 0.916] | 0.930 | 0.2831 | **passes** (`shuffled < between_seed`) |
| Hybrid-GNN v2 | Secondary (summer 2024) | between-seed (trained pairs) | 45 | 0.990 [0.980, 0.996] | 0.994 | 0.0358 | reference |
| Hybrid-GNN v2 | Secondary (summer 2024) | rewired (arm E draws) | 5 | 0.903 [0.898, 0.915] | 0.897 | 0.0961 | descriptive |
| Black-box Hetero-STGNN | Primary (summer 2023) | shuffled (all layers) | 5 | 0.828 [0.812, 0.846] | 0.685 | 0.4004 | **passes** (`shuffled < between_seed`) |
| Black-box Hetero-STGNN | Primary (summer 2023) | between-seed (trained pairs) | 10 | 0.902 [0.877, 0.949] | 0.876 | 0.1272 | reference |
| Black-box Hetero-STGNN | Primary (summer 2023) | other graph (D vs C) | 1 | -0.036 [-0.036, -0.036] | 0.376 | 0.3251 | descriptive |
| Black-box Hetero-STGNN | Secondary (summer 2024) | shuffled (all layers) | 5 | 0.861 [0.804, 0.883] | 0.648 | 0.2548 | **passes** (`shuffled < between_seed`) |
| Black-box Hetero-STGNN | Secondary (summer 2024) | between-seed (trained pairs) | 10 | 0.916 [0.887, 0.932] | 0.821 | 0.1053 | reference |
| Black-box Hetero-STGNN | Secondary (summer 2024) | other graph (D vs C) | 1 | -0.098 [-0.098, -0.098] | 0.309 | 0.2597 | descriptive |

## Table 4 — The black box's relations

Descriptive summary of edge-mask GNNExplainer (mean learned 2-hop edge mask across core wells with at least one 2-hop edge in that relation) and deterministic relation occlusion (median absolute and signed head shift across core wells when removing all edges of the relation and its `rev_` twin), seed-mean per window.

| Window | Relation | Wells (2-hop) | GNNExplainer mean mask | Occlusion median \|effect\| [IQR] (m) | Occlusion median signed effect (m) |
|---|---|---:|---:|---:|---:|
| Primary (summer 2023) | `canal` | 4/33 | 0.466 | 0.0000 [0.0000, 0.0000] | +0.0000 |
| Primary (summer 2023) | `monitors` | 33/33 | 0.326 | 0.0224 [0.0069, 0.0479] | +0.0219 |
| Primary (summer 2023) | `overlies` | 32/33 | 0.345 | 0.0048 [0.0024, 0.0119] | -0.0045 |
| Primary (summer 2023) | `pumping` | 33/33 | 0.315 | 0.0748 [0.0168, 0.2199] | +0.0264 |
| Primary (summer 2023) | `pumping_unattributed` | 33/33 | 0.287 | 0.1233 [0.0463, 0.3542] | +0.0054 |
| Primary (summer 2023) | `recharge` | 32/33 | 0.248 | 0.0482 [0.0151, 0.1143] | -0.0482 |
| Primary (summer 2023) | `recharge_leakage` | 32/33 | 0.249 | 0.0120 [0.0016, 0.0513] | +0.0106 |
| Primary (summer 2023) | `recharge_unitwide` | 32/33 | 0.264 | 0.2511 [0.0908, 0.3710] | -0.2511 |
| Primary (summer 2023) | `river` | 24/33 | 0.374 | 0.0493 [0.0000, 0.0813] | +0.0000 |
| Primary (summer 2023) | `well_link` | 22/33 | 0.369 | 0.0502 [0.0000, 0.1196] | +0.0474 |
| Secondary (summer 2024) | `canal` | 4/33 | 0.458 | 0.0000 [0.0000, 0.0000] | +0.0000 |
| Secondary (summer 2024) | `monitors` | 33/33 | 0.321 | 0.0130 [0.0050, 0.0666] | +0.0037 |
| Secondary (summer 2024) | `overlies` | 32/33 | 0.342 | 0.0053 [0.0019, 0.0112] | -0.0047 |
| Secondary (summer 2024) | `pumping` | 33/33 | 0.312 | 0.0439 [0.0144, 0.1647] | +0.0226 |
| Secondary (summer 2024) | `pumping_unattributed` | 33/33 | 0.288 | 0.2375 [0.1333, 0.3348] | -0.1730 |
| Secondary (summer 2024) | `recharge` | 32/33 | 0.249 | 0.0440 [0.0167, 0.1431] | -0.0440 |
| Secondary (summer 2024) | `recharge_leakage` | 32/33 | 0.243 | 0.0154 [0.0019, 0.0732] | +0.0074 |
| Secondary (summer 2024) | `recharge_unitwide` | 32/33 | 0.266 | 0.1593 [0.0651, 0.2573] | -0.1593 |
| Secondary (summer 2024) | `river` | 24/33 | 0.372 | 0.1013 [0.0000, 0.1839] | +0.0757 |
| Secondary (summer 2024) | `well_link` | 22/33 | 0.359 | 0.0386 [0.0000, 0.0955] | +0.0377 |

## Figures

![Gate R5 randomisation sanity check](../reports/figures/r5_randomisation_v5.png)

*Figure 1.* Per-window Spearman rank correlation of `|attribution|` for weight-shuffled seeds, between-seed trained pairs, and graph comparisons (arm-E rewired draws for `Hybrid-GNN v2`; arm D vs arm C for `Hetero-STGNN`; points over boxes; dashed line at the between-seed median). Exploratory `v5` results.

![Gate R5 deletion curves](../reports/figures/r5_deletion_v5.png)

*Figure 2.* Per-window median normalised deletion curves across non-excluded core wells against the median and interquartile band of 20 seeded random removal orders (`Hybrid-GNN v2` by report group; `Hetero-STGNN` by report group and by top-20 driver nodes). Exploratory `v5` results.
