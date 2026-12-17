# Gate R5 checklist (R5 → R6; written 2026-12-17)

Gate R5 closes R5 (`docs/v5_plan.md`): R6's dashboard work is code until then, and Gate R6 is not judged before it passes.
Criteria from `gemini_neon_review.md` (Phase R5, "Gate R5"), with the tool that gives the evidence and the reading rules of
plan v3 §9 items 7 and 11. Started 2026-12-17 (Claude). Criterion 2's evidence was read before this sheet was written (step
16 note, 2026-12-17); criteria 1 and 3 had their rules fixed beforehand (item 7: the case list; item 11: the benchmark).

| # | Criterion (review, Phase R5) | Evidence (tool) | Status |
|---|---|---|---|
| 1 | CQ10 SHACL: 0 violations on the result graphs of the real runs | `src/explain/case_studies.py --allow-test-period` validates every case's CQ10 facts with the CQ10 shapes (`docs/case_studies_v5/manifest.json`, key `cq10`); the shapes' negative controls in `tests/test_result_graph.py` (T110) | ✅ 2026-12-14: 29 CQ10 graphs (every flagship and sample case; flagship (b)'s group medians have none), all conform, 0 violations; the CQ16 scenario graph also conforms |
| 2 | The flagship cases NYLS-1 and C2-1 reflect physically valid, sign-consistent mechanisms, not broken withholds | The reports in `docs/case_studies_v5/`; the reading in `docs/notes/step16_v5.md` (2026-12-17) | ✅ 2026-12-17: every accepted or qualified statement of the two flagships has the ontology's sign; the withheld ones are small contributions (< 0.05 m) or poorly validated weeks, not broken outputs. Recorded limits: NYLS-1 is not where our data show the 2024 rise; flagship (b)'s Pliocene explanation rests on free-signed river responses (a probable shortcut). The post-hoc sensitivity `p5_S1_D_structure_r1` (plan v3 §9 item 12, 2026-12-17) removes it at no cost in accuracy (median per-well log RMSE ratio +0.008, no effect of interest), but the credit for the 2023 rises does not move to pumping (step 16 note) |
| 3 | A quantitative fidelity+/− table and the Adebayo randomisation sanity-check plot, committed | `src/explain/r5_xai.py` (T130: the hybrid half; the black-box half when its final fits exist) → `docs/xai_benchmark_v5.md`, `reports/figures/r5_randomisation_v5.png`, `reports/figures/r5_deletion_v5.png`; rules in plan v3 §9 item 11 | 🔄 hybrid half ✅ (T130, `d24f1ce`: fidelity exact to 5e-7 m, deletion better than chance at 31/33 wells, randomisation check passes); black-box half: code ✅ (T131, `f296af5`), its L4 run after `r4bb`'s final fits |

## Where the runs are
- Main model `p5_M2_D_r1` (10 seeds) and its siblings `_r2`, `_r3`; rewired controls `p5_M3_Edeg0_r1` … `Edeg4_r1`.
- Black box: `r4bb` (Colab L4; arm C's tuning resumed 2026-12-17 from its 12 trials, then D's tuning and the final fits of
  C and D, 5 seeds each).
- Post-hoc sensitivity `p5_S1_D_structure_r1` (plan v3 §9 item 12): done 2026-12-17 (Colab high-mem, AMD EPYC 7B12; read in the step 16 note).
