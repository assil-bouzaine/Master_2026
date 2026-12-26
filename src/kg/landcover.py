"""Land cover of the mapped outcrops (plan v3 §9 item 18), added to the graph by src.kg.build_kg.

  cover classes   the CORINE Land Cover classes found on the outcrops, each with its four seasonal evaporation coefficients
                  (Nistor 2018, Table 1) and its sealed share (configs/lu_clc_factors.csv), matched to the Eionet concept. The
                  crop classes and their FAO-56 calendars are already in the graph (src/kg/landuse.py)
  intersections   for every reference extent of CQ4 (the forcing extent and each well's outcrop search zone) and every elementary
                  polygon: the area of the polygon inside the extent and the weather cells that lies under each cover, in m²: the
                  registered crop parcels of 2019, and CORINE 2018 wherever no crop parcel is registered (src/dataset/land_cover.py)

The rule of order 68 (ontology/rules/lulcw-rules.ttl) sums them to the share of each cover on each outcrop coverage and to its
sealed share. src.kg.export reads those for the coverages behind each well's recharge influences.
"""
import numpy as np
import shapely
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF, RDFS, SKOS, XSD

from src.config import RAW, ROOT
from src.dataset import land_cover as LC
from src.kg.forcing import zone
from src.kg.landuse import CLC, CLC_FILE

NISTOR = ("Nistor 2018, Geographia Technica 13(2), Table 1: seasonal land cover evapotranspiration coefficients",
          "https://doi.org/10.21163/GT_2018.132.08")
SEASONS = {"evaporationCoefficientMarMay": "kc_ini", "evaporationCoefficientJunAug": "kc_mid",
           "evaporationCoefficientSepOct": "kc_end", "evaporationCoefficientNovFeb": "kc_cold"}


def cover_iri(cover):
    """Node of a cover name of src.dataset.land_cover (``crop:<class>`` or ``clc:<code>``)."""
    from src.kg.build_kg import iri
    kind, name = cover.split(":", 1)
    return iri("crop-class", name) if kind == "crop" else iri("land-cover-class", f"clc-{name}")


def geometries(keep, cells, zones):
    """(extent key, polygon code, geometry) of every elementary polygon inside each reference extent and the weather cells."""
    union = cells.union_all()
    shapely.prepare(union)
    out = []
    for ekey, ext in [("forcing-cells", union), *((k, shapely.intersection(z, union)) for k, z in zones.items())]:
        inside = keep[keep.intersects(ext)]
        part = shapely.intersection(inside.geometry.to_numpy(), ext)
        out += [(ekey, cp, g) for cp, g, a in zip(inside["codepoly"], part, shapely.area(part)) if a >= LC.MIN_AREA_M2]
    return out


def add(kg, rel, wells, w_pts, keep, cells, versions):
    """Add the land-cover facts; returns counts for build_kg's summary."""
    from src.kg.build_kg import L, PROV, dbl, file_date, iri

    keys = [w["bss_id"] if isinstance(w["bss_id"], str) and w["bss_id"] else w["code_bss"] for _, w in wells.iterrows()]
    geo = geometries(keep, cells, {f"zone-{k}": zone(p) for k, p in zip(keys, w_pts)})
    areas = LC.cover_areas([g for _, _, g in geo])
    total = areas.groupby("geom")["m2"].sum().reindex(range(len(geo)), fill_value=0.0).to_numpy()
    want = shapely.area([g for _, _, g in geo])
    miss = np.abs(total - want) > 1e-4 * want + 10 * LC.MIN_AREA_M2
    assert not miss.any(), f"{miss.sum()} polygon parts are not fully mapped, e.g. {[geo[i][:2] for i in np.where(miss)[0][:3]]}"

    def source(key, label, comment, retrieved=None, released=None):
        r = kg.node(iri("release", key), L.DataRelease, label, "en")
        if retrieved:
            kg.add(r, L.retrievalDate, Literal(retrieved, datatype=XSD.date))
        if released:
            kg.add(r, L.releaseDate, Literal(released, datatype=XSD.date))
        kg.add(r, RDFS.comment, Literal(comment, lang="en"))
        rel[key] = r
        return r

    source(f"corine-{LC.CLC_EDITION}", f"CORINE Land Cover {LC.CLC_EDITION}, metropolitan France (SDES, IGN; Copernicus, EEA)",
           f"Source: https://data.geopf.fr/wfs/ows; polygons over the weather cells, stored in {LC.CLC_FILE.relative_to(ROOT)}",
           retrieved=file_date(LC.CLC_FILE))
    source("nistor-2018", NISTOR[0], f"Source: {NISTOR[1]} (read 2026-12-24)")
    source("clc-factors", "evaporation coefficients and sealed share per CORINE class (configs/lu_clc_factors.csv)",
           f"Stored in {LC.CLC_FACTORS.relative_to(ROOT)}. A missing cold-season coefficient takes the March to May value. Sealed "
           "shares of classes 111 and 112 are the middles of the ranges in CORINE's definitions, those of 121 to 124 assumptions.",
           released=file_date(LC.CLC_FACTORS))
    kg.add(rel["clc-factors"], PROV.wasDerivedFrom, rel["nistor-2018"])
    exe = kg.node(iri("execution", "land-cover-intersection"), L.RuleExecution,
                  "land cover of the mapped outcrops (src/kg/landcover.py)", "en")
    kg.add(exe, L.codeVersion, Literal(versions["kg"]))
    kg.add(exe, RDFS.comment, Literal(
        f"Elementary polygons cut by the reference extent and the weather cells, then by the registered crop parcels of "
        f"{LC.RPG_EDITION} and, where none is registered, by CORINE {LC.CLC_EDITION} (GeoPandas/Shapely, Lambert-93); one fixed "
        "map for every year (src/dataset/land_cover.py).", lang="en"))
    for k in (f"rpg-{LC.RPG_EDITION}", f"corine-{LC.CLC_EDITION}", "crop-classes", "bdlisa-v3-occ", "sim2-grid"):
        kg.add(exe, PROV.used, rel[k])

    concepts = set(Graph().parse(CLC_FILE).subjects(RDF.type, SKOS.Concept))
    factors = LC.clc_factors()
    scheme = kg.node(iri("land-cover-class-scheme", "clc"), SKOS.ConceptScheme,
                     "CORINE classes with their evaporation coefficients and sealed share", "en")
    kg.add(scheme, RDFS.label, Literal("classes CORINE avec leurs coefficients d'évaporation et leur part imperméable", lang="fr"))
    used = sorted(c.split(":")[1] for c in areas["cover"].unique() if c.startswith("clc:"))
    for code in used:
        f, target = factors.loc[code], URIRef(CLC + code)
        assert target in concepts, f"{target} is not a skos:Concept in {CLC_FILE.relative_to(RAW)}"
        c = kg.node(cover_iri(f"clc:{code}"), L.LandCoverClass)
        kg.add(c, SKOS.inScheme, scheme)
        kg.add(c, SKOS.notation, Literal(code))
        kg.add(c, SKOS.prefLabel, Literal(f["label"], lang="en"))
        kg.add(c, SKOS.closeMatch, target)
        for prop, col in SEASONS.items():
            kg.add(c, getattr(L, prop), dbl(float(f[col])))
        kg.add(c, L.sealedShare, dbl(float(f["sealed_share"])))
        if isinstance(f["sealed_basis"], str):
            kg.add(c, RDFS.comment, Literal(f"Sealed share, {f['sealed_basis']}", lang="en"))
        kg.add(c, PROV.wasDerivedFrom, rel["clc-factors"])

    for r in areas.itertuples(index=False):
        ekey, cp, _ = geo[r.geom]
        x = kg.node(iri("land-cover", ekey, cp, r.cover.replace(":", "-")), L.LandCoverIntersection)
        kg.add(x, L.withinExtent, iri("extent", ekey) if ekey == "forcing-cells" else iri("outcrop-zone", ekey[len("zone-"):]))
        kg.add(x, L.coveredPolygon, iri("polygon", cp))
        kg.add(x, L.coverClass, cover_iri(r.cover))
        kg.add(x, L.coverAreaM2, dbl(r.m2))
        kg.add(x, PROV.wasGeneratedBy, exe)
    return {"polygon_parts": len(geo), "intersections": len(areas), "corine_classes": len(used),
            "crop_classes": int(areas["cover"].str.startswith("crop:").groupby(areas["cover"]).any().sum())}
