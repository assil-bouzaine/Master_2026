# Paper: moving the draft to the final results (plan of 2026-12-18, brought up to date on 2026-12-29)

The manuscript in `paper/` was last edited on 2026-11-22 (one false sentence was removed on 2026-12-29). It describes the first round (dataset v4, tag `analysis-plan-v2`): sections 1 to 5, 6.1 and 6.2 are drafted on v4; 6.3 to 6.6, the
discussion, the conclusions and the abstract are empty. Every paper tool in `paper/tools/` still reads v4. This file says what changes. It decides nothing by itself: the points that need Assil are in §5.

## 1. What the paper must say about how the work was done

| Round | What | Known when it was designed | Status of its scores |
|---|---|---|---|
| 1 (v4, `phase4-v1-frozen`) | first hybrid model, 378 fits | nothing about the test weeks beyond the baselines' error diagnosis | the pre-specified result, reported as it is |
| 2 (v5, `analysis-plan-v3`) | new dataset, new model (Hybrid-GNN v2), black box, explanations | round 1's drought scores | drought scores exploratory |
| 3 (v5c, `final-model-frozen`, 2026-12-27) | three faults in the data corrected, land cover inside the recharge, final model `p5_H_D_cover_r1` | round 2's scores too | exploratory; the last round, no model after it |

Independent evidence is limited to what `docs/analysis_plan_v3.md` §0 lists: the twin (known truth), the wells left out of the training, choices made on validation weeks only, and the weeks after the freeze (4 weeks scored once on 2026-12-27; a second test in
spring 2027). The three rounds are not compared as if they were a race: datasets and machines differ.

## 2. The story the evidence supports

**Knowledge from the ontology does not make the simulation more accurate. It makes the reasons right where it constrains them, and it shows where they are wrong.** Final numbers (v5c with land cover unless said otherwise; median over the 33 core wells of the drought
log RMSE ratio, below 0 favours the first arm):

- **Accuracy (RQ1).** Knowledge graph against distance graph: +0.010 [−0.143, +0.147] at known wells, +0.059 [+0.006, +0.224] at left-out wells (the distance graph leans ahead; undecided by our rule, p 0.22). Knowledge as facts leans the same way: B vs A
  +0.145 [+0.065, +0.316], also undecided, Holm p 0.125 (without land cover). Drought NSE: D 0.13, C 0.06, LSTM 0.20, LightGBM 0.00, Pastas −0.78. The unseen weeks show no gain either: +0.078 [−0.118, +0.470] against the distance graph.
- **Reasons (RQ2, RQ3).** In the twin the knowledge graph recovers the true pumping effect better than the distance graph in **30 of 30** worlds (error 0.23 against 0.34; the oracle 0.22), while the accuracy hardly differs (−0.035 [−0.093, +0.037]). Accuracy cannot tell a right reason
  from a wrong one. On real data the sign rules cost nothing (+0.003 [−0.005, +0.063]); without them 21 % of the well × seed pairs answer more pumping with a higher level (50 % for the pumping that no link explains).
- **Explanations (RQ4).** They follow the computation exactly (5 × 10⁻⁷ m), beat chance at 31 of 33 wells and pass the randomisation check. They also **exposed a shortcut where the ontology leaves the sign open**: the rise of deep wells in 2023 was credited to rivers.
- **Data (new since the first version of this plan).** Reporting gaps read as "no pumping" had hidden real pumping effects: once corrected, the learned response is 8.5 and 6.6 times larger at two wells. The conclusions did not move. The sentence "the data do not let the model see pumping" is
  kept only for the wells that rose in 2023.
- **Land use (new).** Land cover inside the recharge changes nothing in accuracy (+0.002 on validation weeks), and the wells' own land cover does no better than shuffled land cover. It is kept because it lets the model answer land-use questions. Reported as it is.
- **The black box** on the same two graphs: no gain from the knowledge graph either; the distance graph leans ahead (+0.101 [+0.049, +0.206], undecided, p 0.13). It stays on dataset v5 until a GPU is found.

## 3. Proposed structure (title unchanged)

| § | Now | To do | Sources |
|---|---|---|---|
| 1 Introduction | v4 text | contributions list: three rounds; twin; explanations as a shortcut detector | §1 and §2 above |
| 2 Study area and data | v4 numbers | v5c: weather from 1990, levels to 2026-11-22, canals by river basin, the data audit and its automatic checks | `docs/data_audit_2026-12-22.md`, `docs/dataset_v5_audit.md` |
| 3 Knowledge graph | ontology 0.7.1 | 0.16.0: seven modules and three profiles, what covers each outcrop, 21 questions, alignments and their tests, the size of the reuse for a Tunisian profile | `docs/ontology_design.md`, `docs/ontology_term_usage.md`, `docs/ontology_reuse_tn.md`, `docs/alignment_hcat_v5.md` |
| 4 Models | first hybrid | Hybrid-GNN v2 with land cover in the recharge, hard and soft signs, the black box, the baselines | `docs/analysis_plan_v3.md` §3 to §6 and §9 item 18 |
| 5 Design | first twin | the three rounds, the twin's criterion, metrics and statistics, rules fixed before results, the test after the freeze | `docs/analysis_plan_v3.md` §0, §7, §9 |
| 6.1 Twin | first twin's map | 30 of 30, the slices, the stated limit | `docs/results_twin_v5.md` |
| 6.2 Baselines | v4 | v5c for LightGBM, Pastas and LSTM; v5 for the GPU models, labelled; Chronos-2 as the forecasting reference | `docs/results_baselines_v5c.md`, `docs/results_baselines_v5.md`, `docs/results_forecast_v5.md` |
| 6.3 Knowledge as facts and as structure | empty | final arms, left-out wells, control graphs (v5), black box | `docs/results_final_arms_v5c.md`, `docs/results_arms_v5.md` |
| 6.4 Sign rules | empty | accuracy and wrong signs | `docs/results_final_arms_v5c.md`, `docs/rq2_signs_v5.md` |
| 6.5 Explanations | empty | benchmark, one canal well, the river shortcut; with the final model if §5 point 3 says so | `docs/xai_benchmark_v5.md`, `docs/case_studies_v5/`, `docs/r5_river_shortcut_v5.md` |
| 6.6 Land use | not planned | land cover: kept, no gain; one paragraph on "less thirsty crops" if §5 point 2 says so | `docs/results_land_cover_v5c.md`, `docs/results_crop_change.md` |
| 6.7 Unseen weeks, first round | empty | the 4 weeks; round 1's results in brief | `docs/results_post_freeze.md`, `docs/results_arms_v4.md`, `docs/results_v4_v5.md` |
| 7 Discussion | empty | the ontology against plain tables (same links by test); what pumping data can and cannot show; one aquifer, short recovery, no farm pumping in the main links; reuse elsewhere | this file |
| 8 Conclusions, abstract | empty | last | — |

## 4. Generators (every table and figure from a script, CLAUDE.md §6 rule 10)

| Item | Tool | State on 2026-12-29 |
|---|---|---|
| data tables and numbers | `data_tables.py --dataset v5c` | ✅ both datasets, tested |
| knowledge-graph tables and numbers | `kg_tables.py --graph v5` | ✅ both releases, tested; the table of all 77 classes is for the supplement |
| study area, periods | `fig_study_area.py --graph v5`, `fig_periods.py --dataset v5c` | ✅ both versions, tested |
| one influence record | `fig_influence.py` | ✅ reads the released graph |
| **twin** | `fig_twin_v2.py` → `figures/twin_v2`, `tables/twin_v2_numbers.tex` | ✅ new, tested: the level hardly changes, the pumping effect is recovered better in 30 of 30 |
| **accuracy on the real aquifer** | `fig_contrasts.py` → `figures/contrasts`, `tables/contrasts_numbers.tex` | ✅ new, tested: links, facts, sign rules, black box and unseen weeks, with the kind of evidence of each row |
| **scores of every model** | `scores_table.py` → `tables/scores.tex`, `tables/scores_numbers.tex` | ✅ new, tested: 13 models on one page, the four that were fitted before the correction of the data are marked. `baseline_tables.py` stays as the record of the first round |
| wrong signs, land cover, explanations | new | ⬜ with the text that uses them |
| case studies (the canal well, the 2023 rises) | new, from `docs/case_studies_v5/` and `r5_river_shortcut` | ⬜ with §6.5 |

The files in `paper/tables/` and the two old figures are still those of the first round, because the text still describes it. They are made again when the text moves (§5). The tools without an option write the final version.

## 5. Points for Assil (to decide before the text is written)

1. **How the three rounds appear.** Recommendation: the final model is the paper's model. The introduction and §5 say plainly that a first, pre-specified round came before and that its test scores informed the rest; §6.7 gives its results in brief (they agree on the main
   findings: no gain in accuracy, sign rules at no cost). Alternative: round 1 as the main result and the rest as a revision. It is closer to a pre-registered study, but it presents an older model on data we know to be faulty.
2. **What stays in the thesis only.** Recommendation: the matching of crop names, the text extraction, the dashboard, the warning sheets, the zone maps, the farms, the nitrates and the greenhouse go to the thesis. The paper keeps one paragraph on what the graph can answer beyond the model.
   Alternative: "where would less thirsty crops help" gets its own results section, which brings the paper closer to the subject and makes it longer.
3. **Which model do the explanations explain?** (found on 2026-12-29) The case studies and the explanation benchmark were made with the second round's model (`p5_M2_D_r1`, data before the correction). The paper would present the final one (`p5_H_D_cover_r1`). Their
   rule asks that a statement holds under three ways of spreading the pumping over the year, and the final model was fitted with the first one only. Recommendation: fit the final model under the two others on Kaggle (2 runs of 10 seeds, same settings, no choice to make),
   then repeat the case studies and the benchmark with the windows, wells and rules already fixed, and report both. Alternatives: repeat them with the first way only and say so in every statement (no fitting, on the laptop); or keep the old ones, labelled.
   "One last model round, then no more models" is a rule Assil approved, so the two fits need his word.
   Ready since 2026-12-29: the third way of spreading the pumping, made from the corrected volumes (`data/interim/pumping_weekly_cropcal_v5c.parquet`). Before that day the code would have taken the uncorrected one.
4. **The journal's rules.** Its page refuses scripts (tried on 2026-12-29). Assil opens the Guide for Authors of *Environmental Modelling & Software* in the browser and gives the limits on length, abstract and highlights. Nothing is assumed here.
5. **Front matter.** The supervisors' names and affiliations, the corresponding author, and the SAVE Water / PRIMA grant number (`paper/main.tex`, marked TODO).

## 6. Order

1. Assil's answers to §5 points 1 to 3.
2. The tools of §4, each checked against its source table.
3. Text of §2 to §6; then §1, §7, §8 and the abstract.
4. A full read-through against the tagged version, every number from a script.
