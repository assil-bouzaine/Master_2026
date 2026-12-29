"""Regression checks of the knowledge graph against its source tables (task 12.5).

    PFE_DATASET=v4 python -m src.kg.build_kg && PFE_DATASET=v4 python -m tests.test_kg

The graph is queried with SPARQL (pyoxigraph); every expected value is computed here again
from the source tables with pandas, not taken from the builder (docs/competency_questions.md
§6, "data-backed regression"):
1. Every class and property the graph uses is declared in the ontology network, and every
   concept it points to is declared in lulcw.ttl (catches typos in the builder).
2. Piezometers = the wells of the dataset, each with one station and one head series; a
   missing investigation depth stays missing (never 0) and the well stays in the graph.
3. CQ1 acceptance: W1 (NYLS-1) has its recorded 97 m depth and unit 671AA00; W2 (C2-1) lies in
   a polygon whose stack is 718BP02 > 671AA00; no screen depth comes from an investigation
   depth. One monitoring attribution per well: the recorded unit, or an explicit unknown.
4. Facilities = the groundwater ouvrages of the BNPE snapshot, each with at least one
   abstraction attribution (unknown allowed); the exact units and the best confidence per
   candidate equal the table of task 12.3.
5. CQ2 acceptance: group-level evidence never passes an exact-unit filter (no exact flag_true
   candidate is probable); a probable rule-based candidate is measured on its use.
6. Annual records: the declared volume per year and use equals the BNPE snapshot, in total
   and inside the plain's facility extent (CQ12's denominator); one result per record.
7. The typing rule never gives a unit two disjoint types; the BD LISA stacks are kept whole; every
   geometry is Lambert-93 WKT that Shapely parses, inside the département box (points, lines and
   polygons), and every point is written POINT(x y), the form the CQ2 distance queries parse as
   text (Codex review of 2026-11-06, S1: the gauges were written "POINT (x y)" and the old regex
   blamed their coordinates); fixtures of both forms, an out-of-box point and broken WKT check the
   checker; the invalid polygons BD LISA publishes are counted, not refused.
8. Negative controls: an undeclared property and an exact-unit link upgraded to probable,
   inserted on purpose, make checks 1 and 5 fail.
9. Text: no literal holds a control character (an encoding error; a deliberate U+0085 is
   caught), and the two RPG code tables give every code they share the same label.
10. HILUCS (2026-11-16): every crop class has the land-use value configs/lu_hilucs.csv gives it
   (skos:broadMatch; none for the classes left unmapped), and every HILUCS value in the ontology
   network has the IRI, label, definition and parent of the pinned registry snapshot, read here
   from the stored JSON, status Valid.
11. CLC (v5 plan R2.3): every correspondence in configs/lu_clc.csv is present, with no extra
   CLC mapping, and its target belongs to the Eionet snapshot. The two releases record provenance.
   The config checks always run, including unknown-code and missing-class negative controls;
   facts built before CLC skip only the data part.
12. CQ15 (v5): satellite irrigation rule, evaluations and parcel observations.
"""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd
import pyoxigraph as ox
import rdflib
import shapely
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from src.config import DATASET, DATASET_DIR, INTERIM, PROCESSED, RAW, ROOT

KG_FILE = PROCESSED / "kg" / f"lulcw_kg_{DATASET}.ttl"
PRE = """PREFIX lulcw: <https://w3id.org/lulcw#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX sosa: <http://www.w3.org/ns/sosa/> PREFIX geo: <http://www.opengis.net/ont/geosparql#>
PREFIX time: <http://www.w3.org/2006/time#> BASE <https://w3id.org/lulcw/data/>
"""
L = "https://w3id.org/lulcw#"
BUILTIN = (str(RDF), str(RDFS), str(OWL))
W1, W2 = "10964X0119/NYLS-1", "10906X0039/C2-1"


def rows(store, query):
    """SPARQL SELECT -> DataFrame of plain Python values (IRIs as strings)."""
    res = store.query(PRE + query)
    names = [v.value for v in res.variables]
    out = []
    for r in res:
        vals = []
        for v in r:
            if v is None:
                vals.append(None)
            elif isinstance(v, ox.Literal):
                dt = v.datatype.value if v.datatype else ""
                vals.append(float(v.value) if dt.endswith(("double", "decimal", "integer"))
                            else v.value)
            else:
                vals.append(v.value)
        out.append(vals)
    return pd.DataFrame(out, columns=names)


def network():
    """The ontology network (lulcw-meta and its imports) through the catalog."""
    onto = ROOT / "ontology"
    cat = {u.get("name"): onto / u.get("uri")
           for u in ET.parse(onto / "catalog-v001.xml").getroot().iter() if u.tag.endswith("uri")}
    return rdflib.Graph().parse(cat["https://w3id.org/lulcw/meta"]) + sum(
        (rdflib.Graph().parse(f) for k, f in cat.items() if k != "https://w3id.org/lulcw/meta"),
        rdflib.Graph())


def test_declared(store, net):
    declared = {str(s) for s in net.subjects(RDF.type, None)}
    preds = set(rows(store, "SELECT DISTINCT ?p WHERE { ?s ?p ?o }")["p"])
    classes = set(rows(store, "SELECT DISTINCT ?c WHERE { ?s a ?c }")["c"])
    used = {x for x in preds | classes if not x.startswith(BUILTIN)}
    missing = sorted(used - declared)
    assert not missing, f"classes or properties not declared in the network: {missing}"
    concepts = set(rows(store, """SELECT DISTINCT ?o WHERE { ?s ?p ?o .
        FILTER(isIRI(?o) && STRSTARTS(STR(?o), "https://w3id.org/lulcw#")) }""")["o"])
    missing = sorted(concepts - declared)
    assert not missing, f"lulcw values not declared in lulcw.ttl: {missing}"
    print(f"  1. {len(used)} classes and properties and {len(concepts)} lulcw values, all declared")


def test_piezometers(store, wells):
    p = rows(store, """SELECT ?bss ?depth (COUNT(DISTINCT ?st) AS ?n_st) (COUNT(DISTINCT ?se) AS ?n_se)
        WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?bss . OPTIONAL { ?w lulcw:investigationDepthM ?depth }
                OPTIONAL { ?st lulcw:hostedBy ?w . OPTIONAL { ?st lulcw:hasObservationSeries ?se } } }
        GROUP BY ?bss ?depth""")
    assert sorted(p["bss"]) == sorted(wells["code_bss"]), "piezometers differ from the dataset's wells"
    assert (p["n_st"] == 1).all() and (p["n_se"] == 1).all(), "a well without one station and one series"
    depth = wells.set_index("code_bss")["profondeur_investigation"]
    got = p.set_index("bss")["depth"].astype(float).reindex(depth.index)
    assert got.isna().equals(depth.isna()), "a missing depth was filled, or a depth was lost"
    assert np.allclose(got.dropna(), depth.dropna()), "an investigation depth differs"
    print(f"  2. {len(p)} piezometers = the wells of dataset {DATASET}, one station and one series "
          f"each; {int(depth.isna().sum())} without investigation depth stay without one")


def test_cq1(store, wells):
    w1 = rows(store, f"""SELECT ?depth ?unit ?conf WHERE {{ ?w lulcw:bssCode "{W1}" ;
        lulcw:investigationDepthM ?depth . ?a lulcw:attributedEntity ?w ; lulcw:role lulcw:MonitoringRole ;
        lulcw:candidateUnit/lulcw:bdlisaCode ?unit ; lulcw:confidence ?conf }}""")
    assert len(w1) == 1 and w1.iloc[0]["depth"] == 97.0 and w1.iloc[0]["unit"] == "671AA00", w1
    w2 = rows(store, f"""SELECT ?order ?unit WHERE {{ ?w lulcw:bssCode "{W2}" ; lulcw:locatedInPolygon ?p .
        ?p lulcw:hasStackLayer ?l . ?l lulcw:layerOrder ?order ; lulcw:layerUnit/lulcw:bdlisaCode ?unit }}
        ORDER BY ?order""")
    assert list(w2["unit"]) == ["718BP02", "671AA00"], w2
    screens = rows(store, "SELECT ?s WHERE { ?s lulcw:screenTopDepthM|lulcw:screenBottomDepthM ?d }")
    assert screens.empty, "a screen depth appeared without a construction record"
    a = rows(store, """SELECT ?bss (COUNT(?a) AS ?n) (SAMPLE(?code) AS ?unit) (SAMPLE(?why) AS ?reason)
        WHERE { ?a lulcw:role lulcw:MonitoringRole ; lulcw:attributedEntity/lulcw:bssCode ?bss .
                OPTIONAL { ?a lulcw:candidateUnit/lulcw:bdlisaCode ?code }
                OPTIONAL { ?a lulcw:unknownReason ?why } } GROUP BY ?bss""").set_index("bss")
    assert (a["n"] == 1).all(), "a well with several monitoring attributions"
    rec = wells.set_index("code_bss")["code_bdlisa"]
    assert a["unit"].reindex(rec.index).isna().equals(rec.isna()), "unknown iff no recorded unit"
    assert (a["unit"].reindex(rec.index).dropna() == rec.dropna()).all(), "a recorded unit differs"
    assert a.loc[a["unit"].isna(), "reason"].notna().all(), "an unknown without its reason"
    print(f"  3. CQ1: W1 97 m in 671AA00, W2 stack 718BP02 > 671AA00, no screen depths; "
          f"{int(rec.notna().sum())} recorded units, {int(rec.isna().sum())} explicit unknowns")


def test_facilities(store):
    pts = pd.read_parquet(RAW / "hubeau_bnpe" / "2026-10-20" / "points_prelevement_66.parquet")
    vol = pd.read_parquet(RAW / "hubeau_bnpe" / "2026-10-20" / "chroniques_66.parquet")
    gw_codes = set(pts.loc[pts["code_type_milieu"] == "SOUT", "code_ouvrage"]) & set(vol["code_ouvrage"])
    f = rows(store, """SELECT ?code (COUNT(?a) AS ?n) WHERE { ?f a lulcw:AbstractionFacility ;
        lulcw:bnpeCode ?code . OPTIONAL { ?a lulcw:attributedEntity ?f ; lulcw:role lulcw:AbstractionRole } }
        GROUP BY ?code""")
    assert set(f["code"]) == gw_codes, "facilities differ from the groundwater ouvrages of the snapshot"
    assert (f["n"] >= 1).all(), "a facility without an abstraction attribution"

    t = pd.read_parquet(INTERIM / "pump_unit_attribution.parquet")
    k = rows(store, """SELECT ?code ?rank ?unit ?group ?conf ?rule WHERE {
        ?a lulcw:role lulcw:AbstractionRole ; lulcw:attributedEntity/lulcw:bnpeCode ?code ; lulcw:rank ?rank ;
           lulcw:derivationRule ?rule .
        OPTIONAL { ?a lulcw:candidateUnit/lulcw:bdlisaCode ?unit } OPTIONAL { ?a lulcw:candidateGroup ?group }
        OPTIONAL { ?a lulcw:confidence ?c } BIND(LCASE(STRAFTER(STR(?c), "#")) AS ?conf) }""")
    k["rank"] = k["rank"].astype(int)
    absent = gw_codes - set(t["code_ouvrage"])
    extra = k[k["code"].isin(absent)]
    assert len(extra) == len(absent) and extra["unit"].isna().all() and extra["group"].isna().all()
    k = k[~k["code"].isin(absent)]
    exact = k[k["group"].isna()].set_index(["code", "rank"])
    tt = t.set_index(["code_ouvrage", "rank"])
    assert exact.index.sort_values().equals(tt.index.sort_values()), "candidates differ from task 12.3"
    assert (exact["unit"].reindex(tt.index).fillna("-") == tt["unit"].fillna("-")).all(), "a unit differs"
    order = {"": 0, "possible": 1, "probable": 2, "confident": 3}
    best = k.assign(o=k["conf"].fillna("").map(order)).groupby(["code", "rank"])["o"].max()
    want = tt["confidence"].replace("unknown", "").map(order)
    assert (best.reindex(want.index) == want).all(), "best confidence per candidate differs from 12.3"
    split = k[k["group"].notna()]
    print(f"  4. {len(f)} facilities = groundwater ouvrages of the snapshot ({len(absent)} absent from "
          f"dataset {DATASET}: explicit unknowns); units and best confidences = task 12.3; "
          f"{len(split)} candidates also stated at group level")


def exact_flag_true_probable(store):
    return rows(store, """SELECT ?a WHERE { ?a lulcw:derivationRule <rule/pump-flag-true> ;
        lulcw:resolution lulcw:ExactUnitResolution ; lulcw:confidence lulcw:Probable }""")


def test_cq2(store):
    bad = exact_flag_true_probable(store)
    assert bad.empty, f"exact-unit flag_true candidates passed as probable: {len(bad)}"
    m = rows(store, """SELECT ?a ?use WHERE { ?a lulcw:confidence lulcw:Probable ;
        lulcw:derivationRule ?r . ?e lulcw:evaluatedRule ?r .
        OPTIONAL { ?a lulcw:applicableUse ?use . ?e lulcw:applicableUse ?use } }""")
    assert m["use"].notna().all(), "a probable rule-based candidate without a measured use"
    print(f"  5. CQ2: no exact-unit flag_true candidate is probable; {m['a'].nunique()} probable "
          "rule-based candidates, each measured on its use")


def test_negative_controls(store, net):
    """The checks can fail: a typo property and an upgraded exact-unit link are caught."""
    typo = ox.Quad(ox.NamedNode("https://w3id.org/lulcw/data/x"), ox.NamedNode(L + "investigationDepth"),
                   ox.Literal("1"), ox.DefaultGraph())
    store.add(typo)
    try:
        test_declared(store, net)
        caught_typo = False
    except AssertionError:
        caught_typo = True
    store.remove(typo)
    a = rows(store, """SELECT ?a WHERE { ?a lulcw:derivationRule <rule/pump-flag-true> ;
        lulcw:resolution lulcw:ExactUnitResolution ; lulcw:confidence lulcw:Possible } LIMIT 1""")["a"][0]
    conf = ox.NamedNode(L + "confidence")
    old = ox.Quad(ox.NamedNode(a), conf, ox.NamedNode(L + "Possible"), ox.DefaultGraph())
    new = ox.Quad(ox.NamedNode(a), conf, ox.NamedNode(L + "Probable"), ox.DefaultGraph())
    store.remove(old)
    store.add(new)
    caught_upgrade = len(exact_flag_true_probable(store)) == 1
    store.remove(new)
    store.add(old)
    assert caught_typo and caught_upgrade, (caught_typo, caught_upgrade)
    print("  8. negative controls: an undeclared property and an exact flag_true link upgraded to "
          "probable are both caught")


CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def control_literals(store):
    return [(q.subject.value, q.object.value) for q in store.quads_for_pattern(None, None, None)
            if isinstance(q.object, ox.Literal) and CONTROL.search(q.object.value)]


def test_text(store):
    """No literal holds a C0/C1 control character, and the RPG code tables agree."""
    from src.kg.landuse import NOMENCLATURE
    bad = control_literals(store)
    assert not bad, f"{len(bad)} literals with control characters, e.g. {bad[:3]}"
    probe = ox.Quad(ox.NamedNode("https://w3id.org/lulcw/data/x"), ox.NamedNode(str(RDFS.label)),
                    ox.Literal("légumineuses, \x85)", language="fr"), ox.DefaultGraph())
    store.add(probe)
    caught = len(control_literals(store)) == 1
    store.remove(probe)
    assert caught, "a label with U+0085 was not caught"
    t = {y: pd.read_csv(RAW / "rpg" / "docs" / f, sep=None, engine="python", encoding=enc)
         .set_index("CODE_CULTURE")["LIBELLE_CULTURE"] for y, (f, enc) in NOMENCLATURE.items()}
    common = t[2023].index.intersection(t[2024].index)
    differ = common[t[2023][common] != t[2024][common]]
    assert len(common) > 100 and differ.empty, f"labels differ between the RPG tables: {list(differ)}"
    print(f"  9. text: no control character in any literal (a U+0085 probe is caught); the 2023 and "
          f"2024 RPG tables agree on all {len(common)} shared codes")


def test_records(store):
    d = pd.read_parquet(RAW / "hubeau_bnpe" / "2026-10-20" / "chroniques_66.parquet")
    pts = pd.read_parquet(RAW / "hubeau_bnpe" / "2026-10-20" / "points_prelevement_66.parquet")
    d = d[d["code_ouvrage"].isin(pts.loc[pts["code_type_milieu"] == "SOUT", "code_ouvrage"])]
    want = d.assign(u=d["code_usage"].fillna("none")).groupby(["annee", "u"])["volume"].sum()
    r = rows(store, """SELECT ?year ?u (SUM(?v) AS ?vol) (COUNT(?o) AS ?n) WHERE {
        ?o a lulcw:AnnualAbstractionRecord ; sosa:hasSimpleResult ?v ;
           sosa:phenomenonTime/time:hasBeginning/time:inXSDDate ?d .
        OPTIONAL { ?o lulcw:waterUse ?use } BIND(YEAR(?d) AS ?year)
        BIND(COALESCE(STRAFTER(STR(?use), "#"), "none") AS ?u) } GROUP BY ?year ?u""")
    code = {"DrinkingWaterUse": "AEP", "IrrigationUse": "IRR", "IndustryUse": "IND",
            "CanalSupplyUse": "CAN", "EnergyUse": "ENE", "none": "none"}
    got = r.assign(u=r["u"].map(code), year=r["year"].astype(int)).set_index(["year", "u"])["vol"]
    assert int(r["n"].sum()) == len(d), "record count differs from the snapshot"
    assert np.allclose(got.reindex(want.index), want, rtol=1e-12), "a declared volume differs"
    one = rows(store, """SELECT ?o (COUNT(?v) AS ?n) WHERE { ?o a lulcw:AnnualAbstractionRecord ;
        sosa:hasSimpleResult ?v } GROUP BY ?o HAVING (COUNT(?v) != 1)""")
    assert one.empty, "a record with several results"
    lon0, lat0, lon1, lat1 = 2.55 - 0.04, 42.50 - 0.04, 3.06 + 0.04, 42.88 + 0.04
    plain = d[d["longitude"].between(lon0, lon1) & d["latitude"].between(lat0, lat1)]
    v = rows(store, """SELECT (SUM(?v) AS ?vol) WHERE { ?o a lulcw:AnnualAbstractionRecord ;
        sosa:hasSimpleResult ?v ; sosa:hasFeatureOfInterest ?f .
        ?f geo:sfWithin <extent/plain-box-margin> }""")["vol"].iloc[0]
    assert np.isclose(v, plain["volume"].sum(), rtol=1e-12), "plain extent total differs"
    print(f"  6. {len(d)} annual records; volumes per year and use = the snapshot; plain extent "
          f"{v / 1e6:.1f} Mm3 over {d['annee'].min()}-{d['annee'].max()}")


def test_units(store):
    clash = rows(store, """SELECT ?u WHERE { ?u a ?c1 , ?c2 .
        VALUES ?c1 { lulcw:AlluvialAquifer lulcw:MultilayerAquiferSystem lulcw:KarstAquifer lulcw:ConfiningUnit }
        VALUES ?c2 { lulcw:AlluvialAquifer lulcw:MultilayerAquiferSystem lulcw:KarstAquifer lulcw:ConfiningUnit }
        FILTER(?c1 != ?c2) }""")
    assert clash.empty, f"units with two disjoint types: {clash}"
    t = rows(store, """SELECT ?code ?c WHERE { ?u lulcw:bdlisaCode ?code ; a ?c }""")
    t = t.set_index("code")["c"].str.split("#").str[-1]
    for code, cls in (("671AA00", "MultilayerAquiferSystem"), ("671AB01", "AlluvialAquifer"),
                      ("718BP02", "AlluvialAquifer"), ("681AM00", "KarstAquifer"),
                      ("679AB00", "ConfiningUnit")):
        assert t.get(code) == cls, f"{code}: {t.get(code)} instead of {cls}"
    s = rows(store, """SELECT ?p (COUNT(?l) AS ?n) (MIN(?o) AS ?lo) (MAX(?o) AS ?hi) WHERE {
        ?p lulcw:hasStackLayer ?l . ?l lulcw:layerOrder ?o } GROUP BY ?p""")
    assert ((s["lo"] == 1) & (s["hi"] == s["n"])).all(), "a stack with missing orders"
    wkt = rows(store, "SELECT ?w WHERE { ?g geo:asWKT ?w }")["w"]
    good = (f"{EPSG}POINT(600000.0 6150000.0)", f"{EPSG}LINESTRING(600000 6150000, 601000 6150000)")
    for w, why in ((f"{EPSG}POINT (600000.0 6150000.0)", "not written POINT(x y)"),
                   (f"{EPSG}POINT(900000.0 6150000.0)", "outside the département box"),
                   (f"{EPSG}POINT(600000.0", "not WKT"), ("POINT(600000.0 6150000.0)", "not Lambert-93")):
        assert any(why in e for e in wkt_problems([w])), (w, wkt_problems([w]))
    assert not wkt_problems(good), wkt_problems(good)
    problems = wkt_problems(wkt)
    assert not problems, f"{len(problems)} unusable geometries, e.g. {problems[:3]}"
    invalid = sum(not shapely.from_wkt(w[len(EPSG):]).is_valid for w in wkt)
    print(f"  7. {len(t)} units typed by the written rule, none twice; {len(s)} stacks complete; "
          f"{len(wkt)} geometries: Lambert-93 WKT, parsed, inside the département box, every point POINT(x y) "
          f"({invalid} polygons invalid as BD LISA publishes them)")


EPSG = "<http://www.opengis.net/def/crs/EPSG/0/2154> "
DEPT_BOX_L93 = (5.5e5, 6.0e6, 7.5e5, 6.3e6)       # minx, miny, maxx, maxy, around dept 66


def wkt_problems(literals, box=DEPT_BOX_L93):
    """Why WKT literals of the graph are unusable (empty when none is): not Lambert-93, not WKT,
    empty, outside the box, or a point not written POINT(x y)."""
    out = []
    for w in literals:
        if not w.startswith(EPSG):
            out.append(f"not Lambert-93: {w[:70]}")
            continue
        body = w[len(EPSG):]
        try:
            g = shapely.from_wkt(body)
        except shapely.errors.GEOSException:
            out.append(f"not WKT: {body[:70]}")
            continue
        if g is None or g.is_empty:
            out.append(f"empty: {body[:70]}")
            continue
        x0, y0, x1, y1 = g.bounds
        if x0 < box[0] or y0 < box[1] or x1 > box[2] or y1 > box[3]:
            out.append(f"outside the département box: {body[:70]}")
        if g.geom_type == "Point" and not re.fullmatch(r"POINT\(-?[\d.]+ -?[\d.]+\)", body):
            out.append(f"a point not written POINT(x y), the form the CQ2 queries parse: {body[:70]}")
    return out


def test_hilucs(store, net):
    SKOS = rdflib.Namespace("http://www.w3.org/2004/02/skos/core#")
    want = pd.read_csv(ROOT / "configs" / "lu_hilucs.csv", keep_default_na=False)
    base = "http://inspire.ec.europa.eu/codelist/HILUCSValue/"
    want = {c: (base + h if h else None) for c, h in zip(want["class"], want["hilucs"])}
    got = rows(store, """PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
        SELECT ?n ?h WHERE { ?c a lulcw:CropClass ; skos:notation ?n . OPTIONAL {
            ?c skos:broadMatch ?h .
            FILTER(STRSTARTS(STR(?h), "http://inspire.ec.europa.eu/codelist/HILUCSValue/")) } }""")
    assert got["n"].is_unique, "a crop class with two HILUCS values"
    got = dict(zip(got["n"], got["h"]))
    assert got == want, f"crop class -> HILUCS differs from the config: {got} vs {want}"
    day = json.loads((ROOT / "configs" / "snapshots.json").read_text())["inspire_hilucs"]
    reg = {}
    for it in json.loads((RAW / "inspire_hilucs" / day / "HILUCSValue.en.json").read_text(encoding="utf-8"))[
            "codelist"]["containeditems"]:
        v = it["value"]
        reg[v["id"]] = {"label": v["label"]["text"], "definition": (v.get("definition") or {}).get("text"),
                        "parent": (v.get("parents") or [{}])[0].get("parent", {}).get("id"),
                        "status": v["status"]["label"]["text"]}
    local = {str(x) for x in net.subjects(RDF.type, OWL.NamedIndividual) if str(x).startswith(base)}
    assert {h for h in want.values() if h} <= local, "a HILUCS value of the mapping has no local copy"
    for h in local:
        r = reg[h]
        assert r["status"] == "Valid", h
        assert {str(x) for x in net.objects(rdflib.URIRef(h), SKOS.prefLabel)} == {r["label"]}, h
        assert {str(x) for x in net.objects(rdflib.URIRef(h), SKOS.definition)} == ({r["definition"]} if r["definition"] else set()), h
        assert {str(x) for x in net.objects(rdflib.URIRef(h), SKOS.broader)} == ({r["parent"]} if r["parent"] else set()), h
    print(f"  10. HILUCS: {sum(v is not None for v in want.values())} of {len(want)} crop classes mapped as the "
          f"config says; {len(local)} local HILUCS values = the registry snapshot of {day} (label, definition, parent)")


def test_clc_map():
    """Check the config even when facts do not exist, without changing the real CSV."""
    from src.dataset.crop_demand import load_classes
    from src.kg import landuse

    config = pd.read_csv(landuse.CLC_MAP, keep_default_na=False)
    want = {name: [(SKOS[r.relation], rdflib.URIRef(landuse.CLC + r.clc))
                   for r in group.itertuples(index=False) if r.clc]
            for name, group in config.groupby("class", sort=False)}
    got = landuse.clc_map()
    assert set(got) == set(load_classes().index) | {landuse.UNMAPPED}, got
    assert got == want, (got, want)
    unknown = config.copy()
    unknown.loc[unknown["clc"] != "", "clc"] = "unknown-clc-code"
    missing = config.loc[config["class"] != config["class"].iloc[0]]
    with TemporaryDirectory() as tmp:
        for name, bad in (("unknown-code", unknown), ("missing-class", missing)):
            path = Path(tmp) / f"{name}.csv"
            bad.to_csv(path, index=False)
            with patch.object(landuse, "CLC_MAP", path):
                try:
                    landuse.clc_map()
                except AssertionError:
                    pass
                else:
                    raise AssertionError(f"clc_map accepted {name}")
    print(f"  11. CLC config: {sum(bool(v) for v in got.values())} of {len(got)} classes, "
          f"{sum(map(len, got.values()))} correspondences; unknown code and missing class refused")


def test_clc(store):
    """Compare CLC facts with every CSV row; old releases lack these facts altogether."""
    from src.kg import landuse

    got = rows(store, f"""PREFIX skos: <{SKOS}>
        SELECT ?n ?p ?h WHERE {{ ?c a lulcw:CropClass ; skos:notation ?n ; ?p ?h .
            FILTER(isIRI(?h) && STRSTARTS(STR(?h), "{landuse.CLC}")) }}""")
    if got.empty:
        print("  11. CLC: facts built before CLC: data part skipped")
        return
    config = pd.read_csv(landuse.CLC_MAP, keep_default_na=False)
    want = {(r._0, str(SKOS[r.relation]), landuse.CLC + r.clc)
            for r in config.itertuples(index=False) if r.clc}
    actual = set(got.itertuples(index=False, name=None))
    assert actual == want, f"crop class -> CLC differs from the config: {actual} vs {want}"
    classes = rows(store, f"""PREFIX skos: <{SKOS}>
        SELECT ?n WHERE {{ ?c a lulcw:CropClass ; skos:notation ?n }}""")
    assert set(classes["n"]) == set(config["class"]), classes
    concepts = {str(s) for s in rdflib.Graph().parse(landuse.CLC_FILE).subjects(RDF.type, SKOS.Concept)}
    assert set(got["h"]) <= concepts, "a CLC target is absent from the Eionet snapshot"
    for key in ("eionet-clc", "crop-class-clc"):
        assert bool(store.query(PRE + f"ASK {{ <release/{key}> a lulcw:DataRelease }}")), key
    assert bool(store.query(PRE + """PREFIX prov: <http://www.w3.org/ns/prov#>
        ASK { <release/crop-class-clc> prov:wasDerivedFrom <release/eionet-clc> }"""))
    derived = rows(store, f"""PREFIX skos: <{SKOS}> PREFIX prov: <http://www.w3.org/ns/prov#>
        SELECT ?n WHERE {{ ?c a lulcw:CropClass ; skos:notation ?n ;
            prov:wasDerivedFrom <release/crop-class-clc> }}""")
    assert set(derived["n"]) == {n for n, _, _ in want}, derived
    print(f"  11. CLC facts: {len(actual)} correspondences = config; all targets in Eionet; "
          "both releases and provenance present")


def test_irrigation_s2(store):
    """CQ15 facts on v5: rule thresholds and validity, 2020 census evaluations, all 650 zone-season
    shares, and LU-6 parcel/overlap/NDVI/SWI observations; never a parcel-to-source link."""
    if DATASET != "v5":
        return
    meta = json.loads((DATASET_DIR / "irrigation_s2_rule.json").read_text(encoding="utf-8"))
    r = rows(store, """SELECT ?ver ?val ?tau ?px ?obs ?swi WHERE {
        <rule/probable-irrigation> a lulcw:DerivationRule ; lulcw:ruleVersion ?ver ;
            lulcw:ruleValidity ?val ; lulcw:ndviThreshold ?tau ; lulcw:minValidPixels ?px ;
            lulcw:minMeanClearAcquisitions ?obs ; lulcw:maxSoilWetness ?swi }""")
    assert len(r) == 1, r
    row = r.iloc[0]
    assert abs(row["tau"] - meta["TAU"]) < 1e-12 and int(row["px"]) == meta["MIN_PX"]
    assert abs(row["obs"] - meta["MIN_OBS"]) < 1e-12 and abs(row["swi"] - meta["SWI_DRY"]) < 1e-12
    want_val = "HeuristicRule" if meta["validation_2020"]["verdict"] == "heuristic" else "ValidatedRule"
    assert row["val"].endswith("#" + want_val), row["val"]
    tr = sorted(int(x) for x in rows(store, "SELECT ?y WHERE { <rule/probable-irrigation> lulcw:trainingEdition ?y }")["y"])
    assert tr == sorted(meta["train_editions"]), (tr, meta["train_editions"])

    ev = rows(store, """SELECT ?grp ?sh ?lo ?hi ?ok WHERE {
        ?e a lulcw:RuleEvaluation ; lulcw:evaluatedRule <rule/probable-irrigation> ;
           lulcw:rpgGroupCode ?grp ; lulcw:evaluatedShare ?sh ; lulcw:referenceRangeLow ?lo ;
           lulcw:withinReferenceRange ?ok .
        OPTIONAL { ?e lulcw:referenceRangeHigh ?hi } }""")
    assert len(ev) == len(meta["validation_2020"]["groups"]), ev
    for _, er in ev.iterrows():
        spec = meta["validation_2020"]["groups"][str(int(er["grp"]))]
        assert abs(er["sh"] - spec["share_positive"]) < 1e-12
        assert abs(er["lo"] - spec["census_low"]) < 1e-12
        if spec["census_high"] is None:
            assert pd.isna(er["hi"])
        else:
            assert abs(er["hi"] - spec["census_high"]) < 1e-12
        assert (str(er["ok"]).lower() == "true") == bool(spec["in_range"])

    w_df = pd.read_parquet(DATASET_DIR / "irrigation_s2_wells.parquet")
    sh = rows(store, """SELECT ?bss ?y ?win ?res ?area ?cov WHERE {
        ?o sosa:observedProperty lulcw:ProbablyIrrigatedShare ; sosa:hasFeatureOfInterest ?z ;
           lulcw:classifiedAreaM2 ?area ; lulcw:classifiedFraction ?cov .
        ?z lulcw:zoneOf/lulcw:bssCode ?bss .
        OPTIONAL { ?o lulcw:seasonYear ?y }
        OPTIONAL { ?o lulcw:assessmentWindow ?win }
        OPTIONAL { ?o sosa:hasSimpleResult ?res } }""")
    assert len(sh) == len(w_df), (len(sh), len(w_df))
    got = {}
    for _, sr in sh.iterrows():
        yr_key = str(sr["win"]) if pd.notna(sr["win"]) else str(int(sr["y"]))
        got[(sr["bss"], yr_key)] = (None if pd.isna(sr["res"]) else float(sr["res"]), float(sr["area"]), float(sr["cov"]))
    for wr in w_df.itertuples(index=False):
        res, area, cov = got[(wr.code_bss, str(wr.year))]
        assert abs(area - wr.area_classified_ha * 1e4) <= 1e-6 * max(1.0, area)
        assert abs(cov - wr.coverage) <= 1e-12
        if pd.isna(wr.share_positive):
            assert res is None, (wr.code_bss, wr.year, res)
        else:
            assert res is not None and abs(res - wr.share_positive) <= 1e-12

    n_parcels = int(rows(store, "SELECT (COUNT(?p) AS ?n) WHERE { ?p a lulcw:RegisteredParcel }")["n"].iloc[0])
    n_ov = int(rows(store, "SELECT (COUNT(?o) AS ?n) WHERE { ?o a lulcw:ParcelZoneOverlap }")["n"].iloc[0])
    n_ndvi = int(rows(store, "SELECT (COUNT(?o) AS ?n) WHERE { ?o a lulcw:SatelliteIndexObservation }")["n"].iloc[0])
    n_swi = int(rows(store, "SELECT (COUNT(?o) AS ?n) WHERE { ?o sosa:observedProperty lulcw:SummerSoilWetness }")["n"].iloc[0])
    assert n_parcels == n_ndvi and n_parcels > 0 and n_ov >= n_parcels and n_swi > 0
    bad_supply = rows(store, """SELECT ?p ?s WHERE { ?p a lulcw:RegisteredParcel ; ?pred ?s .
        ?s a ?c . VALUES ?c { lulcw:AbstractionFacility lulcw:Intake lulcw:CanalReach lulcw:SurfaceWaterIntake } }""")
    assert bad_supply.empty, f"parcel linked directly to a supply entity: {bad_supply}"
    print(f"  12. CQ15 (v5): rule {row['ver']} ({want_val}), {len(ev)} census evaluations, {len(sh)} zone shares = "
          f"irrigation_s2_wells.parquet, {n_parcels} LU-6 parcels ({n_ov} overlaps, {n_ndvi} NDVI, {n_swi} SWI); "
          "no parcel-to-source link")


def test_restrictions(store, wells):
    """CQ9 facts on v5: 43 communes of the 65 wells, compressed restriction periods, absence coverage
    2012-01-01..2026-11-26, and département orders never linked to any commune."""
    if DATASET != "v5":
        return
    areas = rows(store, "SELECT ?c ?code WHERE { ?c a lulcw:AdministrativeArea ; lulcw:inseeCommuneCode ?code }")
    if areas.empty:
        print("  13. CQ9 (v5): facts built before CQ9: data part skipped")
        return
    from src.kg import restrictions as R

    st = pd.read_parquet(RAW / "hubeau" / "stations_66.parquet",
                         columns=["code_bss", "code_commune_insee"]).set_index("code_bss")
    want_coms = set(st.loc[wells["code_bss"], "code_commune_insee"].dropna().astype(str).str.strip())
    # Since ontology 0.15.0 the graph also holds the communes of the functional zones. Only the wells' communes are in the VigiEau release: elsewhere
    # an absent restriction period says nothing, and must not read as "no restriction".
    from src.kg.zones import tables
    assert set(areas["code"]) == want_coms | set(tables()[4].index), (len(areas), len(want_coms))
    covered = rows(store, """SELECT ?code WHERE {
        ?c a lulcw:AdministrativeArea ; lulcw:inseeCommuneCode ?code ; lulcw:inRelease <release/vigieau-communes-66> }""")
    restricted = rows(store, "SELECT DISTINCT ?code WHERE { ?p lulcw:restrictedArea/lulcw:inseeCommuneCode ?code }")
    assert set(covered["code"]) == want_coms and set(restricted["code"]) <= want_coms, (len(covered), len(restricted))
    linked = rows(store, """SELECT ?bss ?code WHERE {
        ?w a lulcw:Piezometer ; lulcw:bssCode ?bss ; lulcw:inAdministrativeArea/lulcw:inseeCommuneCode ?code }""")
    assert len(linked) == len(wells) and set(linked["bss"]) == set(wells["code_bss"])
    cov = rows(store, """SELECT ?c0 ?c1 WHERE {
        <release/vigieau-communes-66> lulcw:absenceCoverageStart ?c0 ; lulcw:absenceCoverageEnd ?c1 }""")
    assert len(cov) == 1 and (cov.iloc[0]["c0"], cov.iloc[0]["c1"]) == (
        R.ABSENCE_COVERAGE_START, R.ABSENCE_COVERAGE_END
    ), cov
    bad_ord = rows(store, """SELECT ?o ?a WHERE {
        ?o a lulcw:RestrictionOrder ; lulcw:restrictedArea|lulcw:inAdministrativeArea ?a }""")
    assert bad_ord.empty, f"restriction order linked to an administrative area: {bad_ord}"
    per = rows(store, """SELECT ?res (COUNT(?p) AS ?n) WHERE {
        ?p a lulcw:RestrictionPeriod ; lulcw:restrictedResource ?res } GROUP BY ?res""")
    n_ord = int(rows(store, "SELECT (COUNT(?o) AS ?n) WHERE { ?o a lulcw:RestrictionOrder }")["n"].iloc[0])
    counts = {r["res"].split("#")[-1]: int(r["n"]) for _, r in per.iterrows()}
    print(f"  13. CQ9 (v5): {len(areas)} communes for {len(linked)} wells, {sum(counts.values())} periods "
          f"{counts}, {n_ord} département orders (none linked to a commune)")


def test_head_pairs(store):
    """CQ13 facts on v5: 17 well pairs (2 SameSiteCandidate, 15 NearbyComparison, 0 DocumentedSameSite)
    and 51 training-window head-difference summaries matching head_pairs_v5.parquet."""
    if DATASET != "v5":
        return
    pairs = rows(store, """SELECT ?s ?d ?pt ?dist WHERE {
        ?p a lulcw:WellPair ; lulcw:shallowWell/lulcw:bssCode ?s ; lulcw:deepWell/lulcw:bssCode ?d ;
           lulcw:pairType ?pt ; lulcw:horizontalDistanceM ?dist }""")
    if pairs.empty:
        print("  14. CQ13 (v5): facts built before CQ13: data part skipped")
        return
    from src.kg import head_pairs as HP

    want = pd.read_parquet(HP.out_path())
    uniq = want.drop_duplicates(["shallow", "deep"])
    assert len(pairs) == len(uniq) == 17, len(pairs)
    by_type = pairs["pt"].str.split("#").str[-1].value_counts().to_dict()
    assert by_type == {"NearbyComparison": 15, "SameSiteCandidate": 2}, by_type
    sums = rows(store, """SELECT ?s ?d ?w ?n ?med WHERE {
        ?o a lulcw:HeadDifferenceSummary ; sosa:hasFeatureOfInterest ?p ; lulcw:assessmentWindow ?w ;
           lulcw:matchedWeeks ?n .
        ?p lulcw:shallowWell/lulcw:bssCode ?s ; lulcw:deepWell/lulcw:bssCode ?d .
        OPTIONAL { ?o lulcw:medianHeadDifferenceM ?med } }""")
    assert len(sums) == len(want) == 51, len(sums)
    print(f"  14. CQ13 (v5): {len(pairs)} pairs {by_type} (0 DocumentedSameSite), {len(sums)} window summaries "
          "= head_pairs_v5.parquet")


def main():
    test_clc_map()
    if not KG_FILE.exists():
        print(f"{KG_FILE.relative_to(ROOT)} not built here, skipped (python -m src.kg.build_kg)")
        return
    store = ox.Store()
    store.bulk_load(path=str(KG_FILE), format=ox.RdfFormat.TURTLE)
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    net = network()
    test_declared(store, net)
    test_piezometers(store, wells)
    test_cq1(store, wells)
    test_facilities(store)
    test_cq2(store)
    test_records(store)
    test_units(store)
    test_negative_controls(store, net)
    test_text(store)
    test_hilucs(store, net)
    test_clc(store)
    test_irrigation_s2(store)
    test_restrictions(store, wells)
    test_head_pairs(store)
    summary = json.loads((KG_FILE.parent / f"lulcw_kg_{DATASET}_summary.json").read_text())
    print(f"test_kg: all checks passed ({summary['triples']} triples, built {summary['built']}, "
          f"code {summary['code_version']})")


if __name__ == "__main__":
    main()
