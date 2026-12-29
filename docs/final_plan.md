# Final plan (2026-12-22): correct the data, close the subject's gaps, freeze, write

Approved by Assil on 2026-12-22. It replaces the order of the remaining steps (R6, R7) in `docs/v5_plan.md`. Status of
every step is kept here.

Goal: every point of `sujet.docx` gets a real result, a small measured version, or a written reason. I can't promise that the graph improves accuracy.

## Strict rules
- One phase at a time. The next starts only when the gate passes.
- Rules are committed before any score. Choices use validation and left-out wells only, because we have already seen the drought scores.
- One last model round, then no more models. Kaggle CPU for now, a GPU if Assil finds one, no workers.

## Phase 1: correct the data
1. Read the refit now running on Kaggle, with the rules already written.
2. Make the corrected dataset (v5c) the official one. Refit LightGBM, Pastas and LSTM on it. The black box and fine-tuned Chronos-2 are refitted if a GPU arrives before Gate 2. Otherwise they stay on v5, and we say so.
3. Add automatic checks to every build: missing pumping reports, changed reference heights, impossible values.
- **Gate 1:** the raw data and the dataset agree, and the claim about pumping is kept, softened or dropped.

## Phase 2: put land use inside the model (our biggest gap)
4. Let land cover change the recharge: crops (RPG), towns and forests (CORINE) set how much rain evaporates before reaching the aquifer.
5. Compare with land use, without it, and with shuffled land use, 10 seeds each. Keep it only if it is no worse on validation and left-out wells. Report it either way.
6. Freeze the final model, and only then download the weeks after 22 November: one test on data nobody has seen.
- **Gate 2:** final model frozen and tested once.

## Phase 3: the subject's missing outputs
7. Zone maps from ontology rules: priority recharge and intensive pumping. Agricultural drainage is marked "not enough data".
8. The subject's own question: where would less thirsty crops help aquifer X most? Answered with a range, because the groundwater share of irrigation is uncertain.
9. One warning sheet (FR/EN): Chronos-2 says "low level in 3 months", our model and the graph say why and what could be done.
10. Nitrates, small: Hub'Eau measurements mapped against the 50 mg/L limit, by aquifer and crop. Description only.
11. Social vulnerability and use conflicts, small: farm data by commune, plus restriction days. First to be cut if time is short.
12. Score the AGROVOC alignment once your gold set exists.
- **Gate 3:** a checklist links each sentence of the subject to its evidence.

## Phase 4: freeze and write
13. Run all tests from a clean copy, tag the version, regenerate every number and figure.
14. Write the paper (target: end of April), then the thesis.

## What we will not do
- Chase a better drought score or try new architectures.
- Rerun the text extraction, unless a GPU arrives. Its 7 % precision is reported as weak.

## Decided by Assil on 2026-12-22 ("sounds good, let's start")
- v5c becomes the official dataset. The weeks after 22 November are downloaded only after the final freeze. Nitrates and social data are back, in small versions.

## What I need from Assil
- Open the offline dashboard, fill the AGROVOC gold set, ask for the defence date, and look for a GPU.

## Status (2026-12-29)

| Step | Status |
|---|---|
| 1 Read the refit | ✅ `docs/results_v5c.md`, `docs/data_audit_2026-12-22.md` §5. The four conclusions survive; the pumping sentence is **softened** |
| 2 v5c official | ✅ 2026-12-26: LightGBM, Pastas (reference) and LSTM refitted on Kaggle, settings unchanged (`docs/results_baselines_v5c.md`, `docs/results_hydro_v5c.md`). Decided by Assil on 2026-12-24: the v5 side experiments (other pumping reconstructions, control graphs, pump-link policies, ladder) are not refitted and stay a labelled v5 round; only the final arms are refitted, once, after the land-cover decision. The two ST-GNNs, the black box and Chronos-2 stay on v5 until a GPU arrives |
| 3 Automatic checks | ✅ `src/dataset/checks.py`, at the end of every build; a faulty v5c build stops. They find all three faults in v5 and none in v5c (`tests/test_dataset_checks.py`) |
| Gate 1 | ✅ passed on 2026-12-26 (next section) |
| 4 Land cover in the recharge | ✅ built on 2026-12-26 (`docs/analysis_plan_v3.md` §9 item 18): the graph states what covers each outcrop (ontology 0.14.0, release of 2026-12-26 16:51 UTC, no violation; arm D's links unchanged), the export carries K(t) and F, the model takes them with `--land-cover`; `tests/test_landcover.py` recomputes everything from the source maps |
| 5 With, without, shuffled | ✅ 2026-12-27: **kept** (`docs/results_land_cover_v5c.md`): no worse on validation weeks (+0.002) nor on left-out wells (−0.002), limit +0.02. No better than shuffled land cover, so no claim that the model uses each well's own land cover |
| 6 Freeze and test once | ✅ 2026-12-27: final model `p5_H_D_cover_r1` (arm D with land cover); the other arms refitted with land cover, conclusions unchanged (`docs/results_final_arms_v5c.md`); tag `final-model-frozen` on `e22c883` after the whole test suite; one test on 4 unseen weeks and 32 wells (`docs/results_post_freeze.md`) |
| Gate 2 | ✅ passed on 2026-12-27 (section below): frozen and tested once. The test shows no gain of the final model over v4 or over the distance graph |
| 7 Zone maps | ✅ 2026-12-29: rules, tables, map and report (`docs/results_zones.md`, `docs/analysis_plan_v3.md` §9 item 19); the same zones are classes defined by axioms and filled by rules in the graph (ontology 0.15.0, CQ17, `tests/test_zones_kg.py`); drainage answers "unknown" |
| 8 Less thirsty crops | ✅ 2026-12-29: `docs/results_crop_change.md`, `docs/analysis_plan_v3.md` §9 item 20. One tenth of the irrigated land changed gives the Pliocene 0.9 to 1.5 Mm³ a year and the Quaternary 0.4 to 2.3; what decides is whether the field was watered from a well. In the graph since ontology 0.15.0: one query answers the subject's question (`tests/cq/cq16_where.rq`), in the dashboard with a map |
| 9 Warning sheet | ✅ 2026-12-29: `docs/warning_sheet/` (FR and EN, two wells), `docs/analysis_plan_v3.md` §9 item 22. A real forecast to mid-March 2027, stored before the outcome; one sheet gives a cause, the other says that the model does not know; to be checked once after 2027-03-14 |
| 11 Farms and uses, small | ✅ 2026-12-29: `docs/results_farms_and_uses.md`, `docs/analysis_plan_v3.md` §9 item 21. Groundwater restricted every year since 2016; 8 communes where drinking water and farming draw on the same short resource; no commune with both small farms and heavy irrigation; replacing fruit trees by vines costs about 8,700 € of output per hectare |
| 12 AGROVOC score | ❌ dropped by Assil on 2026-12-29: the gold set stays empty, the stored answers stay unscored and are used nowhere. The matching measured on EuroCrops (`docs/alignment_hcat_v5.md`) is the reported result |
| Gate 3 | ✅ closed on 2026-12-29 (section below): decided by Assil, every sentence of the subject has its evidence or its reason in `docs/gate3_checklist.md` |
| 13 Tests, tag, numbers | 🔄 2026-12-29: all 23 final reports and their figures made again, identical to the committed ones. The full test run on a clean copy was stopped for lack of memory after 11 of 137 modules; no tag before it passes |
| 14 Paper, then thesis | 🔄 2026-12-29: plan with the final numbers (`docs/paper_v5_plan.md`), tables and two main figures made from the final data; the text waits for Assil's three answers (§5 there) |
| 10 Nitrates, small | ✅ 2026-12-27, brought forward during the last fits at Assil's request (no model reads it): `docs/results_nitrates.md`, `docs/notes/step17_subject_outputs.md`. 229 points of the plain, 5 in poor state, one of them 120 m deep; by crop the data cannot answer |

## Gate 3 (2026-12-29)

The gate asks for a checklist that links each sentence of the subject to its evidence. It is `docs/gate3_checklist.md`: no line is open.

- **Decided by Assil:** the subject's own example (an olive grove that becomes an intensive greenhouse), drip irrigation and artificial recharge in a small version, in one rebuild of the graph; the AGROVOC gold set dropped; push and merge.
- **The example, answered** (`docs/results_greenhouse.md`, rule in `docs/analysis_plan_v3.md` §9 item 23): with a well and the roof water led away, one hectare costs groundwater 4,300 to 11,600 m³ a year; with a canal and the roof water kept, it gains 4,000 to 7,500. Nitrate is the worst effect: 172 to
  614 kg of nitrogen a year against 47 at most. The change itself is not seen in the plain.
- **In the graph** (ontology 0.16.0, release of 2026-12-29 16:26 UTC, no violation): CQ19 to CQ21. The frozen model's links did not move: 78 tables compared with the release it was exported from, largest difference 4e-16.
- **What stays a limit,** with its reason: agricultural drainage (no public map), pastoral conflicts (no document for the plain), artificial recharge as a cause (two tests, no volume), pollution at the measured points (the data cannot show a crop or a greenhouse as the cause).

## Gate 2 (2026-12-27)

The gate asks for a frozen model tested once, not for a good score. Both are done; the score is reported as it is.

- **The model replays exactly** on the new data (largest difference with its saved predictions 0.00001 m).
- **No gain shown on the unseen weeks.** Median log RMSE ratio over 32 core wells, below 0 favours the final model: against the v4 model −0.005
  [−0.195, +0.273], against the v5 model −0.017 [−0.077, +0.014], against the distance graph +0.078 [−0.118, +0.470].
- **The distance graph leans ahead again,** as on left-out wells. For the v5 pair the interval just clears zero (+0.107 [+0.004, +0.278]). Seen afterwards,
  so a lead and not a test: the gap sits at the Pliocene wells (median +0.51 over 20 wells), our main story.
- **Weak evidence either way:** 4 weeks, about 80 % of the values not validated, one season. A second check with more weeks is needed before submission
  (`--after 2026-12-27`); it is reported beside this one and never replaces it.

## Gate 1 (2026-12-26)

- **The raw data and the dataset agree.** The three checks of `src/dataset/checks.py` find nothing in v5c and all three faults in v5
  (`tests/test_dataset_checks.py`, `test_dataset_v5_audit`, `test_bnpe_gaps`: pass).
- **The claim about pumping is softened** (`docs/data_audit_2026-12-22.md` §5): it holds for the wells that rose in 2023, not in general.
- **The baselines tell the same story on v5c.** Median NSE of the 33 core wells in the drought, v5 → v5c: LSTM 0.22 → 0.20, LightGBM
  0.04 → 0.00, Pastas −0.35 → −0.78, climatology −1.49 on both. On left-out wells: LightGBM −0.47 → −0.71, LSTM −0.67 → −0.63.
- **Two traps when reading them.** (1) The fall of Pastas is mostly its starting values, not the data: single starts range from −1.19 to −0.56 on
  v5 and from −1.31 to −0.50 on v5c, and v5's −0.35 was better than all ten. The median of the ten starts does not move (−0.89 and −0.89). (2) The LSTM now passes the Holm test against Pastas
  in the drought (p 0.035 for NSE, 0.048 for skill; 0.161 and 0.186 on v5). This is not a new finding: the family has 3 models here and 7 on v5, and
  the LSTM passes against only 5 of the 10 Pastas starts.

## Next session, in this order (Phase 1)

Written on 2026-12-22; steps 1, 2, 4 and 6 are done (table above). Commands run from the repository root with `.venv/bin/python` and
`PYTHONIOENCODING=utf-8`.

1. **Get the refit.** `scripts/kaggle_cpu.py status --dataset v5c`. When it is COMPLETE, first build the reference the scores
   need: `PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c PFE_RESULTS=results/v5c python -m src.models.naive`. Then
   `scripts/kaggle_cpu.py pull --dataset v5c`. If the 11 h budget cut it short, push again to finish:
   `scripts/kaggle_cpu.py push --dataset v5c --steps p5_queue --budget 11 --env P5_CONFIRMED=1 --env P5_QUEUE_STEPS=p5_G --env P5_PARALLEL=4`.
2. **Read it** with §4 of `docs/data_audit_2026-12-22.md`, and nothing else: do the conclusions hold (D vs C, B vs A, sign
   rules), did the pumping response grow at the affected wells, are there fewer wrong signs, does the credit for the 2023
   rises move from the river to the pumping. A small script writes the tables to `docs/results_v5c.md`. Then the paper's
   pumping sentence is kept, softened or dropped.
3. **Make v5c the official dataset.** Compare the LightGBM, Pastas and LSTM settings with v5's (unchanged, no new tuning) and
   push their refits to Kaggle. Decide with Assil which existing arms must be refitted on v5c; never mix v5 and v5c in one
   comparison.
4. **Automatic checks** in the dataset build for the three faults, each with a test that fails on the old data.
5. **Gate 1**, reported to Assil in plain words.
6. **While Kaggle runs, prepare Phase 2:** check the size of the CORINE download (ask above 2 GB), then write the rule for land
   cover in the recharge, its shuffled control and the keep-or-drop rule into `docs/analysis_plan_v3.md` §9. No fit before that
   text is committed and Gate 1 has passed.
