# Gate R4 checklist (R4 → R5; written 2026-12-07, before any R4 result is read)

Gate R4 closes R4 (`docs/v5_plan.md`): no R5 explanation of a real run, no case study and no black-box XAI benchmark is
reported before it passes, or before Assil decides what a failed criterion means for R5. Criteria from
`gemini_neon_review.md` (Phase R4, "Gate R4"), with the tool that gives the evidence. Started 2026-12-07 (Claude).

| # | Criterion (review, Phase R4) | Evidence (tool) | Status |
|---|---|---|---|
| 1 | Every primary arm complete: 10 of 10 seeds in every planned run of M1, M2 and M4 (and 5 of 5 per control graph, M3); 0 support mismatches between the two sides of every contrast; same-arm bands computed | `PFE_DATASET=v5 .venv/bin/python -m src.analysis.arms_report` (T106: declared seeds from `configs/phase5_contrasts.json`, coverage per run and regime, exact paired support, same-arm bands) → `docs/results_arms_v5.md` | ✅ 2026-12-14: M1, M2, M4 at 10 of 10 seeds in every planned run, M3 at 5 of 5 per control graph, 0 support mismatches, bands computed (`docs/results_arms_v5.md`); ladder L3–L5 pending (descriptive, not primary) |
| 2 | 0 sign violations on every hard-constrained run (`--signs gate3`): recharge (three channels) ≥ 0, pumping (both channels) ≤ 0, river ≥ 0 and canal ≥ 0 on the wells whose edges are constrained; the soft and unconstrained runs (M4) give RQ2's descriptive violation rates | `src/analysis/rq2_signs_v5.py` (T122) → `docs/rq2_signs_v5.md`: saved gains of every seed (R2: each well from its held-out fold), counted where the channel is active for the well (`prepare()`'s `channel_mask`); the response sign then follows from the monotone bucket and kernels (Gate R3 criterion 1) | ✅ 2026-12-14: 64 complete runs, 0 wrong-signed gains on every hard-constrained run (`docs/rq2_signs_v5.md`); skipped: ladder rung 1 (v4's response model) and L3–L5 (still on Kaggle, checked when they arrive) |
| 3 | Every checkpoint replayable: each seed's saved model, rebuilt from `config.json` and `seed_<k>.pt`, reproduces its saved predictions within 1e-5 m on the machine type that made it, and within **1e-4 m when rebuilt on another CPU** (plan v3 §9 item 9, Assil 2026-12-07: float32 rounding across CPUs); the largest difference over all seeds is reported | `PFE_DATASET=v5 python -m scripts.replay_check_v5 --tol 1e-4 --workers 3` (T123) on the laptop (another CPU for every R4 run): `hybrid_gnn.replay` + `seed_outputs` against `seed_<k>.parquet` for every seed of every `p5_` run (folds included) → `results/logs/replay_check_v5.csv` | ✅ tool (T123, `b1e00ea`); ⚠ early look 2026-12-07: six real seeds replayed on the laptop at 1.0–1.4 × 10⁻⁵ m (float32 on another CPU; step 16 note): the tolerance's treatment goes to Assil; ✅ 2026-12-14 (plan v3 §9 item 10): **all 620 Colab seeds replay on their own machine type (Colab high-mem, AMD EPYC 7B12) with a largest difference of 0.000 m** (limit 1e-5 m; `results/v5/_diag/replay_check/replay_check_v5_colab_7B12.csv`); all 190 Kaggle seeds replay on the desktop within 8.5e-6 m (inside even the same-machine limit); cross-CPU deviation reported: 10 seeds of M1's two refit runs at 1.1–5.3e-4 m on the desktop (Intel i5-10400F) |

Also recorded at the gate (descriptive, not pass/fail): the RQ2 soft strength chosen on validation by `p5_M4_select`
(`results/v5/p5_M4_choice.json`, copied from the session's state after the pull); the machine of every block (Colab
high-mem CPU, AMD EPYC 7B12, for M1, M2, M4 (plan v3 §9 item 6); Kaggle CPU for K_ref, M3, M5, M6, L); budget stops and resumptions, if any.

## Verdict (2026-12-14)

**Gate R4 passed** on 2026-12-14: criteria 1–3 met (criterion 3 in its same-machine form, plan v3 §9 item 10, with the
cross-CPU gaps reported beside it). The ladder's last runs (L3's two seeds, L4, L5; Kaggle version 4) are descriptive and not
primary: criteria 2 and 3 are applied to them when they arrive, and any failure is reported to Assil. R5 may start: test
windows open (`--allow-test-period`, the dashboard's `TEST_WINDOWS_OPEN`).

## Decisions (Assil)

- **2026-12-14, criterion 3 (plan v3 §9 item 10, the recommended option):** the full cross-CPU check on the new desktop replayed
  790 seeds: all 190 Kaggle seeds within 8.5e-6 m and 590 of 600 Colab seeds within 1e-4 m; 10 seeds of M1's two refit
  runs fail by its letter (1.1–5.3e-4 m, one well per run; float32 differences between AMD and Intel CPUs; a replay on one
  CPU is bit-identical). Every Colab seed is therefore replayed on its own machine type (Colab high-mem, AMD EPYC 7B12) against
  1e-5 m, and the Kaggle seeds on Kaggle; criterion 3 passes if every seed passes on its own machine type, with the cross-CPU
  gaps reported beside it as a documented deviation.

## Where the runs are (plan v3 §9 item 6: high-mem CPU sessions, AMD EPYC 7B12 required)
- `r4m1` (M1), `r4m2` (M2, then the CPU baselines), `r4m4` (M4a → `p5_M4_select` → M4b): Colab high-mem CPU, detached
  launchers `colab-launch-r4m1/2/4`; logs `results/_colab_cli/<name>/launch.log`, then `watch.log`.
- Kaggle kernel `pfe-v5-cpu` version 3 (K_ref, M3, M5, M6, L), pushed 2026-12-07.
- Colab L4 `r4g` (GPU baselines).
