# Gate R2 checklist (v5 plan; criteria from `gemini_neon_review.md` §6, "Gate R2 (Must Pass Before R3)")

Kept by Claude; each line names its evidence. Status: ✅ met · 🔄 in progress · ⬜ not started · ⛔ waiting for Assil.
Last update: 2026-11-28 (the Roussillon part passes; criterion 2 deferred by Assil).

| # | Criterion (review's wording, shortened) | Evidence | Status |
|---|---|---|---|
| 1 | ROBOT HermiT consistency: 0 errors | `python -m tests.test_ontology` gates 5 and 7 (ELK and HermiT consistent, ROBOT report 0 ERROR), ontology 0.13.0, 2026-11-28 | ✅ |
| 2 | OOPS!: 0 critical pitfalls | `python -m src.kg.oops_scan` → `docs/oops_report.md`; rescan of **2026-12-03** on lulcw 0.13.0 (6,180 triples sent; raw answer `data/raw/oops/2026-12-03/`): **no critical pitfall**; 8 pitfalls and suggestions, each with a verdict (`configs/oops_verdicts.csv`; new since 2026-11-16: P30 on two reused classes, not ours; P32, two lulcw classes sharing an English label with SAREF4WATR, accepted: closeMatch in the ledger); the service had answered HTTP 503 seven times on 2026-11-27 and 28 | ✅ 2026-12-03 (deferred by Assil on 2026-11-28 until the service was back) |
| 3 | Entailment ledger: 100 % pass | `tests.test_ontology` gate 8 (2026-11-28, ontology 0.13.0): every asserted correspondence in the alignment modules, no rejected one asserted, required subsumptions hold, no forbidden one | ✅ |
| 4 | SHACL: 0 violations on the Roussillon v5 graph | release 2026-11-28T13:39:45Z (`src.kg.apply_rules`: `shacl_conforms_no_violation: true`; 789,020 facts + 288,075 derived triples); test_kg, test_kg_rules, test_release pass (2026-11-28) | ✅ |
| 5 | SHACL: 0 violations on the Manouba graph | the Manouba graph does not exist yet: it needs the aquifer's extent (Ferchichi et al. 2017 or Saidi et al. 2017, to download); proposal in `docs/notes/step16_v5.md` (R2.4, Manouba) | ⛔ |
| 6 | All 16 CQ test suites pass (incl. CQ10, CQ15, CQ16) | all 16 CQs built (CQ9, CQ13: T91, 2026-11-28); `tests.test_cq` passes (fixtures and data, 2026-11-28), test_kg_rules passes (fixtures and negative controls, CQ10 and CQ16 included); the data parts of CQ10 and CQ16 wait for model outputs (R5) | ✅ |
| 7 | Oxigraph queries < 1 s | `python -m src.kg.cq_timing --store memory` → `docs/cq_timing_v5.md` (2026-11-28, idle laptop): 6,106 calls of 35 query files, slowest `cq12_accounting` 0.93 s; the 5 files the checks do not call timed separately (max 0.014 s); cq04_status and cq07_status rewritten (3.82 s → 0.03 s, 0.61 s → 0.02 s, identical answers); CQ10 and CQ16 have no data yet | ✅ |
| 8 | Export equivalence test passes | `tests.test_export`, `test_inventory`, `test_controls` pass on the exports of 2026-11-28 (three policies); contents equal to the previous exports up to 5.3e-16 relative on float weights | ✅ |
| 9 | 0 of 33 core wells weather-blind in arm D | T65: 32 of 33 core wells have a recharge path; CARRIE (unit outside BD LISA) is the named exception (`docs/analysis_plan_v3.md` §2) | ✅ with the named exception |
| 10 | SO1 alignment P/R/F1 tables | RPG → HCAT3: `docs/alignment_hcat_v5.md` (eval strict F1: fuzzy 0.110, retrieval 0.151, Qwen3-8B 0.390 [0.304, 0.475]); RPG → AGROVOC: matchers ready to run blind (T97), scoring waits for Assil's gold labels | ✅ HCAT · ⛔ AGROVOC |
| 11 | Two-track extraction P/R/F1 tables | Track 2: eval F1 0.113 (P 0.069, R 0.318; sample check implied precision ≈ 0.17), `docs/notes/step16_v5.md`; Track 1: pilot done, review sheet `data/interim/track1_review_pilot.xlsx` waiting for Assil, then the main run (28 papers) | ✅ Track 2 · ⛔ Track 1 |

**Not gate criteria but measured for R2.4:** France → Tunisia reuse (`docs/ontology_reuse_tn.md`: 97.1 % of terms; 66/83
shapes, 7/17 rule shapes, 14/40 CQ queries reusable unchanged at 0.12.0; regenerate after each ontology change);
pyLODE documentation (`docs/ontology/`, regenerate after each ontology change).

**Waiting for Assil:** items 5 (a paper to download), 10 (AGROVOC labels), 11 (Track 1 pilot review). None of them
changes the Roussillon graph or model that R3 uses.

## Decisions (Assil, 2026-11-28, AskUserQuestion)

- **Gate R2 is split** (the recommended option). R3 (twin v2, tuning, black box) starts once the **Roussillon part**
  passes: criteria 1, 2, 3, 4, 6 (CQ9 and CQ13 built and every CQ suite passing; the data parts of CQ10 and CQ16 come
  with the model outputs in R5), 7, 8, 9, 10 (HCAT) and 11 (Track 2). The **parallel part** (criterion 5, the Manouba
  graph; 10, the AGROVOC scores; 11, Track 1) finishes alongside R3–R4: the Manouba graph before the dashboard (R6.1)
  that shows it, all three before R7's technical freeze. None of the three changes the Roussillon graph, export or
  model. Order kept so that no model is tuned on a graph that then changes: T91 (CQ9, CQ13) and its release rebuild,
  the two slow queries, the OOPS! rescan, then the `analysis-plan-v3` tag, then the tuning.
- **Country-neutral rules and queries: not done** (Assil chose to keep them as they are; the recommendation was to
  make them neutral). The France → Tunisia reuse numbers are reported as measured (`docs/ontology_reuse_tn.md`: 7/17
  rule shapes and 14/40 CQ queries reusable unchanged at 0.12.0), with the reason (French register codes checked in
  the shared files).
- **OOPS! deferred** (Assil, 2026-11-28 ≈ 15:20, the recommended option): the service answered HTTP 503 seven
  times over two days (2026-11-27 and 28); the Roussillon part of Gate R2 passes with criterion 2 deferred, on the
  last scan (2026-11-16, lulcw 0.7.1: no critical pitfall) and today's reasoner, ledger and SHACL gates. The rescan of
  the current ontology runs as soon as the service answers; a critical pitfall found then is fixed in the ontology
  (axioms only: the export is derived by the SPARQL rules from the facts) and reported with its effect, if any.
  **Done 2026-12-03:** the service answered again; the rescan of lulcw 0.13.0 found no critical pitfall, so nothing changes in the ontology, the release or the export (`docs/oops_report.md`).
