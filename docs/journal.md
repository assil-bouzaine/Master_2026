# Project journal

What we did since the first commit, the choices we made and why, what failed, and where each piece goes in the
*rapport*. Written on 2026-12-22 from the 580 commits of the branch `master_2026_fixes`, the step notes, the decision
records and the saved results.

**How to use it for the rapport**
- Part 2 tells the story in order. Part 3 lists every choice with its reason: this is the "choix méthodologiques" material.
- Part 4 lists the choices we took back, part 5 what went wrong, part 6 the negative results. A jury asks about these.
- Part 9 says which source feeds which chapter.
- Take the final numbers from the generated files (`docs/results_*.md`), not from here: some will change once the corrected
  dataset v5c is official.

**Words used below.** *Arm A*: our model with basic inputs. *B*: A plus facts from the knowledge graph. *C*: B plus a
graph built from distances. *D*: B plus the knowledge graph's own links (the main model). *E, F*: D's graph rewired or
random. *NSE*: 1 is perfect, 0 is no better than the mean. *Drought*: May 2022 to November 2025. *Log RMSE ratio of D
against C*: negative means D makes smaller errors; −0.05 is about 5 % less error. The full glossary is in
`docs/notes/README.md`.

---

## 1. Where the project stands (24 December 2026)

**Question.** When does explicit hydrogeological knowledge improve groundwater simulation, and how reliable are the
explanations, when pumping is poorly known?

**Answer so far.**
1. **The knowledge does not make the model more accurate.** Two rounds of experiments (v4, then v5) found no gain, either
   from its facts or from its links. On wells left out of training, its links do somewhat worse than plain distance.
2. **It gives physically correct reasons at no detectable cost in accuracy.** Without the ontology's sign rules, a model of
   the same accuracy learns 18–53 % of its pumping responses backwards (more pumping, higher water). With them, none.
3. **In made-up worlds where the truth is known, D finds the real effect of pumping better than C in 30 of 30 worlds.**
4. **The explanations are exact, and they exposed a shortcut** where the ontology leaves the direction open: the model
   explained the 2023 rises of the deep aquifer by the river drying up.
5. **For early warning, Chronos-2 is the better tool.** Our model says why, not when.

**Still open.** The baselines on the corrected data (v5c), land use inside the model, the missing outputs of the subject, the
frozen final model, the paper and the thesis: `docs/final_plan.md`.

| Tag or gate | Date | Meaning |
|---|---|---|
| Gate 1 (feasibility), Gate 2 (baselines) | written 13 Oct, answered 23 Oct | the supervisor left the choices to Assil |
| Gate 3 (ontology, model, statistics) | 20–21 Nov | decided by Assil; the supervisor's view on the public repository still to ask |
| tag `analysis-plan-v2` | 22 Nov | rules frozen before the v4 experiments |
| tag `phase4-v1-frozen` | 25 Nov | the v4 results, kept as they are |
| Gate R1 (data v5), R2 (ontology, Roussillon part) | 26 and 28 Nov | |
| tag `analysis-plan-v3` | 28 Nov | rules frozen before the v5 experiments |
| Gate R3 (twin), R4 (experiments), R5 (explanations) | 5, 14 and 18 Dec | |
| Gate R6 (dashboard) | automated part, 18 Dec | the offline page still has to be opened once by hand |

---

## 2. The story, period by period

### 2.1 Before October: the subject and a first exploration
- **23 February** (`bc0c151`): first commit, with the subject, the SAVE Water proposal and the lab guide.
- **August:** first look at the data. The downloads were lost; only the counts survived (`CLAUDE.md` §8). This is where the
  rule "nothing is done until it runs from cold" comes from: every download is now a script with a log (`data/README.md`).

### 2.2 5–13 October: data, geology, first models
**Done.** Repository and pinned environment (`eac175f`); 101 piezometers, 33 in the working set (`245c2f7`); farm parcels
(`33ccaa4`); declared pumping (`a2b842f`); aquifer layers (`eb4a8ba`); weather, rivers and the weekly dataset v1
(`92042ea`); first baselines (`699f1f3`, `3645771`); dataset v2, automatic tuning, ensemble (`776a3fd`); Gate 1 and Gate 2
memos.

**Found**
- **The subject's chain "crops pump the aquifer" is weak here.** In the plain, irrigation is 84 % river water, brought by
  canals. Drinking water is 99 % groundwater. This changed the whole framing.
- **"Water flows downward" is false as a rule.** The shallow level is above the deep one in only 50.5 % of 17,124 weekly
  comparisons over 17 pairs of wells. So we never constrained the order of the levels.
- **Vines did not decline.** Their share fell from 38 % to 32 %, but in hectares they are stable: more land was declared.
- **Flat drinking-water pumping makes Pastas cheat.** It used evaporation to imitate the summer drop. This was our first
  "wrong reason", the kind of error the title asks about.
- More years and more wells did not improve the drought. The models lacked information, not examples.

**Sources:** notes `step01` to `step10` in `docs/notes/`, `docs/memo_gate1_feasibility.md`, `docs/summary_gate2_results.md`.

### 2.3 20 October: the critical review, and fair measurements
**Done.** A review of our own work (`docs/feedback.md`) stopped the march forward. Drought and recovery are scored apart,
the KGE no longer depends on sea level, wells are grouped into spatial clusters for the tests (`5d00bee`). Dataset v3 uses
the real 2024 pumping and written filling rules (`ecf7ceb`). New baselines: EA-LSTM, a Taccari-style graph network, a
Pastas version with all nearby pumps, the same tuning budget for every model (`9e286ef`).

**Found**
- In the drought itself every model had a negative NSE. The "0.25" we had reported mixed drought and recovery.
- Once neighbouring wells stop counting as independent, no machine-learning model was significantly better than Pastas.
- The 2024 canal volumes were not missing: they had been published without a usage code. **Check why data look missing
  before filling them.**
- Same aquifer unit within 5 km, and similar depth, explain how wells move together beyond distance
  (`docs/kg_precheck.md`). This justified building the knowledge graph.

**Source:** `docs/notes/step12a_fixes.md`.

### 2.4 23–24 October: the plan is rebuilt
**Done.** A project review compared the work with the subject (`cbe976f`). The supervisor answered "do what is best for the
project", so Assil took the open decisions (`e2ddb31`): the hybrid model, signs guaranteed by construction, the
semi-synthetic twin, drinking-water pressure on the Pliocene as the main story, the title. A second review (Codex) led to
dataset v4, well groups kept together in the left-out-well test, and a stricter test (`6e92512`, `df1eb55`). Each pumping
point was attributed to an aquifer (`e19f3f6`). The first ontology version (`e6418f9`) and the first knowledge graph
(205,650 facts, `e9326e0`) followed.

**Found**
- The pump-to-aquifer rules are right 92–95 % of the time on 130 recorded boreholes. The accepted links carry 72 % of the
  plain's declared groundwater volume (61.8 % at the level of the exact unit).
- **No irrigation volume passes the accepted links**, so our claims are about drinking water, not farm pumping.
- In dataset v3, "left-out" wells sometimes had a twin 20 m away in training. The graph models looked best on left-out
  wells there. With twins kept together (v4) they no longer did, so we withdrew the claim.
- Pastas depends on its starting values: a core well's drought NSE moves by a median 1.2 to 1.4 between starts.

**Sources:** `docs/review_2026-10-23.md`, `docs/supervisor_questions.md`, `docs/notes/step12b_review_fixes.md`,
`docs/pump_coverage.md`.

### 2.5 25 October – 6 November: land use, rules and questions in the graph
**Done.** A review of 25 October showed that no dated land use had entered the dataset, the models or the graph. We added
11 years of parcels, 14 crop classes with their FAO-56 water needs, and a test whose rules were written first (`0411ecc`,
`f03573d`, `8e3f420`). SHACL rules derive the graph's links and check them (`6e58885`, `aaa044a`). The competency questions
became SPARQL queries (`894da7a` to `87bc25e`), then recharge (`fc9b9c4`, `b1fb7d2`), rivers and canals (`1f23c2f`).

**Found**
- **The crop-thirst index brings no detectable improvement** (`4d63a7b`): median NSE gain +0.016 for LightGBM and +0.001 for
  the LSTM. The same LSTM trained on two different machines differs by 0.03, as much as the effect we were testing. Since
  then, both sides of a planned comparison run on the same type of machine.
- A sentence about a whole water body is not evidence for each of its aquifers. Applying this (`c12f471`) cut the wells whose
  river direction we may impose from 7 to 3.

**Sources:** `docs/notes/step12_ontology.md`, `docs/notes/step12d_land_use.md`, `docs/lu6_example.md`.

### 2.6 10–21 November: a model in steps, a twin, and Gate 3
**Done.** A review (Fable, `751db82`) said the knowledge side was strong but the main model did not exist yet. We froze the
ontology and built the model one ingredient at a time (`837e4f4`). The graph export was tested against plain tables
(`fac72d9`). The twin was built: real weather, wells and pumps, but invented water levels whose causes are known. Its 240
worlds were read with rules fixed before (`e7d48d3`, `3f4063c`). A review of 18 November (Astra) found 17 real defects,
fixed before any real result (`b57b837` to `5ab58f1`). Assil decided Gate 3 (`8d2011f` to `66bd71c`, `02a78c7`).

**Found**
- **A correction of our own claim.** We had written that fitting all wells together helps. Trained to the end, the gain over
  Pastas vanishes: early stopping had caused it.
- In the twin, the right graph hardly changes accuracy, but D recovers the pumping effect better than C in 82 % of worlds
  when training runs to the end, and in only 25 % when it is stopped early.
- **So a tie between C and D on real accuracy was expected before we ran it.**

**Sources:** `docs/notes/step13_ladder.md`, `docs/results_twin_v4.md`, `docs/gate3_decisions.md`.

### 2.7 22–25 November: the first full experiment (v4)
**Done.** Rules tagged `analysis-plan-v2`, then 378 fits (`docs/phase4_runs.md`), the black-box network on the same graph
(`1e31d8e`), and the first explanation code (`23029fc` to `4bae417`).

**Found** (`9dd8b44`, `docs/results_arms_v4.md`)
- Facts do not help: replacing them with random name tags gives the same score.
- C against D is undecided: +0.010, interval −0.13 to +0.11.
- Free models learn 32–42 % of the attributed pumping responses backwards. Hard sign rules remove this at no accuracy cost.

**Source:** `docs/notes/step14_phase4.md`.

### 2.8 25–28 November: the second round begins (v5)
**Done.** Assil adopted a full external review (`gemini_neon_review.md`) as `docs/v5_plan.md`, on a new branch (`5f6a732`).
Its claims were checked first: some were wrong (the canal flow series it proposed do not exist), some right (6 core wells had
no rain link). Then: dataset v5, with weather from 1990, refreshed levels and canals split by river basin (`6776aab`); a new
main model, the Hybrid-GNN v2 (`bcaf59a`); an audit that found invented pumping leaking into training (`9f5dfbc`); irrigation
seen from Sentinel-2 (`e2878f7`); the ontology in 7 modules with Europe, France and Tunisia profiles (`ebbcef2`); alignments to
SAREF, ENVO, SWEET, GEMET and CORINE; text extraction by a local language model.

**Found**
- The satellite irrigation rule agrees with the 2020 census for orchards, but not for vines or vegetables. It is called a
  **heuristic**.
- Text extraction is weak on the final test: precision 0.069, F1 0.113. Claude's reading of a sample of 19 suggests a
  real precision near 0.17.
- Automatic alignment of the French crop codes to the European crop list: F1 0.11 with word matching, 0.15 with embeddings,
  0.39 with the language model.
- 97.1 % of the ontology's 551 terms could be used unchanged in Tunisia. The rules and queries are less portable (7 of 17 and
  14 of 40), because they use French register codes.

**Sources:** `docs/notes/step16_v5.md`, `docs/irrigation_s2.md`, `docs/alignment_hcat_v5.md`, `docs/ontology_reuse_tn.md`.

### 2.9 28 November – 8 December: tuning, twin and launch
**Done.** Rules tagged `analysis-plan-v3`. The first tuning failed in 67 of its 96 trials. We found the cause, fixed it
(`6ec0a5b`) and tuned again: 0 failures in 96 trials. The new twin passed Gate R3 (`c704a7e`). The experiment matrix was cut
from about 3,070 fits to about 800 (`687032b`) and launched on 7 December. The dashboard, the what-if engine and the
explanation code were written while the models ran.

**Found.** In the twin, D's error on the pumping effect is below C's in **30 of 30** worlds (0.229 against 0.335; the true
links give 0.218), for nearly the same accuracy.

**Sources:** `docs/results_twin_v5.md`, `docs/hgnn_tuning_v5.md`, `docs/v5_runs.md`.

### 2.10 14–19 December: results and explanations of v5
**Done.** Gate R4 (`72e6a7d`): complete runs, no wrong sign under the hard rules, and 620 of 620 saved models reproduce their
predictions. Case studies whose list was fixed in advance (`73c88d5`). The benchmark of the explanations (`d24f1ce`,
`c2fbe10`). The dashboard with four tabs and an offline version.

**Found** (drought, 33 core wells)
- Facts (B against A): about 10 % more error, undecided by our rule. Links (D against C): +0.03, not detectable; on left-out
  wells +0.15, interval 0.01 to 0.27, so D is worse there.
- **Best real case: the well C2-1 at Millas.** In 2023 the canals carried less water, and the model credits the canal for the
  largest part of its fall, with the right signs.
- **The shortcut:** the model reproduces most of the 2023 rises of the deep Pliocene, but "because the Agly dried up".
  Forcing the physical direction removes this at no overall cost, yet the credit does not move to pumping.
- The hybrid's explanations add up exactly and are stable. Two black boxes of similar accuracy, given two different
  graphs, tell unrelated stories.

**Sources:** `docs/results_arms_v5.md`, `docs/rq2_signs_v5.md`, `docs/r5_river_shortcut_v5.md`, `docs/xai_benchmark_v5.md`,
`docs/case_studies_v5/`.

### 2.11 22 December: an honest check, and the final plan
**Done.** Assil asked whether we used and cleaned the data correctly and stayed on the subject. The audit (`53221a1`) found
three faults that every review had missed. The main one: boreholes with no declaration in 2014 were read as pumping zero, a
false cut of 7.3 Mm³ of drinking water. Dataset v5c corrects them; its refit was read on 24 December (part 10). We also
gave the hybrid a forecast mode (`367207f`, `71f0085`): it does not beat Chronos-2. Assil approved the final plan in four
phases (`b1dc84e`).

**Sources:** `docs/data_audit_2026-12-22.md`, `docs/results_forecast_v5.md`, `docs/final_plan.md`.

---

## 3. The choices, and why

"Assil" means he decided, usually between options with a recommendation. "Rule" means it followed from a check of the data
or from the written plan. Choices marked ↺ were changed later (part 4).

### 3.1 Subject and framing
| Date | Choice | Instead of | Why | Who |
|---|---|---|---|---|
| before Oct | The Roussillon plain (France) | a SAVE Water Living Lab | open data on every layer and 35-year records; no southern site has that openly | Assil |
| 13 Oct | Aim for a paper as well as the thesis | thesis only | forces checks that hold in front of reviewers | Assil |
| 23 Oct | Cover every objective of the subject, some in small measured versions | drop the hard ones | the jury reads the thesis against the subject | Assil |
| 23 Oct | Main story: pressure on the deep Pliocene; canal recharge second | the "crops pump the aquifer" chain | 20 of 33 core wells are Pliocene; drinking water is 99 % groundwater | Assil |
| 24 Oct | Claims limited to drinking-water pumping | claims on farm pumping | no irrigation volume has an accepted aquifer link | Assil |
| 23 Oct | "Simulation" in the title | "forecasting" | Chronos-2 forecasts better; our value is simulation and explanation | Assil |
| 23 Oct | Credit the ontology with traceability and reuse | credit it with accuracy | plain tables with the same rules give the same links, and a test proves it | Assil |
| 23 Oct ↺ | Transfer demo on Manouba, only if data arrive by the end of February | a second full study | protects the schedule | Assil |
| 26 Nov ↺ | No nitrates | a small nitrate layer | left as future work, as in the scope of 23 October | Assil |

### 3.2 Data
| Date | Choice | Instead of | Why | Who |
|---|---|---|---|---|
| 5 Oct | Wells with at least 8 years, active since 2024, at least 50 values a year | all 101 stations | the model must see dry and wet years | Rule |
| 13 Oct | Weekly time step | daily or monthly | daily is noisy; monthly hides the summer pumping cycle | Rule |
| 13 Oct | Train to 2019, choose on 2020 – April 2022, test on the drought from May 2022 | random split | the test asks about conditions never seen | Rule |
| 13 Oct | Drinking-water pumping partly seasonal | flat over the year | flat pumping made Pastas imitate it with evaporation | Rule |
| 20 Oct | Drought and recovery scored apart, the boundary set from observed levels | one test period | the single score hid the failure in the drought | Rule |
| 20 Oct | Drought orders never used as input | use them as a feature | groundwater orders are triggered by the wells we predict | Rule |
| 23 Oct | Dataset v4: drop values marked "Incorrecte"; wells closer than 2 km stay together in the left-out test | v3 | a wrong value is not a target; a twin 20 m away is not "left out" | Assil |
| 24 Oct | Mask weeks with a depth of exactly 0.00 m for 28 days or more | trust the "Correcte" label | a placeholder, not a measurement (CORNEILLA PD5, 413 days); scores shown both ways | Assil |
| 25 Oct | 11 yearly parcel maps | 2016 and 2023 only | land use must be dated to enter the model | Assil |
| 25 Nov | Weather from 1990; canal volumes split by river basin | from 2000; one total for the plain | a longer memory; the wells near the Têt feel the Têt canals | Assil (v5) |
| 28 Nov | Invented pumping years are flat during training | hide them from the training signal | hiding them made most tuning trials fail | Assil |
| 22 Dec | v5c becomes the official dataset | keep v5 | a missing report is not zero pumping | Assil |

### 3.3 Ontology and knowledge graph
| Date | Choice | Instead of | Why | Who |
|---|---|---|---|---|
| 5 Oct | SHACL rules, OntoAligner | SWRL, PROMPT / OntoMerge (named in the subject) | maintained tools; SHACL rules can test distances and also validate | Assil |
| 13 Oct | Several small linked ontologies, plus our module `lulcw:` | one merged file | the WHOW-KG pattern; each part stays reusable | Assil |
| 23 Oct | GWML2 classes through an existing OWL version | an "official" GWML2 ontology | there is none; we checked | Rule |
| 23 Oct | Scope set by 16 competency questions | model everything | keeps the ontology finite and testable | Assil |
| 24 Oct | Main runs use "confident" and "probable" pump links | confident only (27 % of the volume) | 72 % of the volume, with a measured precision | Assil |
| 23 Oct | Each influence is a node with its sign, distance, confidence and evidence | a simple link | every edge of the model can be traced and questioned | Assil |
| 13 Oct | The model's graph is exported from the knowledge graph | edges written in the model code | "the ontology structures the model" becomes literally true (details fixed on 26 Oct) | Assil |
| 6 Nov | A statement about a group is never evidence about one member | apply it to all | the wells with an imposable river sign fell from 7 to 3 | Rule |
| 10 Nov ↺ | Freeze the ontology at version 0.7 | keep refining it | the main model did not exist yet | Assil |
| 21 Nov | River sign imposed at 3 wells only, canal sign left free ↺ | impose all signs | only where the evidence supports it | Assil |
| 26 Nov | Core, plus Europe, France and Tunisia profiles | one French ontology | reuse around the Mediterranean, as the subject asks | Assil (v5) |
| 28 Nov | Rules and queries keep their French codes | make them country-neutral (recommended) | his choice, reason not recorded; the reuse numbers are reported as measured | Assil |
| 26 Nov | Satellite irrigation stays a heuristic | call it validated | it fails part of the census check | Rule |

### 3.4 Models
| Date | Choice | Instead of | Why | Who |
|---|---|---|---|---|
| 13 Oct | Pastas and Chronos-2 among the baselines | neural baselines only | one is the hydrologists' standard, the other the strongest forecaster | Rule |
| 20 Oct | Same tuning budget for every baseline (24 trials) | tune only our favourites | a fair contest | Rule |
| 23 Oct | Hybrid main model: the graph sets the parameters of physical responses, which add up | a black-box graph network | contributions are exact, signs can be guaranteed; the black box stays as a comparison | Assil |
| 23 Oct | Signs guaranteed by construction | PiShield | PiShield constrains outputs, not the direction of a response | Assil |
| 24 Oct | Arms C to F share one model; only the links change | different models | otherwise we would compare architectures, not knowledge | Assil |
| 24 Oct | Pastas reference: fitted on training levels only, start chosen by a fixed rule | the best-looking fit | decided before seeing its score | Assil |
| 21 Nov | Early stopping for accuracy, full training for explanations (v4) | one protocol | the twin showed each is better at one job | Assil |
| 25 Nov | Hybrid-GNN v2, a real graph network with a soil reservoir and slow memory | stop at v4 | v4's model was linear, and 6 wells had no rain link | Assil |
| 3 Dec | About 800 fits | about 3,070 | cost; the main contrasts are all kept | Assil |
| 17 Dec | The main model stays unchanged after we saw the river shortcut | switch to the repaired one | changing a model after seeing test results is cheating | Rule |

### 3.5 Statistics and honesty
| Date | Choice | Instead of | Why | Who |
|---|---|---|---|---|
| 23 Oct | Test on 14 spatial clusters, corrected for multiple tests | one vote per well | neighbouring wells are not independent | Assil |
| 23 Oct | Shortcuts tested on driver contributions, in a twin with known truth | accuracy on drought classes | drought classes are computed from the prediction, so they cannot reveal a wrong reason | Assil |
| 10–20 Nov | One main measure (log RMSE ratio), 10 seeds, a band for training noise | several scores | one question, one test | Assil |
| 20 Nov | An effect matters from 5 % less error | any significant difference | fixed before the results | Assil |
| 20 Nov | Add confinement (CQ14), and Chronos-2 to the paper | a minimal CQ14; Chronos-2 in the thesis only (both recommended) | his choice, reason not recorded | Assil |
| 24 Nov | Keep a shortcut test that missed its cases, labelled "uncalibrated" | drop it quietly | it shows stability, not innocence | Assil |
| 25 Nov | v5's drought results are "exploratory" | call them confirmed | v5 was designed after reading v4's test scores | Rule |
| 7 Dec | Case studies listed before any is computed | choose good-looking ones | no cherry-picking | Rule |
| 22 Dec | Download the weeks after 22 November only when the final model is frozen | check now | the only data nobody has seen; they can be used once | Assil |

### 3.6 Way of working
- **Rules first, scores second.** Each analysis plan is dated and tagged before the runs. Later changes are written as
  amendments, with their reason (`docs/analysis_plan.md` §14, `docs/analysis_plan_v3.md` §9).
- **Reviews.** Nine outside reviews by AI systems (six by Codex, then Fable, Astra and Gemini), plus our own critical reviews
  of 20 October, 23 October and 22 December. Each claim was checked in the code or the data before we acted on it.
- **Gates.** A phase starts only when the previous checklist passes.
- **Who did what.** Assil directs the project, takes the decisions and does everything that needs a person (accounts, manual
  downloads, contacts). Code, runs and notes were produced with AI assistants: Claude throughout, with GPT (Codex) and
  Gemini workers between 18 November and 18 December, whose work Claude reviewed. **Check the university's rule on declaring AI
  assistance before submitting the rapport.**

---

## 4. Choices we took back

| First | Then | What changed our mind |
|---|---|---|
| "Water flows downward" as a constraint (subject) | signs of responses only | true in 50.5 % of the weekly comparisons |
| "Every model reaches NSE 0.25 in the drought" (13 Oct) | negative in the drought itself | the score mixed drought and recovery |
| "Machine learning beats Pastas significantly" | large effects, not significant | clustered test |
| "Graph models lose least on left-out wells" (v3) | withdrawn | twin wells split between training and test |
| "Fitting all wells together helps" (10 Nov) | early stopping helps | runs trained to the end (16 Nov) |
| Ontology frozen at 0.7 | confinement (0.8), then the v5 work up to 0.13 | Assil's choice at Gate 3, then the v5 plan |
| Canal sign free (Gate 3) | imposed on the 2 wells with a documented return | the free sign split 50/50 at C2-1, which blocked its explanation |
| Invented pumping hidden from training | flat within each year | the failed tuning of 28 November |
| Nitrates dropped | back, small and descriptive | the check against the subject (22 Dec) |
| Manouba with local data | free global data only (26 Nov); now blocked until the aquifer's outline arrives | no open well data |
| Check on unseen weeks after the dashboard | after the final freeze | land use will change the model once more |
| v5 as dataset of record | v5c | the audit of 22 December |
| AGROVOC gold set as the main alignment experiment (Oct) | dropped (29 Dec); EuroCrops is the scored one | Assil: it needed his own hand labels, and EuroCrops already answers the question |
| "No source on artificial recharge" (29 Dec, morning) | two documented tests | the water plan was already on our disk and nobody had searched it for this |
| "The data do not carry the pumping information" (18 Dec) | softened (24 Dec): true for the 2023 rises, not in general | on corrected data the pumping response is 8.5 and 6.6 times larger at two of the six wells with a false cut; the 2023 credit does not move |

---

## 5. What went wrong, and what we learned

| When | What happened | Lesson kept |
|---|---|---|
| Aug | First downloads lost | everything is a script with a log |
| 20 Oct | PC crash; the free Camber GPU allowance ran out; no Kaggle GPU from Tunisia | every run can resume, one file per run |
| 24 Oct | Colab stopped before the runs were finished | results are copied out as they appear |
| 26 Oct – 27 Nov | Graph validation took 26, then 82 minutes | the order of patterns in a query matters; back to about 2, then 11 minutes |
| 24 Nov | Half of the v4 results lost with an idle machine | keep the machine alive until the last download |
| 28 Nov | First v5 tuning: 67 of 96 trials with a negative score, some with enormous errors | a "clever" gradient trick had no stable solution; test such ideas on paper before a long run |
| 3 Dec | A finished twin lost (about 18 paid units) because nobody downloaded it | a watcher that depends on no open session |
| 7–8 Dec | No TPU available, then a connection failure during the night | cheaper machines and automatic retries; only 2 fits had to be redone |
| 22 Dec | Three data faults missed by every review | reviews read our reports; an audit must read the **raw** records |

---

## 6. Negative results to report

They are results, and the title depends on them.

| Test | Result | Where |
|---|---|---|
| Crop-thirst index as an input | no detectable improvement | `docs/notes/step12d_land_use.md` |
| Facts from the graph (B against A) | v4: no effect; v5: about 10 % worse, undecided | `docs/results_arms_v4.md`, `docs/results_arms_v5.md` |
| The graph's links (D against C) | no detectable difference in both rounds; worse on left-out wells in v5 | same |
| D against rewired and random graphs | v4: better than random; v5: no longer | same |
| Black box with the knowledge graph | v4: no effect; v5: about 11 % worse in the drought, undecided | `docs/results_blackbox_v4.md`, `docs/results_arms_v5.md` |
| Hybrid as a forecaster | below Chronos-2 at 4 and 12 weeks | `docs/results_forecast_v5.md` |
| Text extraction from articles | precision 0.069 | `docs/notes/step16_v5.md` |
| Satellite irrigation rule | heuristic only | `docs/irrigation_s2.md` |
| Attributing the 2023 Pliocene rises to less pumping | not found; on hold until the refit | `docs/r5_river_shortcut_v5.md` |

---

## 7. How the numbers moved

**Datasets**

| Version | Built | What changed |
|---|---|---|
| v1 | 13 Oct | 47 wells of the plain, training from 2012 |
| v2 | 13 Oct | 65 wells of the département, training from 2005 |
| v3 | 20 Oct | real 2024 pumping, written filling rules, rivers |
| v4 | 23 Oct | values marked wrong dropped, fair left-out groups |
| v5 | 26 Nov | weather from 1990, levels to 22 Nov 2026, canals by basin, satellite irrigation share |
| v5c | 22 Dec | missing pumping reports filled, one broken well record cut, one impossible value removed |

**Drought NSE, median of the 33 core wells.** A column can be compared from top to bottom. Between columns the data and the
settings both change, so the trend is descriptive. The v1 and v2 values were computed on 20 October, when the drought was
first scored apart.

| Model | v1 | v2 | v3 | v4 | v5 |
|---|---:|---:|---:|---:|---:|
| A normal year (climatology) | −1.11 | −1.49 | −1.49 | −1.49 | −1.49 |
| Pastas (reference; its definition changed in v4) | −0.69 | −0.52 | −0.73 | −0.75 | −0.35 |
| LightGBM | −0.47 | −0.20 | −0.12 | −0.08 | 0.04 |
| LSTM (tuned from v2) | −0.20 | −0.28 | 0.01 | 0.12 | 0.22 |
| Graph network on distances (tuned from v3) | −0.16 | −0.14 | −0.09 | 0.06 | 0.09 |
| Taccari-style graph network | – | – | −0.11 | −0.05 | 0.02 |
| Hybrid A / B (no graph) | – | – | – | −0.09 / −0.20 | −0.67 / −1.09 |
| Hybrid C / D | – | – | – | −0.19 / 0.01 | 0.16 / 0.12 |
| Black box C / D (another network in v5) | – | – | – | 0.04 / −0.01 | 0.22 / 0.06 |

**Ontology and graph**

| Version | Date | Added |
|---|---|---|
| 0.1 | 24 Oct | aquifers, wells, pumps, water uses; graph of 205,650 facts |
| 0.2–0.3 | 25 Oct | rules, influences, land use and crops |
| 0.4–0.5 | 27 Oct | rain over the outcrops, recharge |
| 0.6–0.7 | 6–16 Nov | rivers, canals, cited statements, alignment ledger |
| 0.8 | 22 Nov | confinement and pressure |
| 0.9–0.10 | 25–26 Nov | recharge through the layer above; 7 modules and 3 profiles |
| 0.11–0.13 | 26–28 Nov | satellite irrigation, explanations, scenarios, restrictions, comparable wells; 789,020 facts and 288,075 derived |

**Computers:** laptop (data, graph, scoring), Camber GPU (October), Colab T4 (October–November), Kaggle CPU (since 24
October), paid Colab units (21 November – 18 December), a desktop for a few days (from 14 December), and Kaggle CPU only since 22
December.

---

## 8. Where we depart from the subject

| The subject says | We did | Reason to give |
|---|---|---|
| PROMPT, OntoMerge, SWRL | OntoAligner, SHACL | newer, maintained, and able to test distances |
| "Water infiltrates downward" as a constraint | signs of responses | our wells contradict the rule |
| Crops pump the aquifer | drinking water and canals | the declared volumes of this plain |
| Pan-Mediterranean | one French plain, plus a reuse study for Tunisia | open data; the core of the ontology is country-neutral |
| Predict future risks | simulation, with Chronos-2 for the forecasts | measured: it forecasts better |
| Drought, pollution, conflicts | drought in full; nitrates described on 27 December (map, aquifers, official rule); conflicts small, still to do | time; phase 3 of the final plan |
| Functional water-use maps | not done yet | phase 3 of the final plan |
| Land use drives the model | tested as an input (no gain); since 27 December it sets the evaporation and the sealed share inside the recharge | accuracy does not change; kept for the explanations and the scenarios |

---

## 9. From the journal to the rapport

A proposed outline; the university's template comes first if there is one.

| Chapter | Content | Main sources |
|---|---|---|
| 1. Introduction | context, question, contributions | `CLAUDE.md` §1, parts 1 and 8 here |
| 2. État de l'art | knowledge-guided models, ontologies for water, explanation | `docs/literature/` |
| 3. Zone d'étude et données | the plain, sources, cleaning, faults found | notes `step04` to `step08`, `docs/data_audit_2026-12-22.md`, `data/README.md` |
| 4. Méta-ontologie et graphe de connaissances | questions, reuse, rules, alignments, satellite, text extraction | `docs/notes/step12_ontology.md`, `docs/ontology_design.md`, `docs/competency_questions.md` |
| 5. Modèles | baselines, hybrid, black box, signs | `docs/analysis_plan_v3.md` §3–6, `docs/notes/step13_ladder.md` |
| 6. Protocole expérimental | arms, periods, statistics, twin, rules fixed first | both analysis plans, part 3.5 here |
| 7. Résultats | both rounds, twin, signs, forecasts | `docs/results_arms_v4.md`, `docs/results_arms_v5.md`, `docs/results_twin_v5.md`, `docs/rq2_signs_v5.md` |
| 8. Explications et tableau de bord | case studies, benchmark, shortcut, scenarios | `docs/xai_benchmark_v5.md`, `docs/case_studies_v5/`, `docs/r5_river_shortcut_v5.md` |
| 9. Discussion | what knowledge buys, limits, transfer | parts 4, 5, 6 and 8 here, `docs/ontology_reuse_tn.md` |
| 10. Conclusion et perspectives | answer to the question, next steps | part 1 here, updated at the end |

Figures already made by scripts are in `reports/figures/` and `paper/figures/`. The plain-words guide
`docs/explainer/index.html` helps for the defence.

---

## 10. Keeping this journal alive

At the end of every working session, add a short entry below: what was done, what was found, which choices were made and why,
with the commit. If a choice changes, add it to part 4. If a result is final, update part 1. The full list of commits comes
from `git log --reverse --date=short --format='%ad %h %s'`.

### Entries after 22 December 2026
**24 December: the corrected data are read, and the builder now checks itself.** The refit on v5c confirms the four main
conclusions. The false zero of 2014 had hidden most of the pumping response at two wells (PD5 × 8.5, PONT × 6.6), so the claim "the
data do not carry the pumping information" is softened: it holds for the 2023 rises, not in general (`5d79600`). Every dataset
build now ends with three automatic checks, one per fault of the audit (`e9fc05b`). Choice for Phase 2, fixed before any fit:
land cover enters the soil bucket through published evaporation coefficients and the sealed share of towns, with no new free
parameter, a shuffled control, and a keep-or-drop rule of 2 % on validation weeks (`560fbee`). One fixed map instead of yearly
maps, because the yearly ones start in 2015 and would put a false break there. The baselines are being refitted on v5c.
Assil decided that the older side experiments (other pumping reconstructions, rewired graphs, other pump-link rules) stay on v5,
labelled as such: the main conclusions hold on both datasets, and the final models will be refitted once, after the land-cover
decision.

**26 December: Gate 1 passed, and land cover is inside the graph.** LightGBM, Pastas and the LSTM refitted on v5c tell the same story as on v5
(`dd13213`). Two traps were avoided: Pastas falls from −0.35 to −0.78 only because each well keeps the best of ten starting points and v5's mix was
lucky (the median start is −0.89 on both), and the LSTM's new "significant" win over Pastas holds against 5 of the 10 starts only, so it is not
reported as a finding. For Phase 2, the graph now states what covers each outcrop where the rain enters (ontology 0.14.0, `8b6a7ae`): 6,157 pieces of
crop parcels and CORINE polygons, a rule that turns them into shares, and shapes that check them. The model can use it, ignore it, or get another
outcrop's cover as a control (`21d61d8`); without the option it is identical to before, to the last bit. Choices: the script that keeps or drops land
cover was written before any fit; the graph was rebuilt first in a scratch copy, which caught a wrong number type before the real graph was touched;
validation now runs in parallel (15 minutes down to 5 and a half), because Phase 3 will rebuild the graph several times.

**27 December: land cover is kept inside the recharge, with no gain in accuracy.** The rule written beforehand decided on the validation weeks:
the error changes by +0.2 % in the usual test and −0.2 % on left-out wells, far inside the 2 % limit (`3ca6aa8`). A model given another well's
land cover does just as well, so we may not say that the model uses each well's own land cover; it stays as a mechanism for explanations and
scenarios. Two traps noted. The median score on left-out wells falls from 0.24 to 0.17 with land cover, but only because three or four wells
sit in the middle of the ranking: the typical well does not change (+0.005) and 19 of 33 improve. And importing the runs prints drought
medians, so they were on screen a minute before the decision; the rule left nothing to choose. For the comparison model C, whose links know
no outcrop, land cover comes from its weather cell. Four of those cells are three-quarters sea and serve 8 of the 33 core wells; counting the
sea would have weakened C and flattered our graph, so only the land part counts, a choice written before the fits (block `p5_I`). The test on
weeks nobody has seen now accepts the final model and refuses to run until the model is tagged as frozen (`e35f3f2`).

**27 December, later: nitrates, the subject's "pollution" risk, in a small description.** Done while the last fits ran, because it uses other data and
feeds no model. The rules (the official French definition of a point in poor state, the land-cover groups, the checks) were committed before any
concentration was read (`e18badd`). Of 229 points of the plain in 2020–2025, 210 are under 25 mg/L and 5 are in poor state. One of the five is a
120 m deep Pliocene borehole at Pia, near or above the limit since 1993 and already studied by BRGM: the deep aquifer is not fully protected. The
question "which crop?" stays open, and the report says so: registered parcels cover only 13 % of the land around the shallow wells, and BRGM traced the Pia
nitrate mostly to wastewater, not to fields.

**27 December, evening: the last fits are read, and nothing changes.** The distance-graph model and the model without sign rules were refitted with land cover,
so that every comparison has the same inputs. The three conclusions hold: in the drought our graph and the distance graph are equally accurate at wells the
model knows (+0.010, interval −0.143 to +0.147), and the sign rules cost nothing (+0.003). On wells hidden from the training the distance graph is ahead by about
6 %; its interval excludes zero, but the test over the 14 groups of neighbouring wells does not confirm it (p 0.22), so it is reported as undecided, with the
direction stated. Without sign rules, one pumping response in five still has the wrong sign. These were the last fits of the plan.

**27 December, night: the model is frozen and tested once on unseen weeks; Gate 2 passed.** The whole test suite passed first (126 modules, one excluded by design), after a
first attempt with three lanes had filled the laptop's memory. Then the tag, the download, the window written down and committed (four weeks, 32 of the 33 core
wells), and only then the score. The result is honest and modest: the final model does as well as the v4 and v5 models, not better, and the distance graph is at
least as good, with a lean in its favour that also appears on left-out wells. The gap sits at the deep Pliocene wells; we saw that after the fact, so it is a
lead and not a finding. With four weeks and about 80 % of the values not validated, the test could only have caught a large failure. It found none in the
replay, and a second check with more weeks is planned before the paper is submitted. The accuracy claim of the paper stays: no gain from the graph.

**29 December: first maps of Phase 3.** The subject asks for functional zones. Two are mapped: where rain gets into each aquifer best, and where more groundwater is pumped
than the rain puts back. The rules were committed first (`d22116c`). Twelve of 71 communes pump more than their own rain recharge, mostly for drinking water. Two errors were caught by
checking the first map: lagoons shown as recharge zones (removed), and a soil that lets through twice as much water as Météo-France's (kept, because it only makes the list
of communes safer, and said in the report). Choice: pumping is mapped by commune because most declared wells are placed at the centre of their commune. The third zone, farm
drainage, stays empty: no public map was found.

**29 December, continued: crops, farms, and a first real warning.** *Less thirsty crops (step 8):* what counts is where the water comes from. A field watered from a well leaves 3,800 to 6,700 m³ per hectare in its aquifer when it turns to
rain-fed vines; a field watered by a canal leaves little or nothing, because its losses were feeding the ground. So the answer to "where?" is a short list of communes, not "everywhere". This step also gave the graph its first outside test, and the graph
failed part of it: its links from farm wells to the deep aquifer miss most of the pumping that the official register shows. Those links were already marked "possible" and kept out of the main policy; now we know why that mattered.
*Farms and restrictions (step 11):* groundwater has been restricted every year since 2016. Small farms and irrigated land are not in the same communes, and replacing fruit trees by vines costs about 8,700 € of output per hectare.
*The warning sheet (step 9):* the choice was to forecast the real future, not the past. The forecast to mid-March 2027 was committed alone before anything was written about it. The rule then picked a well where our model is wrong today. We could have changed the
rule; we kept the well and wrote "the model does not know" on its sheet, and added a second well where it does. The spring check was coded and tested before the outcome.
*The zones inside the graph (second half of step 7):* ontology 0.15.0. The choice was how to define a zone. A rule alone would have been enough for the map; we wrote the definition as an axiom as well ("a place whose assessment has this role"), because the subject
asks for an ontology that classifies, and we checked with a reasoner that both give the same places. Drainage stays an empty class with its reason, and a shape refuses anyone who would fill it without a map. The subject's own dashboard question ("les zones où
une transition vers des cultures moins exigeantes en eau aurait l'impact le plus fort sur la recharge de la nappe X") is now one query, with a table and a map in the dashboard.
*Gate 3 checklist* (`docs/gate3_checklist.md`): going through the subject sentence by sentence showed a hole we had not seen. Its first example, the olive grove that becomes an intensive greenhouse, was never treated. The data exist (the IGN maps 1,554 greenhouses in the
box of the plain). Assil decides whether we do it in a small version or write it as a limit.
*What we took back:* the first count of low wells (19 of 32) included a well not measured since June 2025; the right count is 18 of 31.

**29 December, evening: Gate 3 decided, and the subject's own example answered.** Assil took the three open decisions in one round. (1) The olive grove that becomes a greenhouse, drip irrigation and artificial recharge: all three, small. (2) Push and
merge: the forecast to mid-March is public since 15:33 UTC. (3) The AGROVOC gold set: dropped. While preparing the question, a search in our own documents showed that the checklist was wrong: the official water plan describes two tests of
artificial recharge, and names greenhouses as a source of nitrates.
*The greenhouse* (rule `e087702`, computation `9812c1e`). Choice: one hectare, with ranges, instead of a scenario for the whole plain, because nobody measured a greenhouse of the Roussillon; the figures come from official orders, two experiments at
Almería and the trade press, each with its page and a quote that a test finds again. Two answers were not expected. The roof is not the problem: with canal water and the rain of the roof let into the ground, the aquifer gains. The problem is the
well, and above all the fertiliser: 172 to 614 kg of nitrogen a year instead of 47 at most. And the change itself is not happening here: olive land grows, and no olive parcel has held a greenhouse since 2020.
*In the ontology* (0.16.0, `2e65b19`). The subject wants "Serre intensive" to be a node with three properties, one of them "TrèsElevée". Choice: the values are derived by a rule from the figures, and the class states them as axioms; a shape refuses a disagreement. The rule
says "very high" for a soilless greenhouse and only "high" for one with crops in the soil. We kept what the rule says.
*What we tested and do not claim:* near the measured points, nitrate does not follow the greenhouses at the distance chosen beforehand (1 km). It does at 3 km. Both are in the report.
*Three mistakes found the same evening, and what they teach.* (1) Our soil lets 126 mm a year through under olives where Météo-France's lets 73. We knew this bias from the zone maps, so the report now gives both: 12 to 43 hectares of olives to dilute the nitrate, or 21 to 75. No verdict
changes. (2) Three of the seven new questions passed on the made-up case and failed on the real graph. The made-up case carried the ontology with it, the released graph does not, and the queries asked for names that only the ontology holds. The facts were right. The queries were corrected and
the made-up case made as strict as the release. A made-up case must never hold more than the real one. (3) The redirect file prepared for the ontology's public address covered 15 of its 34 addresses: it was written in November and nobody had looked since. A script now writes it from the
catalog, and a test compares the two.
*Phase 4 begun.* `scripts/clean_copy_tests.sh` runs every test on a clean copy of a commit, and `scripts/regenerate_reports.py` makes every final report again and compares it with the committed one. The repository has a README, and the plan of the paper is up to date with the final results
(`docs/paper_v5_plan.md`); three of its points wait for Assil.
*Gate 3 closed.* The graph with ontology 0.16.0 has no violation, the links of the frozen model did not move (78 tables, largest difference 4e-16), and the 6,135 query calls of the tests all answer in under a second.
*Two figures tell the paper's story.* On 70 synthetic aquifers where the truth is known, the knowledge graph simulates the level about 3 % better than the distance graph, and in 21 cases of 30 only; it recovers the effect of pumping 31 % better, in 30 of 30. On the real aquifer no
comparison shows a gain in accuracy. Choice: the same scale on both figures (error divided by the error of the other model), so that they can be read side by side, and a different mark for what was specified before the runs, what was designed after, and the weeks after the freeze.
*A gap found while planning the paper.* The case studies and the explanation benchmark explain the model of the second round, not the final one. Repeating them as their rule asks needs the final model fitted with two other ways of spreading the pumping. "No more models" was a rule Assil
approved, so the choice is his (`docs/paper_v5_plan.md` §5 point 3).
*A trap closed before it could hurt.* While checking what those two fits would read, we saw that the third way of spreading the pumping (a fixed crop calendar) was stored under the name "v5" and would have been used for the corrected data too. The missing reports of 2014, which the
correction of 22 December had put back (41 Mm³, canals included), would have disappeared again without a word. No saved run had used it. The table is now named after its dataset folder, a missing table stops the program, and two tests watch it, one of them for the bundle that goes to Kaggle.
*The offline page is readable.* Its tables showed 266.6666666666667 days and 785097.5946693851 m². They now show 267 and 785,098; the exact value is in the tooltip.
*The full run, stopped.* All 23 final reports came out identical when they were made again. The run of every test on a clean copy found one fault (five functions wrote full paths when the data folders are links; corrected in `0df92d8`), then the system stopped it for lack of memory: two heavy
tests at the same time do not fit beside a browser and a game launcher. 11 of 137 modules had run. So the version is not tagged yet. Assil then asked to stop, write everything down and push.
