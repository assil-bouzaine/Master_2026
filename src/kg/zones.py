"""Functional zones, farms and regional crop results (plan v3 §9 items 19 to 21; CQ16 to CQ18), added to the graph by src.kg.build_kg.

  map squares        the 1 km squares of the plain with the recharge by rain of their outcrop (src/dataset/functional_zones.py)
  communes           those of the zones and of the six management units; for each, the same balance over all its outcrops, the declared
                     groundwater of an average year per use, and its record in the farm census of 2020
  crop results       what the change of plan item 20 would leave in the two groundwater bodies, per commune (src/dataset/crop_change.py)
  drainage           no map of drained fields was found: the reason is written on the concept, and the class stays empty

Facts only. The zones, their confidence and the farm signs are derived by the rules of orders 80 to 83 (ontology/rules/lulcw-rules.ttl), from
these numbers and nothing else; tests/test_zones_kg.py compares them with the pandas rules. Descriptive: no model reads any of it.
"""
import hashlib

import geopandas as gpd
import pandas as pd
import shapely
from rdflib import Literal
from rdflib.namespace import RDF, RDFS, XSD

from src.config import INTERIM, ROOT

SQUARES, COMMUNES = INTERIM / "functional_zones_squares.parquet", INTERIM / "functional_zones_communes.parquet"
CENSUS, CROPS = INTERIM / "ra2020_communes_66.parquet", INTERIM / "crop_change_communes.parquet"
UNITS = ROOT / "configs" / "management_units_communes.csv"
BALANCE_YEARS, PUMP_YEARS = (2005, 2024), (2020, 2024)
SHARE = 0.10
BODY = {"Pliocene": "DG243", "Quaternary": "DG351"}
NO_DRAINAGE_MAP = "No public map of drained fields was found for the département (short search of 2026-12-29): which places are drained is unknown."
SCENARIO = ("In every commune, one tenth of the irrigated land goes from its present crops to vines without irrigation. The result adds less farm pumping, less irrigation water "
            "leaking down and a different share of the rain; its range covers official and registered farm volumes, three soils, two evaporation formulas, two leak assumptions and two "
            "measures of the irrigated land. Canal leaks, exchanges between aquifers, income and water rights are not counted. Description, not advice.")


def file_hashes():
    return {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in (SQUARES, COMMUNES, CENSUS, CROPS, UNITS)}


def tables():
    """(squares, communes with a balance, farm census per commune, crop results, commune names), as the facts are written from them."""
    sq, co = gpd.read_parquet(SQUARES), gpd.read_parquet(COMMUNES)
    crops, units = pd.read_parquet(CROPS), pd.read_csv(UNITS, dtype={"insee": str}).drop_duplicates("insee")
    names = pd.concat([units.set_index("insee")["name"], co.set_index("insee")["name"]])
    names = names[~names.index.duplicated()].sort_index()
    ra = pd.read_parquet(CENSUS)
    farms = ra.pivot(index="insee", columns="indicator", values="value").reindex(names.index)[["farms", "standard_output_per_farm_keur", "irrigated_share_pct", "managers_55_or_older_pct"]]
    return sq, co, farms.dropna(subset=["farms"]), crops, names


def add(kg, rel, versions):
    """Add the facts; returns counts for build_kg's summary."""
    from src.kg.build_kg import BNPE_SNAPSHOT, EPSG2154, GEO, GROUP_LABELS, L, PROV, SOSA, USE_OF_NAME, dbl, file_date, iri
    sq, co, farms, crops, names = tables()
    day = lambda y, end=False: Literal(f"{y}-12-31" if end else f"{y}-01-01", datatype=XSD.date)  # noqa: E731

    def release(key, label, comment, retrieved):
        r = kg.node(iri("release", key), L.DataRelease, label, "en")
        kg.add(r, L.retrievalDate, Literal(retrieved, datatype=XSD.date))
        kg.add(r, RDFS.comment, Literal(comment, lang="en"))
        rel[key] = r
        return r

    towns = release("admin-express-2020", "IGN ADMIN EXPRESS COG 2020, communes of the département 66", "Source: https://data.geopf.fr/wfs/ows, layer ADMINEXPRESS-COG.2020:commune", "2026-12-29")
    census = release("ra2020-communes", "Agreste, agricultural census 2020 by commune (Géoclip)", "Source: https://stats.agriculture.gouv.fr/cartostat/; a figure under statistical secrecy is absent", "2026-12-29")
    run = kg.node(iri("execution", "functional-zones"), L.RuleExecution, "recharge by rain and declared pumping per place (src/dataset/functional_zones.py)", "en")
    kg.add(run, L.codeVersion, Literal(versions["kg"]))
    kg.add(run, RDFS.comment, Literal("Weekly soil-water balance per square and commune, land cover of plan v3 §9 item 18, SAFRAN weather, mean of the years stated on each balance; tables of "
                                      + file_date(SQUARES) + ".", lang="en"))
    for k in ("bdlisa-v3-occ", "sim2-grid", "crop-classes", "admin-express-2020"):
        kg.add(run, PROV.used, rel[k])

    groups = {name: iri("unit-group", name.lower().replace(" ", "-").replace("è", "e")) for name in GROUP_LABELS}

    def balance(node, place, area, values, group=None, sim2=None):
        kg.node(node, L.RainRechargeBalance)
        kg.add(node, SOSA.hasFeatureOfInterest, place)
        kg.add(node, L.balanceOf, group)
        kg.add(node, L.balanceAreaM2, dbl(area))
        for mm, v in values.items():
            kg.add(node, L[f"rechargeSoil{mm}MmYr"], dbl(v))
        if sim2 is not None:
            kg.add(node, L.rechargeSim2MmYr, dbl(sim2))
        kg.add(node, L.periodStart, day(BALANCE_YEARS[0]))
        kg.add(node, L.periodEnd, day(BALANCE_YEARS[1], True))
        kg.add(node, PROV.wasGeneratedBy, run)

    for r in sq.itertuples():
        place = kg.node(iri("map-square", r.square), L.MapSquare, f"1 km square {r.square.replace('_', ' ')} (Lambert-93 km)", "en")
        geom = kg.node(iri("geometry", "map-square", r.square), GEO.Geometry)
        kg.add(geom, GEO.asWKT, Literal(EPSG2154 + shapely.to_wkt(r.geometry, rounding_precision=0), datatype=GEO.wktLiteral))
        kg.add(place, GEO.hasGeometry, geom)
        balance(iri("rain-recharge", "square", r.square), place, r.outcrop_m2, {50: r.recharge_50, 100: r.recharge_100, 150: r.recharge_150}, groups[r.aquifer])

    town = {}
    for insee, name in names.items():
        town[insee] = iri("commune", insee)
        if (town[insee], RDF.type, L.AdministrativeArea) not in kg.g:
            kg.node(town[insee], L.AdministrativeArea, name, "fr")
            kg.add(town[insee], L.inseeCommuneCode, Literal(insee))
            kg.add(town[insee], L.inRelease, towns)
    means = 0
    for r in co.itertuples():
        mm = lambda m3: m3 / r.outcrop_m2 * 1000  # noqa: E731,B023
        balance(iri("rain-recharge", "commune", r.insee), town[r.insee], r.outcrop_m2, {50: mm(r.recharge_m3_50), 100: mm(r.recharge_m3_100), 150: mm(r.recharge_m3_150)}, sim2=mm(r.recharge_m3_sim2))
        for use, col in (("drinking water", "pumped_drinking_water"), ("irrigation", "pumped_irrigation"), ("industry", "pumped_industry"), ("canals", "pumped_canals")):
            v = getattr(r, col)
            if v > 0:
                m = kg.node(iri("area-abstraction", r.insee, use.replace(" ", "-")), L.AreaAbstractionMean)
                kg.add(m, SOSA.hasFeatureOfInterest, town[r.insee])
                kg.add(m, L.waterUse, USE_OF_NAME[use])
                kg.add(m, L.meanAnnualVolumeM3, dbl(v))
                kg.add(m, L.periodStart, day(PUMP_YEARS[0]))
                kg.add(m, L.periodEnd, day(PUMP_YEARS[1], True))
                kg.add(m, PROV.wasDerivedFrom, rel[f"bnpe-{BNPE_SNAPSHOT}"])
                kg.add(m, PROV.wasGeneratedBy, run)
                means += 1
    for insee, r in farms.iterrows():
        n = kg.node(iri("farm-census", "2020", insee), L.FarmCensusRecord)
        kg.add(n, SOSA.hasFeatureOfInterest, town[insee])
        kg.add(n, L.farmCount, Literal(int(r["farms"]), datatype=XSD.integer))
        for prop, col, scale in ((L.outputPerFarmEur, "standard_output_per_farm_keur", 1000.0), (L.irrigatedLandShare, "irrigated_share_pct", 0.01), (L.olderManagersShare, "managers_55_or_older_pct", 0.01)):
            if pd.notna(r[col]):
                kg.add(n, prop, dbl(r[col] * scale, 6))
        kg.add(n, L.inRelease, census)

    s = kg.node(iri("regional-crop-scenario", "one-tenth-to-rainfed-vines"), L.RegionalCropScenario, "one tenth of the irrigated land to vines without irrigation", "en")
    kg.add(s, RDFS.label, Literal("un dixième des terres irriguées en vigne non irriguée", lang="fr"))
    kg.add(s, L.alternativeCropClass, iri("crop-class", "vine"))
    kg.add(s, L.changedLandShare, dbl(SHARE))
    kg.add(s, RDFS.comment, Literal(SCENARIO, lang="en"))
    for r in crops.itertuples():
        n = kg.node(iri("regional-crop-result", r.aquifer.lower(), r.insee), L.RegionalCropResult)
        kg.add(n, L.regionalScenario, s)
        kg.add(n, L.resultArea, town[r.insee])
        kg.add(n, L.resultAquifer, iri("groundwater-body", BODY[r.aquifer]))
        for prop, v in ((L.waterGainLowM3Yr, r.low), (L.waterGainM3Yr, r.mean), (L.waterGainHighM3Yr, r.high)):
            kg.add(n, prop, dbl(v))
        kg.add(n, L.rank, Literal(int(r.rank), datatype=XSD.integer))
        kg.add(n, L.robustFirstChoice, Literal(bool(r.robust)))
        kg.add(n, PROV.wasDerivedFrom, s)
    kg.add(L.AgriculturalDrainage, L.unknownReason, Literal(NO_DRAINAGE_MAP))
    return {"map_squares": len(sq), "communes": len(names), "communes_with_balance": len(co), "area_abstraction_means": means, "farm_census_records": len(farms),
            "regional_crop_results": len(crops), "tables_sha256": file_hashes()}
