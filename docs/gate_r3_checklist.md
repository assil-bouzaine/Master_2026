# Gate R3 checklist (plan v3 §7; before any v5 real-data contrast is scored)

Each criterion of `docs/analysis_plan_v3.md` §7, its evidence and its status. Started 2026-12-03 (Claude). Gate R3
closes R3 (`docs/v5_plan.md`): no R4 real-data contrast is scored before it passes, or before Assil decides what a
failed criterion means for R4.

| # | Criterion (plan v3 §7) | Evidence | Status |
|---|---|---|---|
| 1 | Finite-difference sign test: 0 violations over random parameters and stresses, through the bucket, the kernels and the residual row | `tests/test_hybrid_gnn.py` check 1 (200 perturbations per signed stress, centres held fixed, bounded residual on); rerun after every change of `hybrid_gnn.py` (T103 adds the ladder options: its combinations get the same test) | ✅ passes at `9b924a8`; ✅ rerun after T103 (2026-12-03, `results/logs/review_T103_test_hybrid_gnn.log`: 0 of 2,000 perturbations of the main model, 0 across ladder rungs 2–6 (180–300 each)); `hybrid_gnn.py` unchanged since `9e6811c` (checked 2026-12-05) |
| 2 | Replay of saved checkpoints to < 1e-5 m | `tests/test_hybrid_gnn.py` check 5 (toy); the Colab smoke run's checkpoints (Python 3.13) replayed on the laptop (Python 3.12, torch 2.14.1): 4.1e-6 m (arm D), 6.3e-6 m (arm C) (`docs/notes/step16_v5.md`, 2026-11-26); repeated on the first R4 runs' checkpoints | ✅ (smoke run); to repeat on R4 |
| 3 | Centring on held-out wells; no head value of a held-out well beyond μ_i, sd_i enters | `tests/test_hybrid_gnn.py` check 2 (mean of ŷ over a held-out well's training weeks is 0 under the observed forcing; counterfactual passes leave the centres unchanged) and check 4 (a held-out well's δ stays 0); `keep_wells` removes held-out wells from the loss | ✅ |
| 4 | Twin v2: the main model's pumping-contribution error below arm C's in a majority of the 30 base worlds, one-sided sign test at 5 % (at least 20 of 30); the seed spread reported beside it | `src/models/twin_v2.py` with the tuned settings of C and D (T uses D's), `src/analysis/twin_v2_report.py` → `docs/results_twin_v5.md` | ✅ **passes** (2026-12-05, base cell complete at 20:47 UTC; `docs/results_twin_v5.md`): D's pumping-contribution error below C's in **30 of 30** worlds (one-sided sign test p = 9.3e-10; needed ≥ 20); median error C 0.335, D 0.229, oracle T 0.218; seed spread C 0.017, D 0.007, T 0.008 (tuned settings, not a pilot) |

**Gate R3 passed on 2026-12-05** (criteria 1–4). The twin's descriptive slices (π 0.1, π 0.5, independent timing, G) are still running and are reported when they finish; they are not part of the criterion (plan v3 §7.1 point 3). Next: R4 (`docs/v5_runs.md` §7) once Assil gives the go, and his choice of the black box's search space (plan v3 §9 item 2b).
