# Step 16 — v5: carrying out the Gemini Neon review (plan `docs/v5_plan.md`, phases R0–R7)

The plan, its owners and statuses live in `docs/v5_plan.md`; the session log in `SESSION_HANDOFF.md`. This note
records, step by step, what was done, why, and what to keep in mind. Earlier v5 work (2026-11-25: R0 closed, dataset
v5 built and audited, leakage recharge, the model's pieces) is in `SESSION_HANDOFF.md` and the worker reports
`results/_agents/reports/T58`–`T70`.

## 2026-11-26 — the bug audit (`docs/v5_bugs_to_fix.md`): checked, then fixed

An audit of yesterday's v5 work listed four bugs or gaps to fix before the first Colab run of Hybrid-GNN v2, and
five cleanups. Every claim was checked against the code and the data before anything changed (verdict table:
`docs/v5_plan.md` §1b). All nine items hold; one bug was larger than the audit said, and checking it found a tenth.

### What was done

1. **Imputed pumping no longer trains the pumping response (item 1).** The BNPE declarations start in 2012; the
   2005–2011 pumping is invented (each facility's later volume copied back: the plain's total is 881.5 thousand
   m³/week every year 2003–2011). Plan v3 §3.6 says invented pumping must never calibrate a pumping response. The
   first version only cut the gradient on the pre-2012 weeks. The audit found that the training-mean centre still
   let it through. Measuring it with a probe loss showed that this was only part of the leak. With an eight-year
   kernel, the 2012–2014 contributions are still partly made of 2005–2011 pumping, so the post-2012 weeks also
   calibrated the gain on invented volumes. In a toy model, multiplying the invented weeks by 100 moved the
   pumping-gain gradient by 405. The audit's own fix left 273.
   The fix splits each pumping series into a declared part and an imputed part. The imputed part's response is
   computed with "frozen" copies of the gain and kernel. The sum is the same number (convolution is linear), so
   the predictions do not change. Before 2012, the whole pumping term (contribution minus its centre) is frozen in
   the loss. After the fix the probe change is exactly 0, and the training values equal the inference values
   (3e-15).
2. **Pumping before 2003 is unknown, not zero (found while checking item 1).** Dataset v5 starts the weather in 1990
   (R1.1a) for a long warm-up, but the pumping table starts in 2003. The routing filled 1990–2002 with zeros, so
   the model saw pumping jump from 0 to its full level in January 2003. Slow kernels would have turned that jump
   into a fake rising drawdown through 2005–2011, the training years. Those weeks now take the well's training
   mean, as the canal series and the kernel's warm-up already did. Frozen v4 had the same problem for 2000–2002
   (its weather started in 2000). It stays unchanged, as a known limitation of the pre-registered result.
3. **Stage B is now a refinement of stage A (item 4).** The design (review §5, plan v3 §3.5) has two stages:
   - **A:** the graph network alone must explain why wells differ, from facts and neighbours.
   - **B:** each training well gets a small, penalised correction δ.

   The first version trained B from scratch with δ free from the first epoch. That repeats the v4 failure the
   review measured: δ soaks up the well differences, the encoder learns nothing transferable, and held-out wells
   (δ = 0) are poorly predicted. Stage B now runs the stage-A epochs first, with δ held at exactly 0. Then, for
   `--epochs-b` epochs, it trains δ only. Held-out wells therefore get exactly stage A's parameters and
   predictions. The test checks this bit for bit.
4. **Kernel bound in one place (item 5.1):** the slow kernel's shape bound n ≥ 1 moved into `src/models/kernels.py`;
   the duplicate decoder in `hybrid_gnn.py` is gone.
5. **Delegated (items 2, 3, 5.3):**
   - **T71 (neon):** the export gains aquifer-unit nodes, `monitors` and `overlies` edges and basin canal nodes,
     and the control graphs rewire every relation of arm D, including the regional and leakage recharge channels
     they missed.
   - **T72 (sol):** fixed the BSS report's stale note and ran Gate R1's dataset tests on v5. All pass.
6. **Deferred (items 5.4, 5.5):** two wording and classification fixes inside the ontology file wait for the R2.2
   module split. Editing `lulcw.ttl` now would force a full graph-release rebuild for a sentence.

### Why it matters

- **RQ1:** the pumping fix is what makes the plan's claim about pumping honest. Without it, the pumping gains of
  every v5 arm would be partly fitted to invented volumes, and the D vs C pumping contrast would carry that.
- **RQ3:** the twin's "right reasons" test asks whether the recovered pumping contribution is right. It would have
  measured a mixture of real and invented calibration.
- **R2:** the stage fix decides whether leave-wells-out transfer can work at all. Held-out wells rely entirely on
  what stage A learned from facts and the graph.

### What to keep in mind

- **The values did not change, only what each value is allowed to teach.** A v5 prediction is still computed from
  the invented 2005–2011 pumping. Those weeks still train the weather, river and canal responses. They just do not
  train the pumping response. If the invented volumes are badly wrong, the errors they cause still sit in the
  residuals of 2005–2011 and of the first years after 2012, as noise for the other drivers.
- **"Declared" is a simplification.** 2012–2017 still have ≈ 40 % imputed facility-years under BNPE's documented
  rules, and 2025–2026 are fully imputed (BNPE 2025 not published). The plan's rule cuts at 2012 only. A finer rule
  (the `imputed` flag week by week) is possible but is a plan change: raise it at the §8 decisions if wanted.
- **Stage B has a new setting, `--epochs-b`** (default 200). It joins the epochs and penalties in the validation
  tuning.

### Checks

- `PFE_DATASET=v5 python -m tests.test_hybrid_gnn`: all seven checks pass. Each check, and what it covers:
  - **3c:** imputed ×100 changes no pumping gradient (exactly 0).
  - **3d:** training values equal inference values.
  - **4c:** stage B's first phase is the stage-A fit, only δ changes after it, and held-out wells are unchanged.
  - **7:** on the real v5 export, pre-2003 pumping equals the training mean, and centring holds to < 4e-8.
- `python -m tests.test_kernels`: passes with the new bound.

## 2026-11-26 — workers' tasks, plan v3 decisions, the Colab smoke run

### What was done

- **T71 (neon)**, audit items 2 and 3:
  - The v5 export now has 50 aquifer-unit nodes, 60 `monitors` edges (unit → well) and 38 `overlies` edges (upper →
    lower unit, direct contacts), plus one canal node per river basin.
  - The control graphs E and F rewire every relation of arm D, including the regional and leakage recharge
    channels they used to miss.
  - Two follow-ups by the lead: in the controls, a well linked to several basin canals now receives their mean
    series (it used to get the last one), and the v4 Taccari baseline ignores the v5-only relations.
- **T72 (sol):** the BSS report's note; Gate R1's dataset tests pass on v5. **T73 (sol):** a v5 path for the CPU runners
  (`scripts/run_v5_cpu.sh`, `colab_cli push-cpu --dataset v5`); the v4 bundle is unchanged file for file.
- **Plan v3 §8 decisions (Assil, recommendation first, all four accepted;** `docs/analysis_plan_v3.md` §8):
  - Canal sign: ≥ 0 on the two measured canal wells. Implemented as a v5 constraint decision in the graph (T74,
    neon).
  - Pumping teaches the model only through declared facility-years: the dataset's `imputed` flag, not a date.
    Implemented the same day: each pumping input has a declared twin.
  - The twin's pass criterion: D beats C in a majority of worlds, by a sign test at 5 %.
  - CQ15: built, and used in one with/without comparison row.
- **The Colab smoke run** (TPU v5e1 runtime, 24 vCPU AMD EPYC 7B13, 0.12 compute units). Hybrid-GNN v2, stage B,
  5 + 3 epochs, seed 0, arms C and D, then D on one thread. `PFE_NO_SCORE=1`: no test-period score was computed.
  - Each run took 13–14 s in total; the fitting part took 3–4 s for 8 epochs, **≈ 0.4 s per epoch, the same on 1
    thread as on 24**. The problem is small: 64 wells × 1,925 weeks, one batched FFT per epoch.
  - A full fit (500 stage-A + 200 stage-B epochs) is therefore ≈ 5 min on one thread. A 24-vCPU runtime running
    24 single-thread fits in parallel does ≈ 280 fits per hour, so the tuning and the whole R4 matrix fit in a
    few runtime-hours.
- **Replay across machines (Gate R3 criterion):** the checkpoints saved on Colab (Python 3.13) and replayed on the
  laptop (Python 3.12, same torch 2.14.1) reproduce their saved predictions to 4.1e-6 m (arm D) and 6.3e-6 m
  (arm C), under the 1e-5 m bound.

### What to keep in mind

- The validation numbers printed by the smoke run (after 8 epochs) mean nothing: they only show the run reached
  the end. Its prediction files (`results/v5/_smoke/`) also hold test-period weeks. They are never scored, and the
  `_smoke` folder is excluded from every report.
- Fits are cheap. So the tuning can give every arm its own budget (24 trials, re-selection over 3 seeds) rather
  than tuning only arm D, which would favour it. To decide with Assil, together with the ranges.

## 2026-11-26 (afternoon) — CQ15, the tuner, the ontology modules; session end

### What was done

- **CQ15** (T76, then T79). The rule labels each parcel-year:
  - *insufficient data*: fewer than 4 valid pixels or 3 clear summer acquisitions;
  - *not applicable*: soil wetness of the parcel's weather cell above 0.5;
  - *positive*: summer NDVI ≥ 0.485, a threshold set by Otsu's method on 2017–2019 only and frozen before the
    census was looked at.

  The 2020 census check gives orchards 0.71 (in range), vines 0.13 (too high) and market gardening 0.18 (too
  low), so the verdict is **heuristic**, as CQ15's contract foresees. Each well's 2017–2019 share of
  probably irrigated land is the static fact of the with/without row. Since T79 the v5 build makes these
  files, and two runs give identical bytes.
- **Arms A and B** of Hybrid-GNN v2: facts only, no graph. **The equal-budget tuner** (T77): 24 trials per arm,
  scored on validation only, then re-selection over 3 seeds.
- **The ontology split** (T78, ontology 0.10.0). `lulcw.ttl` stays the one authored file. Each term carries the
  module it belongs to, and a generator writes the 7 modules and the EU/FR/TN profiles from it. 96.4 % of the
  terms sit in the country-agnostic core; the French register codes live only in the France profile. The graph
  release was rebuilt with 0 violations, and the exports are unchanged.
- **R2.1, Track 2 scorer** (T80): the answer format and the precision/recall scoring of the LLM extraction
  against the 32 hand-checked statements, fixed before any model is chosen or run.

### What to keep in mind

- **CQ15 "heuristic":** say "probably irrigated by a vegetation rule". It is not an irrigation map: vines are
  over-detected and vegetable plots under-detected. Four mountain wells get green alpine pastures counted as
  irrigation (their coverage is low; the 33 core wells are at ≥ 98 %).
- **Gate R1 is not yet recorded as passed.** The cold-rebuild audit with the CQ15 files still has to run (the
  commands are in `SESSION_HANDOFF.md`).

## 2026-11-26 (evening) — Assil's answers, Gate R1 passed

### What was done

- **What Assil decided before any work** (he asked for the list of what Claude needs, one item at a time):
  - Camber's command-line login renewed (a free L4 GPU for the LLM extraction and the black box).
  - Push only at the end of a session.
  - Nitrate and the Aude feasibility (optional step R1.1c) skipped: pollution stays future work.
  - Manouba from free data only (satellite, land cover, ERA5-Land weather, published aquifer maps).
  - One annotator for the AGROVOC gold set for now, and the four labelling rules (the plant; one concept covering a
    mixture; "Autre" codes as a broader match of their group; ignore the subsidy paperwork, "none" only when nothing
    is said about the land): `docs/notes/step12_ontology.md`, section "12.9 gold-set decision rules".
  - No e-mail to the professor or to SMNPR: the plan does not depend on them.
- **Gate R1 passed.** The v5 build was run again (its `meta.json` now records the CQ15 files), then the audit rebuilt
  everything in a fresh process: all 15 files byte-identical, CQ15 included. The graph release still validates.
  The gate's dataset tests pass.

### Why it matters

Gate R1 says the v5 data are fixed and reproducible from the raw downloads: every later result can be traced back
to them, and the "post-freeze weeks" of R7.1 are defined against this freeze.

### What to keep in mind

- **Caches record what they were built from.** The panel caches (`results/v5/_cache/`) store the hash of every
  dataset file, `meta.json` included, and refuse to load when one changes: after the new baseline they had to be
  rebuilt (`build_panel(refresh=True)`, same content). Any future change to `meta.json` (even its `built` date on
  another day) will trigger the same refusal: rebuild the caches, don't silence the check.
- **The AGROVOC labels are on the path to Gate R2**: the gate asks for the alignment P/R/F1 tables. Assil labels the
  40 dev codes first (the matchers are tuned on them), then the 158 eval codes.

### R2.1: the model-selection rule, fixed before any model output (Claude, 2026-11-26 evening)

- **Candidates** (checked on Hugging Face on 2026-11-26: Apache-2.0 licence, not gated, text-only causal LMs that
  `transformers` loads with `AutoModelForCausalLM`, bf16 weights within an L4's 24 GB):
  `Qwen/Qwen2.5-7B-Instruct` (7.6 B parameters; the review's proposal), `Qwen/Qwen3-8B` (8.2 B; run with
  `{"enable_thinking": false}`), `allenai/Olmo-3-7B-Instruct` (7.3 B; open training data). Each run pins the
  resolved commit (`run.json`).
- **Not candidates:** `Qwen/Qwen3.5-9B` and `mistralai/Ministral-3-8B-Instruct-2512` (vision-language architectures,
  `…ForConditionalGeneration`), `openai/gpt-oss-20b` and `ibm-granite/granite-4.0-h-small` (too large for an L4
  in bf16), `google/gemma-3-12b-it` (Gemma licence, gated).
- **Rule:** each candidate runs once on the **dev** pages (19 passages, 10 gold statements; greedy decoding, the
  frozen prompt). The model with the highest statement F1 on dev is chosen; ties broken by strict F1, then by fewer
  parse failures, then by the smaller model. Only the chosen model then runs on **eval**, once, and that score is
  the Track 2 result. Dev scores are reported for every candidate.
- **Cost:** three dev runs plus one eval run on a Colab L4 (≈ 2 units/h): about 1–1.5 units.

### R2.1 Track 1: the design, fixed before any paper is harvested (Claude, 2026-11-26 evening)

- **Papers:** the OpenAlex harvest (T86): ten fixed queries (Mediterranean groundwater, irrigation, land-use change,
  recharge, nitrate, seawater intrusion; Spain, Tunisia, Morocco named), open-access articles since 2010 with a PDF,
  English or French, round-robin selection of 30, failed downloads replaced by the next candidate in order.
- **Passages:** every page of each PDF up to its references section (`pdftotext`), at most 20 pages per paper.
- **Model:** the one chosen on Track 2's dev pages (same decoding, greedy), so Track 1 adds no model choice.
- **Answer:** cause–effect statements, one JSON object each: the driver (verbatim phrase) and its category (irrigation
  expansion, groundwater abstraction, land-use or crop change, urbanisation, drought or climate, canal irrigation or
  return flow, fertilisation, managed recharge, water policy or restriction, other), the effect (verbatim phrase) and
  its category (groundwater level, recharge, groundwater quality or nitrate, salinisation or seawater intrusion,
  streamflow, drought risk, water-use conflict, other), the polarity (increases, decreases, no effect, unclear), the
  evidence type (measured, modelled, reviewed literature, stated without evidence), the place if stated, the verbatim
  quote and the page. The exact schema and prompt are written before the first run.
- **Measure:** no gold exists, so Assil reviews every extracted statement (accept: the quote supports the driver,
  effect and polarity as extracted; reject otherwise, with a one-word reason). Reported: the acceptance rate (the
  precision of the extraction as judged), per category and per evidence type. The first **two** papers in the
  selection order are a **pilot**: the prompt and schema may be fixed after reading their outputs; they are then
  excluded from the reported rate, which covers the other 28 papers only.
- **Use:** accepted statements whose categories map to the ontology's mechanisms (e.g. groundwater abstraction →
  `lulcw:PumpingDrawdown`, canal return flow → `lulcw:CanalReturnFlow`) enter the `med-causal` module as cited
  literature hypotheses (evidence kind `lulcw:ExpertHypothesis`, DOI, quote): never as constraints of the model.

### R2.3: alignments to SAREF4WATR, ENVO and deeper SWEET (2026-11-26 evening)

**What was done.** Three vocabularies were read at versioned sources (SAREF4WATR v2.1.1, ENVO's 2026-10-23
release, SWEET's rivers, hydrological phenomena and agriculture modules), the terms we use extracted locally
(`src/kg/build_imports.py --only`), and 32 correspondences written with the two definitions compared and a
counterexample considered (`ontology/alignments/ledger.csv`): 28 asserted (6 subclass axioms, the rest SKOS
close or broad matches), 4 rejected. The reasoner gate now checks every SKOS mapping relation; it passes (50
asserted correspondences in all, 14 required subclass links hold, none of the 29 forbidden ones). EuroCrops' French
mapping (RPG code → HCAT3, by the EuroCrops authors) was pulled as the gold of a second matching experiment.

**Why this way.** A subclass link says every instance of our class *is* one of theirs, so it was asserted only where
every instance in our graph fits their definition: our monitoring stations and river gauges are SAREF4WATR monitoring
infrastructure and gauging stations; our 22 watercourses (checked one by one) are natural rivers (SAREF4WATR, ENVO);
our alluvial and karst units are aquifers in ENVO's sense (as already for GWML2). Where a known instance breaks the
definition, only a close match: some piezometers are springs, not wells; 50 canal reaches are mapped underground
(a closed conduit, not SAREF's open "channel"); a BNPE intake record can describe one installation under several
codes. Rejected correspondences are kept because they show the traps a word-matching tool falls into (a "groundwater
body" is a management unit, not "groundwater").

**What to keep in mind.**
- SWEET has no written definitions: its matches rest on names and hierarchy, so they stay close matches.
- SAREF4AGRI gives nothing yet: its "Parcel" waits for CQ15's registered-parcel class; "Crop" and "WeatherStation"
  were rejected (a register code is not a collection of plants; a reanalysis grid cell is not a sensor).
- GEMET and CORINE (Eionet) could not be reached from this network; retry before Gate R2.
- EuroCrops is CC BY-SA: it stays a separate evaluation resource, never copied into the CC BY ontology.

### R2.1 Track 2: the dev runs and the model chosen by the rule (2026-11-26 evening)

Colab L4, greedy decoding, the frozen prompt, the 19 dev passages (10 gold statements); runs in
`results/v5/extraction/<run>/` (raw answers, `config.json`, `run.json`, `score_dev.md`):

| Candidate (commit) | Predictions | Parse failures | Statement P / R / F1 | Strict F1 |
|---|---:|---:|---|---:|
| Qwen/Qwen3-8B (`b968826…`, thinking off) | 16 | 0 | 0.375 / 0.600 / **0.462** | 0.385 |
| Qwen/Qwen2.5-7B-Instruct (`a09a354…`) | 12 | 0 | 0.417 / 0.500 / 0.455 | 0.455 |
| allenai/Olmo-3-7B-Instruct (`6e5971d…`) | 0 | 1 | 0 / 0 / 0 | 0 |

By the rule fixed before any output (highest statement F1 on dev), **Qwen3-8B is chosen**; only it runs on eval.
Qwen2.5-7B was within one statement of it (and better on strict F1), which the thesis reports. OLMo-3 answered `[]`
on 18 pages and, on the long web page, produced a runaway answer that hit the 4,096-token limit (an unterminated
string): it does not follow this extraction format zero-shot. The Qwen2.5 run did not record its commit
(`resolved_revision` empty with transformers 5.19); its main branch has not changed since 2025-01-12, so it used
`a09a354…`; later runs pass the commit explicitly (`EXTRACT_REVISION`).

### R2.1 Track 1: amendment of the download rule (Assil, 2026-11-26 ≈ 19:40, before any model read a paper)

The scripted download obtained only 12 of the 30 papers selected by the round-robin rule: MDPI, Springer, Wiley and
Elsevier refuse scripted requests, so the replacement rule was filling the set with the next works from the few hosts
that allow them (6 replacements downloaded, 11 more failed before the run was stopped). That would bias the set
towards those publishers. **Decided by Assil:** the paper set is exactly the 30 works the rule selected (orders 1–30
of `configs/track1_papers.csv`); he downloads the 18 the script could not, through his university's access, into
`data/raw/openalex/2026-11-26/pdf/<OpenAlex id>.pdf`; the replacement rule is withdrawn. The replacement PDFs stay
on disk, outside the set. The CSV is updated after his downloads (status, size and SHA-256 of every file; a reason
"downloaded by hand, university access"). No model output existed at the time of this change.

### R2.1 Track 2: the eval result (2026-11-26 ≈ 19:46, scored once with the frozen prompt and model)

Qwen3-8B (`b968826…`, thinking off) on the 47 eval passages (22 gold statements): 102 predictions, 0 parse
failures; **statement precision 0.069, recall 0.318, F1 0.113; strict F1 0.065** (7 matched, 4 strict); matched-pair
accuracy: mechanism 0.86, direction 0.57, hedging 0.71, method 0.71, subject 0.14 (`results/v5/extraction/
qwen3_8b_eval/score_eval.md`). Far below dev (0.462): the model over-produces on the long BRGM pages and misses most
rows of the FRDG351 water-body table (11 eval statements on one page).

**Caveat to settle before reporting:** the 32 gold statements were curated as evidence for the knowledge graph, not
as an exhaustive annotation of every page, so an unmatched prediction may be a true statement the gold lacks; the
precision is then a lower bound. Next step: judge a fixed sample of the 95 unmatched predictions (e.g. every
fifth, by index) against the source page and report the share that are true statements beside the scores. The
scores above stay the pre-specified result.
- **Done the same evening:** Assil downloaded 14 of the 18 by hand (moved from `~/Documents` to the PDF folder under
  their OpenAlex names; size and SHA-256 recorded). The other 4 (orders 6, 17, 21, 26) could not be obtained by hand
  either, so, at his request, each was replaced by the original rule (the next downloaded work in the round-robin
  order: orders 35, 36, 37, 42). The set is 30 papers: 12 scripted, 14 by hand, 4 replacements; the other downloaded
  replacements are marked `outside_set`. Pilot = orders 1 and 2, as fixed.

### R2.1 Track 2: the sample check of unmatched predictions — rule fixed before judging (Claude, 2026-11-26 ≈ 23:05)

Why: the gold was curated as graph evidence, not as an exhaustive annotation, so an unmatched prediction can be a true
statement the gold lacks; the eval precision (0.069) is then a lower bound. The check estimates how much.
- **Sample (mechanical):** the valid unmatched predictions listed in `results/v5/extraction/qwen3_8b_eval/score_eval.md`
  (zero-based indices, 95 items), in increasing index order; every fifth, starting with the first (positions 0, 5,
  …, 90): 19 predictions (indices 1, 6, 11, …, 90, 96).
- **Judge:** Claude (the lead), against the source page (`data/interim/extraction_passages_track2.jsonl`), one verdict
  each: **supported** (the page states this exchange: mechanism and direction as extracted, about the named unit or
  watercourse; codes may be incomplete, none wrong); **partly** (an exchange of that mechanism is stated, but the
  direction or a code is wrong, or the quote is general background rather than a statement about a named unit or
  reach); **not supported** (no such statement on the page). Assil can review every verdict in the sheet.
- **Report:** counts per verdict, the supported share with its Wilson 95 % interval, and the implied precision range
  (matched + supported share × 95 unmatched, over 102). The pre-specified scores stay the result; this is a reading
  aid, labelled as Claude's judgement.

**Result of the sample check (Claude's judgement, 2026-11-26 ≈ 23:10; sheet `configs/track2_sample_check.csv`, one
reason per verdict).** Of the 19 sampled unmatched
predictions: **3 supported** (one an exact duplicate of another on the same page, so 2 distinct statements the gold
lacks), **6 partly** (the right exchange on the page but a wrong direction or code, or a methodological or
cross-reference sentence), **10 not supported**. A decision taken while judging, stated here: a duplicate is
supported on content but adds no statement, so the implied precision uses the 2 distinct ones.
- Supported share 2/19 = 0.105 (Wilson 95 % [0.029, 0.314]): **implied precision ≈ 0.17 [0.10, 0.36]** instead of the
  scored 0.069. Counting "partly" as true too: 9/19 = 0.47 [0.27, 0.68], implied precision ≈ 0.51 [0.32, 0.71]
  (generous: those carry wrong fields).
- **Pattern:** half of the 10 unsupported predictions (6, 75, 80, 90, 96) are exchanges **between two aquifers**
  (Quaternary ↔ Pliocene leakage) forced into `RiverExchange`; the schema has no leakage mechanism, and the model
  maps any "échange" onto the two it has. The others: canal water that never reaches groundwater (canal returns to the
  river, outflows to other sectors: 21, 65, 70), a table row with the wrong mechanism (48), the running title (85).
- **Reading:** the gold's non-exhaustiveness explains part of the gap (precision 0.07 → about 0.17), not most of it:
  the main error is a category confusion. Track 1's schema (driver → effect) can express a leakage statement (pumping
  in the Pliocene → leakage from the Quaternary) but has no category of its own for it (it falls under `other`): the
  pilot review should look at how the model handles such statements before the main run. The pre-specified Track 2
  scores stay the result.

### R2.2: CQ15 in the graph (T85) and why validation went from 9 to 82 minutes (Claude, 2026-11-26 night)

**What was done (T85, neon; reviewed by Claude).** Ontology 0.11.0 (39 terms: 6 `lulc`, 33 `eo`): registered parcels,
parcel–zone overlaps, Sentinel-2 summer NDVI observations with their quality counts, SIM2 summer soil wetness, the
probable-irrigation rule as a `DerivationRule` whose thresholds are read from `irrigation_s2_rule.json` (validity
`HeuristicRule`, from the 2020 census check), the 650 zone-season shares of all 65 wells, and the parcel-seasons of the
two LU-6 zones only (13,260). The SHACL-AF rule (order 70) derives the 13,260 classifications inside the graph; they
equal T76's Python statuses one for one (`test_kg_rules` 8, `test_cq`). Graph: facts 471,653 → 771,662 triples,
rule outputs +119,340. Every graph suite passed on the lead's rerun (logs `results/logs/t85_review_*.log`).

**The slowdown and its cause.** Rules 252 → 648 s, validation 551 → 4,905 s. A per-shape profile on the release graph
stopped after 15 min inside one check, `IrrigationClassificationKeyShape`'s completeness query:
`FILTER NOT EXISTS { ?c lulcw:classifiedParcel ?p ; lulcw:seasonYear ?y ; lulcw:derivationRule $this }`.
`apply_rules.fast_sparql` orders a block's patterns knowing only `$this` as bound; inside NOT EXISTS the outer `?p`
and `?y` are bound at run time but unknown to the ordering, so `?c lulcw:derivationRule $this` (one "free" variable)
runs first and scans all 13,260 classifications of the rule for each of the 13,260 observations. Synthetic benchmark
(`scripts/diag_bench_not_exists.py`): 12.5 s for 500 parcel-seasons, 40.9 s for 1,000 (quadratic); a runtime-aware
ordering by number of unbound terms does not help (both patterns have one unbound term; only their selectivity
differs). **Fix (to apply at the start of the next session, before T88's rebuild):** write the block as
`FILTER NOT EXISTS { ?c lulcw:classifiedParcel ?p ; lulcw:seasonYear ?y ; lulcw:derivationRule ?rule . FILTER (?rule
= $this) }` — 13,260 parcel-seasons in 9.2 s, same violations found. The other CQ15 shapes are SHACL Core or
subject-bound and stay fast. The rule's soil-wetness OPTIONAL costs about 40 lookups per parcel-season (not
quadratic); where the remaining +400 s of rule time goes is to measure with `scripts/diag_profile_rules.py`.

**What to keep in mind.** Inside NOT EXISTS / OPTIONAL / EXISTS, never write `$this` or a hub constant in a pattern:
bind a fresh variable and compare it in a FILTER, and write first the pattern that uses an outer variable (rule added
to the T88 brief). Open ontology points from T85, assigned to T88: `lulcw:cropCode`'s domain (now used on parcels too)
and the `eo` module's description.

## 2026-11-27 — graph speed, the persisted store, the matchers' first run, CLC, reuse

### What was done
- **CQ15 validation fix applied** (`c7cf39a`): the completeness check of `IrrigationClassificationKeyShape` binds the
  rule to `?rule` and compares it in a FILTER inside its NOT EXISTS. Checked end to end with pySHACL and the real
  shapes file on a synthetic graph: the 3 planted gaps are found at 300 and at 3,000 parcel-seasons (2.2 s, 9.8 s).
- **Rule profile** (`scripts/diag_profile_rules.py`, log `results/logs/diag_profile_rules_2026-11-27.log`): the
  rules took 645 s, the CQ15 rule (order 70) 429 s of them. Timing the rule piece by piece on a 300-parcel-season
  sample (`scripts/diag_cq15_rule_parts.py`) put 8.2 of its 8.7 s in the soil-wetness OPTIONAL. That block compared
  fresh variables to the outer ones in a FILTER (`?scell = ?cell && ?syear = ?year`), so rdflib ran the nested
  OPTIONAL and evaluated the FILTER for each of the 40 soil-wetness observations, for every parcel-season (27 ms
  each). Rewriting it with a FILTER on the property instead was slower (74 s); folding the parcel's cell into the
  same OPTIONAL and joining on `?cell` and `?year` inside the patterns let rdflib prune while matching: 1.5 s on the
  sample. On the full v5 facts: **615 s → 89 s, the same 119,340 triples** (`scripts/diag_cq15_rule_rewrite.py`,
  old rule from git HEAD, new from the working tree). A parcel without a matched cell still gets no soil wetness
  (negative control on the sample: the same triples as the old rule).
- **Persisted store** (`src/kg/store.py`, `tests/test_store.py`, 7 checks): the release's facts and rule outputs in a
  disk-backed, read-only pyoxigraph store `data/processed/kg/store_<dataset>/`, rebuilt only when the release
  manifest changes (its SHA-256 is recorded), swapped in atomically, locked against two builders. `kg_store()` now
  returns it (same two files, same default graph, so the same answers); `persisted=False` keeps the old in-memory
  path. **CQ timing** (`src/kg/cq_timing.py` → `docs/cq_timing_v5.md`): runs the CQ data checks of
  `tests/test_cq.py` on the store with every `ask` timed by query file; exits 1 if a query's slowest call reaches
  1 s (Gate R2). To run after the release rebuild.
- **T92** (sol) reviewed and committed: the matchers. First Colab run (`hcat`, L4): all three steps failed at
  import: OntoAligner imports pykeen, whose optimizer registry, built from the loaded classes, met bitsandbytes'
  Adam and Adagrad next to torch's (`RegistrationNameConflict`). bitsandbytes is an OntoAligner dependency used only
  by its 8-bit LLM loader, which `align_match` avoids: the step now uninstalls it in the session. Second run: fuzzy
  done; retrieval refused by T92's own commit check, because sentence-transformers 5 leaves
  `config._commit_hash` empty: BGE-M3 is now loaded from `huggingface_hub.snapshot_download` at the pinned commit
  (the snapshot folder is named by the resolved commit). `scripts/colab_pull.py` now copies alignment runs.
- **Fuzzy floor** (OntoAligner `SimpleFuzzySMLightweight`, RapidFuzz on the label strings, French source against
  English HCAT names): strict P = R = F1 = **0.135 on dev** (5/37), **0.110 on eval** (16/146); area-weighted on
  eval 0.248. As the brief expected, a floor.
- **T93** (sol) reviewed and committed: `src/kg/reuse_report.py` → `docs/ontology_reuse_tn.md`. At ontology 0.12.0
  (T88 in progress): 535 of 551 terms (97.1 %) are usable in Tunisia unchanged; the 16 others are French register
  codes (14) and the EU water-body code (2). But only 65 of 82 validation shapes, 7 of 17 rule shapes and 14 of 40
  CQ queries are reusable unchanged, because they match on `bdlisaCode`, `bssCode`, `bnpeCode`, `rpgEdition` or
  `bdCarthageCode`.
- **CORINE Land Cover** (R2.3): the Eionet CLC vocabulary has labels but no definitions, and `land.copernicus.eu`
  refused every connection; the official guideline pages of the eight agricultural classes came from Internet
  Archive copies (logged in `data/README.md`). From their definitions, `configs/lu_clc.csv`: vine and olive
  closeMatch 221 and 223; orchards, citrus and nuts broadMatch 222 (CLC 222 lists orchards, citrus species and nut
  crops); the annual classes relatedMatch 211, and also 212 when usually or partly irrigated; grassland relatedMatch
  231; no_crop and unmapped none. sol → **T94** wires it into the graph like HILUCS.
- **GEMET** candidates read in GEMET 4.2.3 (handoff, item 3 of "Next"); notably GEMET's "groundwater extraction"
  (3781) is defined as over-extraction, so it is a rejected-row example, and "water abstraction" (15394) the target.
- **Manouba**: besides Ferchichi et al. 2017, a search found an HAL record of a paper on the recharge areas of this
  aquifer (Saidi et al. 2017, *Environmental Earth Sciences*; DOI given by the search as 10.1007/s12665-017-6840-1,
  **not yet verified**); HAL blocks scripts (bot protection): on Assil's list.

### Why it matters
- The graph is rebuilt after every ontology change: rules went from about 11 to about 4 minutes and validation from
  82 back to about 10, so a release costs about 20 minutes instead of 100.
- Gate R2 asks every CQ query to answer in under 1 s on a persisted store; the store and the timing script make that
  a measured number.
- CLC classifies arable land by irrigation infrastructure, not by crop (drip-irrigated vegetables are 211, not
  212). A crop class therefore cannot say "irrigated land" in CLC's sense: the relatedMatch rows say so honestly, and
  this is one more reason CQ15 (irrigation from Sentinel-2) stays a separate, heuristic concept.
- The reuse report shows where the ontology is still French in practice: not in its vocabulary, but in the rules
  and queries that identify things by their French register codes.

### What to keep in mind
- In SPARQL for rdflib (rules and shapes): join on the outer variables **inside** the patterns of an OPTIONAL, not
  through a FILTER over fresh variables (same lesson as the NOT EXISTS fix: rdflib evaluates such a block once per
  outer row, and a FILTER only prunes after the block has run).
- The country-neutral refactor of rules and queries (identify wells, units and facilities by node or by a generic
  identifier, not by French codes) would raise the reuse numbers; it changes derived IRIs, so it needs the equality
  tests and exports updated: a design decision for Assil, not done.

### R2.4: the Manouba transfer, what free data can carry (proposal for Assil, 2026-11-27; nothing decided)

Checked in Earth Engine under Assil's project the same day: ERA5-Land monthly (`ECMWF/ERA5_LAND/MONTHLY_AGGR`, 1950-02
→ 2026-10), ESA WorldCover v200 (2021, one image), Sentinel-2 L2A harmonised (98 summer scenes of 2024 over a box west
of Tunis). Proposed minimal Manouba graph, all from the same ontology:
1. **Extent:** the aquifer's outline digitised from a published map (Ferchichi et al. 2017; or Saidi et al. 2017, see
   above), stored with its figure reference (`configs/manouba_extent.geojson`); nothing is pulled before it exists.
2. **Unit:** one hydrogeological unit typed by the written mapping rule from the paper's description.
3. **Weather:** the ERA5-Land 0.1° cells over the extent as `lulcw:WeatherCell`s, monthly rain, actual and potential
   evaporation, top-layer soil water, 1990–2025. `lulcw:EffectiveRainfall`'s definition names SIM2; it would be made
   country-neutral (rain minus actual evapotranspiration of a land-surface reanalysis: SIM2 in France, ERA5-Land
   elsewhere), as the v5 plan's claim C5 asks for definitions whose French source is only an example.
4. **Land cover:** WorldCover class areas per cell inside the extent (a land-cover area observation and the WorldCover
   classes as SKOS concepts aligned to CLC and HILUCS: core terms, not a Tunisian profile, since WorldCover is global).
5. **CQ15 unchanged:** the probable-irrigation rule needs only a feature with an identifier, a summer NDVI
   observation and a matched weather cell; Tunisia has no open parcel register, so the features would be 100 m blocks
   of WorldCover cropland (not "registered parcels": a generic land-unit class). The NDVI threshold frozen on
   Roussillon 2017–2019 is transferred as it is; the soil-wetness test needs ERA5-Land's top-layer water turned into a
   wetness index with the soil parameters ECMWF documents (to check at the source before use). No irrigation data
   exist there to validate it: the rule stays a heuristic, reported qualitatively.
6. **What it cannot carry:** wells and abstraction registers (no open data; the SAVE Water proposal's 979 wells are not
   published): every well-level CQ answers `unknown` for Manouba, as the answer contract requires.
7. **Reuse:** `python -m src.kg.reuse_report --kg <manouba graph>` gives the share of the terms the Manouba graph uses
   that come unchanged from the core.

### 2026-11-27 (end of session): the rebuild, and why the disk store is not the default

- **Release rebuilt** (`bash scripts/rebuild_release.sh v5 results/logs/rebuild_2026-11-27`): facts 771,701 triples
  (+39: the CLC correspondences), rules 421 s (288,075 triples added; the workers' tests competed for the CPU),
  validation 690 s (82 minutes before the CQ15 fix), no violation; release 2026-11-27T15:51:51Z. Against the previous
  release's rule outputs: the same 288,189 triples except 1,206 numbers that differ by at most 8.6e-16 (relative;
  SPARQL summation order: crop-class areas, cell weights, outcrop areas and lengths) and 20 version stamps; no CQ15
  classification differs (`results/logs/rebuild_2026-11-27/rule_outputs_vs_previous.txt`). Exports: nodes and arm C
  byte-identical for the three policies; `edges_D.parquet` changed bytes in all three (the recharge weights come from
  those sums); its content is checked by `tests.test_export` (D's edges = pandas rules on the source tables).
  **Lesson:** copy the export folders before a rebuild, to compare contents and not only bytes.
- **Disk store vs memory** (measured on the release above, one well, NYLS-1): most CQ queries take milliseconds on
  both, but `cq02_candidates` 3.47 s on the read-only RocksDB store against 0.56 s in memory, `cq08_status` 2.51 s
  against 0.96 s, `cq08_influences` 0.76 s against 0.34 s. With `kg_store()` returning the disk store, the CQ data
  checks ran for more than 12 minutes without finishing their first block, so `kg_store()` is back to an in-memory
  store by default (parsing costs ≈ 12 s); `persisted_store()` stays for interactive use (the dashboard's console
  opens it at once), and `src.kg.cq_timing --store memory|disk` measures either. Gate R2's "< 1 s per query" is
  therefore a query-optimisation task for `cq02_candidates` and `cq08_status` (already near or above 1 s in memory),
  not a storage choice.

### 2026-11-28: the AGROVOC matchers, run blind; the Gate R2 split

- Assil split Gate R2 (R3 starts once the Roussillon criteria pass; the Manouba graph, the AGROVOC scores and Track 1
  in parallel) and declined the country-neutral rewrite of the rules and queries (`docs/gate_r2_checklist.md`,
  "Decisions").
- The three matchers ran on AGROVOC on Colab L4 before any gold label (0 of 198 labelled): fuzzy, BGE-M3 retrieval
  (top 10) and Qwen3-8B (198 answers, 1 parse failure); 17 minutes, ≈ 0.7 units. The first launch lost the kernel
  connection before the launcher ran (`colab exec`: "Connection was lost" at its first `execute_code`); the stuck
  client was killed by PID and the same job pushed again on the same session. L4 assignments failed with "Service
  Unavailable" for ≈ 30 minutes first. Hashes and the gold set's state: `docs/alignment_agrovoc_blind_v5.md`.
- The university VPN (`Univ-Manouba`) cannot connect: OpenVPN's UDP 1194 gets EHOSTUNREACH and `ping` gets
  "Destination Host Unreachable" from 196.203.126.129, a router in the university's own address block, so the server
  is offline on the university side (as on 2026-11-26). Ferchichi 2017 is not open access (Crossref: Springer's
  text-mining licence only); Assil will get both Manouba papers from his professor.

### 2026-11-28, evening: the first Hybrid-GNN v2 tuning blew up; the cause and the fix

**What was done.** The tuning of the four main arms (A–D, 24 trials each, then the 3-seed re-selection; plan v3 §3
point 7) ran on a Colab TPU v5e1 runtime (24 CPUs) from 14:51 to 16:17 UTC (5,151 s). The CPU importer did not copy
tuning folders (it copied prediction runs, twin runs and `_smoke` only); `scripts/kaggle_cpu.py` now copies
`*_tuning` folders holding `best.json` or `study.db`, the rule of the GPU importer (test in `test_kaggle_runner`).

**What it found.** About half of the fits had blown up: a validation median NSE below zero in 12 (A), 12 (B), 22 (C)
and 21 (D) of 24 trials, many below −1,000, with training losses up to 1e6 (a converged fit ends near 0.5). The rule
still chose a winner per arm (A 0.447, B 0.492, C 0.198, D 0.558, 3-seed means on the validation period), but C's
winner held on one seed in three (0.04 / 0.40 / 0.16) and its runner-up blew up on two seeds (0.43 / −294,353 /
−20 million). Kept like that, D could win the twin's test (Gate R3) because C crashes, not because of the knowledge.

**Why** (`src/analysis/detached_pumping_check.py`, data only, no fit). The pumping-reliability rule (plan v3 §3.6,
2026-11-26) detached the imputed part of every pumping stress from the gradients. 72–75 % of the stress is imputed:
the 2005–2011 back-fill and the 2018-break back-fill, both constant facility levels. After 2012 the declared part,
convolved with a long kernel, ramps up while the memory of the imputed years ramps down, and the two ramps are
mirror images (their sum is almost flat). The gradient sees only the declared ramp, so the gain it converges to has
a denominator Σw(D − D̄)(D − D̄ + I − Ī) near or below zero: for a long kernel, cov/var ≤ −1 for 8–13 wells per arm and
channel (median −0.75 to −0.88), so there is no finite target. A short kernel is safe (median −0.02 to −0.31), which
is why a trial blew up or not depending on the memory its kernels drifted to, and so on the seed.

**Decided by Assil** (AskUserQuestion, the recommended option each time; plan v3 §9): find the cause, fix it and
re-tune all four arms; flatten invented years and train normally; stop the black-box tuning until a cheaper set-up
is found. The fix (`hybrid_gnn.flat_imputed_pumping`, `--imputed-pumping flat`, the new default): for training,
each well's imputed part is flat within every calendar year (the same as flattening every facility-year before the
fixed-weight routing), and the model trains with ordinary gradients; predictions, centres and saved outputs keep the
dataset's values. `test_hybrid_gnn` 3f checks it (annual totals kept, flat within years, declared weeks untouched,
within-year reshuffles invisible, losses identical to ordinary training on the flat inputs); the old mode stays as
`--imputed-pumping hidden`, and a config saved before the amendment reads as "hidden". The first tuning moved to
`results/v5/_superseded/hidden_2026-11-28/` (kept, never used); `twin_v2.load_settings` refuses tuned settings
without `imputed_pumping`.

**The black box.** The Hetero-STGNN tuning on an L4 took 50 and 22 minutes for its first two trials (GPU at 100 %):
about 35 hours and 80 units for C and D, before any 10-seed fit. Assil stopped it. The session itself had already
vanished from Colab while his answer was pending (the two trials were on the runtime's disk, so they were lost);
nothing was billing. Next: profile one fit, try mixed precision and smaller settings, then a cost estimate for him.

**What to consider.** A "safe" gradient trick can make an objective inconsistent: the optimiser follows a field that
is not the gradient of the loss it reports. The check that caught it needs no fit (the closed-form target of the
modified gradient), so it belongs before any long tuning.

**The check of the fix** (Colab TPU v5e1, 20:57–21:13 UTC, ≈ 1 unit; `docs/hgnn_diag_2026-11-28.md`, made by
`src/analysis/hgnn_diag_report.py`). The 14 trial-seeds re-run in the old mode gave the tuning's values to the last
digit (−20,261,573.671 again for arm C, trial 16, seed 2), so the blow-ups are deterministic, not bad luck on the
machine; 9 of 14 blew up, with pumping gains of 10⁴–10⁶ sd units. In the new mode none blew up: validation median NSE
0.50–0.62, final training losses 0.28–0.40. The former blow-ups are now among the best fits (arm D, trial 21: 0.613;
arm C, trial 20: 0.616), and arm C's former winner is stable across seeds (0.565, 0.526, 0.528). Some high-learning-
rate arm C fits still show a passing spike of the training loss (up to 73) that the cosine schedule absorbs; arms A,
B and D stay below 1.8. Arm D's former winner moved from 0.553 to 0.517: the comparison of the arms waits for the
re-tune, which started on the same runtime at 21:17 UTC.

**The re-tune, stopped for the night** (Assil, ≈ 23:00 local: continue tomorrow). Pulled at 22:06 UTC after 48 min:
94 of its 96 trials finished and **none blew up** (worst validation median NSE 0.38; best single-seed A 0.593, B 0.656,
C 0.653, D 0.651); arm B's last two trials and every arm's 3-seed re-selection remain, and resume from the pulled
journals. Single-seed scores are not the selection: the re-selection decides.

**The black box's timing** (L4, `results/v5/_diag/hstgnn_profile/NVIDIA_L4.json`): arm C at the heaviest setting
(hidden 64, receptive field 156) took 4.57 s per step on all 1,925 weeks and 3.06 s with the 1990–2001 weeks cropped
(−33 %, peak memory 14.8 → 10.0 GB), with the scored weeks unchanged up to 9e-5 (GPU TF32 rounding). The run then
stopped at its first bf16 variant: the graph convolution's sparse matrix product has no BFloat16 kernel on CUDA, so
mixed precision needs a float32 island around it. The crop alone brings the 24-trial budgets of C and D from about
35 h to about 23 h on an L4; the rest of the estimate waits for the bf16 and no-checkpointing timings.

## 2026-12-03 — the re-tune finished in parallel, OOPS!, the twin's runner, the R4 plan

### What was done (morning)
- **The re-tune resumed in parallel** (commit `9b924a8`). The tuner used to refit a stopped run's interrupted trials
  and the six re-selection fits one after the other in its launcher process (about 1.6 h for arm B with 20 of 24 CPUs
  idle). Now they go to the same pool of worker processes as the trials (each prepares its data once). The journal,
  the budget, the cache and the choice are the same; the study's identity (the model's parser defaults) did not
  change, so the stopped journals resumed. Colab `dg` (TPU v5e1, 3.43 units/h) from 11:22 UTC.
- **OOPS! rescan** of lulcw 0.13.0 (Gate R2 criterion 2, deferred on 2026-11-28 while the service answered 503): no
  critical pitfall; two new findings with verdicts (`configs/oops_verdicts.csv`): P30 on two reused classes (not ours)
  and P32, two lulcw classes sharing an English label with SAREF4WATR (accepted: close matches in the ledger).
- **The twin's runner** (`70a81b0`): a slice world used to fit its four slices one after the other (36 fits, ≈ 7 h on
  10 of 24 CPUs); now every (cell, world) is its own one-thread process in one pool, the base cell (Gate R3) first.
- **What a v5 fit costs** (from the re-tune's journals): 0.65–0.90 s per epoch with 24 fits side by side, so 10–17 min
  per seed fit, about 20 times v4's. **R4 run plan** `docs/v5_runs.md`: a v4-like matrix is ≈ 3,070 seed fits
  (≈ 85 units); a lean one ≈ 800 (≈ 22–26 units). Decision for Assil.
- **Ladder rung 1 on v5 data**: v4's frozen response model gets pumping and canal = 0 for every week of 1990–2002
  (the record starts in 2003); its 312-week kernel would carry that false step into training. Plan v3 §9 item 3: rung
  1 treats those weeks as unknown (the well's training mean), as Hybrid-GNN v2 does (task T104).
- R4 code that needs no scope decision: the leave-wells-out assembly of Hybrid-GNN runs (T102), the queue reads the
  v5 runner (`7a77d4d`), the locked R4 framework in `run_v5_cpu.sh` with its first block (`e4e8c73`), the tuning report
  (T101), the Gate R3 checklist (`docs/gate_r3_checklist.md`).

### Why it matters
The twin decides Gate R3, and the twin needs the tuned settings, so the tuning was the critical path; running its
leftovers in parallel saved about an hour of runtime. The cost per fit decides how much of the R4 matrix is
affordable: the full v4-like design would use most of the remaining units, so the scope is Assil's choice.

### What to keep in mind
- A fit's time on a loaded 24-vCPU runtime (0.65–0.9 s per epoch) is about twice the smoke run's (0.4 s on an idle
  one): plan costs with the loaded number.
- A dry run must never start a fit: the v5 runner refuses any non-R4 step under `P5_DRYRUN=1`.

### The re-tune's result (2026-12-03, 11:48 UTC)
**No trial blew up** (0 of 96; worst 0.382), against about half in the first tuning: the flat imputed pumping fixed the
cause. Winners, mean validation median NSE over seeds 0–2: A 0.591, B 0.632, C 0.641, D 0.640 (`docs/hgnn_tuning_v5.md`).
On validation, facts help (B − A ≈ +0.04) and the graph arms are a little above B, but **C and D tie** (0.641 vs
0.640): what the knowledge graph's edges add over the distance graph is not visible in accuracy at this stage, which
the twin and the R4 contrasts will measure properly. These are validation scores of the selection, not results: the
pre-specified contrasts (plan v3 §5) are on the test period with 10 seeds and the cluster test. One re-checked
candidate was unstable on one seed (D, trial 9: 0.635, 0.023, 0.576), a reminder of why selection uses 3 seeds.

### The black box re-timed (2026-12-03, Colab L4, 13:03–13:16 UTC; `results/v5/_diag/hstgnn_profile/NVIDIA_L4.json`)
Seconds per optimiser step, arm C, heaviest setting (hidden 64, receptive field 156) / typical (32, 104): as before 4.58
/ 2.04; **weeks cropped 3.11 / 1.33** (−32 to −35 %, exact on every needed week); **+ bf16 2.43 / 1.03** (a further −21 %,
losses after 11 steps within 0.003 of float32); without gradient checkpointing the heaviest setting runs out of the L4's
22 GB (typical: 0.84 s with bf16, peak 10.5 GB). Arm D costs about 10 % more than C. Over the tuner's 3 × 3 grid of
(hidden, receptive field), cropped float32 costs 0.60–3.09 s per step, roughly proportional to the width. **Cost
model** (mean 450 epochs per trial, uniform over the grid, bf16 with checkpointing, 1 min of preparation per fit, L4 at
2.73 units/h): a trial ≈ 10–11 min (was 22–50); the full plan (24 trials per arm, 3-seed re-selection, R1 with 5 seeds
for C and D) ≈ **12.5 L4-hours ≈ 34 units**; without width 64 ≈ 8.6 h ≈ 23 units. The run settings and the scope go to
Assil (plan v3 §9 item 2).

## 2026-12-05 — the twin v2 rerun, sturdier Colab and Kaggle plumbing, explanation and dashboard code

### What was done
- **The twin v2 of 2026-12-03 was lost.** It finished all 70 worlds (`kaggle_cpu_run.py exit 0` at 16:50 UTC), then
  waited for its final pull; the session that was to pull it had ended, the local `colab exec` lost its connection at
  17:56 UTC and Colab deleted the runtime with its files (≈ 18 units for nothing). Rerun from HEAD on 2026-12-05 from
  17:37 UTC (Assil: "Rerun now"), with a **watcher that does not depend on any Claude session**
  (`scripts/colab_watch.sh` under `systemd-run --user` and `systemd-inhibit`, sleep and lid suspend blocked): it pulls
  every 15 min (partial results arrive as worlds finish), stops the session after the final pull, and force-stops after
  10 h.
- **Colab CLI 0.8.0 → 0.8.1** (0.8.0 got HTTP 403 on every `colab ssh`); `colab_cli up` accepts 0.8.1's exit 1 for an
  unknown session; uploads are retried (the 64 MB bundle timed out twice before it went through); one `colab` command
  at a time across sessions and processes (a global lock), so several sessions and watchers can run together in R4.
- **Kaggle for v5, first real use:** the wheel dataset `pfe-wheels-cp313-v5` (69 wheels, 468 MB); the first preflight
  failed because Kaggle's dataset upload drops "+" from file names (`torch-2.14.1+cpu` → `torch-2.14.1cpu`, which pip
  refuses); the kernel now links such wheels back under their real name (test_kaggle_runner check 14). Preflight pushed
  again.
- **Committed after review:** T108 (Kaggle v5 code), T110 (explanations of Hybrid-GNN v2 runs, CQ10 result graph), T111
  (black-box explanations: Integrated Gradients, relation occlusion, GNNExplainer's objective, fidelity, deletion curves,
  randomisation checks), T112 (dashboard: skeleton, map, query console). Under way: T113 (black-box pumping label fix),
  T114 (what-if engine, next for Neon), T115 (dashboard explanations tab).
- **Decided by Assil:** the black-box tuning waits for Gate R3 (plan v3 §9 item 2b). R4 launch sheet in
  `docs/v5_runs.md` §7 (dry-run counts: Colab 620 seed fits ≈ 17 units; Kaggle 220 ≈ 10.5 h).

### Why it matters
- A finished run is worth nothing until it is on the laptop: the pull must not depend on a chat session staying open.
- Gate R3 needs the twin; R4's ≈ 840 fits are split over Colab and Kaggle, so both paths had to work before the gate,
  not after it.
- The explanation and dashboard code is written and tested now, on toy models, the smoke run and validation windows,
  so that R5 and R6 can start as soon as R4's runs exist.

### What to keep in mind
- **Captum 0.9.0's `riemann_trapezoid`** gives step weights that sum to (n − 1)/n (0.75 at 4 steps: checked), a bias
  of 1/n even on a linear function; the black box's Integrated Gradients use Captum's default Gauss–Legendre rule.
- **PyG's GNNExplainer cannot reach `TemporalGraphConv`** (its sparse fast path skips `propagate`): the black box's
  GNNExplainer is the same objective written on the edge weights, with PyG's default coefficients; checked against
  relation occlusion to 1e-6 m.
- In the black box, unattributed pumping is not a separate input: it is the `pumping_unattributed` relation. Its
  facility inputs must be grouped per target well (attributed / unattributed / indirect), not all called
  "attributed" (T113).
- The black box is strictly causal with an exact receptive field: Integrated Gradients on the window
  `[t0 − rf + 1, t1]` equal those on the full record to 4e-11 m and run ≈ 13 times faster.

### Gate R3's twin: the verdict (2026-12-05, base cell complete at 20:47 UTC; `docs/results_twin_v5.md`)
- **Result.** In 30 made-up worlds whose true pumping effect is known, arm D (the knowledge graph's links) recovered the
  pumping part of the head better than arm C (the distance links) in **all 30** (needed: at least 20; one-sided sign test
  p = 9.3e-10). Median pumping-contribution error (in units of each well's head variability): C 0.335, **D 0.229**, the
  oracle T (the true links) 0.218. D's answer also varies less between starts (seed spread 0.007, C 0.017). Settings: the
  tuned ones of 2026-12-03 (not a pilot).
- **Accuracy barely moves:** drought log RMSE ratio D/C −0.035 [−0.093, +0.037] (about 3.5 % lower error, interval
  across 0); NSE C 0.45, D 0.49, T 0.52. **The −20 % pumping test:** all three arms get the direction right in every well
  (the hard signs guarantee it), but the size is much closer with D (relative error C 0.83, D 0.55, T 0.35).
- **Reading.** This is the "right for the right reasons" pattern: the graph's precise links change little in how well the
  head is fitted, but a lot in whether the model attributes the head's movement to the right cause. It repeats v4's twin
  finding (D better than C in 82 % of worlds under converged pooling) more strongly with Hybrid-GNN v2.
- **What the twin cannot show.** Its truth graph is D's own links, perturbed (10 % false attributed links, 30 % of true
  pumping carried by unattributed links), so it shows that the model can use a mostly right graph, not that D's graph is
  right for the real aquifer. Whether the knowledge helps on real data is R4's question.
- **Gate R3 passes** (criteria 1–4, `docs/gate_r3_checklist.md`). The descriptive slices (π 0.1, π 0.5, independent
  timing, G) are read in the next section.

### The twin's slices (2026-12-05, complete at 22:04 UTC, pulled 22:10 UTC; `docs/results_twin_v5.md`, "Descriptive slices")
Descriptive only: 10 worlds each, not part of Gate R3's sign test (plan v3 §7.1 point 3). Cells are medians over worlds
(the report gives the intervals); the error is the pumping-contribution error of §7.1 point 5, in units of each well's
head variability.

| cell | D < C | error C | error D | error T (oracle) | log RMSE D/C | −20 % test, rel. error C / D / T |
|---|---:|---:|---:|---:|---:|---|
| base (π 0.3; 30 worlds, the criterion) | 30 of 30 | 0.335 | 0.229 | 0.218 | −0.035 [−0.093, +0.037] | 0.83 / 0.55 / 0.35 |
| π 0.1 (weak pumping) | 10 of 10 | 0.203 | 0.153 | 0.151 | −0.024 [−0.036, +0.008] | 0.78 / 0.61 / 0.50 |
| π 0.5 (strong pumping) | 10 of 10 | 0.436 | 0.273 | 0.251 | −0.015 [−0.095, +0.062] | 0.82 / 0.50 / 0.27 |
| independent timing | 10 of 10 | 0.346 | 0.229 | 0.225 | −0.025 [−0.066, +0.022] | 0.79 / 0.54 / 0.33 |
| G (the truth's recharge, river and canal edges are C's) | 9 of 10 | 0.382 | 0.358 | 0.360 | +0.008 [−0.043, +0.066] | 0.82 / 0.73 / 0.67 |

- **Pumping strength.** D stays below C in every world and next to the oracle, and the gap grows with the pumping signal
  (C − D: 0.050 at π 0.1, 0.106 at π 0.3, 0.163 at π 0.5). A stronger pumping signal raises every arm's error in these
  units, so compare the arms within a row, not the rows.
- **Independent timing** gives the base cell's numbers (D 0.229 in both; C 0.346 against 0.335). D's advantage does not
  come from pumping following the climatic deficit within the year (the identifiability caveat of CLAUDE.md §3): C and D
  see the same timing and differ only in which facilities are routed to which well, and that routing is what separates
  them.
- **Slice G is the limit.** When the truth's recharge, river and canal edges are C's, D's own edges for those mechanisms
  are wrong. Its pumping margin almost vanishes (0.358 against 0.382, still 9 of 10 worlds), it fits the heads slightly
  worse than C (NSE 0.43 against 0.46; log RMSE D/C +0.008), and every arm's −20 % error rises. The oracle T, which has
  the true edges here, does no better than D (0.360). These runs do not separate two readings: pumping may be harder to
  separate from a recharge built on C's edges whatever the routing, or T's settings (D's, tuned on D's edges, §7.1 point
  4) may not suit C's recharge edges. Either way the claim stays conditional: D's right reasons need the graph to be right
  about the other mechanisms too, and the twin cannot check that for the real aquifer.
- **Realised pumping share** in G is 0.283, against about 0.21 elsewhere. The dial sets the pumping contribution's own
  variance, and the realised share is taken of the summed clean signal, which depends on how the channels co-vary (here,
  with a recharge built on C's edges).
- Every arm gets the direction of the −20 % response right in every well of every slice (1.0), and the sign-violation
  rate is 0 everywhere, as the hard signs require. D's seed spread stays at 0.007–0.010.
- **For the paper:** the base cell carries the claim; the π slices are its dose–response, independent timing rules out
  the timing confound, and G is the stated limit.
- **Cost:** base and slices together ran on one TPU v5e1 runtime from 17:37 to 22:04 UTC. The watcher pulled at 22:10 and
  stopped the session; the balance went from 118.65 to 102.93 units (≈ 15.7 used; ≈ 18 expected).

## 2026-12-07 — R4 launched: Kaggle running, the Colab TPU and L4 waiting for capacity

### What was done
- **R4 started** (planned for the morning of 2026-12-06; it slipped one day). Kaggle kernel `pfe-v5-cpu` version 3 runs the
  blocks that need no Colab: `p5_K_ref` (Kaggle's own D and C references), `p5_M3` (the control graphs), `p5_M5` (pump-link
  policies), `p5_M6` (sensitivity rows) and `p5_L` (the ladder), 220 seed fits on 4 CPUs, budget 11 h; the queue resumes if
  the budget stops it.
- **The Colab TPU v5e1 answered HTTP 503** ("capacity temporarily unavailable") from 18:0x UTC. Rather than wait at the
  keyboard, a small launcher (`scripts/colab_launch_retry.sh`, run detached with `systemd-run`) retries `colab_cli up`
  every 5 minutes, then pushes the job and becomes the watcher. One attempt takes up to 10 minutes before Colab answers.
- **Four fixes found while preparing the push** (each tested, committed before any run started):
  1. the v5 CPU bundle lacked the frozen baseline selections, `configs/phase5_contrasts.json` (read by the remote RQ2
     choice) and the daily SAFRAN files (read by the Pastas reference): the CPU baselines and the M4 choice would have
     failed on the runtime (`2fb494a`);
  2. a second queue step (`p5_queue2`), so the TPU session runs M1, M2, M4a, then chooses the soft strength on validation
     (`p5_M4_select`), then M4b, then the CPU baselines, all on one runtime: no second TPU allocation while TPUs are
     scarce, no upload of gigabytes of state, and the hard side of RQ2 (M2's D) shares the runtime with its soft side;
  3. the watcher's interim pulls no longer copy the per-seed contributions (`--interim-exclude`); the final pull still
     takes everything. A v5 seed leaves ≈ 5 MB (contributions 3.2 MB): every 15-minute snapshot of the whole session would
     have copied up to 2.4 GB again and kept two copies on disk;
  4. the GPU bundle now carries the panels' identity records, so the GPU runtime checks its cached features against the
     dataset (`091fccf`); and `push-gpu` accepts a bundle pinned in the session's folder, because the workers' edits to
     `src/` made the clean bundle look "stale" to its date test (`599a22a`).
- **Gate R4 checklist** (`docs/gate_r4_checklist.md`), written before any result: complete seeds, support and bands
  (`arms_report`), zero wrong signs on hard runs (`rq2_signs_v5`, T122), every checkpoint replayable within 1e-5 m
  (`replay_check_v5`, T123).
- **T110's doubts settled (no change):** `average_forcing` keeps `lulcw:TrainingSeasonalMean` (its label, "an average year
  at the same time", fits both readings; a separate individual would need an ontology release during R4); `startSdM` 0.0
  only on one-seed runs, which R4 does not have (10 seeds); the withheld notices and the window SGI (mean of the monthly
  SGI, classified with the frozen bounds) stay; the smoke run's canal-slot drift cannot affect R4, whose runs are built
  against the current export.

### Why it matters
- The two sides of every contrast run on one machine type: M1, M2 and M4 on the TPU (one session), the controls, policies,
  sensitivities and ladder on Kaggle with Kaggle's own D and C references.
- Nothing in R4 is scored before its runs are complete: the gate's three checks come first, then the contrasts.

### What to keep in mind
- **The CPU bundle is built when the push happens**, from the working tree, so it may contain the workers' unreviewed
  edits to files the fits never import (`src/explain/`, `tests/`, new `src/analysis/` reports). The exact code that ran is
  the bundle kept in `results/_colab_cli/r4a/`.
- **The black box waits** for T120 (bf16 for the tuning, as costed; the tuning's crop, precision and chunk forwarded to
  its finals), then the full search space on an L4 after R4's Colab part (plan v3 §9 item 2c; ≈ 34 units with 5 R1 seeds).

### First real checkpoints replayed on the laptop (2026-12-07, ≈ 19:40 UTC; Gate R4 criterion 3, early look)
The first interim pull of `r4m2` brought six finished seeds of `p5_M2_D_r1_lwo` (folds 0–2, seeds 0–1). Replayed on the laptop
with `scripts/replay_check_v5.py` (`results/logs/replay_check_v5_early_2026-12-07.csv`), the rebuilt predictions differ from the
saved ones by **1.0–1.4 × 10⁻⁵ m** (one seed at 9.998 × 10⁻⁶ m, five just above the gate's 1 × 10⁻⁵ m). Same torch (2.14.1+cpu)
on both machines. Per well (fold 0, seed 1; scratch diagnosis): the largest difference in model units is 1–5 × 10⁻⁶ (a few
dozen float32 rounding steps at |z| ≈ 1); in metres it is that times the well's sd, so the largest values sit at the wells
with the largest sd (ROBOUL sd 5.9 m: 1.4 × 10⁻⁵ m; PZSTGL 9.4 m: 1.0 × 10⁻⁵ m). This is float32 arithmetic on a different CPU
(Colab high-mem AMD EPYC 7B12 against the laptop), not a fault: a real fault shows in centimetres or more (the smoke run's
canal-slot drift was 0.567 m). The smoke run had replayed at 4–6 × 10⁻⁶ m across machines; the tolerance in metres is tight
for wells with a large sd. The gate's treatment of this goes to Assil.

## 2026-12-08 — R4 overnight: an ssh outage without losses; Gate R4's integrity checks on the first complete runs

### What was done
- **Colab ssh outage, ≈ 22:10–23:05 UTC on 12-07.** Every local `colab exec` client lost its connection ("Connection was
  lost") and each watcher's pull failed twice (exit 255, then 1). Checked directly at 23:08 UTC: the three high-mem
  runtimes still existed, their runners were alive, and their keep-alive cells were still running (the kernel process still
  held the launcher cell's two handles on `launch.out`). Since `colab_cli pull` decides "final" from the remote runner, not
  from the local exec client, the watchers' logic was intact; their next pulls (23:29–23:37 UTC) succeeded. Nothing to redo.
- **The GPU baselines are in:** `r4g`'s final pull (21:59 UTC) imported the 18 runs (LSTM, distance ST-GNN, Taccari finals
  and regimes, Chronos-2 ×3) into `results/v5/`; its watcher stopped the L4.
- **Gate R4 criterion 2, early look** (16 runs complete at the 23:29–23:37 UTC pulls: M1's A on R1/f25/f50; M2's C on
  R1/f25/f50/LWO/refit and D on R1/f25/LWO; M4a's none, soft λ 1/10/100 on R1 and none's LWO):
  `src.analysis.rq2_signs_v5` found **0 wrong-signed gains on every hard-constrained run** (arms A, C, D; R1, R2, R3), exit
  0, 212 s. The unconstrained and soft runs' violation rates (RQ2, descriptive) are in `docs/rq2_signs_v5.md`; they are read
  with all the runs, after the gate. The full check reruns on every run when R4 is complete.
- **Gate R4 criterion 3, early look** (the same 16 runs: 28 folders, 280 seeds; `scripts.replay_check_v5 --tol 1e-4
  --workers 2`, 193 s, `results/logs/replay_check_v5_early_2026-12-08.csv`): **280 of 280 seeds replay on the laptop within
  1e-4 m** (plan v3 §9 item 9, another CPU than Colab's AMD EPYC 7B12); median of the per-seed largest difference 1.7e-5 m,
  largest **8.2e-5 m** (`p5_M2_C_r1_refit`; C's runs 2.6–8.2e-5 m, D's 1.6–3.6e-5 m). Contributions were not compared:
  the interim pulls leave them on Colab; the final pulls bring them and the full check compares them too.
  **To keep in mind:** the margin is narrow (the largest seed sits at 0.82 of the tolerance, 6 times the 1.4e-5 m of the
  first look on 12-07). In model units these are 1e-6 to 1e-5 (float32 rounding through the 1,925-week recursion,
  multiplied by the well's sd, up to 9.4 m), not a fault: a fault shows in centimetres (the smoke run's canal-slot drift was
  0.567 m). If the full check finds a seed above 1e-4 m, the criterion fails by its letter and the treatment goes to
  Assil, with the differences in model units beside the metres; the tolerance is not changed after seeing the results.

## 2026-12-14 — R4 complete on a new desktop; Gate R4

### What was done
- **A new machine.** The project now runs on a desktop: Intel Core i5-10400F (6 cores, 12 threads), 15 GB RAM, an NVIDIA RTX
  2060 (6 GB), no battery; same home folder, virtual environment (torch 2.14.1+cpu), Colab CLI, Kaggle, herdr and agy. Assil:
  the RTX 2060 may run things that are quick; workers are agy only.
- **What the stop of 12-08 left.** `r4m2` (M2, then the CPU baselines), `r4m4` (M4a → `p5_M4_select` → M4b) and `r4g` (GPU
  baselines) had finished and been pulled and stopped by their watchers. `r4m1` (M1) was pulled at 03:05 UTC on 12-08 with 218
  of 220 fits done; from 03:35 UTC every pull failed (Colab ssh exit 1–2) until the watcher's 10-hour deadline, and the runtime
  was gone: seed 9 of `p5_M1_B_r2` and `p5_M1_B_r3` (the two fits running at the last pull) were lost, with M1's per-seed
  contributions (interim pulls leave them on Colab; the replay rebuilds them). The black box `r4bb` started at 09:42 UTC on
  12-08, after the four units ended, and ran 7 of arm C's 24 trials (best validation median NSE 0.599: hidden 32, receptive
  field 156); its last pull was at 11:14 UTC and it ended with the laptop (≈ 2.4 L4-hours used). Kaggle version 3 stopped at its
  11-hour budget (04:57 UTC on 12-08) with K_ref, M3, M5 and M6 complete and the ladder at L1, L2 (10 seeds), L3 (8 of 10), L4
  and L5 (none). Colab balance 88.39 units at 01:27 UTC on 12-08, 81.93 on 12-14.
- **M1 completed.** Re-pushed to `r4m1` (same name, so its state was restored; same CPU model, AMD EPYC 7B12; the model's code
  is unchanged since the launch: `git diff 52d9740 HEAD -- src/models src/dataset src/kg` is empty, and every seed is cached
  under a fingerprint of its settings and inputs, which would have stopped the run on any change). The queue skipped the 218
  cached fits in ≈ 2 minutes and fitted the two seeds (13:03–13:14 UTC); the watcher's final pull imported them and stopped the
  session (≈ 0.1 units).
- **Kaggle version 3 pulled.** The CLI downloads a kernel's output one file at a time at ≈ 5 s per file whatever its size
  (69 files in 16 minutes); `kaggle_cpu pull` now lists 200 files a page and fetches them 16 at a time (1,219 files, 1.02 GB in
  ≈ 7 minutes). **Kaggle version 4** (pushed 13:21 UTC): the ladder's remaining 22 fits (L3's two seeds, L4, L5), then
  `replay_check`; the runner now logs its CPU model (version 3's was not recorded).
- **The black box resumed, not restarted.** `colab_cli push-gpu --restore DIR` unpacks a folder laid out like
  `/content/persist` on the runtime before the job starts; the GPU runner copies it into its results, and the tuner resumes from
  the journal (trial 7, RUNNING at the last pull, is re-run with its sampled settings). The first attempt sent the archive to
  `/content/input`, which only CPU runtimes have; fixed. Relaunched on an L4 at 13:25 UTC with the bundle pinned on 12-07 (md5
  654bbf32…, the code of the first 7 trials).
- **T128** (the dashboard's what-if tab, neon) reviewed and committed: 13 of 13 dashboard checks in 80.7 s on the desktop.
- **Gate R4, criterion 1** (`docs/results_arms_v5.md`): every planned run of M1, M2 and M4 has 10 of 10 seeds, every M3 control
  graph 5 of 5; 0 support mismatches between the two sides of every contrast; same-arm bands computed. Pending: the ladder's
  L3–L5 only (not primary). ✅
- **Gate R4, criterion 2** (`docs/rq2_signs_v5.md`): 64 complete runs, **0 wrong-signed gains on every hard-constrained run**.
  Skipped with reasons: ladder rung 1 (v4's response model: no Hybrid-GNN v2 gain table; the tool stopped on it at first and
  now skips it) and L3–L5 (incomplete). ✅
- **Gate R4, criterion 3, across CPUs** (the desktop is another CPU than every R4 machine): all 190 Kaggle seeds within
  8.5 × 10⁻⁶ m; 590 of the 600 Colab seeds within 1 × 10⁻⁴ m (median of the per-seed largest gap 1.6 × 10⁻⁵ m; the refit runs
  are larger: median 6.3 × 10⁻⁵ m); **10 seeds of M1's two refit runs at 1.1–5.3 × 10⁻⁴ m**, each concentrated at one well
  (BSS003FATM/X in arm A, 10963X0090/CARRIE in arm B; up to 1.2 × 10⁻⁴ in model units, median over all cells 4 × 10⁻⁷). A
  replay repeated on the desktop is bit-identical. By plan v3 §9 item 9's letter, the criterion fails for those 10 seeds; as the
  12-08 note fixed in advance, the treatment went to Assil: **plan v3 §9 item 10** (the recommended option): each seed is judged
  on the machine type that made it, at 1 × 10⁻⁵ m, with the cross-CPU gaps reported beside the verdict. Colab session `r4rp`
  (AMD EPYC 7B12, step `replay_check`, all 620 Colab seeds, contributions left out to cut the upload to 0.9 GB) launched at
  13:19 UTC; Kaggle's own replay runs after the ladder in version 4.
- **Criterion 3 on the machine type that made the checkpoints** (plan v3 §9 item 10): on `r4rp` (Colab high-mem, AMD EPYC
  7B12), **all 620 Colab seeds of M1, M2 and M4 replay with a largest difference of 0.000 m** (limit 1 × 10⁻⁵ m; 62 folders,
  111 s; `results/v5/_diag/replay_check/replay_check_v5_colab_7B12.csv`): the checkpoints are complete, and the desktop's gaps
  come only from the CPU change. Two false starts first: the local `colab exec` client lost its connection during its first
  setup command, before the launcher cell ran (the runtime stayed idle with nothing started; the stuck client was stopped by
  PID and the same launcher re-run on the files already uploaded); then the step failed with "No module named
  scripts.replay_check_v5" because the CPU bundle did not carry the script (fixed in `kaggle_cpu.bundle`, test added; only the
  77 MB bundle was uploaded again, the 0.9 GB state stayed on the runtime). Kaggle version 4 was pushed before that fix, so its
  own `replay_check` step will fail the same way: its 22 ladder seeds are replayed on the desktop after the pull instead.
- **Gate R4 passed** (`docs/gate_r4_checklist.md`, "Verdict"): criteria 1–3 met, criterion 3 in its same-machine form with the
  cross-CPU gaps reported beside it. The ladder's last runs get criteria 2 and 3 when they arrive.
- **R4.4 reports:** `docs/results_v4_v5.md` regenerated; the v5 figures and the baseline reports regenerated (below).

### The reading of R4 (exploratory: v5 was designed after seeing v4's test scores, plan v3 §0 point 2)
Every number below is a drought-period (test) result of the 33 core wells, the median log(RMSE a / RMSE b) with its
cluster-bootstrap interval (`docs/results_arms_v5.md`, `reports/figures/phase5_contrasts_v5.png`); negative favours a.
- **Knowledge as facts (B vs A: static KG features, no graph):** no gain. In R1 B is *worse* than A in all three pumping
  reconstructions (+0.12 [0.02, 0.51], +0.09 [0.02, 0.51], +0.11 [0.03, 0.51]: about 10 % more RMSE; intervals exclude 0, Holm
  p 0.11–0.26, so "undecided" by the rule); median drought NSE A −0.67, B −1.09 (both poor). In the other regimes the sign
  varies (R2 +0.05, 25 % data −0.07, 50 % data +0.05, refit +0.16), every interval across 0.
- **Knowledge as structure (D vs C: the KG graph vs the distance graph, same facts):** no detectable difference in R1
  (+0.03 [−0.11, 0.09]; reconstructions 2 and 3 alike), median drought NSE D 0.12, C 0.16. On **left-out wells (R2) D is worse
  than C** (+0.15 [0.01, 0.27], Holm p 0.12: undecided by the rule, but the interval excludes 0); 25 % data +0.04 [0.004, 0.06];
  50 % data and refit across 0.
- **Graph controls (M3, R1, 5 seeds per draw):** D is not detectably better than any control: degree-preserving rewires (median
  over draws −0.0002), distance rewires (−0.002), random graphs (+0.003) or the complete graph (+0.017); every draw "no effect
  of interest" or "undecided". In v4, D beat the random graphs; in v5 it does not.
- **Sign rules (RQ2):** hard rules cost no detectable accuracy (hard vs none: +0.006 [−0.02, 0.08], +0.016, +0.013 across the
  reconstructions; R2 +0.006 [−0.02, 0.03]: "no effect of interest" or "undecided" within ±0.08), and soft penalties none either
  (soft λ = 100 vs none: "no effect of interest" in all three R1 reconstructions). But **without rules the model gets the
  physics wrong at the same accuracy**: in the unconstrained runs, 18–39 % of the active recharge responses (well × seed) have
  the wrong sign (more rain, lower head), 18–53 % of the pumping responses (more pumping, higher head), 34–45 % of the
  unattributed pumping and 50 % of the constrained canal responses (`docs/rq2_signs_v5.md`); the soft penalty (λ = 100, chosen
  on validation) leaves 9–34 % (R1); the hard rules leave none, by construction (criterion 2).
- **Sensitivities (exploratory):** D vs C stays undecided under the confident-only and the all-links pump policies; a free canal
  sign, the CQ15 irrigated share and the bounded residual each change nothing ("no effect of interest", |effect| ≤ 0.003).
- **Against the baselines on v5 (`docs/results_baselines_v5.md`, median drought NSE of the 33 core wells):** Pastas reference
  −0.35, LightGBM 0.04, Taccari ST-GNN 0.02, distance ST-GNN 0.09, LSTM 0.22; the hybrid's graph arms D 0.12 and C 0.16 sit
  inside that range, the arms without a graph below it (A −0.67, B −1.09). SGI drought classes: `docs/results_hydro_v5.md`
  (baselines only).
- **v4 → v5 (descriptive, `docs/results_v4_v5.md`):** the graph arms improved (R1 drought NSE C −0.19 → 0.16, D 0.01 → 0.12;
  left-out wells D −1.88 → −0.84, C −1.21 → −0.34); the arms without a graph got worse (A −0.09 → −0.67, B −0.20 → −1.09).

**In plain words.** As in v4, the knowledge graph does not make the model more accurate in the drought: neither the facts nor
the graph's links beat their controls, and on wells the model never saw, the knowledge graph's links do somewhat worse than
plain distance. What the knowledge does buy is **physically correct reasons at no cost in accuracy**: a model left free reaches
the same accuracy while a third or more of its rain and pumping responses point the wrong way; with the ontology's sign rules,
none do, and the twin (Gate R3) showed that with the knowledge graph's links the model recovers the true pumping contribution
better than with distance links (30 of 30 worlds). This supports the title's question with a qualified answer: right for the
right reasons, yes; more accurate, no.

### R5 started: the pre-registered case studies (2026-12-14)
`PFE_DATASET=v5 python -m src.explain.case_studies --allow-test-period` on the main model `p5_M2_D_r1` and its siblings `_r2`,
`_r3` (plan v3 §9 item 7; 2 min 41 s on the desktop, replay only): 30 flagship reports, 9 rule-selected sample wells, 3 what-if
mitigations, 36 output-space sensitivities, English and French, CQ10 facts validated by SHACL (`docs/case_studies_v5/`, 195
files). First look at the headline case: NYLS-1, summer 2024 against summer 2023, simulated change −0.60 ± 0.03 m, credited to
the recharge proxy (−0.63 m, sign agreement 100 %, qualified: under half of the weeks strictly validated); pumping on the
graph's links −0.001 m and unattributed pumping +0.03 m, both withheld (under 0.05 m). Observed summer means: 2023 51.46 m NGF,
2024 50.46 m (−1.00 m), 2025 50.08 m: the seasonal mean fell, in the model's direction, so the BRGM-documented local rise in
summer 2024 after reduced abstraction is not visible at this scale; whether the model's pumping channel misses a shorter or
more local signal is the question for the case's reading (the routed pumping at NYLS-1 in 2023 against 2024, and the
`pliocene_dw_cut15_2024` mitigation).

### Stop of 2026-12-14 (≈ 15:45 local): the black box paused on purpose
Assil closed the PC. The black box's `colab exec` client runs on it, so the runtime would have died with it (as on 12-08) and lost
everything after the last pull: the watcher was stopped, a last pull taken (arm C: 12 complete trials, trial 12 running; best
validation median NSE 0.599, hidden 32, receptive field 156), the journal copied to the restore folder and the session stopped
(balance 78.30 units). The next session resumes it with `push-gpu --restore` (`SESSION_HANDOFF.md`). Kaggle version 4 (ladder
L3–L5) runs on Kaggle independently.

## 2026-12-17 — the ladder's last runs; R5's case studies read; the explanation benchmark started

### What was done
- **Back on the laptop** (Intel Core i3-7020U, 4 threads, 11 GB; the battery reads 0 %, so it runs on mains only). The black
  box `r4bb` was relaunched with the command of 12-14 (`colab-launch-r4bb3`, pinned bundle md5 654bbf32…, restore folder with
  arm C's 12 trials); Colab had no L4 at the first tries (the launcher retries every 5 min, up to 6 h).
- **Kaggle version 4 pulled** (it had finished on 12-14 at 15:13 UTC, in under 2 hours): `p5_L3_r1`, `p5_L4_r1`, `p5_L5_r1`
  complete with 10 seeds each. Its own `replay_check` step failed as expected ("unknown step": the bundle predates the fix).
- **Replay of the ladder's 30 seeds on the laptop:** all pass, largest difference **8.5 × 10⁻⁶ m** (`results/logs/
  replay_check_v5_ladder.csv`): below the same-machine tolerance of 1 × 10⁻⁵ m on another CPU, so plan v3 §9 item 10's
  Kaggle replay adds nothing and was not run.
- **Plan v3 §9 item 11** (R5.3's runs, windows and reading rules) written and committed before any R5.3 number; T130 (neon)
  builds and runs the hybrid half.

### The ablation ladder, complete (R4.2; descriptive, plan v3 §4)
`docs/results_arms_v5.md` (regenerated 2026-12-17, no pending run): each rung against the previous one, R1, drought, median
per-well log(RMSE later / RMSE earlier) with its cluster-bootstrap interval (negative: the added ingredient helped); the
same-arm bands (seed noise) are about ±0.005. Rung 2 (centring and sd-scaled gains) +0.030 [−0.015, +0.113]; rung 3 (three
recharge channels and basin canals) −0.049 [−0.171, +0.040]; rung 4 (soil bucket and two-component kernels) −0.016 [−0.116,
+0.0005]; rung 5 (pumping reliability and split regularisation) −0.005 [−0.027, +0.024]; rung 6 (the graph-network
encoder: the main model) −0.062 [−0.146, +0.002]; rung 7 (bounded residual, M6) no effect of interest. In plain words: the
largest single step is the graph encoder (about 6 % less error in the drought), then the recharge channels (about 5 %);
every interval reaches zero, so none is a clear result, but each is many times the seed noise. The encoder's step is not
specific to the knowledge graph's links (D vs C in M2: no detectable difference). Gate R4's criteria for the ladder: 2 met
(`docs/rq2_signs_v5.md`: L3–L5 have no wrong-signed gain on a constrained channel), 3 met (30 of 30 seeds within 8.5e-6 m).

### The reading of R5's case studies (exploratory: test windows; v5 was designed after seeing v4's test scores)
Sources: `docs/case_studies_v5/` (the pre-registered list, plan v3 §9 item 7) and, beyond that list and labelled so, a
year-to-year decomposition of the Pliocene core wells and the learned river gains (`results/v5/_diag/r5_reading/`:
`pliocene_decomp_yoy.csv`, `river_gains_p5_M2_D_r1.csv`). All contributions are the main model `p5_M2_D_r1`'s (10 seeds).
- **NYLS-1 (flagship a).** Summer 2024 against summer 2023: simulated −0.60 m, observed −1.00 m; the model credits the
  recharge proxy (−0.63 m) and nothing to pumping (attributed −0.001 m, unattributed +0.03 m, both withheld as small). That
  near-zero is what its inputs say: the declared drinking-water pumping on its nine graph links was flat (850 → 841 thousand
  m³). Plain-wide, groundwater drinking water fell between 2022 and 2023 (37.4 → 34.3 Mm³, `docs/feedback.md`), not between
  2023 and 2024 (34.4). NYLS-1 itself shows no local rise: it fell steadily from 52.3 m NGF (January 2023) to 50.2 m
  (December 2024); its summer drawdown shrinks every year (spring mean minus summer minimum 1.56 m in 2021, then 1.09, 0.80,
  0.63, 0.49 m in 2025). Against the average year the model credits −0.51 m to the **unattributed** pumping nearby: the
  declared groundwater irrigation within 5 km rose from ≈ 1.3 Mm³/yr (2005–2016, partly imputed) to 1.55 (2019) and 2.32 Mm³
  (2024). That statement is provisional by the framing (no irrigation volume passes the main pump policy; CLAUDE.md §3) and
  confounded with the drought years. The −15 % drinking-water cut of mitigation (i) moves NYLS-1 by +0.006 m (largest +0.06 m,
  at BSS004CDDH/X): the model's responses to the pumping on its links are small.
- **C2-1 (flagship c).** 2023 against 2022: simulated −0.94 m, observed −1.41 m; canal −0.48, recharge −0.30, river −0.17 m,
  all accepted, every week strictly validated, the canal and river signs constrained at this well. The Têt's summer canal
  volume fell from 91 to 56 Mm³; mitigation (ii) (the Têt's 2023 diversions at their 2022 level) gives +0.34 m [+0.33, +0.34]
  at C2-1. Limits: the spring level was already 2.4 m lower in 2023 than in 2022 before the canal season (100.66 against
  103.04 m NGF), and the observed head rose 2.16 m from June to September 2023 where the simulated one rose 0.44 m: the model
  gets the summer mean's change, not the within-summer dynamics (the canal series is an annual total spread by the deficit).
- **The 2023 drop (flagship b).** Karst: simulated group median −2.27 m (recharge −1.08, river −1.18), observed median anomaly
  against 2005–2019 −3.55 m: right direction. The river credit there (e.g. PZSTGL −5.60 m from the Agly at Estagel, an
  "on outcrop" link with a learned positive gain) is a co-variation more than a cause: in a karst the low-flow discharge is
  largely the aquifer's own outflow. Pliocene: simulated median −0.16 m; observed −0.39 m against 2005–2019 and **−0.02 m
  against 2022**: the deep Pliocene barely moved in the drought's worst summer, and 8 of 19 wells rose by 0.2–0.6 m (BAR3,
  BAR4, F3N4, F3, TOR3, PHARE, FIGUER, F1N4), the local rises the BRGM bulletin of 16 September 2024 puts down to reduced
  abstraction. (Observed medians with the suspect placeholder weeks masked: PD5 has no 2023 summer.)
- **A likely shortcut, found by the explanations (exploratory).** The model reproduces those 2023 changes across the Pliocene
  wells (correlation of observed and simulated 2023-against-2022 changes 0.94; 5 of the 8 rises simulated as rises above
  0.1 m: BAR3, BAR4, TOR3, F1N4, PHARE; a sixth simulated rise at F, whose observed level was flat), but credits those rises
  mainly to the **river channel** (+0.16 to +0.54 m; +1.18 m at F) and little to pumping (+0.06 to +0.12 m, right sign). At
  those six wells the learned river gain is **negative in all 10 seeds** (less discharge, higher head). The gauge of BAR3,
  BAR4, TOR3 and F (and one of F1N4's two) is the Agly at Estagel, which almost dried up in 2023 (annual mean 0.03 m³/s
  against 2.13 in 2022; summer 0.08 against 0.68, the 2005–2019 summer mean being 0.84): far outside anything in training.
  (PHARE's gauge, Y047403001 on the Têt, has no record from October 2021 to September 2022, so its 2023-against-2022 river
  credit compares 2023 with gap-filled 2022 weeks.) No hydraulic path lets a river's stage lower a head (a losing river feeds the
  aquifer more, a gaining one drains it less, when its stage is higher), so a negative response means the model uses the
  discharge as a proxy for something else: plausibly the regulated summer releases that go with irrigation demand, or simply
  "a drought year". Of the 33 modelled wells with a river edge (a 34th, BSS003IGLM/X, is not a well of the run), 10
  respond negatively in every seed (8 over cover, 2 on outcrop), 22 positively, 1 is mixed (tables:
  `docs/r5_river_shortcut_v5.md`, from `src/analysis/r5_river_shortcut.py`); the export constrains the river sign at 3 wells only (the sign-eligible links, Gate 3), the others
  carry an unknown sign. In 2024 the same channel swings the other way (F3 −1.04, SABIRO −0.90, F +0.93 m): the model misses
  the 2024 local rises at F3 (+1.37 m observed), SABIRO (+0.53) and PONT (+0.41), where the declared pumping on their links
  did not fall. It gets the 2024 rise at F3N4 (simulated +0.38, observed +0.36) through the pumping on its links (+0.31 m;
  −10 % declared), the one case where the pumping channel carries a local rise; at C2-2 (+0.22 / +0.54) it gets the
  direction through the river (+0.20 m), while the −25 % declared on its links gives +0.001 m (its learned pumping gain is
  near zero). The sample's worst Pliocene well (F, drought NSE −10.4) shows it too: river +0.92 m against recharge −0.87 m, the
  seeds agreeing on the total's sign only 30 % of the time.
- **Mitigation (iii)** (20 ha of orchard to vines at Millas): at most +0.01 m, as expected for that area.

**In plain words.** Where the ontology fixes the direction of a response (recharge, pumping, and the canal and river at C2-1)
the model's reasons are physically sound, and the canal case is the clearest. Where the ontology leaves the direction open
(most river links), the model finds a shortcut: it reproduces the 2023 local rises of the deep Pliocene, but "because the Agly
dried up", not because pumping fell. On real data this is the title's question answered both ways: right reasons where the
knowledge constrains them, a shortcut where it does not; and the explanations are what made the shortcut visible.

**Gate R5, criterion 2** (the named flagships NYLS-1 and C2-1 reflect physically valid, sign-consistent mechanisms): met. Every
accepted or qualified statement has the ontology's sign; the withheld ones are small contributions or poorly validated weeks,
not broken outputs. Two limits are recorded: NYLS-1 is not where our data show the 2024 rise, and flagship (b)'s Pliocene
explanation is a probable shortcut. **Criterion 1** for the case studies: all 29 CQ10 graphs conform (0 violations, manifest).
**Proposal for Assil (post hoc, labelled so):** one sensitivity run with every river and canal response constrained
non-decreasing (`--signs structure`, the main model's other settings, 10 seeds on M2's machine type, ≈ 0.3 Colab units): does
the explanation of the 2023 rises move to pumping, and at what cost in accuracy.

### R5.3, the hybrid half of the explanation benchmark (plan v3 §9 item 11; `docs/xai_benchmark_v5.md`)
T130 (neon, reviewed and committed `d24f1ce`); rerun from that commit with identical numbers (manifests clean). The main model
`p5_M2_D_r1`, 33 core wells, summers 2023 / 2024, average-year reference:
- **Fidelity.** The explanations are the model's computation: removing a well's largest driver group moves its simulated
  head by a median 0.54 / 0.50 m (interquartile 0.19–0.74 / 0.19–0.84 m), keeping that group alone leaves 0.07 / 0.08 m,
  and the parts add up to the whole within 5 × 10⁻⁷ m.
- **Deletion curves.** Removing groups in the order of their stated contributions takes the anomaly away much faster than
  20 random orders (median area difference +0.37 / +0.40): better than chance at 31 of 33 wells in both summers.
- **Randomisation check: passes** by item 11's rule. With the parameter encoder's weights shuffled, the rank agreement of
  the |attributions| falls from 0.984 / 0.990 (between trained seeds) to 0.915 / 0.911, and the attributions move by
  0.27–0.28 m, against 0.036 m between seeds (7–8 times). Why the rank agreement stays high: shuffling the encoder leaves each
  group's base parameters and the per-well refinements in place, and the hard signs fix every response's direction, so the
  year's forcing anomaly sets much of the ranking; the check shows the explanation depends on what the encoder learned, in
  metres more than in ranks. Rewired graphs (the five degree-preserving draws): 0.914 / 0.903 and 0.08–0.10 m.
- The black box's half (T131, code) runs on Colab L4 after its final fits; Gate R5 criterion 3 waits for it.

### The post-hoc river-sign sensitivity (plan v3 §9 item 12; exploratory, designed after reading the test-period cases)
`p5_S1_D_structure_r1` = the main model's command with `--signs structure` (every river and canal response non-decreasing),
10 seeds, Colab high-mem AMD EPYC 7B12 (M2's machine type), 17:37–18:56 UTC (≈ 9.5 min per seed), ≈ 0.3 units; every seed
replays within 1.8 × 10⁻⁵ m on the laptop. Tables: `docs/results_arms_v5.md` (exploratory row, declared before the run's
results), `docs/r5_river_shortcut_v5.md` (both runs side by side).
- **Accuracy (R1, drought, 33 core wells):** median per-well log RMSE ratio against `p5_M2_D_r1` **+0.008** [+0.0001,
  +0.012], 30 % of the wells better, cluster p 0.023: **no effect of interest** (inside the ±0.05 margin; same-arm bands
  ±0.006). 23 of 33 wells change by less than 2 %. Two wells gain a lot: **F** (RMSE 0.94 → 0.33 m, drought NSE −10.4 →
  −0.43) and **TOR3** (0.69 → 0.34 m, −3.3 → −0.01), where the negative river response had carried the Agly's 2023 collapse
  into large errors. Five lose 8–23 % (BAR4, F1N4, SABIRO, PHARE, LAFAR), mostly the 2023 risers. The median RMSE across
  wells falls from 0.69 to 0.50 m only because F and TOR3 cross the median (a rank effect, not a broad gain); validation
  and recovery medians move little (validation NSE 0.65 → 0.66, recovery 0.37 → 0.44).
- **The explanation of the 2023 Pliocene rises:** the river credit at the risers drops to ≈ 0, but the credit does **not**
  move to pumping: the attributed pumping contribution grows by only 0.01–0.05 m (now +0.08 to +0.23 m), so the model
  reproduces 4 of the 8 rises instead of 6, with a median error at the risers of 0.38 m instead of 0.19 m. The pattern of
  changes across wells is kept (correlation 0.94, carried by the large falls of F2, MEDALU and NYLS-1).

**In plain words.** Forcing the physical direction removes the shortcut at no cost in overall accuracy: it repairs the two
wells where the shortcut failed worst and gives up the rises it was explaining for the wrong reason. The right reason does
not take over: on the graph's 5 km links, with declared volumes spread through the year by the climatic deficit, the model
cannot attribute the 2023 rises to the drinking-water cut. Candidate reasons for the discussion: the confined Pliocene's
response to a plain-wide cut (−8 % of declared drinking water, 2022 → 2023) reaches well beyond 5 km; the within-year timing
of pumping is constructed, not measured; the cut is small at any single link. The statement the evidence supports: the
ontology's sign rules prevent the wrong reason; finding the right one needs pumping information the data do not carry. The
main model stays `p5_M2_D_r1` (the design is not changed after seeing test results); this run is reported beside it.
Signs: `docs/rq2_signs_v5.md` (68 runs) finds 0 wrong-signed gains for this run on the channels it checks, which are
the export's constrained links (20 river well × seed pairs); every one of the 33 modelled wells' river gains is positive in every
seed (`docs/r5_river_shortcut_v5.md`), as `--signs structure` imposes.

## 2026-12-18 — the black box's tuning done, its final fits relaunched; T134 reviewed

### What was done
- **Black box `r4bb`:** both tunings finished, but the watcher's 16 h deadline (09:27 UTC) stopped the session 14 min
  into arm C's first final seed: arm D's search settled on width 64, where a fit takes ≈ 30 min instead of ≈ 12 (its
  24 trials ended 06:01 UTC, its re-selection 09:13 UTC). Winners: **C** trial 12 (width 32, receptive field 156 weeks,
  619 epochs; 3-seed validation median NSE **0.527**), **D** trial 17 (width 64, receptive field 156, 691 epochs;
  **0.557**; re-selection: trials 17, 13, 16 at 0.557, 0.554, 0.548). The session cost ≈ 43 units (78.30 → 34.90), not the
  ≈ 28 estimated, because of width 64. The finals run as session `r4bbf` with **the same pinned bundle** (md5
  654bbf32…, the tuning's code; its final-fit step is identical to HEAD's) and the two tuning folders restored, 5 seeds
  each, bf16 as tuned; expected ≈ 3.5 L4-hours (C ≈ 12 min a seed, D ≈ 30 min), ≈ 10 units; watcher deadline 7 h. The
  L4 first answered HTTP 503 (no capacity); the launcher retries every 5 min.
- **T134 (neon) reviewed** against its brief. Fix 1 (frozen calendar-year denominators in
  `pumping.seasonal_drinking_water`, the code path unchanged without a `post_freeze` record: byte-for-byte on v5 and v4),
  fix 2 (the merge records each table's frozen last week) and fix 3 (`src.models.naive.climatology` on the frozen v5
  heads as the skill reference, equal to `results/v5/naive_climatology`) checked line by line. Its three open points:
  1. *`response.py:panel_arrays` (winter means per calendar year, `--pumping split` only):* no change. None of item 13's
     three models (`p5_M2_D_r1`, `p5_M2_C_r1`, `p4_B2_D_r1`) uses it, the scorer's model list is fixed, and a frozen
     week that moved would fail the replay check, which stops the scoring.
  2. *Sparse tables (`placeholder_weeks`, `restrictions_weekly`):* accepted: never a retroactive candidate row inside
     the frozen period.
  3. *v5's 2-day river row of 2026-11-29:* **amended.** The brief (Claude's, 2026-12-17) had asked to keep every frozen
     table whole up to its own last week. A frozen prediction depends on a row past its dataset's last week only through
     a calendar-year sum: `seasonal_drinking_water` reads forcing and pumping, so v4's rows of 2026-10-11 must stay; no
     other table enters such a sum. The merge now keeps forcing and pumping up to their own last week (never past
     2026-11-22, item 13's window boundary) and every other table up to the base's last week; the later frozen rows come
     from the pull and are recorded (`frozen_rows_replaced`, with the difference). What this replaces: v5's river means
     of 2026-11-29 (2 days of 7, the snapshot of 2026-11-25), which would have stood for the first scored week in v5's
     inputs while v4 got the full week, and v4's river means of 2026-10-11 (some stations 1 day) and 2026-10-18 (1 day,
     every station), which reach v4's window through its kernels. Item 13 says the new weeks' inputs come from the pull;
     the rule gives v4 and v5 the same river inputs over the scored weeks and does not leave v4 with truncated ones.
  `tests.test_post_freeze` rerun after the amendment, all checks pass (≈ 5 min): the synthetic merge (the 2-day row
  replaced and recorded, a v5 base off the 2026-11-22 boundary refused) and the real-data replays through the extended
  folders (the synthetic candidate now completes a partial last week, as a pull would): **v5 1.2 × 10⁻⁵ m, v4 6.0 × 10⁻⁶ m**
  (without fix 1: 0.348 m and 0.305 m, as the worker found). v4's figure moved from 6.17 to 6.00 × 10⁻⁶ m with the new
  river rows: FFT convolution spreads round-off from late inputs into early outputs (numerical, not causal).

### In plain words
The black box's settings are chosen for both graphs, and its last step, the five final fits per graph, is running again
on exactly the code that chose them. The post-freeze check (R7.1) is now ready for the real pull: the past replays to
within 0.01 mm, and the new weeks get complete, identical inputs for the old and the new model, so the comparison between
them is fair.

### R7.2 pre-check: the whole test suite on the v5 branch (2026-12-18)
**What was done.** The first full run since 2026-11-21 (the R7.2 gate needs every module green; nothing is tagged yet).
- **The runner pinned v4.** `scripts/run_tests.py` gave every module `PFE_DATASET=v4` (written in the v4 era), so a full
  run on this branch tested v4. It now takes `--dataset` (default v5), and a module may declare, as a line the runner
  reads as text, `RUN_TESTS_DATASET = "v4"` (it checks frozen v4 artefacts) or `RUN_TESTS_EXCLUDE = "<reason>"`; the
  report records each module's dataset and every exclusion with its reason.
- **First full run on v5** (120 modules, 65 min): 97 pass, 23 fail. Triage, each failure rerun under v4:
  - *18 modules test frozen v4 artefacts* (`results/v4`, v4 caches and exports: the v4 arms report, explanations,
    ladder and Phase 4 tables): they pass under v4 and now declare it.
  - *1 exclusion:* `test_explain_report` reads v4's graph release, stale on this branch by design (the ontology moved on
    for v5; the v4 graph stays frozen at `phase4-v1-frozen`); unchanged since T57 (2026-11-24), where it passed.
  - *Real fixes:* `test_dataset_v5_audit`: T133's builder refactor reads `VERSIONS` and writes to `DATASET_DIR`, but the
    mocked test patched `CFG` and `OUT`, so the mocked build ran into the canal-basin step and, past it, would have
    written the real `data/processed/dataset_v5/meta.json`; it now patches both (checked: the real files keep their
    Gate R1 dates). `test_colab_cpu`: three stale fixtures (the restore path fixed at v4; v5's install also pins PyG and,
    since 2026-11-28, Optuna; the bundle check's stub config lacked `INTERIM`). `test_replay`: defaults to each version's
    Pastas reference; v5's replays to 2 × 10⁻¹² m, while v4's fits now differ by up to 1.2 mm from 2023 on, because Pastas
    reads the daily SAFRAN cache, which took Météo-France's republished 2023+ values in R1 (v4's stored predictions stay
    the record; R7.1 uses no Pastas run). `test_ontology_docs`: the pyLODE pages dated from 0.12.0; regenerated for 0.13.0
    (10 pages, `--check` passes). Two v4 modules: `test_recharge_options` (T104's informational `pre_record` key in the run
    config; the fingerprint is unchanged) and `test_replay_response` (the z replay judged in metres, as plan v3 §9 items
    9–10 state tolerances: `p4_B2_D_r1`, fitted on Colab's AMD CPUs, differs by 9 × 10⁻⁵ in z, 6 × 10⁻⁶ m).
  - Rerun of the 23 with the new runner: 22 pass, 1 excluded. With the 97: **119 pass, 1 excluded, 0 fail** (pre-check on a
    dirty tree; the gate's run comes from a clean tree at R7.2).
- **Missing skills, found while reading the black box's first scores:** 28 v5 run folders had no drought skill against
  climatology (the GPU baselines, Chronos-2 and the 8 RQ2 runs of `r4m4`, imported on 2026-12-07 before the climatology
  run existed, 23:53 UTC). Rescored with `src.models.evaluate`: every other metric identical, 24,048 skill values
  filled. `arms_report` scores its contrasts itself, so `docs/results_arms_v5.md` was never affected; the baseline
  report's skill columns fill on its next regeneration.
- **The black box's GPU fits are not bitwise reproducible:** the same seed and settings gave arm C validation median NSE
  0.492 / 0.554 / 0.447 for seeds 0–2 in the finals, against 0.591 / 0.468 / 0.523 in the tuning's re-selection (bf16,
  sparse aggregation with atomic adds, 619 epochs). The run-to-run spread is of the order of the between-seed spread, so
  the contrasts rest on the saved checkpoints and 5-seed means, and the R5.3 replay checks the saved models, not refits.

**In plain words.** The tests now check the version the thesis uses: the new version's code is checked on its own data,
and the old version's frozen results are still checked against what they were. Four tests were really out of date and
one of them could have overwritten a real file in a future run; those are fixed. The black box cannot be retrained to the
same numbers on a GPU, which is why every result about it uses the saved models.

### The black box's final fits and its accuracy contrasts (plan v3 §6, §9 items 8 and 14; exploratory)
**What was done.** Session `r4bbf` (Colab L4, the tuning's pinned bundle, 15:39–19:30 UTC, ≈ 10 units): 5 seeds per graph,
bf16, the tuned settings (checked equal to `best.json`). Validation median NSE per seed: C 0.492, 0.554, 0.447, 0.408, 0.388
(≈ 12.3 min a seed); D 0.589, 0.532, 0.511, 0.553, 0.510 (≈ 29.8 min). Imported and rescored locally; both folders checked
(`predictions.parquet` = the panel-scaled seed mean to 0.0 m); item 14's two rows wired (`717eabc`), `arms_report`
regenerated: only those two rows changed.

| 33 core wells, seed mean | validation NSE | drought NSE / skill / RMSE (m) | recovery NSE |
|---|---|---|---|
| black box, distance graph (`hstgnn_C`) | 0.497 | 0.222 / 0.561 / 0.477 | 0.529 |
| black box, knowledge graph (`hstgnn_D`) | 0.581 | 0.062 / 0.501 / 0.494 | 0.557 |
| hybrid, knowledge graph (`p5_M2_D_r1`, main) | 0.647 | 0.120 / 0.452 / 0.693 | 0.368 |
| hybrid, distance graph (`p5_M2_C_r1`) | 0.634 | 0.163 / 0.529 / 0.598 | 0.503 |
| LSTM (`lstm_tuned`) | 0.663 | 0.215 / 0.590 / 0.527 | 0.464 |

- **(i) Knowledge graph vs distance graph on the black box:** median per-well log(RMSE D / RMSE C) **+0.101 [+0.049, +0.206]**,
  D better at 24 % of the wells; same-arm bands ±0.06 (D) and ±0.04 (C): "undecided" by the rule (the interval excludes 0
  but reaches below the 0.05 smallest effect of interest). The ranking flips with the period: D is ahead on validation and
  in the recovery, behind in the drought.
- **(ii) The hybrid against the black box on the same graph:** **−0.144 [−0.245, +0.126]**, hybrid better at 61 % of the
  wells: undecided (a tie, as in v4: +0.044, p 0.71). The machine types differ by nature (CPU against L4).

**In plain words.** A free-form network given the same knowledge graph does not use it to predict the drought better than
plain distance either; if anything it does worse there, while it does better in the validation years. The physically
structured hybrid is as accurate as the free-form network on the same links, and only the hybrid can say how much of a
change each cause made. So the accuracy finding of R4 holds for both kinds of model: the knowledge's value is in the reasons
it lets a model give, not in the fit.

### R5.3, the black-box half of the explanation benchmark, and Gate R5 (2026-12-18)
Session `r5bb` (Colab L4, the bundle pinned from clean `89a2f05`, the final folders restored; 19:41–23:21 UTC, ≈ 10 units;
balance 14.72 units after). `docs/xai_benchmark_v5.md` now holds both halves; the rules are plan v3 §9 item 11's.
- **Black box, by item 11's rules:** deletion better than chance (by group 31/33 wells in both summers; by its 20 largest
  driver nodes 31/33 and 28/33); the randomisation check **passes** in both summers (all layers shuffled: median rank
  correlation 0.828 and 0.861, below the between-seed 0.902 and 0.916).
- **Where the two models differ:** the hybrid's group contributions add up to its prediction exactly (5 × 10⁻⁷ m); the
  black box's Integrated Gradients do not at some wells (largest gap 5.0 m in 2023, 3.4 m in 2024), and its largest group
  matters less (fidelity+ median 0.18 m against 0.54 m). Its explanations also vary more between seeds (0.90–0.92 against
  the hybrid's 0.98–0.99) and **disagree completely between the two graphs** (D against C: −0.04 and −0.10), although the
  two black boxes are about equally accurate; the hybrid refitted on rewired graphs keeps 0.90–0.91.
- **Caveat:** the explained black boxes run on the GPU and replay the scored models within 5.0 mm (D) and 11.1 mm (C)
  (the saved predictions were made in fp32 on the CPU), small against the metre-scale summer anomalies explained.
- **Gate R5 passed** (`docs/gate_r5_checklist.md`, verdict).

**In plain words.** Both models' explanations pass the basic sanity checks, but only the hybrid's are exact, stable
between runs and stable when the graph changes. Two black boxes of the same accuracy, given different maps, tell two
unrelated stories about the same summer: explaining a free-form model after the fact is not enough to trust its reasons.

### Independent audit, dataset v5c and a forecast mode (2026-12-22)
Assil asked for an honest check of the whole project: the subject, the data, the cleaning.
- **Data** (`docs/data_audit_2026-12-22.md`): three faults that every earlier review missed. BNPE reporting gaps were read as
  zero pumping (7.3 Mm³ of drinking water in 2014); the core well 10912X0024/F has a break of about 1 m in 2013; one value of
  −1.4 million m at a non-core well. `src/dataset/corrected.py` builds **v5c**; with the options off, v5 rebuilds byte for
  byte. On v5c the false 2014 cuts on the knowledge graph's links are gone (PONT −70 % → 0, PD5 −67 % → −1, NYLS-1 −36 % →
  −6) and the 2023 changes are unchanged.
- **Refit** (block `p5_G`, plan v3 §9 item 15): Kaggle CPU kernel `pfe-v5c-cpu`, pushed 2026-12-22. Read on
  2026-12-24, next section.
- **Forecast mode** (`src/models/hybrid_forecast.py`, plan v3 §9 item 16; `docs/results_forecast_v5.md`). The subject asks
  for warnings some months ahead, which our own model never gave. Its simulation is corrected with its last known error.
  **It does not beat Chronos-2.** Drought median NSE at 4 weeks: hybrid 0.68, anomaly persistence 0.72, fine-tuned
  Chronos-2 0.82; at 12 weeks 0.14, 0.15, 0.44. The hybrid's error is larger than Chronos-2's at both horizons (log RMSE
  ratio +0.28 [+0.23, +0.42] and +0.23 [+0.15, +0.32]). Averaging the two brings nothing. With the real weather and pumping
  known in advance it helps in the recovery (12-week skill 0.69) but not in the drought.
- **Low-level warnings 12 weeks ahead in the drought** (low in 63 % of the months): fine-tuned Chronos-2 detects 82 % of the
  low months with 10 % false alarms, anomaly persistence 80 % and 15 %, the hybrid 73 % and 14 %.

**In plain words.** The two models have different jobs. Chronos-2 looks at the recent level and says where it goes next: it is
the one to use for a warning. The hybrid says why the level is where it is. Asked to forecast, the hybrid loses, and the
thesis says so.

### The refit on v5c, automatic checks, and the land-cover rule (2026-12-24)
- **Reading of the refit** (`docs/results_v5c.md`; rules of the audit note §4, verdict in its §5). D vs C, B vs A and the sign
  rules keep their class and overlapping intervals. The pumping response is 8.5 and 6.6 times larger at PD5 and PONT, two of the
  six wells with a false cut; at the four others the change is within the spread of the seeds, and the 16 other wells hardly move. Wrong signs without rules are not rarer (18 % to 21 %), and the credit
  for the 2023 rises stays with the river. The paper's pumping sentence is softened.
- **Automatic checks** (`src/dataset/checks.py`): pumping gaps, reference heights, impossible values, compared with the raw files
  after every build. Every reference change across a gap of 30 days or more now has a verdict in `configs/reference_changes.csv`; two
  that the audit had not listed (F1N3 and F1N4, January 2000) were checked and kept. A rebuilt v5c equals the one on disk.
- **Baselines on v5c** pushed to Kaggle: LightGBM, Pastas (reference), LSTM, with the settings tuned earlier.
- **Land cover in the recharge** (plan v3 §9 item 18): the rule is fixed before any such model. From maps and weather alone, land
  cover changes the simulated recharge around the wells by −21 % to +33 %, so the test has something to detect.

**In plain words.** Correcting the data did not change our conclusions, but it showed that missing reports had hidden most of
the pumping effect at two wells. The builder now refuses a dataset with such a fault.

### Gate 1 of the final plan: the baselines on v5c (2026-12-26)
- **Kaggle kernel `pfe-v5c-cpu` version 2** ended without a failed step (6 h 42 min). Settings equal v5's (`best.json` of LightGBM and
  of the LSTM tuning, the LSTM's `config.json`). Reports: `docs/results_baselines_v5c.md`, `docs/results_hydro_v5c.md`. The two report
  scripts now name their files after the dataset folder, so a corrected copy never overwrites v5's documents; v5's came out
  unchanged.
- **Same story as v5** in the drought (median NSE, 33 core wells): LSTM 0.20, LightGBM 0.00, Pastas −0.78, climatology −1.49.
- **Pastas looks much worse than on v5 (−0.35), and that is luck, not data:** each well's start is chosen on its training error, and on
  v5 the chosen mix beat all ten single starts. The median of the ten starts is −0.89 on v5 and −0.89 on v5c.
- **The LSTM passes the Holm test against Pastas here** (p 0.035) and did not on v5 (0.161): 3 models in the family instead of 7, and
  an unlucky reference. With each single start as the reference it passes 5 times out of 10. Not reported as a finding.
- **Gate 1 passed** (`docs/final_plan.md`).

**In plain words.** The corrected data give the same picture. When a score moves a lot, check first whether the reference moved.

### Land cover kept, and the final arms (2026-12-27)
- **Decision** (`docs/results_land_cover_v5c.md`, rule of plan v3 §9 item 18, validation weeks, 33 core wells, median log RMSE ratio): own land
  cover against none +0.002 [−0.003, +0.011] in R1 and −0.002 [−0.024, +0.005] on left-out wells: **kept**. Own against shuffled +0.002 and
  +0.003: no measured difference, so "the model uses the wells' own land cover" is **not** claimed. Drought, read once afterwards: −0.003 and
  −0.005 against none. The 12 runs differ from `p5_G_D_r1` only in the land-cover inputs and the release date of the graph.
- **A median that misleads.** The median NSE of left-out wells falls from 0.239 to 0.166 while the paired effect is −0.002: PD5, BAR3 and
  10915X0395/PZ sit in the middle of the ranking and lose a little. The median change per well is +0.005, and 19 of 33 wells improve.
- **Arm C's land cover** (`python -m src.kg.export --land-cover-c`): the land part of each well's weather cell, from the maps. Four of its 32 cells are 74 to
  80 % sea and serve 8 core wells; arm D's outcrops stop at the coast. The tables have their own files, so arm D's export did not change.
- **Block `p5_I`** (7 fits): `p5_I_C_cover_r1` (R1 and left-out wells) and `p5_I_D_none_cover_r1` (R1). `src/analysis/final_arms_reading.py`, written before the fits, asks
  whether the conclusions of block `p5_G` hold; fed with the old runs it returns `docs/results_v5c.md`'s rows exactly.
- **The unseen weeks.** `src/dataset/post_freeze.py` and `src/analysis/post_freeze.py` accept dataset v5c and the final model; the replay on
  artificially extended data agrees with the saved predictions within 1e-5 m. Scoring refuses to run before the tag `final-model-frozen`.
- **The final arms, read** (`docs/results_final_arms_v5c.md`; 7 fits, none failed, 4 h 12 min on Kaggle; settings equal to `p5_G`'s apart from land cover and
  the graph's release date). The three conclusions hold with land cover, and none becomes a gain: D vs C +0.010 [−0.143, +0.147] in R1; on
  left-out wells +0.059 [+0.006, +0.224], so arm C is ahead there by about 6 % of RMSE and D wins at 33 % of the wells, but the cluster test does not
  confirm it (p 0.22); sign rules against none +0.003 [−0.005, +0.063]. Without sign rules, more pumping still raises the head in 21 % of the
  well × seed pairs (attributed pumping) and in 50 % (unattributed).

- **Freeze and the one test** (`docs/results_post_freeze.md`): tag `final-model-frozen` on `e22c883` (126 test modules pass, 1 excluded by design), then the pull, the
  window recorded and committed (4 weeks, 32 wells, about 80 % not validated), then the scoring. Final D vs v4 D −0.005 [−0.195, +0.273]; vs v5 D −0.017 [−0.077, +0.014]; vs
  final C +0.078 [−0.118, +0.470]; v5 D vs v5 C +0.107 [+0.004, +0.278]. Final D beats the climatology at 19 of 32 wells (final C 22, v4 D 21).
- **Medians mislead here too:** final D has the lowest median RMSE (0.23 m) yet a lower median skill than final C (0.26 against 0.53). Only the paired
  comparison is read. Four wells miss by more than 1.5 m (ESTAGEL 10.9, THUIR 6.2, TERRATS 3.1, NYLS PONTEILLA 1.5), all predicted too high.
- **After the run,** one label was corrected (the integrity table said "v5" for the v5c models) and the report regenerated: every number identical.

**In plain words.** Telling the model what grows on the ground neither helps nor hurts its accuracy. We keep it because it lets the model
answer questions about land use, and we say plainly that it did not improve the predictions. On four weeks nobody had seen, the final model is as
good as our older ones, not better, and the simple distance graph is at least as good.
