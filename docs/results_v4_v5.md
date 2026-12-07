# v4 → v5: descriptive comparison

Frozen v4 **Hybrid v1** is compared with v5 **Hybrid-GNN v2** for arms A–D, by aquifer group. Values are the saved medians over the group's core wells (`task=simulation`, `variant=all`); they are not recomputed.

Every drought number is labelled **exploratory: design informed by v4's test scores** (analysis plan v3 §0 point 2). v5 was designed after reading v4's test scores. This report is descriptive only; it performs no statistical test and reports no p-value.

The v4 and v5 scored weeks differ. v5 re-downloaded the heads on 2026-11-25; many 2024–2025 values had since been validated. Its last week is 2026-11-22, against v4's 2026-10-04. The comparison is not paired. `n_weeks` is the sum of scored well-weeks across the group, as stored, not the number of calendar weeks. `n_wells` and `n_weeks` are shown for each side.

Δ NSE is the right median minus the left median, not a median of paired differences. KGE'' is the datum-free KGE stored in the `KGE` column. RMSE is in metres. — means an unavailable run, split/group row or metric; it never means zero.

Sources: v4 `results/v4`; v5 `results/v5`.

| Arm | Inputs | v4 run (R1) | v5 run (R1) |
|---|---|---|---|
| A | baseline inputs, no graph | `p4_B1_A_r1` | `p5_M1_A_r1` |
| B | knowledge-graph facts, no graph | `p4_B1_B_r1` | `p5_M1_B_r1` |
| C | facts + distance graph | `p4_B2_C_r1` | `p5_M2_C_r1` |
| D | facts + knowledge graph (main model) | `p4_B2_D_r1` | `p5_M2_D_r1` |

R2 uses the same run names with `_lwo` appended. Its tables include only split/group rows available on both sides.

## R1 (reconstruction 1)

### Validation

| Arm | Group | v4 NSE | v5 NSE | Δ NSE (right − left) | v4 skill | v5 skill | v4 KGE'' | v5 KGE'' | v4 RMSE (m) | v5 RMSE (m) | v4 n_wells | v5 n_wells | v4 n_weeks | v5 n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | all core | 0.541 | — | — | 0.564 | — | 0.491 | — | 0.535 | — | 33 | — | 3794 | — |
| A | Pliocene multilayer | 0.494 | — | — | 0.431 | — | 0.427 | — | 0.499 | — | 20 | — | 2274 | — |
| A | recent alluvium | 0.713 | — | — | 0.677 | — | 0.681 | — | 0.162 | — | 4 | — | 461 | — |
| A | ancient alluvium | 0.573 | — | — | 0.517 | — | 0.583 | — | 0.375 | — | 2 | — | 242 | — |
| A | Corbières karst | 0.631 | — | — | 0.615 | — | 0.698 | — | 2.016 | — | 6 | — | 714 | — |
| A | other | 0.538 | — | — | 0.595 | — | 0.547 | — | 2.632 | — | 1 | — | 103 | — |
| B | all core | 0.556 | — | — | 0.542 | — | 0.492 | — | 0.543 | — | 33 | — | 3794 | — |
| B | Pliocene multilayer | 0.481 | — | — | 0.423 | — | 0.427 | — | 0.508 | — | 20 | — | 2274 | — |
| B | recent alluvium | 0.709 | — | — | 0.674 | — | 0.663 | — | 0.162 | — | 4 | — | 461 | — |
| B | ancient alluvium | 0.572 | — | — | 0.517 | — | 0.600 | — | 0.374 | — | 2 | — | 242 | — |
| B | Corbières karst | 0.623 | — | — | 0.594 | — | 0.691 | — | 2.060 | — | 6 | — | 714 | — |
| B | other | 0.533 | — | — | 0.591 | — | 0.537 | — | 2.647 | — | 1 | — | 103 | — |
| C | all core | 0.583 | — | — | 0.571 | — | 0.505 | — | 0.526 | — | 33 | — | 3794 | — |
| C | Pliocene multilayer | 0.504 | — | — | 0.551 | — | 0.407 | — | 0.432 | — | 20 | — | 2274 | — |
| C | recent alluvium | 0.781 | — | — | 0.747 | — | 0.608 | — | 0.176 | — | 4 | — | 461 | — |
| C | ancient alluvium | 0.329 | — | — | 0.241 | — | 0.399 | — | 0.460 | — | 2 | — | 242 | — |
| C | Corbières karst | 0.663 | — | — | 0.635 | — | 0.741 | — | 1.920 | — | 6 | — | 714 | — |
| C | other | 0.313 | — | — | 0.398 | — | 0.422 | — | 3.208 | — | 1 | — | 103 | — |
| D | all core | 0.620 | — | — | 0.619 | — | 0.541 | — | 0.423 | — | 33 | — | 3794 | — |
| D | Pliocene multilayer | 0.548 | — | — | 0.594 | — | 0.458 | — | 0.294 | — | 20 | — | 2274 | — |
| D | recent alluvium | 0.791 | — | — | 0.757 | — | 0.735 | — | 0.134 | — | 4 | — | 461 | — |
| D | ancient alluvium | 0.425 | — | — | 0.350 | — | 0.470 | — | 0.433 | — | 2 | — | 242 | — |
| D | Corbières karst | 0.653 | — | — | 0.636 | — | 0.700 | — | 1.835 | — | 6 | — | 714 | — |
| D | other | -0.121 | — | — | 0.018 | — | -0.021 | — | 4.100 | — | 1 | — | 103 | — |

### Drought — exploratory: design informed by v4's test scores

| Arm | Group | v4 NSE | v5 NSE | Δ NSE (right − left) | v4 skill | v5 skill | v4 KGE'' | v5 KGE'' | v4 RMSE (m) | v5 RMSE (m) | v4 n_wells | v5 n_wells | v4 n_weeks | v5 n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | all core | -0.094 | — | — | 0.345 | — | 0.209 | — | 0.642 | — | 33 | — | 5992 | — |
| A | Pliocene multilayer | 0.081 | — | — | 0.396 | — | 0.327 | — | 0.553 | — | 20 | — | 3585 | — |
| A | recent alluvium | -0.014 | — | — | 0.406 | — | 0.295 | — | 0.303 | — | 4 | — | 740 | — |
| A | ancient alluvium | 0.348 | — | — | 0.514 | — | 0.469 | — | 0.442 | — | 2 | — | 376 | — |
| A | Corbières karst | -3.833 | — | — | 0.135 | — | -0.882 | — | 3.960 | — | 6 | — | 1103 | — |
| A | other | -0.687 | — | — | 0.506 | — | -0.039 | — | 4.631 | — | 1 | — | 188 | — |
| B | all core | -0.200 | — | — | 0.373 | — | 0.053 | — | 0.648 | — | 33 | — | 5992 | — |
| B | Pliocene multilayer | -0.110 | — | — | 0.392 | — | 0.175 | — | 0.554 | — | 20 | — | 3585 | — |
| B | recent alluvium | -0.118 | — | — | 0.555 | — | 0.191 | — | 0.354 | — | 4 | — | 740 | — |
| B | ancient alluvium | 0.378 | — | — | 0.566 | — | 0.518 | — | 0.426 | — | 2 | — | 376 | — |
| B | Corbières karst | -3.945 | — | — | 0.116 | — | -0.909 | — | 4.023 | — | 6 | — | 1103 | — |
| B | other | -0.728 | — | — | 0.494 | — | -0.064 | — | 4.687 | — | 1 | — | 188 | — |
| C | all core | -0.188 | — | — | 0.531 | — | 0.008 | — | 0.638 | — | 33 | — | 5992 | — |
| C | Pliocene multilayer | -0.115 | — | — | 0.289 | — | 0.050 | — | 0.623 | — | 20 | — | 3585 | — |
| C | recent alluvium | -0.130 | — | — | 0.536 | — | 0.184 | — | 0.394 | — | 4 | — | 740 | — |
| C | ancient alluvium | -0.048 | — | — | 0.347 | — | 0.266 | — | 0.540 | — | 2 | — | 376 | — |
| C | Corbières karst | -1.291 | — | — | 0.547 | — | -0.234 | — | 2.614 | — | 6 | — | 1103 | — |
| C | other | -0.435 | — | — | 0.580 | — | 0.054 | — | 4.271 | — | 1 | — | 188 | — |
| D | all core | 0.014 | — | — | 0.334 | — | 0.162 | — | 0.758 | — | 33 | — | 5992 | — |
| D | Pliocene multilayer | 0.109 | — | — | 0.353 | — | 0.273 | — | 0.697 | — | 20 | — | 3585 | — |
| D | recent alluvium | -0.428 | — | — | 0.503 | — | 0.109 | — | 0.414 | — | 4 | — | 740 | — |
| D | ancient alluvium | 0.239 | — | — | 0.511 | — | 0.399 | — | 0.463 | — | 2 | — | 376 | — |
| D | Corbières karst | -1.709 | — | — | 0.392 | — | -0.345 | — | 2.306 | — | 6 | — | 1103 | — |
| D | other | -2.382 | — | — | 0.009 | — | -0.853 | — | 6.557 | — | 1 | — | 188 | — |

### Recovery

| Arm | Group | v4 NSE | v5 NSE | Δ NSE (right − left) | v4 skill | v5 skill | v4 KGE'' | v5 KGE'' | v4 RMSE (m) | v5 RMSE (m) | v4 n_wells | v5 n_wells | v4 n_weeks | v5 n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | all core | 0.583 | — | — | 0.622 | — | 0.562 | — | 0.483 | — | 32 | — | 1362 | — |
| A | Pliocene multilayer | 0.364 | — | — | 0.463 | — | 0.398 | — | 0.483 | — | 20 | — | 850 | — |
| A | recent alluvium | 0.737 | — | — | 0.788 | — | 0.612 | — | 0.263 | — | 4 | — | 160 | — |
| A | ancient alluvium | -0.189 | — | — | 0.810 | — | 0.462 | — | 0.327 | — | 2 | — | 88 | — |
| A | Corbières karst | 0.662 | — | — | 0.661 | — | 0.553 | — | 5.335 | — | 5 | — | 220 | — |
| A | other | 0.462 | — | — | 0.551 | — | 0.689 | — | 4.242 | — | 1 | — | 44 | — |
| B | all core | 0.552 | — | — | 0.589 | — | 0.541 | — | 0.495 | — | 32 | — | 1362 | — |
| B | Pliocene multilayer | 0.385 | — | — | 0.472 | — | 0.405 | — | 0.484 | — | 20 | — | 850 | — |
| B | recent alluvium | 0.683 | — | — | 0.713 | — | 0.553 | — | 0.298 | — | 4 | — | 160 | — |
| B | ancient alluvium | -0.286 | — | — | 0.796 | — | 0.451 | — | 0.339 | — | 2 | — | 88 | — |
| B | Corbières karst | 0.653 | — | — | 0.680 | — | 0.568 | — | 5.328 | — | 5 | — | 220 | — |
| B | other | 0.468 | — | — | 0.556 | — | 0.689 | — | 4.218 | — | 1 | — | 44 | — |
| C | all core | 0.565 | — | — | 0.635 | — | 0.474 | — | 0.537 | — | 32 | — | 1362 | — |
| C | Pliocene multilayer | 0.362 | — | — | 0.350 | — | 0.373 | — | 0.376 | — | 20 | — | 850 | — |
| C | recent alluvium | 0.698 | — | — | 0.660 | — | 0.539 | — | 0.310 | — | 4 | — | 160 | — |
| C | ancient alluvium | -1.618 | — | — | 0.600 | — | 0.112 | — | 0.474 | — | 2 | — | 88 | — |
| C | Corbières karst | 0.647 | — | — | 0.682 | — | 0.550 | — | 4.137 | — | 5 | — | 220 | — |
| C | other | 0.569 | — | — | 0.641 | — | 0.759 | — | 3.797 | — | 1 | — | 44 | — |
| D | all core | 0.602 | — | — | 0.581 | — | 0.489 | — | 0.582 | — | 32 | — | 1362 | — |
| D | Pliocene multilayer | 0.549 | — | — | 0.517 | — | 0.489 | — | 0.522 | — | 20 | — | 850 | — |
| D | recent alluvium | 0.683 | — | — | 0.624 | — | 0.531 | — | 0.321 | — | 4 | — | 160 | — |
| D | ancient alluvium | -1.080 | — | — | 0.693 | — | 0.241 | — | 0.414 | — | 2 | — | 88 | — |
| D | Corbières karst | 0.669 | — | — | 0.695 | — | 0.572 | — | 3.896 | — | 5 | — | 220 | — |
| D | other | -0.294 | — | — | -0.080 | — | -0.113 | — | 6.580 | — | 1 | — | 44 | — |

## R2 (leave-wells-out, reconstruction 1)

### Validation

| Arm | Group | v4 NSE | v5 NSE | Δ NSE (right − left) | v4 skill | v5 skill | v4 KGE'' | v5 KGE'' | v4 RMSE (m) | v5 RMSE (m) | v4 n_wells | v5 n_wells | v4 n_weeks | v5 n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

No rows with both sides available yet.

### Drought — exploratory: design informed by v4's test scores

| Arm | Group | v4 NSE | v5 NSE | Δ NSE (right − left) | v4 skill | v5 skill | v4 KGE'' | v5 KGE'' | v4 RMSE (m) | v5 RMSE (m) | v4 n_wells | v5 n_wells | v4 n_weeks | v5 n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

No rows with both sides available yet.

### Recovery

| Arm | Group | v4 NSE | v5 NSE | Δ NSE (right − left) | v4 skill | v5 skill | v4 KGE'' | v5 KGE'' | v4 RMSE (m) | v5 RMSE (m) | v4 n_wells | v5 n_wells | v4 n_weeks | v5 n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

No rows with both sides available yet.

## Ladder: separating the data and model changes

The data-change block compares `p4_B2_D_r1` with `p5_L1_r1`: the v4 response model on v4 data → v5 data. The model-change block compares `p5_L1_r1` with `p5_M2_D_r1`: v5 data, v4 model → v5 model.

The ladder crosses machines (Kaggle for L1, Colab for M2 D), so it is descriptive. The brief's planned Colab TPU was replaced by a high-mem CPU runtime in analysis plan v3 §9 item 6; the summaries do not establish the actual hardware.

### Data change: `p4_B2_D_r1` → `p5_L1_r1`

#### Validation

| Arm | Group | v4 D NSE | v5 L1 NSE | Δ NSE (right − left) | v4 D skill | v5 L1 skill | v4 D KGE'' | v5 L1 KGE'' | v4 D RMSE (m) | v5 L1 RMSE (m) | v4 D n_wells | v5 L1 n_wells | v4 D n_weeks | v5 L1 n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Data change | all core | 0.620 | — | — | 0.619 | — | 0.541 | — | 0.423 | — | 33 | — | 3794 | — |
| Data change | Pliocene multilayer | 0.548 | — | — | 0.594 | — | 0.458 | — | 0.294 | — | 20 | — | 2274 | — |
| Data change | recent alluvium | 0.791 | — | — | 0.757 | — | 0.735 | — | 0.134 | — | 4 | — | 461 | — |
| Data change | ancient alluvium | 0.425 | — | — | 0.350 | — | 0.470 | — | 0.433 | — | 2 | — | 242 | — |
| Data change | Corbières karst | 0.653 | — | — | 0.636 | — | 0.700 | — | 1.835 | — | 6 | — | 714 | — |
| Data change | other | -0.121 | — | — | 0.018 | — | -0.021 | — | 4.100 | — | 1 | — | 103 | — |

#### Drought — exploratory: design informed by v4's test scores

| Arm | Group | v4 D NSE | v5 L1 NSE | Δ NSE (right − left) | v4 D skill | v5 L1 skill | v4 D KGE'' | v5 L1 KGE'' | v4 D RMSE (m) | v5 L1 RMSE (m) | v4 D n_wells | v5 L1 n_wells | v4 D n_weeks | v5 L1 n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Data change | all core | 0.014 | — | — | 0.334 | — | 0.162 | — | 0.758 | — | 33 | — | 5992 | — |
| Data change | Pliocene multilayer | 0.109 | — | — | 0.353 | — | 0.273 | — | 0.697 | — | 20 | — | 3585 | — |
| Data change | recent alluvium | -0.428 | — | — | 0.503 | — | 0.109 | — | 0.414 | — | 4 | — | 740 | — |
| Data change | ancient alluvium | 0.239 | — | — | 0.511 | — | 0.399 | — | 0.463 | — | 2 | — | 376 | — |
| Data change | Corbières karst | -1.709 | — | — | 0.392 | — | -0.345 | — | 2.306 | — | 6 | — | 1103 | — |
| Data change | other | -2.382 | — | — | 0.009 | — | -0.853 | — | 6.557 | — | 1 | — | 188 | — |

#### Recovery

| Arm | Group | v4 D NSE | v5 L1 NSE | Δ NSE (right − left) | v4 D skill | v5 L1 skill | v4 D KGE'' | v5 L1 KGE'' | v4 D RMSE (m) | v5 L1 RMSE (m) | v4 D n_wells | v5 L1 n_wells | v4 D n_weeks | v5 L1 n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Data change | all core | 0.602 | — | — | 0.581 | — | 0.489 | — | 0.582 | — | 32 | — | 1362 | — |
| Data change | Pliocene multilayer | 0.549 | — | — | 0.517 | — | 0.489 | — | 0.522 | — | 20 | — | 850 | — |
| Data change | recent alluvium | 0.683 | — | — | 0.624 | — | 0.531 | — | 0.321 | — | 4 | — | 160 | — |
| Data change | ancient alluvium | -1.080 | — | — | 0.693 | — | 0.241 | — | 0.414 | — | 2 | — | 88 | — |
| Data change | Corbières karst | 0.669 | — | — | 0.695 | — | 0.572 | — | 3.896 | — | 5 | — | 220 | — |
| Data change | other | -0.294 | — | — | -0.080 | — | -0.113 | — | 6.580 | — | 1 | — | 44 | — |

### Model change: `p5_L1_r1` → `p5_M2_D_r1`

#### Validation

| Arm | Group | v5 L1 NSE | v5 D NSE | Δ NSE (right − left) | v5 L1 skill | v5 D skill | v5 L1 KGE'' | v5 D KGE'' | v5 L1 RMSE (m) | v5 D RMSE (m) | v5 L1 n_wells | v5 D n_wells | v5 L1 n_weeks | v5 D n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Model change | all core | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | Pliocene multilayer | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | recent alluvium | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | ancient alluvium | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | Corbières karst | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | other | — | — | — | — | — | — | — | — | — | — | — | — | — |

#### Drought — exploratory: design informed by v4's test scores

| Arm | Group | v5 L1 NSE | v5 D NSE | Δ NSE (right − left) | v5 L1 skill | v5 D skill | v5 L1 KGE'' | v5 D KGE'' | v5 L1 RMSE (m) | v5 D RMSE (m) | v5 L1 n_wells | v5 D n_wells | v5 L1 n_weeks | v5 D n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Model change | all core | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | Pliocene multilayer | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | recent alluvium | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | ancient alluvium | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | Corbières karst | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | other | — | — | — | — | — | — | — | — | — | — | — | — | — |

#### Recovery

| Arm | Group | v5 L1 NSE | v5 D NSE | Δ NSE (right − left) | v5 L1 skill | v5 D skill | v5 L1 KGE'' | v5 D KGE'' | v5 L1 RMSE (m) | v5 D RMSE (m) | v5 L1 n_wells | v5 D n_wells | v5 L1 n_weeks | v5 D n_weeks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Model change | all core | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | Pliocene multilayer | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | recent alluvium | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | ancient alluvium | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | Corbières karst | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model change | other | — | — | — | — | — | — | — | — | — | — | — | — | — |

## Pending pairs and rows

- R1 (reconstruction 1), arm A, `p4_B1_A_r1` → `p5_M1_A_r1`: v5 `p5_M1_A_r1`: run missing.
- R1 (reconstruction 1), arm B, `p4_B1_B_r1` → `p5_M1_B_r1`: v5 `p5_M1_B_r1`: run missing.
- R1 (reconstruction 1), arm C, `p4_B2_C_r1` → `p5_M2_C_r1`: v5 `p5_M2_C_r1`: run missing.
- R1 (reconstruction 1), arm D, `p4_B2_D_r1` → `p5_M2_D_r1`: v5 `p5_M2_D_r1`: run missing.
- R2 (leave-wells-out, reconstruction 1), arm A, `p4_B1_A_r1_lwo` → `p5_M1_A_r1_lwo`: v5 `p5_M1_A_r1_lwo`: run missing.
- R2 (leave-wells-out, reconstruction 1), arm B, `p4_B1_B_r1_lwo` → `p5_M1_B_r1_lwo`: v5 `p5_M1_B_r1_lwo`: run missing.
- R2 (leave-wells-out, reconstruction 1), arm C, `p4_B2_C_r1_lwo` → `p5_M2_C_r1_lwo`: v5 `p5_M2_C_r1_lwo`: run missing.
- R2 (leave-wells-out, reconstruction 1), arm D, `p4_B2_D_r1_lwo` → `p5_M2_D_r1_lwo`: v5 `p5_M2_D_r1_lwo`: run missing.
- Ladder, data change, `p4_B2_D_r1` → `p5_L1_r1`: v5 `p5_L1_r1`: run missing.
- Ladder, model change, `p5_L1_r1` → `p5_M2_D_r1`: v5 `p5_L1_r1`: run missing; v5 `p5_M2_D_r1`: run missing.

Read 8/17 run summaries; 10 pairs have missing runs or requested rows.
