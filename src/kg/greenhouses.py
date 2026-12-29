"""The olive grove that becomes a greenhouse, irrigation methods, artificial recharge (plan v3 §9 item 23; CQ19 to CQ21), added to the graph by
src.kg.build_kg after the rivers (documents) and the zones (communes).

  passages       every published figure with its document, page and quote (configs/greenhouse_figures.csv)
  profiles       water, nitrogen given and nitrogen leached of one hectare: grove, two greenhouses, the crops usually irrigated
  conversions    grove to each greenhouse, with the parts of the water balance, the totals of the four cases, the nitrate and the farm facts
  communes       greenhouses mapped by the IGN, roof area, rain recharge they take, registered olive land
  irrigation     efficiency and return of each method, shares of the irrigated land in the census
  recharge       the two documented tests, with what their source does not say

Facts only. The level of water use, the need of irrigation and the use of fertiliser of each profile are derived by the rule of order 84.
Descriptive: no model reads any of it, and no influence uses the two mechanisms.
"""
import hashlib
import json

import pandas as pd
from rdflib import Literal
from rdflib.namespace import RDF, RDFS, XSD

from src.config import ROOT
from src.dataset import crop_change as CC
from src.dataset import greenhouse as G
from src.ingest import greenhouses as GH

KEY = {"olive grove": "olive-grove", "soil-grown": "soil-grown-greenhouse", "soilless": "soilless-greenhouse"}
LABEL = {"olive grove": ("traditional olive grove", "oliveraie traditionnelle"), "soil-grown": ("intensive greenhouse, crops in the soil", "serre intensive, cultures en pleine terre"),
         "soilless": ("intensive greenhouse, soilless crops", "serre intensive, cultures hors-sol")}
EVIDENCE = {"olive grove": ("olive_dose_base", "olive_dose_per_tonne", "olive_yield"),
            "soil-grown": ("crop_et", "soil_drainage", "soil_drainage_tomato", "soil_nitrogen_leached", "lettuce_shelter_dose_max", "tomato_shelter_dose_max"),
            "soilless": ("soilless_tomato_applied", "soilless_tomato_drained", "soilless_pepper_applied", "soilless_pepper_drained", "soilless_heated_applied", "soilless_nitrogen_tomato", "soilless_nitrogen_pepper",
                         "soilless_nitrogen_year_low", "drainage_reused", "soilless_nitrogen_applied_tomato", "soilless_nitrogen_applied_pepper", "tomato_shelter_dose_max")}
ASSUMPTIONS = ("One hectare of roof on a former rain-fed olive grove, in an average year of 2005 to 2024. The ranges cover three soils, two evaporation formulas, two water needs of the greenhouse and drainage that is collected or "
               "leaks to the ground. Roof water is led away or all kept. Water and nitrogen of the greenhouse were measured at Almería (Spain) or are trade figures. Energy, plastics, pesticides, markets and water rights are not "
               "counted. Description, not advice.")
WATER_UNIT, NITROGEN_UNIT = "m³ per hectare and year", "kg of nitrogen per hectare and year"
FARMS = {"fruit": "farms specialised in fruit", "vegetables": "farms specialised in vegetables", "other": "all farms"}
SITES = {"boules-winter-2016-2017": ("66088", "winter 2016-2017", "Water of the Perpignan canal released into the Boulès, a stream whose bed lets water through", "recharge_test_boules",
                                     "Levels rose and the quality of the water did not degrade; the source gives no figure."),
         "bouleternere-2018": ("66023", "end of 2018", "Canal water released further upstream, at Bouleternère", "recharge_test_bouleternere", None)}
NO_VOLUME = "No volume was published: the management plan of 2019 says that no quantification is possible."
NO_RESULT = "The water plan of February 2020 gives no result for this test."
NO_ROUTINE = ("In this plain artificial recharge is practised now and then and by trial, without any measure of its effect (water plan of 2020, p. 150). Its absence can be named as a gap, never as a measured cause of a low level.")


def file_hashes():
    files = (G.OUT, G.OUT_MAP, G.OUT_PROFILES, G.OUT_FARMS, G.FIGURES_CSV, CC.METHODS_CSV, GH.snapshot() / "greenhouses.parquet")
    return {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


def effect_rows(e, profiles, farms):
    """The effects of the two conversions as plain rows (key, what, how, values), also read by the test."""
    from src.kg.build_kg import L
    n = G.nitrogen()
    u = profiles.set_index("land use")
    rows = []
    for kind in G.KINDS:
        x = e[e["kind"] == kind]
        span = lambda v: (v.min(), v.mean(), v.max())  # noqa: E731
        for roof in ("lost", "kept"):
            rows.append((kind, f"rain-roof-{roof}", L.GroundwaterQuantity, {"through": L.DiffuseRecharge, "roof": roof == "kept"}, span(x.loc[x["roof"] == roof, "rain"]), WATER_UNIT))
        rows.append((kind, "pumping", L.GroundwaterQuantity, {"through": L.PumpingDrawdown, "water": L.GroundwaterSource}, span(x.loc[x["water"] == "well", "pumping"]), WATER_UNIT))
        rows.append((kind, "drainage", L.GroundwaterQuantity, {"through": L.CanalReturnFlow}, span(x["drainage"]), WATER_UNIT))
        for (water, roof), g in x.groupby(["water", "roof"]):
            rows.append((kind, f"total-{water}-roof-{roof}", L.GroundwaterQuantity, {"water": L.GroundwaterSource if water == "well" else L.SurfaceWaterSource, "roof": roof == "kept"}, span(g["total"]), WATER_UNIT))
        grove = u.loc["olive grove", ["leached_low", "leached_high"]]
        for case, row, reused in ((("", "soil-grown", None),) if kind == "soil-grown" else (("-free-drainage", "soilless, free drainage", False), ("-reused", "soilless, 85 % reused", True))):
            low, high = n.loc[row, "low"] - grove["leached_high"], n.loc[row, "high"] - grove["leached_low"]
            rows.append((kind, f"nitrate{case}", L.GroundwaterQuality, {"through": L.NitrateLeaching, "reused": reused}, (low, (low + high) / 2, high), NITROGEN_UNIT))
        for f in farms.itertuples():
            rows.append((kind, f.fact, L.FarmLivelihood, {}, (f.low, f.mean, f.high), f.unit))
    return rows


def add(kg, rel, versions):
    """Add the facts; returns counts for build_kg's summary."""
    from src.kg.build_kg import L, PROV, SOSA, dbl, file_date, iri
    figures = pd.read_csv(G.FIGURES_CSV, dtype={"page": str})
    e, communes, profiles, farms = (pd.read_parquet(f) for f in (G.OUT, G.OUT_MAP, G.OUT_PROFILES, G.OUT_FARMS))
    documents = json.loads((ROOT / "data" / "raw" / "documents" / "documents.json").read_text())

    r = kg.node(iri("release", "bdtopo-greenhouses"), L.DataRelease, "IGN BD TOPO V3, buildings of nature Serre (greenhouse)", "en")
    kg.add(r, L.retrievalDate, Literal(GH.snapshot().name, datatype=XSD.date))
    kg.add(r, RDFS.comment, Literal("Source: https://data.geopf.fr/wfs/ows, layer BDTOPO_V3:batiment. It does not say whether a greenhouse is cultivated, heated, soilless or covered with solar panels.", lang="en"))
    rel["bdtopo-greenhouses"] = r
    run = kg.node(iri("execution", "greenhouse"), L.RuleExecution, "one hectare of olive grove turned into a greenhouse (src/dataset/greenhouse.py)", "en")
    kg.add(run, L.codeVersion, Literal(versions["kg"]))
    kg.add(run, RDFS.comment, Literal(f"Weekly soil-water balance of plan v3 §9 item 20 with published figures of water and nitrogen; tables of {file_date(G.OUT)}.", lang="en"))
    for key in ("bdlisa-v3-occ", "sim2-grid", "crop-classes", f"rpg-{G.OLIVE_YEAR}", "bdtopo-greenhouses"):
        kg.add(run, PROV.used, rel[key])

    passage = {}
    for f in figures.itertuples():
        doc = iri("document", f.document)
        assert (doc, RDF.type, L.Document) in kg.g, f"{f.key}: no document {f.document} in the graph"
        n = passage[f.key] = kg.node(iri("passage", "greenhouse", f.key.replace("_", "-")), L.DocumentPassage)
        kg.add(n, L.inDocument, doc)
        kg.add(n, L.pageLabel, Literal(f"file p. {f.page}"))
        kg.add(n, L.quote, Literal(f.quote, lang=documents[f.document].get("lang", "fr")))

    classes = {"olive grove": L.TraditionalOliveGrove, "soil-grown": L.SoilGrownGreenhouse, "soilless": L.SoillessGreenhouse}
    node = {}
    for p in profiles.to_dict("records"):
        use = p["land use"]
        key = f"crop-{use}" if p["crop"] else KEY[use]
        n = node[use] = kg.node(iri("land-use-profile", key), L.LandUseProfile, f"{use.replace('_', ' ')}, irrigated" if p["crop"] else LABEL[use][0], "en")
        if not p["crop"]:
            kg.add(n, RDFS.label, Literal(LABEL[use][1], lang="fr"))
        kg.add(n, L.profileOf, iri("crop-class", use) if p["crop"] else classes[use])
        for prop, col in ((L.waterAppliedLowM3HaYr, "water_low"), (L.waterAppliedMeanM3HaYr, "water_mean"), (L.waterAppliedHighM3HaYr, "water_high"), (L.nitrogenGivenLowKgHaYr, "given_low"), (L.nitrogenGivenHighKgHaYr, "given_high"),
                          (L.nitrogenLeachedLowKgHaYr, "leached_low"), (L.nitrogenLeachedHighKgHaYr, "leached_high")):
            if pd.notna(p[col]):
                kg.add(n, prop, dbl(p[col]))
        for k in () if p["crop"] else EVIDENCE[use]:
            kg.add(n, PROV.wasDerivedFrom, passage[k])
        kg.add(n, PROV.wasGeneratedBy, run)

    conversion = {}
    for kind in G.KINDS:
        c = conversion[kind] = kg.node(iri("land-use-conversion", f"olive-grove-to-{KEY[kind]}"), L.LandUseConversion, f"one hectare of traditional olive grove to {LABEL[kind][0]}", "en")
        kg.add(c, RDFS.label, Literal(f"un hectare d'oliveraie traditionnelle en {LABEL[kind][1]}", lang="fr"))
        kg.add(c, L.convertsFrom, node["olive grove"])
        kg.add(c, L.convertsTo, node[kind])
        kg.add(c, RDFS.comment, Literal(ASSUMPTIONS, lang="en"))
    rows = effect_rows(e, profiles, farms)
    behind = farms.set_index("fact")["figures"].to_dict()
    for kind, key, what, how, (low, mean, high), unit in rows:
        n = kg.node(iri("conversion-effect", KEY[kind], key), L.ConversionEffect)
        kg.add(n, L.effectOfConversion, conversion[kind])
        kg.add(n, L.affects, what)
        kg.add(n, L.throughMechanism, how.get("through"))
        kg.add(n, L.waterSource, how.get("water"))
        for prop, k in ((L.roofWaterKept, "roof"), (L.drainageReused, "reused")):
            if how.get(k) is not None:
                kg.add(n, prop, Literal(bool(how[k])))
        for prop, v in ((L.effectLow, low), (L.effectMean, mean), (L.effectHigh, high)):
            kg.add(n, prop, dbl(v))
        kg.add(n, L.effectUnit, Literal(unit))
        for k in behind.get(key, "").split():
            kg.add(n, PROV.wasDerivedFrom, passage[k])
        if key == "restricted-days":
            kg.add(n, PROV.wasDerivedFrom, rel["vigieau-communes"])
        kg.add(n, PROV.wasGeneratedBy, run)
    kg.add(L.NitrateLeaching, PROV.wasDerivedFrom, passage["pia_shallow_aquifer"])
    kg.add(L.NitrateLeaching, PROV.wasDerivedFrom, passage["pia_discharge_nitrate"])
    kg.add(L.NitrateLeaching, PROV.wasDerivedFrom, passage["nitrate_under_greenhouses"])

    for c in communes.itertuples():
        town = iri("commune", c.insee)
        assert (town, RDF.type, L.AdministrativeArea) in kg.g, f"commune {c.insee} is not in the graph"
        n = kg.node(iri("greenhouse-cover", c.insee), L.GreenhouseCoverRecord)
        kg.add(n, SOSA.hasFeatureOfInterest, town)
        kg.add(n, L.greenhouseCount, Literal(int(c.greenhouses), datatype=XSD.integer))
        for prop, v in ((L.greenhouseRoofM2, c.roof_m2), (L.roofOnOutcropM2, c.roof_on_outcrop_m2), (L.rechargeTakenLowM3Yr, c.lost_m3_150), (L.rechargeTakenM3Yr, c.lost_m3_100), (L.rechargeTakenHighM3Yr, c.lost_m3_50),
                        (L.registeredOliveM2, c.olive_m2)):
            kg.add(n, prop, dbl(v))
        kg.add(n, L.inRelease, rel["bdtopo-greenhouses"])
        kg.add(n, L.inRelease, rel[f"rpg-{G.OLIVE_YEAR}"])
        kg.add(n, PROV.wasGeneratedBy, run)

    method = {"micro": L.LocalisedIrrigation, "sprinkler": L.SprinklerIrrigation, "gravity": L.GravityIrrigation}
    for k, m in method.items():
        eff = CC.METHODS[k]
        kg.add(m, L.applicationEfficiency, dbl(eff))
        kg.add(m, L.returnShareLow, dbl(1 - eff if k == "gravity" else 0.0, 4))
        kg.add(m, L.returnShareHigh, dbl(CC.GRAVITY_RETURN_HIGH if k == "gravity" else 1 - eff, 4))
        kg.add(m, RDFS.comment, Literal("Efficiency: FAO Irrigation Water Management, Training Manual 4, table 8. Highest return of gravity irrigation: measured in the Crau, doi:10.1016/j.apgeochem.2017.10.001; of the others: all that the crop does not use.",
                                        lang="en"))
    kg.add(L.LocalisedIrrigation, PROV.wasDerivedFrom, passage["no_return_with_drip"])
    census = kg.node(iri("release", "draaf-irrigation-methods-2020"), L.DataRelease, "DRAAF Occitanie, irrigation methods by group of farms, census 2020", "en")
    kg.add(census, L.retrievalDate, Literal(documents["draaf-occitanie-profil-irrigation-66-2024"]["retrieved"], datatype=XSD.date))
    kg.add(census, RDFS.comment, Literal(f"Source: {documents['draaf-occitanie-profil-irrigation-66-2024']['url']}, p. 3", lang="en"))
    shares = pd.read_csv(CC.METHODS_CSV)
    for s in shares.to_dict("records"):
        for k, m in method.items():
            n = kg.node(iri("irrigation-method-share", s["crops"], k), L.IrrigationMethodShare)
            kg.add(n, L.irrigationMethod, m)
            kg.add(n, L.farmGroup, Literal(FARMS[s["crops"]]))
            kg.add(n, L.methodShare, dbl(s[k]))
            kg.add(n, L.inRelease, census)

    for key, (insee, when, water, figure, outcome) in SITES.items():
        n = kg.node(iri("recharge-test", key), L.ManagedRechargeTest, f"artificial recharge test, {when}", "en")
        kg.add(n, L.rechargeSite, iri("commune", insee))
        kg.add(n, L.testPeriod, Literal(when))
        kg.add(n, L.rechargeWater, Literal(water))
        kg.add(n, L.reportedOutcome, None if outcome is None else Literal(outcome))
        kg.add(n, L.unknownReason, Literal(NO_VOLUME if outcome else NO_RESULT + " " + NO_VOLUME))
        for k in (figure, "recharge_volumes_unknown"):
            kg.add(n, PROV.wasDerivedFrom, passage[k])
    kg.add(L.ArtificialRecharge, L.unknownReason, Literal(NO_ROUTINE))
    kg.add(L.ArtificialRecharge, PROV.wasDerivedFrom, passage["recharge_practice"])
    return {"land_use_profiles": len(profiles), "conversion_effects": len(rows), "greenhouse_cover_records": len(communes), "greenhouses": int(communes["greenhouses"].sum()), "irrigation_method_shares": 3 * len(shares),
            "recharge_tests": len(SITES), "passages": len(passage), "tables_sha256": file_hashes()}
