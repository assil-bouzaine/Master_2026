"""Node and edge tables of the graph arms, from the validated graph release (task 12.8, step 2).

    PFE_DATASET=v5 python -m src.kg.export                     # main policy
    PFE_DATASET=v5 python -m src.kg.export --policy confident-only

One node inventory, two edge tables that differ only in the rule that makes the edges (analysis
plan §10, §14 items 14-18; analysis plan v3 §2 and §3.5):

  arm C  distance rules only, those of the Taccari-style baseline (src/models/taccari.py) applied
         to single facilities: a well's 3 nearest wells; its nearest SAFRAN cell; its 2 nearest
         pool gauges; every groundwater facility within C_PUMP_KM; each plain well's river-basin
         canal node (from src.dataset.canal_basins.canal_edge_well_basins).
  arm D  every edge comes from the knowledge graph, read through the competency-question queries
         (src.kg.cq) like the inventory: the influences the export policy selects (pumping from the
         facilities attributed to the well's unit within 5 km; recharge proxies from the weather
         cells over the outcrop of its unit, in its 5 km zone, unit-wide as a regional channel, and
         over the outcrop of the overlying unit in direct contact at the well as a leakage channel;
         river exchange from the pool gauge of an associated watercourse; canal return from the
         well's river-basin canal node where a return is documented), the same-unit well links,
         and the hydrogeological structure facts: ``monitors`` (rank-1 monitoring attribution from
         each well's aquifer unit to the well) and ``overlies`` (direct stratigraphic contact from
         upper aquifer unit to lower aquifer unit, with witnessing polygon counts in ``n_paths``;
         the only relation whose ``dst`` is not a well). Where the graph holds no link, D has none:
         never a distance fallback.

The shared node inventory holds wells, facilities, weather cells, river gauges, river-basin canal
nodes (``canal:<basin>``), and every aquifer unit of the graph carrying a ``lulcw:bdlisaCode``
(type ``aquifer_unit``, ``has_series=False``, ``unit_type`` from its ontology class).

Several evidence paths between one driver and one well make one edge (item 17): it lists the
number of paths, carries a sign only if every path gives the same one, and is eligible, or
constrained, only if every path is. "constrained" follows the policy's constraint decisions
(until Gate 3 only pumping). Weights: the same functions of distance in both arms, so that the
arms differ in which edges exist, not in how an edge is weighted: pumping exp(-d / 5 km), well
links exp(-d / sigma) with sigma the median distance of C's 3-nearest links; recharge edges carry
the cell's share of the outcrop in D and 1 in C; river, canal, monitors and overlies edges 1 in D,
C's river edges exp(-d / median well-gauge distance) as in the baseline. In arm D, recharge,
recharge_unitwide and recharge_leakage edges whose aggregated cell share is below MIN_CELL_SHARE
(0.001, Gate 3 point 12) are dropped from the export, while the knowledge graph keeps them. The
routed models renormalise each well's remaining recharge weights to 1.

D also lists, per well, the groundwater facilities of the dataset within 5 km that no selected
pumping edge connects to it (relation "pumping_unattributed"): the volume outside the policy enters
every model as an explicit input, never as zero (analysis plan §8). The well links keep their
depth difference: the threshold is chosen per regime from that regime's training heads (item 15),
not here. Arms E and F (rewired, random, complete) are drawn from these tables when the arms run.

Beside the edges, the land cover of the outcrop behind each recharge channel of arm D (plan v3 §9
item 18; the model reads it only under --land-cover): land_cover_D.parquet (well, relation, surface,
sealed share F), land_cover_shares.parquet (surface, cover, share) and land_cover_kc.parquet
(evaporation coefficient K, week x surface), all from the graph's facts and its rule of order 68.
Arm C's edges know no outcrop, so its land cover is that of the land part of each well's weather cell,
taken from the same maps without the graph: land_cover_C.parquet, land_cover_C_shares.parquet and
land_cover_C_kc.parquet. `--land-cover-c` adds these three to an existing export and changes no other table.

Output: data/processed/kg/export_<dataset>_<policy>/nodes.parquet, edges_C.parquet,
edges_D.parquet, the land-cover tables, manifest.json (the release's hashes, the policy, the code version, counts, the
wells without each relation). tests/test_export.py checks the tables against the inventory,
against whole-graph queries and against pandas rules on the source tables (the equivalence test).
"""
import argparse
import json
import math

import geopandas as gpd
import numpy as np
import pandas as pd
import rdflib

from src.analysis.piezo_profile import PLAIN_BBOX
from src.config import CRS_L93, CRS_WGS84, DATASET, DATASET_DIR, RAW, ROOT
from src.dataset.canal_basins import canal_edge_well_basins
from src.dataset.land_cover import cell_cover
from src.dataset.land_cover import curves as land_cover_curves
from src.kg import forcing, release
from src.kg.build_kg import git_version
from src.kg.cq import KG, ask, kg_store, local
from src.kg.inventory import MECHANISM, dataset_wells
from src.models.features import NEAR_CANDIDATES, RIVERS

D_IRI = "https://w3id.org/lulcw/data/"
C_NEAREST_WELLS, C_NEAREST_GAUGES = 3, 2
C_PUMP_KM = 10.0            # arm C: facilities within this distance
PUMP_DECAY_M = 5000.0       # both arms: pumping weight exp(-d / 5 km)
D_RADIUS_M = 5000.0         # the search radius of the graph's pumping and well-link rules
KC_UNTIL = "2027-12-26"     # land-cover coefficients are calendar values: written past the data for later weeks
MIN_CELL_SHARE = 0.001      # Gate 3 point 12: drop recharge cells holding under 0.1 % of an outcrop
CANAL = "canal-intakes:plain"   # legacy plain-wide canal code (used by baseline_edges / v4 routing)
CANAL_PREFIX = "canal:"         # per-basin canal node code prefix: canal:<basin>
UNIT_TYPES = {
    "AlluvialAquifer": "alluvial_aquifer",
    "ConfiningUnit": "confining_unit",
    "KarstAquifer": "karst_aquifer",
    "MultilayerAquiferSystem": "multilayer_aquifer_system",
}
UNIT_TYPE_VALUES = (*UNIT_TYPES.values(), "unit")
EDGE_COLS = ["relation", "src_type", "src", "dst", "weight", "distance_m", "n_paths", "sign",
             "eligible", "constrained", "depth_diff_m", "association_types"]


def l93(lon, lat):
    p = gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs=CRS_WGS84).to_crs(CRS_L93)
    return p.x.to_numpy(), p.y.to_numpy()


def tables():
    """The source tables both arms read: wells, groundwater facilities, pool gauges, cells."""
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    wells["x93"], wells["y93"] = l93(wells["x"], wells["y"])
    lon0, lat0, lon1, lat1 = PLAIN_BBOX
    wells["in_plain"] = wells["x"].between(lon0, lon1) & wells["y"].between(lat0, lat1)
    pts = pd.read_parquet(DATASET_DIR / "pumping_points.parquet")
    fac = pts[pts["source"] == "groundwater"].drop_duplicates("code_ouvrage").copy()
    fac["x93"], fac["y93"] = l93(fac["longitude"], fac["latitude"])
    g = pd.read_parquet(DATASET_DIR / "gauges.parquet").set_index("code_station")
    pool = sorted(set(NEAR_CANDIDATES) | set(RIVERS.values()))
    gauges = g.loc[pool].reset_index()
    gauges["x93"], gauges["y93"] = l93(gauges["longitude_station"], gauges["latitude_station"])
    cells = pd.read_parquet(RAW / "safran" / "grid_cells_66.parquet")
    cells["x93"], cells["y93"] = l93(cells["lon"], cells["lat"])
    return wells, fac, gauges, cells


def _dist(a, b):
    return np.hypot(a["x93"].to_numpy()[:, None] - b["x93"].to_numpy()[None],
                    a["y93"].to_numpy()[:, None] - b["y93"].to_numpy()[None])


def link_sigma(wells):
    """Median distance of the 3-nearest-well links: the decay length of every well link."""
    d = _dist(wells, wells)
    return float(np.median(np.sort(d, axis=1)[:, 1:C_NEAREST_WELLS + 1]))


def edge(relation, src_type, src, dst, weight, distance_m=None, n_paths=1, sign=None,
         eligible=False, constrained=False, depth_diff_m=None, association_types=None):
    return dict(zip(EDGE_COLS, (relation, src_type, src, dst, float(weight),
                                None if distance_m is None else float(distance_m), int(n_paths), sign,
                                bool(eligible), bool(constrained), depth_diff_m, association_types)))


def aquifer_units(store):
    """Every unit of the graph carrying a lulcw:bdlisaCode, with its mapped ontology class."""
    q = """PREFIX lulcw: <https://w3id.org/lulcw#>
    SELECT ?code ?cls WHERE {
      ?u lulcw:bdlisaCode ?code .
      OPTIONAL { ?u a ?cls }
    }"""
    classes_by_code = {}
    for row in store.query(q):
        code = row["code"].value
        classes = classes_by_code.setdefault(code, set())
        if row["cls"] is not None:
            mapped = UNIT_TYPES.get(local(row["cls"].value))
            if mapped is not None:
                classes.add(mapped)
    records = []
    for code in sorted(classes_by_code):
        specific = classes_by_code[code]
        if len(specific) > 1:
            raise ValueError(f"Unit {code!r} has multiple specific aquifer classes: {sorted(specific)}")
        records.append({"code": code, "unit_type": next(iter(specific)) if specific else "unit"})
    return pd.DataFrame(records, columns=["code", "unit_type"])


def overlies_edges(store):
    """Direct stratigraphic contacts (upper unit -> lower unit) with witnessing polygon counts."""
    q = """PREFIX lulcw: <https://w3id.org/lulcw#>
    SELECT ?up ?low (COUNT(DISTINCT ?p) AS ?n) WHERE {
      ?rel a lulcw:StratigraphicRelation ;
           lulcw:relationKind lulcw:DirectContact ;
           lulcw:upperUnit/lulcw:bdlisaCode ?up ;
           lulcw:lowerUnit/lulcw:bdlisaCode ?low ;
           lulcw:witnessedBy ?p .
    }
    GROUP BY ?up ?low
    ORDER BY ?up ?low"""
    return [edge("overlies", "aquifer_unit", row["up"].value, row["low"].value, 1.0,
                 n_paths=int(row["n"].value))
            for row in store.query(q)]


def well_canal_basins(wells, codes=None):
    """Map each well code to the river basin of its nearest main river (Tet, Agly, Tech, Reart)."""
    target = list(wells["code_bss"]) if codes is None else list(codes)
    if not target:
        return {}
    dummy = pd.DataFrame({"relation": "canal", "dst": target})
    wb = canal_edge_well_basins(edges_d=dummy, wells=wells)
    return dict(zip(wb["code_bss"], wb["basin"]))


def edges_c(wells, fac, gauges, basin_of=None):
    """Arm C: distance rules only."""
    rows, codes = [], wells["code_bss"].to_numpy()
    d = _dist(wells, wells)
    sigma = link_sigma(wells)
    pairs = set()
    for i in range(len(codes)):
        for j in np.argsort(d[i], kind="stable")[1:C_NEAREST_WELLS + 1]:
            pairs |= {(i, int(j)), (int(j), i)}                    # symmetric
    rows += [edge("well_link", "well", codes[j], codes[i], np.exp(-d[i, j] / sigma), d[i, j])
             for i, j in sorted(pairs)]
    rows += [edge("recharge", "weather_cell", c, w, 1.0) for w, c in zip(codes, wells["cell_id"])]
    dg = _dist(wells, gauges)
    med = float(np.median(dg))
    for i in range(len(codes)):
        for j in np.argsort(dg[i], kind="stable")[:C_NEAREST_GAUGES]:
            rows.append(edge("river", "gauge", gauges["code_station"].iloc[j], codes[i],
                             np.exp(-dg[i, j] / med), dg[i, j]))
    df = _dist(wells, fac)
    for i in range(len(codes)):
        for j in np.where(df[i] <= C_PUMP_KM * 1000)[0]:
            rows.append(edge("pumping", "facility", fac["code_ouvrage"].iloc[j], codes[i],
                             np.exp(-df[i, j] / PUMP_DECAY_M), df[i, j]))
    plain_wells = codes[wells["in_plain"].to_numpy()]
    if basin_of is None:
        basin_of = well_canal_basins(wells, plain_wells)
    rows += [edge("canal", "canal", f"{CANAL_PREFIX}{basin_of[w]}", w, 1.0) for w in plain_wells]
    return pd.DataFrame(rows, columns=EDGE_COLS)


def aggregate(paths):
    """One edge from the selected evidence paths of one driver and one well (item 17)."""
    signs = {local(p["responseSign"]) for p in paths}
    one_sign = len(signs) == 1
    dist = [p["distanceM"] for p in paths if p["distanceM"] is not None]
    w = [p["cellWeight"] for p in paths if p["cellWeight"] is not None]
    types = sorted({p["associationType"] for p in paths if p["associationType"]})
    return {"n_paths": len(paths), "sign": signs.pop() if one_sign else "mixed",
            "eligible": one_sign and all(local(p["eligibility"]) == "EligibleConstraint" for p in paths),
            "constrained": one_sign and all(p["constrained"] for p in paths),
            "distance_m": min(dist) if dist else None,
            # exactly rounded, so the mean does not depend on the order the query returns the paths
            # in; the cell weights themselves come from SPARQL sums in the rules (no fixed order), so
            # exports of the same facts still agree only to ~1e-15, not bit for bit (2026-11-16)
            "cell_weight": math.fsum(w) / len(w) if w else None,
            "association_types": " ".join(types) or None}


SRC_TYPE = {"pumping": "facility", "recharge": "weather_cell", "recharge_unitwide": "weather_cell",
            "recharge_leakage": "weather_cell", "river": "gauge", "canal": "canal",
            "monitors": "aquifer_unit", "overlies": "aquifer_unit"}


def edges_d(store, kg_wells, wells, fac, policy, basin_of=None):
    """Arm D: the selected influences, well links, and unit structure facts of the graph."""
    rows, sigma = [], link_sigma(wells)
    dropped = {rel: {"edges": 0, "eligible": 0, "constrained": 0, "wells": set()}
               for rel in ("recharge", "recharge_unitwide", "recharge_leakage")}
    dfac = _dist(wells, fac)
    fac_codes = fac["code_ouvrage"].to_numpy()
    row_of = {c: i for i, c in enumerate(wells["code_bss"])}
    for w in kg_wells.itertuples():
        W = rdflib.URIRef(w.iri)
        by = {}
        for r in ask(store, "cq08_influences", W=W, policy=policy):
            if not r["selected"]:
                continue
            rel = MECHANISM[local(r["mechanism"])]
            if rel == "recharge" and r["extent"] and r["extent"].endswith("forcing-cells"):
                rel = "recharge_unitwide"
            by.setdefault((rel, r["driverCode"]), []).append(r)
        for (rel, src), paths in sorted(by.items()):
            a = aggregate(paths)
            if rel in dropped and a["cell_weight"] is not None and a["cell_weight"] < MIN_CELL_SHARE:
                dropped[rel]["edges"] += 1
                dropped[rel]["eligible"] += int(a["eligible"])
                dropped[rel]["constrained"] += int(a["constrained"])
                dropped[rel]["wells"].add(w.code_bss)
                continue
            if rel == "canal":
                if basin_of is None:
                    basin_of = well_canal_basins(wells)
                src = f"{CANAL_PREFIX}{basin_of[w.code_bss]}"
            weight = (np.exp(-a["distance_m"] / PUMP_DECAY_M) if rel == "pumping"
                      else a["cell_weight"] if rel.startswith("recharge") else 1.0)
            rows.append(edge(rel, SRC_TYPE[rel], src, w.code_bss, weight, a["distance_m"], a["n_paths"],
                             a["sign"], a["eligible"], a["constrained"], None, a["association_types"]))
        linked = {src for (rel, src) in by if rel == "pumping"}
        i = row_of[w.code_bss]
        for j in np.where(dfac[i] <= D_RADIUS_M)[0]:        # the explicit unattributed input
            if fac_codes[j] not in linked:
                rows.append(edge("pumping_unattributed", "facility", fac_codes[j], w.code_bss,
                                 np.exp(-dfac[i, j] / PUMP_DECAY_M), dfac[i, j]))
        for r in ask(store, "cq11_neighbours", W=W, r=D_RADIUS_M, policy=policy):
            if r["selected"]:
                rows.append(edge("well_link", "well", r["neighbourCode"], w.code_bss,
                                 np.exp(-r["distanceM"] / sigma), r["distanceM"],
                                 depth_diff_m=r["depthDifferenceM"]))
        for r in ask(store, "cq01_assignments", W=W):
            if r["rank"] == 1 and r["unitCode"] is not None:
                rows.append(edge("monitors", "aquifer_unit", r["unitCode"], w.code_bss, 1.0))
    rows += overlies_edges(store)
    dropped_summary = {rel: {"edges": info["edges"], "eligible": info["eligible"],
                             "constrained": info["constrained"], "wells": sorted(info["wells"])}
                       for rel, info in dropped.items()}
    return pd.DataFrame(rows, columns=EDGE_COLS), dropped_summary


COVER_SURFACES = """
PREFIX lulcw: <https://w3id.org/lulcw#> PREFIX prov: <http://www.w3.org/ns/prov#>
SELECT DISTINCT ?code ?mechanism ?extent ?cov ?sealed WHERE {
    ?cov lulcw:outcropSealedShare ?sealed ; lulcw:withinExtent ?extent .
    ?inf prov:wasDerivedFrom ?cov ; lulcw:mechanism ?mechanism ; lulcw:selectedUnder <%s> ; lulcw:targetEntity ?w .
    ?w lulcw:bssCode ?code .
}"""
COVER_SHARES = """
PREFIX lulcw: <https://w3id.org/lulcw#> PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?cov ?class ?name ?share WHERE {
    ?cov lulcw:hasLandCoverShare ?ls . ?ls lulcw:coverClass ?class ; lulcw:landCoverShare ?share .
    ?class skos:notation ?name .
}"""
COVER_CLASSES = """
PREFIX lulcw: <https://w3id.org/lulcw#> PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?class ?property ?value WHERE {
    { ?class a lulcw:LandCoverClass } UNION { ?class a lulcw:CropClass ; lulcw:kcInitial ?k }
    ?class ?property ?value . FILTER (isLiteral(?value) && STRSTARTS(STR(?property), "https://w3id.org/lulcw#"))
}"""
KC_COLUMNS = {   # graph property -> column of the tables src.dataset.land_cover.curves reads
    "crop": {"kcInitial": "kc_ini", "kcMid": "kc_mid", "kcEnd": "kc_end", "initialStageDays": "l_ini",
             "developmentStageDays": "l_dev", "midSeasonStageDays": "l_mid", "lateSeasonStageDays": "l_late",
             "plantingMonth": "plant_month", "perennial": "perennial"},
    "clc": {"evaporationCoefficientMarMay": "kc_ini", "evaporationCoefficientJunAug": "kc_mid",
            "evaporationCoefficientSepOct": "kc_end", "evaporationCoefficientNovFeb": "kc_cold", "sealedShare": "sealed_share"}}


def land_cover(store, policy, edges, weeks):
    """Land cover of the outcrop behind each recharge channel of arm D (plan v3 §9 item 18), read from the graph.

    Returns surfaces (dst, relation, surface, sealed_share), shares (surface, cover, share) and kc (week x surface): the
    evaporation coefficient K(t), area-weighted over the covers, up to KC_UNTIL so that later weeks can be simulated.
    """
    query = lambda q: pd.DataFrame([[None if x is None else x.value for x in r] for r in store.query(q)])  # noqa: E731
    s = query(COVER_SURFACES % policy).set_axis(["dst", "mechanism", "extent", "surface", "sealed_share"], axis=1)
    s["relation"] = np.where(s["mechanism"].map(local) == "VerticalLeakage", "recharge_leakage",
                             np.where(s["extent"].str.endswith("forcing-cells"), "recharge_unitwide", "recharge"))
    s = s.astype({"sealed_share": float})[["dst", "relation", "surface", "sealed_share"]]
    s = s.sort_values(["relation", "dst"], ignore_index=True)
    assert not s.duplicated(["dst", "relation"]).any(), "a recharge channel has more than one surface"
    has = edges.loc[edges["relation"].isin(s["relation"].unique()), ["dst", "relation"]].drop_duplicates()
    lost = has.merge(s, how="left", on=["dst", "relation"])["surface"].isna()
    assert not lost.any(), f"recharge edges without land cover: {has[lost.to_numpy()].to_dict('records')}"
    s = s.merge(has, on=["dst", "relation"])

    c = query(COVER_SHARES).set_axis(["surface", "class", "name", "share"], axis=1)
    c = c[c["surface"].isin(s["surface"])]
    kind = c["class"].str.contains("/crop-class/").map({True: "crop:", False: "clc:"})
    c = c.assign(cover=kind + c["name"], share=c["share"].astype(float)).sort_values(["surface", "cover"], ignore_index=True)
    par = query(COVER_CLASSES).set_axis(["class", "property", "value"], axis=1)
    par["property"] = par["property"].map(local)
    tables = {}
    for prefix, cols in KC_COLUMNS.items():
        t = par[(par["class"].str.contains("/crop-class/") == (prefix == "crop")) & par["property"].isin(cols)]
        t = t.pivot(index="class", columns="property", values="value")[list(cols)].rename(columns=cols)
        t.index = t.index.str.rsplit("/", n=1).str[1].str.removeprefix("clc-")
        assert not t.isna().any().any(), f"a {prefix} class misses a coefficient"
        tables[prefix] = t.astype(float) if prefix == "clc" else t
    curves = land_cover_curves(weeks, tables["crop"], tables["clc"])
    w = c.pivot(index="surface", columns="cover", values="share").fillna(0.0)
    assert (abs(w.sum(axis=1) - 1) < 1e-4).all(), "the shares of a surface do not sum to one"
    kc = curves[w.columns] @ w.div(w.sum(axis=1), axis=0).T
    return s, c[["surface", "cover", "share"]], kc.rename_axis(index="week", columns=None)


def write_land_cover_c(out, edges, weeks):
    """Arm C's land cover (plan v3 §9 item 18): the land part of each well's weather cell, from the maps, not from the graph.

    Files of its own, so that adding them leaves every file arm D reads untouched. Returns the manifest entry.
    """
    r = edges.loc[edges["relation"] == "recharge", ["dst", "relation", "src"]].rename(columns={"src": "surface"})
    assert r["dst"].is_unique, "arm C: a well has more than one weather cell"
    grid = forcing.grid().set_index("cell_id")["geometry"]
    shares, sealed_share, kc = cell_cover(grid.loc[sorted(r["surface"].unique())], weeks)
    r = r.assign(sealed_share=r["surface"].map(sealed_share)).sort_values("dst", ignore_index=True)
    r.to_parquet(out / "land_cover_C.parquet", index=False)
    shares.to_parquet(out / "land_cover_C_shares.parquet", index=False)
    kc.to_parquet(out / "land_cover_C_kc.parquet")
    return {"surfaces": len(sealed_share), "wells": len(r), "covers": int(shares["cover"].nunique()),
            "weeks": [str(kc.index[0])[:10], str(kc.index[-1])[:10]],
            "code_version": git_version(("src/kg", "src/dataset", "configs"))}


def nodes_of(edge_tables, wells, fac, gauges, cells, units=None):
    """One node inventory for every arm: wells, aquifer units, and every source an arm connects."""
    used = pd.concat(edge_tables)[["src_type", "src"]].drop_duplicates()
    out = [pd.DataFrame({"type": "well", "code": wells["code_bss"], "x93": wells["x93"], "y93": wells["y93"],
                         "core": wells["core"], "group": wells["group"], "unit": wells["code_bdlisa"],
                         "in_plain": wells["in_plain"], "has_series": True})]
    f = fac.set_index("code_ouvrage")
    for t, table, has in (("facility", f, True), ("weather_cell", cells.set_index("cell_id"), True),
                          ("gauge", gauges.set_index("code_station"), True)):
        codes = sorted(used.loc[used["src_type"] == t, "src"])
        known = [c in table.index for c in codes]
        out.append(pd.DataFrame({"type": t, "code": codes,
                                 "x93": [table.loc[c, "x93"] if k else np.nan for c, k in zip(codes, known)],
                                 "y93": [table.loc[c, "y93"] if k else np.nan for c, k in zip(codes, known)],
                                 "has_series": known}))
    canal_codes = sorted(used.loc[used["src_type"] == "canal", "src"])
    out.append(pd.DataFrame({"type": "canal", "code": canal_codes,
                             "x93": [np.nan] * len(canal_codes), "y93": [np.nan] * len(canal_codes),
                             "has_series": [True] * len(canal_codes)}))
    if units is not None and len(units):
        out.append(pd.DataFrame({"type": "aquifer_unit", "code": units["code"].to_numpy(),
                                 "x93": np.nan, "y93": np.nan, "has_series": False,
                                 "unit_type": units["unit_type"].to_numpy()}))
    n = pd.concat(out, ignore_index=True)
    if "unit_type" not in n.columns:
        n["unit_type"] = None
    n["unit_type"] = n["unit_type"].where(n["unit_type"].notna(), None)
    n.insert(0, "node_id", np.arange(len(n)))
    return n


def counts(edges, wells):
    """Per relation: edges, wells with one (all, core), eligible and constrained edges, and the
    core wells without the relation (for overlies: edges and sources only, no wells)."""
    core = set(wells.loc[wells["core"], "code_bss"])
    out = {}
    for rel, g in edges.groupby("relation", sort=True):
        if rel == "overlies":
            out[rel] = {"edges": int(len(g)), "sources": int(g["src"].nunique()),
                        "targets": int(g["dst"].nunique()), "eligible": int(g["eligible"].sum()),
                        "constrained": int(g["constrained"].sum())}
            continue
        has = set(g["dst"])
        out[rel] = {"edges": int(len(g)), "wells": len(has), "core_wells": len(has & core),
                    "sources": int(g["src"].nunique()), "eligible": int(g["eligible"].sum()),
                    "constrained": int(g["constrained"].sum()),
                    "core_wells_without": sorted(core - has)}
    return out


def out_dir(policy, dataset=DATASET):
    return KG / f"export_{dataset}_{policy}"


def _format_count(rel, c):
    if "wells" in c:
        return f"{rel} {c['edges']} edges, {c['wells']} wells ({c['core_wells']} core)"
    return f"{rel} {c['edges']} edges, {c['sources']} sources"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--policy", default="main", choices=("main", "confident-only", "all-links"))
    ap.add_argument("--land-cover-c", action="store_true",
                    help="only add arm C's land cover to an existing export; every other file stays as it is")
    args = ap.parse_args()
    if args.land_cover_c:
        out = out_dir(args.policy)
        weeks = pd.read_parquet(out / "land_cover_kc.parquet", columns=[]).index
        entry = write_land_cover_c(out, pd.read_parquet(out / "edges_C.parquet"), weeks)
        meta = json.loads((out / "manifest.json").read_text())
        (out / "manifest.json").write_text(json.dumps(meta | {"land_cover_c": entry}, indent=1))
        print(f"arm C land cover: {entry} -> {out.relative_to(ROOT)}")
        return
    m = release.check()
    store = kg_store()
    wells, fac, gauges, cells = tables()
    kg_wells = dataset_wells(store)
    units = aquifer_units(store)
    basin_of = well_canal_basins(wells)
    ec = edges_c(wells, fac, gauges, basin_of=basin_of)
    ed, dropped_small_cells = edges_d(store, kg_wells, wells, fac,
                                      rdflib.URIRef(D_IRI + f"policy/{args.policy}"),
                                      basin_of=basin_of)
    nodes = nodes_of([ec, ed], wells, fac, gauges, cells, units=units)
    out = out_dir(args.policy)
    out.mkdir(parents=True, exist_ok=True)
    nodes.to_parquet(out / "nodes.parquet", index=False)
    ec.to_parquet(out / "edges_C.parquet", index=False)
    ed.to_parquet(out / "edges_D.parquet", index=False)
    weeks = pd.read_parquet(DATASET_DIR / "forcing_weekly.parquet", columns=["week"])["week"]
    surfaces, shares, kc = land_cover(store, D_IRI + f"policy/{args.policy}", ed,
                                      pd.date_range(weeks.min(), KC_UNTIL, freq="7D"))
    surfaces.to_parquet(out / "land_cover_D.parquet", index=False)
    shares.to_parquet(out / "land_cover_shares.parquet", index=False)
    kc.to_parquet(out / "land_cover_kc.parquet")
    cover_c = write_land_cover_c(out, ec, kc.index)
    no_series = nodes[~nodes["has_series"]]
    meta = {"dataset": DATASET, "policy": args.policy, "release": m["released"],
            "release_files": {k: v["sha256"] for k, v in m["files"].items()},
            "code_version": git_version(("src/kg", "ontology", "configs", "tests/cq")),
            "rules": {"C": {"nearest_wells": C_NEAREST_WELLS, "nearest_gauges": C_NEAREST_GAUGES,
                            "pump_km": C_PUMP_KM},
                      "D": {"radius_m": D_RADIUS_M, "min_cell_share": MIN_CELL_SHARE},
                      "pump_decay_m": PUMP_DECAY_M, "well_link_sigma_m": link_sigma(wells)},
            "dropped_small_cells": dropped_small_cells,
            "land_cover": {"surfaces": int(surfaces["surface"].nunique()), "channels": len(surfaces),
                           "covers": int(shares["cover"].nunique()), "weeks": [str(kc.index[0])[:10], str(kc.index[-1])[:10]]},
            "land_cover_c": cover_c,
            "nodes": nodes["type"].value_counts().to_dict(),
            "nodes_without_series": {t: sorted(g["code"]) for t, g in no_series.groupby("type")},
            "arms": {"C": counts(ec, wells), "D": counts(ed, wells)}}
    (out / "manifest.json").write_text(json.dumps(meta, indent=1))
    for arm in ("C", "D"):
        print(f"arm {arm}: " + "; ".join(_format_count(rel, c) for rel, c in meta["arms"][arm].items()))
    print(f"dropped small cells (< {MIN_CELL_SHARE:g}): " + "; ".join(
        f"{rel} {info['edges']} edges ({len(info['wells'])} wells)"
        for rel, info in dropped_small_cells.items()))
    print(f"nodes: {meta['nodes']}; without a series: "
          f"{ {t: len(v) for t, v in meta['nodes_without_series'].items()} }")
    print(f"-> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
