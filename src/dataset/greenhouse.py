"""One hectare of traditional olive grove turned into an intensive greenhouse, and the greenhouses that exist (plan v3 §9 item 23).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c .venv/bin/python -m src.dataset.greenhouse

  figures()      the published figures (configs/greenhouse_figures.csv), each with its document, page and quote
  olive_grove()  what the rain leaves below a rain-fed grove, with the six soils of item 20, where olives are registered
  kinds()        water applied and drained by a soil-grown and by a soilless greenhouse, per year
  effects()      every combination of the alternatives, in m³ per hectare of roof and per year, the three effects apart
  nitrogen()     nitrogen leached before and after, and the clean water that would dilute it to the drinking-water limit
  profiles()     water and nitrogen of the grove, of the two greenhouses and of the crops usually irrigated, with the level of water use they imply
  mapped()       the greenhouses of the 78 communes: commune, aquifer at the surface, rain recharge taken by the roofs
  olive_history(), near_points()   olive parcels that hold a greenhouse; nitrate and greenhouses around the measured points

Nothing is fitted and no model reads any of it. src.analysis.greenhouse_report writes the report.
"""
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from src.config import CRS_L93, DATASET_DIR, INTERIM, ROOT
from src.dataset import crop_change as CC
from src.dataset import functional_zones as FZ
from src.dataset import land_cover as LC
from src.ingest import communes as CO
from src.ingest import greenhouses as GH

FIGURES_CSV = ROOT / "configs" / "greenhouse_figures.csv"
OUT, OUT_MAP, OUT_PROFILES, OUT_FARMS = (INTERIM / f"greenhouse_{k}.parquet" for k in ("effects", "communes", "profiles", "farms"))
DILUTION = 62.0049 / 14.0067 / 0.050          # m³ of clean water that brings 1 kg of nitrogen (as nitrate) to 50 mg/L
OLIVE, OLIVE_YEAR, OLIVE_YEARS = "OLI", 2024, range(2015, 2026)
MIN_GREENHOUSE_M2 = 500
RADIUS_KM, OTHER_RADII = 1.0, (0.5, 3.0)
KINDS = ("soil-grown", "soilless")
RESTRICTION_YEARS = (2020, 2025)


def figures():
    return pd.read_csv(FIGURES_CSV).set_index("key")[["low", "high"]].dropna()


def units():
    """The 78 communes of the plan, each in the management unit that holds most of it."""
    u = pd.read_csv(CC.UNITS_CSV, dtype={"insee": str}).sort_values("km2").drop_duplicates("insee", keep="last")
    return CO.fetch().set_index("insee").loc[u["insee"]].assign(unit=u.set_index("insee")["unit"])


def olive_parcels(year, towns):
    """Registered olive parcels of one year whose inside point lies in one of ``towns``."""
    g = gpd.read_parquet(INTERIM / f"rpg_dept_{year}.parquet", columns=["CODE_CULTU", "geometry"])
    g = g[g["CODE_CULTU"] == OLIVE].reset_index(drop=True)
    points = gpd.GeoDataFrame(geometry=g.representative_point(), crs=CRS_L93)
    g["insee"] = gpd.sjoin(points, towns[["geometry"]].reset_index(), predicate="within")["insee"].groupby(level=0).first()
    return g[g["insee"].notna()].reset_index(drop=True)


def cell_weights(parcels):
    """Area (m²) of the parcels by their weather cell."""
    from src.kg.forcing import grid
    points = gpd.GeoDataFrame({"m2": parcels.area}, geometry=parcels.representative_point(), crs=CRS_L93)
    j = gpd.sjoin_nearest(points, grid()[["cell_id", "geometry"]])
    return j[~j.index.duplicated()].groupby("cell_id")["m2"].sum()


def meteo_france(parcels):
    """What Météo-France's own soil model (SIM2, variable DRAINC) drains at the same places, in mm a year: the low estimate, beside ours."""
    w = pd.read_parquet(DATASET_DIR / "forcing_weekly.parquet", columns=["cell_id", "week", "DRAINC"])
    weight = cell_weights(parcels)
    w = w[w["week"].dt.year.between(*CC.YEARS) & w["cell_id"].isin(weight.index)]
    return float((w.groupby("cell_id")["DRAINC"].sum() / (CC.YEARS[1] - CC.YEARS[0] + 1)).reindex(weight.index) @ (weight / weight.sum()))


def olive_grove(parcels):
    """(percolation per soil in mm a year, rain in mm a year), means over the weather cells of the olive parcels, weighted by their area."""
    weight = cell_weights(parcels)
    w = pd.read_parquet(DATASET_DIR / "forcing_weekly.parquet", columns=["cell_id", "week", "rain", "ETP"])
    w = w[w["week"].dt.year.between(CC.YEARS[0] - 1, CC.YEARS[1]) & w["cell_id"].isin(weight.index)]
    rain, etp = (w.pivot(index="week", columns="cell_id", values=v)[weight.index] for v in ("rain", "ETP"))
    need = etp.to_numpy() * LC.curves(rain.index)["crop:olive"].to_numpy()[:, None]
    keep, n = rain.index.year >= CC.YEARS[0], CC.YEARS[1] - CC.YEARS[0] + 1
    mean = lambda a: float((a[keep].sum(axis=0) / n) @ (weight / weight.sum()).to_numpy())  # noqa: E731
    perc = {soil: mean(CC.soil(rain.to_numpy(), need, *soil)[0]) for soil in CC.SOILS}
    return perc, mean(rain.to_numpy())


def kinds(f=None):
    """Water applied and drained in a year (mm), low and high, for each kind of greenhouse."""
    f = figures() if f is None else f
    lo, hi = f["low"], f["high"]
    drain_high = max(hi["soil_drainage"], hi["soil_drainage_tomato"])
    return pd.DataFrame([
        ("soil-grown", "low", 2 * (lo["crop_et"] + lo["soil_drainage"]), 2 * lo["soil_drainage"]),
        ("soil-grown", "high", lo["crop_et"] + hi["crop_et"] + 2 * drain_high, 2 * drain_high),             # two long crops do not fit in a year
        ("soilless", "low", lo["soilless_tomato_applied"] + lo["soilless_pepper_applied"], lo["soilless_tomato_drained"] + lo["soilless_pepper_drained"]),
        ("soilless", "high", lo["soilless_heated_applied"], 0.0),                                             # its drainage is used again
    ], columns=["kind", "level", "applied", "drained"])


def effects(perc, rain, table=None):
    """Every combination, m³ per hectare of roof and per year: rain, pumping and drainage, for each water source and use of the roof water."""
    rows = []
    for k in (kinds() if table is None else table).itertuples():
        for (capacity, formula), p in perc.items():
            for leak in ((0, 1) if k.drained > 0 else (0,)):
                for water in ("well", "canal"):
                    for roof in ("lost", "kept"):
                        rows.append({"kind": k.kind, "level": k.level, "capacity": capacity, "formula": formula, "leak": leak, "water": water, "roof": roof,
                                     "rain": 10 * ((rain if roof == "kept" else 0.0) - p), "pumping": -10 * k.applied if water == "well" else 0.0, "drainage": 10.0 * leak * k.drained})
    e = pd.DataFrame(rows)
    return e.assign(total=e[["rain", "pumping", "drainage"]].sum(axis=1))


def direction(low, high):
    return "gain" if low > 0 else "loss" if high < 0 else "depends"


def summary(e):
    g = e.groupby(["kind", "water", "roof"], sort=False)
    s = g["total"].agg(low="min", mean="mean", high="max").join(g[["rain", "pumping", "drainage"]].mean())
    return s.assign(direction=[direction(a, b) for a, b in zip(s["low"], s["high"])]).reset_index()


def nitrogen(f=None):
    """Nitrogen leached (kg a hectare a year), low and high, and the clean water (m³) that brings it to the drinking-water limit."""
    f = figures() if f is None else f
    lo, hi = f["low"], f["high"]
    free = (lo["soilless_nitrogen_year_low"], lo["soilless_nitrogen_tomato"] + lo["soilless_nitrogen_pepper"])
    kept = 1 - lo["drainage_reused"]
    t = pd.DataFrame([("olive grove", 0.0, hi["olive_dose_base"] + hi["olive_dose_per_tonne"] * hi["olive_yield"]), ("soil-grown", 2 * lo["soil_nitrogen_leached"], 2 * hi["soil_nitrogen_leached"]),
                      ("soilless, free drainage", *free), ("soilless, 85 % reused", *(kept * x for x in free))], columns=["land use", "low", "high"]).set_index("land use")
    return t.assign(water_low=t["low"] * DILUTION, water_high=t["high"] * DILUTION)


def water_level(low, high, reference):
    """Level of water use against the crops usually irrigated here. ``reference``: lowest and highest of their mean pumped water."""
    if high == 0:
        return "none"
    return "very high" if low > max(reference) else "low" if high < min(reference) else "high"


def profiles(perc_table=None):
    """One row per land use, per hectare and year: water applied (m³), nitrogen given and leached (kg), low and high, and the water level."""
    f = figures()
    lo, hi = f["low"], f["high"]
    if perc_table is None:                                        # item 20: the crops usually irrigated, watered from a well
        table, _ = CC.land(pd.read_csv(CC.UNITS_CSV, dtype={"insee": str}))
        perc_table = CC.per_hectare(CC.per_mm(table["cell_id"]))
    crops = perc_table.set_index("crop")
    n, w = nitrogen(f), kinds(f).pivot(index="kind", columns="level", values="applied") * 10
    lettuce, tomato = hi["lettuce_shelter_dose_max"], hi["tomato_shelter_dose_max"]
    rows = [("olive grove", 0.0, 0.0, 0.0, n.loc["olive grove", "high"], 0.0, n.loc["olive grove", "high"]),
            ("soil-grown", w.loc["soil-grown", "low"], w.loc["soil-grown", "high"], 2 * lettuce, tomato + lettuce, *n.loc["soil-grown", ["low", "high"]]),
            ("soilless", w.loc["soilless", "low"], w.loc["soilless", "high"], tomato, lo["soilless_nitrogen_applied_tomato"] + lo["soilless_nitrogen_applied_pepper"],
             n.loc["soilless, 85 % reused", "low"], n.loc["soilless, free drainage", "high"])]
    t = pd.DataFrame(rows, columns=["land use", "water_low", "water_high", "given_low", "given_high", "leached_low", "leached_high"])
    t["water_mean"] = t[["water_low", "water_high"]].mean(axis=1)
    c = pd.DataFrame({"land use": crops.index, "water_low": crops["applied_low"].to_numpy(), "water_mean": crops["applied"].to_numpy(), "water_high": crops["applied_high"].to_numpy()})
    t = pd.concat([t.assign(crop=False), c.assign(crop=True)], ignore_index=True)
    reference = t.loc[t["crop"], "water_mean"].agg(["min", "max"]).tolist()
    t["water_level"] = [water_level(a, b, reference) for a, b in zip(t["water_low"], t["water_high"])]
    t["high_need"] = t["water_level"].isin(["high", "very high"])
    t["fertiliser"] = np.where(t["given_low"] > 0, "yes", np.where(t["given_high"] == 0, "no", "depends"))
    t.loc[t["given_low"].isna(), "fertiliser"] = None
    return t


def farm_facts(towns):
    """What the change asks of a farm, per hectare: low, mean, high, unit and the figures behind each fact."""
    from src.analysis import farms_and_uses as FU
    f = figures()
    days = FU.restriction_days(pd.read_parquet(FU.RESTRICTIONS), set(towns.index)).groupby(level="year").median()["SOU", "alert"].loc[RESTRICTION_YEARS[0]:RESTRICTION_YEARS[1]]
    weight = f.loc["size_weight_greenhouse", "low"] - f.loc["size_weight_olive", "low"]
    price = f.loc["structure_price"] * 1e4
    return pd.DataFrame([("farm-size", weight, weight, weight, "equivalent hectares more in the regional farm-size rule, per hectare", "size_weight_greenhouse size_weight_olive"),
                         ("structure-price", price["low"], price.mean(), price["high"], "euros per hectare for the bare structure", "structure_price"),
                         ("restricted-days", days.min(), days.mean(), days.max(), f"days a year with groundwater under restriction, median commune, {RESTRICTION_YEARS[0]} to {RESTRICTION_YEARS[1]}", "")],
                        columns=["fact", "low", "mean", "high", "unit", "figures"])


def mapped(towns):
    """One row per greenhouse of ``towns``: roof area, commune, unit, aquifer at the surface, and the rain recharge of its 1 km square (item 19)."""
    g = GH.load()
    p = gpd.GeoDataFrame({"m2": g.area}, geometry=g.representative_point(), crs=CRS_L93)
    j = gpd.sjoin(p, towns[["name", "unit", "geometry"]].reset_index(), predicate="within")
    p = p.join(j[~j.index.duplicated()][["insee", "name", "unit"]]).dropna(subset=["insee"])
    p["roof"] = g.geometry
    x, y = p.geometry.x.to_numpy(), p.geometry.y.to_numpy()
    p["aquifer"] = "none of the four"
    for name, shape in FZ.outcrops().items():
        shapely.prepare(shape)
        p.loc[shapely.contains_xy(shape, x, y), "aquifer"] = name
    squares, _ = FZ.classify(gpd.read_parquet(FZ.SQUARES), gpd.read_parquet(FZ.COMMUNES))
    squares = squares.set_index("square")
    key = pd.Series([f"{int(a // FZ.SIDE_M)}_{int(b // FZ.SIDE_M)}" for a, b in zip(x, y)], index=p.index)
    on = p["aquifer"] != "none of the four"
    for mm in FZ.SOILS_MM:
        p[f"lost_m3_{mm}"] = (key.map(squares[f"recharge_{mm}"]) * p["m2"] / 1000).where(on)
    p["priority"] = key.map(squares["priority"] != "none").eq(True) & on
    return p.reset_index(drop=True)


def olive_history(towns, roofs):
    """Per year of the land register: olive parcels, and those that hold at least MIN_GREENHOUSE_M2 of greenhouse."""
    tree, rows = shapely.STRtree(roofs), []
    for year in OLIVE_YEARS:
        o = olive_parcels(year, towns)
        i, k = tree.query(o.geometry.to_numpy(), predicate="intersects")
        m2 = np.bincount(i, weights=shapely.area(shapely.intersection(o.geometry.to_numpy()[i], roofs[k])), minlength=len(o))
        rows.append({"year": year, "parcels": len(o), "ha": o.area.sum() / 1e4, "with_greenhouse": int((m2 >= MIN_GREENHOUSE_M2).sum()), "greenhouse_m2": m2[m2 >= MIN_GREENHOUSE_M2].sum()})
    return pd.DataFrame(rows)


def near_points(radius_km=RADIUS_KM):
    """The nitrate points of docs/results_nitrates.md with the share of greenhouse roof in a circle around each."""
    from src.analysis import nitrates as N
    t = gpd.read_parquet(N.OUT)
    roofs = GH.load().geometry.to_numpy()
    circles = t.geometry.buffer(radius_km * 1000).to_numpy()
    i, k = shapely.STRtree(roofs).query(circles, predicate="intersects")
    t["greenhouse_share"] = np.bincount(i, weights=shapely.area(shapely.intersection(circles[i], roofs[k])), minlength=len(t)) / shapely.area(circles)
    return t


def association(t):
    """Rank correlation of the mean nitrate with the greenhouse share, per layer, with the interval of the nitrate report."""
    from src.analysis import nitrates as N
    rows = []
    for layer, mask in N.layers(t).items():
        q = t[mask]
        x, y = q["greenhouse_share"].to_numpy(), q["mean"].to_numpy()
        lo, hi = N.interval(lambda i: N._spearman(x[i], y[i]), N.cells_of(q))
        some, none = q[x >= 0.01], q[x == 0]
        rows.append({"layer": layer, "points": len(q), "rho": N._spearman(x, y), "lo": lo, "hi": hi, "points_with": len(some), "median_with": some["mean"].median(), "points_without": len(none), "median_without": none["mean"].median()})
    return pd.DataFrame(rows)


def by_commune(p, towns, parcels):
    """The commune table read by the graph: greenhouses, roofs on an outcrop, recharge taken, registered olive land."""
    g = p.groupby("insee")
    t = towns[["name", "unit"]].assign(greenhouses=g.size(), roof_m2=g["m2"].sum(), roof_on_outcrop_m2=p[p["aquifer"] != "none of the four"].groupby("insee")["m2"].sum(),
                                       olive_m2=parcels.assign(m2=parcels.area).groupby("insee")["m2"].sum(), **{f"lost_m3_{mm}": g[f"lost_m3_{mm}"].sum() for mm in FZ.SOILS_MM})
    t = t.fillna({c: 0.0 for c in t.columns if c not in ("name", "unit")})
    return t.assign(greenhouses=t["greenhouses"].astype(int))


def main():
    towns = units()
    parcels = olive_parcels(OLIVE_YEAR, towns)
    perc, rain = olive_grove(parcels)
    e = effects(perc, rain)
    e.to_parquet(OUT, index=False)
    p = mapped(towns)
    t = by_commune(p, towns, parcels)
    t.reset_index().to_parquet(OUT_MAP, index=False)
    land_uses = profiles()
    land_uses.to_parquet(OUT_PROFILES, index=False)
    farm_facts(towns).to_parquet(OUT_FARMS, index=False)
    print(land_uses.round(0).to_string(index=False))
    print(f"olive land {OLIVE_YEAR}: {parcels.area.sum() / 1e4:,.0f} ha; rain {rain:.0f} mm; below the grove", {k: round(v) for k, v in perc.items()})
    print(kinds().round(0).to_string(index=False))
    print(summary(e).round(0).to_string(index=False))
    print(nitrogen().round(0).to_string())
    print(f"{len(p)} greenhouses, {p['m2'].sum() / 1e4:,.0f} ha of roof; recharge taken (m³ a year):", {mm: round(p[f'lost_m3_{mm}'].sum()) for mm in FZ.SOILS_MM})
    print(p.groupby("aquifer")["m2"].agg(["size", "sum"]).assign(ha=lambda d: d["sum"] / 1e4).round(1).to_string())


if __name__ == "__main__":
    main()
