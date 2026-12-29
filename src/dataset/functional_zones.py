"""Rain recharge per 1 km square and declared pumping per commune, behind the functional water-use zones (plan v3 §9 item 19).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c .venv/bin/python -m src.dataset.functional_zones

  soil_recharge()   mm per week that exceed the soil's capacity: the evaporation formula of the model's bucket, no percolation
  outcrops()        outcrop of the four aquifers of the plain (BD LISA, order 1), dissolved per aquifer, without lagoons, lakes and marshes
  squares()         1 km squares of the plain with their aquifer, outcrop share, sealed share and recharge with three soils
  communes()        communes with at least half their territory on those outcrops: recharge of the outcrop, declared groundwater volume

Descriptive only: no model reads these tables. They are the measured facts; the rules that name the zones live in the ontology, and
classify() below is the independent pandas version the tests compare them with.
"""
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from src.analysis.bdlisa_profile import GROUPS, group_of, load_tables, plain_box_l93
from src.config import DATASET_DIR, INTERIM
from src.dataset import land_cover as LC
from src.ingest import communes as CO

AQUIFERS = {name: prefix for prefix, (name, _) in GROUPS.items()}
SOILS_MM = (100, 50, 150)                  # the first is the main one
YEARS = (2005, 2024)
PUMP_YEARS = (2020, 2024)
SIDE_M = 1000
MIN_OUTCROP = 0.5
MIN_SQUARES = 12
TOP_SHARE = 1 / 3
WET = ("4", "5")                           # CORINE wetlands and water bodies: groundwater leaves there, rain does not enter
SQUARES = INTERIM / "functional_zones_squares.parquet"
COMMUNES = INTERIM / "functional_zones_communes.parquet"


def soil_recharge(rain, etp, capacity):
    """Water in excess of the soil's capacity, week x place (mm). ``rain`` and ``etp`` as the soil receives and loses them."""
    out, s = np.empty_like(rain), np.full(rain.shape[1], capacity / 2)
    for t in range(len(rain)):
        s = (s + rain[t]) * np.exp(-etp[t] / capacity)
        out[t] = np.maximum(s - capacity, 0.0)
        s = np.minimum(s, capacity)
    return out


def outcrops():
    """Aquifer name -> its outcrop (one geometry)."""
    _, pile, poly = load_tables()
    top = pile[pile["OrdRelatif"] == 1].drop_duplicates("CodePoly").set_index("CodePoly")["CodeEH"]
    aq = poly["codepoly"].map(top).map(group_of)
    land = LC.corine()
    wet = shapely.union_all(land.geometry[land["clc"].str.startswith(WET)].to_numpy())
    return {a: shapely.difference(shapely.union_all(poly.geometry[aq == a].make_valid().to_numpy()), wet) for a in AQUIFERS}


def recharge_of(geoms):
    """Mean yearly rain recharge (mm, one column per soil), sealed share and weather cell of each geometry."""
    from src.kg.forcing import grid
    cells = grid()
    i, j, _, a = LC._intersections(np.asarray(geoms, dtype=object).copy(), cells.geometry.to_numpy())
    most = pd.DataFrame({"g": i, "cell": cells["cell_id"].to_numpy()[j], "a": a}).sort_values("a").drop_duplicates("g", keep="last")
    cell = most.set_index("g")["cell"].reindex(range(len(geoms)))
    assert cell.notna().all(), "a place outside the weather cells"
    areas = LC.cover_areas(geoms)
    share = areas.pivot(index="geom", columns="cover", values="m2").reindex(range(len(geoms))).fillna(0.0)
    share = share.div(share.sum(axis=1), axis=0)
    # one more year first, so that the soil's starting state is forgotten
    w = pd.read_parquet(DATASET_DIR / "forcing_weekly.parquet", columns=["cell_id", "week", "rain", "ETP"])
    w = w[w["week"].dt.year.between(YEARS[0] - 1, YEARS[1])]
    rain, etp = (w.pivot(index="week", columns="cell_id", values=v) for v in ("rain", "ETP"))
    assert not rain.isna().any().any() and not etp.isna().any().any()
    f = (share @ LC.sealed()[share.columns]).to_numpy()
    k = (LC.curves(rain.index)[share.columns] @ share.T).to_numpy()
    p = rain[cell].to_numpy() * (1 - f)
    e = etp[cell].to_numpy() * k
    keep = rain.index.year >= YEARS[0]
    n = YEARS[1] - YEARS[0] + 1
    out = pd.DataFrame({f"recharge_{c}": soil_recharge(p, e, c)[keep].sum(axis=0) / n for c in SOILS_MM})
    return out.assign(sealed=f, cell_id=cell.to_numpy(), rain=rain[cell].to_numpy()[keep].sum(axis=0) / n)


def squares(aquifers, territory):
    """The 1 km squares of the study area. ``territory``: the département."""
    box = plain_box_l93().iloc[0]
    x0, y0, x1, y1 = (np.array(box.bounds) // SIDE_M).astype(int)
    xy = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    g = gpd.GeoDataFrame({"square": [f"{x}_{y}" for x, y in xy]},
                         geometry=[shapely.box(x * SIDE_M, y * SIDE_M, (x + 1) * SIDE_M, (y + 1) * SIDE_M) for x, y in xy], crs=box_crs())
    study = shapely.intersection(box, territory)
    shapely.prepare(study)
    g = g[shapely.intersects(study, g.geometry.to_numpy())].reset_index(drop=True)
    part = {a: shapely.intersection(shapely.intersection(g.geometry.to_numpy(), study), o) for a, o in aquifers.items()}
    m2 = pd.DataFrame({a: shapely.area(p) for a, p in part.items()})
    keep = m2.sum(axis=1) >= MIN_OUTCROP * SIDE_M ** 2
    g, m2 = g[keep], m2[keep]
    g["aquifer"] = m2.idxmax(axis=1)
    g["outcrop_m2"] = m2.max(axis=1)
    geoms = [part[a][i] for i, a in g["aquifer"].items()]
    return pd.concat([g.reset_index(drop=True), recharge_of(geoms)], axis=1)


def box_crs():
    from src.config import CRS_L93
    return CRS_L93


def declared():
    """Declared groundwater volume per commune, m³ a year (mean of PUMP_YEARS), by use, with the imputed part."""
    pts = pd.read_parquet(DATASET_DIR / "pumping_points.parquet")
    pts = pts[pts["source"] == "groundwater"]
    from src.config import RAW
    ch = pd.read_parquet(RAW / "hubeau_bnpe" / "2026-10-20" / "chroniques_66.parquet", columns=["code_ouvrage", "code_commune_insee"])
    insee = ch.drop_duplicates("code_ouvrage").set_index("code_ouvrage")["code_commune_insee"].astype(str)
    w = pd.read_parquet(DATASET_DIR / "pumping_weekly.parquet", columns=["code_ouvrage", "usage", "week", "volume_m3", "imputed"])
    w = w[w["code_ouvrage"].isin(set(pts["code_ouvrage"])) & w["week"].dt.year.between(*PUMP_YEARS)]
    w["insee"] = w["code_ouvrage"].map(insee)
    assert w["insee"].notna().all(), "a groundwater facility without a commune"
    n = PUMP_YEARS[1] - PUMP_YEARS[0] + 1
    use = w.pivot_table(index="insee", columns="usage", values="volume_m3", aggfunc="sum", fill_value=0.0) / n
    use.columns = ["pumped_" + c.replace(" ", "_") for c in use.columns]
    out = use.assign(pumped=use.sum(axis=1))
    return out.assign(pumped_imputed=w[w["imputed"]].groupby("insee")["volume_m3"].sum().reindex(out.index).fillna(0.0) / n)


def communes(aquifers, towns):
    """Communes mostly on the aquifers' outcrop, their recharge there (m³ a year, one column per soil) and declared pumping."""
    every = shapely.union_all(list(aquifers.values()))
    part = shapely.intersection(towns.geometry.to_numpy(), every)
    m2 = shapely.area(part)
    t = towns.assign(area_m2=towns.area, outcrop_m2=m2)
    keep = (t["outcrop_m2"] >= MIN_OUTCROP * t["area_m2"]).to_numpy()
    t = t[keep].reset_index(drop=True)
    r = recharge_of(part[keep])
    for c in SOILS_MM:
        t[f"recharge_m3_{c}"] = r[f"recharge_{c}"] / 1000 * t["outcrop_m2"]
    t["sealed"] = r["sealed"]
    t["recharge_m3_sim2"] = sim2_recharge(part[keep])
    d = declared()
    t = t.merge(d, left_on="insee", right_index=True, how="left")
    cols = list(d.columns)
    t[cols] = t[cols].fillna(0.0)
    return t, d


def sim2_recharge(geoms):
    """m³ a year that Météo-France's own soil model (SIM2, variable DRAINC) drains under each geometry: the comparison, not the rule."""
    from src.kg.forcing import grid
    cells = grid()
    w = pd.read_parquet(DATASET_DIR / "forcing_weekly.parquet", columns=["cell_id", "week", "DRAINC"])
    w = w[w["week"].dt.year.between(*YEARS)]
    mm = w.groupby("cell_id")["DRAINC"].sum() / (YEARS[1] - YEARS[0] + 1)
    i, j, _, a = LC._intersections(np.asarray(geoms, dtype=object).copy(), cells.geometry.to_numpy())
    return np.bincount(i, weights=a * mm.reindex(cells["cell_id"]).to_numpy()[j] / 1000, minlength=len(geoms))


def confidence(passes):
    """``passes``: place x soil, booleans, main soil first."""
    alt = passes.iloc[:, 1:].sum(axis=1)
    return pd.Series(np.select([~passes.iloc[:, 0], alt == 2, alt == 1], ["none", "Confident", "Probable"], "Possible"), index=passes.index)


def classify(sq, co):
    """The rules of item 19 in pandas: (squares, communes) with thresholds and confidence."""
    sq, co = sq.copy(), co.copy()
    n = sq.groupby("aquifer")["square"].transform("size")
    ok = pd.DataFrame(index=sq.index)
    for c in SOILS_MM:
        thr = sq.groupby("aquifer")[f"recharge_{c}"].transform(lambda s: s.quantile(1 - TOP_SHARE))
        sq[f"threshold_{c}"] = thr.where(n >= MIN_SQUARES)
        ok[c] = (sq[f"recharge_{c}"] >= thr) & (n >= MIN_SQUARES)
    sq["priority"] = confidence(ok)
    co["intensive"] = confidence(pd.DataFrame({c: co["pumped"] > co[f"recharge_m3_{c}"] for c in SOILS_MM}))
    return sq, co


def main():
    towns = CO.fetch()
    aq = outcrops()
    print("outcrop, km²:", {a: round(shapely.area(g) / 1e6, 1) for a, g in aq.items()})
    sq = squares(aq, shapely.union_all(towns.geometry.to_numpy()))
    co, d = communes(aq, towns)
    sq, co = classify(sq, co)
    sq.to_parquet(SQUARES)
    co.to_parquet(COMMUNES)
    print(f"\n{len(sq)} squares")
    print(sq.groupby("aquifer").agg(squares=("square", "size"), rain=("rain", "mean"), sealed=("sealed", "mean"), r50=("recharge_50", "mean"),
                                    r100=("recharge_100", "mean"), r150=("recharge_150", "mean"), lo=("recharge_100", "min"),
                                    hi=("recharge_100", "max"), threshold=("threshold_100", "first")).round(2).to_string())
    print(pd.crosstab(sq["aquifer"], sq["priority"]).to_string())
    print(f"\n{len(co)} communes, {co['pumped'].sum() / 1e6:.1f} of {d['pumped'].sum() / 1e6:.1f} Mm³/yr declared in the département, "
          f"imputed {co['pumped_imputed'].sum() / co['pumped'].sum():.1%}; recharge {co['recharge_m3_100'].sum() / 1e6:.1f} Mm³/yr")
    print(co["intensive"].value_counts().to_string())
    print(f"with Météo-France's drainage ({co['recharge_m3_sim2'].sum() / 1e6:.1f} Mm³/yr): {(co['pumped'] > co['recharge_m3_sim2']).sum()} communes pass")


if __name__ == "__main__":
    main()
