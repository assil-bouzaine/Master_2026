# Paper: moving the draft from v4 to v5 (plan, drafted 2026-12-18 by Claude; for Assil's review)

The manuscript in `paper/` (title, research questions and venue: CLAUDE.md §1a) was last edited on 2026-11-22. It describes
the v4 round (Phase 4 v1, tag `analysis-plan-v2`): sections 1–5 and 6.1–6.2 are drafted on v4; 6.3–6.6, the discussion,
the conclusions and the abstract are empty. Since then the v5 round (`docs/v5_plan.md`, adopted 2026-11-25) replaced the
dataset (v5), the ontology (`lulcw` 0.13.0, modules and profiles), the main model (Hybrid-GNN v2), the twin (v2), and added
the black box, the explanations and their benchmark (R5), the dashboard (R6) and the post-freeze check (R7.1). Every paper
tool in `paper/tools/` still reads v4.

This file plans the move. It changes no decision of CLAUDE.md §3; the points that need Assil are in §5.

## 1. The honest-reporting constraint

v5 was designed after reading v4's drought-period (test) scores (`docs/v5_plan.md` §2; `docs/analysis_plan_v3.md` says so in
its first paragraph). So the paper reports **two rounds**: v4, pre-registered, reported as it is; and v5, whose confirmatory
evidence is the twin (known truth), leave-wells-out, model selection on validation only, and the post-freeze weeks (R7.1).
v5's drought-period numbers are exploratory, and the v4 → v5 comparison is descriptive.

## 2. The story the evidence supports (as of 2026-12-18)

**Right for the right reasons where the ontology constrains, not more accurate.** Sources: step 16 note (R4 and R5
readings), `docs/results_arms_v5.md`, `docs/rq2_signs_v5.md`, `docs/results_twin_v5.md`, `docs/xai_benchmark_v5.md`,
`docs/r5_river_shortcut_v5.md`.
- *Accuracy (RQ1, exploratory on v5, pre-registered on v4):* no gain from the knowledge, in either round. As facts (B vs A)
  v5's B is about 10 % worse in R1 (interval excludes 0, undecided by the Holm rule). As structure (D vs C) no detectable
  difference (+0.03 [−0.11, 0.09]); on left-out wells D is worse (+0.15 [0.01, 0.27]). D does not beat rewired, random or
  complete graphs. The graph arms (drought NSE D 0.12, C 0.16) sit inside the baselines' range (LSTM 0.22, Pastas
  reference −0.35).
- *Reasons (RQ2, RQ3):* hard sign rules from the ontology cost no detectable accuracy, while an unconstrained model of the
  same accuracy gives wrong-signed responses at 18–39 % (recharge) and 18–53 % (pumping) of well × seed pairs; the soft
  penalty leaves 9–34 %. In the twin (Gate R3), the knowledge graph's links recover the true pumping contribution better than
  distance links in **30 of 30** worlds (p = 9.3 × 10⁻¹⁰), though accuracy hardly differs (log RMSE D/C −0.035, interval
  across 0): accuracy cannot tell right reasons from wrong ones.
- *Explanations (RQ4):* contributions per driver group, stated in ontology terms (CQ10 graphs: 0 SHACL violations), are
  faithful by construction (fidelity exact to 5 × 10⁻⁷ m; deletion better than chance at 31 of 33 wells; the randomisation
  check passes). They exposed a **shortcut where the ontology leaves the sign open**: the 2023 local rises of the deep
  Pliocene are credited to negative river responses (the Agly almost dried up) rather than to the drinking-water cut. A
  post-hoc structural sign rule removes it at no accuracy cost (+0.008), but the credit does not move to pumping.
  **Softened on 2026-12-24** after the refit on v5c (`docs/data_audit_2026-12-22.md` §5): at the wells that rose in 2023, the
  declared yearly volumes do not let the model credit the pumping cut, even after correction. Elsewhere, reporting gaps read
  as zeros had hidden pumping: once corrected, the learned response is 8.5 and 6.6 times larger at PD5 and PONT.
- *Pending:* the black box on the same graph (item 14, running 2026-12-18), its half of the benchmark (R5.3), the
  post-freeze weeks (R7.1).

## 3. Proposed structure (title unchanged)

| § | Now (v4) | Move to v5 | Sources | Status |
|---|---|---|---|---|
| 1 Introduction | drafted | contributions list: two rounds; twin v2; explanations as a shortcut detector | CLAUDE.md §1a; this file §2 | text after §2–6 |
| 2 Study area and data | drafted, v4 numbers | dataset v5 (forcing from 1990, heads refreshed 2026-11-25, canal intakes by basin, CQ15's satellite share as a sensitivity), same splits; the post-freeze window | `docs/dataset_v5_audit.md`, step 16 note (R1) | data final |
| 3 Knowledge graph | drafted, ontology 0.7.1 (CQ14 of 0.8.0 not yet in the text) | 0.13.0: seven modules and three profiles (core share), two-channel recharge (overlying leakage), basin canals, CQ9/10/13/15/16, alignments (SAREF4WATR, ENVO, SWEET, GEMET, SAREF4AGRI, CLC, HILUCS) and the HCAT experiment (AGROVOC when labelled), OOPS!, timings, reuse in a Tunisian profile | step 16 note (R2), `docs/alignment_hcat_v5.md`, `docs/ontology_reuse_tn.md`, `docs/cq_timing_v5.md` | final except the AGROVOC scores |
| 4 Models | drafted, Hybrid v1 + ladder v4 | Hybrid-GNN v2 (centred contributions, gains in sd units, soil bucket, fast + slow kernels, three recharge channels, basin canals, the graph encoder, stages A/B, flat imputed pumping), the 7-rung ladder, hard and soft signs, the black box Hetero-STGNN, the v5 baselines | `docs/analysis_plan_v3.md` §3–6 | final |
| 5 Design | drafted (twin v1, B1–B8) | twin v2 (30 worlds, criterion, slices), the lean R4 matrix (M1–M6, K_ref, ladder), metrics and statistics (unchanged rules + the replay tolerances), case-study and benchmark rules fixed before results, the post-freeze check | plan v3 §7, §9 items 4, 7, 9–14 | final |
| 6.1 Twin | v1 map | twin v2: 30/30, slices (π 0.1, 0.5, independent timing; G the stated limit) | `docs/results_twin_v5.md` | final |
| 6.2 Baselines | v4 | v5 baselines; the forecasting reference (Chronos-2) | `docs/results_baselines_v5.md` | final once the black-box rows land |
| 6.3 Knowledge as facts and structure | empty | M1, M2, M3 controls, regimes, reconstructions; the ladder as a descriptive row | `docs/results_arms_v5.md`, `reports/figures/phase5_contrasts_v5.png`, `phase5_controls_v5.png` | final |
| 6.4 Sign rules | empty | accuracy (M4) and wrong-sign rates | `docs/rq2_signs_v5.md` | final |
| 6.5 The black box | — | item 14: D vs C on the black box; hybrid vs black box | `arms_report` after `r4bbf` | pending |
| 6.6 Explanations | empty | the benchmark (both halves), the case studies, the river shortcut and the post-hoc sensitivity | `docs/xai_benchmark_v5.md`, `docs/case_studies_v5/`, `docs/r5_river_shortcut_v5.md` | black-box half pending |
| 6.7 Post-freeze weeks | — | v5 D vs v4 D and D vs C on unseen weeks (descriptive) | `docs/post_freeze_v5.md` (R7.1) | pending |
| 6.8 The first round | — | v4's pre-registered results in brief, and v4 → v5 (descriptive) | `docs/results_arms_v4.md`, `docs/results_v4_v5.md`, step 14 note | final |
| 7 Discussion | empty | ontology vs knowledge (the equivalence test: plain tables give the same edges); identifiability of pumping (deficit-shaped weekly spread, three reconstructions, the 2023 case); limits (one aquifer, hindcast, recovery period short, irrigation 0 % in the main pump policy); transfer (profiles, reuse numbers, the Manouba recipe) | this file §2; CLAUDE.md §3 | after §6 |
| 8 Conclusions, abstract | empty | the umbrella question answered | — | last |

## 4. Generators (every table and figure from a script, CLAUDE.md §6 rule 10)

| Item | Tool | Work |
|---|---|---|
| data tables, `data_numbers` | `paper/tools/data_tables.py` | add `--dataset` (v4 kept for §6.8), run on v5 |
| KG tables, `kg_numbers` | `paper/tools/kg_tables.py` | a `--dataset` switch (v4 stays valid: `grouped_classes` refuses a listed class the release lacks, so the groups must depend on the version); v5's 9 new fact classes (`AdministrativeArea`, `RestrictionOrder`, `RestrictionPeriod`; `WellPair`, `HeadDifferenceSummary`; `RegisteredParcel`, `ParcelZoneOverlap`, `SatelliteIndexObservation`, `Observation`) and 3 export relations (`recharge_leakage`; `monitors` and `overlies`, unit relations, not per-well drivers); rows for modules, profiles and alignments; `tests/test_kg_tables.py` per version (checked 2026-12-18) |
| baseline tables, `baselines_numbers` | `paper/tools/baseline_tables.py` | `--dataset v5`; the black-box rows when pulled |
| twin figure and numbers | `fig_twin_map.py`, `twin_slices_numbers.py` | new v2 versions from `src.analysis.twin_v2_report` |
| contrast table and figure (M1–M4, controls, ladder) | new, from `arms_report`'s saved report | new |
| sign table | new, from `rq2_signs_v5` | new |
| benchmark table | new, from `r5_xai`'s outputs | new, both halves |
| case-study figure (C2-1 canal; the 2023 Pliocene rises) | new, from `docs/case_studies_v5/` and `src.analysis.r5_river_shortcut` | new |
| post-freeze table | new, from `post_freeze`'s outputs | after R7.1 |
| study area, periods, influence figures | existing | rerun on v5 (periods: v5's dates) |

The ports and new generators are mechanical once §5's points are decided: worker tasks, each with a test that the macro
values equal the source tables.

## 5. Points for Assil (to decide before the text is written)

1. **How the two rounds appear.** Recommendation: v5 is the paper's model and design; the introduction and §5 say plainly
   that a first, pre-registered round (v4) came first and that its test results informed v5; §6.8 reports v4's pre-registered
   results briefly (they agree with v5 on the main findings: no accuracy gain, sign rules at no cost); v5's confirmatory
   evidence is the twin, leave-wells-out and the post-freeze weeks. Alternative: v4 as the main result and v5 as a revision
   (closer to pre-registration, but it presents the weaker model and the older ontology).
2. **What stays in the thesis only.** Recommendation: the alignment experiments (SO1), the text extraction (Track 1/2), the
   dashboard (SO5) and the full CQ catalogue go to the thesis; the paper keeps one paragraph each where they support a claim
   (the KG's reuse, the explanations' CQ10).
3. **Length and format.** The venue (Environmental Modelling & Software, CLAUDE.md §1a) and its Guide for Authors are to be
   checked on the journal's page before the text is cut to length; nothing about its limits is assumed here.
4. **Front matter.** The supervisors' names and affiliations, the corresponding author, and the SAVE Water / PRIMA grant
   number (`paper/main.tex` TODOs).

## 6. Order

1. Assil's answers to §5.
2. Generator ports and new generators (workers), each checked against its source table.
3. Text of §2–5 and §6.1–6.4, 6.8 (final evidence); §6.5–6.7 as R5.3 and R7.1 land; §7, §8 and the abstract last.
4. After `thesis-technical-freeze` (R7.2): every number regenerated from the tagged state, then the full read-through.
