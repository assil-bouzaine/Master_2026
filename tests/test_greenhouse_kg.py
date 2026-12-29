"""Checks of greenhouses, land-use conversion, irrigation methods and artificial recharge in the graph (ontology 0.16.0; plan v3 §9 item 23; CQ19 to CQ21).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_greenhouse_kg            # all, about 1 min
    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_greenhouse_kg fixture     # the made-up case only

1. Made-up case: the rule of order 84 on both sides of every limit, a crop that must not count as a reference, a dose that depends on the farmer.
2. Negative controls, one per sentence the shapes defend.
3. HermiT: a greenhouse said to be soilless is an intensive one, and denying any of its three properties is a contradiction.
4. The queries answer the made-up case, with their unknown and not-applicable answers.
5. The released graph gives the figures of the pandas tables, and each derived level is the one of the pandas rule.
"""
import copy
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
from src.kg.build_kg import L, PROV, SOSA, dbl, iri, write_turtle
from tests.test_zones_kg import only

WORDS = ("LandUse", "ProfileAgrees", "ConversionEffect", "IntensiveGreenhouse", "GreenhouseCover", "IrrigationMethod", "ManagedRecharge", "NoInfluenceThrough")
END = lambda x: str(x).rsplit("/", 1)[-1].rsplit("#", 1)[-1]  # noqa: E731
RUN = iri("execution", "fixture")


def fixture():
    g = rdflib.Graph()

    def put(s, *pairs):
        for p, o in pairs:
            if o is not None:
                g.add((s, p, o))
        return s
    en = lambda x: Literal(x, lang="en")  # noqa: E731
    # crops: two are usually irrigated (means 3,000 and 6,000); a third, partly irrigated, must not move the reference
    crops = {"thrifty": (2500, 3000, 3500, L.UsuallyIrrigated), "thirsty": (5000, 6000, 6500, L.UsuallyIrrigated), "other": (8000, 9000, 9500, L.PartlyIrrigated), "just-below": (1000, 2000, 2999, L.PartlyIrrigated),
             "at-the-least": (1000, 2000, 3000, L.PartlyIrrigated)}
    uses = {k: (*v[:3], None, None, iri("crop-class", k)) for k, v in crops.items()}
    uses |= {"grove": (0, 0, 0, 0, 47, L.TraditionalOliveGrove), "in-soil": (6000, 7000, 8000, 10, 20, L.SoilGrownGreenhouse), "soilless": (6000.1, 7000, 8000, 700, 1500, L.SoillessGreenhouse)}
    for k, (*_, assumption) in crops.items():
        put(iri("crop-class", k), (RDF.type, L.CropClass), (L.irrigationAssumption, assumption))
    for k, (low, mean, high, give, most, what) in uses.items():
        put(iri("land-use-profile", k), (RDF.type, L.LandUseProfile), (RDFS.label, en(k)), (L.profileOf, what), (L.waterAppliedLowM3HaYr, dbl(low)), (L.waterAppliedMeanM3HaYr, dbl(mean)), (L.waterAppliedHighM3HaYr, dbl(high)),
            (L.nitrogenGivenLowKgHaYr, None if give is None else dbl(give)), (L.nitrogenGivenHighKgHaYr, None if most is None else dbl(most)), (PROV.wasGeneratedBy, RUN))
    put(iri("land-use-profile", "just-below"), (L.nitrogenGivenLowKgHaYr, dbl(0)), (L.nitrogenGivenHighKgHaYr, dbl(0)))
    c = put(iri("land-use-conversion", "x"), (RDF.type, L.LandUseConversion), (RDFS.label, en("grove to soilless")), (L.convertsFrom, iri("land-use-profile", "grove")), (L.convertsTo, iri("land-use-profile", "soilless")), (RDFS.comment, en("assumptions")))
    for key, what, how, low, mean, high in (("rain", L.GroundwaterQuantity, ((L.throughMechanism, L.DiffuseRecharge), (L.roofWaterKept, Literal(False))), -20, -15, -10),
                                            ("well", L.GroundwaterQuantity, ((L.waterSource, L.GroundwaterSource), (L.roofWaterKept, Literal(False))), -90, -50, -5), ("canal", L.GroundwaterQuantity, ((L.waterSource, L.SurfaceWaterSource), (L.roofWaterKept, Literal(True))), 5, 6, 7),
                                            ("nitrate", L.GroundwaterQuality, ((L.throughMechanism, L.NitrateLeaching), (L.drainageReused, Literal(True))), -10, 30, 92), ("price", L.FarmLivelihood, (), 1, 2, 3)):
        put(iri("conversion-effect", key), (RDF.type, L.ConversionEffect), (L.effectOfConversion, c), (L.affects, what), *how, (L.effectLow, dbl(low)), (L.effectMean, dbl(mean)), (L.effectHigh, dbl(high)), (L.effectUnit, Literal("units")), (PROV.wasGeneratedBy, RUN))
    town = put(iri("commune", "a"), (RDF.type, L.AdministrativeArea), (RDFS.label, Literal("Alpha", lang="fr")))
    put(iri("commune", "b"), (RDF.type, L.AdministrativeArea), (RDFS.label, Literal("Beta", lang="fr")))
    for k, n, roof, on in (("a", 3, 900.0, 800.0), ("b", 0, 0.0, 0.0)):
        put(iri("greenhouse-cover", k), (RDF.type, L.GreenhouseCoverRecord), (SOSA.hasFeatureOfInterest, iri("commune", k)), (L.greenhouseCount, Literal(n, datatype=XSD.integer)), (L.greenhouseRoofM2, dbl(roof)), (L.roofOnOutcropM2, dbl(on)),
            (L.rechargeTakenLowM3Yr, dbl(on / 20)), (L.rechargeTakenM3Yr, dbl(on / 10)), (L.rechargeTakenHighM3Yr, dbl(on / 5)), (L.registeredOliveM2, dbl(50.0)), (L.inRelease, iri("release", "bdtopo-greenhouses")))
    for m, eff, lo, hi, share in ((L.LocalisedIrrigation, 0.9, 0.0, 0.1, 0.7), (L.GravityIrrigation, 0.6, 0.4, 0.53, 0.3)):
        put(m, (L.applicationEfficiency, dbl(eff)), (L.returnShareLow, dbl(lo)), (L.returnShareHigh, dbl(hi)))
        put(iri("irrigation-method-share", END(m)), (RDF.type, L.IrrigationMethodShare), (L.irrigationMethod, m), (L.farmGroup, Literal("all farms")), (L.methodShare, dbl(share)), (L.inRelease, iri("release", "census")))
    doc = put(iri("document", "plan"), (RDF.type, L.Document), (RDFS.label, Literal("Le plan", lang="fr")))
    quote = put(iri("passage", "p"), (RDF.type, L.DocumentPassage), (L.inDocument, doc), (L.pageLabel, Literal("150")), (L.quote, Literal("une première expérimentation", lang="fr")))
    for k, outcome in (("with", "levels rose"), ("without", None)):
        put(iri("recharge-test", k), (RDF.type, L.ManagedRechargeTest), (L.rechargeSite, town), (L.testPeriod, Literal(f"winter, {k}")), (L.rechargeWater, Literal("canal")), (L.reportedOutcome, None if outcome is None else Literal(outcome)),
            (L.unknownReason, Literal("no volume")), (PROV.wasDerivedFrom, quote))
    g.add((L.ArtificialRecharge, L.unknownReason, Literal("by trial")))
    return g


def test_fixture():
    rules, shapes, onto = only(rdflib.Graph().parse(RULES), WORDS), only(rdflib.Graph().parse(SHAPES), WORDS), ontology_network()
    facts = fixture()
    records = rule_records(rules, "test", facts)
    full = facts + records + run_rules(facts, rules, records)
    got = {END(p): (END(full.value(p, L.waterUseLevel)), full.value(p, L.hasHighIrrigationNeed).toPython(), None if full.value(p, L.usesNitrogenFertiliser) is None else full.value(p, L.usesNitrogenFertiliser).toPython())
           for p in full.subjects(RDF.type, L.LandUseProfile)}
    assert got == {"thrifty": ("HighWaterUse", True, None), "thirsty": ("HighWaterUse", True, None), "other": ("VeryHighWaterUse", True, None), "just-below": ("LowWaterUse", False, False), "at-the-least": ("HighWaterUse", True, None),
                   "grove": ("NoIrrigationWater", False, None), "in-soil": ("HighWaterUse", True, True), "soilless": ("VeryHighWaterUse", True, True)}, got
    ok, _, results = check(full, shapes, onto)
    assert ok, results
    print("  1. made-up case: every level, need and use as expected; no violation")

    def broken(words, change):
        g = copy.deepcopy(full)
        change(g)
        fine, _, found = check(g, shapes, onto)
        assert not fine and any(words in k for k in found), (words, fine, found)
    e, u = (lambda k: iri("conversion-effect", k)), (lambda k: iri("land-use-profile", k))
    built = iri("greenhouse", "1")
    controls = {
        "not the one its class states": lambda g: g.set((u("soilless"), L.waterUseLevel, L.HighWaterUse)),
        "rules not run": lambda g: g.remove((u("grove"), L.waterUseLevel, None)),
        "in order: lowest, mean, highest": lambda g: g.set((u("grove"), L.waterAppliedMeanM3HaYr, dbl(5))),
        "all three": lambda g: g.remove((e("nitrate"), None, None)),
        "inside its own range": lambda g: g.set((e("rain"), L.effectMean, dbl(99))),
        "goes through nitrate leaching": lambda g: g.set((e("nitrate"), L.throughMechanism, L.DiffuseRecharge)),
        "names its water source": lambda g: g.remove((e("well"), L.waterSource, None)),
        "says how it is cultivated": lambda g: g.add((built, RDF.type, L.SoillessGreenhouse)),
        "part of the roofs": lambda g: g.set((iri("greenhouse-cover", "a"), L.roofOnOutcropM2, dbl(901))),
        "add up": lambda g: g.set((iri("irrigation-method-share", "GravityIrrigation"), L.methodShare, dbl(0.5))),
        "cites the passage": lambda g: g.remove((iri("recharge-test", "with"), PROV.wasDerivedFrom, None)),
        "no influence on a head": lambda g: (g.add((iri("influence", "1"), RDF.type, L.Influence)), g.add((iri("influence", "1"), L.mechanism, L.ArtificialRecharge)))}
    for words, change in controls.items():
        broken(words, change)
    # the map can never be the source that makes a greenhouse intensive, even beside its class
    broken("cannot be the source", lambda g: (g.add((built, RDF.type, L.SoillessGreenhouse)), g.add((built, PROV.wasDerivedFrom, iri("release", "bdtopo-greenhouses")))))
    print(f"  2. {len(controls) + 1} negative controls are caught")
    return full


def test_reasoner():
    """What the class says is entailed: stating the opposite of any of the three properties is a contradiction (HermiT)."""
    from concurrent.futures import ThreadPoolExecutor
    from tests.test_ontology import robot
    onto, x, grove = URIRef("https://w3id.org/lulcw/test/greenhouse"), iri("greenhouse", "x"), iri("grove", "y")
    soilless, no, yes = (x, RDF.type, L.SoillessGreenhouse), Literal(False), Literal(True)
    cases = {"as the class says": [soilless, (x, L.hasHighIrrigationNeed, yes), (x, L.usesNitrogenFertiliser, yes), (x, L.waterUseLevel, L.VeryHighWaterUse), (grove, RDF.type, L.TraditionalOliveGrove), (grove, L.hasHighIrrigationNeed, no)],
             "no high need": [soilless, (x, L.hasHighIrrigationNeed, no)], "no fertiliser": [soilless, (x, L.usesNitrogenFertiliser, no)],
             "another level": [soilless, (x, L.waterUseLevel, L.HighWaterUse), (L.HighWaterUse, rdflib.OWL.differentFrom, L.VeryHighWaterUse)],
             "a thirsty grove": [(grove, RDF.type, L.TraditionalOliveGrove), (grove, L.hasHighIrrigationNeed, yes)], "both kinds": [soilless, (x, RDF.type, L.SoilGrownGreenhouse)]}

    def reason(triples):
        g = rdflib.Graph()
        for t in ((onto, RDF.type, rdflib.OWL.Ontology), (onto, rdflib.OWL.imports, URIRef("https://w3id.org/lulcw/meta")), *triples):
            g.add(t)
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / "in.ttl", Path(d) / "out.ttl"
            g.serialize(src, format="turtle")
            rc, log = robot("reason", "--input", src, "--reasoner", "HermiT", "--axiom-generators", "ClassAssertion", "--include-indirect", "true", "--output", out)
            return rc, log, rdflib.Graph().parse(out) if rc == 0 else None
    with ThreadPoolExecutor(3) as pool:
        got = dict(zip(cases, pool.map(reason, cases.values())))
    rc, log, g = got.pop("as the class says")
    assert rc == 0, log
    assert {L.IntensiveGreenhouse, L.Greenhouse} <= set(g.objects(x, RDF.type)) and L.Greenhouse not in set(g.objects(grove, RDF.type))
    for name, (rc, log, _) in got.items():
        assert rc != 0 and "inconsistent" in log.lower(), (name, log[-300:])
    print(f"  3. HermiT: a soilless greenhouse is an intensive one with its three properties; {len(got)} contradictions are inconsistent")


def test_queries_on_fixture(full):
    s = ox.Store()
    with tempfile.TemporaryDirectory() as d:
        write_turtle(full, Path(d) / "f.ttl")          # facts and rule outputs only, like the released store: no label of an ontology term
        s.bulk_load(path=str(Path(d) / "f.ttl"), format=ox.RdfFormat.TURTLE)
    rows = {(cq.local(r["affects"]), None if r["mechanism"] is None else cq.local(r["mechanism"]), None if r["waterSource"] is None else cq.local(r["waterSource"]), r["roofWaterKept"], r["drainageReused"]): r["direction"] for r in cq.ask(s, "cq19_conversion", conversion=iri("land-use-conversion", "x"))}
    assert rows == {("GroundwaterQuantity", "DiffuseRecharge", None, False, None): "less", ("GroundwaterQuantity", None, "GroundwaterSource", False, None): "less", ("GroundwaterQuantity", None, "SurfaceWaterSource", True, None): "more",
                    ("GroundwaterQuality", "NitrateLeaching", None, None, True): "depends", ("FarmLivelihood", None, None, None, None): "more"}, rows
    assert len(cq.ask(s, "cq19_conversion", affects=L.GroundwaterQuality)) == 1
    uses = {r["name"]: (cq.local(r["level"]), r["highNeed"], r["fertiliser"]) for r in cq.ask(s, "cq19_land_uses")}
    assert uses["soilless"] == ("VeryHighWaterUse", True, "yes") and uses["grove"] == ("NoIrrigationWater", False, "depends") and uses["just-below"] == ("LowWaterUse", False, "no")
    assert uses["thirsty"] == ("HighWaterUse", True, "not known") and len(uses) == 8
    assert [(r["name"], r["greenhouses"], r["takenM3Yr"]) for r in cq.ask(s, "cq19_greenhouses")] == [("Alpha", 3, 80.0)]
    assert [cq.one(s, "cq19_status", conversion=x)["status"] for x in (iri("land-use-conversion", "x"), iri("commune", "a"))] == ["partial", "not_applicable"]
    m = cq.ask(s, "cq20_methods")
    assert [(cq.local(r["method"]), r["share"], r["returnHigh"]) for r in m] == [("LocalisedIrrigation", 0.7, 0.1), ("GravityIrrigation", 0.3, 0.53)] and m[1]["countedTogether"] is None
    # the kinds the query carries are those of the ontology, for every method that has any
    onto = rdflib.Graph().parse("ontology/lulcw.ttl")
    english = lambda x: next(str(o) for o in onto.objects(x, RDFS.label) if o.language == "en")  # noqa: E731
    kinds = {}
    for k, m2 in onto.subject_objects(rdflib.SKOS.broader):
        if (m2, RDF.type, L.IrrigationMethod) in onto:
            kinds.setdefault(END(m2), set()).add(english(k))
    assert kinds == {"LocalisedIrrigation": set(m[0]["countedTogether"].split(", "))}, kinds
    t = cq.ask(s, "cq21_recharge_tests")
    assert [(r["place"], r["outcome"]) for r in t] == [("Alpha", "levels rose"), ("Alpha", None)] and t[0]["quote"] == "une première expérimentation"
    st = cq.one(s, "cq21_status")
    assert (st["status"], st["tests"], st["influences"], st["reason"]) == ("partial", 2, 0, "by trial")
    empty = cq.one(ox.Store(), "cq21_status")
    assert empty["status"] == "unknown" and empty["reason"] == "no test is documented"
    print("  4. the seven queries answer the made-up case, with their unknown and not-applicable answers")


def test_released_graph(s=None):
    from src.dataset import crop_change as CC
    from src.dataset import greenhouse as G
    from src.kg import greenhouses as K
    s = s or cq.kg_store()
    e, t, u, farms = (pd.read_parquet(f) for f in (G.OUT, G.OUT_MAP, G.OUT_PROFILES, G.OUT_FARMS))
    for kind in G.KINDS:
        rows = cq.ask(s, "cq19_conversion", conversion=iri("land-use-conversion", f"olive-grove-to-{K.KEY[kind]}"))
        want = [r for r in K.effect_rows(e, u, farms) if r[0] == kind]
        assert sorted((r["low"], r["mean"], r["high"]) for r in rows) == sorted(tuple(float(v) for v in r[4]) for r in want)
        # the totals of the four cases against the pandas summary, with its verdicts
        ours = {(cq.local(r["waterSource"]), r["roofWaterKept"]): (r["low"], r["mean"], r["high"], r["direction"]) for r in rows if r["mechanism"] is None and r["waterSource"] is not None}
        table = G.summary(e).query("kind == @kind")
        assert len(ours) == len(table) == 4
        for r in table.itertuples():
            got = ours["GroundwaterSource" if r.water == "well" else "SurfaceWaterSource", r.roof == "kept"]
            assert np.allclose(got[:3], (r.low, r.mean, r.high), rtol=1e-12) and got[3] == {"loss": "less", "gain": "more", "depends": "depends"}[r.direction]
        assert cq.one(s, "cq19_status", conversion=iri("land-use-conversion", f"olive-grove-to-{K.KEY[kind]}"))["status"] == "partial"
    level = {"none": "NoIrrigationWater", "low": "LowWaterUse", "high": "HighWaterUse", "very high": "VeryHighWaterUse"}
    got = {cq.local(r["landUse"]): (cq.local(r["level"]), r["highNeed"], r["fertiliser"], r["waterLowM3"], r["waterHighM3"]) for r in cq.ask(s, "cq19_land_uses")}
    name = {"olive grove": "TraditionalOliveGrove", "soil-grown": "SoilGrownGreenhouse", "soilless": "SoillessGreenhouse"}
    assert got == {name.get(r["land use"], r["land use"]): (level[r["water_level"]], bool(r["high_need"]), r["fertiliser"] or "not known", r["water_low"], r["water_high"]) for r in u.to_dict("records")}, got
    rows = {cq.local(r["commune"]): r for r in cq.ask(s, "cq19_greenhouses")}
    with_some = t[t["greenhouses"] > 0].set_index("insee")
    assert set(rows) == set(with_some.index)
    for insee, r in with_some.iterrows():
        assert (rows[insee]["greenhouses"], rows[insee]["roofM2"], rows[insee]["takenM3Yr"], rows[insee]["oliveM2"]) == (r["greenhouses"], r["roof_m2"], r["lost_m3_100"], r["olive_m2"]), insee
    methods = cq.ask(s, "cq20_methods")
    shares = pd.read_csv(CC.METHODS_CSV).set_index("crops")
    assert {(r["farmGroup"], cq.local(r["method"])): r["share"] for r in methods} == {(K.FARMS[c], m): shares.loc[c, k] for c in shares.index for k, m in (("micro", "LocalisedIrrigation"), ("sprinkler", "SprinklerIrrigation"), ("gravity", "GravityIrrigation"))}
    tests = cq.ask(s, "cq21_recharge_tests")
    assert {r["place"] for r in tests} == {"Ille-sur-Têt", "Bouleternère"} and {r["outcome"] is None for r in tests if r["place"] == "Bouleternère"} == {True}
    st = cq.one(s, "cq21_status")
    assert (st["status"], st["tests"], st["influences"]) == ("partial", 2, 0)
    print(f"  5. released graph = pandas: {len(rows)} communes with greenhouses, {len(got)} land uses, two conversions, {len(methods)} method shares, 2 recharge tests")


if __name__ == "__main__":
    f = test_fixture()
    test_queries_on_fixture(f)
    test_reasoner()
    if "fixture" not in sys.argv[1:]:
        test_released_graph()
    print("test_greenhouse_kg: all checks passed")
