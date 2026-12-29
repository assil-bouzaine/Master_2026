"""Checks of the functional zones, farm signs and regional crop results in the graph (ontology 0.15.0; plan v3 §9 items 19 to 21; CQ16 to CQ18).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_zones_kg            # all, about 1 min
    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_zones_kg fixture     # the made-up case only

1. Made-up case with known answers: squares and communes on both sides of every limit, an aquifer with too few squares, a secret census figure.
2. Negative controls: a drainage zone without a map, a zone without its assessment, rules not run, a result outside its range, a missing sign.
3. HermiT infers the same zones from the assessments alone, by the axioms of the ontology.
4. The released graph gives the zones, signs and results of the pandas tables, and the drainage role answers "unknown" with its reason.
"""
import copy
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyoxigraph as ox
import rdflib
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, RDFS, XSD

from src.kg import cq
from src.kg.apply_rules import RULES, SHAPES, check, ontology_network, rule_records, run_rules
from src.kg.build_kg import GEO, L, PROV, SOSA, dbl, iri, write_turtle

KINDS = {"priority": L.PriorityRecharge, "intensive": L.IntensiveAbstraction, "competing": L.CompetingUses}
CLASS = {L.PriorityRecharge: L.PriorityRechargeZone, L.IntensiveAbstraction: L.IntensiveAbstractionZone, L.CompetingUses: L.CompetingUseZone}


def fixture():
    g, a = rdflib.Graph(), None
    a = g.add
    day = lambda y: Literal(f"{y}-01-01", datatype=XSD.date)  # noqa: E731

    def balance(node, place, area, r50, r100, r150, group=None, sim2=None):
        a((node, RDF.type, L.RainRechargeBalance))
        a((node, SOSA.hasFeatureOfInterest, place))
        a((node, L.balanceAreaM2, dbl(area)))
        for p, v in ((L.rechargeSoil50MmYr, r50), (L.rechargeSoil100MmYr, r100), (L.rechargeSoil150MmYr, r150), (L.rechargeSim2MmYr, sim2)):
            if v is not None:
                a((node, p, dbl(v)))
        a((node, L.periodStart, day(2005)))
        a((node, L.periodEnd, day(2024)))
        a((node, PROV.wasGeneratedBy, iri("execution", "fixture")))
        if group is not None:
            a((node, L.balanceOf, group))

    # aquifer G: 12 squares; with the main soil the four best are 9, 10, 11 and 12; square 9 fails with both other soils, 10 with one
    groups = {k: iri("unit-group", k) for k in ("g", "h")}
    for k in groups.values():
        a((k, RDF.type, L.HydrogeologicalUnitGroup))
        a((k, RDFS.label, Literal("aquifer " + str(k)[-1], lang="en")))
    main = {i: 100.0 + i for i in range(1, 13)}
    fifty, deep = {i: 200.0 + i for i in main}, {i: 50.0 + i for i in main}
    fifty[9], deep[9], deep[10] = 150.0, 20.0, 21.0
    for key, squares in (("g", range(1, 13)), ("h", range(1, 12))):
        for i in squares:
            sq = iri("map-square", f"{key}{i}")
            a((sq, RDF.type, L.MapSquare))
            a((sq, RDFS.label, Literal(f"square {key}{i}", lang="en")))
            geom = iri("geometry", "map-square", f"{key}{i}")
            a((geom, RDF.type, GEO.Geometry))
            a((sq, GEO.hasGeometry, geom))
            balance(iri("rain-recharge", "square", f"{key}{i}"), sq, 6e5, fifty[i], main[i], deep[i], groups[key])
    # communes: 1 km² of outcrop, recharge 120, 100 and 80 mm = 120, 100 and 80 thousand m³; Météo-France 50 mm
    pumped = {"sure": (60e3, 90e3), "likely": (70e3, 40e3), "low-only": (30e3, 40e3), "nothing": (10e3, 10e3), "one-use": (190e3, 10e3), "limit": (80e3, 20e3)}
    for name, (drink, farm) in pumped.items():
        c = iri("commune", name)
        a((c, RDF.type, L.AdministrativeArea))
        a((c, RDFS.label, Literal(name, lang="fr")))
        balance(iri("rain-recharge", "commune", name), c, 1e6, 120.0, 100.0, 80.0, sim2=50.0)
        for use, v in ((L.DrinkingWaterUse, drink), (L.IrrigationUse, farm)):
            m = iri("area-abstraction", name, str(use).rsplit("#")[-1])
            for p, o in ((RDF.type, L.AreaAbstractionMean), (SOSA.hasFeatureOfInterest, c), (L.waterUse, use), (L.meanAnnualVolumeM3, dbl(v)), (L.periodStart, day(2020)), (L.periodEnd, day(2024)),
                         (PROV.wasDerivedFrom, iri("release", "bnpe"))):
                a((m, p, o))
    # farms: enough of them, just at the limits; one secret figure; too few farms
    for name, n, output, share, old in (("sure", 10, 99_999.0, 0.5, 0.49), ("likely", 40, 100_000.0, None, 0.5), ("nothing", 9, 10_000.0, 0.9, 0.9)):
        r = iri("farm-census", "2020", name)
        for p, o in ((RDF.type, L.FarmCensusRecord), (SOSA.hasFeatureOfInterest, iri("commune", name)), (L.farmCount, Literal(n, datatype=XSD.integer)), (L.outputPerFarmEur, dbl(output)),
                     (L.irrigatedLandShare, None if share is None else dbl(share)), (L.olderManagersShare, dbl(old)), (L.inRelease, iri("release", "census"))):
            if o is not None:
                a((r, p, o))
    s, body = iri("regional-crop-scenario", "x"), iri("groundwater-body", "DG243")
    for t in ((s, RDF.type, L.RegionalCropScenario), (s, L.alternativeCropClass, iri("crop-class", "vine")), (iri("crop-class", "vine"), RDF.type, L.CropClass), (s, L.changedLandShare, dbl(0.1)),
              (s, RDFS.comment, Literal("assumptions", lang="en")), (body, RDF.type, L.GroundwaterBody)):
        a(t)
    for name, lo, mid, hi, k, ok in (("sure", 5.0, 9.0, 12.0, 1, True), ("likely", -2.0, 1.0, 3.0, 2, False), ("nothing", -9.0, -5.0, -1.0, 3, False)):
        r = iri("regional-crop-result", name)
        for p, o in ((RDF.type, L.RegionalCropResult), (L.regionalScenario, s), (L.resultArea, iri("commune", name)), (L.resultAquifer, body), (L.waterGainLowM3Yr, dbl(lo)), (L.waterGainM3Yr, dbl(mid)),
                     (L.waterGainHighM3Yr, dbl(hi)), (L.rank, Literal(k, datatype=XSD.integer)), (L.robustFirstChoice, Literal(ok))):
            a((r, p, o))
    a((L.AgriculturalDrainage, L.unknownReason, Literal("no map")))
    return g


def derived(g):
    """{(kind, place): confidence} and {(place, sign): state} of a graph."""
    end = lambda x: str(x).rsplit("/", 1)[-1].rsplit("#", 1)[-1]  # noqa: E731
    zones = {(end(g.value(a, L.zoneKind)), end(g.value(a, L.assessedPlace))): end(g.value(a, L.confidence)) for a in g.subjects(RDF.type, L.ZoneAssessment)}
    signs = {(end(g.value(a, L.assessedPlace)), end(g.value(a, L.farmSign))): (None if g.value(a, L.signPresent) is None else g.value(a, L.signPresent).toPython()) for a in g.subjects(RDF.type, L.FarmSignAssessment)}
    return zones, signs


def only(graph, rule_words):
    """The shapes or rules graph without the targets of the shapes whose name does not hold one of the words: the made-up case has no wells."""
    out = copy.deepcopy(graph)
    SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    for p in (SH.targetClass, SH.targetNode, SH.targetSubjectsOf, SH.targetObjectsOf):
        for s in set(out.subjects(p, None)):
            if not any(w in str(s) for w in rule_words):
                out.remove((s, p, None))
    return out


WORDS = ("PriorityRecharge", "IntensiveAbstraction", "CompetingUse", "FarmSign", "MapSquare", "RainRecharge", "RechargeThreshold", "ZoneAssessment", "AgriculturalDrainage", "AreaAbstraction", "FarmCensus", "RegionalCrop")


def test_fixture():
    rules, shapes = only(rdflib.Graph().parse(RULES), WORDS), only(rdflib.Graph().parse(SHAPES), WORDS)
    facts = fixture()
    records = rule_records(rules, "test", facts)
    added = run_rules(facts, rules, records)
    full = facts + records + added
    zones, signs = derived(full)
    assert zones == {("PriorityRecharge", "g9"): "Possible", ("PriorityRecharge", "g10"): "Probable", ("PriorityRecharge", "g11"): "Confident", ("PriorityRecharge", "g12"): "Confident",
                     ("IntensiveAbstraction", "sure"): "Confident", ("IntensiveAbstraction", "likely"): "Probable", ("IntensiveAbstraction", "one-use"): "Confident",
                     ("CompetingUses", "sure"): "Confident", ("CompetingUses", "likely"): "Probable", ("CompetingUses", "low-only"): "Possible", ("CompetingUses", "limit"): "Possible"}, zones
    assert signs == {("sure", "SmallFarms"): True, ("sure", "IrrigationDependence"): True, ("sure", "AgeingManagers"): False,
                     ("likely", "SmallFarms"): False, ("likely", "IrrigationDependence"): None, ("likely", "AgeingManagers"): True}, signs
    for kind, cls in CLASS.items():
        assert {str(x).rsplit("/", 1)[-1] for x in full.subjects(RDF.type, cls)} == {p for k, p in zones if k == str(kind).rsplit("#", 1)[-1]}
    assert not set(full.subjects(RDF.type, L.AgriculturalDrainageZone))
    onto = ontology_network()
    ok, _, results = check(full, shapes, onto)
    assert ok, results
    print("  1. made-up case: every zone, confidence and sign as expected; no violation")

    def broken(change, words):
        g = copy.deepcopy(full)
        change(g)
        fine, _, found = check(g, shapes, onto)
        assert not fine and any(words in k for k in found), (words, fine, found)
    sure = iri("commune", "sure")
    broken(lambda g: g.add((sure, RDF.type, L.AgriculturalDrainageZone)), "map of drained fields")
    broken(lambda g: g.add((iri("commune", "nothing"), RDF.type, L.IntensiveAbstractionZone)), "has its assessment")
    broken(lambda g: [g.remove((None, None, z)) or g.remove((z, None, None)) for z in list(g.objects(sure, L.hasZoneAssessment))] and g.remove((sure, RDF.type, L.CompetingUseZone)) or g.remove((sure, RDF.type, L.IntensiveAbstractionZone)), "rules not run")
    broken(lambda g: g.set((iri("regional-crop-result", "sure"), L.waterGainM3Yr, dbl(99.0))), "inside its own range")
    broken(lambda g: g.remove((iri("farm-census", "2020", "sure") + "/SmallFarms", None, None)), "three farm sign assessments")
    broken(lambda g: g.set((iri("rain-recharge", "square", "g1"), L.rechargeSoil150MmYr, dbl(999.0))), "deeper soil")
    print("  2. six negative controls are caught")
    return full


def test_reasoner(full):
    """The axioms alone give the zones: assessments without any zone class, reasoned with HermiT."""
    from tests.test_ontology import ONTO, robot
    bare, wanted = rdflib.Graph(), set()
    for a in full.subjects(RDF.type, L.ZoneAssessment):
        place, kind = full.value(a, L.assessedPlace), full.value(a, L.zoneKind)
        bare.add((place, L.hasZoneAssessment, a))
        bare.add((a, L.zoneKind, kind))
        wanted.add((place, CLASS[kind]))
    onto = URIRef("https://w3id.org/lulcw/test/zones")
    bare.add((onto, RDF.type, rdflib.OWL.Ontology))
    bare.add((onto, rdflib.OWL.imports, URIRef("https://w3id.org/lulcw/meta")))
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "in.ttl", Path(d) / "out.ttl"
        bare.serialize(src, format="turtle")
        rc, log = robot("reason", "--input", src, "--reasoner", "HermiT", "--axiom-generators", "ClassAssertion", "--output", out)
        assert rc == 0, log
        g = rdflib.Graph().parse(out)
    got = {(s, o) for s, o in g.subject_objects(RDF.type) if o in set(CLASS.values()) | {L.AgriculturalDrainageZone}}
    assert got == wanted, (got - wanted, wanted - got)
    print(f"  3. HermiT infers the {len(wanted)} zone memberships from the axioms, and no drainage zone")


def test_queries_on_fixture(full):
    s = ox.Store()
    with tempfile.TemporaryDirectory() as d:
        write_turtle(full, Path(d) / "f.ttl")
        s.bulk_load(path=str(Path(d) / "f.ttl"), format=ox.RdfFormat.TURTLE)
    rows = cq.ask(s, "cq16_where", aquifer=iri("groundwater-body", "DG243"))
    assert [(r["name"], r["direction"], r["robustFirstChoice"]) for r in rows] == [("sure", "gain", True), ("likely", "depends", False), ("nothing", "loss", False)]
    z = cq.ask(s, "cq17_zones", kind=L.IntensiveAbstraction)
    assert {(r["name"], cq.local(r["confidence"]), round(r["pumpedM3Yr"]), round(r["rechargeM3Yr"])) for r in z} == {("sure", "Confident", 150000, 100000), ("likely", "Probable", 110000, 100000), ("one-use", "Confident", 200000, 100000)}
    assert len(cq.ask(s, "cq17_zones")) == 11 and {r["aquifer"] for r in cq.ask(s, "cq17_zones", kind=L.PriorityRecharge)} == {"aquifer g"}
    st = {k: cq.one(s, "cq17_status", kind=L[k]) for k in ("PriorityRecharge", "IntensiveAbstraction", "AgriculturalDrainage", "CompetingUses", "Aquifer")}
    assert [(st[k]["status"], st[k]["placesExamined"], st[k]["zones"]) for k in st] == [("partial", 23, 4), ("partial", 6, 3), ("unknown", 0, 0), ("partial", 6, 4), ("not_applicable", 0, 0)], st
    assert st["AgriculturalDrainage"]["reason"] == "no map"
    f = {cq.local(r["sign"]): (r["state"], r["figure"]) for r in cq.ask(s, "cq18_farms", commune=iri("commune", "likely"))}
    assert f == {"SmallFarms": ("no", 100000.0), "IrrigationDependence": ("unknown", None), "AgeingManagers": ("yes", 0.5)}, f
    assert [cq.one(s, "cq18_status", commune=iri("commune", c))["status"] for c in ("sure", "likely", "nothing", "one-use", "elsewhere")] == ["supported", "partial", "unknown", "unknown", "not_applicable"]
    print("  4. the five queries answer the made-up case, with their unknown and not-applicable answers")


def test_released_graph(s=None):
    from src.analysis.farms_and_uses import competing, signs
    from src.dataset import functional_zones as FZ
    from src.kg import zones as Z
    sq, co, farms, crops, names = Z.tables()
    sq, co = FZ.classify(sq, co)
    co["competing"] = competing(co)
    s = s or cq.kg_store()
    got = {k: {} for k in KINDS}
    for commune in list(names.index[:10]) + ["66021", "66108"]:
        assert cq.one(s, "cq18_status", commune=iri("commune", commune))["status"] in ("supported", "partial", "unknown")
    for r in cq.ask(s, "cq17_zones"):
        got[next(k for k, v in KINDS.items() if str(v) == r["kind"])][cq.local(r["place"])] = cq.local(r["confidence"])
    for kind, table, key in (("priority", sq, "square"), ("intensive", co, "insee"), ("competing", co, "insee")):
        t = table[table[kind] != "none"].set_index(key)[kind].to_dict()
        assert got[kind] == t, (kind, len(got[kind]), len(t))
    want = signs(pd.read_parquet(Z.CENSUS)).reindex(names.index)
    want = want[want["farms"] >= 10]
    state = {(cq.local(r["commune"]), cq.local(r["sign"])): r["state"] for r in cq.ask(s, "cq18_farms")}
    word = lambda v: "unknown" if pd.isna(v) else "yes" if v else "no"  # noqa: E731
    assert state == {(c, k): word(want.loc[c, col]) for c in want.index for k, col in (("SmallFarms", "small"), ("IrrigationDependence", "irrigated"), ("AgeingManagers", "ageing"))}
    for name, body in Z.BODY.items():
        rows = pd.DataFrame(cq.ask(s, "cq16_where", aquifer=iri("groundwater-body", body)))
        t = crops[crops["aquifer"] == name].sort_values("rank")
        assert rows["commune"].map(cq.local).tolist() == t["insee"].tolist() and np.allclose(rows[["lowM3Yr", "waterGainM3Yr", "highM3Yr"]], t[["low", "mean", "high"]], rtol=0, atol=0)
        assert rows["direction"].tolist() == t["class"].tolist() and rows["robustFirstChoice"].tolist() == t["robust"].tolist()
        print(f"     {name}: first choices {', '.join(rows.loc[rows['robustFirstChoice'], 'name'])}")
    for kind in KINDS.values():
        assert cq.one(s, "cq17_status", kind=kind)["status"] == "partial"
    d = cq.one(s, "cq17_status", kind=L.AgriculturalDrainage)
    assert d["status"] == "unknown" and "No public map" in d["reason"]
    print(f"  5. released graph = pandas: {', '.join(f'{len(v)} {k}' for k, v in got.items())}, {len(state)} farm signs, {len(crops)} crop results; drainage unknown")


if __name__ == "__main__":
    g = test_fixture()
    test_queries_on_fixture(g)
    test_reasoner(g)
    if "fixture" not in sys.argv[1:]:
        test_released_graph()
    print("test_zones_kg: all checks passed")
