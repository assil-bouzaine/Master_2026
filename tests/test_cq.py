"""Competency-question queries (task 12.7): the SPARQL files of tests/cq/, run with pyoxigraph.

    PFE_DATASET=v4 python -m src.kg.build_kg && PFE_DATASET=v4 python -m src.kg.apply_rules
    PFE_DATASET=v4 python -m tests.test_cq

Each file of tests/cq/ answers one competency question or one part of it (docs/competency_questions.md
§6): its header states the parameters, what it reads (asserted facts or SHACL-AF rule outputs; no
OWL reasoning) and its columns. Parameters are bound by a VALUES clause placed at the top of the
query's WHERE block (standard SPARQL 1.1, any engine), and every query returns them on each row.
pyoxigraph's own substitutions (SEP-0007) act as a join after evaluation in 0.5, too late for the
status queries: a well-year without data must still give a row (and cq07_status took over 60 s).
Each question has a status query (supported, partial, unknown, conflicting, not_applicable, with a
reason: the common answer contract, §2), so that an empty answer from a search that covered nothing
is never read as "none".

1. Fixtures: the graph of tests/test_kg_rules.py (its acceptance cases), plus, for CQ1, a well with
   two recorded candidate units in a mapped polygon, with a groundwater body and a head series (W5),
   a well with an explicit unknown (W6) and a local stack for W1; run through the same rules
   (src.kg.apply_rules.run_rules), checked by the shapes, then queried:
   CQ1   W1 supported (depth 50 m, stack A > B > C); W2 partial (no depth, no polygon) but in the
         answer; W5 conflicting, both candidates with their sources, its body and series; W6 unknown
         with its reason; a facility not_applicable; no screen from an investigation depth
   CQ3   A: direct A-B, indirect A-C via B (polygon 1); Y: X-Y (polygon 2) and Y-Z (polygon 3), and
         no X-Z anywhere; U (in no stack) unknown; a well not_applicable
   CQ11  W1 within 5 km: W2 at 4,999 m, depth difference missing, probable, selected by main but not
         by confident-only; W2: W3 (2 m) and W1; W1 within 4 km: none, and supported (searched);
         6 km: partial (links derived within 5 km only); W6 unknown; W4 (alone in its unit) supported
   CQ4   in W1's search zone, X's outcrop is 0.8 inside cells: partial, weights 0.625 / 0.375 over the
         covered part, its polygon and the cells' effective-rainfall series; A fully covered; B (only
         below order 1) and Y (outcrop elsewhere) "no mapped outcrop in S", supported; Y in the
         forcing extent, which holds 1 of its 1.25 km² of mapped outcrop: partial ("S clips the
         unit"); U (not in BD LISA) unknown; a well as unit or a crop zone as extent not_applicable;
         the facts without the
         rule outputs answer unknown for A, never "no mapped outcrop"
   CQ8   W1: pumping paths as in tests/test_kg_rules.py, recharge unknown (its unit U is not in BD
         LISA); W7: two recharge proxies (c1 0.625, c2 0.375 of X's outcrop in its zone), effective
         rainfall for groundwater recharge, non-decreasing, eligible, with the four omitted pathways,
         recharge derived; W8: none in its zone (a completed search: none_found), one unit-wide
         (c2), not selected by confident-only (probable); W2 (no search zone) unknown; the facts
         without the rule outputs: W7 unknown, never "none"; W8 none_found
2. Data (dataset v4, facts + rule outputs), against pandas / GeoPandas on the source tables:
   CQ1   the two anchors of the CQ document (W1 = 10964X0119/NYLS-1: 97 m, 671AA00; W2 =
         10906X0039/C2-1: stack 718BP02 > 671AA00); for every well, the candidate unit = the
         dataset's recorded unit, the investigation depth = the dataset's, the polygon = the BD LISA
         polygon containing the point and its stack = TABLE_PILE_ENTITES_NIV3; no screen; statuses
         from the dataset (unknown without a recorded unit, partial without a depth)
   CQ3   for every unit, the relations = the pairs of the BD LISA stacks of the graph's polygons
         (tests.test_kg_rules.oracle_relations); status unknown exactly for the units in no stack
   CQ11  for every well, the neighbours within 5 km = the same-unit pairs of wells.parquet, with
         distances and depth differences; a link is selected exactly when the policy admits its
         confidence
   CQ4   for every search zone and the forcing extent, coverages and cell weights = the GeoPandas
         oracle of tests.test_kg_rules (BD LISA and the raw SAFRAN grid); partial exactly where part of
         the outcrop is outside the cells; each well's recorded unit without outcrop in its zone:
         "no mapped outcrop", supported; in the forcing extent, partial exactly for the units whose
         mapped outcrop reaches beyond the cells; MILLAS C2-1 / 718BP02: 27.08 km² (Codex review of
         2026-10-26); the facts without the rule outputs: unknown for it
   CQ8   recharge proxies of every well = the cells and weights of cq04_cells for its recorded unit
         in its zone and in the forcing extent; statuses derived / none_found (cq04_status "no mapped
         outcrop") / unknown (a unit outside BD LISA, no unit)
   The data checks run only on a validated release (src.kg.release.check).
"""
import json
from collections import Counter

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import pyoxigraph as ox
import rdflib
from rdflib import Literal
from rdflib.namespace import RDF, RDFS, SKOS, XSD

from src.analysis.bdlisa_profile import GPKG
from src.analysis.bnpe_profile import load as load_bnpe
from src.analysis.piezo_profile import PLAIN_BBOX
from src.config import CRS_L93, DATASET, DATASET_DIR, INTERIM, ROOT
from src.dataset.crop_demand import AREA_OUT, code_to_class, load_classes
from src.kg import pump_attribution as pa
from src.kg.apply_rules import RULES, SHAPES, check, ontology_network, rule_records, run_rules
from src.kg.build_kg import BNPE_SNAPSHOT, PLAIN_MARGIN_DEG
from src.kg import release
from src.kg.cq import CQ, ask, iris, local, one
from tests.test_kg_rules import (GEO, KG, L, PROV, RADIUS, SOSA, TIME, build_cq09_fixture,
                                 build_cq10_fixture, build_cq13_fixture, build_cq15_fixture,
                                 build_cq16_fixture, build_fixture, build_leakage_fixture, d, l93,
                                 oracle_coverage, oracle_mapped_outcrop, oracle_relations,
                                 oracle_rivers, store_of, violations)

MAIN, CONF_ONLY = d("policy/main"), d("policy/confident-only")


def DATE(day):
    """An xsd:date parameter (the requested period ?T0, ?T1 of CQ5 and CQ6)."""
    return ox.Literal(day, datatype=ox.NamedNode(str(XSD.date)))


def to_store(g):
    s = ox.Store()
    s.load(g.serialize(format="nt", encoding="utf-8"), format=ox.RdfFormat.N_TRIPLES)
    return s


# ------------------------------------------------------------------------------- 1. fixtures
def cq_fixture():
    """The fixture of tests/test_kg_rules.py plus the CQ1 cases (module docstring)."""
    fx, u = build_fixture()
    a = fx.g.add
    a((d("piezometer/W1"), L.locatedInPolygon, d("polygon/1")))       # stack A > B > C
    w5 = fx.well("W5", 50000, 50000, u["X"], L.Confident, depth=30)  # far from every other point
    fx.attribution("piezometer/W5", w5, L.MonitoringRole, u["Y"], conf=L.Probable, rank=2)
    a((w5, L.locatedInPolygon, d("polygon/2")))                      # stack X > Y
    body = d("groundwater-body/FRDG999")
    a((body, RDF.type, L.GroundwaterBody))
    a((body, L.groundwaterBodyCode, Literal("FRDG999")))
    a((body, RDFS.label, Literal("masse d'eau de test", lang="fr")))
    a((w5, L.inGroundwaterBody, body))
    se = d("series/head-weekly-test/W5")
    a((se, RDF.type, L.ObservationSeries))
    a((d("station/W5"), L.hasObservationSeries, se))
    for p, v in ((L.seriesVariable, L.GroundwaterHead), (L.verticalDatum, Literal("NGF-IGN69")),
                 (L.temporalResolution, Literal("P7D")),
                 (L.coverageStart, Literal("2005-01-02", datatype=XSD.date)),
                 (L.coverageEnd, Literal("2026-10-18", datatype=XSD.date)),
                 (L.inRelease, fx.rel)):
        a((se, p, v))
    fx.well("W6", 60000, 60000, None, None)                          # an explicit unknown
    # CQ2 / CQ12: F6, a deep borehole whose record says V (rank 2, possible) and whose depth says U
    # (rank 1, probable); annual declarations of 2020 for F1-F6 in a reporting extent
    f6 = fx.facility("F6", 500, 0, u["U"], L.Probable)
    fx.attribution("facility/F6", f6, L.AbstractionRole, u["V"], conf=L.Possible, rank=2)
    extent, year = d("extent/test"), d("interval/year/2020")
    a((extent, RDF.type, GEO.Feature))
    a((year, RDF.type, TIME.ProperInterval))
    a((year, TIME.hasBeginning, d("instant/2020-01-01")))
    a((d("instant/2020-01-01"), TIME.inXSDDate, Literal("2020-01-01", datatype=XSD.date)))
    for code, use, m3 in FIXTURE_DECLARATIONS:
        f, o = d(f"facility/{code}"), d(f"abstraction/{code}/2020/{use or 'none'}")
        a((f, GEO.sfWithin, extent))
        for p, v in ((RDF.type, L.AnnualAbstractionRecord), (SOSA.hasFeatureOfInterest, f),
                     (SOSA.observedProperty, L.DeclaredAnnualVolume),
                     (SOSA.hasSimpleResult, Literal(m3, datatype=XSD.double)),
                     (SOSA.phenomenonTime, year), (L.waterSource, L.GroundwaterSource),
                     (L.recordKind, L.DeclaredRecord), (L.inRelease, fx.rel)):
            a((o, p, v))
        if use:
            a((o, L.waterUse, L[use]))
    # CQ7: the three crop codes aligned to synthetic concepts of our own namespace (a stand-in for
    # the AGROVOC alignments of task 12.9; no unverified external IRI)
    for code in ("PEC", "AGR", "ZZZ"):
        a((d(f"crop-code/{code}"), SKOS.closeMatch, d(f"test-concept/{code.lower()}")))
    # CQ5, CQ6: R2 and R4 have C as a second candidate (possible), which no reach of their zones runs
    # on or over (R4's zone has 50 m of river off the map: an incomplete search); S6 states that C is
    # independent of WC1 in FRDRT1 (R1's zone), where no well monitors C; G1's series has its coverage
    for key in ("R2", "R4"):
        fx.attribution(f"piezometer/{key}", d(f"piezometer/{key}"), L.MonitoringRole, u["C"],
                       conf=L.Possible, rank=2)
    pa, st6 = d("passage/S6"), d("exchange-statement/S6")
    for t in ((pa, RDF.type, L.DocumentPassage), (pa, L.inDocument, d("document/test")),
              (pa, L.pageLabel, Literal("2")), (pa, L.quote, Literal("a verbatim quote of statement S6", lang="fr")),
              (st6, RDF.type, L.ExchangeStatement), (st6, L.statedMechanism, L.RiverExchange),
              (st6, L.aboutSection, d("water-body/FRDRT1")), (st6, L.aboutWatercourse, d("watercourse/WC1")),
              (st6, L.aboutUnit, u["C"]), (st6, L.unitAsNamed, Literal("unit C", lang="fr")),
              (st6, L.unitMapping, L.UnitListedBySource), (st6, L.exchangeDirection, L.NoExchange),
              (st6, L.hedging, L.StatedFinding), (st6, L.evidenceMethod, L.SynthesisStatement),
              (st6, L.stateDescription, Literal("low flow (fixture)", lang="en")),
              (st6, L.evidenceKind, L.ExpertHypothesis), (st6, PROV.wasDerivedFrom, pa),
              (d("series/rivers-test/G1"), L.coverageStart, Literal("2005-01-02", datatype=XSD.date)),
              (d("series/rivers-test/G1"), L.coverageEnd, Literal("2026-10-18", datatype=XSD.date))):
        a(t)
    return fx, u


# facility, use, declared m³ in 2020: F1 exact U probable, F2 group G probable, F3 unknown,
# F4 exact U possible, F5 exact U confident, F6 two alternatives (U rank 1, V rank 2)
FIXTURE_DECLARATIONS = (("F1", "DrinkingWaterUse", 100.0), ("F1", None, 5.0),
                        ("F2", "IrrigationUse", 20.0), ("F3", "IrrigationUse", 50.0),
                        ("F4", "DrinkingWaterUse", 30.0), ("F5", "DrinkingWaterUse", 10.0),
                        ("F6", "DrinkingWaterUse", 100.0))


def fixture_store():
    net = ontology_network()
    rules, shapes = rdflib.Graph().parse(RULES), rdflib.Graph().parse(SHAPES)
    fx, u = cq_fixture()
    records = rule_records(rules, "test", fx.g)
    g = fx.g + records + run_rules(fx.g, rules, records)
    conforms, _, results = check(g, shapes, net)
    assert conforms and violations(results) == 0, f"the CQ fixture violates the shapes: {results}"
    return to_store(g), u, g


def test_cq1_fixture(s):
    w = {k: d(f"piezometer/{k}") for k in ("W1", "W2", "W5", "W6")}
    rows = ask(s, "cq01_assignments", W=w["W1"])
    assert [(r["unitCode"], r["rank"], local(r["confidence"]), local(r["resolution"])) for r in rows] == \
        [("U", 1, "Confident", "ExactUnitResolution")], rows
    assert rows[0]["investigationDepthM"] == 50.0 and rows[0]["source"]
    assert [r["unitCode"] for r in ask(s, "cq01_stack", W=w["W1"])] == ["A", "B", "C"]
    assert one(s, "cq01_status", W=w["W1"])["status"] == "supported"

    rows = ask(s, "cq01_assignments", W=w["W2"])                     # no depth: still answered
    assert [(r["unitCode"], local(r["confidence"])) for r in rows] == [("U", "Probable")]
    assert rows[0]["investigationDepthM"] is None
    st = one(s, "cq01_status", W=w["W2"])
    assert st["status"] == "partial" and "depth" in st["reason"], st

    rows = ask(s, "cq01_assignments", W=w["W5"])                     # two recorded candidates
    assert [(r["unitCode"], r["rank"], local(r["confidence"])) for r in rows] == \
        [("X", 1, "Confident"), ("Y", 2, "Probable")], rows
    assert all(r["source"] for r in rows)
    assert one(s, "cq01_status", W=w["W5"])["status"] == "conflicting"
    assert [r["bodyCode"] for r in ask(s, "cq01_bodies", W=w["W5"])] == ["FRDG999"]
    se = one(s, "cq01_series", W=w["W5"])
    assert (local(se["variable"]), se["verticalDatum"], se["coverageEnd"]) == \
        ("GroundwaterHead", "NGF-IGN69", "2026-10-18"), se
    assert [(r["layerOrder"], r["unitCode"]) for r in ask(s, "cq01_stack", W=w["W5"])] == [(1, "X"), (2, "Y")]

    rows = ask(s, "cq01_assignments", W=w["W6"])                     # an explicit unknown
    assert len(rows) == 1 and rows[0]["unit"] is None and rows[0]["unknownReason"], rows
    st = one(s, "cq01_status", W=w["W6"])
    assert st["status"] == "unknown" and st["reason"] == rows[0]["unknownReason"], st

    assert one(s, "cq01_status", W=d("facility/F1"))["status"] == "not_applicable"
    assert ask(s, "cq01_assignments", W=d("facility/F1")) == []
    assert not any(r["screenTopM"] or r["screenBottomM"] for k in w for r in ask(s, "cq01_assignments", W=w[k]))
    print("  1. CQ1 fixtures: supported, partial (missing depth kept), conflicting (both candidates), "
          "unknown (with its reason), not applicable; no screen from an investigation depth")


def test_cq3_fixture(s, u):
    def rel(unit):
        return {(r["upperCode"], r["lowerCode"], local(r["kind"]), r["polygonCode"],
                 tuple(sorted((r["intervening"] or "").split()))) for r in ask(s, "cq03_relations", U=u[unit])}
    assert rel("A") == {("A", "B", "DirectContact", 1, ()), ("A", "C", "IndirectOrdering", 1, ("B",))}
    assert rel("Y") == {("X", "Y", "DirectContact", 2, ()), ("Y", "Z", "DirectContact", 3, ())}
    assert not any(("X", "Z") == x[:2] for x in rel("X") | rel("Z")), "an ordering chained across polygons"
    st = one(s, "cq03_status", U=u["A"])
    assert (st["status"], st["polygons"]) == ("supported", 1), st
    assert one(s, "cq03_status", U=u["U"])["status"] == "unknown"    # monitored, but in no stack
    assert ask(s, "cq03_relations", U=u["U"]) == []
    assert one(s, "cq03_status", U=d("piezometer/W1"))["status"] == "not_applicable"
    print("  2. CQ3 fixtures: direct and indirect relations inside one stack, none across polygons; "
          "unknown for a unit in no stack")


def test_cq11_fixture(s):
    w1, w2 = d("piezometer/W1"), d("piezometer/W2")
    rows = ask(s, "cq11_neighbours", W=w1, r=5000.0, policy=MAIN)
    assert [(r["neighbourCode"], r["unitCode"], round(r["distanceM"], 6), r["depthDifferenceM"],
             local(r["confidence"]), r["selected"]) for r in rows] == \
        [("W2", "U", 4999.0, None, "Probable", True)], rows           # W3 is 5,001 m away
    assert [r["selected"] for r in ask(s, "cq11_neighbours", W=w1, r=5000.0, policy=CONF_ONLY)] == [False]
    assert [r["neighbourCode"] for r in ask(s, "cq11_neighbours", W=w2, r=5000.0, policy=MAIN)] == ["W3", "W1"]
    assert ask(s, "cq11_neighbours", W=w1, r=4000.0, policy=MAIN) == []
    assert one(s, "cq11_status", W=w1, r=4000.0)["status"] == "supported"    # searched: none
    st = one(s, "cq11_status", W=w1, r=6000.0)
    assert st["status"] == "partial" and st["ruleRadiusM"] == RADIUS, st
    assert one(s, "cq11_status", W=d("piezometer/W6"), r=5000.0)["status"] == "unknown"
    assert ask(s, "cq11_neighbours", W=d("piezometer/W4"), r=5000.0, policy=MAIN) == []
    assert one(s, "cq11_status", W=d("piezometer/W4"), r=5000.0)["status"] == "supported"
    assert one(s, "cq11_status", W=d("facility/F1"), r=5000.0)["status"] == "not_applicable"
    print("  3. CQ11 fixtures: 4,999 m in, 5,001 m out, missing depth difference kept missing, policy "
          "selection, empty but supported, partial beyond the rule radius, unknown without a unit")


def test_cq2_fixture(s):
    w1 = d("piezometer/W1")

    def cand(policy):
        return [(r["bnpeCode"], round(r["distanceM"], 6), r["rank"], local(r["resolution"]),
                 r["candidateCode"], local(r["confidence"]), r["selected"], r["alternatives"])
                for r in ask(s, "cq02_candidates", W=w1, r=5000.0, policy=policy)]
    main = cand(MAIN)
    assert main == [("F1", 100.0, 1, "ExactUnitResolution", "U", "Probable", True, None),
                    ("F2", 200.0, 1, "UnitGroupResolution", "group g", "Probable", True, None),
                    ("F4", 400.0, 1, "ExactUnitResolution", "U", "Possible", False, None),
                    ("F6", 500.0, 1, "ExactUnitResolution", "U", "Probable", True,
                     "rank 2: V (Possible)")], main                    # F5 is 20 km away
    allp, conf = cand(d("policy/all-links")), cand(CONF_ONLY)
    assert [r[6] for r in allp] == [True] * 4 and [r[6] for r in conf] == [False] * 4
    assert [r[:6] + r[7:] for r in allp] == [r[:6] + r[7:] for r in main] == [r[:6] + r[7:] for r in conf], \
        "a policy changed the evidence, not only the selection"
    rows = ask(s, "cq02_candidates", W=w1, r=5000.0, policy=MAIN)
    assert set(rows[0]["uses"].split()) == {"DrinkingWaterUse", "UseNotRecorded"}
    assert (rows[0]["firstYear"], rows[0]["lastYear"]) == (2020, 2020)
    un = ask(s, "cq02_unresolved", W=w1, r=5000.0)
    assert [(r["bnpeCode"], round(r["distanceM"], 6)) for r in un] == [("F3", 300.0)] and un[0]["unknownReason"]
    assert one(s, "cq02_status", W=w1, r=5000.0)["status"] == "supported"
    assert one(s, "cq02_status", W=d("piezometer/W6"), r=5000.0)["status"] == "unknown"
    assert one(s, "cq02_status", W=d("facility/F1"), r=5000.0)["status"] == "not_applicable"
    print("  4. CQ2 fixtures: exact and group-level candidates with their resolution, the alternative "
          "of a two-candidate borehole kept, the unknown reported apart; policies change the "
          "selection only")


def test_cq12_fixture(s):
    ext = d("extent/test")
    declared = {}
    for r in ask(s, "cq12_declared", year=2020, extent=ext):
        declared[r["use"]] = declared.get(r["use"], 0.0) + r["volumeM3"]
    assert declared == {"DrinkingWaterUse": 240.0, "IrrigationUse": 70.0, "UseNotRecorded": 5.0}, declared
    want = {
        MAIN: {("DrinkingWaterUse", "unit", "U"): 210.0, ("DrinkingWaterUse", "unresolved", None): 30.0,
               ("IrrigationUse", "unit group", "group g"): 20.0, ("IrrigationUse", "unresolved", None): 50.0,
               ("UseNotRecorded", "unit", "U"): 5.0},
        CONF_ONLY: {("DrinkingWaterUse", "unit", "U"): 10.0, ("DrinkingWaterUse", "unresolved", None): 230.0,
                    ("IrrigationUse", "unresolved", None): 70.0, ("UseNotRecorded", "unresolved", None): 5.0},
        d("policy/all-links"): {("DrinkingWaterUse", "unit", "U"): 240.0,
                                ("IrrigationUse", "unit group", "group g"): 20.0,
                                ("IrrigationUse", "unresolved", None): 50.0, ("UseNotRecorded", "unit", "U"): 5.0},
    }
    for policy, w in want.items():
        rows = ask(s, "cq12_accounting", year=2020, extent=ext, policy=policy)
        got = {(r["use"], r["allocation"], r["targetCode"]): r["volumeM3"] for r in rows}
        assert got == w, (local(str(policy)), got)
        for use, total in declared.items():   # the parts add up to the declared total, never more
            assert abs(sum(v for (u, _, _), v in got.items() if u == use) - total) < 1e-9, (policy, use)
        assert not any(t == "V" for _, _, t in got), "F6's alternative received volume"
    assert ask(s, "cq12_accounting", year=2019, extent=ext, policy=MAIN) == []   # no declaration: no row
    print("  5. CQ12 fixtures: the two-candidate borehole counted once (100 m³, never 200), unresolved "
          "and group-level volume kept apart, the parts add up to the declared total under every policy")


def test_cq7_fixture(s):
    w1 = d("piezometer/W1")
    crops = {r["code"]: (r["areaHa"], r["class"], local(r["irrigationAssumption"]), local(r["alignment"]))
             for r in ask(s, "cq07_crops", W=w1, year=2023)}
    assert crops == {"PEC": (4.0, "orchard", "UsuallyIrrigated", "pec"),
                     "AGR": (2.0, "citrus", "UsuallyIrrigated", "agr"),
                     "ZZZ": (1.0, "unmapped", None, "zzz")}, crops      # an override beats the group
    classes = {r["class"]: (r["areaHa"], r["codes"]) for r in ask(s, "cq07_classes", W=w1, year=2023)}
    assert classes == {"orchard": (4.0, 1), "citrus": (2.0, 1), "unmapped": (1.0, 1)}, classes
    assert sum(a for a, _ in classes.values()) == sum(c[0] for c in crops.values())   # unmapped kept
    dem = {local(r["property"]): (r["demandM3"], local(r["category"]), r["thresholdM3"])
           for r in ask(s, "cq07_demand", W=w1, year=2023)}
    assert dem == {"PotentialIrrigationDemandMain": (2000.0, "HighIrrigationDemand", 800.0),
                   "PotentialIrrigationDemandWide": (2500.0, None, None)}, dem
    assert one(s, "cq07_status", W=w1, year=2023)["status"] == "supported"
    for y in (2020, 2016):        # no RPG edition of 2020; 2016 has a demand estimate but no crops
        st = one(s, "cq07_status", W=w1, year=y)
        assert st["status"] == "unknown" and ask(s, "cq07_crops", W=w1, year=y) == [], (y, st)
    assert one(s, "cq07_status", W=d("facility/F1"), year=2023)["status"] == "not_applicable"
    print("  6. CQ7 fixtures: original codes, their classes (override before group) and alignments, "
          "the unmapped area kept in the total, the dated demand category; a 2023 edition does not "
          "answer 2020")


def test_cq8_fixture(s):
    w1 = d("piezometer/W1")

    def infl(policy):
        return {(r["driverCode"], local(r["resolution"])): (local(r["responseSign"]), local(r["eligibility"]),
                                                            local(r["confidence"]), r["viaCode"], r["selected"])
                for r in ask(s, "cq08_influences", W=w1, policy=policy)}
    main = infl(MAIN)
    assert main == {("F1", "ExactUnitResolution"): ("NegativeResponse", "EligibleConstraint", "Probable", "U", True),
                    ("F2", "UnitGroupResolution"): ("UnknownResponse", "IneligibleConstraint", "Probable", "g", True),
                    ("F4", "ExactUnitResolution"): ("NegativeResponse", "EligibleConstraint", "Possible", "U", False),
                    ("F6", "ExactUnitResolution"): ("NegativeResponse", "EligibleConstraint", "Probable", "U", True)}, main
    assert all(v[4] for v in infl(d("policy/all-links")).values())
    assert not any(v[4] for v in infl(CONF_ONLY).values())        # every facility path is probable or less
    con = {r["driverCode"]: (local(r["proxyReview"]), local(r["constraintApproval"]), r["constrained"])
           for r in ask(s, "cq08_influences", W=w1, policy=MAIN)}
    assert con == {"F1": ("AcceptedStatus", "AcceptedStatus", True), "F2": ("AcceptedStatus", "AcceptedStatus", False),
                   "F4": ("AcceptedStatus", "AcceptedStatus", False), "F6": ("AcceptedStatus", "AcceptedStatus", True)}, con
    # (F2: group-level, not eligible; F4: possible, not selected; the decisions accept pumping signs)
    st = one(s, "cq08_status", W=w1)
    assert (st["status"], st["drivers"], st["recharge"]) == ("partial", "PumpingDrawdown", "unknown"), st
    assert "not described by BD LISA" in st["reason"]             # W1's unit U: its outcrop is not known
    assert ask(s, "cq08_influences", W=d("piezometer/W6"), policy=MAIN) == []
    assert one(s, "cq08_status", W=d("piezometer/W6"))["status"] == "unknown"

    # recharge proxies: W7 (unit X at outcrop in its zone, 0.8 inside the cells), W8 (no Y outcrop in
    # its zone: a completed search; only the unit-wide sensitivity connects it), W2 (no search zone)
    w7, w8 = d("piezometer/W7"), d("piezometer/W8")
    r7 = {r["driverCode"]: r for r in ask(s, "cq08_influences", W=w7, policy=CONF_ONLY)}
    assert {k: (r["cellWeight"], local(r["mechanism"]), local(r["responseSign"]), local(r["eligibility"]),
                local(r["driverVariable"]), local(r["proxyFor"]), local(r["driverGroup"]), r["viaCode"],
                local(r["extent"]), r["selected"]) for k, r in r7.items()} == {
        "c1": (0.625, "DiffuseRecharge", "PositiveResponse", "EligibleConstraint", "EffectiveRainfall",
               "GroundwaterRecharge", "RechargeProxies", "X", "W7", True),
        "c2": (0.375, "DiffuseRecharge", "PositiveResponse", "EligibleConstraint", "EffectiveRainfall",
               "GroundwaterRecharge", "RechargeProxies", "X", "W7", True)}, r7
    assert all(set(r["omittedPathways"].split()) == {"LateralInflow", "VerticalLeakage", "RiverExchange",
                                                     "CanalReturnFlow"} for r in r7.values())
    assert all(r["distanceM"] is None and r["driverAttribution"] is None for r in r7.values())
    st = one(s, "cq08_status", W=w7)
    assert (st["status"], st["drivers"], st["recharge"]) == ("partial", "DiffuseRecharge", "derived"), st
    r8 = ask(s, "cq08_influences", W=w8, policy=MAIN)
    assert [(r["driverCode"], r["cellWeight"], local(r["extent"]), r["selected"]) for r in r8] == \
        [("c2", 1.0, "forcing-cells", True)], r8                   # the unit-wide sensitivity only
    assert [r["selected"] for r in ask(s, "cq08_influences", W=w8, policy=CONF_ONLY)] == [False]   # probable
    st = one(s, "cq08_status", W=w8)
    assert st["recharge"] == "none_found" and "completed search" in st["reason"], st
    assert one(s, "cq08_status", W=d("piezometer/W2"))["recharge"] == "unknown"        # no search zone
    # the facts without the rule outputs: W7's unit is at outcrop in its zone, so its recharge is
    # unknown, never "none"; W8's search found no outcrop of its unit, with or without the rules
    facts_only = to_store(cq_fixture()[0].g)
    assert one(facts_only, "cq08_status", W=w7)["recharge"] == "unknown"
    assert one(facts_only, "cq08_status", W=w8)["recharge"] == "none_found"
    # overlying-leakage recharge pathway under CQ8 (fixture from test_kg_rules)
    net = ontology_network()
    rules_g, shapes_g = rdflib.Graph().parse(RULES), rdflib.Graph().parse(SHAPES)
    fx_l = build_leakage_fixture()
    rec_l = rule_records(rules_g, "test", fx_l.g)
    g_l = fx_l.g + rec_l + run_rules(fx_l.g, rules_g, rec_l)
    conforms_l, _, res_l = check(g_l, shapes_g, net)
    assert conforms_l and violations(res_l) == 0, res_l
    sl = to_store(g_l)
    r_wl1 = {r["driverCode"]: r for r in ask(sl, "cq08_influences", W=d("piezometer/WL1"), policy=CONF_ONLY)}
    assert {k: (round(r["cellWeight"], 6), local(r["mechanism"]), local(r["responseSign"]),
                local(r["eligibility"]), r["viaCode"], r["selected"]) for k, r in r_wl1.items()} == {
        "c1": (0.7, "VerticalLeakage", "PositiveResponse", "EligibleConstraint", "LA", True),
        "c2": (0.3, "VerticalLeakage", "PositiveResponse", "EligibleConstraint", "LA", True)}, r_wl1
    assert all(set(r["omittedPathways"].split()) == {"LateralInflow", "RiverExchange", "CanalReturnFlow"}
               for r in r_wl1.values())
    assert "VerticalLeakage" in one(sl, "cq08_status", W=d("piezometer/WL1"))["drivers"].split()
    r_wl3 = {r["driverCode"]: r for r in ask(sl, "cq08_influences", W=d("piezometer/WL3"), policy=MAIN)}
    assert {k: (round(r["cellWeight"], 6), r["viaCode"], r["selected"]) for k, r in r_wl3.items()} == {
        "c1": (0.25, "LB", True), "c2": (0.75, "LB", True)}, r_wl3
    assert all(not r["selected"] for r in ask(sl, "cq08_influences", W=d("piezometer/WL3"), policy=CONF_ONLY))
    assert not any(local(r["mechanism"]) == "VerticalLeakage"
                   for k in ("WL2", "WL4") for r in ask(sl, "cq08_influences", W=d(f"piezometer/{k}"), policy=MAIN))
    print("  7. CQ8 fixtures: a supported pumping path gives a conditional non-increasing sign, a "
          "group-level path no sign; an unaccepted segment blocks the path; recharge proxies (diffuse "
          "and overlying vertical leakage): one per cell over the outcrop of the well's unit or the "
          "unit directly above it, non-decreasing, with the pathways they omit; none for a unit "
          "without outcrop in the zone (a completed search), unknown without a search or a derivation")


def test_cq4_fixture(s, u):
    zone, forcing, rule = d("outcrop-zone/W1"), d("extent/forcing-cells"), d("rule/outcrop-coverage")
    cov = one(s, "cq04_coverage", U=u["X"], S=zone)
    assert (cov["outcropAreaM2"], cov["coveredAreaM2"], cov["coveredFraction"], cov["polygons"], cov["rule"]) == \
        (1.0e6, 8.0e5, 0.8, 1, str(rule)), cov
    cells = [(local(r["cell"]), r["weight"], r["coveredAreaM2"], r["effectiveRainfallIn"], r["soilDrainageIn"])
             for r in ask(s, "cq04_cells", U=u["X"], S=zone)]
    assert cells == [("c1", 0.625, 5.0e5, "forcing_weekly.parquet [cell_id = c1, column PE]", None),
                     ("c2", 0.375, 3.0e5, "forcing_weekly.parquet [cell_id = c2, column PE]", None)], cells
    out = [(r["polygonCode"], r["areaInExtentM2"], r["areaInCellsM2"]) for r in ask(s, "cq04_outcrop", U=u["X"], S=zone)]
    assert out == [(2, 1.0e6, 8.0e5)], out
    status = {k: (r["status"], r["reason"]) for k, uu, ss in (
        ("A", u["A"], zone), ("X", u["X"], zone), ("B", u["B"], zone), ("Y in zone", u["Y"], zone),
        ("Y in forcing", u["Y"], forcing), ("U", u["U"], zone), ("a well", d("piezometer/W1"), zone),
        ("a crop zone", u["A"], d("zone/W1"))) for r in [one(s, "cq04_status", U=uu, S=ss)]}
    assert {k: v[0] for k, v in status.items()} == {
        "A": "supported", "X": "partial", "B": "supported", "Y in zone": "supported", "Y in forcing": "partial",
        "U": "unknown", "a well": "not_applicable", "a crop zone": "not_applicable"}, status
    assert status["B"][1].startswith("no mapped outcrop") and "not described by BD LISA" in status["U"][1]
    y = one(s, "cq04_status", U=u["Y"], S=forcing)      # Y: 1 of its 1.25 km² inside the forcing extent
    assert y["status"] == "partial" and y["reason"].startswith("S clips the unit") and y["unitShareInS"] == 0.8, y
    assert one(s, "cq04_coverage", U=u["X"], S=zone)["unitShareInS"] == 0.5   # a search zone: reported only
    assert ask(s, "cq04_coverage", U=u["B"], S=zone) == [] and ask(s, "cq04_cells", U=u["B"], S=zone) == []
    # the facts without the rule outputs: the outcrop of A is there, its coverage is not, so the answer
    # is unknown, never "no mapped outcrop" (Codex review of 2026-10-26, §1)
    facts_only = to_store(cq_fixture()[0].g)
    st = one(facts_only, "cq04_status", U=u["A"], S=zone)
    assert st["status"] == "unknown" and "no coverage was derived" in st["reason"], st
    assert one(facts_only, "cq04_status", U=u["B"], S=zone)["status"] == "supported"   # searched: none
    print("  8. CQ4 fixtures: outcrop, covered fraction 0.8 and weights 0.625 / 0.375 renormalised over the "
          "covered part; no outcrop of B in S (supported, not zero recharge); U not in BD LISA (unknown); "
          "a unit-wide extent that clips the unit: partial; outcrop facts without a derived coverage: "
          "unknown, not a negative answer")


RZ = {k: d(f"reach-zone/{k}") for k in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12")}


def test_cq5_fixture(s, u):
    """The river cases of tests/test_kg_rules.add_rivers, plus C as a second candidate of R2 and R4
    and statement S6 (cq_fixture)."""
    got = {k: [(r["watercourseCode"], r["unitCode"], r["type"], r["lengthOnOutcropM"], r["lengthOverCoverM"],
                r["coverUnits"], r["pieces"], r["statements"], r["localizedStatements"]) for r in ask(s, "cq05_associations", S=z)]
           for k, z in RZ.items()}
    assert got == {"R1": [("WC1", "X", "OnOutcrop", 1500.0, None, None, 1, 1, 1)],     # S1, and S7 localised
                   "R2": [("WC2", "Z", "OverCover", None, 1200.0, "Y", 1, 0, 0)],
                   "R3": [("WC1", "B", "DocumentedLateral", None, None, None, 1, 1, 0)],
                   "R4": [("WC1", "X", "OnOutcrop", 900.0, None, None, 2, 0, 0)],     # 50 m off the map not counted
                   "R5": [("WC1", "X", "OnOutcrop", 600.0, None, None, 1, 2, 0)],
                   "R6": [("WC3", "A", "OnOutcrop", 1000.0, None, None, 1, 0, 0)],
                   "R7": [("WC1", "X", "OnOutcrop", 500.0, None, None, 2, 1, 1)],
                   "R8": [], "R9": [],                                              # off the map; S7 locates nothing
                   "R10": [("WC4", "X", "OnOutcrop", 1200.0, None, None, 2, 2, 0)],
                   "R11": [("WC4", "X", "OnOutcrop", 700.0, None, None, 1, 2, 0)],
                   "R12": [("WC4", "X", "OnOutcrop", 700.0, None, None, 1, 2, 0)]}, got
    cases = {"X in R1": (u["X"], RZ["R1"]), "Z in R2": (u["Z"], RZ["R2"]), "C in R2": (u["C"], RZ["R2"]),
             "B in R3": (u["B"], RZ["R3"]), "X in R4": (u["X"], RZ["R4"]), "C in R4": (u["C"], RZ["R4"]),
             "X in R5": (u["X"], RZ["R5"]), "A in R6": (u["A"], RZ["R6"]), "Y in R1": (u["Y"], RZ["R1"]),
             "U in R1": (u["U"], RZ["R1"]), "a well": (d("piezometer/R1"), RZ["R1"]),
             "an outcrop zone": (u["X"], d("outcrop-zone/W1")),
             "X in R7": (u["X"], RZ["R7"]), "B in R8": (u["B"], RZ["R8"]), "B in R9": (u["B"], RZ["R9"]),
             "X in R10": (u["X"], RZ["R10"]), "X in R11": (u["X"], RZ["R11"]), "X in R12": (u["X"], RZ["R12"])}
    st = {k: one(s, "cq05_status", U=uu, S=ss) for k, (uu, ss) in cases.items()}
    assert {k: v["status"] for k, v in st.items()} == {
        "X in R1": "supported", "Z in R2": "partial", "C in R2": "supported", "B in R3": "supported",
        "X in R4": "partial", "C in R4": "partial", "X in R5": "conflicting", "A in R6": "partial",
        "Y in R1": "unknown", "U in R1": "unknown", "a well": "not_applicable",
        "an outcrop zone": "not_applicable",
        "X in R7": "partial",            # documented (S1), but 40 m off the map: incomplete (Codex Q2)
        "B in R8": "partial",            # nothing on the map; 60 m of river off it
        "B in R9": "supported",          # S7 is about an aggregate holding B: no documented lateral (R1)
        "X in R10": "supported",         # opposite states for adjacent stretches: variation (R4)
        "X in R11": "supported",         # opposite states for one stretch in disjoint periods: variation
        "X in R12": "conflicting"}, {k: (v["status"], v["reason"]) for k, v in st.items()}   # one undated
    assert "contradiction under comparable conditions" in st["X in R5"]["reason"]
    assert "unresolved" in st["X in R12"]["reason"] and "undated" in st["X in R12"]["reason"]
    assert "variation" in st["X in R10"]["reason"] and "variation" in st["X in R11"]["reason"]
    assert "40 m of the zone's river reaches lie off the geological map" in st["X in R7"]["reason"]
    assert st["B in R8"]["reason"].startswith("no association found, but 60 m")
    assert st["B in R9"]["reason"].startswith("no searched watercourse")
    assert (st["X in R11"]["evidencePeriods"], st["X in R12"]["evidencePeriods"], st["X in R1"]["evidencePeriods"]) == \
        ("dated", "dated and undated", "undated")
    t2011 = one(s, "cq05_status", U=u["X"], S=RZ["R11"], T0=DATE("2010-01-01"), T1=DATE("2012-12-31"))
    assert (t2011["status"], t2011["evidencePeriods"]) == ("supported", "dated") and "variation" not in t2011["reason"], t2011
    t2017 = one(s, "cq05_status", U=u["X"], S=RZ["R12"], T0=DATE("2017-01-01"), T1=DATE("2017-12-31"))
    assert t2017["status"] == "conflicting" and "unresolved" in t2017["reason"], t2017   # S11 undated still counts
    assert (st["X in R1"]["associations"], st["B in R3"]["associations"], st["C in R2"]["associations"]) == \
        ("OnOutcrop", "DocumentedLateral", "")
    assert st["C in R2"]["reason"].startswith("no searched watercourse") and "completed search" in st["C in R2"]["reason"]
    assert "off the geological map" in st["C in R4"]["reason"]
    assert st["X in R4"]["reason"].startswith("associated by geometry only")
    assert st["Y in R1"]["reason"].startswith("not searched") and "not described by BD LISA" in st["U in R1"]["reason"]

    def stm(k, unit):
        return [(local(r["statement"]), r["applies"], r["listedBecause"], r["direction"], r["hedging"])
                for r in ask(s, "cq05_statements", S=RZ[k], U=u[unit])]
    assert stm("R1", "X") == [("S1", True, "applies", "AquiferToSurface", "StatedFinding"),
                              ("S7", False, "localised from an aggregate", "AquiferToSurface", "StatedFinding"),
                              ("S5", False, "stretch not delimited", "SurfaceToAquifer", "StatedFinding")], stm("R1", "X")
    assert stm("R9", "B") == [("S7", False, "section in zone", "AquiferToSurface", "StatedFinding")], stm("R9", "B")
    subj = {local(r["statement"]): (r["subject"], r["temporalScope"], r["method"])
            for r in ask(s, "cq05_statements", S=RZ["R12"], U=u["X"])}
    assert subj == {"S8": ("unit", "dated", "DifferentialGauging"), "S11": ("unit", "undated", "SynthesisStatement")}, subj
    t = {local(r["statement"]): r["temporalScope"] for r in ask(s, "cq05_statements", S=RZ["R12"], U=u["X"],
                                                                T0=DATE("2018-01-01"), T1=DATE("2020-12-31"))}
    assert t == {"S8": "outside the requested period", "S11": "undated"}, t
    assert [r["subject"] for r in ask(s, "cq05_statements", S=RZ["R9"], U=u["B"])] == ["aggregate"]
    assert stm("R5", "X") == [("S3", True, "applies", "NoExchange", "StatedFinding"),     # kept side by side
                              ("S4", True, "applies", "SurfaceToAquifer", "StatedFinding"),
                              ("S5", False, "stretch not delimited", "SurfaceToAquifer", "StatedFinding")], stm("R5", "X")
    assert stm("R3", "B") == [("S2", True, "applies", "ExchangeEquilibrium", "StatedFinding")]
    assert stm("R4", "X") == [("S5", False, "stretch not delimited", "SurfaceToAquifer", "StatedFinding")]
    assert stm("R1", "C") == [("S6", False, "section in zone", "NoExchange", "StatedFinding")]   # no well monitors C
    r = ask(s, "cq05_statements", S=RZ["R1"], U=u["X"])[0]
    assert (r["section"], r["document"], r["page"], r["quote"], r["unitAsNamed"], local(r["unitMapping"]), r["state"]) == \
        ("section FRDRT1", "test report", "1", "a verbatim quote of statement S1", "unit X", "UnitListedBySource",
         "low flow (fixture)"), r

    gz = [(r["gaugeCode"], r["distanceM"], r["position"], r["alongRiverM"], r["inPool"], r["used"])
          for r in ask(s, "cq05_gauges", S=RZ["R1"])]
    assert gz == [("G3", 500.0, "AlongZoneStretch", 0.0, False, False),     # nearest, but not in the pool
                  ("G1", 1000.0, "UpstreamOfZone", 2000.0, True, True),
                  ("G2", 3000.0, "DownstreamOfZone", 5000.0, True, False)], gz
    g1 = next(r for r in ask(s, "cq05_gauges", S=RZ["R1"]) if r["gaugeCode"] == "G1")
    assert (g1["observedTrainingWeeks"], g1["trainingWeeks"], g1["coverageStart"], g1["coverageEnd"]) == \
        (700, 783, "2005-01-02", "2026-10-18"), g1
    assert [(r["gaugeCode"], r["position"], r["alongRiverM"], r["used"]) for r in ask(s, "cq05_gauges", S=RZ["R3"])] == \
        [("G3", "OffMainStem", None, False), ("G2", "DownstreamOfZone", 3000.0, True), ("G1", "UpstreamOfZone", 6000.0, False)]
    assert [(r["gaugeCode"], r["inPool"], r["used"]) for r in ask(s, "cq05_gauges", S=RZ["R6"])] == [("G5", False, False)]
    # the facts without the rule outputs: pieces on X's outcrop, or a documented exchange of B with a
    # section of the zone, without an association: unknown, never "none found"; C in R2, where no fact
    # leads to an association, is a completed search with or without the rules
    facts_only = to_store(cq_fixture()[0].g)
    for uu, z in ((u["X"], RZ["R1"]), (u["B"], RZ["R3"]), (u["Z"], RZ["R2"])):
        st = one(facts_only, "cq05_status", U=uu, S=z)
        assert st["status"] == "unknown" and "missing or stale" in st["reason"], st
    assert one(facts_only, "cq05_status", U=u["C"], S=RZ["R2"])["status"] == "supported"
    print("  9. CQ5 fixtures: on outcrop, over cover (cover unit named) and documented lateral associations; "
          "an exchange documented (supported), only geometric (partial), independence beside an exchange "
          "(conflicting, both kept); a statement without a delimited stretch listed, never applied; the "
          "nearest pool gauge used, a nearer gauge outside the pool listed; a unit no well of the zone "
          "monitors: not searched; off-map reaches: an incomplete search, also beside a documented "
          "association; facts without rule outputs: unknown; an aggregate statement localised on outcrop, "
          "never a documented lateral; opposite states for adjacent stretches or disjoint periods: "
          "variation, with an undated one: unresolved; requested periods filter dated statements")


def test_cq6_fixture(s, u):
    cases = {"X in R1": (u["X"], RZ["R1"]), "A in R6": (u["A"], RZ["R6"]), "Z in R2": (u["Z"], RZ["R2"]),
             "X in R4": (u["X"], RZ["R4"]), "C in R4": (u["C"], RZ["R4"]), "Y in R1": (u["Y"], RZ["R1"]),
             "U in R1": (u["U"], RZ["R1"]), "an outcrop zone": (u["X"], d("outcrop-zone/W1"))}
    st = {k: one(s, "cq06_status", U=uu, S=ss) for k, (uu, ss) in cases.items()}
    assert {k: (v["status"], v["documented"], v["stated"]) for k, v in st.items()} == {
        "X in R1": ("partial", True, True), "A in R6": ("partial", True, False), "Z in R2": ("supported", False, False),
        "X in R4": ("supported", False, False), "C in R4": ("supported", False, False),
        "Y in R1": ("unknown", False, False), "U in R1": ("unknown", False, False),
        "an outcrop zone": ("not_applicable", False, False)}, {k: (v["status"], v["reason"]) for k, v in st.items()}
    assert "states canal return flow" in st["X in R1"]["reason"] and "hedged" in st["A in R6"]["reason"]
    assert st["Z in R2"]["reason"].startswith("no BD TOPO canal reach") and st["Y in R1"]["reason"].startswith("not searched")
    chain = [(r["lengthOnOutcropM"], r["canals"], r["intakes"], r["intakesWithWatercourse"], r["commandArea"],
              local(r["statement"]), r["direction"], r["hedging"], r["document"], r["page"])
             for r in ask(s, "cq06_chain", S=RZ["R1"], U=u["X"])]
    assert chain == [(800.0, "reach k1", 1, 0, "not mapped", "C1", "SurfaceToAquifer", "StatedFinding",
                      "test report", "1"),
                     (800.0, "reach k1", 1, 0, "not mapped", "C3", "SurfaceToAquifer", "StatedFinding",
                      "test report", "1"),
                     (800.0, "reach k1", 1, 0, "not mapped", "C4", "SurfaceToAquifer", "StatedFinding",
                      "test report", "1")], chain
    assert [(local(r["statement"]), r["subject"]) for r in ask(s, "cq06_chain", S=RZ["R1"], U=u["X"])] == \
        [("C1", "unit"), ("C3", "aggregate, localised by the outcrop"), ("C4", "unit")]
    assert [local(r["statement"]) for r in ask(s, "cq06_chain", S=RZ["R7"], U=u["X"])] == ["C1", "C3"]   # not C4 (R1's)
    assert [(r["lengthOnOutcropM"], local(r["statement"]), r["hedging"]) for r in ask(s, "cq06_chain", S=RZ["R6"], U=u["A"])] == \
        [(400.0, "C2", "HedgedFinding"), (400.0, "C3", "StatedFinding")]
    assert ask(s, "cq06_chain", S=RZ["R2"], U=u["Z"]) == []
    facts_only = to_store(cq_fixture()[0].g)
    st = one(facts_only, "cq06_status", U=u["X"], S=RZ["R1"])
    assert st["status"] == "unknown" and "missing or stale" in st["reason"], st
    assert one(facts_only, "cq06_status", U=u["Z"], S=RZ["R2"])["status"] == "supported"
    print("  10. CQ6 fixtures: a canal on the unit's outcrop with a stated return statement, and one with a hedged "
          "statement: partial chains (no command area, no local return amount); no canal on the outcrop: a "
          "completed search; a unit no well of the zone monitors: not searched; facts without rule outputs: unknown")


def test_cq8_rivers_fixture(s, g):
    """CQ8 for the river and canal fixture (R1-R6), and the statuses on graphs whose rule outputs are
    missing (facts only) or lack the river or the canal influences."""
    def infl(k, policy=MAIN):
        return {local(r["mechanism"]): (r["driverCode"], local(r["responseSign"]), local(r["eligibility"]),
                                        local(r["driverVariable"]), local(r["proxyFor"]), local(r["driverGroup"]),
                                        r["viaCode"], r["associationType"], local(r["extent"]), local(r["confidence"]),
                                        r["selected"])
                for r in ask(s, "cq08_influences", W=d(f"piezometer/{k}"), policy=policy)}
    river = ("RiverDischarge", "RiverStage", "RiverDischargeGroup")
    canal = ("CanalDiversionVolume", None, "SummerDemand")
    want = {"R1": {"RiverExchange": ("G1", "PositiveResponse", "EligibleConstraint", *river, "X", "OnOutcrop", "R1"),
                   "CanalReturnFlow": ("canal-intakes:plain", "PositiveResponse", "EligibleConstraint", *canal, "X", None, "R1")},
            "R2": {"RiverExchange": ("G4", "UnknownResponse", "IneligibleConstraint", *river, "Z", "OverCover", "R2")},
            "R3": {"RiverExchange": ("G2", "PositiveResponse", "EligibleConstraint", *river, "B", "DocumentedLateral", "R3")},
            "R4": {"RiverExchange": ("G1", "PositiveResponse", "IneligibleConstraint", *river, "X", "OnOutcrop", "R4")},
            "R5": {"RiverExchange": ("G1", "PositiveResponse", "IneligibleConstraint", *river, "X", "OnOutcrop", "R5")},
            "R6": {"CanalReturnFlow": ("canal-intakes:plain", "PositiveResponse", "IneligibleConstraint", *canal, "A", None, "R6")},
            "R7": {"RiverExchange": ("G1", "PositiveResponse", "EligibleConstraint", *river, "X", "OnOutcrop", "R7"),
                   "CanalReturnFlow": ("canal-intakes:plain", "PositiveResponse", "EligibleConstraint", *canal, "X", None, "R7")}}
    for k, w in want.items():
        got = infl(k)
        assert got == {m: v + ("Confident", True) for m, v in w.items()}, (k, got)
        assert all(v[-1] for v in infl(k, CONF_ONLY).values())            # confident attributions
    reasons = {(k, local(r["mechanism"])): r["eligibilityReason"] for k in want
               for r in ask(s, "cq08_influences", W=d(f"piezometer/{k}"), policy=MAIN)}
    assert "doi:10.3133/tm6A16" in reasons[("R1", "RiverExchange")] and "Gate 3" in reasons[("R1", "RiverExchange")]
    assert "vertical leakage" in reasons[("R2", "RiverExchange")]
    assert "geometric only" in reasons[("R4", "RiverExchange")] and "independent" in reasons[("R5", "RiverExchange")]
    assert "only a synthesis" in reasons[("R6", "CanalReturnFlow")]
    st = {k: one(s, "cq08_status", W=d(f"piezometer/{k}"))
          for k in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "W7", "W1")}
    assert {k: (v["status"], v["river"], v["canal"]) for k, v in st.items()} == {
        "R1": ("partial", "derived", "derived"), "R2": ("partial", "derived", "none_found"),
        "R3": ("partial", "derived", "none_found"), "R4": ("partial", "derived", "none_found"),
        "R5": ("partial", "derived", "none_found"), "R6": ("partial", "no_pool_gauge", "derived"),
        "R7": ("partial", "derived", "derived"),
        "R8": ("partial", "unknown", "unknown"),         # only off-map reaches: never a completed negative (Codex Q1)
        "R9": ("partial", "none_found", "none_found"),
        "R10": ("partial", "no_pool_gauge", "none_found"),
        "W7": ("partial", "unknown", "unknown"), "W1": ("partial", "unknown", "unknown")}, st
    assert "60 m of the zone's river reaches lie off the geological map" in st["R8"]["riverReason"]
    assert "70 m of the zone's canal reaches lie off the geological map" in st["R8"]["canalReason"]
    # the decision layer: river and canal signs are pending (candidate) in the fixture policies, so no
    # eligible river or canal sign constrains a model
    dec = {(k, local(r["mechanism"])): (r["selected"], local(r["eligibility"]), local(r["proxyReview"]),
                                        local(r["constraintApproval"]), r["constrained"])
           for k in ("R1", "R7") for r in ask(s, "cq08_influences", W=d(f"piezometer/{k}"), policy=MAIN)}
    assert all(v[:2] == (True, "EligibleConstraint") and v[2:] == ("CandidateStatus", "CandidateStatus", False)
               for v in dec.values()), dec
    assert set(st["R1"]["drivers"].split()) == {"CanalReturnFlow", "RiverExchange"}
    assert st["W7"]["riverReason"] == "the well has no reach search zone" and "BD LISA" in st["W1"]["riverReason"]
    assert "no pool gauge" in st["R6"]["riverReason"] or "none has a gauge of arm C's pool" in st["R6"]["riverReason"]

    # incomplete rule outputs: never a negative answer
    def without(mech):
        drop = set(g.subjects(L.mechanism, mech))
        g2 = rdflib.Graph()
        for t in g:
            if t[0] not in drop:
                g2.add(t)
        return to_store(g2)
    st = one(without(L.RiverExchange), "cq08_status", W=d("piezometer/R1"))
    assert (st["river"], st["canal"]) == ("unknown", "derived") and "missing or stale" in st["riverReason"], st
    st = one(without(L.CanalReturnFlow), "cq08_status", W=d("piezometer/R1"))
    assert (st["river"], st["canal"]) == ("derived", "unknown") and "missing or stale" in st["canalReason"], st
    facts_only = to_store(cq_fixture()[0].g)
    st = {k: one(facts_only, "cq08_status", W=d(f"piezometer/{k}")) for k in ("R1", "R3", "R6")}
    assert {k: (v["river"], v["canal"]) for k, v in st.items()} == {
        "R1": ("unknown", "unknown"), "R3": ("unknown", "none_found"), "R6": ("unknown", "unknown")}, st
    print("  11. CQ8 river and canal fixtures: the nearest pool gauge drives a river influence, non-decreasing "
          "and eligible on outcrop or documented lateral with a documented exchange, conditional over cover, "
          "ineligible when only geometric or contradicted; canal influences only where a return is documented, "
          "eligible only when stated; a river without a pool gauge: no influence, a reported gap; missing "
          "rule outputs: unknown, never none_found")


# ----------------------------------------------------------------------------------- 2. data
def test_data(store):
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    pz = iris(store, "SELECT ?c ?w WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?c }")
    assert set(pz) == set(wells["code_bss"]), "piezometers differ from the dataset's wells"

    # CQ1: the two anchors of the CQ document
    rows = ask(store, "cq01_assignments", W=pz["10964X0119/NYLS-1"])
    assert [(r["unitCode"], r["investigationDepthM"]) for r in rows] == [("671AA00", 97.0)], rows
    assert [r["unitCode"] for r in ask(store, "cq01_stack", W=pz["10906X0039/C2-1"])] == ["718BP02", "671AA00"]
    # CQ1: every well against the dataset, the BD LISA polygons and their stacks
    poly = pyogrio.read_dataframe(GPKG, layer="POLYG_ELEMENTAIRES", columns=["codepoly"]).to_crs(CRS_L93)
    x, y = l93(wells["x"], wells["y"])
    pts = gpd.GeoDataFrame(wells[["code_bss"]], geometry=gpd.points_from_xy(x, y), crs=CRS_L93)
    inside = gpd.sjoin(pts, poly, predicate="intersects").groupby("code_bss")["codepoly"].agg(
        lambda c: {int(v) for v in c})
    pile = pyogrio.read_dataframe(GPKG, layer="TABLE_PILE_ENTITES_NIV3", read_geometry=False)
    pile = pile.assign(cp=pile["CodePoly"].astype(int)).sort_values(["cp", "OrdRelatif"])
    stack_of = pile.groupby("cp")["CodeEH"].agg(list)
    statuses = {}
    for _, w in wells.iterrows():
        rows = ask(store, "cq01_assignments", W=pz[w["code_bss"]])
        units = [r["unitCode"] for r in rows if r["unitCode"]]
        want = [w["code_bdlisa"]] if isinstance(w["code_bdlisa"], str) else []
        assert units == want, (w["code_bss"], units, want)
        depth = w["profondeur_investigation"]
        assert all((r["investigationDepthM"] is None) == pd.isna(depth) for r in rows), w["code_bss"]
        assert all(pd.isna(depth) or abs(r["investigationDepthM"] - depth) < 1e-9 for r in rows)
        assert not any(r["screenTopM"] or r["screenBottomM"] for r in rows), "a screen appeared"
        assert all(r["source"] and r["release"] for r in rows), w["code_bss"]
        st = ask(store, "cq01_stack", W=pz[w["code_bss"]])
        cps = {r["polygonCode"] for r in st}
        assert len(cps) == 1 and cps <= inside.get(w["code_bss"], set()), (w["code_bss"], cps)
        assert [r["unitCode"] for r in st] == stack_of[cps.pop()], w["code_bss"]
        statuses[w["code_bss"]] = one(store, "cq01_status", W=pz[w["code_bss"]])["status"]
    want = {c: ("unknown" if not isinstance(u, str) else "partial" if pd.isna(z) else "supported")
            for c, u, z in zip(wells["code_bss"], wells["code_bdlisa"], wells["profondeur_investigation"])}
    assert statuses == want, {c: (statuses[c], want[c]) for c in want if statuses[c] != want[c]}
    n = pd.Series(statuses).value_counts().to_dict()

    # CQ3: every unit of the graph, against the BD LISA stacks of the graph's polygons
    units = iris(store, "SELECT ?c ?u WHERE { ?u lulcw:bdlisaCode ?c }")
    polys = {int(c) for c in iris(store, "SELECT ?c ?p WHERE { ?p a lulcw:ElementaryPolygon ; lulcw:polygonCode ?c }")}
    oracle = oracle_relations(polys)
    in_stack = {c for c in units if any(c in stack_of[p] for p in polys if p in stack_of.index)}
    n_rel = 0
    for code, unit in units.items():
        got = {(r["polygonCode"], r["upperCode"], r["lowerCode"], local(r["kind"]),
                tuple(sorted((r["intervening"] or "").split()))) for r in ask(store, "cq03_relations", U=unit)}
        assert got == {o for o in oracle if code in o[1:3]}, code
        n_rel += len(got)
        assert one(store, "cq03_status", U=unit)["status"] == ("supported" if code in in_stack else "unknown"), code

    # CQ11: every well, against the same-unit pairs of the dataset
    w = wells.assign(x93=x, y93=y)
    w = w[w["code_bdlisa"].notna()]
    pairs = {}
    for _, a in w.iterrows():
        for _, b in w.iterrows():
            if a["code_bss"] != b["code_bss"] and a["code_bdlisa"] == b["code_bdlisa"]:
                dist = float(np.hypot(a["x93"] - b["x93"], a["y93"] - b["y93"]))
                if dist <= RADIUS:
                    za, zb = a["profondeur_investigation"], b["profondeur_investigation"]
                    pairs.setdefault(a["code_bss"], {})[b["code_bss"]] = (
                        dist, abs(za - zb) if pd.notna(za) and pd.notna(zb) else None)
    admits = {MAIN: {"Confident", "Probable"}, CONF_ONLY: {"Confident"}}
    n_links = 0
    for code, iri in pz.items():
        for policy, levels in admits.items():
            rows = ask(store, "cq11_neighbours", W=iri, r=RADIUS, policy=policy)
            got = {r["neighbourCode"]: (r["distanceM"], r["depthDifferenceM"]) for r in rows}
            want = pairs.get(code, {})
            assert set(got) == set(want), (code, sorted(set(got) ^ set(want)))
            for k, (dist, dz) in want.items():
                assert abs(got[k][0] - dist) < 0.15 and (dz is None) == (got[k][1] is None), (code, k)
                assert dz is None or abs(got[k][1] - dz) < 1e-6, (code, k)
            assert all(r["selected"] == (local(r["confidence"]) in levels) for r in rows), (code, policy)
        n_links += len(pairs.get(code, {}))
        st = one(store, "cq11_status", W=iri, r=RADIUS)["status"]
        assert st == ("supported" if code in set(w["code_bss"]) else "unknown"), (code, st)
    print(f"  12. data: CQ1 anchors hold; {len(pz)} wells (statuses {n}) = the dataset, the BD LISA "
          f"polygons and stacks, no screen; CQ3 {len(units)} units, {n_rel} relation-polygon rows = the "
          f"stacks ({len(units) - len(in_stack)} units in no stack: unknown); CQ11 {n_links // 2} "
          f"neighbour pairs = the dataset, selections follow the policies")
    test_data_pumps(store, wells, pz, x, y)
    test_data_landuse(store, wells, pz)


BNPE_USE = {"AEP": "DrinkingWaterUse", "IRR": "IrrigationUse", "IND": "IndustryUse",
            "CAN": "CanalSupplyUse", "ENE": "EnergyUse"}   # BNPE code_usage -> lulcw water use
ADMITS = {"main": {"confident", "probable"}, "confident-only": {"confident"},
          "all-links": {"confident", "probable", "possible"}}


def pump_oracle():
    """Facilities (BNPE snapshot, groundwater) with Lambert-93 points, and each facility's rank-1
    candidate with its confidence at the two resolutions, restated from the attribution table of
    task 12.3 and its rule evaluation: a measured rule (flag_true, flag_false) is probable at a
    resolution only if it fired on enough recorded boreholes, at enough precision, for the
    facility's main use; where the exact unit is less certain than its group, the group keeps the
    table's confidence."""
    bnpe = load_bnpe(BNPE_SNAPSHOT)
    gw = bnpe[bnpe["source"] == "groundwater"].copy()
    fac = gw.groupby("code_ouvrage")[["longitude", "latitude"]].first()
    fac["x93"], fac["y93"] = l93(fac["longitude"], fac["latitude"])
    attr = pd.read_parquet(INTERIM / "pump_unit_attribution.parquet")
    use_main = pd.read_parquet(INTERIM / "pump_unit_evidence.parquet").set_index("code_ouvrage")["usage_main"]
    ev = json.loads((INTERIM / "pump_unit_attribution_eval.json").read_text())["rules"]
    rank = {"possible": 0, "probable": 1, "confident": 2}
    best = attr.dropna(subset=["unit"]).sort_values("rank").groupby("code_ouvrage").first()
    exact, group = {}, {}
    for code, r in best.iterrows():
        conf = r["confidence"]
        exact[code] = conf
        if r["rule"] in ("flag_true", "flag_false"):
            e = ev[r["rule"]]
            ok = (e["fires_on"] >= pa.MIN_EVAL and e["precision_entity"] >= pa.PRECISION_PROBABLE
                  and use_main.get(code) in e["by_use"])
            e_conf = "probable" if ok else "possible"
            if rank[e_conf] < rank[conf]:
                exact[code], group[code] = e_conf, conf
    best = best.assign(exact_conf=pd.Series(exact), group_conf=pd.Series(group))
    return gw, fac, attr, best


def test_data_pumps(store, wells, pz, x, y):
    gw, fac, attr, best = pump_oracle()
    with_unit = attr.dropna(subset=["unit"])
    with_unit = with_unit[with_unit["code_ouvrage"].isin(fac.index)].join(fac[["x93", "y93"]], on="code_ouvrage")
    unresolved = fac[~fac.index.isin(set(with_unit["code_ouvrage"]))]
    rule_of = attr.set_index(["code_ouvrage", "rank"])["rule"]

    # CQ2: every well with a unit, against the attribution table and the BNPE points
    w = wells.assign(x93=x, y93=y)
    n_exact = n_group = n_unres = n_infl = 0
    for _, b in w.iterrows():
        iri = pz[b["code_bss"]]
        if not isinstance(b["code_bdlisa"], str):
            assert one(store, "cq02_status", W=iri, r=RADIUS)["status"] == "unknown"
            assert one(store, "cq08_status", W=iri)["status"] == "unknown"
            continue
        rows = ask(store, "cq02_candidates", W=iri, r=RADIUS, policy=MAIN)
        m = with_unit[with_unit["unit"] == b["code_bdlisa"]]
        dist = np.hypot(m["x93"] - b["x93"], m["y93"] - b["y93"])
        want = {(c, int(k)): float(dd) for c, k, dd in zip(m["code_ouvrage"], m["rank"], dist) if dd <= RADIUS}
        got = {(r["bnpeCode"], r["rank"]): r["distanceM"] for r in rows if local(r["resolution"]) == "ExactUnitResolution"}
        assert set(got) == set(want), (b["code_bss"], sorted(set(got) ^ set(want))[:5])
        assert all(abs(got[k] - want[k]) < 0.15 for k in want), b["code_bss"]
        for r in rows:
            assert r["selected"] == (local(r["confidence"]).lower() in ADMITS["main"]), r
            if local(r["resolution"]) == "UnitGroupResolution":   # the split of a measured rule
                assert rule_of[(r["bnpeCode"], r["rank"])] in ("flag_true", "flag_false"), r
                n_group += 1
            if local(r["rule"]) in ("pump-flag-true", "pump-flag-false") and local(r["confidence"]) == "Probable":
                assert r["applicableUse"], f"{r['bnpeCode']}: a probable measured rule without its use"
        d2 = np.hypot(unresolved["x93"] - b["x93"], unresolved["y93"] - b["y93"])
        want_u = set(unresolved.index[d2 <= RADIUS])
        assert {r["bnpeCode"] for r in ask(store, "cq02_unresolved", W=iri, r=RADIUS)} == want_u, b["code_bss"]
        assert one(store, "cq02_status", W=iri, r=RADIUS)["status"] == "supported"
        n_exact += len(want)
        n_unres += len(want_u)
        # CQ8: the influences (rule outputs) against the CQ2 candidates (read from the attributions)
        inf = {(r["driverCode"], local(r["resolution"])): r for r in ask(store, "cq08_influences", W=iri, policy=MAIN)
               if local(r["mechanism"]) == "PumpingDrawdown"}
        cand = {(r["bnpeCode"], local(r["resolution"])): r for r in rows}
        assert inf.keys() == cand.keys(), (b["code_bss"], sorted(set(inf) ^ set(cand))[:4])
        for k, r in inf.items():
            exact = k[1] == "ExactUnitResolution"
            assert (local(r["responseSign"]), local(r["eligibility"])) == (
                ("NegativeResponse", "EligibleConstraint") if exact else ("UnknownResponse", "IneligibleConstraint")), k
            assert r["selected"] == cand[k]["selected"] and abs(r["distanceM"] - cand[k]["distanceM"]) < 1e-6, k
        assert one(store, "cq08_status", W=iri)["status"] == "partial"
        n_infl += len(inf)

    # CQ12: every year, the plain's facility extent, the three policies
    ext = iris(store, 'SELECT ?k ?e WHERE { ?e a <http://www.opengis.net/ont/geosparql#Feature> . '
                      'BIND (STRAFTER(STR(?e), "/extent/") AS ?k) }')["plain-box-margin"]
    lon0, lat0, lon1, lat1 = PLAIN_BBOX
    mg = PLAIN_MARGIN_DEG
    inside = fac[fac["longitude"].between(lon0 - mg, lon1 + mg) & fac["latitude"].between(lat0 - mg, lat1 + mg)].index
    rec = gw[gw["code_ouvrage"].isin(inside)].assign(
        use=lambda t: t["code_usage"].map(BNPE_USE).fillna("UseNotRecorded"), year=lambda t: t["annee"].astype(int))
    rec = rec.join(best[["unit", "exact_conf", "group_conf"]], on="code_ouvrage")
    totals = {"declared": 0.0, "main unit": 0.0, "main unit or group": 0.0}
    for year in sorted(rec["year"].unique()):
        ry = rec[rec["year"] == year]
        declared = {}
        for r in ask(store, "cq12_declared", year=int(year), extent=ext):
            declared[r["use"]] = declared.get(r["use"], 0.0) + r["volumeM3"]
        want_decl = ry.groupby("use")["volume"].sum().to_dict()
        assert declared.keys() == want_decl.keys() and all(
            abs(declared[k] - v) <= 1e-6 * max(1.0, v) for k, v in want_decl.items()), (year, declared, want_decl)
        for policy, levels in ADMITS.items():
            rows = ask(store, "cq12_accounting", year=int(year), extent=ext, policy=d(f"policy/{policy}"))
            got = {}
            for r in rows:
                key = (r["use"], r["allocation"], r["targetCode"] if r["allocation"] == "unit" else None)
                got[key] = got.get(key, 0.0) + r["volumeM3"]
            kind = np.where(ry["exact_conf"].isin(levels), "unit",
                            np.where(ry["group_conf"].isin(levels), "unit group", "unresolved"))
            target = np.where(kind == "unit", ry["unit"], None)
            want = ry.assign(kind=kind, target=target).groupby(["use", "kind", "target"], dropna=False)["volume"].sum()
            want = {(u, k, t if isinstance(t, str) else None): v for (u, k, t), v in want.items()}
            assert got.keys() == want.keys(), (year, policy, sorted(set(got) ^ set(want))[:4])
            assert all(abs(got[k] - v) <= 1e-6 * max(1.0, v) for k, v in want.items()), (year, policy)
            for use, total in declared.items():
                assert abs(sum(v for (u, _, _), v in got.items() if u == use) - total) <= 1e-6 * max(1.0, total)
            if policy == "main" and 2012 <= year <= 2024:
                totals["main unit"] += sum(v for (_, k, _), v in got.items() if k == "unit")
                totals["main unit or group"] += sum(v for (_, k, _), v in got.items() if k != "unresolved")
        if 2012 <= year <= 2024:
            totals["declared"] += sum(declared.values())
    share = {k: 100 * v / totals["declared"] for k, v in totals.items() if k != "declared"}
    print(f"  13. data: CQ2 {n_exact} exact and {n_group} group-level candidate rows within 5 km of the wells "
          f"= the attribution table and the BNPE points, {n_unres} unresolved neighbours; CQ8 {n_infl} "
          f"influences = the CQ2 candidates (signs and eligibility by resolution); CQ12 every year "
          f"{rec['year'].min()}-{rec['year'].max()}: declared totals = the BNPE snapshot, allocations = the table "
          f"under the three policies, parts add up to the totals; main policy 2012-2024: "
          f"{share['main unit']:.1f} % at exact unit, {share['main unit or group']:.1f} % with the unit groups "
          f"(of {totals['declared'] / 1e6:.1f} Mm³ declared; docs/pump_coverage.md, on the dataset's "
          f"reconstruction: 61.8 % and 72.3 %)")


def test_data_landuse(store, wells, pz):
    """CQ7 for every well and RPG year, against the clipped areas, the class table and the index."""
    ar = pd.read_parquet(AREA_OUT)
    groups = ar.groupby("CODE_CULTU")["CODE_GROUP"].first()
    spec = dict(zip(groups.index, code_to_class(groups.index.to_numpy(), groups.to_numpy(), load_classes())))
    ar = ar.assign(cls=ar["CODE_CULTU"].map(spec).fillna("unmapped"))
    by_code = ar.groupby(["code_bss", "rpg_year", "CODE_CULTU"])["ha"].sum()
    by_class = ar.groupby(["code_bss", "rpg_year", "cls"])["ha"].sum()
    dem = pd.read_parquet(INTERIM / f"crop_demand_weekly_{DATASET}.parquet",
                          columns=["code_bss", "week", "demand_main_m3", "demand_wide_m3"])
    days = dem.loc[dem.index.repeat(7)].reset_index(drop=True)   # each week spread over its 7 days
    days["day"] = days["week"] - pd.to_timedelta(np.tile(np.arange(6, -1, -1), len(dem)), unit="D")
    tot = days.groupby(["code_bss", days["day"].dt.year])[["demand_main_m3", "demand_wide_m3"]].sum() / 7.0
    thr = float(np.quantile(tot.loc[(slice(None), list(range(2015, 2020))), "demand_main_m3"], 2 / 3))
    years = sorted(ar["rpg_year"].unique())
    has_code, has_class = set(by_code.index.droplevel(2)), set(by_class.index.droplevel(2))
    n_rows = 0
    for code, iri in pz.items():
        for y in years:
            y = int(y)
            crops = {r["code"]: r for r in ask(store, "cq07_crops", W=iri, year=y)}
            want = by_code.loc[code, y] if (code, y) in has_code else pd.Series(dtype=float)
            assert set(crops) == set(want.index), (code, y, sorted(set(crops) ^ set(want.index))[:4])
            assert all(abs(crops[k]["areaHa"] - v) <= 1e-6 for k, v in want.items()), (code, y)
            assert all(crops[k]["class"] == spec.get(k, "unmapped") for k in crops), (code, y)
            assert not any(r["alignment"] for r in crops.values())       # no alignment before 12.9
            cls = {r["class"]: r["areaHa"] for r in ask(store, "cq07_classes", W=iri, year=y)}
            wc = by_class.loc[code, y] if (code, y) in has_class else pd.Series(dtype=float)
            assert cls.keys() == set(wc.index) and all(abs(cls[k] - v) <= 1e-4 for k, v in wc.items()), (code, y)
            dm = {local(r["property"]): r for r in ask(store, "cq07_demand", W=iri, year=y)}
            main, wide = tot.loc[(code, y)]
            assert abs(dm["PotentialIrrigationDemandMain"]["demandM3"] - main) <= 0.051, (code, y)
            assert abs(dm["PotentialIrrigationDemandWide"]["demandM3"] - wide) <= 0.051, (code, y)
            cat = local(dm["PotentialIrrigationDemandMain"]["category"])
            assert cat == ("HighIrrigationDemand" if dm["PotentialIrrigationDemandMain"]["demandM3"]
                           >= dm["PotentialIrrigationDemandMain"]["thresholdM3"] else "BelowHighIrrigationDemand")
            assert abs(dm["PotentialIrrigationDemandMain"]["thresholdM3"] - thr) <= 0.11
            st = one(store, "cq07_status", W=iri, year=y)
            assert st["status"] == "partial" and st["unalignedCodes"] == len(crops), (code, y, st)
            n_rows += len(crops)
        for y in (min(years) - 1, max(years) + 1):                      # no edition: unknown
            assert one(store, "cq07_status", W=iri, year=int(y))["status"] == "unknown", (code, y)
    print(f"  14. data: CQ7 {len(pz)} wells x {len(years)} RPG editions: {n_rows} code rows, class areas and "
          f"demand estimates = the clipped areas, the class table and the weekly index (threshold "
          f"{thr:,.0f} m³); every answer partial (codes not yet aligned); {years[0] - 1} and "
          f"{years[-1] + 1} unknown")


def test_data_forcing(store, facts_file):
    """CQ4 for every well's search zone and the forcing extent, against the GeoPandas oracle of
    tests/test_kg_rules.py (BD LISA and the raw SAFRAN grid); the MILLAS anchor; and the facts
    without their rule outputs, which must answer unknown, not "no mapped outcrop"."""
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    unit = iris(store, "SELECT ?c ?u WHERE { ?u lulcw:bdlisaCode ?c }")
    described = {c for c, in ((r[0].value,) for r in store.query(
        "PREFIX lulcw: <https://w3id.org/lulcw#> PREFIX prov: <http://www.w3.org/ns/prov#> "
        "SELECT ?c WHERE { ?u lulcw:bdlisaCode ?c ; prov:wasDerivedFrom ?r }"))}
    zone = iris(store, "SELECT ?c ?z WHERE { ?z a lulcw:OutcropSearchZone ; lulcw:zoneOf/lulcw:bssCode ?c }")
    assert set(zone) == set(wells["code_bss"]), "search zones differ from the dataset's wells"
    extent = {**zone, "forcing-cells": ox.NamedNode(str(d("extent/forcing-cells")))}
    want = {k: v for k, v in oracle_coverage(described, wells).items() if v[0] >= 50.0}
    unit_m2 = oracle_mapped_outcrop(described)
    n_cells, statuses = 0, {}
    for (key, code), (o, c, by_cell) in want.items():
        S, U = extent[key], unit[code]
        r = one(store, "cq04_coverage", U=U, S=S)
        assert abs(r["outcropAreaM2"] - o) <= 50 and abs(r["coveredAreaM2"] - c) <= 50, (key, code, r, o, c)
        cells = {f"{x['gridXHm']}_{x['gridYHm']}": x["weight"] for x in ask(store, "cq04_cells", U=U, S=S)}
        assert abs(sum(cells.values()) - 1) <= 1e-9 if c > 0 else not cells, (key, code)
        assert all(abs(cells.get(k, 0.0) - a / c) <= 1e-5 for k, a in by_cell.items()), (key, code)
        n_cells += len(cells)
        st = one(store, "cq04_status", U=U, S=S)["status"]
        clipped = key == "forcing-cells" and o < unit_m2[code] * (1 - 1e-6) - 10
        assert st == ("partial" if c < o - 1e-6 * o or clipped else "supported"), (key, code, st, c, o)
        statuses[st] = statuses.get(st, 0) + 1
    # each well's recorded unit: with outcrop in its zone, the coverage above; without, a completed
    # search that found none (supported, "no mapped outcrop"); not in BD LISA, unknown
    rec = dict(zip(wells["code_bss"], wells["code_bdlisa"]))
    none_found = 0
    for b, z in zone.items():
        code = rec.get(b)
        if not isinstance(code, str) or code not in unit:
            continue
        st = one(store, "cq04_status", U=unit[code], S=z)
        if code not in described:
            assert st["status"] == "unknown", (b, code, st)
        elif (b, code) not in want:
            assert st["status"] == "supported" and st["reason"].startswith("no mapped outcrop"), (b, code, st)
            none_found += 1
    millas = one(store, "cq04_coverage", U=unit["718BP02"], S=zone["10906X0039/C2-1"])
    assert abs(millas["outcropAreaM2"] / 1e6 - 27.08) < 0.01, millas    # Codex review of 2026-10-26, §1
    # the facts alone (rule outputs missing): MILLAS's unit has outcrop facts in its zone, so the
    # answer is unknown, never the negative "no mapped outcrop" of the stale pair Codex found
    facts_only = store_of(facts_file)
    st = one(facts_only, "cq04_status", U=unit["718BP02"], S=zone["10906X0039/C2-1"])
    assert st["status"] == "unknown" and "no coverage was derived" in st["reason"], st
    print(f"  15. data: CQ4 {len(want)} (extent, unit) coverages = the GeoPandas oracle (areas, {n_cells} cell "
          f"weights), statuses {statuses}; {none_found} recorded units without outcrop in their well's zone: "
          f"supported, 'no mapped outcrop'; MILLAS C2-1 / 718BP02: {millas['outcropAreaM2'] / 1e6:.2f} km² "
          f"(fraction {millas['coveredFraction']:.3f}); facts without rule outputs: unknown")


def test_data_recharge(store):
    """CQ8 recharge proxies for every well, against CQ4's own answers on the same graph: in the
    well's search zone, the influences are the cells of cq04_cells for its recorded unit, with the
    same weights; unit-wide, those of the forcing extent. Status: derived where the unit has outcrop
    in the zone, none_found for a unit described by BD LISA without outcrop there (cq04_status: "no
    mapped outcrop"), unknown for a unit outside BD LISA and for the wells without a unit."""
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    pz = iris(store, "SELECT ?c ?w WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?c }")
    unit = iris(store, "SELECT ?c ?u WHERE { ?u lulcw:bdlisaCode ?c }")
    zone = iris(store, "SELECT ?c ?z WHERE { ?z a lulcw:OutcropSearchZone ; lulcw:zoneOf/lulcw:bssCode ?c }")
    described = {r[0].value for r in store.query(
        "PREFIX lulcw: <https://w3id.org/lulcw#> PREFIX prov: <http://www.w3.org/ns/prov#> "
        "SELECT ?c WHERE { ?u lulcw:bdlisaCode ?c ; prov:wasDerivedFrom ?r }")}
    forcing = ox.NamedNode(str(d("extent/forcing-cells")))
    status, n_local, n_wide, n_leak, leak_wells, none_found = {}, 0, 0, 0, 0, []
    for b, code in zip(wells["code_bss"], wells["code_bdlisa"]):
        st = one(store, "cq08_status", W=pz[b])
        all_inf = ask(store, "cq08_influences", W=pz[b], policy=MAIN)
        rech = [r for r in all_inf if local(r["mechanism"]) == "DiffuseRecharge"]
        leak = [r for r in all_inf if local(r["mechanism"]) == "VerticalLeakage"]
        if not isinstance(code, str):
            assert (st["status"], st["recharge"], rech, leak) == ("unknown", "unknown", [], []), (b, st)
            status["no unit"] = status.get("no unit", 0) + 1
            continue
        for S, kind in ((zone[b], "local"), (forcing, "unit-wide")):
            want = {f"{x['gridXHm']}_{x['gridYHm']}": x["weight"] for x in ask(store, "cq04_cells", U=unit[code], S=S)}
            got = {r["driverCode"]: r["cellWeight"] for r in rech if r["extent"] == S.value}
            assert got == want, (b, kind, got, want)
            assert all(r["selected"] for r in rech), b          # the 60 recorded units: confident or probable
            n_local += len(got) if kind == "local" else 0
            n_wide += len(got) if kind == "unit-wide" else 0
        # overlying-leakage pathway (VerticalLeakage): via the unit directly above `code` in the well's stack
        stack = [r["unitCode"] for r in ask(store, "cq01_stack", W=pz[b])]
        upper = stack[stack.index(code) - 1] if code in stack and stack.index(code) > 0 else None
        want_leak = ({f"{x['gridXHm']}_{x['gridYHm']}": x["weight"]
                      for x in ask(store, "cq04_cells", U=unit[upper], S=zone[b])}
                     if upper and upper in unit else {})
        got_leak = {r["driverCode"]: r["cellWeight"] for r in leak}
        assert got_leak == want_leak, (b, upper, got_leak, want_leak)
        assert all(r["viaCode"] == upper and r["selected"] and r["constrained"]
                   and set(r["omittedPathways"].split()) == {"LateralInflow", "RiverExchange", "CanalReturnFlow"}
                   for r in leak), (b, leak)
        if leak:
            assert "VerticalLeakage" in st["drivers"].split(), (b, st)
            n_leak += len(leak)
            leak_wells += 1
        c4 = one(store, "cq04_status", U=unit[code], S=zone[b])
        has_local = any(r["extent"] == zone[b].value for r in rech)
        expect = "derived" if has_local else ("none_found" if code in described else "unknown")
        assert st["recharge"] == expect and st["status"] == "partial", (b, code, st, expect)
        if expect == "none_found":
            assert c4["reason"].startswith("no mapped outcrop"), (b, c4)
            none_found.append(b)
        status[expect] = status.get(expect, 0) + 1
    print(f"  16. data: CQ8 recharge proxies of every well = CQ4's cells and weights for its recorded unit "
          f"({n_local} local diffuse, {n_wide} unit-wide, {n_leak} overlying leakage across {leak_wells} wells); "
          f"diffuse statuses {status}; no local outcrop of the well's own unit within 5 km: {', '.join(none_found)}")


EXCHANGE = {"AquiferToSurface", "SurfaceToAquifer", "ExchangeEquilibrium"}


def _river_rows(rinf):
    return [(r["driverCode"], local(r["responseSign"]), local(r["eligibility"]), r["associationType"], r["viaCode"])
            for r in rinf]


def _anchor_c2_1(assoc, rinf, cinf, st5, st6, st8):
    """MILLAS C2-1 (718BP02): 12.0 km of the Têt on its unit's outcrop (step note, 2026-11-06); the
    sources disagree on that stretch (FRDG351: losing from Vinça to the Comelade; BRGM, September 2017:
    gaining from Rodès to T6), so conflicting, while the sign stays eligible (the flux grows with the
    stage whatever its direction); the river edge comes from Rodès, the nearest pool gauge; stated
    canal returns into the recent alluvium make the canal edge eligible."""
    tet = {r["type"]: r for r in assoc if r["watercourseCode"] == "Y04-0400" and r["unitCode"] == "718BP02"}
    assert round(tet["OnOutcrop"]["lengthOnOutcropM"] / 1000, 1) == 12.0, tet
    assert st5["status"] == "conflicting", st5
    assert _river_rows(rinf) == [("Y046403001", "PositiveResponse", "EligibleConstraint", "OnOutcrop", "718BP02")], rinf
    assert [local(r["eligibility"]) for r in cinf] == ["EligibleConstraint"] and st6["stated"], (cinf, st6)


def _anchor_c2_2(assoc, rinf, cinf, st5, st6, st8):
    """MILLAS C2-2 (671AA00, beside C2-1): the same 12.0 km of the Têt, over the recent alluvium that
    covers the Pliocene: a river edge via the overlying unit, its sign unknown and never eligible; no
    canal return is documented into the Pliocene."""
    tet = {r["type"]: r for r in assoc if r["watercourseCode"] == "Y04-0400" and r["unitCode"] == "671AA00"}
    assert round(tet["OverCover"]["lengthOverCoverM"] / 1000, 1) == 12.0 and tet["OverCover"]["coverUnits"] == "718BP02", tet
    assert st5["status"] == "partial", st5
    assert _river_rows(rinf) == [("Y046403001", "UnknownResponse", "IneligibleConstraint", "OverCover", "671AA00")], rinf
    assert cinf == [] and st8["canal"] == "not_documented", st8


def _anchor_medalu(assoc, rinf, cinf, st5, st6, st8):
    """MEDALU at Terrats (671AA00): 7.5 km of the Réart on Pliocene outcrop; FRDG243 states that the
    Canterrane and the upper Réart are independent of the aquifer (supported); neither river has a pool
    gauge, so D gives it no river edge (a reported gap)."""
    reart = {r["type"]: r for r in assoc if r["watercourseCode"] == "Y03-0400" and r["unitCode"] == "671AA00"}
    assert round(reart["OnOutcrop"]["lengthOnOutcropM"] / 1000, 1) == 7.5, reart
    assert st5["status"] == "supported" and "independent" in st5["reason"], st5
    assert rinf == [] and st8["river"] == "no_pool_gauge", st8


def _anchor_hippo2(assoc, rinf, cinf, st5, st6, st8):
    """HIPPO2 (671AB01, ancient Agly alluvium): FRDG351's table says the Agly drains the body FRDG351
    below the Roboul; the body has eight units, so the statement locates no exchange with 671AB01, and
    the river is neither on nor over it: no documented lateral association, no river edge (Codex review
    of 2026-11-06, R1; before: a lateral association and an eligible sign from that statement alone)."""
    assert not [r for r in assoc if r["type"] == "DocumentedLateral"] and rinf == [], (assoc, rinf)


def _anchor_pz_10915(assoc, rinf, cinf, st5, st6, st8):
    """10915X0395/PZ (718BP02, recent Têt alluvium): no lateral association with the Agly (R1); the Têt
    runs on its outcrop, documented only for aggregates (FRDG351's FRDR223, the EVP Têt's 'aquifers',
    BRGM's 'Quaternary formations'), so its river sign is no longer eligible; its canal edge stays
    eligible on statements about 718BP02 itself, without BRGM's mixing measured at MILLAS C2-1 (Q3)."""
    assert not [r for r in assoc if r["type"] == "DocumentedLateral"], assoc
    assert _river_rows(rinf) == [("Y047403001", "PositiveResponse", "IneligibleConstraint", "OnOutcrop", "718BP02")], rinf
    assert "only for an aggregate" in rinf[0]["eligibilityReason"], rinf[0]["eligibilityReason"]
    assert [local(r["eligibility"]) for r in cinf] == ["EligibleConstraint"] and st6["stated"], (cinf, st6)


def _anchor_barqua(assoc, rinf, cinf, st5, st6, st8):
    """BARQUA (718BP01, recent Agly alluvium): the Agly on its outcrop, documented only by FRDG351's
    body-level table (localised by the outcrop), and 32 m of the Agly in its zone off the geological
    map: partial, no longer supported (Codex review, Q2 and R1); its sign is not eligible."""
    assert st5["status"] == "partial" and "off the geological map" in st5["reason"], st5
    assert [local(r["eligibility"]) for r in rinf] == ["IneligibleConstraint"], rinf


def _anchor_rimbau(assoc, rinf, cinf, st5, st6, st8):
    """COLLIOURE RIMBAU (699AA01): no searched watercourse on or over its unit on the mapped part of its
    zone, but 448 m of the Massane's reaches lie off the map: an incomplete search, unknown, never a
    completed negative (Codex review, Q1)."""
    assert st8["river"] == "unknown" and "off the geological map" in st8["riverReason"], st8


RIVER_ANCHORS = {"10906X0039/C2-1": _anchor_c2_1, "10906X0038/C2-2": _anchor_c2_2,
                 "10963X0059/MEDALU": _anchor_medalu, "10911X0219/HIPPO2": _anchor_hippo2,
                 "10915X0395/PZ": _anchor_pz_10915, "10912X0134/BARQUA": _anchor_barqua,
                 "10976X0058/RIMBAU": _anchor_rimbau}


def expected_cq05(rows, overlaps):
    """The CQ5 status of an association from the statements cq05_statements lists (applying, or
    localised from an aggregate), recomputed here: opposite states (opposite directions, or an exchange
    and independence) for the same or overlapping stretches conflict when both are dated with
    overlapping periods or one is undated; otherwise they are variation."""
    cited = [r for r in rows if r["listedBecause"] in ("applies", "localised from an aggregate")]
    conflict = False
    for a in cited:
        for b in cited:
            up_down = a["direction"] == "AquiferToSurface" and b["direction"] == "SurfaceToAquifer"
            indep = a["direction"] in EXCHANGE and b["direction"] == "NoExchange"
            if not (up_down or indep):
                continue
            same = a["section"] == b["section"] or (a["section"], b["section"]) in overlaps
            dated = all(r["periodStart"] and r["periodEnd"] for r in (a, b))
            disjoint = dated and (a["periodEnd"] < b["periodStart"] or b["periodEnd"] < a["periodStart"])
            conflict |= same and not disjoint
    unit_level = {r["direction"] for r in cited if r["applies"]} & (EXCHANGE | {"NoExchange"})
    return conflict, bool(unit_level)


def test_data_rivers(store):
    """CQ5, CQ6 and CQ8 (rivers, canals) for every well, on the released graph. Against the GeoPandas
    oracle of tests.test_kg_rules (BD TOPO reaches x 5 km discs x BD LISA polygons, independent of
    src/kg/rivers.py): the on-outcrop and over-cover rows of cq05_associations for the well's recorded
    unit and their lengths, and the canal length on its outcrop in cq06_chain (pieces under 5 m
    tolerated, as in tests/test_kg_rules). Between the queries: cq05_status follows the statements
    that cq05_statements lists as applying (conflicting, supported, partial), cq06_status the canal
    rows, cq08_status the influences (derived, no_pool_gauge, not_documented, none_found), and
    cq05_gauges marks as used exactly the gauges of the well's river influences, all in arm C's pool.
    On a validated release no answer is "missing or stale". Anchors: RIVER_ANCHORS."""
    river, canal, _, pool = oracle_rivers(store)
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    pz = iris(store, "SELECT ?c ?w WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?c }")
    unit = iris(store, "SELECT ?c ?u WHERE { ?u lulcw:bdlisaCode ?c }")
    rz = iris(store, "SELECT ?c ?z WHERE { ?z a lulcw:ReachSearchZone ; lulcw:zoneOf/lulcw:bssCode ?c }")
    described = {r[0].value for r in store.query(
        "PREFIX lulcw: <https://w3id.org/lulcw#> PREFIX prov: <http://www.w3.org/ns/prov#> "
        "SELECT ?c WHERE { ?u lulcw:bdlisaCode ?c ; prov:wasDerivedFrom ?r }")}
    assert set(rz) == set(wells["code_bss"]), "every well has its reach search zone"
    overlaps = {(r[0].value, r[1].value) for r in store.query(
        "PREFIX lulcw: <https://w3id.org/lulcw#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> "
        "SELECT ?a ?b WHERE { ?x lulcw:overlapsSection ?y . ?x rdfs:label ?a . ?y rdfs:label ?b }")}
    off = {}
    for r in store.query("""PREFIX lulcw: <https://w3id.org/lulcw#>
            SELECT ?c ?kind (SUM(?l) AS ?len) WHERE {
              ?z a lulcw:ReachSearchZone ; lulcw:zoneOf/lulcw:bssCode ?c .
              ?p lulcw:withinExtent ?z ; lulcw:pieceOfReach ?q ; lulcw:pieceLengthM ?l .
              OPTIONAL { ?p lulcw:piecePolygon ?pp } FILTER (!BOUND(?pp))
              OPTIONAL { ?q lulcw:reachOf ?wc . OPTIONAL { ?g lulcw:onWatercourse ?wc . ?pool lulcw:poolMember ?g } }
              BIND (IF(BOUND(?pool), "pool", IF(BOUND(?wc), "river", "canal")) AS ?kind) }
            GROUP BY ?c ?kind"""):
        off.setdefault(r[0].value, {})[r[1].value] = float(r[2].value)
    tally = {k: Counter() for k in ("cq05", "cq06", "river", "canal")}
    gaps, answers = [], {}
    for b, code in zip(wells["code_bss"], wells["code_bdlisa"]):
        st8 = one(store, "cq08_status", W=pz[b])
        assert "stale" not in st8["riverReason"] + st8["canalReason"], (b, st8)
        inf = ask(store, "cq08_influences", W=pz[b], policy=MAIN)
        rinf = [r for r in inf if local(r["mechanism"]) == "RiverExchange"]
        cinf = [r for r in inf if local(r["mechanism"]) == "CanalReturnFlow"]
        assoc = ask(store, "cq05_associations", S=rz[b])
        tally["river"][st8["river"]] += 1
        tally["canal"][st8["canal"]] += 1
        if not isinstance(code, str) or code not in described:
            assert (st8["river"], st8["canal"], rinf, cinf, assoc) == ("unknown", "unknown", [], [], []), (b, st8)
            if isinstance(code, str):
                for q in ("cq05_status", "cq06_status"):
                    st = one(store, q, U=unit[code], S=rz[b])
                    assert st["status"] == "unknown" and "BD LISA" in st["reason"], (b, q, st)
                    tally[q[:4]]["unknown"] += 1
            continue
        # CQ8: river and canal statuses from the influences and the associations
        canal_rows = [r for r in ask(store, "cq06_chain", S=rz[b], U=unit[code])]
        o = off.get(b, {})
        want_r = ("derived" if rinf else ("unknown" if "pool" in o else "no_pool_gauge") if assoc
                  else ("unknown" if o.keys() & {"pool", "river"} else "none_found"))
        assert st8["river"] == want_r and all(r["driverCode"] in pool for r in rinf), (b, st8["river"], want_r)
        assert st8["canal"] != "none_found" or "canal" not in o, (b, "a canal search with off-map reaches")
        if want_r == "no_pool_gauge":
            gaps.append(b)
        used = {r["gaugeCode"] for r in ask(store, "cq05_gauges", S=rz[b]) if r["used"]}
        assert used == {r["driverCode"] for r in rinf}, (b, used)
        # CQ5: the associations of the recorded unit = the oracle
        mine = {(r["watercourseCode"], r["type"]): r["lengthOnOutcropM"] if r["type"] == "OnOutcrop" else r["lengthOverCoverM"]
                for r in assoc if r["unitCode"] == code and r["type"] != "DocumentedLateral"}
        want = {(wc, t): v for (bb, wc, uu, t), v in river.items() if bb == b and uu == code}
        assert {k for k, v in want.items() if v >= 5.0} <= set(mine) <= set(want), (b, sorted(set(mine) ^ set(want)))
        for k, v in mine.items():
            assert abs(v - want[k]) <= max(5.0, 0.002 * want[k]), (b, k, v, want[k])
        st5 = one(store, "cq05_status", U=unit[code], S=rz[b])
        conflict, documented = expected_cq05(ask(store, "cq05_statements", S=rz[b], U=unit[code]), overlaps)
        found = any(r["unitCode"] == code for r in assoc)
        if found:
            off_map = bool(o.keys() & {"pool", "river"})
            want5 = "conflicting" if conflict else ("supported" if documented and not off_map else "partial")
            assert st5["status"] == want5, (b, st5, want5)
        else:
            assert st5["status"] == "supported" or (st5["status"] == "partial" and "off the geological map" in st5["reason"]), (b, st5)
        tally["cq05"][st5["status"]] += 1
        # CQ6: the canal rows of the recorded unit = the oracle; statuses and flags from the statements
        st6 = one(store, "cq06_status", U=unit[code], S=rz[b])
        ln = {r["lengthOnOutcropM"] for r in canal_rows}
        assert len(ln) <= 1, (b, ln)
        if (b, code) in canal and canal[(b, code)] >= 5.0:
            assert ln, (b, "canal on the outcrop without an association")
        if ln:
            assert (b, code) in canal and abs(ln.pop() - canal[(b, code)]) <= max(5.0, 0.002 * canal[(b, code)]), b
            assert st6["status"] == "partial", (b, st6)
        else:
            assert st6["status"] == "supported" or (st6["status"] == "partial" and "off the geological map" in st6["reason"]), (b, st6)
        ret = [r for r in canal_rows if r["direction"] == "SurfaceToAquifer"]
        own = [r for r in ret if r["subject"] == "unit"]
        assert (st6["documented"], st6["stated"], st6["documentedForAggregate"]) == \
            (bool(own), any(r["hedging"] == "StatedFinding" for r in own), len(own) < len(ret)), (b, st6)
        assert all(r["measuredAt"] in (None, b) for r in canal_rows), (b, "a measurement made at another well")
        mine_c = [r for r in cinf if r["viaCode"] == code]
        assert bool(mine_c) == bool(ret), (b, "a canal influence exactly where a return is documented")
        measured_own = any(r["method"] in ("DifferentialGauging", "GeochemicalTracing", "WaterBalanceEstimate")
                           for r in own)
        assert all((local(r["eligibility"]) == "EligibleConstraint") ==
                   (measured_own and not any(x["direction"] == "NoExchange" for x in canal_rows)) for r in mine_c), b
        # river signs: eligible only with a statement about the unit itself (never an aggregate alone)
        for r in rinf:
            if local(r["eligibility"]) == "EligibleConstraint":
                rows5 = ask(store, "cq05_statements", S=rz[b], U=unit[code])
                assert any(x["applies"] and x["subject"] == "unit" and x["direction"] in EXCHANGE for x in rows5), (b, r)
        tally["cq06"][st6["status"]] += 1
        answers[b] = (assoc, rinf, cinf, st5, st6, st8)
    for b, check in RIVER_ANCHORS.items():
        check(*answers[b])
    print(f"  17. data: CQ5/CQ6/CQ8 rivers and canals for {len(wells)} wells: river associations and canal "
          f"lengths of the recorded units = the GeoPandas oracle; cq05_status {dict(tally['cq05'])}, cq06_status "
          f"{dict(tally['cq06'])}; cq08 river {dict(tally['river'])}, canal {dict(tally['canal'])}; associated "
          f"rivers without a pool gauge (no river edge in D): {', '.join(gaps) or 'none'}; anchors: "
          f"{', '.join(RIVER_ANCHORS)}; no stale answer")


def test_cq15_fixture():
    """CQ15 acceptance cases on synthetic fixtures: quality/wetness/threshold rules, surviving an
    unknown supply source, nearby pump never creates a parcel link, threshold sensitivity, and
    cq15_status (supported / partial with heuristic / unknown / not_applicable)."""
    net = ontology_network()
    rules_g, shapes_g = rdflib.Graph().parse(RULES), rdflib.Graph().parse(SHAPES)

    def run_fx(ndvi_threshold=0.50, validity=L.HeuristicRule):
        fx = build_cq15_fixture(ndvi_threshold=ndvi_threshold, validity=validity)
        rec = rule_records(rules_g, "test", fx.g)
        g = fx.g + rec + run_rules(fx.g, rules_g, rec)
        conforms, _, res = check(g, shapes_g, net)
        assert conforms and violations(res) == 0, res
        return to_store(g), to_store(fx.g)

    s, s_facts = run_fx(ndvi_threshold=0.50, validity=L.HeuristicRule)
    z1, z2 = d("zone/W1"), d("zone/W2")

    rows1 = {r["parcelId"]: r for r in ask(s, "cq15_classifications", zone=z1, year=2020)}
    assert {k: local(r["outcome"]) for k, r in rows1.items()} == {
        "P_POS": "ProbablyIrrigated",
        "P_NEG": "NotProbablyIrrigated",
        "P_LOW_PX": "InsufficientSatelliteData",
        "P_LOW_OBS": "InsufficientSatelliteData",
        "P_ZERO_PX": "InsufficientSatelliteData",
        "P_WET": "WetSeason",
        "P_WET_LOW_PX": "InsufficientSatelliteData",
        "P_NO_SWI": "InsufficientSatelliteData",
    }, rows1
    assert rows1["P_POS"]["ndvi"] == 0.65 and rows1["P_POS"]["validPixels"] == 10
    assert rows1["P_POS"]["meanClearAcquisitions"] == 5.0 and rows1["P_POS"]["soilWetness"] == 0.30
    assert rows1["P_POS"]["ndviThreshold"] == 0.50 and local(rows1["P_POS"]["ruleValidity"]) == "HeuristicRule"
    assert rows1["P_ZERO_PX"]["ndvi"] is None and rows1["P_NO_SWI"]["soilWetness"] is None

    # Classification survives an unknown supply source (zone/W2 has no pump and no canal)
    rows2 = ask(s, "cq15_classifications", zone=z2, year=2020)
    assert len(rows2) == 1 and local(rows2[0]["outcome"]) == "ProbablyIrrigated", rows2
    assert ask(s, "cq15_supply_context", zone=z2) == []

    # Nearby pump F_IRR appears as separate supply context, never linked to any parcel
    sup1 = ask(s, "cq15_supply_context", zone=z1)
    assert [(r["kind"], r["code"], round(r["metricM"], 1), r["parcelLink"]) for r in sup1] == [
        ("irrigation_facility", "F_IRR", 500.0, "none")
    ], sup1
    bad_links = list(s.query(
        "PREFIX lulcw: <https://w3id.org/lulcw#> SELECT ?p ?f WHERE { "
        "?p a lulcw:RegisteredParcel ; ?pred ?f . ?f a lulcw:AbstractionFacility }"))
    assert not bad_links, bad_links

    # Zone shares over a range (including zero-classified 2021 row with unbound share)
    sh2 = ask(s, "cq15_zone_share", zone=z2, yearStart=2020, yearEnd=2021)
    assert [(r["year"], r["sharePositive"], r["classifiedFraction"]) for r in sh2] == [
        (2020, 1.0, 1.0), (2021, None, 0.0)
    ], sh2

    # Status checks: heuristic -> partial naming "heuristic"; unknown year; facts-only -> unknown; not_applicable
    st1 = one(s, "cq15_status", zone=z1, year=2020)
    assert st1["status"] == "partial" and "heuristic" in st1["reason"].lower() and st1["validity"] == "HeuristicRule", st1
    assert one(s, "cq15_status", zone=z1, year=2016)["status"] == "unknown"
    st_facts = one(s_facts, "cq15_status", zone=z1, year=2020)
    assert st_facts["status"] == "unknown" and "missing or stale" in st_facts["reason"], st_facts
    assert one(s, "cq15_status", zone=d("piezometer/W1"), year=2020)["status"] == "not_applicable"

    # ValidatedRule: z2 (full coverage) -> supported; z1 (coverage 0.4) -> partial; z2 in 2021 (0 classified) -> partial
    s_val, _ = run_fx(ndvi_threshold=0.50, validity=L.ValidatedRule)
    assert one(s_val, "cq15_status", zone=z2, year=2020)["status"] == "supported"
    assert one(s_val, "cq15_status", zone=z1, year=2020)["status"] == "partial"
    assert one(s_val, "cq15_status", zone=z2, year=2021)["status"] == "partial"

    # Changing threshold in the rule individual changes the derived outcome
    s_hi, _ = run_fx(ndvi_threshold=0.70, validity=L.HeuristicRule)
    hi_out = {r["parcelId"]: local(r["outcome"]) for r in ask(s_hi, "cq15_classifications", zone=z1, year=2020)}
    assert hi_out["P_POS"] == "NotProbablyIrrigated", hi_out
    print("  11b. CQ15 fixtures: quality/wetness/threshold rules, surviving unknown supply, nearby pump "
          "never creates a parcel link, threshold change flips outcome, statuses supported/partial(heuristic)/unknown/not_applicable")


def test_cq10_fixture():
    """CQ10 acceptance cases on synthetic fixtures:
      - less pumping than usual raises the head (contributionM > 0, statedDirection RaisedHead,
        text says 'raised', never confused with response polarity)
      - cited influence outside the run's export policy is excluded by cq10_explanation and rejected
        by SHACL
      - pumping statement over imputed weeks (2009, 100% imputed) is WithheldStatement
      - exact IPS SGI boundary (-1.28155... -> LowLevel, -1.50 -> VeryLowLevel)
      - cq10_status: supported (all accepted), partial (qualified/withheld), unknown (no result),
        not_applicable (mismatched period outside run, or non-well).
    """
    net = ontology_network()
    rules_g, shapes_g = rdflib.Graph().parse(RULES), rdflib.Graph().parse(SHAPES)
    g, r = build_cq10_fixture(rules_g)
    conforms, _, res = check(g, shapes_g, net)
    assert conforms and violations(res) == 0, res
    s = to_store(g + net)

    # Summer 2024: positive pumping contribution -> RaisedHead & "raised"; main-selected F1->W1 cited
    rows24 = {local(row["stress"]): row for row in ask(
        s, "cq10_explanation", run=r["run"], W=r["w1"],
        periodStart=DATE("2024-06-02"), periodEnd=DATE("2024-08-25"))}
    assert set(rows24) == {"AttributedPumpingStress", "LocalRechargeStress", "UnattributedPumpingStress"}, rows24
    pump = rows24["AttributedPumpingStress"]
    assert pump["contributionM"] == 0.35 and local(pump["statedDirection"]) == "RaisedHead", pump
    assert local(pump["statementStatus"]) == "AcceptedStatement" and "raised" in pump["statementTextEn"].lower(), pump
    assert pump["simulatedHeadM"] == 12.40 and local(pump["sgiClass"]) == "VeryLowLevel", pump
    assert pump["citedInfluenceCount"] == 1 and str(r["inf_f1_w1"]) in pump["citedInfluences"], pump
    assert str(r["inf_f4_w1"]) not in (pump["citedInfluences"] or ""), pump
    assert local(pump["driverGroup"]) == "SummerDemand" and pump["stressNotation"] == "pumping", pump

    rech = rows24["LocalRechargeStress"]
    assert rech["contributionM"] == -0.80 and local(rech["statedDirection"]) == "LoweredHead", rech
    assert local(rech["driverGroup"]) == "RechargeProxies" and rech["stressNotation"] == "recharge_local", rech
    assert rech["citedInfluenceCount"] == 1 and str(r["inf_c1_w1"]) in rech["citedInfluences"], rech

    qual = rows24["UnattributedPumpingStress"]
    assert local(qual["statementStatus"]) == "QualifiedStatement" and qual["imputedPumpingShare"] == 0.05, qual
    assert local(qual["referenceCondition"]) == "ReferenceWindow", qual

    # Summer 2009: 100% imputed pumping -> WithheldStatement; exact SGI boundary -> LowLevel
    rows09 = ask(s, "cq10_explanation", run=r["run"], W=r["w1"],
                 periodStart=DATE("2009-06-07"), periodEnd=DATE("2009-08-30"))
    assert len(rows09) == 1, rows09
    assert local(rows09[0]["statementStatus"]) == "WithheldStatement" and rows09[0]["imputedPumpingShare"] == 1.0
    assert local(rows09[0]["sgiClass"]) == "LowLevel", rows09[0]

    # Status checks: supported (2023), partial (2024 & 2009), unknown (no result), not_applicable (period / non-well)
    st23 = one(s, "cq10_status", run=r["run"], W=r["w1"],
               periodStart=DATE("2023-06-04"), periodEnd=DATE("2023-08-27"))
    assert st23["status"] == "supported" and st23["nAccepted"] == 1 and st23["nWithheld"] == 0, st23
    st24 = one(s, "cq10_status", run=r["run"], W=r["w1"],
               periodStart=DATE("2024-06-02"), periodEnd=DATE("2024-08-25"))
    assert st24["status"] == "partial" and (st24["nAccepted"], st24["nQualified"], st24["nWithheld"]) == (2, 1, 0), st24
    st09 = one(s, "cq10_status", run=r["run"], W=r["w1"],
               periodStart=DATE("2009-06-07"), periodEnd=DATE("2009-08-30"))
    assert st09["status"] == "partial" and st09["nWithheld"] == 1, st09
    st_unk = one(s, "cq10_status", run=r["run"], W=r["w1"],
                 periodStart=DATE("2022-06-05"), periodEnd=DATE("2022-08-28"))
    assert st_unk["status"] == "unknown", st_unk
    st_oob = one(s, "cq10_status", run=r["run"], W=r["w1"],
                 periodStart=DATE("2027-01-01"), periodEnd=DATE("2027-03-01"))
    assert st_oob["status"] == "not_applicable" and "outside" in st_oob["reason"], st_oob
    st_nw = one(s, "cq10_status", run=r["run"], W=d("facility/F1"),
                periodStart=DATE("2024-06-02"), periodEnd=DATE("2024-08-25"))
    assert st_nw["status"] == "not_applicable", st_nw

    # Policy exclusion check: attaching excluded F4->W1 influence fails SHACL and is excluded by query
    g_bad = rdflib.Graph()
    for t in g:
        g_bad.add(t)
    g_bad.add((r["st_pump24"], L.citesInfluence, r["inf_f4_w1"]))
    _, _, bad_res = check(g_bad, shapes_g, net)
    assert violations(bad_res, "ExplanationStatementShape", "not selected under the run's export policy") > 0, bad_res
    s_bad = to_store(g_bad + net)
    row_bad = next(row for row in ask(s_bad, "cq10_explanation", run=r["run"], W=r["w1"],
                                      periodStart=DATE("2024-06-02"), periodEnd=DATE("2024-08-25"))
                   if local(row["stress"]) == "AttributedPumpingStress")
    assert str(r["inf_f4_w1"]) not in (row_bad["citedInfluences"] or ""), row_bad
    print("  11c. CQ10 fixtures: less pumping raises head (RaisedHead, text says 'raised'), excluded "
          "policy influence rejected by SHACL and filtered by query, imputed-week pumping withheld, "
          "exact IPS boundary, statuses supported/partial/unknown/not_applicable")


def test_cq16_fixture():
    """CQ16 acceptance cases on synthetic fixtures:
      - lower crop demand with both less abstraction and less return flow reports both pathways, not
        an a-priori net sign
      - surface-supplied scenario (WaterSourceShare = 0) produces zero groundwater pumping reduction
      - no-change scenario gives zero forcing changes and zero head change
      - missing WaterSourceShare/ReturnFlowFraction reported explicitly as unsupported assumptions
      - ineligible zone (heuristic only / no supply evidence) reported as not_applicable with reason
      - no ranking across metrics (TotalHeadChange vs HeadChangePerHectare stay strictly separate).
    """
    net = ontology_network()
    rules_g, shapes_g = rdflib.Graph().parse(RULES), rdflib.Graph().parse(SHAPES)
    g, r = build_cq16_fixture(rules_g)
    conforms, _, res = check(g, shapes_g, net)
    assert conforms and violations(res) == 0, res
    s = to_store(g)

    # Opposing pathways: both abstraction and return flow reported, not a sign
    opp = one(s, "cq16_scenario", scenario=r["sc_opp"])
    assert opp["potentialAbstractionChangeM3"] == -60000.0 and opp["returnFlowChangeM3"] == -25000.0, opp
    assert "less groundwater abstraction" in opp["pathwayReport"] and "less return flow" in opp["pathwayReport"], opp
    assert "net sign undetermined" in opp["pathwayReport"] and opp["missingAssumptions"] == "", opp
    assert opp["headChangeLowM"] <= opp["headChangeM"] <= opp["headChangeHighM"], opp
    st_opp = one(s, "cq16_status", scenario=r["sc_opp"])
    assert st_opp["status"] == "partial" and "spans zero" in st_opp["reason"], st_opp

    # Surface-supplied: zero groundwater abstraction change; return-flow pathway only
    surf = one(s, "cq16_scenario", scenario=r["sc_surf"])
    assert surf["potentialAbstractionChangeM3"] == 0.0 and surf["returnFlowChangeM3"] == -8000.0, surf
    assert "surface-supplied" in surf["pathwayReport"], surf
    assert one(s, "cq16_status", scenario=r["sc_surf"])["status"] == "supported"

    # No-change control: zero forcing changes and zero deterministic head change
    zero = one(s, "cq16_scenario", scenario=r["sc_zero"])
    assert (zero["potentialAbstractionChangeM3"], zero["returnFlowChangeM3"], zero["headChangeM"],
            zero["headChangeLowM"], zero["headChangeHighM"]) == (0.0, 0.0, 0.0, 0.0, 0.0), zero

    # Missing assumptions reported as unsupported
    miss = one(s, "cq16_scenario", scenario=r["sc_miss"])
    assert miss["missingAssumptions"] == "WaterSourceShare ReturnFlowFraction" and miss["result"] is None, miss
    st_miss = one(s, "cq16_status", scenario=r["sc_miss"])
    assert st_miss["status"] == "unknown" and "WaterSourceShare" in st_miss["reason"] and "ReturnFlowFraction" in st_miss["reason"], st_miss

    # Ineligible zone: heuristic only + no supply evidence
    inel = one(s, "cq16_scenario", scenario=r["sc_inel"])
    assert inel["eligible"] is False and "heuristic" in inel["eligibilityReason"] and inel["result"] is None, inel
    st_inel = one(s, "cq16_status", scenario=r["sc_inel"])
    assert st_inel["status"] == "not_applicable" and "heuristic" in st_inel["reason"], st_inel

    # No ranking across metrics: querying by rankingMetric returns only that metric's ranked results
    by_tot = [row for row in ask(s, "cq16_scenario", rankingMetric=L.TotalHeadChange) if row["result"] is not None]
    assert [(local(row["scenario"]), row["rank"], local(row["rankingMetric"])) for row in by_tot] == [
        ("opposing-pathways", 1, "TotalHeadChange"),
        ("surface-supplied", 2, "TotalHeadChange"),
    ], by_tot
    by_ha = [row for row in ask(s, "cq16_scenario", rankingMetric=L.HeadChangePerHectare) if row["result"] is not None]
    assert [(local(row["scenario"]), row["rank"], local(row["rankingMetric"])) for row in by_ha] == [
        ("per-hectare", 1, "HeadChangePerHectare"),
    ], by_ha
    assert one(s, "cq16_status", scenario=r["w1"])["status"] == "not_applicable"
    print("  11d. CQ16 fixtures: lower demand reports both abstraction and return-flow pathways (not a sign), "
          "surface-supplied leaves groundwater pumping unchanged, no-change gives zero, missing assumptions "
          "reported, ineligible zone rejected, rankings stay strictly within one metric")


def test_cq09_codes():
    """The resource and level codes cq09_restrictions.rq carries (the store holds no ontology triples)
    equal the skos:notation of each concept in ontology/lulcw.ttl, so the two cannot drift apart."""
    onto = rdflib.Graph().parse(ROOT / "ontology" / "lulcw.ttl")
    query = (CQ / "cq09_restrictions.rq").read_text()
    names = ("SurfaceWaterResource", "GroundwaterResource", "DrinkingWaterSupplyResource",
             "VigilanceLevel", "AlertLevel", "ReinforcedAlertLevel", "CrisisLevel")
    for name in names:
        codes = [str(n) for n in onto.objects(L[name], SKOS.notation)]
        assert len(codes) == 1, (name, codes)
        assert f'(lulcw:{name} "{codes[0]}")' in query, (name, codes[0])
    print(f"  CQ9 codes: the query's {len(names)} resource and level codes = the ontology's notations")


def test_cq09_fixture():
    """CQ9 acceptance cases on synthetic fixtures:
      - mid-week order start yields a clipped dated segment, never a whole-week level;
      - well without a commune returns unknown, never level 0;
      - period before 2012 (outside absence coverage) returns unknown, never 'none';
      - period partly outside coverage returns partial;
      - surface-water restriction is never returned as groundwater (and the reverse);
      - 'no applicable restriction' only when supported (commune known, inside coverage) and empty;
      - candidate département orders of the same resource type appear under candidate_orders.
    """
    net = ontology_network()
    rules_g, shapes_g = rdflib.Graph().parse(RULES), rdflib.Graph().parse(SHAPES)
    g, r = build_cq09_fixture(rules_g)
    conforms, _, res = check(g, shapes_g, net)
    assert conforms and violations(res) == 0, res
    # Facts only, as the release store (src.kg.cq.kg_store) holds no ontology triples: with the ontology
    # network added, a query reading a scheme's skos:notation passed here and found nothing on the data
    # (2026-11-28).
    s = to_store(g)

    # Mid-week SUP start (2023-07-05) queried over week 2023-07-03..2023-07-09 -> clipped segment
    seg_wk = ask(s, "cq09_restrictions", W=r["w_com"],
                 periodStart=DATE("2023-07-03"), periodEnd=DATE("2023-07-09"))
    assert len(seg_wk) == 1, seg_wk
    row = seg_wk[0]
    assert (row["segmentStart"], row["segmentEnd"]) == ("2023-07-05", "2023-07-09"), row
    assert row["resourceCode"] == "SUP" and row["levelNotation"] == "2", row
    assert row["communeCode"] == "66108" and "O1:DDTM-2023-1" in (row["candidate_orders"] or ""), row

    # Multi-segment clipping across level transition (Alert -> Crisis on 2023-07-10)
    seg_2 = ask(s, "cq09_restrictions", W=r["w_com"],
                periodStart=DATE("2023-07-06"), periodEnd=DATE("2023-07-12"),
                resource=L.SurfaceWaterResource)
    assert [(x["segmentStart"], x["segmentEnd"], x["levelNotation"]) for x in seg_2] == [
        ("2023-07-06", "2023-07-09", "2"),
        ("2023-07-10", "2023-07-12", "4"),
    ], seg_2

    # Resource separation: SUP never returned as SOU, and SOU never returned as SUP
    assert ask(s, "cq09_restrictions", W=r["w_com"],
               periodStart=DATE("2023-07-03"), periodEnd=DATE("2023-07-09"),
               resource=L.GroundwaterResource) == []
    st_sou_jul = one(s, "cq09_status", W=r["w_com"],
                     periodStart=DATE("2023-07-03"), periodEnd=DATE("2023-07-09"),
                     resource=L.GroundwaterResource)
    assert st_sou_jul["status"] == "supported" and "no applicable restriction" in st_sou_jul["reason"], st_sou_jul

    assert ask(s, "cq09_restrictions", W=r["w_com"],
               periodStart=DATE("2023-08-01"), periodEnd=DATE("2023-08-10"),
               resource=L.SurfaceWaterResource) == []
    seg_sou = ask(s, "cq09_restrictions", W=r["w_com"],
                  periodStart=DATE("2023-08-01"), periodEnd=DATE("2023-08-10"),
                  resource=L.GroundwaterResource)
    assert len(seg_sou) == 1 and seg_sou[0]["resourceCode"] == "SOU" and seg_sou[0]["levelNotation"] == "1"
    assert "O2:DDTM-2023-2" in (seg_sou[0]["candidate_orders"] or ""), seg_sou[0]

    # Well without a commune -> unknown, never level 0
    assert ask(s, "cq09_restrictions", W=r["w_nocom"],
               periodStart=DATE("2023-07-03"), periodEnd=DATE("2023-07-09")) == []
    st_nocom = one(s, "cq09_status", W=r["w_nocom"],
                   periodStart=DATE("2023-07-03"), periodEnd=DATE("2023-07-09"))
    assert st_nocom["status"] == "unknown" and "commune" in st_nocom["reason"].lower(), st_nocom

    # Pre-2012 period -> unknown, never 'none'
    st_pre = one(s, "cq09_status", W=r["w_com"],
                 periodStart=DATE("2011-06-01"), periodEnd=DATE("2011-06-30"))
    assert st_pre["status"] == "unknown" and "outside" in st_pre["reason"].lower(), st_pre

    # Period partly outside coverage -> partial
    st_part = one(s, "cq09_status", W=r["w_com"],
                  periodStart=DATE("2011-12-15"), periodEnd=DATE("2012-01-15"))
    assert st_part["status"] == "partial", st_part

    # Supported empty period inside coverage -> 'no applicable restriction'
    st_none = one(s, "cq09_status", W=r["w_com"],
                  periodStart=DATE("2023-05-01"), periodEnd=DATE("2023-05-31"))
    assert st_none["status"] == "supported" and "no applicable restriction" in st_none["reason"], st_none
    assert one(s, "cq09_status", W=r["com"],
               periodStart=DATE("2023-07-03"), periodEnd=DATE("2023-07-09"))["status"] == "not_applicable"
    print("  11e. CQ9 fixtures: mid-week clipping, SUP/SOU isolation, missing commune -> unknown, "
          "pre-2012 -> unknown, partial coverage, supported 'no applicable restriction', candidate_orders")


def test_cq13_fixture():
    """CQ13 acceptance cases on synthetic fixtures:
      - proximity <= 100 m is SameSiteCandidate (never DocumentedSameSite without a cited passage);
      - alternating +1/-1/+1/-1 gives 50% positive / 50% negative (not a head-ordering rule);
      - DocumentedSameSite exposes its cited passage;
      - under-minimum (< 26 matched weeks) exposes counts only, no statistics, status partial;
      - missing window -> unknown; non-pair -> not_applicable; query works by pair or by well.
    """
    net = ontology_network()
    rules_g, shapes_g = rdflib.Graph().parse(RULES), rdflib.Graph().parse(SHAPES)
    g, r = build_cq13_fixture(rules_g)
    conforms, _, res = check(g, shapes_g, net)
    assert conforms and violations(res) == 0, res
    s = to_store(g + net)

    cand = one(s, "cq13_pairs", pair=r["pair_cand"], window=ox.Literal("train"))
    assert local(cand["pairType"]) == "SameSiteCandidate" and cand["documentedPassage"] is None, cand
    assert cand["distanceM"] == 25.0 and cand["matchedWeeks"] == 28, cand
    assert (cand["fractionPositive"], cand["fractionNegative"], cand["fractionNearZero"]) == (0.5, 0.5, 0.0), cand
    assert cand["medianDiffM"] == 0.0 and cand["nearZeroToleranceM"] == 0.05, cand

    doc = one(s, "cq13_pairs", pair=r["pair_doc"], window=ox.Literal("train"))
    assert local(doc["pairType"]) == "DocumentedSameSite" and doc["documentedPassage"] == str(r["passage"]), doc

    # Querying by well W_SH returns both pair_cand and pair_near ordered by distance
    by_w = ask(s, "cq13_pairs", W=r["w_sh"], window=ox.Literal("train"))
    assert [local(x["pairType"]) for x in by_w] == ["SameSiteCandidate", "NearbyComparison"], by_w

    # Under-minimum summary: counts only, no stats, status partial
    short = one(s, "cq13_pairs", pair=r["pair_short"], window=ox.Literal("train"))
    assert short["matchedWeeks"] == 12 and short["medianDiffM"] is None and short["fractionPositive"] is None, short
    assert one(s, "cq13_status", pair=r["pair_cand"], window=ox.Literal("train"))["status"] == "supported"
    assert one(s, "cq13_status", pair=r["pair_short"], window=ox.Literal("train"))["status"] == "partial"
    assert one(s, "cq13_status", pair=r["pair_short"], window=ox.Literal("f25"))["status"] == "unknown"
    assert one(s, "cq13_status", pair=r["w_sh"], window=ox.Literal("train"))["status"] == "not_applicable"
    print("  11f. CQ13 fixtures: SameSiteCandidate != DocumentedSameSite, +1/-1 50% positive, cited "
          "passage exposed, < 26 matched -> partial counts only, query by pair or well")


def test_data_cq15(store, facts_file):
    """CQ15 on v5 real data: LU-6 parcel outcomes = irrigation_s2_parcels_v5.parquet, all 65 wells'
    zone shares = irrigation_s2_wells.parquet, recomputed LU-6 zone shares from graph overlaps and
    outcomes match parquet within 1e-9, supply context has no parcel links, status states heuristic."""
    if DATASET != "v5":
        return
    status_map = {
        "ProbablyIrrigated": "positive",
        "NotProbablyIrrigated": "negative",
        "InsufficientSatelliteData": "insufficient_data",
        "WetSeason": "not_applicable",
    }
    p_df = pd.read_parquet(INTERIM / f"irrigation_s2_parcels_{DATASET}.parquet",
                           columns=["year", "ID_PARCEL", "status"])
    p_df["ID_PARCEL"] = p_df["ID_PARCEL"].astype(str)
    want_parcel = p_df.set_index(["year", "ID_PARCEL"])["status"].to_dict()

    w_df = pd.read_parquet(DATASET_DIR / "irrigation_s2_wells.parquet")
    want_well = {
        (r.code_bss, str(r.year)): (
            None if pd.isna(r.share_positive) else float(r.share_positive),
            float(r.area_classified_ha) * 1e4,
            float(r.coverage),
        )
        for r in w_df.itertuples(index=False)
    }

    zones = iris(store, "SELECT ?c ?z WHERE { ?z a lulcw:CropDemandZone ; lulcw:zoneOf/lulcw:bssCode ?c }")
    assert len(zones) == 65, len(zones)

    # 1. All 65 wells x 9 annual editions via cq15_zone_share (585 rows) + 65 train rows
    n_annual = 0
    for code, z_iri in zones.items():
        sh_rows = ask(store, "cq15_zone_share", zone=z_iri, yearStart=2017, yearEnd=2025)
        assert len(sh_rows) == 9, (code, len(sh_rows))
        for r in sh_rows:
            w_share, w_area, w_cov = want_well[(code, str(r["year"]))]
            assert abs(r["classifiedAreaM2"] - w_area) <= 1e-6 * max(1.0, w_area), (code, r)
            assert abs(r["classifiedFraction"] - w_cov) <= 1e-12, (code, r)
            if w_share is None:
                assert r["sharePositive"] is None, (code, r)
            else:
                assert r["sharePositive"] is not None and abs(r["sharePositive"] - w_share) <= 1e-12, (code, r)
            assert local(r["ruleValidity"]) == "HeuristicRule"
            n_annual += 1

    # 2. LU-6 zones: every parcel-season outcome = T76 Python status, and recomputed shares within 1e-9
    lu6 = ("10906X0039/C2-1", "10964X0119/NYLS-1")
    n_cls_tot = 0
    per_well_counts = {}
    for code in lu6:
        z_iri = zones[code]
        tally = Counter()
        for y in range(2017, 2026):
            rows_y = ask(store, "cq15_classifications", zone=z_iri, year=y)
            assert len(rows_y) > 0, (code, y)
            pos_m2 = neg_m2 = tot_m2 = 0.0
            for r in rows_y:
                out_name = local(r["outcome"])
                assert status_map[out_name] == want_parcel[(y, r["parcelId"])], (code, y, r["parcelId"], out_name)
                tally[out_name] += 1
                a = r["overlapAreaM2"]
                tot_m2 += a
                if out_name == "ProbablyIrrigated":
                    pos_m2 += a
                elif out_name == "NotProbablyIrrigated":
                    neg_m2 += a
            cls_m2 = pos_m2 + neg_m2
            recomp_share = pos_m2 / cls_m2 if cls_m2 > 0 else None
            recomp_cov = cls_m2 / tot_m2 if tot_m2 > 0 else None
            w_share, _, w_cov = want_well[(code, str(y))]
            assert abs(recomp_share - w_share) <= 1e-9, (code, y, recomp_share, w_share)
            assert abs(recomp_cov - w_cov) <= 1e-9, (code, y, recomp_cov, w_cov)
            st = one(store, "cq15_status", zone=z_iri, year=y)
            assert st["status"] == "partial" and "heuristic" in st["reason"].lower() and st["parcelsClassified"] == len(rows_y), (code, y, st)
            n_cls_tot += len(rows_y)
        per_well_counts[code] = dict(tally)
        sup = ask(store, "cq15_supply_context", zone=z_iri)
        assert all(r["parcelLink"] == "none" for r in sup), (code, sup)
        assert one(store, "cq15_status", zone=z_iri, year=2016)["status"] == "unknown"

    # MILLAS C2-1 has a CQ6 canal association on 718BP02 in its separate supply context
    sup_millas = ask(store, "cq15_supply_context", zone=zones["10906X0039/C2-1"])
    assert any(r["kind"] == "canal_association" and r["unitCode"] == "718BP02" for r in sup_millas), sup_millas

    # Non-LU-6 zone has zone-level share (heuristic partial) and facts-only LU-6 is unknown
    other = next(c for c in zones if c not in lu6)
    st_other = one(store, "cq15_status", zone=zones[other], year=2020)
    assert st_other["status"] == "partial" and "heuristic" in st_other["reason"].lower() and st_other["parcelsClassified"] == 0, st_other
    facts_only = store_of(facts_file)
    st_f = one(facts_only, "cq15_status", zone=zones[lu6[0]], year=2020)
    assert st_f["status"] == "unknown" and "missing or stale" in st_f["reason"], st_f
    print(f"  18. data: CQ15 {n_annual} annual zone shares (65 wells x 9 seasons) = irrigation_s2_wells.parquet; "
          f"{n_cls_tot} LU-6 parcel-seasons = irrigation_s2_parcels_v5.parquet ({per_well_counts}); "
          "recomputed LU-6 shares match parquet within 1e-9; supply context separate (no parcel links); "
          "heuristic stated in cq15_status; facts without rules: unknown")


def test_data_cq09(store):
    """CQ9 on v5 real data: every one of the 65 wells checked against a pandas oracle on
    data/interim/vigieau_communes_66.parquet, including pre-2012 unknown and SUP/SOU separation."""
    if DATASET != "v5":
        return
    from src.config import RAW
    from src.kg import restrictions as R

    vc = pd.read_parquet(R.COMMUNES_PARQUET)
    st = pd.read_parquet(RAW / "hubeau" / "stations_66.parquet",
                         columns=["code_bss", "code_commune_insee"]).set_index("code_bss")
    pz = iris(store, "SELECT ?c ?w WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?c }")
    assert len(pz) == 65, len(pz)

    # Check every well across a rich summer drought window (2023-07-01..2023-09-30) against pandas
    t0, t1 = pd.Timestamp("2023-07-01"), pd.Timestamp("2023-09-30")
    sub = vc[vc["date"].between(t0, t1)]
    tot_segs = 0
    for code, w_iri in pz.items():
        insee = str(st.loc[code, "code_commune_insee"]).strip()
        got = ask(store, "cq09_restrictions", W=w_iri,
                  periodStart=DATE("2023-07-01"), periodEnd=DATE("2023-09-30"))
        # Reconstruct daily level map from returned clipped segments and compare to parquet
        com_df = sub[sub["commune"] == insee].set_index("date")
        for rtype in ("SUP", "SOU", "AEP"):
            want_days = com_df[rtype].astype(int)
            got_days = pd.Series(0, index=want_days.index, dtype=int)
            for row in got:
                if row["resourceCode"] != rtype:
                    continue
                assert row["communeCode"] == insee, (code, row)
                s_d, e_d = pd.Timestamp(row["segmentStart"]), pd.Timestamp(row["segmentEnd"])
                got_days.loc[s_d:e_d] = int(row["levelNotation"])
                tot_segs += 1
            assert got_days.equals(want_days), (code, insee, rtype)
        assert one(store, "cq09_status", W=w_iri,
                   periodStart=DATE("2023-07-01"), periodEnd=DATE("2023-09-30"))["status"] == "supported"
        # Pre-2012 period must return unknown, never 'none'
        assert one(store, "cq09_status", W=w_iri,
                   periodStart=DATE("2011-06-01"), periodEnd=DATE("2011-06-30"))["status"] == "unknown"
    print(f"  19. data: CQ9 checked all {len(pz)} wells on 2023-07-01..2023-09-30 ({tot_segs} clipped "
          "segments = vigieau_communes_66.parquet daily oracle); pre-2012 -> unknown for every well")


def test_data_cq13(store):
    """CQ13 on v5 real data: every pair and training window matches data/interim/head_pairs_v5.parquet."""
    if DATASET != "v5":
        return
    from src.kg import head_pairs as HP

    want = pd.read_parquet(HP.out_path())
    got = ask(store, "cq13_pairs")
    assert len(got) == len(want) == 51, (len(got), len(want))
    by_key = {(r["shallowCode"], r["deepCode"], r["window"]): r for r in got}
    for w in want.itertuples(index=False):
        r = by_key[(w.shallow, w.deep, w.window)]
        assert local(r["pairType"]) == w.pair_type and r["documentedPassage"] is None, r
        assert (r["matchedWeeks"], r["shallowOnlyWeeks"], r["deepOnlyWeeks"]) == (
            int(w.matched_weeks), int(w.shallow_only_weeks), int(w.deep_only_weeks)
        ), r
        assert abs(r["distanceM"] - w.distance_m) <= 0.15, (r["distanceM"], w.distance_m)
        if int(w.matched_weeks) >= int(w.min_matched_weeks):
            assert abs(r["medianDiffM"] - w.median_diff_m) <= 1e-12
            assert abs(r["p10DiffM"] - w.p10_diff_m) <= 1e-12
            assert abs(r["p90DiffM"] - w.p90_diff_m) <= 1e-12
            assert abs(r["fractionPositive"] - w.frac_positive) <= 1e-12
            assert abs(r["fractionNegative"] - w.frac_negative) <= 1e-12
            assert abs(r["fractionNearZero"] - w.frac_near_zero) <= 1e-12
            assert one(store, "cq13_status", pair=ox.NamedNode(r["pair"]),
                       window=ox.Literal(w.window))["status"] == "supported"
        else:
            assert r["medianDiffM"] is None
            assert one(store, "cq13_status", pair=ox.NamedNode(r["pair"]),
                       window=ox.Literal(w.window))["status"] == "partial"
    print(f"  20. data: CQ13 {len(got)} pair-window rows (17 pairs x 3 windows) = head_pairs_v5.parquet")


def test_data_zones(store):
    """CQ16 by commune, CQ17 and CQ18: the released graph against the pandas tables (the fixture and the reasoner are in tests/test_zones_kg.py)."""
    if DATASET != "v5":
        return
    from tests.test_zones_kg import test_released_graph
    test_released_graph(store)


def test_data_greenhouse(store):
    """CQ19 to CQ21: the released graph against the pandas tables (the fixture and the reasoner are in tests/test_greenhouse_kg.py)."""
    if DATASET != "v5":
        return
    from tests.test_greenhouse_kg import test_released_graph
    test_released_graph(store)


def main():
    s, u, g = fixture_store()
    test_cq1_fixture(s)
    test_cq3_fixture(s, u)
    test_cq11_fixture(s)
    test_cq2_fixture(s)
    test_cq12_fixture(s)
    test_cq7_fixture(s)
    test_cq8_fixture(s)
    test_cq4_fixture(s, u)
    test_cq5_fixture(s, u)
    test_cq6_fixture(s, u)
    test_cq8_rivers_fixture(s, g)
    test_cq15_fixture()
    test_cq10_fixture()
    test_cq16_fixture()
    test_cq09_codes()
    test_cq09_fixture()
    test_cq13_fixture()
    facts, derived = KG / f"lulcw_kg_{DATASET}.ttl", KG / f"lulcw_kg_{DATASET}_rules.ttl"
    if facts.exists() and derived.exists():
        release.check()            # the files must form a validated release (src.kg.release)
        store = store_of(facts, derived)
        test_data(store)
        test_data_forcing(store, facts)
        test_data_recharge(store)
        test_data_rivers(store)
        test_data_cq15(store, facts)
        test_data_cq09(store)
        test_data_cq13(store)
        test_data_zones(store)
        test_data_greenhouse(store)
    else:
        print("  12-17. skipped: run src.kg.build_kg and src.kg.apply_rules first")
    print("test_cq: all checks passed")


if __name__ == "__main__":
    main()
