"""Tests of the land cover inside the recharge (plan v3 §9 item 18): map, graph rule, export and model inputs.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_landcover

No model is trained. Checks:
1. coefficients: FAO-56 calendar values by hand, an annual crop keeps its initial value off season, the CORINE seasons, the
   missing cold value, the cap at 1.30, a week that straddles two seasons
2. map: crops first and CORINE elsewhere on a toy map, whose areas add up to the whole
3. shuffled control: a permutation without fixed point, donors over 2 km away, wells that share a surface share the donor,
   the same draw twice is the same, two draws differ
4. rule and shapes: shares and sealed share by hand on a fixture graph; every inserted error is reported
5. export = the source maps: shares, F and K of all 142 surfaces recomputed from the RPG, CORINE and BD LISA files without the
   graph
6. arm C: the land part of its weather cells, recomputed from the raw maps by plain overlays
7-8. model inputs of arms D and C: (1 - F) x rain and K(t) x ETP on the active channels and nothing else; a shuffled seed uses its own draw; more
   rain never lowers the simulated recharge
"""
import copy

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rdflib
import shapely
from rdflib import Literal, URIRef
from rdflib.namespace import PROV, RDF, SKOS, XSD
from shapely.geometry import box

from src.analysis.bdlisa_profile import GPKG
from src.config import CRS_L93, CRS_WGS84, DATASET_DIR
from src.dataset import land_cover as LC
from src.kg import apply_rules as A
from src.kg import forcing
from src.kg.export import out_dir

L, D = A.L, A.D


def test_curves():
    weeks = pd.to_datetime(["2015-01-18", "2015-07-19", "2015-08-30", "2015-09-06", "2015-12-20"])
    k = LC.curves(weeks)
    assert k.shape == (5, len(LC.crop_classes()) + len(LC.clc_factors())) and not k.isna().any().any()
    jan, jul, dec = k.iloc[0], k.iloc[1], k.iloc[4]
    assert np.isclose(jul["crop:vine"], 0.70) and np.isclose(jan["crop:vine"], 0.30)
    # maize is planted in April and gone in winter: bare soil keeps the initial-stage value, not 0
    assert np.isclose(jul["crop:maize"], 1.20) and np.isclose(dec["crop:maize"], 0.30)
    assert np.isclose(jul["clc:311"], 1.30), "broad-leaved forest in summer is 1.6, capped at 1.30"
    assert np.isclose(jan["clc:311"], 0.60) and np.isclose(jan["clc:112"], 0.10), "a missing cold value takes the initial one"
    assert np.isclose(k.iloc[2]["clc:112"], 0.30), "24 to 30 August is all summer"
    assert np.isclose(k.iloc[3]["clc:112"], (0.30 + 6 * 0.20) / 7), "31 August is summer, 1 to 6 September is autumn"
    assert k.max().max() <= LC.KC_CAP
    f = LC.sealed()
    assert f["crop:vine"] == 0 and f["clc:111"] == 0.90 and f["clc:112"] == 0.55 and f["clc:311"] == 0
    return f"{k.shape[1]} covers, calendar values by hand, cap {LC.KC_CAP}"


def test_map():
    land = gpd.GeoDataFrame({"clc": ["112", "311"]}, geometry=[box(0, 0, 100, 100), box(100, 0, 200, 100)], crs=CRS_L93)
    pieces = gpd.GeoDataFrame({"cover": ["crop:vine", "crop:vine", "crop:olive"], "clc": ["clc:112", "clc:311", "clc:311"]},
                              geometry=[box(80, 0, 100, 50), box(100, 0, 120, 50), box(150, 50, 200, 100)], crs=CRS_L93)
    a = LC.cover_areas([box(0, 0, 200, 100), box(90, 0, 110, 100), box(150, 50, 200, 100)], pieces, land)
    a = {(r.geom, r.cover): r.m2 for r in a.itertuples()}
    assert a == {(0, "crop:vine"): 2000.0, (0, "crop:olive"): 2500.0, (0, "clc:112"): 9000.0, (0, "clc:311"): 6500.0,
                 (1, "crop:vine"): 1000.0, (1, "clc:112"): 500.0, (1, "clc:311"): 500.0, (2, "crop:olive"): 2500.0}, a
    return "crops first, CORINE elsewhere, areas add up"


def test_donors():
    n = 40
    rng = np.random.default_rng(0)
    xy = {f"w{i}": tuple(rng.uniform(0, 30000, 2)) for i in range(n)}
    t = pd.DataFrame([{"dst": w, "relation": r, "surface": f"{r}/{w}"} for w in xy for r in ("recharge", "recharge_leakage")]
                     + [{"dst": w, "relation": "recharge_unitwide", "surface": f"unit{i % 7}"} for i, w in enumerate(xy)])
    draws = [LC.donors(t, xy, s) for s in range(10)]
    pd.testing.assert_frame_equal(draws[3], LC.donors(t, xy, 3))
    assert any(not a.equals(b) for a, b in zip(draws, draws[1:]))
    for d in draws:
        assert (d["surface"] != d["donor"]).all()
        for r, g in d.groupby("relation"):
            assert set(g["donor"]) == set(g["surface"]) and g["donor"].is_unique, r
            if r != "recharge_unitwide":
                far = [np.hypot(*np.subtract(xy[a.split("/")[1]], xy[b.split("/")[1]])) for a, b in zip(g["surface"], g["donor"])]
                assert min(far) > 2000, (r, min(far))
    return f"10 draws, {len(draws[0])} surfaces each"


def fixture():
    """Unit A crops out on polygons p1 and p2, B on p3, C (crops only) on p4; one extent; one weather cell."""
    g = rdflib.Graph()
    dbl = lambda x: Literal(float(x), datatype=XSD.double)  # noqa: E731
    n = lambda *p: URIRef(D + "/".join(p))  # noqa: E731
    ext, cell = n("extent", "t"), n("weather-cell", "c1")
    g.add((ext, RDF.type, A.rdflib.Namespace("http://www.opengis.net/ont/geosparql#").Feature))
    g.add((cell, RDF.type, L.WeatherCell))
    for i, (p, u) in enumerate((("p1", "A"), ("p2", "A"), ("p3", "B"), ("p4", "C"))):
        g.add((n("unit", u), RDF.type, L.HydrogeologicalUnit))
        g.add((n("polygon", p), RDF.type, L.ElementaryPolygon))
        for order, unit in ((1, u), (2, "B" if u == "A" else "A")):
            layer = n("polygon", p, "layer", str(order))
            g.add((n("polygon", p), L.hasStackLayer, layer))
            g.add((layer, L.layerOrder, Literal(order)))
            g.add((layer, L.layerUnit, n("unit", unit)))
        x = n("polygon-cell", p)
        for prop, v in ((RDF.type, L.PolygonCellIntersection), (L.intersectedPolygon, n("polygon", p)), (L.intersectedCell, cell),
                        (L.withinExtent, ext), (L.intersectionAreaM2, dbl([600, 400, 500, 700][i]))):
            g.add((x, prop, v))
    rel = n("release", "clc-factors")
    g.add((rel, RDF.type, L.DataRelease))
    for code, f in (("112", 0.55), ("311", 0.0)):
        c = n("land-cover-class", f"clc-{code}")
        g.add((c, RDF.type, L.LandCoverClass))
        g.add((c, SKOS.notation, Literal(code)))
        g.add((c, SKOS.closeMatch, URIRef(f"http://dd.eionet.europa.eu/vocabulary/landcover/clc/{code}")))
        g.add((c, PROV.wasDerivedFrom, rel))
        g.add((c, L.sealedShare, dbl(f)))
        for s in ("MarMay", "JunAug", "SepOct", "NovFeb"):
            g.add((c, L[f"evaporationCoefficient{s}"], dbl(0.3)))
    g.add((n("crop-class", "vine"), RDF.type, L.CropClass))
    for p, cover, a in (("p1", "land-cover-class/clc-112", 200), ("p1", "crop-class/vine", 400), ("p2", "crop-class/vine", 100),
                        ("p2", "land-cover-class/clc-311", 300), ("p3", "land-cover-class/clc-112", 500),
                        ("p4", "crop-class/vine", 700)):
        x = n("land-cover", "t", p, cover.split("/")[1])
        for prop, v in ((RDF.type, L.LandCoverIntersection), (L.coveredPolygon, n("polygon", p)), (L.withinExtent, ext),
                        (L.coverClass, URIRef(D + cover)), (L.coverAreaM2, dbl(a))):
            g.add((x, prop, v))
    return g


def test_rule():
    rules, shapes, onto = rdflib.Graph().parse(A.RULES), rdflib.Graph().parse(A.SHAPES), A.ontology_network()
    facts = fixture()
    records = A.rule_records(rules, "test")
    added = A.run_rules(facts, rules, records)
    cov = URIRef(D + "extent/t/outcrop-coverage/A")
    got = {str(added.value(s, L.coverClass)).rsplit("/", 1)[1]: float(added.value(s, L.landCoverShare))
           for s in added.objects(cov, L.hasLandCoverShare)}
    assert {k: round(v, 12) for k, v in got.items()} == {"clc-112": 0.2, "vine": 0.5, "clc-311": 0.3}, got
    assert np.isclose(float(added.value(cov, L.outcropSealedShare)), 0.2 * 0.55)
    assert np.isclose(float(added.value(URIRef(D + "extent/t/outcrop-coverage/B"), L.outcropSealedShare)), 0.55)
    crops_only = added.value(URIRef(D + "extent/t/outcrop-coverage/C"), L.outcropSealedShare)
    assert float(crops_only) == 0 and crops_only.datatype == XSD.double, crops_only.n3()

    graph = facts + records + added
    mine = rdflib.Graph()                                    # the land-cover shapes alone: the fixture is no whole graph
    for t in shapes:
        mine.add(t)
    names = ("LandCoverClassShape", "LandCoverIntersectionShape", "LandCoverShareShape", "OutcropLandCoverSumShape",
             "OutcropLandCoverCompleteShape")
    SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    for s in set(mine.subjects(RDF.type, SH.NodeShape)):
        if str(s).split("#")[-1] not in names:
            for p in (SH.targetClass, SH.targetNode, SH.targetSubjectsOf, SH.targetObjectsOf, SH.target):
                mine.remove((s, p, None))
    ok, _, results = A.check(graph, mine, onto)
    assert ok, results
    share = URIRef(f"{cov}/land-cover/vine")
    x = URIRef(D + "land-cover/t/p1/vine")
    clc = URIRef(D + "land-cover-class/clc-112")
    dbl = lambda v: Literal(float(v), datatype=XSD.double)  # noqa: E731
    errors = {
        "shares do not sum to one": [(share, L.landCoverShare, dbl(0.4))],
        "areas do not add up": [(share, L.coverAreaM2, dbl(700))],
        "wrong sealed share": [(cov, L.outcropSealedShare, dbl(0.3))],
        "no sealed share": [(cov, L.outcropSealedShare, None)],
        "negative area": [(x, L.coverAreaM2, dbl(-5))],
        "cover that is no class": [(x, L.coverClass, URIRef(D + "unit/A"))],
        "no polygon": [(x, L.coveredPolygon, None)],
        "class without a winter coefficient": [(clc, L.evaporationCoefficientNovFeb, None)],
        "sealed share above one": [(clc, L.sealedShare, dbl(1.5))],
        "shares missing from a mapped coverage": [(cov, L.hasLandCoverShare, None)],
    }
    for name, changes in errors.items():
        bad = copy.deepcopy(graph)
        for s, p, o in changes:
            bad.remove((s, p, None))
            if o is not None:
                bad.add((s, p, o))
        assert not A.check(bad, mine, onto)[0], f"not reported: {name}"
    return f"shares and sealed share by hand; {len(errors)} inserted errors reported"


def tables():
    out = out_dir("main")
    return (pd.read_parquet(out / "land_cover_D.parquet"), pd.read_parquet(out / "land_cover_shares.parquet"),
            pd.read_parquet(out / "land_cover_kc.parquet"))


def test_export():
    surfaces, shares, kc = tables()
    e = pd.read_parquet(out_dir("main") / "edges_D.parquet")
    has = e.loc[e["relation"].isin(["recharge", "recharge_unitwide", "recharge_leakage"]), ["dst", "relation"]].drop_duplicates()
    assert set(map(tuple, has.to_numpy())) == set(map(tuple, surfaces[["dst", "relation"]].to_numpy())) and len(surfaces) == 142
    # the surfaces from the source files: the outcrop of the unit inside the cells, and inside the well's zone
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet").set_index("code_bss")
    pts = gpd.GeoSeries(gpd.points_from_xy(wells["x"], wells["y"]), index=wells.index, crs=CRS_WGS84).to_crs(CRS_L93)
    s = surfaces.assign(unit=surfaces["surface"].str.rsplit("/", n=1).str[1]).drop_duplicates("surface")
    pile = pyogrio.read_dataframe(GPKG, layer="TABLE_PILE_ENTITES_NIV3").astype({"CodePoly": str, "CodeEH": str})
    poly = pyogrio.read_dataframe(GPKG, layer="POLYG_ELEMENTAIRES", columns=["codepoly"]).astype({"codepoly": str})
    union = forcing.grid().union_all()
    shapely.prepare(union)
    top = pile[(pile["OrdRelatif"] == 1) & pile["CodeEH"].isin(s["unit"])]
    outcrop = {}
    for u, t in top.groupby("CodeEH"):
        g = poly.loc[poly["codepoly"].isin(t["CodePoly"]) & poly.intersects(union), "geometry"].to_numpy()
        outcrop[u] = shapely.union_all(shapely.intersection(g, union))
    geo = [outcrop[r.unit] if r.relation == "recharge_unitwide" else shapely.intersection(outcrop[r.unit], forcing.zone(pts[r.dst]))
           for r in s.itertuples()]
    a = LC.cover_areas(geo)
    w = a.pivot(index="geom", columns="cover", values="m2").fillna(0.0)
    w = w.div(w.sum(axis=1), axis=0).set_axis(s["surface"], axis=0)
    got = shares.pivot(index="surface", columns="cover", values="share").fillna(0.0).reindex(index=w.index)
    gap = (got.reindex(columns=w.columns.union(got.columns), fill_value=0.0)
           - w.reindex(columns=w.columns.union(got.columns), fill_value=0.0)).abs().max().max()
    f = s.set_index("surface")["sealed_share"]
    gap_f = (f - w @ LC.sealed()[w.columns]).abs().max()
    gap_k = (kc[w.index] - LC.curves(kc.index)[w.columns] @ w.T).abs().max().max()
    assert max(gap, gap_f, gap_k) < 1e-5, (gap, gap_f, gap_k)
    core = wells.index[wells["core"]]
    local = surfaces[surfaces["relation"] == "recharge"]["surface"]
    mean = kc[local].mean()
    # the ranges written in plan v3 §9 item 18 before the graph held any of this (every well, not only the core ones)
    assert (round(mean.min(), 2), round(mean.max(), 2)) == (0.28, 1.02) and round(f[local].max(), 2) == 0.38
    unitwide = surfaces[(surfaces["relation"] == "recharge_unitwide") & surfaces["dst"].isin(core)]
    assert (unitwide["surface"].nunique(), len(unitwide)) == (7, 32)
    return f"{len(s)} surfaces, largest gap: share {gap:.1e}, F {gap_f:.1e}, K {gap_k:.1e}"


def test_cells():
    """Arm C: shares, F and K of its weather cells recomputed from the raw maps with plain overlays, one cell at a time."""
    out = out_dir("main")
    t, shares, kc = (pd.read_parquet(out / f"land_cover_C{x}.parquet") for x in ("", "_shares", "_kc"))
    e = pd.read_parquet(out / "edges_C.parquet")
    e = e[e["relation"] == "recharge"].set_index("dst")["src"]
    assert t["dst"].is_unique and t.set_index("dst")["surface"].to_dict() == e.to_dict() and set(t["relation"]) == {"recharge"}
    cells = sorted(e.unique())
    assert len(cells) == 32 and set(kc.columns) == set(shares["surface"]) == set(cells) and not kc.isna().any().any()
    assert "clc:523" not in set(shares["cover"]) and np.allclose(shares.groupby("surface")["share"].sum(), 1)
    f = t.drop_duplicates("surface").set_index("surface")["sealed_share"]
    grid = forcing.grid().set_index("cell_id")["geometry"]
    clc = gpd.read_parquet(LC.CLC_FILE)
    parcels = gpd.read_parquet(LC.RPG_FILE, columns=["CODE_CULTU", "CODE_GROUP", "geometry"])
    parcels["cover"] = "crop:" + LC.code_to_class(parcels["CODE_CULTU"], parcels["CODE_GROUP"], LC.load_classes())
    parcels = parcels[parcels["cover"].isin("crop:" + LC.crop_classes().index)]
    gap = 0.0
    sea = clc[clc["clc"] == "523"].union_all()
    coastal = [c for c in cells if grid[c].intersection(sea).area > 0.5 * grid[c].area]
    inland = [c for c in cells if c not in coastal]
    for c in coastal + inland[::7]:
        g = grid[c]
        crop, land = (x[x.intersects(g)] for x in (parcels, clc))
        crop = crop.set_geometry(crop.make_valid().intersection(g))
        land = land.set_geometry(land.intersection(g))
        crops = crop.union_all()
        land = land[land["clc"] != "523"]
        m2 = pd.concat([crop.area.groupby(crop["cover"]).sum(),
                        land.difference(crops).area.groupby("clc:" + land["clc"]).sum()])
        w = m2[m2 > 0] / m2.sum()
        got = shares[shares["surface"] == c].set_index("cover")["share"]
        gap = max(gap, w.sub(got, fill_value=0).abs().max(), abs(f[c] - (w * LC.sealed()[w.index]).sum()),
                  (kc[c] - LC.curves(kc.index)[w.index] @ w).abs().max())
    assert len(coastal) == 4 and gap < 2e-3, gap
    return f"{len(cells)} cells without the sea; {len(coastal + inland[::7])} recomputed from the raw maps, largest gap {gap:.1e}"


def test_model():
    import torch

    from src.models import bucket as BK
    from src.models import hybrid_gnn as H
    surfaces, _, kc = tables()
    routed = H.routed_v5_inputs("D", "main")
    own = H.with_land_cover(routed)
    shuffled = {s: H.with_land_cover(routed, draw=s) for s in (0, 1)}
    weeks = pd.DatetimeIndex(routed["weeks"])
    n = 0
    for ch, rel in H.RECHARGE_RELATIONS.items():
        t = surfaces[surfaces["relation"] == rel].set_index("dst")
        for i, c in enumerate(routed["codes"]):
            if not routed[f"has_{ch}"][i]:
                assert np.array_equal(own[f"rain_{ch}"][i], routed[f"rain_{ch}"][i], equal_nan=True)
                continue
            r = t.loc[c]
            np.testing.assert_allclose(own[f"rain_{ch}"][i], (1 - r["sealed_share"]) * routed[f"rain_{ch}"][i], rtol=1e-12)
            np.testing.assert_allclose(own[f"ETP_{ch}"][i], kc[r["surface"]].reindex(weeks) * routed[f"ETP_{ch}"][i], rtol=1e-12)
            n += 1
    changed = {k for k in routed if isinstance(routed[k], np.ndarray) and not np.array_equal(routed[k], own[k], equal_nan=True)}
    assert changed == {f"{v}_{ch}" for v in ("rain", "ETP") for ch in H.RECHARGE_CHANNELS}, changed
    a, b = shuffled[0]["land_cover"], shuffled[1]["land_cover"]
    assert (a["surface"] != a["cover_of"]).all() and not a.equals(b) and (own["land_cover"]["surface"] == own["land_cover"]["cover_of"]).all()

    # through prepare: own land cover changes only the recharge inputs; the shuffled run gives each seed its own draw
    base = H.build_parser().parse_args([])
    prep = {m: H.prepare(H.argparse.Namespace(**(vars(base) | {"land_cover": m})), verbose=False) for m in H.LAND_COVER_MODES}
    x0, x1 = prep["none"]["data"]["X"], prep["own"]["data"]["X"]
    assert {k for k in x0 if not np.array_equal(x0[k], x1[k])} == {f"{v}_{ch}" for v in ("rain", "ETP") for ch in H.RECHARGE_CHANNELS}
    assert prep["shuffled"]["data"]["X"] is None
    s0, s1 = (H.seed_data(prep["shuffled"], s) for s in (0, 1))
    assert not np.array_equal(s0["X"]["ETP_recharge_local"], s1["X"]["ETP_recharge_local"])
    assert np.array_equal(s0["X"]["ETP_recharge_local"], H.seed_data(prep["shuffled"], 0)["X"]["ETP_recharge_local"])
    assert "land_cover" not in vars(prep["none"]["config_args"]) and prep["own"]["config_args"].land_cover == "own"
    assert len({p["fingerprint"] for p in prep.values()}) == 3

    # more rain never lowers the recharge: 1 - F and K do not depend on the weather
    rng = np.random.default_rng(0)
    P, E = (torch.tensor(x1[f"{v}_recharge_local"], dtype=torch.float64)[:, None] for v in ("rain", "ETP"))   # well, channel, week
    par = [torch.full((len(P), 1), v, dtype=torch.float64) for v in (150.0, 0.05, 0.1)]
    more = P + torch.tensor(rng.exponential(2.0, tuple(P.shape)) * (rng.random(tuple(P.shape)) < 0.02))
    assert (BK.bucket(more, E, *par)[0] - BK.bucket(P, E, *par)[0]).min() > -1e-9
    return f"{n} channels scaled by hand values; three modes, three fingerprints"


def test_model_c():
    """Arm C: the land part of the weather cell behind its only recharge channel; the shuffled control is refused."""
    from src.models import hybrid_gnn as H
    rc = H.routed_v5_inputs("C", "main")
    cc = H.with_land_cover(rc, arm="C")
    t = pd.read_parquet(out_dir("main") / "land_cover_C.parquet").set_index("dst").loc[rc["codes"]]
    kc_c = pd.read_parquet(out_dir("main") / "land_cover_C_kc.parquet").reindex(pd.DatetimeIndex(rc["weeks"]))
    np.testing.assert_allclose(cc["rain_recharge_local"], rc["rain_recharge_local"] * (1 - t["sealed_share"].to_numpy())[:, None], rtol=1e-12)
    np.testing.assert_allclose(cc["ETP_recharge_local"], rc["ETP_recharge_local"] * kc_c[t["surface"]].to_numpy().T, rtol=1e-12)
    assert not np.asarray(rc["has_recharge_regional"]).any() and not np.asarray(rc["has_recharge_leakage"]).any()
    base = vars(H.build_parser().parse_args([])) | {"arm": "C"}
    none, own = (H.prepare(H.argparse.Namespace(**(base | {"land_cover": m})), verbose=False) for m in ("none", "own"))
    x0, x1 = none["data"]["X"], own["data"]["X"]
    assert {k for k in x0 if not np.array_equal(x0[k], x1[k])} == {"rain_recharge_local", "ETP_recharge_local"}
    assert none["fingerprint"] != own["fingerprint"] and own["config_args"].land_cover == "own"
    for bad in ({"arm": "C", "land_cover": "shuffled"}, {"arm": "B", "land_cover": "own"}):
        try:
            H.prepare(H.argparse.Namespace(**(base | bad)), verbose=False)
        except (SystemExit, ValueError):
            continue
        raise AssertionError(f"accepted: {bad}")
    return f"{len(t)} wells scaled by their cell's land part; two wrong uses refused"


if __name__ == "__main__":
    import sys
    only = sys.argv[1:]
    for i, f in enumerate((test_curves, test_map, test_donors, test_rule, test_export, test_cells, test_model, test_model_c), 1):
        if not only or f.__name__.removeprefix("test_") in only:
            print(f"  {i}. {f.__name__}: {f()}", flush=True)
    print("test_landcover: all checks passed" if not only else f"test_landcover: {' '.join(only)} passed")
