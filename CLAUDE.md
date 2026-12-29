# CLAUDE.md — SAVE Water / LULC-Water PFE

Read this file at the start of every session. It is the project brief, the
rules, and the current task.

---

## 1. The project in one paragraph

Master's PFE (projet de fin d'études) by Assil Bouzaine, Master in Data Science
and Information Retrieval, ISAMM (Université de la Manouba), within the SAVE
Water project (PRIMA). The subject (`Documents/sujet.docx`) asks for a
**LULC-Water ontology**, built by aligning existing ontologies, that
**structures, constrains and explains** a deep-learning model of water risk
in the Mediterranean. Our instance of it:
- simulate weekly groundwater levels in the Roussillon multilayer aquifer
- with a model whose graph and sign constraints come from the LULC-Water
  knowledge graph
- test whether the model uses that knowledge or takes shortcuts
- explain its predictions in ontology terms

Scope is a **Master's, not a PhD**: one aquifer system (Roussillon plain) and
one target (weekly groundwater level, plus its SGI drought class), built end to
end. Every objective of the subject is covered, some in a small, measured
version (§1b). Since 2026-12-22 (Assil,
`docs/final_plan.md`) nitrates and farms are in, small and descriptive. Future work: the full dashboard,
Spain. One qualitative transfer demo to the Manouba Living Lab at the end, if
its data arrive by February.

### 1a. End goal: a peer-reviewed paper as well as the thesis

- **Working title (decided 2026-10-23):** *Right for the right reasons?
  Ontology-derived graphs and constraints for groundwater-level simulation in
  a Mediterranean multilayer aquifer.* "Simulation", because Chronos-2 is the
  forecasting reference; the phrase is from Ross et al. 2017 (arXiv:1703.03717).
- **Umbrella question (decided 2026-10-23, after the second review):** *When
  does explicit hydrogeological knowledge improve groundwater simulation and
  explanation reliability under uncertain pumping information?* RQ1–4 answer
  it; the title is unchanged. The ontology is credited with traceability,
  consistency and reuse; accuracy gains are credited to the knowledge it
  carries (an equivalence test shows that plain tables with the same rules give
  the same edges).
- **Research questions:**

  | RQ | Question | Experiment that answers it |
  |---|---|---|
  | RQ1 | Does knowledge from the KG improve simulation, as **information** (features) and as **structure** (graph)? | Arms A–F (`docs/analysis_plan.md` §10), described below the table; scored on the drought and recovery phases, leave-wells-out, and 25/50 % of the training data |
  | RQ2 | Do ontology-derived sign constraints improve plausibility and out-of-distribution skill? | None / soft (sign penalties) / hard (monotone by construction); violation rate; counterfactual sign accuracy within the observed year-to-year range |
  | RQ3 | Does the model use the knowledge, or take shortcuts? | Concepts = driver contributions. Recovery error on a semi-synthetic twin, including mechanisms the model cannot fit; disagreement across seeds; rewiring (arm E), its power calibrated on the twin. SGI accuracy is reported, not used as the shortcut test. |
  | RQ4 | Can explanations be stated in ontology terms *and* be faithful? | Driver-group contributions → SPARQL chains → templates; fidelity+/−; entity-existence and sign-consistency tests; documented events (summer 2024 Pliocene rise) |

  The RQ1 arms:
  - **A:** baseline inputs, no graph
  - **B:** knowledge-graph features, no graph
  - **C:** knowledge-graph features + the Taccari distance graph
  - **D:** knowledge-graph features + the knowledge-graph graph (the main model)
  - **E:** D with its edges rewired, degrees preserved
  - **F:** random and complete graphs

  C–F share one backbone, the hybrid: only the edges change (decided 2026-10-24;
  controls and the full experiment contract in `docs/analysis_plan.md` §10).

- **Venue (decided 2026-10-23; final check at Gate 4):**
  - first choice: *Environmental Modelling & Software*, a hybrid journal, so
    the paper can be published without an open-access fee
  - second: *JGR: Machine Learning and Computation* (fully open access, with a
    fee)
  - HESS if the hybrid model is strong
  - fallback: *Earth Science Informatics* or *Computers & Geosciences*
- **Authorship:** Assil first author, supervisors as co-authors. Acknowledge
  SAVE Water / PRIMA with the grant number (to obtain before submission).
- **Target:** submitted by the end of April 2027, assuming a June 2027 defence.
  **The real defence date is still unknown.**
- **Plan:** `docs/roadmap.md` (phases, tools, risks; revised 2026-10-23).
- **Literature:** `docs/literature/reading_list.md` (verdicts, verified IDs).
- **Project review of 2026-10-23:** `docs/review_2026-10-23.md` (why the plan
  changed).

### 1b. How each objective of the subject is covered

| Subject (`Documents/sujet.docx`) | Covered by | Status on 2026-12-29 (✅ done · 🔄 in progress · ⬜ not started); every sentence of the subject: `docs/gate3_checklist.md` |
|---|---|---|
| LULC-Water meta-ontology in OWL | A network of reused ontologies plus our bridging module `lulcw:` (the WHOW-KG pattern), presented as the meta-ontology | ✅ `lulcw:` 0.16.0 (2026-12-29): 746 terms in seven modules and three country profiles, 21 competency questions, SHACL-AF rules and shapes, functional zones and the intensive greenhouse defined by axioms; the quality gates pass |
| SO1: fuse and align existing ontologies (SWEET, INSPIRE, AgroPortal) | Reuse and alignment axioms (§3); the RPG → AGROVOC alignment experiment (gold set + OntoAligner, P/R/F1) | 🔄 alignments to SWEET, INSPIRE, GWML2, HyFO, HY_Features, SAREF, ENVO and GEMET done, in a ledger with entailment tests; matchers measured on EuroCrops (best strict F1 0.39, `docs/alignment_hcat_v5.md`); the ontology's farm terms aligned to AGROVOC by hand (2026-12-29). ❌ The RPG → AGROVOC experiment was dropped by Assil on 2026-12-29: its answers stay unscored and unused |
| SO2: semantic enrichment of remote sensing (rules) | One derived concept, `lulcw:ProbablyIrrigatedParcel`: Sentinel-2 summer NDVI + soil wetness, by a SHACL-AF rule (CQ15); checked against independent irrigation evidence, otherwise labelled a heuristic; one ablation row tests whether it adds information | ✅ as a heuristic (CQ15, `docs/irrigation_s2.md`): it does not match the census in every crop group |
| SO3: the ontology structures and constrains the model | Graph exported from the KG (SPARQL → HeteroData); response-sign constraints from the causal axioms | ✅ graph exported from the KG, signs as a penalty and by construction (`docs/rq2_signs_v5.md`); no gain in accuracy shown (`docs/results_final_arms_v5c.md`) |
| SO4: explanations along the causal chain | Contributions → SPARQL chains → templates, with faithfulness tests | ✅ `docs/case_studies_v5/`, `docs/warning_sheet/` (a real forecast to mid-March 2027, one sheet with a cause, one that says the model does not know) |
| SO5: dashboard "semantic intelligence" queries | The competency-question queries plus one map page; one scenario query (CQ16) | ✅ dashboard and offline page; the CQ16 card answers the subject's own question ("les zones où une transition vers des cultures moins exigeantes en eau…") with a table and a map |
| Phase 1 of the subject: text extraction from articles | Small, measured version: 10–20 papers, local LLM, manual check, precision (thesis) | ✅ small and weak: precision 0.069, F1 0.113 (`docs/notes/step16_v5.md`) |
| The subject's first question: olive grove → intensive greenhouse (recharge, nitrates, small farmers) | One hectare, with ranges and sources; the class `IntensiveGreenhouse` with the three properties the subject names; CQ19 | ✅ small, 2026-12-29: `docs/results_greenhouse.md` |
| Risks: drought / pollution / use conflicts | Drought (head + SGI); use conflict as a framing, CQ12 and competing uses by commune (CQ17); nitrates in a small, descriptive version (Assil, 2026-12-22) | ✅ drought (level, SGI class, 12-week forecast); nitrates described, not predicted (`docs/results_nitrates.md`); competing uses in 8 communes (`docs/results_farms_and_uses.md`) |

---

## 2. Study sites

| Role | Site | Notes |
|---|---|---|
| Primary | **Plaine du Roussillon**, Pyrénées-Orientales (dept 66), France | The method-development site: open data on every layer, 35-year records. Not a SAVE Water Living Lab. |
| Transfer demo (decided 2026-10-23) | The **Manouba phreatic aquifer** (Tunisia, MSE-UMA sensors); fallback Charf El Akab (Morocco) | Qualitative, and only if its data arrive by end of February; otherwise a "transfer recipe" chapter. See `docs/savewater_consortium_notes.md`. |
| Future work | Campo de Cartagena / Segura, Spain | Not in this thesis |

---

## 3. Design decisions

Adopted on 2026-10-13. **Revised on 2026-10-23**, after the critical review
(`docs/feedback.md`) and the project review (`docs/review_2026-10-23.md`);
Assil approved the revision the same day. Do not change them without asking
Assil. On 2026-10-23 the supervisor left the open choices to Assil ("do what is best
for the project"). The decisions and their reasons are in
`docs/supervisor_questions.md` §1.

**Knowledge side**
- **Architecture:** a network of small ontologies linked by alignment
  axioms, not one merged file. This is the WHOW-KG pattern (*Scientific
  Data* 2025, doi:10.1038/s41597-025-04537-4); the thesis presents it as the
  LULC-Water meta-ontology.
- **Reuse.** Each vocabulary was checked at its source on 2026-10-23; the
  term table is in `docs/ontology_design.md`.
  - **Groundwater:**
    - GWML2 has **no official OWL** (only UML + GML/XML; Brodaric et al.
      2018, doi:10.1007/s10040-018-1747-9). Use the GWML2 classes as
      rendered in OWL in SAWGraph's water ontology (`gwml2:` =
      `http://gwml2.org/def/gwml2#`: GW_Well, GW_MonitoringSite,
      GW_AquiferUnit, GW_Aquifer, GW_AquiferSystem; licence to confirm).
    - HyFO: `hyfo:tapsAquifer`.
  - **SWEET** (ESIP, CC0) is an alignment target and is named in the subject:
    - `realmHydro`: Aquifer, ConfinedAquifer, UnconfinedAquifer, Aquitard
    - `matrWater`: Groundwater
  - **Observations, time, provenance, code lists, geometry:** SOSA/SSN,
    OWL-Time, PROV-O, SKOS, GeoSPARQL 1.1.
  - **Rivers:** HY_Features.
  - **Land use and crops:** INSPIRE HILUCS (SKOS) and AGROVOC.
  - **WHOW-KG** is the architecture pattern only: it has no water-abstraction
    module.
- **The bridging module `lulcw:`** holds only what the reused vocabularies
  lack:
  - `lulcw:monitors` and `lulcw:pumpsFrom` (sub-properties of
    `hyfo:tapsAquifer`)
  - `lulcw:overlies`: ours; GWML2 has no such relation
  - the water uses (a SKOS scheme of the BNPE uses)
  - the driver groups (e.g. "summer demand")
  - the causal knowledge, at two levels:
    - class-level mechanism specifications, such as a non-increasing head
      response to increased abstraction from a connected unit under stated
      conditions; qualified model constraints, not proof of observed causality
    - instance-level **`lulcw:Influence`** nodes, following the W3C n-ary
      relation pattern. Each carries its source, target, sign, distance,
      confidence and evidence, and is derived by SHACL-AF SPARQL rules
      (OWL property chains cannot test a distance).
- **Modelling rules** (review §4.2):
  - Aquifer types come from a written mapping rule, not from BD LISA
    `natureeh`:
    - alluvium → alluvial aquifer; assess local confinement separately (CQ14)
    - Pliocene multilayer → aquifer system
    - karst → aquifer
    - impermeable units → confining bed
  - **Depth = investigation depth** (`profondeur_investigation`), not the
    screen depth. No fixed depth classes. "Similar depth" edges use a
    |Δ depth| threshold chosen on the training period.
  - Every derived link carries `prov:wasDerivedFrom` and `lulcw:confidence`.
    **Main runs use confident + probable links** (decided by Assil on
    2026-10-24: 72 % of the plain's declared groundwater volume, against 27 %
    for confident only); sensitivity runs use confident links only, and all
    links (`docs/notes/step12b_review_fixes.md`). Confidence levels are measured,
    not assumed: pump → unit rules get "probable" only for the uses their
    precision was measured on (`src/kg/pump_attribution.py`). The 72 % is at
    unit-group resolution: at exact-unit resolution it is 61.8 %, and
    irrigation gets 0 % at both (`docs/pump_coverage.md`). Pumping outside the
    policy enters every arm as an explicit "unattributed" input, never as zero.
  - Incomplete evidence stays incomplete: a piezometer or pump may have an
    "unknown" or several candidate units; SHACL does not force exactly one.
  - Annual and dated facts are SOSA observations with `sosa:phenomenonTime`
    (OWL-Time). Weekly series stay in parquet.
  - IRIs and metadata:
    - a persistent namespace: w3id.org/lulcw if the redirect is accepted,
      else GitHub Pages
    - `owl:versionIRI` and dcterms metadata
    - licence CC BY 4.0
    - French and English labels, and a `skos:definition` for every term
- **Scope:** driven by the competency questions
  (`docs/competency_questions.md`; 16, Assil reviewing). Time-box: Phase 3 =
  6 weeks, of which the KG build ≤ 4 weeks.
  - **CQ review, 2026-10-24:** all 16 now specify inputs, outputs, evidence,
    uncertainty and acceptance cases (`docs/notes/step12c_competency_review.md`).
    Use the revised contracts and `docs/ontology_design.md` for implementation:
    spatially qualified stacks; separate cover/confinement; resolution-aware pump
    evidence; dated irrigation assessments; annual accounting without duplicating
    alternative assignments. These refine the approved architecture and scope.
- **Alignment (subject SO1).**
  - Manual gold sets:
    - **RPG crop codes → AGROVOC**: the main experiment
    - BD LISA unit types → GWML2 / SWEET
    - BNPE uses → our scheme / Sandre
  - **Changed on 2026-12-29 (Assil): the RPG → AGROVOC experiment is dropped.** The scored experiment is EuroCrops (HCAT); AGROVOC serves by hand for the
    ontology's own farm terms (`ontology/alignments/lulcw-agrovoc.ttl`).
  - Then OntoAligner (fuzzy, retrieval and LLM matchers) scored with P/R/F1.
    The LLMs run locally on Colab, never through a paid API.
  - Reported in a thesis chapter, and in the paper as a supporting result if
    space allows.
- **Rules and validation:** SHACL shapes and SHACL-AF rules (pySHACL in
  advanced mode: TripleRule, SPARQLRule). No SWRL: SPARQL rules can test
  distances, and SHACL covers both validation and rules.
- **Satellite data (subject SO2):**
  - `lulcw:ProbablyIrrigatedParcel` = Sentinel-2 summer NDVI per RPG parcel
    (Earth Engine) + SAFRAN soil wetness, by a SHACL-AF rule. Agreement with
    RPG crops does not validate irrigation (crop ≠ irrigation status): check it
    against independent evidence (candidates: Agreste census irrigated areas,
    ASA/canal perimeters, BNPE irrigation points), else label it a heuristic.
  - AlphaEarth embeddings (arXiv:2507.22291) and TESSERA (arXiv:2506.20380):
    not planned unless a research question needs them (decided 2026-10-23).
    No Sentinel classifier, no Prithvi.
- **Quality gates** (in `tests/`, run on every ontology change):
  - reasoner consistency (ROBOT with HermiT or ELK)
  - OOPS! pitfall scan
  - SHACL conformance
  - every CQ test
  - the alignment P/R/F1
- **The graph the model sees is generated from the knowledge graph** by SPARQL →
  PyG `HeteroData`. Never hand-code edges in model code. A test checks that
  pandas rules on the same tables give the same edge list (the equivalence
  test, `docs/analysis_plan.md` §10).

**Data and target**
- **Time step: weekly.** Keep daily data in `interim/`.
- **Dataset v5c is the dataset of record** (decided by Assil on 2026-12-22): v5 (v4 with longer weather and the 2026-11-25
  snapshots) with the three faults of the data audit corrected (`docs/data_audit_2026-12-22.md`). Code reads it with
  `PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c PFE_RESULTS=results/v5c`. v4 and v5 stay frozen with their
  results; never mix datasets in one comparison. Every build ends with the automatic checks of `src/dataset/checks.py`.
- **Dataset v4** (decided 2026-10-23; the dataset of record until v5): v3 (65 wells,
  33 core, training from 2005, BNPE with its documented imputation rules)
  without the values qualified "Incorrecte", with grouped leave-wells-out
  folds and per-window statistics for the less-data regimes. Built
  (`data/processed/dataset_v4`); the baselines are re-run on it with the
  settings tuned on v3. Set `PFE_DATASET` explicitly in every command: the code default
  (`src/config.py`) is still v2.
- **Suspect placeholders are masked when scoring** (decided 2026-10-24): from
  v4, the weeks of a run of ≥ 28 days with a depth of exactly 0.00 m leave every
  scored variant (`src/dataset/placeholders.py` →
  `<dataset>/placeholder_weeks.parquet`). One case: CORNEILLA PD5, Dec 2022 –
  Jan 2024, 60 weeks, qualified "Correcte". The v4 report also shows the
  primary endpoints without the mask (`all_unmasked`); a note to the producer
  is in `docs/supervisor_questions.md` §6.
- **Splits** (`docs/analysis_plan.md`):
  - train ≤ 2019, validation 2020-01 → 2022-04
  - test May 2022 → latest, scored as **drought** (May 2022 → Nov 2025) and
    **recovery** (Dec 2025 →)
  - plus 5-fold **leave-wells-out** (from v4, wells < 2 km apart share a
    fold; held-out wells keep their training-period head statistics, so this
    is transfer to monitored wells, never to ungauged ones), 25/50 % training
    data (statistics from that window only), and a refit on train + validation
- **Primary endpoint:** drought-phase median NSE and skill against
  climatology; KGE'' (datum-free). Effect sizes first, with a cluster-bootstrap
  interval; p-values from a **cluster sign-flip test** over the 14 spatial
  clusters, Holm-adjusted (decided 2026-10-23; the per-well Wilcoxon is shown
  for comparison only). Recovery-phase results are provisional: only 7 wells
  have ≥ 26 fully validated weeks there.
- **Forecast task = hindcast** with reconstructed forcings (annual pumping
  totals and their weekly spread use information after the issue week).
- **Target:** groundwater level (m NGF) per well, plus its **SGI** drought
  class (Bloomfield & Marchant 2013, doi:10.5194/hess-17-4769-2013).
- **Training wells:** all usable dept-66 stations with a masked loss; report
  on the 33 core wells (primary) and the 26 plain wells (secondary), always
  per aquifer group. The 6 karst stations are kept (decided 2026-10-23): the
  karst lies under the Pliocene in the BD LISA stack.
- **Land use:** the RPG, plus the satellite rule above.
- **Never a model input:**
  - **restriction orders.** Groundwater-zone orders are triggered by the very
    piezometers we predict. Surface-water orders are used only to classify
    the restricted years for the imputation.
  - anything computed on the test period
- **Pumping identifiability.** Within a year, pumping is spread with the
  climatic deficit (r = 0.92–0.97). So:
  - effects of pumping are claimed only from between-year and between-well
    variation
  - attributions group "summer demand" (`docs/analysis_plan.md` §8)
  - the main contrasts are repeated under 3 pumping reconstructions (current;
    flat drinking water; irrigation from a fixed crop calendar, independent
    of the year's weather); a conclusion must hold under all three (decided
    2026-10-23)

**Model and constraints**
- **Baselines** (done on v3; no more are added):
  - seasonal naive and climatology
  - **Pastas** (doi:10.1111/gwat.12925), plus WellModel
  - LightGBM (tuned, without the well's own climatology)
  - LSTM and EA-LSTM
  - **Chronos-2** (arXiv:2510.15821): zero-shot, cross-learning and
    fine-tuned. It is the forecasting reference.
  - the distance-graph ST-GNN (GRU, 3-NN graph)
  - the Taccari-graph ST-GNN (doi:10.1038/s41598-024-75385-2)
  - Equal tuning budget: 24 Optuna trials, then re-selection over 3 seeds.
    Budgets and model sizes are reported (`docs/tuning_budget_v3.md`).
  - **Hydrology reference from v4** (decided 2026-10-24, before its results):
    Pastas seasonal + canal built from the **training heads only**
    (`--train-obs`), the start of each well chosen by the frozen
    training-RMSE rule (`src/analysis/pastas_stability.py` writes
    `pastas_seasonal_canal_trainobs_beststart`), whatever its test score. The
    full-series fits stay as historical rows.
- **Main model (decided 2026-10-23): the hybrid** (`docs/feedback.md` §5.5).
  - The KG feeds a heterogeneous GNN.
  - The GNN outputs the parameters of **sign-constrained response
    functions**, one per `lulcw:Influence` type.
  - The responses are summed (a differentiable, Pastas-like superposition),
    plus a small bounded residual network.
  - Comparison: the black-box heterogeneous ST-GNN (HGT/RGCN + temporal
    convolutions or a GRU) on the same graph.
- **Constraints = response signs from the ontology:**
  - abstraction lowers the head
  - effective rain raises it
  - canal return flow raises the alluvium head
  - river recharge, only where documented
- **Applying them:**
  - *soft:* gradient or counterfactual sign penalties (Ross et al. 2017)
  - *hard:* **monotone by construction**: sign-constrained gains, e.g.
    −softplus(·) for a decreasing influence. LightGBM `monotone_constraints`
    serve as a cheap check. The sign must hold on the whole path: the gain
    depends on static/KG features, never on the driver it constrains, and the
    residual network does not see the constrained drivers; a finite-difference
    test checks it (`docs/analysis_plan.md` §10).
  - PiShield is dropped: it constrains outputs, not response signs.
- **No head-ordering rule.** In the Step 6b pair check, the shallow head is
  above the deep one in only 50.5 % of pair-weeks.

**Validity and explanations**
- **Reasoning shortcuts** (Marconato et al., arXiv:2305.19951). The concepts
  are the **driver contributions**. Four tests:
  1. A **semi-synthetic twin**:
     - inputs: the real forcings, wells, pumps and KG
     - synthetic heads from known response functions plus AR noise
     - two variants: pumping timing tied to the deficit, or independent of it
     - harder variants (decided 2026-10-23): a response shape the model does
       not have, a driver the model does not see, wrong KG links
     - concept accuracy = the error of the recovered contributions
  2. Disagreement of the contributions across seeds (the BEARS idea).
  3. **Semantic ablation:** rewire the KG edges with degrees preserved and
     shuffle the attributes (cf. Heudorfer et al. 2024,
     doi:10.5194/hess-28-525-2024). Its power is calibrated on the twin.
  4. Counterfactual sign accuracy within the observed year-to-year range;
     the Pastas gains are a comparator, not causal ground truth.

  Ontology consistency, faithfulness and causal correctness are three
  separate properties, each with its own evidence.

  SGI accuracy is reported, but it is not the shortcut test.
- **Explanations:**
  1. contributions per driver group: exact with the hybrid; for the black
     box, Integrated Gradients and GNNExplainer aggregated by node type and
     relation
  2. SPARQL on the KG for the chain of entities
  3. **templated text**, in French and English
  4. faithfulness (fidelity+/−; Azzolin et al., arXiv:2406.15156)
  5. tests: every named entity exists and is connected to the well, and the
     stated sign matches the polarity

  An LLM may polish fluency only and never invents content.
- **Case studies:**
  - the summer 2024 local Pliocene rise after reduced abstraction (BRGM
    bulletin, 16 Sept 2024)
  - the 2023 drop
  - an alluvium well (canal)

**Research framing (decided 2026-10-23):**
- **(A) the use conflict on the Pliocene** (drinking water against agriculture)
  is the main story: 20 of the 33 core wells, the CQ2 evidence, the 2024 BRGM
  event. **Refined 2026-10-24 (Assil):** no irrigation volume passes the main
  pump policy, so the model's claims are about **drinking-water pressure** on
  the Pliocene within the agricultural context; farm-pumping effects come only
  from the all-links sensitivity, labelled provisional.
- **(B) canal-return recharge** is a secondary case study for the alluvium. It
  keeps the land-use side of the subject visible.

Both are `lulcw:` causal knowledge.

---

## 4. Environment

**Current machine (since October 2026): Arch Linux**
- 4 cores, 11 GB RAM, no NVIDIA GPU; shell zsh
- The battery holds 12 % of its design charge: keep it plugged in during long
  runs.
- Venv: `.venv`, Python 3.12, created with
  `uv venv --python 3.12 .venv`. Install with
  `uv pip install --python .venv/bin/python -r requirements.txt`.
- Run scripts as `.venv/bin/python -m src.<pkg>.<module>`. Set
  `PYTHONIOENCODING=utf-8`.
- Cold-start check passed on 2026-10-13: Steps 4–6a re-ran from the cache
  with identical numbers.
- Use `pathlib` for every path. Pin dependencies in `requirements.txt`.
  Install the ontology tools when they are first used, then pin them:
  `rdflib`, `pyoxigraph`, `pyshacl`, `ontoaligner`; ROBOT (Java) for the
  reasoner and report.
- Use `py7zr` for `.7z` and `pyogrio` for geodata
  (`pyogrio.list_layers()` to inspect a GeoPackage or FileGDB).

**Compute plan** (`docs/roadmap.md` §5; how-to in `docs/gpu_howto.md`)
- **Since 2026-12-22 (Assil): Kaggle CPU only.** No Colab units are left. The Colab and Camber lines below are history.
- **Laptop CPU:** the data work, the knowledge graph, scoring and reports.
  **No model training on the laptop** (Assil, 2026-10-24): CPU fits (LightGBM,
  Pastas) go to Kaggle, GPU fits to Colab. The graph is tiny: about 65–250
  nodes × about 1,100 weeks.
- **Kaggle, CPU only** (since 2026-10-24): without phone verification there
  is no GPU and **no internet**, but kernels run in the background (4 CPUs,
  32 GB, Python 3.13, 12 h). The pinned packages come as offline wheels from
  the private dataset `pfe-wheels-cp313`; `scripts/kaggle_cpu.py`
  (`docs/gpu_howto.md`, "Kaggle CPU").
- **GPU:**
  - **Google Colab, free T4** (main GPU since 2026-10-23).
    `scripts/colab_run.py` saves results to Drive every 5 min. Assil clicks
    the Drive permission at each session.
  - **Camber** XSMALL L4: a monthly allowance that renews on the 13th; used
    up until 2026-11-13. **Always STOP the node.**
  - **No Kaggle GPU:** its phone-verification SMS does not reach Tunisian
    numbers (Kaggle CPU works, see above).
  - Lightning AI and Modal are untested backups.
- **The GPU goes to:**
  - tuning sweeps
  - the Phase 4 runs (arms, constraints, twin)
  - local open LLMs (alignment, text extraction)
- **Google Earth Engine:** Sentinel-2 NDVI per parcel, and the optional
  AlphaEarth features. It needs Assil's Earth Engine account; the login is
  his.
- Every sweep is resumable: one result file per run, skipped if it exists.
  Checkpoints go to persistent storage (Drive, the Camber Stash).

**API lessons (still valid)**
- **Hub'Eau prélèvements:** `size=5000` got the connection reset, and then
  hubeau.eaufrance.fr refused the machine for about 10 minutes. Use
  `size=2000`. `niveaux_nappes` accepts 5000.
- **IGN Géoplateforme:** the `/resource/RPG` listing is paginated (35 pages)
  and returns 429 if requests come too fast; pause 1 s per page. Crop
  code → group tables:
  `https://data.geopf.fr/annexes/ressources/documentation/`.
- **Chrome extension:** uploads at most 10 MB per file, so split bigger files.
  It cannot reach file inputs inside Colab cell outputs. Never type long text
  into a notebook cell.
- **Shared modules:**
  - `src/config.py`: paths, CRS, window
  - `src/web.py`: retrying `requests` session
  - `src/ingest/hubeau_piezo.fetch_all()`: follows Hub'Eau `next` links

**Old Windows laptop (legacy, only if work moves back there)**
- Windows Smart App Control blocks brand-new wheels. Hence the pins: pandas
  2.2.3, pyarrow 18.1.0, numpy 2.2.6, pyogrio 0.10.0.
- Never `pip install --upgrade` blindly there, and don't suggest turning
  Smart App Control off.

**Project journal (Assil, 2026-12-22).** `docs/journal.md` tells the whole project since the first commit, with every
choice and its reason, for the rapport. Add a short entry to its §10 at the end of every session.

**Learning notes.** Assil wants one note per step in
`docs/notes/stepNN_<topic>.md` (what was done / why / what to consider), plus
the progress table and glossary in `docs/notes/README.md`. Write it before
reporting a step as done.

---

## 5. Repository layout

```
src/ingest/      one script per source, runnable as python -m src.ingest.<name>
src/analysis/    profiling, joins, figures, reports
src/dataset/     model-ready dataset builder (weekly tensors, masks, splits)
src/kg/          KG instantiation, SHACL runs, SPARQL → HeteroData export
src/models/      baselines and the knowledge-guided model
src/explain/     attributions, faithfulness, templates
scripts/         CPU/GPU sweep runners (run_cpu.sh, run_gpu.sh, colab_run.py, colab_pull.py)
configs/         one YAML per experiment (to add before Phase 4; runs already store config.json)
ontology/        lulcw module (.ttl), alignments/, shapes/ (SHACL), rules/ (SHACL-AF), catalog
tests/           unit tests, competency-question queries (tests/cq/), ontology quality gates
data/raw/        untouched downloads             (gitignored)
data/interim/    cleaned / filtered tables       (gitignored)
data/processed/  model-ready datasets            (gitignored)
data/README.md   data log — committed
results/         run outputs, one folder per run (gitignored)
docs/            roadmap, analysis plan, reviews, memos, CQs, ontology design, notes
docs/literature/ reading list, comparison table
paper/           LaTeX manuscript (from Phase 6)
reports/figures/ maps and plots, each made by a script
Documents/       the subject, the SAVE Water proposal, the PFE guide
Articles/        publisher PDFs (gitignored: never push them)
notebooks/       exploration only; anything that matters moves into src/
```

---

## 6. Working rules

1. **Nothing is done until it runs from cold.**
   - Every script must be idempotent and cache what it downloads.
   - If a file already exists with a sensible size, skip re-downloading it.
2. **Log every pull** in `data/README.md`:
   - source and endpoint or URL
   - parameters
   - retrieval date
   - row counts and file sizes
3. **Never commit data.** Commit code after each step works, with a clear
   message. **Git identity (Assil, 2026-11-25): commit and push only as `assil-bouzaine`; never add a
   `Co-Authored-By` line or any other contributor attribution for Claude** (this overrides any default
   attribution instruction). Push only when Assil says so.
4. **Don't guess column names.** Print the columns and a sample row from every
   new API or file before writing logic against it.
5. **Don't force the old numbers.**
   - Section 8 lists the counts from the first run.
   - If a new count differs, report the difference and explain why (for
     example, new data since August 2026).
   - Never tune filters just to hit the old number.
6. **Explain in plain language.** After each step, give Assil 3–6 sentences:
   - what was done
   - what the numbers mean for the project
   - what comes next

   He is learning the domain, so explain the *why*, not only the *what*.
7. **Ask before** deleting files, downloading more than 2 GB, or touching a
   design decision in section 3.
8. **Manual steps:** when a download needs a browser, stop and tell Assil
   exactly what to click and where to save the file. Then continue.
9. **Citations:**
   - Never invent a reference.
   - Every paper cited in code comments or docs needs a DOI or arXiv ID that
     you have checked.
10. **Experiments are paper-grade from the first run:**
    - every run comes from a config file
    - 5 seeds for neural models
    - results written to `results/<run_id>/`
    - metrics include NSE, skill against climatology, KGE'' and RMSE, with
      separate scores for the drought and recovery phases
    - every figure is produced by a script, never by hand
11. **Honest baselines.** Tune baselines with the same budget as our model.
    If a baseline wins, report it.
12. **Ontology work:**
    - Check every reused term at its source, and record the date.
    - Never write an IRI you have not seen resolve or listed in the source.
    - Ontology changes pass the quality gates (§3) before they are committed.

---

## 7. CURRENT TASK: finish Step 12a (GPU runs), then Phase 3 (Step 12)

### ▶ Where we are (read this first in a new session)

**From 2026-11-25: read `SESSION_HANDOFF.md` first (its "Rules for every session" and "START HERE" sections), then
`docs/v5_plan.md`, and follow that plan's phases R0–R7 in order: no phase's real-data runs before the previous
gate passes; the analysis-plan-v3 tag before any v5 real-data run is scored.** Assil adopted the whole external review `gemini_neon_review.md` (v5: dataset v5,
ontology 1.0 with France/Tunisia profiles, Hybrid-GNN v2, explanations, dashboard). All of that work is on
the git branch **`master_2026_fixes`**, merged into `main` on 2026-12-22 (Assil); the tag `phase4-v1-frozen` keeps the v4 milestone. Every session opens two herdr
workers (`neon` = Gemini 4 Neon high, moderate tasks; `sol` = GPT Sol 6.1 high, easiest tasks; stop at 70 %
of a 5-hour window). Claude stops at ≈ 95 % of its own usage and updates `SESSION_HANDOFF.md`. Accounts and
compute: `.agents/RESOURCES.md` (private, gitignored). The entries below are the history before v5.
**Since 2026-12-22 (Assil): no workers, Claude does the work alone; compute is Kaggle CPU only, until Assil brings a
GPU.** This replaces the worker and Colab rules above and below. **The remaining work follows `docs/final_plan.md`**, approved
the same day: dataset v5c becomes the dataset of record, the post-freeze weeks are pulled only after the final model is frozen,
and nitrates and social vulnerability are back in scope in small, descriptive versions (this changes §1, §1b and §3).

**2026-11-24 (Tuesday), stopped ≈ 21:20 UTC at Assil's request ("that's enough for tonight commit and push"). START HERE.**
Everything is committed and pushed. No Colab session, no worker and no laptop job is running.
- **Phase 4 is complete and local:** all 378 fits (174 run folders) in `results/v4`; shard 1 was rerun on two
  runtimes after the first one was reclaimed unpulled (`docs/notes/step14_phase4.md`). The black box is done
  (pre-specified: no detectable effect of the graph's edges, +0.011 [−0.029, +0.055], p 0.81).
- **First look (informal):** D vs C, R1, reconstruction 1: +0.010 [−0.127, +0.112], p 0.875 (no detectable
  difference, as the twin predicted); the hybrid ties the black box on the same edges (+0.044, p 0.71). Step 14 note.
- **Assil's worry and the answer given** (chat): a null on accuracy is a finding; the contributions are explanations
  in ontology terms (built today), the twin's "right reasons" result (D recovers pumping better than C in 82 % of
  worlds under converged pooling), sign rules (RQ2, to read), traceability, the reusable ontology, the method.
  Still open in the report: leave-wells-out (R2), less data (R3), knowledge as facts (B vs A), RQ2 on real data.

**Next, in order:**
1. `PYTHONIOENCODING=utf-8 PFE_DATASET=v4 .venv/bin/python -m src.analysis.arms_report` (≈ 15–30 min on the laptop:
   scoring only) → `docs/results_arms_v4.md`; then brief Sol on T58 (`.agents/briefs/T58_phase4_figures.md`, ready).
2. Read: RQ1 (B vs A, D vs C) and RQ2 (soft/hard vs none) in R1 and the regimes (R2 transfer, R3 less data, refit),
   "holds under all reconstructions", the B3 controls, B5–B8; the seed disagreement (test 2, uncalibrated). Write the
   reading in `docs/notes/step14_phase4.md`, then tell Assil in plain words whether the direction is right.
3. Phase 5: the CQ10 module (ontology 0.9.0, draft in `docs/notes/cq10_draft/`; then the release rebuild, exports,
   controls, tests), the explanation runs (`p4_B2conv_D_r1..r3` with `src/explain/report.py`), the case studies and the
   fixed sample rule (step 15 note).
4. Update the explainer (`docs/explainer/`) with today's results.
- **Colab rules learned today** (memory `no-training-on-laptop`): one `colab` command at a time; pull each job as
  soon as it ends (the launcher keeps it alive until a final pull); `colab_pull_retry.sh ... --exclude
  'contrib_seed_*.parquet'` and `fetch_contribs.sh` for the runs whose contributions are needed.
- **Workers:** Neon ≈ 44 %, Sol ≈ 36 % of their 5-hour windows at the stop; both closed. Assil's rule: one Sol + Neon,
  stop at 60 %.
- **Decided by Assil today** (analysis plan §14 item 24; `docs/gate3_decisions.md`): test 2 stays, flagged
  uncalibrated; the CQ10 explanation module is approved. Priority: results and direction first, the paper later.
- **Assil (unchanged):** the professor's e-mail, the two data e-mails, the AGROVOC gold set, Earth Engine, the
  paywalled papers, the defence date.

**2026-11-22 (Sunday) ≈ 00:40, stopped at Assil's request after the running work finished. START HERE.**
Everything below is committed; the tag `analysis-plan-v2` exists **locally only (ask Assil before pushing it or
any commit)**. No Colab session, no worker and no laptop job is left running.

**Done in the evening session (2026-11-21 22:25 → 2026-11-22 00:40; step note `step13_ladder.md`, last section):**
- **Colab from the terminal.** Google's Colab CLI (`colab`, google-colab-cli 0.8.0, installed with `uv tool install
  google-colab-cli`; Assil did the one-time OAuth in a terminal tab, token in the keyring). `scripts/colab_cli.py`
  (T37) wraps it: `up NAME --runtime cpu|highmem|v5e1|l4|a100|t4 [--require-cpu-model M]`, `push-cpu NAME --steps
  ... [--env K=V] [--export-override POLICY=PATH]`, `push-gpu NAME --steps ...` (needs a fresh `gpu_bundle.zip`),
  `log`, `status`, `pull` (tar over ssh into the existing importers), `stop` (refuses before a final pull). Measured
  runtimes (Pro): high-mem CPU 8 vCPU (AMD EPYC 7B12) 0.26 units/h; **TPU v5e1 24 vCPU (AMD EPYC 7B13), torch
  2.14.1+cpu preinstalled, 47 GB, 3.09/h**; L4 12 vCPU 1.94/h (= the T4's price, faster); A100 6.73/h; H100 not
  entitled, G4 unavailable, v6e1 no machine. `colab exec` quits after 30 s without output (the runner prints a
  heartbeat and passes `--timeout 3600`); a session bills until `colab stop` (`colab sessions` lists them).
  Balance ≈ 192.7 units at the stop (used tonight ≈ 1.3).
- **Every v4 baseline exists:** Colab GPU session 3 pulled (`scripts/colab_pull.py --dir`, T36): Chronos-2 ×3, Taccari
  lwo/f25/f50; the Taccari refit re-run on an L4 through the CLI (T35 put the finals' epoch records in the GPU
  bundle; new GPU step `regimes:<model>:<regime>`). Forecast: fine-tuned Chronos-2 drought NSE 0.79 at 4 weeks
  (anomaly persistence 0.70), cross-learning 0.40 at 12 weeks. `docs/results_baselines_v4.md` regenerated.
- **Graph:** T29/T34 (Neon): canal eligibility by the source's method; release with Gate 3's constraint decisions
  (recharge and the river edges of 3 wells constrained, canals free). **CQ14 = ontology 0.8.0** (Claude; tests T40 by
  cxc): `HydrogeologicalSetting`, `PressureStateSummary`, `ConfinementAssessment`, rules orders 65-66, shapes,
  `tests/cq/cq14_*.rq`, `tests/test_cq14.py`; release of 2026-11-21 23:00 UTC, no violation; 65 settings (25
  outcropping, 29 covered, 11 unknown), confined in train 9 / f25 5 / f50 6 wells. Exports regenerated (edges
  identical to T34's except recharge weights at 1e-16).
- **Phase 4 tooling:** `scripts/p4_queue.py` (T38, Neon): the dry run's exact 378 fits + 51 assemblies as a
  dependency-aware queue (`--jobs auto`, `--shard I/K` balanced 189/189, heartbeat), step `p4_queue` in
  run_v4_cpu.sh, the script now in the CPU bundle. Bundle option `--export-override` (T42). Analysis plan item 23
  amended (Phase 4 on TPU v5e1, one CPU model for every arm, the queue).
- **Paper:** baseline + forecast tables (T39) and §6 "Baselines and the forecasting reference" (T43); §5.2
  real-data contrasts and §5.3 metrics and statistics (T44), written before any Phase 4 run. Explainer's contest
  chapter on final v4 numbers (T41).
- **Twin slice F done** (Colab high-mem through the CLI, frozen 12:41 export; `docs/results_twin_v4.md`, "Slice F"):
  the pilot had no wrong-reason world for arm D, so by the rule the 20 worlds used φ = 2.0 (regional drawdown =
  34 % of the noise-free head's variance, correlation 0.93 with local pumping). Score 6 (wrong reasons): D 2 of 20
  under early stopping and 0 of 20 under converged pooling; C 2 and 1; T 1 and 0. Shortcut test 2 detects 0 of D's
  2 cases (not estimable), false alarms 0-20 %. Reading for the step note and Assil: even a strong planted shortcut
  rarely produces wrong reasons; test 2 cannot be calibrated on so few positive cases. Not yet discussed.
- **Tests:** full suite at c9d83a1 57/59; the 2 stale expectations fixed (80b8942), all pass. Tag
  `analysis-plan-v2` at 80b8942.
- **Workers:** Assil's **Codex subscription ended at midnight** and he put Codex on hold ("wait for me until i tell
  u to give them more work"): no Codex worker unless he says so. Neon (Gemini 4 Neon, `agy`) remains; its 5-hour
  window was at 50 % at 00:10 (stop at 70 %). Fresh process per task (Assil).

**Next, in order:**
1. **Ask Assil** to push the commits and the tag (`git push && git push origin analysis-plan-v2`).
2. **Phase 4** (CPU, ≈ 45-60 min, ≈ 5-6 units): build nothing by hand; for two sessions
   `.venv/bin/python -m scripts.colab_cli up p4a --runtime v5e1 --require-cpu-model "AMD EPYC 7B13"` (same for
   `p4b`), then `push-cpu p4a --steps p4_queue --env P4_CONFIRMED=1 --env 'P4_PARALLEL=$(nproc)' --env P4_SHARD=1/2`
   (`p4b`: `P4_SHARD=2/2`), `--budget 6`. If Colab refuses a second v5e1 session, run one without `P4_SHARD`.
   Watch `log`/`status`; `pull` each when finished, then `stop`. Then `src/analysis/arms_report.py` (contrasts,
   same-arm bands, Holm families) and the reading in the step note.
3. **Black box** at the same time (Gate 3 point 21): `PFE_DATASET=v4 .venv/bin/python scripts/make_gpu_bundle.py`,
   `colab_cli up bb --runtime l4`, `push-gpu bb --steps taccari_D`, pull, stop.
4. **Slice F**: discuss the reading above with Assil (what it means for RQ3's success criterion, analysis plan §10:
   positive cases exist but are rare and test 2 misses D's); note: run `twin_report` without arguments (with a
   single run name it rewrites `docs/results_twin_v4.md` with that run only).
5. Paper §6.2-6.5 from Phase 4; explanations (Phase 5); BD LISA / BD TOPO / RPG citations once their pages verify.
**Assil (unchanged):** the professor's e-mail (`docs/supervisor_questions.md` §7: his edits, then French), the two
data e-mails, the AGROVOC gold set, Earth Engine, the paywalled papers; Gate 3 point 17 (public repository).

**2026-11-21 (Saturday), stopped ≈ 17:05 at Assil's request (superseded by the list above).**
- **Compute moved to Colab** (Assil: "use that instead of kaggle"): 200 compute units on his AI Pro
  Google account = Chrome account index 3 (`authuser=3`; Chrome's default Colab account is another
  one: switch through the avatar menu). Colab images now run Python 3.13; no background execution
  (Ultra only): keep the tab open, laptop plugged in. Files go through **rclone** (remote `gdrive`,
  that account's Drive; rclone's shared client id retires "during 2026": make our own if it stops).
  CPU steps: `.venv/bin/python -m scripts.colab_cpu push --steps "..." --env ...` (slim 55 MB bundle +
  launcher on Drive), then the printed two-line cell in a Colab CPU notebook; `log`, `status`, `pull`.
  GPU steps: `scripts/make_gpu_bundle.py`, `rclone copyto gpu_bundle.zip gdrive:pfe_colab/gpu_bundle.zip`,
  a launcher like `results/_colab_gpu/run_session3.sh`, a two-line cell (mount, `!bash <launcher>`).
  Uploads are uneven (two hung at 100 %): check the MD5 on Drive (`rclone md5sum`) before a session.
- **Colab GPU session 3** (notebook `pfe_v4_gpu_session3.ipynb`, T4, from 15:37 UTC): chronos2 ✅,
  then chronos2_xl, chronos2_ft, regimes:taccari (≈ 3.5-4 h; saved to Drive every 5 min, resumable by
  re-running cell 2 after mounting Drive). Check: `rclone cat gdrive:pfe_colab/results_gpu/run_colab.log
  | tail`. Pull: `rclone copy gdrive:pfe_colab/results_gpu <dir>`, zip it, `scripts/colab_pull.py <zip>
  --version v4` (task T32 would add `--drive`), then `PFE_DATASET=v4` `src.analysis.baseline_report` and
  `src.analysis.hydro_errors`. When leaving: Runtime > Disconnect and delete runtime (stops the units).
- **Workers** (memory `codex-worker-orchestration`): cxa and cxb (GPT-6.2-Sol high, share one Codex
  5-h window), neon (Gemini 4 Neon high, `agy --mode auto --sandbox`; `--dangerously-skip-permissions`
  is refused by the auto-mode classifier). All three **interrupted at the stop**. Briefs T25-T33 in
  `.agents/briefs/`. Codex 30 %, Gemini 27 % of their 5-h windows at the stop.
- **Done and committed today** (step note `step13_ladder.md`, last section; plan §14 **item 23** records
  every Gate 3 decision): kernel 13 read; Gate 3 points 5, 6, 7 decided; `--signs gate3` (river sign
  only where D's export marks it constrained, own slot `river_c`); Phase 4 defaults + guard, `p4_B2conv`,
  B7 (PE, soft canal), B8 (residual), 378 fits; tiny recharge cells dropped (T25); `--residual seasonal`
  (T28); Colab CPU path (T27, T27b); constraint decisions CSV; slice F (twin variant F, φ = 1.0, pilot
  rule to 2.0) and its report section (T30); explainer refreshed (T31); `src/kg/pressure.py` (CQ14's
  pressure summaries, = the dataset's artesian shares).
- **⚠ State of the graph at the stop:** Neon's T29 (canal eligibility by method + one release with the
  new constraint decisions) was interrupted **inside** `apply_rules`. `build_kg` had already rewritten
  `data/processed/kg/lulcw_kg_v4.ttl`, so `release.check()` now FAILS (stale release) and everything that
  reads the graph (exports, routing, tests) refuses to run until the release is rebuilt. T29's edits are
  **uncommitted and unreviewed** in the working tree: `ontology/rules/lulcw-rules.ttl`,
  `ontology/shapes/lulcw-shapes.ttl`, `tests/test_cq.py`, `tests/test_export.py`,
  `tests/test_inventory.py`, `tests/test_kg_rules.py`. Results so far unknown (no report).
- **Next, in order:**
  1. Review T29's diff (canal rule = method criterion; expect the same 2 eligible canal wells, C2-1 and
     10915X0395/PZ); then finish it: `PFE_DATASET=v4 .venv/bin/python -m src.kg.apply_rules` (≈ 10 min),
     `-m src.kg.inventory`, exports (3 policies), controls (3), `paper/tools/kg_tables.py`, the 12 graph
     tests of the T29 brief; expect recharge edges and the 3 eligible river wells constrained; commit.
  2. **CQ14** (Claude): drafts in `docs/notes/cq14_draft/` (README lists what is left), then one more
     release + exports + controls + tests. Ontology 0.8.0.
  3. `scripts/run_tests.py` (full), commit, `git tag analysis-plan-v2` (ask Assil before pushing).
  4. Phase 4 on Colab CPU: `scripts.colab_cpu push --steps "p4_B1 p4_B1c p4_B2 p4_B2conv p4_B3 p4_B4 p4_B5
     p4_B6 p4_B7 p4_B8" --env P4_CONFIRMED=1 --env 'P4_PARALLEL=$(nproc)'` (measure `nproc` and the unit
     cost of the runtime first; one runtime type for every arm); slice F (`twin_shortcut_pilot`, then
     `twin_shortcut`, with the 12:41 export of 2026-11-16 swapped in: CLAUDE.md 11-18 list, item 1); the
     black box on GPU (`taccari.py --edges D`; T33 would add a `run_gpu.sh` step).
  5. Re-brief T32 (colab_pull --drive) and T33 (GPU step) if still useful: interrupted before any edit.
- **Assil (unchanged):** the professor's e-mail (§7 of `docs/supervisor_questions.md`: his edits, then
  French), the two data e-mails, the AGROVOC gold set, Earth Engine, the paywalled papers. The empty
  "Untitled1.ipynb" in his other Google account's Drive can be deleted.

**2026-11-20, end of the evening: Gate 3 decided by Assil (18 of 21 points), everything pushed; tomorrow: kernel version 13, points 5-6, the professor's e-mail. START HERE.**
- **Gate 3 with Assil (2026-11-20 ≈ 19:10-19:30, asked 4 at a time, recommendation first):** answers
  in `docs/gate3_decisions.md`, last section ("Assil's decisions"). All as recommended except **point
  15: build CQ14 too** (cover, confinement and pressure state per well) and **point 16: Chronos-2 and
  the forecasting comparison in the paper too**. Still open: **5 and 6** (the twin's design and λ_s:
  after kernel version 13), **17** (public repository: the supervisor and SAVE Water).
- **Pushed** to GitHub on Assil's request (`155d70e..66bd71c`, 59 commits; no data or secrets): the
  repository is public, paper drafts included, before point 17's answer.
- **The professor's e-mail:** the plain-words content Assil read is in `docs/supervisor_questions.md`
  §7 (draft of 2026-11-20; it replaces §4's message of October, never sent). Next: Assil's edits,
  then the French version, sent with the Gate 3 sheet, paper section 3 and `docs/lu6_example.md`.
- **Workers stopped** at the end of the session (both idle, all tasks T17-T24 reviewed and committed);
  relaunch them as in memory `codex-worker-orchestration` (`--no-daemon`, the space Claude is in).

**Tomorrow, in order (2026-11-21):**
1. **Kaggle kernel version 13** (was still RUNNING at 19:30 CET on 2026-11-20; ≈ 8 h from 11:55 UTC):
   `python scripts/kaggle_cpu.py status`; when COMPLETE, `pull` (staged), then `PFE_DATASET=v4 python -m
   src.analysis.twin_report twin_map twin_slices twin_rq2`; read (f) RQ2 (hard/none/soft, per-well
   score 5), score 6 in slices O and S, and **test 2's rates** (analysis plan item 22: τ = 95 % of the
   grid, fixed before the pull); step note; explainer (incl. the decisions board).
2. **Gate 3 points 5 and 6 with Assil** (same way: AskUserQuestion, recommendation first), then the
   professor's e-mail in French (§7) once he has edited the content.
3. **Before the tag, implement the decisions** (each with its test; workers for the mechanical parts):
   (a) point 12: drop recharge edges with an outcrop share < 0.001 in `src/kg/export.py` (12 local
   edges / 12 wells, 195 unit-wide), regenerate the exports and the control graphs (they refuse a
   changed export), `tests/test_export.py`'s oracle the same; (b) point 15: **CQ14** (ontology module,
   rules, shapes, `tests/cq/cq14_*.rq` + oracle; the ontology was feature-frozen at 0.7.x, this is
   Assil's exception); (c) point 1: the `_conv` run names for the explanation blocks in
   `configs/phase4_contrasts.json` and the `P4_*` settings; (d) point 20: the fixed seasonal
   residual as a with/without row; (e) point 16: Chronos-2 in the paper: Colab session 2 results
   from Drive (Assil's login) and `chronos2_ft` (Colab GPU); (f) the analysis plan amendment that
   records every Gate 3 decision; then `scripts/run_tests.py` (full), the tag, the Phase 4 push
   (`kaggle_cpu.py push --steps ... --env P4_CONFIRMED=1 ...`) and the black box on Colab
   (`taccari.py --edges D`, point 21).
4. Paper: cite BD LISA, BD TOPO and the RPG once their pages are verified; sections 5.2-5.3 from the
   Gate 3 decisions; 6.1 gets the slices and RQ2.
**Assil's list (given 2026-11-20, in order):** Gate 3 ✅ (except 5, 6, 17); push ✅; the professor's
e-mail; Colab session 2 from Drive; the two data e-mails (§5 monthly drinking water + BRGM's monthly
Pliocene pumping 1998-2007, §6 CORNEILLA PD5); the AGROVOC gold set; Earth Engine registration; the
paywalled papers (Schorpp 2023, Shapoori 2015, Brodaric 2018, Bazzi 2019, Lanini HAL, Chu 2026,
Jeong 2026, Feng 2022).

**2026-11-20 evening (second session of the day): black box on D's edges, paper sections, kernel version 13 still running.**
- **Workers relaunched** by Claude (terminal t8, herdr space `~`, not tmux): `cxa` = t9 (GPT-6.2-Sol
  high), `cxb` = t10 (GPT-6.1-Sol max), both `codex --no-daemon` (hc manual: else Codex's commands
  run outside hc). Briefs T17–T20 in `.agents/briefs/`.
- **Committed:** `3ee0822` T17 (cxa) `src/models/taccari.py --edges D`: the Taccari ST-GNN on arm
  D's edges (363 nodes; Gate 3 point 21; the Colab command is in the commit message and the module
  docstring; refuses run folders not made with `--edges D`); `90b023c` T18 (cxb)
  `paper/tools/kg_tables.py` → `paper/tables/kg_*.tex`; `1d7191f` paper **section 3 (the knowledge
  graph) drafted** + 7 references by DOI (refs.bib 111) + `paper/refs_standards.bib` (W3C/OGC
  documents and software without a DOI, URLs opened 2026-11-20); bibliography on in `main.tex`.
- **Also committed by 19:05:** T19-T24 (figures: study area, the twin's map, periods, one Influence
  record; tables: data; macros: twin numbers) and **paper sections 1, 2, 3, 4, 5.1, 6.1 drafted**
  (every number from `paper/tables/*_numbers.tex` or a named note; 12 references added, refs.bib 114
  + `refs_standards.bib`). Step note `step13_ladder.md`, last section. **Test 2's flag threshold
  fixed before version 13 is pulled** (analysis plan item 22; the twin report computes it). Quick
  test suite: 43 of 43 pass. Both workers idle (Codex window 41 % left at 19:00).
- **Still to cite (no verified page yet):** BD LISA (503 on 2026-11-20), BD TOPO, the RPG.
- **Kaggle kernel version 13** (twin slices + RQ2): still RUNNING at 18:06 CET; expected ≈ 21:00
  CET. Then item 2 of the list below (pull, twin report, reading of RQ2 and score 6).

**2026-11-20: external review (astra) checked and fixed; the twin's grid complete and read; kernel version 13 running.**
- **Working mode (Assil, 2026-11-20):** Claude runs inside the **herdr app** (not tmux; `TMUX` empty).
  The two Codex workers are herdr terminals started by Claude with `hc run --bg --name cxa|cxb ...
  --label herdr.space=<Master_2026 space id>` (tabs of the Master_2026 space; `hc send`, `hc read`,
  `hc ls`): cxa = GPT-6.2-Sol high (moderate tasks), cxb = GPT-6.1-Sol max (simplest). Briefs
  `.agents/briefs/` (`RULES.md`, T09–T13 today), reports `results/_agents/reports/Tnn.md`. Details:
  memory `codex-worker-orchestration`.
- **The review** (`astra_review.md`, 17 points, all held): fixed and committed today (`b57b837`,
  `394da63`, `3bad792`, `f2cd482`, `5ab58f1`), except point 8 (kernel lags: T13, cxb, running).
  Table in the step note `step13_ladder.md` (last section); analysis plan item 19 amendment of
  2026-11-20 and **item 21**; §7b "River gaps, as applied".
- **Twin:** version 12 pulled (grid 240/240, slices 146/160). Report regenerated
  (`docs/results_twin_v4.md`, interim). Reading: D/C ≈ 0 everywhere (even the oracle gains only
  2–9 %); no cell pays; under converged pooling D recovers pumping better than C in 82 % of worlds
  (all 12 cells), under early stopping in 25 %; rule (e) picks early stopping; score 6: 0 of 240
  worlds with wrong reasons. Gate 3 points 1 and 5 updated (`docs/gate3_decisions.md`).
- **Kaggle kernel version 13** pushed 2026-11-20 ≈ 11:55 UTC, steps `twin_slices` (14 missing slice
  worlds, then `twin_rq2` with hard + none + soft on arms D, T; ≈ 8 h), with the 12:41 export (the
  13:54 export restored after the bundle was built). Wheel dataset refreshed (33 wheels) and
  dry-run on Python 3.13.

**Next, in order (2026-11-20):**
1. ✅ Session of 2026-11-20 ended with every worker task reviewed and committed (T09–T16; 17
   commits since `0171297`, **local, not pushed**): T08 Phase 4 steps `p4_B1`…`p4_B7` (locked until
   `P4_CONFIRMED=1`; `P4_DRYRUN=1` prints all 366 fits + 51 fold assemblies; B7 enabled; the main
   recharge stress is `P4_RECHARGE`, default `linear`), T13 implemented kernel lags, T14 B7's
   `--recharge-relation recharge_unitwide` and `--recharge drainc`, T15 `kaggle_cpu.py push --env
   KEY=VALUE` (how `P4_CONFIRMED` and the `P4_*` settings reach the kernel), T16
   `scripts/run_tests.py` (**42 of 42 test modules pass**, 23 min; `--quick` skips test_cq,
   test_kg_rules, test_routing, test_twin). Both workers idle (no open task).
   **Phase 4 launch after Gate 3 and the tag:** `python scripts/kaggle_cpu.py push --steps "p4_B1 p4_B2
   ..." --env P4_CONFIRMED=1 --env P4_FIXED=... --env P4_RECHARGE=...` (settings from the Gate 3
   decisions; a second protocol needs its own run names: Gate 3 point 1). Run `scripts/run_tests.py`
   at the commit to be tagged.
2. **The twin's last session:** `python scripts/kaggle_cpu.py status`; when COMPLETE, `pull` (now
   staged: validates, merges into `results/_kaggle_cpu/state`, exits 1 on a failed step), then
   `PFE_DATASET=v4 python -m src.analysis.twin_report twin_map twin_slices twin_rq2`; read (f) RQ2
   (hard/none/soft, per-well score 5) and score 6 in slices O and S; Gate 3 points 5 and 6 get their
   evidence; refresh the explainer. If worlds are missing, push `--steps "twin_slices"` again with the
   12:41 export swapped in (procedure below, 11-18 list item 1); the identity check stops a wrong export.
3. **Gate 3** with Assil, then the supervisor (`docs/gate3_decisions.md`; point 1 now proposes early
   stopping for accuracy contrasts and converged pooling for explanation claims). After it: tag the
   plan, set the `P4_*` settings, push the Phase 4 blocks.
4. B7's two options (a flag for arm D's unit-wide recharge relation; DRAINC as a recharge input),
   then the black box on D's edges (Colab), explanations (Phase 5), the paper's text.
**Assil (unchanged):** the three e-mails (`docs/supervisor_questions.md` §4–6, add the monthly Pliocene
pumping 1998–2007), the Earth Engine registration, the Drive download of Colab session 2, the
paywalled papers, the AGROVOC gold set, the review of the 7 SHOULD/COULD CQs, the Gate 3 sheet.

**2026-11-18: Claude leads two Codex workers; controls E/F, rungs 3 and 5, reconstructions, contrast report, paper skeleton.**
- **Working mode (Assil, 2026-11-18):** tmux session `main`, windows `cxA` (GPT-6.2-Sol high: simple
  tasks) and `cxB` (GPT-6.1-Sol max: simplest). Briefs `.agents/briefs/` (`RULES.md` + `Tnn_*.md`;
  gitignored), reports `results/_agents/reports/Tnn.md` (Codex cannot write `.agents/`). Claude
  designs, reviews, re-runs the tests and commits; commits from a worker's code say so. Repeated by
  Assil on 2026-11-18 for every session: keep using the two workers (6.1-Sol max: simplest tasks;
  6.2-Sol high: moderate simple tasks); compute for any run = Kaggle CPU, Colab CPU, and about 5 hours
  of free GPU (Colab); ping Assil (PushNotification) whenever he is needed. At the start of a session,
  check both Codex windows; give a worker `/new` if its context is above ~60 % (briefs are
  self-contained).
- **Twin grid, Kaggle kernel version 12** (pushed 2026-11-18 ≈ 10:35 UTC, steps `twin_grid twin_slices`):
  version 11 stopped at its budget with 206 of 240 grid worlds (pulled; `results/v4/twin_map`). Version
  12 carries the same export as version 11 (release 12:41 UTC of 11-16). When COMPLETE: `pull`, push
  the same steps again until every world exists (`twin_rq2` comes last), then
  `python -m src.analysis.twin_report twin_map twin_slices twin_rq2` and the reading (item 19 point 10).
- **Done today** (step note `step13_ladder.md`, last section; analysis plan §14 **item 20**): control
  graphs E_degree / E_distance / F_random / F_complete (`src/kg/controls.py`, 5 draws, bound to the
  export; `--arm E_degree:0` etc.); rung 3 (`response.py --statics A|B`, `--static-control
  nametags|shuffled`); rung 5's aggregation (`src/models/message.py`); citation audit
  (`src/analysis/citation_audit.py`; 12 identifiers verified on Crossref and added to the reading list).
- **Also done (afternoon):** fact table `src/models/statics.py` (sets A/B; altitude -999 = unknown);
  per-regime depth threshold `src/models/depth_threshold.py` (every v4 regime keeps all 47 pairs: only
  "none" reaches 10 qualifying pairs); `--message` (rung 5) with per-regime links
  (`message.regime_links`; controls rewired from D's kept links); `--arm baseline` (the panel's rules
  as edges, arms A/B); `docs/phase4_runs.md` (366 runs / 3,660 starts, 1–3 Kaggle sessions); Gate 3
  sheet points 18–21; `paper/` skeleton + `refs.bib` (104 entries, fetched online); the twin map's
  reading rules (a)–(f) as code (`twin_report.reading`, tested on hand-made tables only).
- **Workers' tasks T03–T07 all reviewed, re-tested and committed** (who did what and each review:
  step note `step13_ladder.md`, last section): T06 `--pumping-reconstruction 1|2|3` for every routed
  arm (default bit-identical; annual totals conserved); T07 `src/analysis/arms_report.py` +
  `configs/phase4_contrasts.json` (all 366 fits declared; the classification rule proposed for Gate 3
  point 3). Exports of the pump-link sensitivities built (`export_v4_confident-only`,
  `export_v4_all-links`). Both Codex windows are idle; no worker task is open. Commits of the day are
  **local, not pushed** (push when Assil says so).

**Next, in order (2026-11-18 evening; supersedes the list of 11-16):**
1. **The twin.** Kaggle kernel version 12 runs until ≈ 21:35 UTC (11 h budget). `python
   scripts/kaggle_cpu.py status`; when COMPLETE, `pull` (it copies `twin_map`, `twin_slices`,
   `twin_rq2` worlds). If worlds are missing (grid 240, slices 8 × 20, then `twin_rq2`), push the same
   steps again **with the 12:41 export**: move `data/processed/kg/export_v4_main/` aside (outside
   `data/processed/kg/`), copy `results/_kaggle_cpu/twin_export_release1241/` in its place, `push
   --steps "twin_grid twin_slices"`, and put the 13:54 export back once
   `results/_kaggle_cpu/dataset/cpu_bundle.zip` is rewritten. When every world exists: `PFE_DATASET=v4
   python -m src.analysis.twin_report twin_map twin_slices twin_rq2` (its "Reading of the map"
   section applies rules (a)–(f) of item 19 point 10), the reading in the step note, then Gate 3
   points 1 (protocol), 5 (twin design) and 6 (λ_s) get their evidence; refresh the explainer.
2. **Before Phase 4 (code, ready to brief):** T08 the Phase 4 Kaggle steps (brief
   `.agents/briefs/T08_phase4_steps.md`, locked until `P4_CONFIRMED=1`); B7's two options (a flag for
   arm D's unit-wide recharge relation; DRAINC as a recharge input); the twin's well-link controls are
   already per regime (`message.regime_links`).
3. **Gate 3** with Assil, then the supervisor: `docs/gate3_decisions.md` (21 points; 18–21 added
   today), `docs/phase4_runs.md` (366 runs, 1–3 Kaggle sessions). After it: tag the plan, set the
   `P4_*` settings, push the Phase 4 blocks.
4. Later: the black box on D's edges (Colab, Gate 3 point 21); explanations (Phase 5); the paper's
   text into `paper/` as results arrive (`refs.bib` holds the 104 checked references).
**Assil (unchanged):** the three e-mails (`docs/supervisor_questions.md` §4–6, add the monthly Pliocene
pumping 1998–2007), the Earth Engine registration, the Drive download of Colab session 2, the
paywalled papers, the AGROVOC gold set, the review of the 7 SHOULD/COULD CQs, the Gate 3 sheet.

**2026-11-16: ladder follow-ups read; the twin built and piloted; its grid on Kaggle; HILUCS done.**
- **Ladder follow-ups (`ladder2`) pulled and read** (`docs/results_ladder_v4.md`; analysis plan §14
  item 18, last results paragraph; step note `step13_ladder.md`). **Correction of 2026-11-10:** the
  free mode's gain over Pastas depends on early stopping (converged: log RMSE ratio −0.03 instead of
  −0.15); converged, per-well pumping and canal responses stay unidentified; pooled λ = 0.1 converged
  is identified (every parameter agrees between starts) at the level of Pastas. Permanent + seasonal
  pumping: no gain. The main model's fitting protocol is a Gate 3 point, informed by the twin.
- **Twin** (`src/models/twin.py`, `tests/test_twin.py` ≈ 3 min, `src/analysis/twin_report.py` →
  `docs/results_twin_v4.md`). Design amended before any world (item 19, amendment of 2026-11-16,
  points 1–9: oracle arm T; ε moves the truth, arms C and D stay the export's tables; slice G; π on
  contribution variances; RQ2 settings none / soft λ_s = 1 / hard; rule for the grid's settings fixed
  before the pilot's scores). `response.py --conv fft` (12.6× faster, same numbers; the twin uses it).
  **Pilot** (kernel version 10, 18 min; `results/v4/twin_pilot*`, exploratory, 3 worlds): D ≈ 6 % more
  accurate than C, as much as the oracle, but its pumping share no closer to the truth than C's;
  early stopping recovers pumping better than converged pooling; soft λ_s = 1 barely reduces sign
  violations. **Grid + slices pushed 2026-11-16 ≈ 14:25 CET** (kernel version 11, steps `twin_grid twin_slices`, both
  protocols, ≈ 400 worlds, ≈ 2 sessions of 11 h → `twin_map`, `twin_slices`, `twin_rq2`): when the
  kernel is COMPLETE, `scripts/kaggle_cpu.py pull`, then push the same steps again until every world
  exists (resumable), then `python -m src.analysis.twin_report twin_map twin_slices twin_rq2` and the
  reading in the step note (the knowledge-value map, slice G, the two protocols, RQ2).
- **HILUCS done** (step note `step12_ontology.md`, last section): crop classes `skos:broadMatch`
  HILUCS 1_1_1 (`configs/lu_hilucs.csv`), registry snapshot pinned, meta 0.3.1; release of
  2026-11-16 12:41 UTC, every graph suite passes; export regenerated (recharge weights agree with earlier exports to ~1e-15, not bit for bit: the rules' SPARQL sums).
- **OOPS! scan done** (afternoon; `python -m src.kg.oops_scan` → `docs/oops_report.md`): no critical
  pitfall; five ranges the definitions stated added as axioms (**ontology 0.7.1**), the rest accepted
  with reasons (`configs/oops_verdicts.csv`); the service fails on our owl:imports until the w3id
  redirect exists (request postponed by Assil until the ontology is published, 2026-11-16). Release re-derived for 0.7.1 (13:54 UTC; facts unchanged; every graph suite passes;
  the twin's grid uses the 12:41 export, whose edges agree with the current one to 4e-16).
- **Gate 3 sheet drafted:** `docs/gate3_decisions.md` (17 decisions with options, recommendations and
  sources; 3 wait for the twin's grid). Review it with Assil before the supervisor meeting.
- **Repository is public** (checked 2026-11-16; told, Assil asked to push): the supervisor/SAVE Water question is
  point 17 of the Gate 3 sheet.
- The Kaggle bundle carries `data/processed/kg/export_v4_*`; `pull` copies twin runs as they are.
- Kaggle kernel version 9 (the first pilot, direct convolution) was superseded by version 10; its output is never pulled.

**2026-11-10: Fable review adopted in part; the model ladder started.**
Review: `fable_review.md` (repository root; read-only checks on the saved v4 tables). Assil the same
day: "okay start working and u have the permission to do anything" (Codex is not working on the
repository for now). Read as the approval of five points, written as analysis plan §14 **item 18**
(the rest waits for Gate 3):
1. ontology **feature-frozen at 0.7.x** (only what the export needs, the INSPIRE alignment file, fixes);
2. the **model ladder**: rungs 1–2 = `src/models/response.py` (free / pooled / shared), then
   parameters from KG features, then routing C vs D (the primary form of D vs C), then message passing;
3. primary effect measure of Phase 4 = per-well **log RMSE ratio** in the drought (NSE and skill stay
   as descriptions; two tests per Holm family);
4. **10 seeds** for the primary arms and a same-arm band beside every primary contrast;
5. the **twin carries RQ1–RQ2** (a map over pumping signal, wrong links, unattributed share), besides RQ3.

State on 2026-11-10, evening (update this list when it changes):
- Everything is committed and **pushed** (origin was 109 commits behind until that day).
- **Ladder rungs 1–2** (`src/models/response.py`: free / pooled / shared; `--pumping split` = permanent +
  seasonal pumping, a sensitivity): `python -m tests.test_response` passes. Kaggle kernel
  `assilbouzaine/pfe-v4-cpu`, steps `ladder` (8 runs × 10 starts), finished on 2026-11-10; results and
  their reading: `docs/results_ladder_v4.md` and the step note `docs/notes/step13_ladder.md` (last
  section). Report: `PFE_DATASET=v4 .venv/bin/python -m src.analysis.ladder_report`.
- **INSPIRE alignment** (`ontology/alignments/lulcw-inspire.ttl`, `imports/inspire_terms.ttl`, 9 ledger
  rows, meta 0.3.0; 15 modules, `tests.test_ontology` passes). **Graph release rebuilt 2026-11-10
  10:14 UTC**, no violation; `test_release`, `test_inventory` pass.
- **12.8 step 2 done:** `src/kg/export.py` → `data/processed/kg/export_v4_main/` (nodes, `edges_C`,
  `edges_D`, manifest bound to the release); `python -m tests.test_export` (≈ 2 min) passes: D's edges =
  the inventory = whole-graph queries = **pandas rules on the source tables** (416 exact-unit pumping
  edges, 1,153 recharge edges with weights). D routes a median 31 % of a core well's groundwater volume
  within 5 km (9 core wells none; all of it drinking water). Step note: `step12_ontology.md`, last section.
- **Term-usage audit:** `python -m src.kg.term_usage` → `docs/ontology_term_usage.md` (384 terms: 310 used
  by the released data, 19 only by rules/shapes/queries, 32 only by axioms, 23 by nothing).
- **Caballero & Ladouche 2015** (doi:10.5194/hessd-12-10109-2015) read: BRGM's transfer model of the
  Roussillon Pliocene at two of our core wells (FIGUER, PONT), with seasonal and permanent pumping; in
  the comparison table, the reading list, analysis plan item 18 (comparator and `--pumping split`
  sensitivity fixed before the ladder results were read). **It used monthly Pliocene pumping volumes
  1998–2007 (Terrasson et al. 2014): add that series to the data request e-mail.**
- 30 open-access papers are in `Articles/to_read/` (gitignored). Still to get, by Assil (paywall or
  blocked download): Schorpp 2023, Shapoori 2015, Brodaric 2018, Bazzi 2019, the Lanini abstract
  (HAL), Chu 2026, Jeong 2026, Feng 2022 and the others of the list given in the session.

**Next, in order (updated 2026-11-16, afternoon; superseded by the list of 2026-11-18 above):** (1) ✅ routed inputs (`src/models/routing.py`) and
rung 4 (`response.py --arm`) exist and are tested; the real-data arms wait for the twin's grid and the
tag (item 19, "Order"); the per-regime depth threshold comes with message passing (rung 5); (2) 🔄 the
twin: grid and slices on Kaggle (see above), then the map and its reading, then the Gate 3 sheet (the
open points of items 15–19 in one place: ✅ drafted, `docs/gate3_decisions.md`); (3) ✅ HILUCS mapping;
✅ OOPS! (ontology 0.7.1); (4) `paper/` skeleton; (5) ✅ explainer updated for
10–16 November (refresh it with the twin's map). **Assil:** the three e-mails (`docs/supervisor_questions.md` §4–6; add
the monthly Pliocene pumping 1998–2007), the Earth Engine registration, the
Drive download of Colab session 2, the paywalled papers; the Gate 3 points of item 18. The w3id redirect request
waits until the ontology is published (Assil, 2026-11-16; files and steps ready: `docs/w3id/README.md`).

**2026-10-23, 16:30: second external review (codex) adopted.** Review in
`docs/review_codex_2026-10-23.md`; Claude checked every number in it against
the data (all confirmed). Assil decided the same day:
- **Dataset v4** = v3 without the 71 "Incorrecte" weeks, with a strict
  "validated" flag, leave-wells-out folds that keep wells < 2 km apart
  together, and the 25/50 % regimes recomputing their statistics on their own
  window. All baselines are re-run on v4 with the settings tuned on v3. The v3
  runs in progress **finish as planned** (tonight), except the EA-LSTM
  regimes: stopped at 20:58 (see "State" below).
- **Analysis plan v2:** cluster-level sign-flip test instead of the per-well
  Wilcoxon; a harder twin (wrong response shape, missing driver, wrong links;
  Pastas gains a comparator, not the reference); main contrasts under 3
  pumping reconstructions; plan tagged in git before Phase 4, then a
  confirmation check on weeks observed after the freeze.
- **Framing:** umbrella question above RQ1–4; the ontology is credited with
  traceability, consistency and reuse, and a test shows that plain tables with
  the same rules give the same edges.
- **Done the same evening (Step 12b, `docs/notes/step12b_review_fixes.md`;
  verdict per point in `docs/review_codex_response.md`):**
  - dataset v4 built
  - evaluation `strict` variant
  - cluster sign-flip test
  - R3 window statistics
  - analysis plan v2
  - task 12.3, the pump → unit attribution
  - the v4 re-run scripts
  - tests: `test_stats`, `test_folds`, `test_pump_attribution`
- **Until the v3 report is final, every code change must leave v3 behaviour
  identical** (gate it on v4). No sweep has been running since 20:58, so
  `scripts/run_cpu.sh` may be edited again.
- **Decided by Assil on 2026-10-24:** main runs with confident + probable
  pump links (72 % of the plain's declared volume) instead of confident only
  (27 %); confident only and all links are sensitivity runs (§3).

**2026-10-25: subject-alignment review (Codex) adopted.** `docs/review_codex_2026-10-25.md`;
verdicts and the working road in `docs/review_codex_2026-10-25_response.md`. Checked:
no dated land use entered the dataset, the baselines or the KG. **Read both files at
the start of every session, and answer the review's six "recurring check" questions in
the step note before choosing a substantial task.** Decided by Assil the same day:
(1) annual RPG 2015–2025, clipped to the département extent (`DEPT_BBOX`, so every well's 3 km zone is covered), raw archives deleted after clipping;
(2) CQ7, CQ10, CQ15 → MUST (9 MUST); (3) a pre-registered land-use test in RQ1
(potential crop demand, FAO-56 Kc; LightGBM and LSTM ± feature + shuffled placebo;
`docs/analysis_plan.md` §14 item 13), which also defines pumping reconstruction (3).
Then (4), before any run: the main index counts only the classes usually irrigated
(orchards, vegetables, artichokes, maize, citrus); vines, olives, nuts and fodder only in
the "wide" sensitivity row, because the 2020 census irrigates about 4–7 % of the vines.
(5) After the second Codex review of the day (`docs/review_codex_2026-10-25b.md`, answered
in `docs/review_codex_2026-10-25b_response.md`), still before any run: a "frozen" variant
(the 2019 crop areas in every year) separates crop geography from change over the years;
a positive main result is worded "incremental predictive information from the demand
index"; land-use runs carry a content hash of their inputs.
The agricultural path the data can carry: crop demand → farm-pumping timing, and canal
irrigation → alluvium return flow; farm-borehole links stay a sensitivity.

**Plain-words guide for Assil (2026-10-23):** `docs/explainer/index.html` (open it in a
browser; offline). It covers every step, the four data versions, the decisions and the next
phases, with charts from our data (`src/analysis/explainer_data.py` → `data.js`). **Keep it
current:** when a step finishes or a decision is taken, update its chapter and re-run
`.venv/bin/python -m src.analysis.explainer_data`.

Read `docs/review_2026-10-23.md` for why the plan changed earlier today.
- Assil approved the revised plan (this file, `docs/roadmap.md`).
- **The supervisor answered (2026-10-23): "do what is best for the project".**
  Assil's decisions and their reasons are in `docs/supervisor_questions.md` §1.
  - Still to obtain (facts, §3 there): the defence date, SAVE Water D4.1/D3.1,
    contacts, publication details, monthly drinking-water production.
  - The e-mails are ready in §4–5 there; Assil sends them.

**2026-10-27: Codex review of 2026-10-26 answered** (`docs/review_codex_2026-10-26.md`, verdicts
in `docs/review_codex_2026-10-26_response.md`; Assil: "if u think they are good ideas approve
them and continue coding"). All 9 points hold; done: graph releases (`src/kg/release.py`: facts,
rule outputs, rules, shapes and ontology bound by SHA-256, written only after a clean validation,
checked by every reader), CQ4 negative answers only after a completed search, exact paired support
(`support` digests in every v4 metrics table; no hidden mismatch found; LU-4 unchanged), complete
run manifests and panel-cache records, `docs/run_inventory_v4.md`, the gold-set protocol (40 dev /
158 eval codes, a 30-code second-annotator subset, alternatives). Written as dated amendments,
some **to confirm by Assil before the export** (analysis plan §14 item 15): the per-regime depth
threshold with minimum support (only 0 / 2 / 13 of 47 pairs within 10 / 20 / 50 m), one recharge
proxy per influence (PE main, DRAINC sensitivity: DRAINC is part of PE), the D vs C wording and
inventory, the recharge pathways the 5 km rule omits (SMNPR and BRGM/RP-71486-FR read: the
Pliocene is fed mainly by the Têt and its alluvium upstream, the Corbières karst, the border
massifs and pumping-driven leakage from the Quaternary), a bounded domain review of the two LU-6
wells.

**State at 2026-10-27 (CQ4 increment 1 done).** The CQ4 rules of 2026-10-26 never finished:
rdflib re-sorts a pattern block when it evaluates it, so a constant (`layerOrder 1`) or a lone
class pattern jumps ahead and crosses every piece with every layer and coverage; fixed (FILTER on
a variable; no class pattern where the domain implies it), the whole derivation ≈ 5 min. Unit-wide
clipping found and reported: 681AF00 (15 % of its outcrop outside the cells) and 681AO00 (9 %) are
partial in the forcing extent (`lulcw:mappedOutcropAreaM2`, ontology 0.4.0, 255 terms). Release of
2026-10-27: facts 373,306 triples, 317 outcrop coverages (47 forcing extent, 270 in the 65 search
zones), 1,134 cell weights, stratigraphy 150 direct + 16 indirect (the added outcrop polygons
bring their stacks), no violation; `test_ontology`, `test_kg`, `test_kg_rules` (25 negative
controls, GeoPandas oracle), `test_cq` (CQ4 fixtures and data, MILLAS 27.08 km²),
`test_release`, `test_stats` pass. Colab session 2 results (Taccari regimes, Chronos-2
zero-shot + cross-learning) are still on Drive, **not yet pulled**; `chronos2_ft` not run.

**CQ4 increment 2 done (2026-10-27 evening; step note, last section).** Recharge proxies are
`lulcw:Influence` records (ontology 0.5.0, 262 terms): one per weather cell over the outcrop of
the exact unit a well is attributed to, in its 5 km search zone (main: 193 for 54 wells) and in
the forcing extent (unit-wide sensitivity: 960 for 59 wells); driver the cell's weekly effective
rainfall (`proxyFor GroundwaterRecharge`; soil drainage only as a replacing sensitivity, a shape
refuses both on one path), sign non-decreasing, eligible, **its use as a constraint and the proxy
choice settled at Gate 3** (analysis plan §14 item 15); each names its omitted pathways
(`omitsPathway`: lateral inflow, vertical leakage, river exchange, canal return flow). No local
proxy for the 5 Pliocene wells without Pliocene outcrop within 5 km (`cq08_status` recharge
"none_found", a completed search) and CARRIE (760AE09 outside BD LISA: "unknown"). Path selection
moved to rule order 90. CQ8 stays partial until CQ5/CQ6.

**CQ5 and CQ6 done (2026-11-06; step note, last two sections).** Sources (BD TOPO reaches, Sandre
water bodies, FRDG351/FRDG243 sheets, BRGM/RP-71486-FR, SMNPR) and Assil's four decisions in the
morning (analysis plan §14 item 16); ontology 0.6.1 (367 terms); facts 469,337 triples
(`src/kg/rivers.py`); rules at orders 62-64; release of 2026-11-06 09:32 UTC, no violation. D's river
edges: 35 wells (24 core), from the nearest of arm C's 5 pool gauges; an eligible non-decreasing
sign for 7 (5 core: recent alluvium on outcrop, ancient alluvium by documented lateral exchange),
over cover only 18 (16 core, sign unknown); 17 wells (4 core) have associated rivers without a pool
gauge (no edge, reported). Canal edges for 5 wells, 2 eligible (stated returns). The Têt above the
Comelade is "conflicting" (FRDG351 losing, BRGM 2017 gaining): kept, and the sign stays eligible
(stage, not direction; a Gate 3 point). CQ6 stays a partial chain: no command areas.

**2026-11-06 afternoon: Codex review of 2026-11-06 answered** (`docs/review_codex_2026-11-06.md`,
verdicts and before/after counts in `docs/review_codex_2026-11-06_response.md`; step note, last
section; analysis plan §14 item 17). Every point held. Ontology **0.7.0** (aggregate subjects,
localised statements, evidence methods, section overlaps, constraint decisions); release rebuilt
14:28–14:43, no violation; all graph suites pass. What changed: a statement about a groundwater
body or a group of formations is never evidence about each member (FRDG351's table had made two
lateral links and three eligible signs); a measurement at a well applies to that well only; reaches
off the map make CQ8 `unknown` and CQ5 `partial`; conflicts need the same stretch and comparable
dates; HY_FlowPath and GW_Well subclass axioms withdrawn (an alignment ledger with entailment
tests, `test_ontology` gate 8; the springs of the network are not drilled wells); snapshots pinned
(`configs/snapshots.json`), code versions hash uncommitted changes. D's river edges: **34 wells (23
core)**, eligible signs **3 wells** (C2-1, CORBERE, 10962X0075/PZ), canal edges unchanged (5, 2
eligible). **No recharge, river or canal sign constrains a model before Gate 3**
(`configs/constraint_decisions.csv`: pumping accepted per §3, the others pending).

**Resume here:** (1) 12.8: the inventory is done (`src/kg/inventory.py`, step note, last section); next the
node and edge tables of C–F from one node inventory, bound to the
graph release (per-regime depth threshold confirmed by Assil on 2026-11-06; the proposed
path-aggregation rule of analysis plan §14 item 17 to confirm); (2) the two-well
executable path (LU-6 → tensors → a model output → its contribution explanation; LU-6 can now
report CQ5/CQ6), then the small twin. Writing SHACL-AF rules: no constant or one-variable class
pattern ahead of the pattern that binds its subject (rdflib re-sorts by unbound terms; comment in
the rules file). Writing CQ queries (pyoxigraph 0.5): an OPTIONAL block or a sub-select is
evaluated on its own in the written order, so it starts from its most selective pattern; an EXISTS
evaluates each of its patterns in full (0.1-0.5 s over a large predicate such as the reach pieces or
`prov:wasDerivedFrom`): put such tests in a sub-select marked `#bind-parameters` (src/kg/cq.py
binds the parameters there too); never GROUP BY over EXISTS flags (they run once per row).
**Assil:** retry the Drive download of the six folders (look at Chrome's download bubble), then
`scripts/colab_pull.py <zip> --version v4` and the v4 reports (they now show exact support);
`chronos2_ft` at the next GPU session (new T4 runtime, mount Drive, `!pip uninstall -y -q
datasets`, `%env PFE_DATASET=v4`, `%env STEPS=chronos2_ft`, the run cell); the open points of
analysis plan §14 items 15-16, for Gate 3 (do recharge and river signs constrain the model, PE as is
or max(PE, 0), does the export drop cells holding under 0.001 of an outcrop, may a conflicting
documented direction leave a river sign eligible; step notes of 2026-10-27 and 2026-11-06) and of
item 17 (may a body-level statement localised by the outcrop make a river sign eligible: BARQUA,
10915X0395/PZ, 111111; proxy adequacy of the gauge discharge and of the summed canal diversions; a
soft-prior sensitivity; canal eligibility by wording or by method; the export's path-aggregation
rule); the alignment ledger (`ontology/alignments/ledger.csv`, reviewer column "to review by
Assil"); the
AGROVOC gold set: write the plant/product/land-use
rule first (`src/kg/agrovoc_gold.py` docstring), then `check`; `blind` makes the second
annotator's sheet; ask the supervisor (or SMNPR/BRGM) for the bounded review of the two LU-6
wells.
- **Assil's go (2026-10-24):** "u can use kaggle and colab to train", and no
  model is trained on the laptop any more. This lifts the hold of 2026-10-23
  evening ("keep only v3 running").
- **Kaggle CPU ✅ done** (kernel `assilbouzaine/pfe-v4-cpu` v2, 14:43–15:20
  UTC, 36 min on 4 CPUs; pulled and rescored 2026-10-24): naive, LightGBM
  (`lgbm_sim`, `lgbm_fc`, `lgbm_noclim_tuned` + `_lwo/_f25/_f50`), Pastas,
  `pastas_seasonal_canal`, `pastas_wellmodel` in `results/v4`. The naive rows
  equal the laptop's v4 rows of 2026-10-23 (environment check passed). Scores:
  the v4 report.
- **Colab T4, session 1 ended at 17:13 UTC** (started 15:10 UTC in
  `pfe_v3_gpu.ipynb`). There was no error and no closing log line. At 18:40 UTC
  Colab refused a new GPU "due to usage limits", so the stop was either the
  quota or the idle timeout (92 min after the last interaction, 15:41); we cannot
  tell which. Done and saved on Drive (`pfe_colab/results_gpu/v4`):
  - the finals of LSTM, distance ST-GNN and Taccari
  - the regimes of LSTM and ST-GNN
  - Taccari left-out wells: fold 0, and fold 1 seeds 0–2

  Pulled to the laptop and scored on 2026-10-25 (Drive `pfe_colab/results_gpu/v4`
  → Download → `scripts/colab_pull.py`); Taccari's partial folds stay on Drive
  until every fold exists. Left: `regimes:ealstm` (Kaggle), the rest of
  `regimes:taccari` (32 seed-runs, ≈ 3 h) and Chronos-2 ×3 (Colab).

  The v4 bundle is on Drive as `pfe_colab/gpu_bundle.zip`; the v3 one is kept as
  `gpu_bundle_v3.zip`. Run line:
  `!unzip -oq /content/drive/MyDrive/pfe_colab/gpu_bundle.zip -d /content/pfe && PFE_DATASET=v4 python /content/pfe/scripts/colab_run.py`.
  `V4_STEPS`: the finals of LSTM, distance ST-GNN, Taccari, EA-LSTM, then
  their regimes, then Chronos-2 (≈ 6–8 T4-hours, 2–3 sessions).
  **EA-LSTM was dropped in session 1:** `tests/test_ealstm.py` failed on the
  GPU because it took gradients in eval mode, which cuDNN refuses ("cudnn RNN
  backward can only be called in training mode"); a test bug, not a model
  bug (training runs in train mode). Fixed 2026-10-24 (train mode, dropout 0;
  CPU half passes). **Session 2:** Drive `pfe_colab/gpu_bundle.zip` (md5
  18c1256e…, copied 15:41 UTC on 2026-10-24 through the Colab Terminal) is older
  code; the laptop's `gpu_bundle.zip` was rebuilt on 2026-10-25 (md5 97b2cf45…,
  38.3 MB; new runs save their weights): upload it first (Files panel in 7 MB
  parts, then `cat` + `cp` to Drive in the Terminal; parts that hang are
  re-sent, and a `change` event on `#file-tree-upload-input` starts a stalled
  one). In a new runtime: mount Drive (Assil), then the same run line;
  finished runs are restored from Drive and skipped. **Session 2, when Colab
  gives a GPU again** (EA-LSTM moved to Kaggle): put
  `STEPS="chronos2 chronos2_xl chronos2_ft regimes:taccari"` before `python` in
  the run line (≈ 3.5 T4-hours). Touch the tab at least hourly. Pull with
  `scripts/colab_pull.py` (Drive folder `pfe_colab/results_gpu` → Download).
- **Kaggle CPU, kernel version 4 ✅** (21:11–08:11 UTC, stopped cleanly at its
  11 h budget; pulled and rescored 2026-10-25): the Pastas multistart (2 × 10
  starts), EA-LSTM's final (torch 2.11.0+cpu, `tests/test_ealstm.py` passed) and
  its left-out-well folds 0–3. (Version 3 never started: ERROR, empty log, 16 s
  after a new bundle version; `push` now waits and re-pushes once,
  `docs/gpu_howto.md`.) **Kernel version 5** (pushed 10:04 UTC on 2026-10-25,
  `--steps "regimes:ealstm"`, resumes from the pulled output): fold 4, R3 50 %,
  R3 25 % and the refit, about 6 h. Then `scripts/kaggle_cpu.py pull` (it
  rescores) and the two reports again.
- **v4 results so far** (interim, `docs/results_baselines_v4.md`,
  `docs/results_hydro_v4.md`; step 12b note, last section). The v3 report stays
  as Step 12a's record.
  - **The Pastas reference depends on its starting values** (measured
    2026-10-25): over 10 starts its drought median NSE spans −1.26 to −0.60
    (training heads only) and −1.24 to −0.51 (full series); a core well's
    drought NSE moves by a median 1.2–1.4 between starts. The frozen rule gives
    **−0.75, the reference of record**. The v3 → v4 move of the old reference
    (−0.73 → −0.51) lies inside this spread.
  - Drought NSE / skill: ensemble (Pastas reference + LSTM + distance ST-GNN)
    0.14 / 0.51, LSTM 0.12 / 0.57, distance ST-GNN 0.06 / 0.55, Taccari −0.05 /
    0.49, LightGBM −0.08 / 0.49, EA-LSTM −0.16 / 0.37.
  - Cluster test against the reference: ensemble p_holm 0.020 (NSE) / 0.005
    (skill), distance ST-GNN skill 0.009; the others 0.07–1. Taccari's v3 pass
    (0.013) is not repeated. Repeated against each of the 10 starts: every
    tuned model keeps a large median gain (+0.30 to +1.60 NSE), but only the
    ensemble passes against all 10 (single models 2–4 of 10).
  - Left-out wells (v4 folds keep twin wells together): LightGBM −0.58, LSTM
    −0.94, distance ST-GNN −0.98: the v3 "graph models lose least" came from
    split twins.
  - When the last runs arrive: pull, regenerate `baseline_report` and
    `hydro_errors` (the ensemble's candidates are final), then switch the
    explainer's scores chart to v4.
- **Third review (Codex, 2026-10-24 night):** `docs/review_codex_2026-10-24.md`;
  every factual claim checked, verdicts and status in
  `docs/review_codex_2026-10-24_response.md`. Quick fixes done 2026-10-24;
  **second pass done 2026-10-25** (every recommendation checked against the
  code; step 12b note, last section; analysis plan §14). **Decided by Assil on
  2026-10-24:** (1) main story = drinking-water pressure (irrigation gets 0 % of
  the main pump links; farm effects only from the all-links sensitivity); (2)
  the v4 Pastas reference = training heads only, frozen best-start rule; (3)
  arms C–F share one backbone, with the review's controls; (4) suspect
  placeholder weeks masked (CORNEILLA PD5, depth 0.00 m for 413 days).
  Done in the second pass: `docs/pump_coverage.md` (main policy 61.8 % at
  exact-unit resolution), `docs/results_hydro_<v>.md` (SGI drought classes),
  saved models + manifests, `tests/test_replay.py`, `tests/test_pumping_conservation.py`,
  `tests/test_regime_boundaries.py`, `docs/tuning_budget_v3.md`,
  `stats.cluster_sensitivity`. All local v4 runs rescored with the mask.
- **Left from 2026-10-23:** Assil disconnects the old Colab runtime if it is
  still on, and sends the v3 results in the next monthly report to the
  supervisor. The v3 EA-LSTM regimes stopped at 20:58 are a record only
  (`results/v3/ealstm_tuned_lwo/`, step-12a note §5d).

**Assil's to-do (no model needed)**
1. Send the two e-mails in `docs/supervisor_questions.md`:
   - §4 to the supervisor (decisions + the defence date)
   - §5 data request: monthly drinking-water production
2. Review the 10 SHOULD/COULD competency questions
   (`docs/competency_questions.md`; the 6 MUST were approved on 2026-10-24):
   add, drop, priorities, and the open points listed there.
3. Later, for task 12.10: an Earth Engine account (sign-in is his).
4. Send the note about CORNEILLA PD5 to its producer (SMNPR):
   `docs/supervisor_questions.md` §6 (French text ready).
5. The AGROVOC gold set (task 12.9): fill `configs/lu_agrovoc_gold.csv` (one relation and
   concept per code, most area first; protocol in `src/kg/agrovoc_gold.py` and the step note,
   12.9). First decide the plant-or-product rule (grapevines / Prunus persica vs peaches).
   `python -m src.kg.agrovoc_gold search "<words>"` finds concepts; `check` validates.

**Next for Claude, while the models run or after:**
0. **Land-use thread first** (road: `docs/review_codex_2026-10-25_response.md` §4).
   LU-1, LU-3 (per well) and **LU-4 done**. LU-4 (2026-10-26): main contrast on vs none,
   chosen by Assil before the pull (commit `1840070`); **no detectable improvement** from the
   demand index under these models, settings, wells and drought period: drought median ΔNSE
   +0.016 (LightGBM) and +0.001 (LSTM; interval up to +0.16), p_holm 1.0; placebo, wide and
   frozen show none either; the LSTM's
   machine effect (Kaggle CPU vs Colab GPU) is −0.032, as large as the effects tested (step 12d
   note). Next on the thread: Assil's AGROVOC gold set, then OntoAligner (12.9), LU-6 (end-to-end example),
   LU-5 when Assil has the Earth Engine login. To propose at Gate 3: one machine type per
   Phase 4 contrast (or a same-machine control).
1. ✅ Step 12a done (2026-10-23 evening). 🔄 The v4 re-runs: Kaggle kernel 4
   and Colab session 1 pulled on 2026-10-25, reference run, replay, ensemble and
   the interim reports done (see State). Kaggle kernel 5 pulled on 2026-10-25 (every EA-LSTM
   regime in `results/v4`). Colab session 2 ended on 2026-10-26 (see State): left are
   `chronos2_ft` (next GPU session) and the pull of the six new folders
   (`scripts/colab_pull.py <zip> --version v4`); then
   `PFE_DATASET=v4` `src.analysis.baseline_report` and `src.analysis.hydro_errors`,
   and the explainer's scores chart on v4.
2. Literature, from the second review:
   - the positioning matrix in `docs/literature/comparison_table.md`: past heads
     as input? forcings? split? knowledge supplied? explanation validated?
   - fill the open-access rows (Heudorfer 2024, Wu 2025 JGR-MLC if open)
3. ✅ Task 12.4, version 0.1.0 (2026-10-24; step note §12.4). ✅ Task 12.5
   (2026-10-24 evening; step note §12.5): `src/kg/build_kg.py` →
   `data/processed/kg/lulcw_kg_v4.ttl`, checked by `tests/test_kg.py`. 🔄 Task 12.6
   (2026-10-25; step note §12.6): `PFE_DATASET=v4 python -m src.kg.apply_rules` (after
   `build_kg`) runs `ontology/rules/lulcw-rules.ttl` and validates with
   `ontology/shapes/lulcw-shapes.ttl` → `lulcw_kg_v4_rules.ttl` (derived links, kept apart
   from the facts) and `lulcw_kg_v4_shacl.ttl`; `python -m tests.test_kg_rules`; ontology
   0.3.0; land use inside the graph done the same evening (step note §12.6, continued).
   ✅ Validation speed-up (2026-10-26, step note "12.6 fix"): 26 min → 134 s (the slow
   class-area check became a SHACL Core constraint plus one whole-graph key query), and the
   files now store doubles exactly (`build_kg.ExactTurtle`: rdflib's 7 digits had made 2,068
   stored class areas fail their own sum shape). **12.7: 7 of 9 MUST CQs done** (`tests/cq/`, step note §12.7; left CQ10, CQ15 with their inputs, SHOULD/COULD fixtures; parameters bound by a VALUES clause at the
   top of WHERE; in pyoxigraph 0.5 write all triple patterns before any BIND/UNION and count
   with OPTIONALs rather than EXISTS joins, both were orders of magnitude slower), then 12.8 (export + equivalence test against pandas; take each
   facility's volume once per well, since an influence is stored per evidence path).

**Phase 3 (Step 12):** the task list is below. Freeze the ontology design after
Assil's review of the competency questions.

### ▶ STATUS

| Step | Status | Note |
|---|---|---|
| 1 Repo and environment | ✅ done | `docs/notes/step01_environment.md` |
| 4 Hub'Eau piezometers | ✅ done | `docs/notes/step04_piezometers.md` |
| 5 RPG parcels | ✅ done | `docs/notes/step05_rpg.md` |
| 6a BNPE abstraction | ✅ done | `docs/notes/step06a_bnpe.md` |
| 6b BD LISA | ✅ done | `docs/notes/step06b_bdlisa.md` |
| 7 Gate 1 memo | ✅ answered 2026-10-23: the choices are left to Assil | `docs/memo_gate1_feasibility.md`, `docs/supervisor_questions.md` |
| 8 Phase 1: dataset v1 | ✅ done | `docs/notes/step08_dataset.md` |
| 9 Phase 2: baselines on v1 | ✅ done | `docs/notes/step09_baselines.md` |
| 10 Baselines on dataset v2 | ✅ done | `docs/notes/step10_baselines_v2.md` |
| 11 Gate 2 summary | ✅ answered 2026-10-23: the choices are left to Assil (decisions in `docs/supervisor_questions.md`) | `docs/summary_gate2_results.md` |
| **12a Fixes from the critical review** | **✅ 2026-10-23:** evaluation, analysis plan, dataset v3, all v3 baselines (EA-LSTM regimes on v4 only), final v3 report | `docs/feedback.md`, `docs/analysis_plan.md`, `docs/notes/step12a_fixes.md` |
| **12b Fixes from the second review** | **✅ 2026-10-23** (code, dataset v4, analysis plan v2, tests); 🔄 the baseline re-runs on v4 started 2026-10-24 (Kaggle CPU + Colab T4); first results pulled 2026-10-25 (interim `docs/results_baselines_v4.md`); EA-LSTM regimes on Kaggle, Chronos-2 and Taccari regimes wait for Colab session 2; third review checked and done (two passes, 2026-10-24/25) | `docs/review_codex_2026-10-23.md`, `docs/review_codex_response.md`, `docs/notes/step12b_review_fixes.md` |
| **12 Phase 3: ontology + KG** | **🔄 started 2026-10-23.** 12.1 drafted, 12.2 started, 12.3–12.5 done, 12.6 done for links and land use (2026-10-25), 12.7: 7 MUST CQs (2026-10-26), CQ4 with graph releases and recharge proxies (2026-10-27), CQ5 and CQ6 with river and canal influences (2026-11-06) | `docs/review_2026-10-23.md`, `docs/competency_questions.md`, `docs/ontology_design.md`, `docs/notes/step12_ontology.md` |

### Step 12: Phase 3 tasks, in order

| # | Task | Status |
|---|---|---|
| 12.1 | Competency questions (16) with example answers | ✅ drafted; the 6 MUST (CQ1, 2, 3, 8, 11, 12) approved by Assil on 2026-10-24, so 12.4 starts with them; CQ7, CQ10, CQ15 promoted to MUST on 2026-10-25; the 4 SHOULD / 3 COULD are still under his review |
| 12.2 | Reuse table, term by term, and the modelling patterns (`docs/ontology_design.md`) | 🔄 started |
| 12.3 | **CQ2 data step:** attribute each groundwater abstraction point to a unit, with provenance and confidence | ✅ 2026-10-23: `src/kg/pump_attribution.py` → `data/interim/pump_unit_attribution.parquet`. Rules measured on 130 recorded boreholes (flag True → alluvium 95 %; flag False + Pliocene under the point → Pliocene 92 %; False alone 53/112). The record is depth-checked. "Probable" only for the uses that were measured. Plain volume 2012–24: confident 27 %, probable 45 %, possible 21 %, unknown 7 % |
| 12.4 | Ontology module `lulcw:` + imports/alignments in `ontology/`; IRIs and metadata; the quality gates in `tests/` | ✅ 0.1.0 on 2026-10-24 for the 6 MUST CQs: 191 terms (FR/EN labels, definitions), local copies of the reused terms (`src/kg/build_imports.py`), alignments to GWML2/HyFO and SWEET, `python -m tests.test_ontology` (ELK + HermiT consistent, negative control, ROBOT report). SHOULD/COULD modules still to do; OOPS! done 2026-11-16 (ontology 0.7.1, `docs/oops_report.md`); the w3id redirect postponed by Assil until the ontology is published (2026-11-16). 2026-11-06 afternoon: 0.7.0 (Codex review) and gate 8, the alignment ledger (`ontology/alignments/ledger.csv`): required and forbidden subsumptions checked by HermiT; `Piezometer` and `RiverReach` are close matches of `GW_Well` and `HY_FlowPath` |
| 12.5 | KG instantiation from the parquet tables (rdflib → Turtle → pyoxigraph) | ✅ 2026-10-24: `src/kg/build_kg.py` (61 s) → `data/processed/kg/lulcw_kg_v4.ttl`, 205,650 triples: 65 piezometers (station, head series, groundwater body, polygon; 60 recorded monitoring units, 5 explicit unknowns), 47 units typed by the written rule, 201 BD LISA polygons with stacks, 2,187 groundwater facilities with the 12.3 attributions (resolution-aware: flag_true = alluvium group probable, exact entity possible), 12,951 annual declared volumes (SOSA, with acquisition mode), provenance and 3 export policies. Facts only: derived links come from the 12.6 rules. `tests/test_kg.py`: 8 checks against pandas oracles + 2 negative controls. Ontology 0.1.1 (`EnergyUse`, `geo:hasMetricArea`) |
| 12.6 | SHACL shapes and SHACL-AF rules: Influence links, `ProbablyIrrigatedParcel`, `HighIrrigationDemandZone`, `ConfinedSetting` | 🔄 2026-10-25, links part done: `ontology/rules/lulcw-rules.ttl` (SHACL-AF, pySHACL) and `ontology/shapes/lulcw-shapes.ttl` (SHACL), run by `src/kg/apply_rules.py`: 95 direct contacts + 13 indirect orderings, each witnessed by its polygon (plain = Step 6b's 26 edges), 47 same-unit well links ≤ 5 km, 1,848 pump → well influences (1,830 exact-unit: non-increasing sign, eligible; 18 group-level: sign unknown, not eligible), policy selections (a path is selected only if both its attributions are); shapes: no violation (8 notes: wells without an investigation depth); rules 65 s, validation 51 s. `tests/test_kg_rules.py`: CQ3/CQ8/CQ11/CQ2 fixtures, 9 negative controls, pandas oracles. Ontology 0.2.0 (`admitsConfidence`, `searchRadiusM`). Land-use part done the same evening: ontology 0.3.0 (land-use module, 39 terms), `src/kg/landuse.py` (198 crop codes, 14 classes + unmapped with FAO-56 parameters, 65 zones, 13,684 clipped areas, 1,430 calendar-year demand estimates; graph 356,377 triples), rules: crop class of every code (198 mapped, none unmapped), 5,465 class areas, 715 dated demand categories (248 high; threshold 597,028 m³ = upper tercile of 2015–2019); no violation; tests: CQ7 fixtures, 13 negative controls, pandas oracles pass. 2026-10-26: validation 26 min → 134 s (rules 121 s), doubles stored exactly, 16 negative controls, stored-file sum check. 2026-10-27: CQ4 coverages and cell weights (order 60), recharge-proxy influences (order 61), path selection last (order 90); 32 negative controls. 2026-11-06: river-unit associations (on outcrop 41, over cover 54, documented lateral 4) and their statements (order 62), 43 river influences from arm C's pool gauges (order 63), 42 canal associations and 5 canal influences (order 64); whole-graph completeness shapes; 47 negative controls. Left: `ProbablyIrrigatedParcel` with 12.10. CQ14 done 2026-11-21 (ontology 0.8.0): settings (order 65) and confinement assessments (order 66) replace the planned `ConfinedSetting` class. 2026-11-06 afternoon (Codex review): aggregate statements never evidence about a member (lateral links 4 → 2, eligible river signs 7 → 3 wells), localised on outcrop instead (`localizedStatement`); measurements at a site apply in its zone only; constraint decisions on the policies; 59 negative controls |
| 12.7 | CQ tests: one SPARQL query plus an oracle per CQ (`tests/cq/`) | 🔄 2026-10-26: 7 of the 9 MUST CQs done: CQ1, 2, 3, 7, 8, 11, 12 (`tests/cq/*.rq` with a status query each, `tests/test_cq.py`: fixtures incl. conflicting/unknown/missing cases and the 100 m³ facility never counted twice; data against the source tables; main policy 2012–24 = 61.8 % exact / 72.3 % with groups, as `docs/pump_coverage.md`; CQ8's 1,848 influences = CQ2's candidates; ≈ 3 min). Left: CQ10 (needs model outputs), CQ15 (needs 12.10), fixture contracts of the 7 SHOULD/COULD. CQ4 (SHOULD, needed by 12.8) done 2026-10-27: four queries, fixtures, a GeoPandas oracle, negative answers only after a completed search, clipping reported; the same evening CQ8 got the recharge proxies (`cq08_influences` both mechanisms, `cq08_status` with the recharge search). CQ5 and CQ6 done 2026-11-06: `cq05_associations`, `cq05_statements`, `cq05_gauges`, `cq05_status`, `cq06_chain`, `cq06_status`, CQ8's river and canal statuses; fixtures incl. not searched, incomplete search and stale outputs; data for every well against a GeoPandas oracle; anchors C2-1, C2-2, MEDALU. Heavy tests as sub-selects marked `#bind-parameters` (`src/kg/cq.py`: an EXISTS over a large predicate costs 0.1–0.5 s in pyoxigraph 0.5). 2026-11-06 afternoon (Codex review): off-map reaches make CQ8 unknown and CQ5 partial; conflicts only for the same or overlapping stretches with comparable dates; an optional requested period in CQ5/CQ6; `cq08_influences` reports the constraint decision and whether a sign is constrained |
| 12.8 | Export SPARQL → `HeteroData` (arms C, D, E, F use the same export) | ⬜ design decided by Assil on 2026-10-26 (analysis plan §14 item 14): one node per facility; depth threshold by training correlation; D's weather, river and canal edges from the KG, so **CQ4, CQ5, CQ6 come first** (CQ6 may stay a documented gap: no supply-area polygons yet). CQ4 extent: 5 km disc (Assil, 2026-10-26); CQ4 done 2026-10-27 (coverages and weights, then the recharge-proxy influences: D's weather edges, local and unit-wide); CQ5 and CQ6 done 2026-11-06 (Assil's decisions of that day, analysis plan §14 item 16): river edges for 35 wells (24 core; eligible sign 7, over cover only 18), no pool gauge for 17 (4 core), canal edges for 5 (2 eligible); command areas a documented gap. Per-regime depth threshold confirmed by Assil on 2026-11-06. **Next.** Codex review of 2026-10-26: per-well, per-relation inventory before any arm, per-regime depth threshold, export bound to the graph release (analysis plan §14 item 15). **Step 1 done 2026-11-06:** `src/kg/inventory.py`, the per-well, per-relation inventory of D (`inventory_v4_main.parquet`; `tests/test_inventory.py`): river 34 wells (23 core), recharge 54 (27), canal 5 (4), well links 38 (22), pumping 43 (24); only pumping edges constrained (step note, last section). Step 2 (C, D and the equivalence test) done 2026-11-10; **2026-11-18:** E and F as control graphs (`src/kg/controls.py`, 5 draws, bound to the export) and the per-regime depth threshold (`src/models/depth_threshold.py`: every v4 regime keeps all 47 pairs); exports of the confident-only and all-links policies built |
| 12.9 | Alignment experiment: RPG → AGROVOC gold set + OntoAligner (P/R/F1) | ❌ dropped by Assil on 2026-12-29 (no gold set; the scored experiment is EuroCrops). History: 2026-10-26: AGROVOC Core snapshot of 2026-10-26 (`src/ingest/agrovoc.py`, 74.4 MB, 42,082 concepts); candidates for the 198 codes (`src/kg/agrovoc_candidates.py` → `configs/lu_agrovoc_candidates.csv`: homonyms through AGROVOC's qualifiers and a crop/land tie-break; 64 exact, 131 overlap, 3 none); gold template and tools (`src/kg/agrovoc_gold.py`). Next: Assil's gold set, then OntoAligner on Colab, then the alignments into the graph (CQ7 turns supported) |
| 12.10 | Satellite rule: Sentinel-2 summer NDVI per parcel on Earth Engine (needs Assil's Earth Engine login) | ⬜ |
| 12.11 | Text extraction, small and measured (thesis) | ⬜ |
| LU-1 | Annual RPG 2015–2025 clipped to the département extent (`src.ingest.rpg --clip dept --drop-raw`; first clipped to the plain, which missed the 15 mountain wells, so redone on 2026-10-25 with Assil's approval); registration-coverage check | ✅ 2026-10-25: 11 editions (74–83 k parcels each), crop groups stable over 245 codes; `src/analysis/rpg_coverage.py`: orchards +876 ha 2015–25, only +86 by conversion; vines −2,134 ha by conversion (1,339 in 2024–25). About 10 GB transferred, more than announced: `--plan` now prints sizes first |
| LU-2 | Crop table: RPG code → group → AGROVOC candidate → FAO-56 Kc calendar → irrigable class (feeds 12.9's gold set) | 🔄 2026-10-25: `configs/lu_crop_classes.csv` (14 classes, FAO-56 Kc and stages, 0 unmapped parcels); irrigation assumptions to check against the Agreste 2020 census; AGROVOC candidates done 2026-10-26 (12.9) |
| LU-3 | Weekly potential-demand index per well and unit (clipped area); pumping reconstruction (3) | ✅ per well 2026-10-25: `src/dataset/crop_demand.py` (main = usually irrigated classes, wide sensitivity, placebo), `src/dataset/pumping_cropcal.py` (within-year r with the deficit 0.96 → 0.61), size check 0.4–0.6 of declared irrigation; tests pass. Per unit: with 12.6 |
| LU-4 | Pre-registered land-use ablation on Kaggle CPU (§14 item 13) | ✅ 2026-10-26: Kaggle kernel 6 (10 runs), main contrast on vs none (Assil, before the pull); **no detectable improvement** for either model (drought median ΔNSE +0.016 / +0.001, p_holm 1.0; LSTM interval up to +0.16; not an equivalence claim), placebo, wide and frozen none either; LSTM machine effect −0.032; hashes and the LightGBM reproducibility checked before scoring; `results/v4/land_use_test.csv`, step 12d note |
| LU-5 | = 12.10, validated against Agreste irrigated areas, else a heuristic | ⬜ |
| LU-6 | End-to-end example (alluvium + Pliocene well): RPG parcels → KG path → Gate 3 | 🔄 2026-10-26: first version `docs/lu6_example.md` (generated by `src/analysis/lu6_example.py` from the CQ queries): MILLAS C2-1 and PONTEILLA NYLS-1, crops 2015–25, demand, pumping paths and policy acceptance, 2024 accounting, LU-4; rivers and canals (CQ5, CQ6) added 2026-11-06; missing: CQ15 (satellite rule), CQ10 (model results) |
| Gate 3 | Ontology review with the supervisor | ✅ decided by Assil 2026-11-20/21 (`docs/gate3_decisions.md`, analysis plan §14 item 23); tag `analysis-plan-v2` 2026-11-22 (local); point 17 waits for the supervisor |

Then Phase 4: the main-model decision, the twin, the arms (`docs/roadmap.md`).

---

## 7b. Completed steps (details kept for re-runs)

### ✅ Steps 10–11 and 12a (summary)
- **Step 10** (`docs/notes/step10_baselines_v2.md`):
  - dataset v2 (from 2005, all dept-66 stations)
  - LSTM tuning, the ensemble, the ablation
  - v1 results are in `results/v1/`
- **Step 11:** the Gate 2 summary (`docs/summary_gate2_results.md`).
- **Step 12a** (`docs/notes/step12a_fixes.md`):
  - the drought/recovery evaluation (`docs/analysis_plan.md`)
  - dataset v3
  - LightGBM without its own climatology (the LightGBM baseline of record)
  - Pastas WellModel
  - the equal-budget tuner with re-selection
  - the regimes
  - the knowledge-graph pre-check (`docs/kg_precheck.md`)
  - the interim v3 report (`docs/results_baselines.md`)
  - Kaggle runner (unused) and Colab runner (in use)
- **Key findings so far:**
  - no head-ordering rule (the vertical gradient flips)
  - seasonal drinking-water pumping beats flat
  - canal recharge helps the alluvium only
  - plain-wide pumping does not help, so the graph must be selective by unit
  - on v3, the ML baselines improve on Pastas in the drought by a large
    effect (median ΔNSE +0.4 to +1.0, most cluster-bootstrap intervals
    exclude 0), but **not significantly with the cluster-level test** (p_holm
    0.07–0.33; the per-well Wilcoxon gives ≤ 0.03). One exception: the tuned
    Taccari ST-GNN on drought skill (p_holm 0.013), not repeated on v4 (0.359).
    The
    remaining error is mostly a level offset in 2024–25. These results are
    exploratory: the test period informed the diagnosis
  - the last two v3 baselines (2026-10-23) beat neither the tuned LSTM nor
    the tuned distance graph: EA-LSTM drought skill 0.34, Taccari tuned 0.55
    (LSTM tuned 0.56). On left-out wells the graph models lose the least
    (drought NSE −0.40/−0.42 against LightGBM −0.75 and LSTM −1.56); the v3
    folds split twin wells, and on the v4 folds it does not hold (distance
    ST-GNN −0.98, LightGBM −0.58)
  - same unit within 5 km and a small depth difference carry co-variation
    beyond distance

### ✅ Step 6b: BD LISA V3 aquifer entities

**Done so far**
- Assil downloaded `data/raw/bdlisa/BDLISA_V3_OCC-gpkg.zip` (GeoPackage,
  169 MB).
- `src/ingest/bdlisa.py` unzips it to
  `data/raw/bdlisa/BDLISA_V3_OCC-gpkg/BDLISA_V3.gpkg` and lists the layers.

**Confirmed by the official description** (`Descriptif_donnees_BDLISA_V3.pdf`):
- `milieueh`: 1 porous, 2 fissured, 3 karstic, 4–10 mixed porosity,
  11 fractured (SANDRE nomenclature 353).
- `themeeh`: 1 alluvial, 2 sedimentary, 3 basement, 4 intensely folded,
  5 volcanic.
- `natureeh` (level 3): 5 aquifer unit, 6 semi-permeable unit, 7 impermeable
  unit. It describes the BD LISA entity, **not** its hydraulic type in the
  ontology: `671AA00`, the main aquifer, is labelled semi-permeable (§3).
- Order 1 = outcropping (the layer at the surface).
- `TABLE_GENEALOGIE` is a version changelog, not a hierarchy. Use `incluseh`
  for the hierarchy.

**Layers**

| Layer | Fields | Rows |
|---|---|---|
| `ENTITES_NIVEAU3_ORDRES` | `CodeEH`, `ordreabseh`, `ordrereleh`, `incluseh`, `milieueh`, … | 1,475 |
| `ENTITES_NIVEAU3_EXTENSION` | n/a | 568 |
| `POLYG_ELEMENTAIRES` | `codepoly` | 16,789 |
| `TABLE_PILE_ENTITES_NIV3` | `CodePoly`, `CodeEH`, `OrdRelatif` | 124,734 |
| `TME` | `codeeh`, `libelleeh`, `ordreabseh`, `niveaueh`, `incluseh`, `natureeh`, `themeeh`, `milieueh`, … | 842 |
| `TABLE_LITHOLOGIE_NIV3` | `CodeEH`, `CdLitho`, `LbLitho`, `LithoPrinc` | 900 |

Outputs used by the KG: `data/interim/bdlisa_entities_plain.csv`,
`bdlisa_overlies_plain.csv`, `bdlisa_station_stacks.csv`,
`bdlisa_vertical_pairs.csv`.

### ✅ Step 7: Gate 1 memo

`docs/memo_gate1_feasibility.md`. Its questions are now in
`docs/supervisor_questions.md`. Context for the framing question: irrigation
in the plain is about 84 % surface water (the historic Têt/Agly canals),
while drinking water is 99 % groundwater. This contradicts the subject's
"crops pump groundwater" chain.

### ✅ Step 8: Phase 1, forcings and the weekly dataset

1. **SAFRAN / SIM2** (Météo-France, data.gouv.fr, "Données changement
   climatique – SIM quotidienne"): rain, ETP, effective rain, soil-moisture
   index on the 8 km grid, cells covering dept 66.
2. **Hub'Eau hydrometrie:** daily discharge for the Têt, Agly, Réart and
   Tech.
3. **Weekly pumping:** BNPE annual volumes × usage profiles (assumption
   documented, plus a sensitivity flag).
4. **Piezometer series** extended to the latest date (incremental cache).
5. **Weekly resampling, gap masks, quality flags, SGI, splits** →
   `data/processed/dataset_v1/` (then v2, v3).

### Rebuild results (compare with section 8)

- **Piezometers.**
  - 101 stations; 43 with ≥ 8 y record and active in 2024+; **33 in the
    working set**.
  - By layer: 20 `671AA00` Pliocene (median record 35.6 y); 6 alluvium
    (`718BP01-03`, `671AB01-02`); **6** Corbières karst `681AM00`; 1
    `760AE09`.
  - 115,443 measurements over 2016–2025.
  - Plain = bbox lon 2.55–3.06, lat 42.50–42.88 (`PLAIN_BBOX` in
    `src/analysis/piezo_profile.py`, documented in `data/README.md`).
  - 19% of window values are "Non qualifié", rising to 52% in 2025.
- **RPG within 3 km** (parcel centroid rule).
  - 2023: 10,222 parcels, 14,021 ha, median 0.74 ha; vines 32% (4,511 ha),
    orchards 19%, olives 2.3%.
  - 2016: 7,914 parcels, 11,697 ha.
  - Vines are stable in hectares. The share drop is a denominator effect:
    ~2,300 ha of newly *declared* land (pasture/landes, grassland,
    orchards). Always compare hectares, not just shares.
- **BNPE, plain 2012–2023 (Mm³).**
  - Irrigation: 741 surface / 144 groundwater → 84% surface (93% if
    canal intakes count).
  - Drinking water: 3 / 475 → 99% groundwater.
  - Canal intakes ("CANAUX"): 1,245 Mm³, reported separately.
  - 2018 reporting break: boreholes declaring groundwater irrigation jump
    from 370 to 950.
  - 2023 under-reported; canal intakes falling since 2017.
- **BD LISA (Step 6b).**
  - 32/33 station entities found (`760AE09` missing).
  - 9 overlies pairs between station entities (= first run); 26 in the
    whole plain.
  - **17 vertical well pairs** ≤ 5 km (first run 13; the stack is now
    followed transitively).
  - **Head ordering: shallow above deep in only 50.5% of 17,124
    pair-weeks.** Nested C2-1/C2-2 (Têt) is downward 100%; nested BARQUA/F
    (Agly) is upward 94.5%, with seasonal flips under summer pumping.
  - 4 Pliocene wells are sometimes artesian.
  - ⇒ **no head-ordering rule**. `overlies` edges carry no sign.
- **Phase 1 dataset v1** (`data/processed/dataset_v1`, loader `src.dataset.load.load_arrays()`).
  - 47 wells (33 core), 1,135 weeks (2005–2026, model window from 2012).
  - Observed well-weeks: train 14,013 / validation 4,960 / test 9,195.
  - The test period is 43.5% IPS "très bas" and 35% not validated.
  - 141 SAFRAN cells.
  - 45 river gauges. **No usable canal flow series** (only 9 weeks of
    one canal), so the canal signal = BNPE canal-intake volumes.
  - 2,046 abstraction ouvrages, spread weekly; 2024+ imputed (v1; v3 uses
    the real 2024).
  - Pastas 2.0.0 installed and pinned.

### ✅ Step 9: Phase 2, baselines on v1

- Seasonal-naive and persistence floors; **Pastas** per well (rain, ETP and
  the weekly pumping near the well; warm-up from 2005; response-function gains
  saved as the "physics reference" for the counterfactual tests); LSTM per
  well and global EA-LSTM; **Chronos-2** zero-shot with covariates;
  distance-graph ST-GNN.
- Metrics: NSE, KGE, RMSE per well and per aquifer group; with and without
  "Non qualifié" weeks; 5 seeds for the neural models.
- **v1 references (2026-10-13), median over 33 core wells:**
  - simulation: distance-graph ST-GNN, test NSE 0.26 / RMSE 0.58 m (LSTM 0.25,
    Pastas 0.13)
  - forecast 4 wk: Chronos-2 zero-shot, 0.83; 12 wk: 0.42
- torch 2.14.1 CPU installed (`--extra-index-url
  https://download.pytorch.org/whl/cpu`).
- Findings:
  - flat drinking-water pumping makes Pastas fake the summer drop with
    evaporation
  - a canal-recharge input helps the alluvium only
  - plain-wide pumping does not help

### Specs of finished steps (kept for re-runs; the scripts implement them)

- **Hub'Eau piezometers** (`niveaux_nappes`):
  - `/stations?code_departement=66`, then `/chroniques` per `code_bss`
  - HTTP 206 means more pages: follow the `next` URL, never increment pages
    yourself
  - cache one parquet per station in `data/raw/hubeau/chroniques/`
  - working set: ≥ 8 y of record, reporting in 2024+, ≥ 50 measurements per
    year, inside `PLAIN_BBOX`
- **RPG:**
  - `https://data.geopf.fr/telechargement/resource/RPG` returns Atom XML;
    regex the names `RPG_..._R76_YYYY-01-01`, then
    `/download/RPG/{name}/{name}.7z`
  - archives may extract flat, so glob recursively
  - compare years at `CODE_GROUP` level and in hectares
- **BNPE** (`prelevements`): classify by `code_type_milieu`
  (CONT = surface, SOUT = groundwater). **Never use `code_bdlisa`**: it is
  always null.

---

## 8. Reference numbers from the first run (August 2026)

Use these to sanity-check the rebuild, not as targets.

**Hub'Eau piezometers:**
- 98 stations in dept 66; 45 with ≥8 years of record and active in 2024+.
- **34 in the working set.** The layers are unbalanced:
  - about 26 deep, in the Pliocene multilayer (BD LISA `671AA00` dominates with
    20 stations; median record 35 years)
  - about 7 shallow, in the Quaternary alluvium
  - 2 in the Corbières karst
- About 309k measurements over 2016–2025. **Correction (rebuild):** this
  was mislabelled. 33 daily stations give at most ~120k values in 10 years.
  The working set's *full* history is 303k; the 2016–2025 window is 115k.

**RPG parcels:**
- About 11,000 parcels and 15,800 ha within 3 km; median parcel 0.75 ha.
- Vines ~33% of area, orchards ~18%, olives ~2%.
- Land use stable 2016 → 2023 at group level.

**BNPE abstraction** (plain, cumulative, Mm³):

| Usage | From surface water | From groundwater |
|---|---|---|
| Irrigation | 811 | 144 |
| Drinking water | 20 | 483 |

**BD LISA:**
- 8 of 9 station entities found; `760AE09` is missing from the Occitanie
  extract.
- Vertical order, shallow to deep:
  1. recent alluvium Têt/Agly/Réart (`718BP01-03`)
  2. ancient alluvium (`671AB01-02`)
  3. Pliocene sands-clays multilayer (`671AA00`, 906 km²)
  4. Corbières limestone (`681AM00`)
  5. Côte Vermeille gneiss (`699AA01`)
- 9 distinct superposed entity pairs across 33 polygons.
- **13 vertical well pairs within 5 km.** The first run concluded that this
  makes a monotonic-drainage constraint viable. The rebuild checked the head
  ordering on these pairs and rejected it (§3).

---

## 9. Roadmap

Follow **`docs/roadmap.md`** (revised 2026-10-23). Weeks count from
2026-10-13; slide everything if the defence date differs from early June 2027.

| Phase | When | Content |
|---|---|---|
| 0–1 | ✅ done | Data foundation, dataset v1 → v3. **Gate 1** (answered 2026-10-23) |
| 2 | ✅ finishing | Baselines; EA-LSTM and Taccari running. **Gate 2** (answered 2026-10-23) |
| 3 | 26 Oct – 6 Dec | CQs, reuse, `lulcw:`, CQ2 data step, KG, SHACL(-AF), CQ tests, HeteroData; alignment experiment; satellite rule. **Gate 3** |
| 4 | 7 Dec – 31 Jan | Main model (hybrid) + black-box comparison, arms A–F, soft/hard constraints, semi-synthetic twin, shortcut tests. **Gate 4** (results frozen) |
| 5 | Feb | Explanations, faithfulness, case studies; dashboard prototype (CQ queries + map + scenario) |
| 6 | Mar – 25 Apr | Paper, submitted by the end of April 2027 |
| 7 | 26 Apr – June | Thesis (incl. alignment and text extraction chapters), transfer demo, defence |

---

## 10. Literature anchors

Verdicts on every PDF in `Articles/` and verified additions:
`docs/literature/reading_list.md`. Papers to keep in mind when writing
code or docs:
- Wu et al., *JGR: Machine Learning and Computation* 2025
  (doi:10.1029/2024JH000520) — T-GCN with several spatial-dependency
  graphs for groundwater levels, North China Plain.
- Wu et al., *WRR* 61(11) 2025 (doi:10.1029/2025WR041215) — graph Fourier
  deep learning with hydrogeological units as prior information, Yellow
  River Basin. **The closest competitor.** *(Two different Wu 2025 papers;
  both exist.)*
- Taccari et al., *Scientific Reports* 2024 (doi:10.1038/s41598-024-75385-2)
  — ST-GNN for a multi-aquifer system with pumping, river and rain nodes.
  The closest setting to ours.
- Heudorfer et al., *HESS* 2024 (doi:10.5194/hess-28-525-2024) — global
  groundwater models use static features as IDs, not semantics. Motivates
  our semantic-ablation test.
- Kirschstein & Sun, ICML 2024 (arXiv:2405.19836) — river topology gave a GNN
  no gain for discharge: "a domain graph helps" is not a safe prior.
- Collenteur et al., *Groundwater* 2019 (doi:10.1111/gwat.12925) — Pastas,
  the mandatory hydrological baseline.
- Marconato et al., NeurIPS 2023 (arXiv:2305.19951) — reasoning shortcuts.
- Ross et al., IJCAI 2017 (arXiv:1703.03717) — "Right for the right
  reasons": gradient penalties; the source of our title and soft constraints.
- OntoAligner, ESWC 2025 (arXiv:2503.21902) — ontology alignment toolkit.
- WHOW-KG, *Scientific Data* 2025 (doi:10.1038/s41597-025-04537-4) —
  network-of-ontologies pattern for water. (The PDF in `Articles/` is the
  2023 preprint.)
- Brodaric et al., *Hydrogeology Journal* 2018
  (doi:10.1007/s10040-018-1747-9) — GWML2, the groundwater data standard.
- Tripathi & Babaie, *Computers & Geosciences* 2008
  (doi:10.1016/j.cageo.2007.08.009) — a hydrogeology ontology built on SWEET.
- Grüninger & Fox 1995 (doi:10.1007/978-0-387-34847-6_3) — competency
  questions; Wiśniewski et al., *J. Web Semantics* 2019
  (doi:10.1016/j.websem.2019.100534) — CQs written as SPARQL.
- Clark et al., *WRR* 2025 (doi:10.1029/2025WR041303) — XAI for
  spatio-temporal groundwater predictions.
- Dai et al., *JGR: Machine Learning and Computation* 2025
  (doi:10.1029/2025JH000703) — deep learning in hydrogeology. Names the three
  gaps this project addresses.
