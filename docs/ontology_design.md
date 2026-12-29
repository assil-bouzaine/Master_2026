# Ontology design (Phase 3, step 3.2): draft

**Status:** draft of 2026-10-23, revised 2026-10-24 to implement the stronger
[competency-question contract](competency_questions.md). This document specifies
requirements; it does not certify their implementation. The reuse targets were
checked at their sources on 2026-10-23 (`docs/review_2026-10-23.md` §4.1). The design follows
CLAUDE.md §3 and serves the competency questions in
`docs/competency_questions.md`.
- "checked" = the IRI was seen in the source on 2026-10-23.
- "to check" = confirm before writing Turtle (CLAUDE.md rule 12).

The 2026-10-24 revision separates reported facts, qualified hypotheses and
model results. In particular, geological cover is not confinement, spatial
association is not hydraulic connection, and confidence is not a calibrated
probability. See the [review note](notes/step12c_competency_review.md).

## 1. Namespaces

| Prefix | Namespace | Role | Status |
|---|---|---|---|
| `lulcw:` | `https://w3id.org/lulcw#`, used from version 0.1.0 (2026-10-24); the w3id redirect is still to request (ready; postponed by Assil until the ontology is published, 2026-11-16), else a GitHub Pages IRI | our bridging module | ours |
| `lulcwd:` | same base + `data/` | instances of the knowledge graph | ours |
| `gwml2:` | `http://gwml2.org/def/gwml2#` | GWML2 classes, in the OWL rendering of SAWGraph's water ontology v1.0 (`http://purl.org/spatialai/spatial/water-full`) | checked; **licence not stated**: keep local copies of the terms we use, with attribution |
| `hyfo:` | `http://hyfo.spatialai.org/v1/hyfo#` | HyFO | checked (declared in the SAWGraph ontology) |
| SWEET `realmHydro` | `http://sweetontology.net/realmHydro/` | Aquifer, ConfinedAquifer, UnconfinedAquifer, WaterTable, Aquitard | checked (v3.6.0, CC0) |
| SWEET `matrWater` | `http://sweetontology.net/matrWater/` | Groundwater | checked (used by `realmHydro`) |
| `sosa:` | `http://www.w3.org/ns/sosa/` | observations (annual volumes, land use per year, NDVI) | W3C Recommendation |
| `time:` | `http://www.w3.org/2006/time#` | phenomenon time | W3C Recommendation |
| `prov:` | `http://www.w3.org/ns/prov#` | evidence of derived links | W3C Recommendation |
| `skos:` | `http://www.w3.org/2004/02/skos/core#` | code lists, alignments | W3C Recommendation |
| `geo:` | `http://www.opengis.net/ont/geosparql#` | geometry, spatial relations | OGC GeoSPARQL 1.1 |
| `hyf:` | `https://www.opengis.net/def/schema/hy_features/hyf/` | rivers | prefix checked (SAWGraph); **class names to check** in the hyf Turtle |
| HILUCS | `http://inspire.ec.europa.eu/codelist/HILUCSValue` | land use | value IRIs checked 2026-11-16 in the registry's code list (`HILUCSValue.en.json`, 98 values, all Valid; snapshot `data/raw/inspire_hilucs/2026-11-16`, pinned); local copies of `1_1_1_CommercialAgriculturalProduction` and its parents in `ontology/imports/inspire_terms.ttl`; the crop classes point to it by `skos:broadMatch` (`configs/lu_hilucs.csv`, `src/kg/landuse.py`) |
| `agrovoc:` | `http://aims.fao.org/aos/agrovoc/` | crops, greenhouses, irrigation methods | the 12 concepts our farm terms are aligned to by hand, read in the snapshot of 2026-10-26 (`ontology/alignments/lulcw-agrovoc.ttl`) |
| `inspirefc:` | `http://inspire.ec.europa.eu/featureconcept/` | INSPIRE feature concepts of hydrogeology (register items, not OWL classes): HydrogeologicalUnit, Aquifer, AquiferSystem, Aquitard, Aquiclude, GroundWaterBody, ActiveWell | checked 2026-11-10: each record read (`<id>/<name>.en.json`, status Valid), a made-up name returns 404; local copies in `ontology/imports/inspire_terms.ttl` |

GWML2 itself has no official OWL (OGC 16-032r2 is UML + GML/XML; Brodaric et
al. 2018, doi:10.1007/s10040-018-1747-9). We therefore cite the standard and
use SAWGraph's OWL IRIs.

## 2. Classes

Rules for the relations:
- `rdfs:subClassOf` only where it is true for every instance.
- `skos:closeMatch` for alignments that are not strict. This avoids wrong
  inferences.

| `lulcw:` class | Meaning (source data) | Reuse / alignment | CQ |
|---|---|---|---|
| `Piezometer` | Hub'Eau monitoring point (`code_bss`, `bss_id`): a borehole, in a few cases a spring | closeMatch `gwml2:GW_Well` and `hyfo:WaterWell` (⊑ `GW_Well` until 2026-11-06, withdrawn: the springs of the network, e.g. Fontestramar, are not drilled wells; `ontology/alignments/ledger.csv`) | 1, 11, 13 |
| `AbstractionFacility` (was `AbstractionPoint`; + `Intake`) | BNPE reporting ouvrage (`code_ouvrage`); distinguish facility from individual intakes/boreholes when the source does | groundwater well subclass only with supporting type evidence; a name is a clue, not proof | 2, 12 |
| `HydrogeologicalUnit` (working name `AquiferUnit` until 0.1.0) | A BD LISA hydrogeological entity, including non-aquifer units | ⊑ `gwml2:GW_HydrogeoUnit`; do not make every instance a `GW_Aquifer` | 1, 3, 4 |
| `AlluvialAquifer` | recent and ancient alluvium (`718BP0x`, `671AB0x`) | ⊑ `HydrogeologicalUnit`, ⊑ `gwml2:GW_Aquifer`; local confinement assessed separately | 3, 5, 14 |
| `MultilayerAquiferSystem` | the Pliocene `671AA00` | ⊑ `HydrogeologicalUnit`, ⊑ `gwml2:GW_AquiferSystem` | 3, 14 |
| `KarstAquifer` | Corbières `681AM00` | ⊑ `HydrogeologicalUnit`, ⊑ `gwml2:GW_Aquifer`; closeMatch SWEET `Aquifer` | 3 |
| `ConfiningUnit` | BD LISA nature 7 (impermeable) | ⊑ `HydrogeologicalUnit`; closeMatch SWEET `Aquitard` (GWML2's confining bed is not a class in the rendering) | 3 |
| `GroundwaterBody` | WFD body (`codes_masse_eau_edl`, e.g. `DG243`) | ours; Sandre URI if it resolves (to check) | 1 |
| `River` / `Gauge` | Hub'Eau hydrometry | `River` ⊑ a `hyf:` water-body class (to check); `Gauge` ⊑ `sosa:Platform` | 5 |
| `WeatherCell` | SAFRAN 8 km cell | ⊑ `geo:Feature` | 4 |
| `Parcel` | RPG parcel | ⊑ `geo:Feature` | 7, 15 |
| `CropType` | RPG `CODE_CULTU` / `CODE_GROUP` as a SKOS scheme | `skos:exactMatch` / `closeMatch` → AGROVOC; broader → HILUCS | 7, 15 |
| `CanalCommandArea` | area served by a canal | ours | 6 |
| `RestrictionZone`, `RestrictionEvent` | VigiEau zone and dated order | ours | 9 |
| `Influence` | qualified mechanism/pathway and conditional response sign (§4.1) | ours; distinguish hypothesis from model constraint | 8, 10 |
| `UnitAttribution` | candidate monitoring or abstraction assignment, with role, evidence and resolution (§4.3) | ours; unknown assignment allowed | 1, 2 |
| `WellLink` | n-ary "wells A and B, same unit, distance, depth difference" | ours | 11, 13 |
| `StratigraphicRelation` | local direct adjacency or ordering, with supporting polygons and source release | ours; no global transitivity across different locations | 3 |
| `HydrogeologicalSetting` | local cover, confinement evidence and pressure-state summaries, kept separate | ours; SWEET confinement types only where supported | 14 |
| Dated assessments | irrigation likelihood, demand category, confinement assessment | observation/result pattern; qualify legacy `ProbablyIrrigatedParcel`, `HighIrrigationDemandZone`, `ConfinedSetting` by time, place, method and evidence | 7, 14, 15 |
| Result and scenario records | model run/result, contribution, explanation claim, scenario assumptions and comparison | reuse observations/provenance where appropriate; final local classes to minimise in 3.4 | 10, 16 |

Alignment notes in this table are requirements to verify, not published
equivalence axioms. SKOS mappings apply to code/concept schemes; they do not
establish OWL class equivalence. Keep the original code, mapping relation,
source/target versions, review status and unmapped concepts queryable (CQ7).

SKOS concept schemes (ours unless stated):
- `WaterUse`: drinking water, irrigation, industry, energy, canals. Align
  with the Sandre usage nomenclature if it has URIs (to check).
- `Confidence`: confident / probable / possible.
- Answer status: supported / partial / unknown / conflicting / not applicable,
  separate from confidence and from a model policy's acceptance decision.
- `Sign`: increases / decreases where justified; retain unknown or conditional
  applicability without manufacturing a signed constraint.
- `DriverGroup`: e.g. `SummerDemand`.
- `SGIClass`: thresholds copied from the code that computes SGI, never
  re-invented.
- `BdlisaNature`, `BdlisaTheme`, `BdlisaMilieu`: the BD LISA codes (CLAUDE.md
  §7b).

## 3. Properties

| `lulcw:` property | Domain → range | Reuse | CQ |
|---|---|---|---|
| `monitors` | Piezometer → HydrogeologicalUnit | ⊑ `hyfo:tapsAquifer` only after checking inherited domain/range; qualified assignments are authoritative | 1 |
| `pumpsFrom` | AbstractionFacility → HydrogeologicalUnit | check inherited types before using ⊑ `hyfo:tapsAquifer`; policy-scoped projection, confident + probable in main runs (§4.3) | 2 |
| `overlies` | HydrogeologicalUnit → HydrogeologicalUnit; some mapped direct contact | shortcut backed by `StratigraphicRelation`; indirect ordering derived only within compatible spatial contexts | 3 |
| `inGroundwaterBody` | Piezometer → GroundwaterBody | — | 1 |
| `investigationDepth` | Piezometer → xsd:decimal (m) | Hub'Eau `profondeur_investigation`; **not** the screen depth | 1, 11 |
| `stackPosition` | local unit assignment/setting → xsd:integer (1 = mapped outcrop) | retain stack/source context when a well has several candidates | 14 |
| `outcropOf` | mapped outcrop feature → HydrogeologicalUnit | the feature has geometry via `geo:hasGeometry` | 4 |
| `connectedTo` | qualified unit/reach hydraulic association | distinguish name/spatial association from evidence of exchange; include place/time | 5 |
| `hasUse` | dated abstraction observation → WaterUse | facility-level summaries are derived views, not permanent exclusive uses | 2, 12 |
| `confidence` | UnitAttribution / Influence → Confidence | — | 2, 8 |
| `source`, `target`, `sign`, `distanceKm`, `inDriverGroup` | Influence → … | add mechanism, variable, conditions, time scope and policy eligibility | 8 |
| `wellA`, `wellB`, `depthDifferenceM` (and `distanceKm`) | WellLink → … | — | 11, 13 |

Reused properties:
- `prov:wasDerivedFrom` (the evidence)
- `geo:hasGeometry`, `geo:asWKT`, `geo:sfIntersects`
- `sosa:hasFeatureOfInterest`, `sosa:observedProperty`,
  `sosa:hasSimpleResult`, `sosa:phenomenonTime`
- `time:hasBeginning`, `time:hasEnd`, `time:inXSDDate`
- `skos:prefLabel`, `skos:definition`, `skos:closeMatch`, `skos:exactMatch`,
  `skos:broader`

## 4. Patterns

Illustrations only: the values and IRIs are examples, not data.

### 4.1 Causal knowledge: class level plus `Influence` nodes

Class-level mechanism specifications document conditional physical knowledge;
they are not universal OWL statements that every nearby abstraction causes a
measured fall. A response sign refers to an increase in a named input with
specified conditions held fixed. OWL classifies entities; it does not prove
the derivative of a numerical model.

Instance-level `Influence` records cite the full evidence path. A SHACL-AF
rule may propose one using accepted assignments and a distance policy, but
spatial selection alone is not hydraulic evidence. The example below is a
candidate pumping influence. Its confidence alone does not establish all
conditions required for a signed constraint:

```turtle
lulcwd:infl_pt123_wellX a lulcw:Influence ;
    lulcw:source        lulcwd:pt123 ;          # an abstraction point
    lulcw:target        lulcwd:wellX ;          # a piezometer
    lulcw:sign          lulcw:Decreases ;
    lulcw:distanceKm    1.3 ;
    lulcw:inDriverGroup lulcw:SummerDemand ;
    lulcw:confidence    lulcw:Probable ;
    prov:wasDerivedFrom lulcwd:attribution_pt123,
                        lulcwd:monitoring_assignment_wellX ;
    prov:wasGeneratedBy lulcwd:rule_execution_123 .
```

The complete record must also carry the mechanism, variable, applicable
conditions/interval, rule version and eligibility decision from CQ8. The
export (3.8) selects eligible influences under a named policy and turns them
into typed edges with attributes. Unsigned structural edges remain possible.
The model enforces and tests response signs end to end. A response sign is
distinct from a signed contribution relative to a baseline (CQ10).

### 4.2 Time: annual and dated facts as SOSA observations

```turtle
lulcwd:vol_pt123_2023 a sosa:Observation ;
    sosa:hasFeatureOfInterest lulcwd:pt123 ;
    sosa:observedProperty     lulcw:AnnualAbstractedVolume ;   # m³, stated in its definition
    sosa:hasSimpleResult      "1.0E5"^^xsd:double ;
    lulcw:hasUse              lulcwd:drinkingWater ;
    sosa:phenomenonTime [ a time:ProperInterval ;
        time:hasBeginning [ time:inXSDDate "2023-01-01"^^xsd:date ] ;
        time:hasEnd       [ time:inXSDDate "2024-01-01"^^xsd:date ] ] .
```

This project's interval convention is start-inclusive/end-exclusive; OWL-Time
does not impose that application convention. Preserve source interval semantics
when converting. The same pattern serves land use per RPG year and summer NDVI
per parcel. Include source identity, quality, procedure, and available
result-production/publication/retrieval dates in complete records. Neither the
phenomenon year nor `sosa:resultTime` alone proves historical data availability.
Units: either stated in each property's definition, or QUDT (decide in
3.4).

Annual declarations and reconstructed/imputed estimates are distinct records.
CQ12 aggregates deduplicated declarations with an explicit attribution policy;
alternative candidates never duplicate the same declared volume. Weekly arrays
stay in parquet, with versioned series references and derived-summary records
in the KG. Statistical summaries and predictions are computed outside OWL.

### 4.3 Uncertain links: `UnitAttribution` with evidence

A pump → unit link is uncertain for most points (240 of 2,137 groundwater
points have a BSS code). Each candidate link is an `UnitAttribution` node
holding:
- the point and the unit (or no unit: an explicit "unknown")
- the rule: `record`, `record_depth`, `flag_true`, `flag_false`, `dug_well`,
  `single_unit` (`src/kg/pump_attribution.py`, task 12.3)
- its rank (1 = main candidate, 2 = alternative)
- `prov:wasDerivedFrom`
- `lulcw:confidence`, plus assessment resolution (group vs exact entity),
  evaluation sample/use, reference version and raw-record versus revised-record
  agreement. A measured rule precision is not an individual probability.
- validity/source dates and acceptance/conflict status. An explicit unknown
  assignment has no invented target; confidence and answer status are separate.

The existing implementation's threshold is group precision ≥ 0.80 on ≥ 10
recorded boreholes, with use applicability checked separately. It must not be
mistaken for exact-entity validation: the alluvial flag rule has 0.947 group
precision but 0.632 entity precision. The current single confidence column
therefore needs qualification during KG construction (CQ2), not blind copying.

Materialise `lulcw:pumpsFrom` in a named/versioned policy view: confident and
probable links for main runs (Assil's 2026-10-24 decision), confident-only and
all-link policies for sensitivity. Preserve the original records, all alternatives
and their assessment resolution outside that projection. Wider policies select
alternative assignments explicitly; they do not sum a facility's volume once for
every candidate. A monitoring assignment uses the same evidence pattern with a
distinct role and provenance.

Two limits are stated wherever these links are used:
- A BD LISA stack describes the geological arrangement under a point. It
  does not prove a hydraulic connection.
- Investigation depth is not screened depth.

### 4.4 Typing the BD LISA units (a written rule, not `natureeh`)

| BD LISA entity (plain) | `lulcw:` class |
|---|---|
| theme alluvial (`718BP0x`, `718BG49`) and ancient alluvium (`671AB0x`) | `AlluvialAquifer` |
| `671AA00` "Sables et argiles pliocènes du Roussillon" (labelled semi-permeable at level 3) | `MultilayerAquiferSystem` |
| milieu karstic (`681AM00`, `681AN02`, `699AB01`) | `KarstAquifer` |
| nature 7, impermeable (e.g. `679AB00`, `699AD01`) | `ConfiningUnit` |
| other units (fissured basement, folded series) | `HydrogeologicalUnit`, with their BD LISA attributes |

These broad geological types do not assign local confinement. For CQ14,
derive mapped cover from stack position; require separate local hydraulic
evidence for confinement. `pct_days_artesian` is a head-above-ground proxy
whose datum and training window must be recorded, not a universal aquifer type.

As built in 0.8.0 (2026-11-21): three nodes kept apart per well.
`lulcw:HydrogeologicalSetting` (one per monitoring attribution; `settingUnit`,
`settingPolygon`, `stackPosition`, `coverStatus` ∈ {Outcropping, Covered, CoverUnknown},
`coveringUnit`), `lulcw:PressureStateSummary` (a `sosa:Observation` of
`HeadAboveReferenceShare` by the procedure `HeadAboveReferenceCount`, with `daysObserved`,
`daysAboveReference`, `assessmentWindow` and an OWL-Time interval; no result when no day was
measured) and `lulcw:ConfinementAssessment` (`assessedSetting`, `assessmentWindow`,
`confinementState` ∈ {ConfinedState, UnconfinedState, SemiConfinedState, ConfinementUnknown},
`confidence`, `assessmentReason`). The rules derive only ConfinedState (probable: the
reference is the station's measurement reference) and ConfinementUnknown; the other two
states exist so that a future evidence type (screens, pumping tests) has a place, and a shape
refuses them until then.

### 4.5 Spatial and seasonal assertions

Keep spatial witnesses for stratigraphic relations. A contact A–B in one
polygon and B–C in a disjoint polygon cannot entail a local A–C stack. Direct
contact, indirect ordering and hydraulic exchange remain different relations.
Record the CRS, geometry vintage, boundary tolerance, area denominator and
coverage for spatial summaries (CQ3–CQ7).

Irrigation likelihood and demand describe a parcel-season or dated assessment.
Do not give a parcel a timeless irrigation status from one summer's rule.
The same caution applies to local confinement and pressure conditions. For
CQ15, command-area membership and nearby pumps support source plausibility,
not parcel-year irrigation truth. Model/scenario results use distinct records
and never overwrite observed facts (CQ10/CQ16).

## 5. Quality gates (in `tests/`, on every ontology change)

1. All modules load (rdflib), and the imports resolve to local copies.
2. **Reasoner:** ROBOT `reason` (ELK, then HermiT) finds the ontology
   consistent with no unsatisfiable class; ROBOT `report` gives no ERROR.
3. **OOPS!** pitfall scan: no critical pitfall. It is a web service, so the
   ontology is sent to it; ours only. Done 2026-11-16 (`python -m src.kg.oops_scan` →
   `docs/oops_report.md`): no critical pitfall; P11 (important, missing domain or range) on 77 lulcw
   properties after five ranges were added in 0.7.1, the rest accepted with reasons
   (`configs/oops_verdicts.csv`); P13 (no inverses) accepted; P04 and P08 only on the local copies of
   reused vocabularies. The service refuses scans by URL and fails on our owl:imports until the
   w3id.org redirect exists, so the script sends the merged network without them.
4. **SHACL:**
   - every `UnitAttribution` has a source, role, evidence and assessment status;
     resolved candidates additionally have a target, confidence and resolution.
     Unknown assignments have an explicit reason, not a fictional unit.
   - every `Influence` has source/target, evidence path, mechanism, applicability
     and rule/policy provenance; a signed constraint additionally has a supported
     sign, variable and conditions. Missing targets cannot become model edges.
   - every piezometer and groundwater pump has at least one
     `UnitAttribution` (possibly "unknown"); several candidates are allowed.
     The investigation depth is optional, and a missing depth is reported.
     (Second review, 2026-10-23: forcing incomplete evidence into one answer
     creates false certainty.)
   - every term has French and English labels and a definition
5. **CQ tests:** fixture contracts for all 16 pass (including unknown/conflict
   cases). All MUST CQs also have representative data-backed regression checks;
   each SHOULD/COULD data gap is reported separately. A query returning unknown
   everywhere does not complete the core. Use one or more queries per CQ and
   declare the inference/rule regime. See the acceptance plan in
   [competency_questions.md](competency_questions.md#6-acceptance-and-implementation-plan).
   Implemented (2026-10-26) in `tests/cq/*.rq` and `tests/test_cq.py` (runner
   `src/kg/cq.py`) for CQ1, CQ2, CQ3, CQ7, CQ8, CQ11 and CQ12, each with a status
   query; CQ10 and CQ15 wait for their inputs, the SHOULD/COULD contracts for their
   modules.
6. **Alignment:** P/R/F1 of the matchers against EuroCrops' own mapping (`docs/alignment_hcat_v5.md`). The AGROVOC gold set was dropped on 2026-12-29.
7. **Equivalence test** (task 12.8): the edge list exported by SPARQL equals
   the one built by pandas rules from the same tables. The ontology is
   credited with traceability, consistency and reuse; accuracy gains belong
   to the knowledge it carries (analysis plan v2, §10).

`ProbablyIrrigatedParcel` (CQ15) is a heuristic unless it is checked against
independent irrigation evidence: agreement with RPG crops does not validate
irrigation (crop type and irrigation status are different variables). Canal
perimeters and nearby abstraction points are also not parcel-year truth labels;
aggregate census data validate only at their compatible aggregation scale.

## 6. Open points (decide in 3.4)

Status on 2026-10-24 (version 0.1.0): the namespace is used provisionally (the redirect
request needs Assil's GitHub account); the SAWGraph terms are kept as local copies with
attribution (`ontology/imports/gwml2_hyfo_terms.ttl`); units are documented datatypes, the
unit being part of each property name (`…M`, `…M2`, `…M3`) and stated in its definition.
The `hyf:`, HILUCS and Sandre questions belong to the SHOULD modules (CQ5, CQ7); the
distance and depth thresholds are chosen on the training period in 12.5–12.8.


- The namespace: a w3id.org redirect needs a pull request from Assil's
  GitHub account; otherwise GitHub Pages. The request is ready (`docs/w3id/README.md`) and postponed
  by Assil until the ontology is published (2026-11-16).
- The SAWGraph licence: ask, or keep local copies of the terms with
  attribution.
- The `hyf:` class for rivers; the HILUCS value IRIs; the Sandre URIs (water
  uses, groundwater bodies).
- Units: QUDT or documented datatypes.
- The distance d for pump → well influences, and the |Δ depth| threshold for
  `WellLink` edges: chosen on the training period.

## 7. Implementation (version 0.1.0, 2026-10-24)

| File | Content |
|---|---|
| `ontology/lulcw.ttl` | the bridging module: 191 terms for the six MUST CQs and the common answer contract |
| `ontology/alignments/lulcw-gwml2-hyfo.ttl` | `Piezometer` closeMatch `GW_Well` and `hyfo:WaterWell` (0.2.0, 2026-11-06; ⊑ `GW_Well` in 0.1.0); `MonitoringStation` ⊑ `GW_MonitoringSite`; `hostedBy` ⊑ `gwMonitoringHost`; units ⊑ `GW_HydrogeoUnit`, `GW_Aquifer`, `GW_AquiferSystem`; `monitors`, `pumpsFrom` ⊑ `hyfo:tapsAquifer` |
| `ontology/alignments/lulcw-sweet.ttl` | closeMatch only: alluvial, karst and multilayer units → `Aquifer`; confining unit → `Aquitard` |
| `ontology/alignments/lulcw-hyf.ttl` | `Watercourse` ⊑ `hyf:HY_River`; `RiverReach` closeMatch `hyf:HY_FlowPath` (0.2.0, 2026-11-06: no reach is a HY_FlowPath, canal reaches realise no catchment) |
| `ontology/alignments/lulcw-inspire.ttl` | added 2026-11-10 (the subject names INSPIRE; allowed under the feature freeze of analysis plan §14 item 18): closeMatch only, units → `HydrogeologicalUnit`, alluvial and karst units → `Aquifer`, the multilayer system → `AquiferSystem`, the confining unit → `Aquiclude` (not `Aquitard`: that is BD LISA's semi-permeable nature 6), the groundwater body → `GroundWaterBody`; `AbstractionFacility` → `ActiveWell` rejected (surface intakes are facilities). HILUCS is a mapping of the crop classes, which are data: done 2026-11-16 in `src/kg/landuse.py` (13 of 15 classes `skos:broadMatch` HILUCS 1_1_1; `no_crop` and `unmapped` not mapped, reasons in `configs/lu_hilucs.csv`), not here |
| `ontology/alignments/ledger.csv` | every correspondence, rejected ones included: relation, status, definition comparison, counterexample considered, date checked, reviewer, and the required or forbidden subsumption HermiT checks (`tests/test_ontology.py` gate 8; Codex review of 2026-11-06, R3) |
| `ontology/imports/*_terms.ttl` | local copies of the reused terms (ROBOT MIREOT; `src/kg/build_imports.py`) |
| `ontology/lulcw-meta.ttl`, `catalog-v001.xml` | the network's entry point; import IRIs → local files |
| `ontology/report_profile.txt` | ROBOT report rules used as a gate |
| `tests/test_ontology.py` | quality gates 1, 2 and 4 of §5 for the TBox |

Not yet in 0.1.0: the SHOULD and COULD modules (outcrops and weather cells, rivers and
gauges, canal supply, land use and crop alignment, restrictions, explanations and model
results, comparable pairs, local hydrogeological setting, irrigation assessments,
scenarios), the SHACL shapes and rules (12.6), the CQ queries and fixtures (12.7) and the
OOPS! scan.

Version 0.1.1 (2026-10-24, task 12.5): water use `EnergyUse` (BNPE code ENE); GeoSPARQL
`hasMetricArea` added to `ontology/imports/geo_terms.ttl` (polygon areas in m²).

Version 0.2.0 (2026-10-25, task 12.6): `admitsConfidence` (an export policy states the
confidence levels it selects) and `searchRadiusM` (a spatial rule states its radius), so that
policies and rules carry their parameters as data; constraint eligibility is defined from the
evidence of the pathway (resolution, sign, conditions) and applied only under a policy that
selects every segment. New files:

| File | Content |
|---|---|
| `ontology/rules/lulcw-rules.ttl` | SHACL-AF SPARQL rules (pySHACL, advanced mode): stratigraphic relations and `overlies`, policy selections and the main policy's `monitors`/`pumpsFrom`, same-unit well links, pumping influences, path selection; the rules' descriptions and radii as data nodes |
| `ontology/shapes/lulcw-shapes.ttl` | SHACL shapes for gate 4 of §5: attributions (resolved xor explicit unknown), one main candidate per role and resolution, witnessed stratigraphic relations, well links, influences (eligibility, no unknown in a path), policy selections and views, polygons, annual records |
| `src/kg/apply_rules.py` | runs the rules on the facts, writes the derived links to their own file, validates facts + links (ontology mixed in) |
| `tests/test_kg_rules.py` | synthetic fixtures for the CQ3, CQ8, CQ11 and CQ2 acceptance cases, 9 negative controls, pandas oracles on the real graph |

Version 0.3.0 (2026-10-25, task 12.6, CQ7): the land-use module (39 terms): `CropCode`, `CropClass`,
`CropDemandZone`, the observations `CropAreaObservation`, `CropClassArea`, `CropDemandEstimate`, the
dated `IrrigationDemandAssessment` with `HighIrrigationDemand` / `BelowHighIrrigationDemand`, the
irrigation assumptions, and the FAO-56 parameters of a class. Facts from `src/kg/landuse.py`; the
class of each code, the class areas and the assessments are derived by rules (step note §12.6).

Version 0.4.0 (2026-10-26/27, CQ4): recharge-related forcing: `WeatherCell` (an 8 km SAFRAN
square), `OutcropSearchZone` (5 km around a well) under `WellZone`, `PolygonCellIntersection`,
`OutcropCoverage`, `CellWeight`, `SoilDrainage`, `hasForcingSeries`, `mappedOutcropAreaM2`. Facts
from `src/kg/forcing.py`; coverages and weights are derived by rules (step note, CQ4 increment 1).

Version 0.5.0 (2026-10-27, CQ4 increment 2 and CQ8): recharge proxies as `Influence` records.
`GroundwaterRecharge` is an observable property that nothing in the graph measures; `proxyFor`
says that an influence's driver (the cell's effective rainfall) stands in for it; `omitsPathway`
names the mechanisms an influence does not represent, with two new ones, `LateralInflow` and
`VerticalLeakage` (beside `RiverExchange` and `CanalReturnFlow`), so that an explanation never
presents a proxy as the whole supply; the driver group `RechargeProxies` (the cells of one well
carry nearly the same weekly signal); `appliesInExtent`, a rule's fixed extents (the forcing
extent of the unit-wide sensitivity). The sign stated is the non-decreasing response of diffuse
recharge; its use as a constraint, and the choice of proxy (effective rainfall, or soil drainage
as a sensitivity, never both), are settled at Gate 3 (analysis plan §14 item 15).

Version 0.14.0 (2026-12-26, analysis plan v3 §9 item 18): what covers the outcrop where the rain enters. `LandCoverClass` (a
CORINE class with its seasonal evaporation coefficients and sealed share, `skos:closeMatch` to the Eionet concept),
`LandCoverIntersection` (an elementary polygon's area under one cover in one reference extent) and, derived by the rule of order
68, `LandCoverShare` and `outcropSealedShare` of an `OutcropCoverage`. A cover is a `CropClass` where a crop parcel is registered
and a `LandCoverClass` elsewhere. The graph states what covers the ground, never how much water infiltrates; the export turns the
shares and coefficients into the K(t) and F that a model may use (`src/kg/landcover.py`, `src/kg/export.py`). The versions between
0.5.0 and 0.14.0 are described in the header of `ontology/lulcw.ttl`.

Version 0.15.0 (2026-12-29, analysis plan v3 §9 items 19 to 21): the subject's functional zones. `PriorityRechargeZone`, `IntensiveAbstractionZone`, `AgriculturalDrainageZone` and
`CompetingUseZone` are **defined** classes: each is equivalent to "has a zone assessment whose role is …", so a reasoner infers the membership from the assessment (checked with HermiT). The SHACL-AF rules of
orders 80 to 82 write the assessments, because OWL can neither add volumes nor compare them with a recharge: OWL says what a zone is, the rules say which places are one, with a confidence and the
estimates they read. `AgriculturalDrainageZone` has no member and `AgriculturalDrainage` carries the reason (`unknownReason`); a shape refuses a member without a map as its source. `FarmSignAssessment` (order 83) leaves
`signPresent` out when the census figure is secret: absent means unknown. `RegionalCropScenario` and `RegionalCropResult` hold the crop results by commune and groundwater body; they are apart from
`CropChangeScenario`, whose results come from the head model at one well. Facts: `src/kg/zones.py`; tests: `tests/test_zones_kg.py`.

Version 0.16.0 (2026-12-29, analysis plan v3 §9 item 23): the subject's first example, the olive grove that becomes an intensive greenhouse. The subject asks that "Serre intensive" be "un nœud de l'ontologie lié aux propriétés
aFortBesoinIrrigation, utiliseEngraisAzotés, impliqueConsommationEau". The class has the three (`hasHighIrrigationNeed`, `usesNitrogenFertiliser`, `waterUseLevel`) as axioms, and the same values come out of the rule of order 84, which
compares cited figures per hectare (`LandUseProfile`) with the crops usually irrigated in the region. A shape refuses a profile that disagrees with its class, so new figures cannot leave an old axiom behind. The level is relative, so another
region gets its own from its own crops. Two kinds of greenhouse are apart because the figures are: `SoillessGreenhouse` is "very high", `SoilGrownGreenhouse` is "high". The greenhouses on the map are only counted by commune: the map does not
say how one is run, and a shape refuses it as the source of an intensive one. `LandUseConversion` and `ConversionEffect` hold the effects of one hectare on the amount of groundwater, its nitrate and farms; they are results of a balance, apart from
`Influence`, and `NitrateLeaching` and `ArtificialRecharge` are mechanisms that no influence may use. Irrigation methods are concepts with exact matches in AGROVOC (`ontology/alignments/lulcw-agrovoc.ttl`, by hand). Facts:
`src/kg/greenhouses.py`; tests: `tests/test_greenhouse_kg.py`.

## 8. Instances: the knowledge graph (task 12.5, 2026-10-24)

`src/kg/build_kg.py` writes `data/processed/kg/lulcw_kg_<dataset>.ttl` from the source
tables; `tests/test_kg.py` checks it against pandas oracles. It holds facts and the
qualified assertions whose derivation already exists (task 12.3); the links of the model's
graph are derived by the SHACL-AF rules of task 12.6 (so the equivalence test of 12.8
compares two independent derivations).

IRI patterns (base `https://w3id.org/lulcw/data/`; parts are percent-encoded):

| Pattern | Entity |
|---|---|
| `piezometer/<bss_id>`, `station/<bss_id>`, `series/head-weekly-<dataset>/<bss_id>` | piezometer, its station, its weekly head series |
| `unit/<CodeEH>`, `unit-group/<name>` | BD LISA unit; group (`recent-alluvium`, `ancient-alluvium`, `pliocene-multilayer`, `corbieres-karst`, `alluvium`) |
| `polygon/<codepoly>`, `polygon/<codepoly>/layer/<order>` | elementary polygon, stack layer |
| `facility/<code_ouvrage>`, `intake/<code_point_prelevement>` | BNPE facility and intake |
| `attribution/piezometer/<bss_id>/<rank>`, `attribution/facility/<code>/<rank>[/group]` | monitoring / abstraction attribution (`/group`: the same candidate at unit-group resolution) |
| `abstraction/<code>/<year>/<usage code>` | annual declared volume (SOSA observation) |
| `interval/year/<y>`, `instant/<date>` | calendar year (start inclusive, end exclusive) |
| `release/…`, `record/<kind>/<id>`, `rule/…`, `execution/…`, `evaluation/…`, `policy/…`, `procedure/…`, `extent/…`, `geometry/…` | provenance, spatial extents and geometries |

Geometry: GeoSPARQL WKT with the EPSG:2154 CRS IRI (Lambert-93, metres). Spatial facts
computed in Python are asserted: `lulcw:locatedInPolygon` (point in polygon), `geo:sfWithin`
an extent (`extent/plain-box`, `extent/plain-box-margin`), `geo:sfIntersects` for the plain's
polygons. In SPARQL, a prefixed name cannot contain "/": queries use `BASE` and relative IRIs.

A candidate stated at two resolutions (`…/<rank>` exact, `…/<rank>/group`) keeps one rank:
the 12.6 shape "one main candidate per entity and role" counts rank-1 attributions per
resolution, and volume accounting never adds the two statements of one candidate.

Derived by the rules of task 12.6 (`lulcw_kg_<dataset>_rules.ttl`, kept apart from the facts so
that a query states whether it reads facts or rule outputs):

| Pattern | Entity |
|---|---|
| `stratigraphic-relation/<codepoly>/<upper code>/<lower code>` | a local stratigraphic relation, witnessed by that one polygon |
| `well-link/<well key A>/<well key B>` | a same-unit well link (A = the BSS code that sorts first) |
| `influence/pumping/<facility code>/<rank>[/group]/to/<well key>/<rank>` | a pumping influence, one per evidence path (the two attributions it joins) |
| `<extent>/outcrop-coverage/<unit code>`, `…/outcrop-coverage/<unit code>/<cell id>` | a unit's outcrop coverage in a reference extent (`outcrop-zone/<well key>` or `extent/forcing-cells`) and the weight of one weather cell in it (CQ4) |
| `land-cover/<extent key>/<polygon code>/<cover>`, `…/outcrop-coverage/<unit code>/land-cover/<cover>`, `land-cover-class/clc-<code>` | the area of a polygon under one cover in a reference extent, the derived share of a cover on an outcrop coverage, and a CORINE class |
| `influence/recharge/local/<cell id>/to/<well key>/<rank>`, `influence/recharge/unit-wide/…` | a recharge-proxy influence: one weather cell over the outcrop of the well's unit, in its 5 km search zone (main) or the forcing extent (unit-wide sensitivity) |
| `rule/<name>`, `execution/kg-rules` | the 12.6 rules (with their radius) and their run |

Plain triples (`overlies`, `selectedUnder`, `monitors`, `pumpsFrom`) are projections of these
qualified nodes; `monitors` and `pumpsFrom` are the main policy's view (exact units only).
