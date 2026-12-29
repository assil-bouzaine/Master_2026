# Gate 3: every sentence of the subject and its evidence

Written on 2026-12-29 for Gate 3 of `docs/final_plan.md` ("a checklist links each sentence of the subject to its evidence"). Source: `Documents/sujet.docx`. The older gate of the same number in the first roadmap
(`docs/gate3_decisions.md`) was about the ontology design.

**Done**: a real result. **Small**: a small, measured version, with its limits. **Reason**: not done, and why. **Open**: something can still be done. A "done" is not a success: the result may be negative, and then it says so.

## The main questions

| The subject asks | Status | Evidence |
|---|---|---|
| A meta-ontology that formalises the causal relations between land use, farming practices, hydrology and socio-economic vulnerability | Done; the socio-economic part is small | `ontology/` 0.15.0: 676 terms in seven modules and three country profiles, consistent with two reasoners (`tests/test_ontology.py`); causal knowledge as signed, sourced influences (`docs/ontology_design.md`); farm signs and competing uses from the census (`docs/results_farms_and_uses.md`) |
| Use it to **guide** a deep-learning model | Done, without a gain in accuracy | The graph gives the model its links, its features and its signs; tests show that plain tables give the same edges (`tests/test_export.py`). Against a distance graph: no detectable difference (`docs/results_final_arms_v5c.md`, `docs/results_post_freeze.md`) |
| Use it to **explain** the predictions | Done, with refusals | Reports in words from the graph, with rules that withhold unstable causes (`docs/case_studies_v5/`, `docs/warning_sheet/`) |
| A pipeline that predicts risks: drought, pollution, use conflicts | Drought done; the two others small | Level, drought class and 12-week forecast (`docs/results_forecast_v5.md`, `docs/results_hydro_v5c.md`). Pollution: nitrates described, not predicted (`docs/results_nitrates.md`). Conflicts: 8 communes with competing uses (`docs/results_farms_and_uses.md`) |
| "Comment la conversion d'une oliveraie traditionnelle en serre intensive (changement d'usage) impacte-t-elle à la fois la recharge des nappes, la qualité chimique de l'eau (nitrates) et la vulnérabilité sociale des petits agriculteurs ?" | **Open** | The tools exist (soil-water balance, crop scenario, farm census), but greenhouses are not in the ontology and this example was never computed. See "What is still open" |

## The five objectives

| The subject asks | Status | Evidence |
|---|---|---|
| **SO1.** Unify and align isolated ontologies (SWEET, INSPIRE, AgroPortal, a use-conflict ontology) | Done for SWEET, INSPIRE and six others (GWML2, HyFO, HY_Features, SAREF, ENVO, GEMET); AGROVOC waits; no conflict ontology reused | Ledger of 73 asserted and 19 rejected correspondences, with entailment tests (`ontology/alignments/ledger.csv`). Automatic matching measured on EuroCrops: best strict F1 0.39 (`docs/alignment_hcat_v5.md`). AGROVOC answers stored blind, to be scored on Assil's gold set (`docs/alignment_agrovoc_blind_v5.md`). `CompetingUseZone` is our own term |
| **SO2.** Rules that turn satellite data into concepts | Done, as a heuristic | Summer Sentinel-2 greenness and dry soil give a "probably irrigated parcel" by a rule in the graph; it does not match the farm census in every crop group, so it is labelled a heuristic (`docs/irrigation_s2.md`, CQ15) |
| "la classe "Serre intensive" ne sera pas qu'un label, mais un nœud de l'ontologie lié aux propriétés aFortBesoinIrrigation, utiliseEngraisAzotés, impliqueConsommationEau : "TrèsElevée"." | **Open** | Crop classes carry their irrigation needs (FAO-56) as data, but there is no greenhouse class and nothing on fertiliser |
| **SO3.** The ontology structures the inputs of a GNN | Done | One graph export from SPARQL for every graph arm (`src/kg/export.py`); hybrid GNN and a black-box spatio-temporal GNN on the same links |
| **SO3.** Physical rules as regularisers in the loss, such as "l'eau s'infiltre vers le bas" | Done | Signs from the ontology, as a penalty in the loss and by construction: with the rules built in, no violation; without any rule, 18 to 53 % of the learned signs of rain and pumping are wrong, depending on the driver (`docs/rq2_signs_v5.md`). The literal rule "the shallow level is above the deep one" was **rejected by the data**: true in 50.5 % of the weeks (`docs/notes/step06b_bdlisa.md`) |
| **SO4.** From "baisse critique du niveau de la nappe X dans Y mois" back along the causal chain to a written report | Done | Warning sheets on a real forecast to mid-March 2027, in French and English. One gives a cause; the other says that the model does not know (`docs/warning_sheet/`). The absence of artificial recharge, one of the subject's examples of a cause, is not in the graph |
| **SO5.** Dashboard query: "les zones où une transition vers des cultures moins exigeantes en eau aurait l'impact le plus fort sur la recharge de la nappe X" | Done | The graph answers it with one query (`tests/cq/cq16_where.rq`), in the dashboard's question console; result with a range in `docs/results_crop_change.md` |

## The four phases

| The subject asks | Status | Evidence |
|---|---|---|
| Survey and align ontologies with PROMPT or OntoMerge | Done with newer tools | OntoAligner, ROBOT and HermiT replace them: maintained, and measurable (`docs/journal.md`) |
| Text extraction from articles ("AquifèreKarstique", "IrrigationGoutteÀGoutte", "ConflitPastoralisme-Agriculture") | Small, and weak | A local language model on articles: precision 0.069, F1 0.113 (`docs/notes/step16_v5.md`). Karst aquifers are in the ontology; drip irrigation and pastoral conflicts are not |
| Meta-ontology in OWL: classes, properties, axioms | Done | `ontology/lulcw.ttl`, published pages in `docs/ontology/` |
| Maps of functional zones: priority recharge, agricultural drainage, intensive abstraction | Two done; the third is defined and empty | The classes are defined by axioms and filled by rules; HermiT infers the same members (`tests/test_zones_kg.py`, `docs/results_zones.md`). No public map of drained fields exists for the département: the graph answers "unknown" with this reason |
| SWRL rules (NDVI élevé ET sol sec → irrigation probable) | Done in SHACL-AF | SWRL can neither sum volumes nor test a distance; the example of the subject is one of the rules (order 70 of `ontology/rules/lulcw-rules.ttl`) |
| Spatio-temporal graph, with NDVI and well series as attributes | Done, except NDVI as an input | Wells, pumps, weather cells, gauges, canals and units as nodes. NDVI starts in 2017 and the model learns from 2005, so it serves the irrigation rule, not the model |
| A GNN that spreads pressure and pollution along the graph | Pressure done; pollution no | 7,326 nitrate analyses for 543 points, all years together: too few to train on (`docs/results_nitrates.md`) |
| Predict future states at each node (level, water stress index) | Done | Level and standardised groundwater index at 4 and 12 weeks |
| GNNExplainer to find the sub-graphs that mattered | Done | On the black box, with fidelity and randomisation tests; the hybrid does not need it, its contributions are exact (`docs/xai_benchmark_v5.md`) |
| Map the sub-graphs to the ontology and write structured text | Done | Contributions, then SPARQL chains, then templates; every named entity exists and every sign agrees with the ontology (`src/explain/`) |

## What the subject promises to SAVE Water

| The subject says | Status | Evidence |
|---|---|---|
| A plausible causal skeleton reduces spurious correlations | Shown on synthetic data only | On made-up levels the knowledge graph recovers the pumping effect better than the distance graph in 30 of 30 worlds (`docs/results_twin_v5.md`). On real levels it cannot be shown, and one probable shortcut was found and reported (`docs/r5_river_shortcut_v5.md`) |
| Cascading effects: drought, farming practice, pollution, conflict | Small | What-if runs of the model for pumping, canals and crops (`src/explain/whatif.py`), and the water balance of a crop change. No chain down to pollution: the data on nitrates cannot support it |
| Interoperability and transfer between north and south | Small | W3C standards, country profiles; every core class serves Tunisia unchanged (`docs/ontology_reuse_tn.md`). The Manouba demonstration waits for its data until the end of February |

## What is still open

1. **The olive grove that becomes a greenhouse.** It is the subject's own example, and an examiner will look for it. A small version is possible with what we have: the IGN maps greenhouses one by one (BD TOPO: 1,554 in the box of the plain, counted on 2026-12-29), the soil-water balance gives the recharge
   lost under a roof, and the farm census gives output and work. Nitrogen would come from published fertiliser doses. It needs a class "intensive greenhouse" with the three properties the subject names.
2. **Drip irrigation** (named in the subject): the irrigation methods of the census are already used in step 8; three concepts and their efficiencies would bring them into the graph.
3. **AGROVOC:** Assil's gold set, then the scores.
4. **Pastoral conflicts:** no document found for the plain. The water plan only says that pastures are growing in the south (SAGE 2020, p. 53). Written as a limit.
5. **Artificial recharge:** *corrected on 2026-12-29.* This list said that no source had been found. That was wrong: the water plan describes two real tests (SAGE 2020, p. 150; PGRE 2019, p. 70), in a document we already had.

## Assil's decisions (2026-12-29)

| Point | Decision |
|---|---|
| Olive grove to greenhouse, drip irrigation, artificial recharge | **All three, in a small version,** in one new release of the graph. Rule written before any result: `docs/analysis_plan_v3.md` §9 item 23 |
| Unpushed commits | **Pushed and merged** into `main` on 2026-12-29, 15:33 UTC (`692270c`). The forecast to mid-March 2027 (`4db3212`) is public since then |
| AGROVOC gold set | **Dropped.** The matching measured on EuroCrops (best strict F1 0.39) is the reported result. The stored AGROVOC answers stay unscored and are not used as evidence |
