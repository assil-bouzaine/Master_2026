# Gate R5 explanation benchmark (`v5`)

> **Status:** exploratory: v5 was designed after seeing v4's test scores (plan v3 §0 point 2).

Gate R5 explanation benchmark (`docs/analysis_plan_v3.md` §9 item 11). This report covers the **hybrid half** (`Hybrid-GNN v2`, replay only; no fitting); black-box (`Hetero-STGNN`) rows are marked pending until final fits exist.

- **Main hybrid run:** `p5_M2_D_r1` (10 seeds: `0..9`)
- **Rewired arm-E runs:** `p5_M3_Edeg0_r1`, `p5_M3_Edeg1_r1`, `p5_M3_Edeg2_r1`, `p5_M3_Edeg3_r1`, `p5_M3_Edeg4_r1` (5 draws, 5 seeds per draw)
- **Wells:** 33 core wells
- **Windows:** Primary (summer 2023): `2023-06-01` to `2023-09-30`; Secondary (summer 2024): `2024-06-01` to `2024-09-30`
- **Reference:** `average_forcing` (average-year forcing over the training window)
- **Intervenable report groups:** `recharge`, `pumping_attributed`, `pumping_unattributed`, `canal`, `river` (residual never intervened on)
- **Random seed (randomisation & deletion baselines):** `0` (`n_random = 20`)
- **Generation commands:**
  - `PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.r5_xai hybrid --window both --allow-test-period`
  - `PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.r5_xai report`

## How to read this

Each table tests a different property of a model's explanations in input space, replacing a driver group's inputs with their average-year seasonal forcing over the full causal memory window:

- **Fidelity+/− (Table 1)** checks necessity and sufficiency of the largest attributed driver group for each well (Azzolin et al., arXiv:2406.15156). *Fidelity+* is the absolute shift in simulated head (m) when that top group is removed (set to its seasonal reference); *fidelity−* is the absolute shift when every other group is removed and only the top group is kept. The *largest superposition error* is the worst discrepancy between summing single-group removals and removing all groups together (exact up to float precision on the additive hybrid).
- **Deletion curves (Table 2)** rank each well's five intervenable driver groups by the magnitude of their attributed contribution, remove them one by one, and measure the fraction of the total head anomaly removed at each step. The area under that normalised curve (AUC) is compared against the median AUC of 20 seeded random removal orders; wells whose total head anomaly is near zero are excluded by the NaN guard. By plan v3 §9 item 11, a ranking reads *better than chance* when `AUC − median(random AUC) > 0` at more than half of the non-excluded wells.
- **Randomisation sanity check (Table 3)** tests whether attributions depend on learned weights rather than only on the input forcing anomalies (Adebayo et al. 2018, arXiv:1810.03292). Per-`(well, group)` attributions are compared using the Spearman rank correlation of `|attribution|`, sign agreement, and mean absolute change (m) for: (i) each trained seed against the same seed with its parameter encoder shuffled (`shuffled`), (ii) pairs of distinct trained seeds (`between_seed`, measuring normal seed-to-seed spread without randomisation), and (iii) the main run's seed-mean attributions against each refitted degree-preserving rewired arm-E draw (`rewired`, descriptive). By plan v3 §9 item 11, the check **passes** if `median(shuffled) < median(between_seed)`, else **fails**.

## Table 1 — Fidelity+/−

| Model | Window | Wells | Fidelity+ median [IQR] (m) | Fidelity− median [IQR] (m) | Largest superposition error (m) |
|---|---|---:|---:|---:|---:|
| Hybrid-GNN v2 | Primary (summer 2023) | 33 | 0.541 [0.188, 0.739] | 0.073 [0.024, 0.425] | 4.98e-07 |
| Hybrid-GNN v2 | Secondary (summer 2024) | 33 | 0.504 [0.188, 0.842] | 0.079 [0.012, 0.347] | 4.57e-07 |
| Black-box Hetero-STGNN | Primary (summer 2023) | — | pending (final fits not yet available) | — | — |
| Black-box Hetero-STGNN | Secondary (summer 2024) | — | pending (final fits not yet available) | — | — |

## Table 2 — Deletion curves

| Model | Window | Median (AUC − random median AUC) | Share of wells > 0 | Excluded by guard | Item-11 reading |
|---|---|---:|---:|---:|---|
| Hybrid-GNN v2 | Primary (summer 2023) | +0.3715 | 31/33 (93.9 %) | 0/33 | better than chance |
| Hybrid-GNN v2 | Secondary (summer 2024) | +0.3960 | 31/33 (93.9 %) | 0/33 | better than chance |
| Black-box Hetero-STGNN | Primary (summer 2023) | pending (final fits not yet available) | — | — | — |
| Black-box Hetero-STGNN | Secondary (summer 2024) | pending (final fits not yet available) | — | — | — |

## Table 3 — Randomisation sanity check

| Model | Window | Comparison | n | Spearman \|attr\| median [min, max] | Sign agreement (median) | Mean \|Δ\| median (m) | Verdict (item 11) |
|---|---|---|---:|---:|---:|---:|---|
| Hybrid-GNN v2 | Primary (summer 2023) | shuffled (encoder) | 10 | 0.915 [0.902, 0.924] | 0.918 | 0.2711 | **passes** (`shuffled < between_seed`) |
| Hybrid-GNN v2 | Primary (summer 2023) | between-seed (trained pairs) | 45 | 0.984 [0.973, 0.996] | 0.982 | 0.0360 | reference |
| Hybrid-GNN v2 | Primary (summer 2023) | rewired (arm E draws) | 5 | 0.914 [0.904, 0.916] | 0.903 | 0.0831 | descriptive |
| Hybrid-GNN v2 | Secondary (summer 2024) | shuffled (encoder) | 10 | 0.911 [0.896, 0.916] | 0.930 | 0.2831 | **passes** (`shuffled < between_seed`) |
| Hybrid-GNN v2 | Secondary (summer 2024) | between-seed (trained pairs) | 45 | 0.990 [0.980, 0.996] | 0.994 | 0.0358 | reference |
| Hybrid-GNN v2 | Secondary (summer 2024) | rewired (arm E draws) | 5 | 0.903 [0.898, 0.915] | 0.897 | 0.0961 | descriptive |
| Black-box Hetero-STGNN | Primary (summer 2023) | — | — | pending (final fits not yet available) | — | — | — |
| Black-box Hetero-STGNN | Secondary (summer 2024) | — | — | pending (final fits not yet available) | — | — | — |

## Figures

![Gate R5 randomisation sanity check](../reports/figures/r5_randomisation_v5.png)

*Figure 1.* Per-window Spearman rank correlation of `|attribution|` for encoder-shuffled seeds, between-seed pairs, and arm-E rewired draws (points over boxes; dashed line at the between-seed median; hybrid y-axis zoomed to the data range to show separation clearly). Exploratory v5 results; black-box panels are reserved for the final `Hetero-STGNN` fits.

![Gate R5 deletion curves](../reports/figures/r5_deletion_v5.png)

*Figure 2.* Per-window median normalised deletion curve of the hybrid exact-contribution ranking across non-excluded core wells against the median and interquartile band of 20 seeded random removal orders across non-excluded wells. Exploratory v5 results; black-box curves are pending final fits.
