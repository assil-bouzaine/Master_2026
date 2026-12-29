"""What one tenth of the irrigated land turned into rain-fed vines would change for each aquifer (plan v3 §9 item 20).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c .venv/bin/python -m src.dataset.crop_change

  soil()       weekly soil balance: water percolating and irrigation needed, for a rain-fed or an irrigated crop
  per_mm()     need of each irrigated crop, rain percolating under it and under vines, per weather cell (mm a year)
  land()       irrigated parcels per commune: crop mix, share on the outcrop of each aquifer, irrigated hectares (two sources)
  pumping()    official farm volumes per management unit shared between the communes (two totals x two ways)
  effects()    every combination of the alternatives, per commune and aquifer, with the three effects apart

Nothing is fitted. src.analysis.crop_change_report writes the tables, and runs the frozen model forward for the change of the levels.
"""
import itertools

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

from src.analysis.bdlisa_profile import GPKG, group_of
from src.config import CRS_L93, DATASET_DIR, INTERIM, ROOT
from src.dataset import functional_zones as FZ
from src.dataset import land_cover as LC
from src.dataset.crop_demand import code_to_class, load_classes
from src.ingest import communes as CO

SHARE = 0.10                              # of the irrigated land that changes
RPG_YEAR = 2024
YEARS = FZ.YEARS
SOILS = tuple(itertools.product((100, 150, 200), ("fao56", "bucket")))      # capacity (mm) x evaporation of a rain-fed soil
DEPLETION = 0.50                          # FAO-56 chapter 8
IRRIGATION_MONTHS = range(4, 10)
NEW_CROP = "vine"
METHODS = {"micro": 0.90, "sprinkler": 0.75, "gravity": 0.60}               # FAO Training Manual 4, table 8
GRAVITY_RETURN_HIGH = 0.53                # doi:10.1016/j.apgeochem.2017.10.001
FARM_TYPE = {"orchard_deciduous": "fruit", "citrus": "fruit", "vegetable": "vegetables", "artichoke": "vegetables", "maize": "other"}
AQUIFERS = {"Pliocene": ("Pliocene multilayer",), "Quaternary": ("recent alluvium", "ancient alluvium")}
UNITS_CSV = ROOT / "configs" / "management_units_communes.csv"
OFFICIAL_CSV = ROOT / "configs" / "farm_pumping_official.csv"
METHODS_CSV = ROOT / "configs" / "irrigation_methods.csv"
OUT = INTERIM / "crop_change_communes.parquet"
OUT_ALL = INTERIM / "crop_change_all.parquet"
FIRST = 10                                # a robust first choice is among the first FIRST communes every time


def soil(rain, need, capacity, formula, irrigated=None):
    """Weekly balance of a soil holding ``capacity`` mm. ``need``: K x ETP. ``irrigated``: weeks in which irrigation keeps the soil at
    or above the no-stress storage. Returns (percolation, irrigation), week x place, in mm.
    """
    safe = (1 - DEPLETION) * capacity
    s = np.full(rain.shape[1], capacity / 2)
    perc, irrigation = np.zeros_like(rain), np.zeros_like(rain)
    for t in range(len(rain)):
        e, w = need[t], s + rain[t]
        if irrigated is not None and irrigated[t]:
            irrigation[t] = np.maximum(safe + e - w, 0.0)
            left = w + irrigation[t] - e
        elif formula == "fao56":            # full evaporation above the no-stress storage, then in proportion to what is left
            days = np.clip((w - safe) / np.maximum(e, 1e-9), 0.0, 1.0)
            left = np.where(days >= 1, w - e, np.minimum(w, safe) * np.exp(-e * (1 - days) / safe))
        elif formula == "bucket":           # the model's formula
            left = w * np.exp(-e / capacity)
        else:
            raise ValueError(formula)
        perc[t] = np.maximum(left - capacity, 0.0)
        s = np.minimum(left, capacity)
    return perc, irrigation


def per_mm(cells, same_winter=False):
    """Per weather cell, crop and soil: irrigation need, rain percolating under the irrigated crop, under rain-fed vines and under
    irrigated vines, and the need of irrigated vines (mm a year, mean of YEARS).

    ``same_winter``: from October to March the vines evaporate like the crop they replace. FAO-56 (table 12, note 1) warns that its
    initial coefficients, 0.30 for vines, "may increase substantially" when rain wets the soil often.
    """
    w = pd.read_parquet(DATASET_DIR / "forcing_weekly.parquet", columns=["cell_id", "week", "rain", "ETP"])
    w = w[w["week"].dt.year.between(YEARS[0] - 1, YEARS[1]) & w["cell_id"].isin(set(cells))]
    rain, etp = (w.pivot(index="week", columns="cell_id", values=v)[sorted(set(cells))] for v in ("rain", "ETP"))
    assert not rain.isna().any().any() and not etp.isna().any().any()
    k = LC.curves(rain.index)
    season = rain.index.month.isin(IRRIGATION_MONTHS)
    keep, n = rain.index.year >= YEARS[0], YEARS[1] - YEARS[0] + 1
    p, year = rain.to_numpy(), lambda a: a[keep].sum(axis=0) / n
    rows = []
    for cap, formula in SOILS:
        def run(crop, irrigated, winter=None):
            kc = k[f"crop:{crop}"].to_numpy() if winter is None else np.where(season, k[f"crop:{crop}"], k[f"crop:{winter}"])
            return [year(a) for a in soil(p, etp.to_numpy() * kc[:, None], cap, formula, season if irrigated else None)]
        for crop in FARM_TYPE:
            perc, need = run(crop, True)
            dry, _ = run(NEW_CROP, False, crop if same_winter else None)
            wet, wet_need = run(NEW_CROP, True, crop if same_winter else None)
            rows.append(pd.DataFrame({"cell_id": rain.columns, "crop": crop, "capacity": cap, "formula": formula, "need": need,
                                      "perc_crop": perc, "perc_vine": dry, "perc_vine_irrigated": wet, "need_vine": wet_need}))
    return pd.concat(rows, ignore_index=True)


def water(methods=None):
    """Per farm type: water applied and water leaking down (low, high) for one unit of crop need."""
    m = pd.read_csv(METHODS_CSV).set_index("crops") if methods is None else methods
    assert np.allclose(m[list(METHODS)].sum(axis=1), 1)
    by = {k: m[k] / eff for k, eff in METHODS.items()}          # applied by each method, per unit of need
    high = sum(by[k] * ((1 - METHODS[k]) if k != "gravity" else GRAVITY_RETURN_HIGH) for k in METHODS)
    return pd.DataFrame({"applied": sum(by.values()), "leak_low": by["gravity"] * (1 - METHODS["gravity"]), "leak_high": high})


def aquifers(bounds):
    """Outcrop of each aquifer (water bodies left out) and where it exists at any depth, inside ``bounds``."""
    poly = pyogrio.read_dataframe(GPKG, layer="POLYG_ELEMENTAIRES", bbox=tuple(bounds))
    pile = pyogrio.read_dataframe(GPKG, layer="TABLE_PILE_ENTITES_NIV3", read_geometry=False)
    pile = pile[pile["CodePoly"].isin(set(poly["codepoly"]))]
    pile = pile.assign(group=pile["CodeEH"].map(group_of))
    land = LC.corine()
    wet = shapely.union_all(land.geometry[land["clc"].str.startswith(FZ.WET)].to_numpy())
    geom = pd.Series(poly.geometry.make_valid().to_numpy(), index=poly["codepoly"].to_numpy())
    out = {}
    for a, groups in AQUIFERS.items():
        has = pile[pile["group"].isin(groups)]
        out[a] = (shapely.difference(shapely.union_all(geom[has.loc[has["OrdRelatif"] == 1, "CodePoly"].unique()].to_numpy()), wet),
                  shapely.union_all(geom[has["CodePoly"].unique()].to_numpy()))
    return out


def land(units):
    """Irrigated land of each commune: hectares (registered, census), crop mix, and the share lying on each aquifer's outcrop."""
    from src.kg.forcing import grid
    towns = CO.fetch().set_index("insee").loc[units["insee"].unique()]
    classes = load_classes()
    g = gpd.read_parquet(INTERIM / f"rpg_dept_{RPG_YEAR}.parquet", columns=["CODE_CULTU", "CODE_GROUP", "geometry"])
    g["crop"] = code_to_class(g["CODE_CULTU"], g["CODE_GROUP"], classes).to_numpy()
    g = g[g["crop"].map(classes["irrigation_assumption"]) == "usually"]
    assert set(g["crop"]) <= set(FARM_TYPE), f"a usually irrigated class without a farm type: {set(g['crop']) - set(FARM_TYPE)}"
    p = gpd.GeoDataFrame({"crop": g["crop"].to_numpy(), "ha": g.area.to_numpy() / 1e4}, geometry=g.representative_point().to_numpy(), crs=CRS_L93)
    p = gpd.sjoin(p, towns[["geometry"]], predicate="within").rename(columns={"index_right": "insee"})
    if "insee" not in p:
        p = p.rename(columns={p.columns[-1]: "insee"})
    p = p.drop_duplicates(subset=["geometry", "crop", "ha"]).reset_index(drop=True)
    x, y = p.geometry.x.to_numpy(), p.geometry.y.to_numpy()
    shapes = aquifers(towns.total_bounds)
    for a, (outcrop, present) in shapes.items():
        shapely.prepare(outcrop), shapely.prepare(present)
        p[f"on_{a}"], p[f"has_{a}"] = shapely.contains_xy(outcrop, x, y), shapely.contains_xy(present, x, y)
    cells = grid()
    p["cell_id"] = gpd.sjoin_nearest(p[["geometry"]], cells[["cell_id", "geometry"]])["cell_id"].groupby(level=0).first()

    def weighted(col):
        return (p[col] * p["ha"]).groupby(p["insee"]).sum() / p.groupby("insee")["ha"].sum()

    t = towns[["name"]].copy()
    t["unit"] = units.sort_values("km2").drop_duplicates("insee", keep="last").set_index("insee")["unit"]
    t["registered_ha"] = p.groupby("insee")["ha"].sum().reindex(t.index).fillna(0.0)
    mix = p.pivot_table(index="insee", columns="crop", values="ha", aggfunc="sum").reindex(index=t.index, columns=list(FARM_TYPE)).fillna(0.0)
    by_unit = mix.groupby(t["unit"]).sum()
    few = t["registered_ha"] < 1.0                    # no registered irrigated crop: the mix of its unit, the outcrop of its territory
    mix = mix.div(mix.sum(axis=1).where(~few), axis=0)
    mix.loc[few] = by_unit.div(by_unit.sum(axis=1), axis=0).loc[t.loc[few, "unit"]].to_numpy()
    area = shapely.area(towns.geometry.to_numpy())
    for a, (outcrop, present) in shapes.items():
        t[f"on_{a}"] = weighted(f"on_{a}").reindex(t.index)
        t[f"has_{a}_ha"] = (p[f"has_{a}"] * p["ha"]).groupby(p["insee"]).sum().reindex(t.index).fillna(0.0)
        if a == "Quaternary":                         # nothing lies above it: it exists where it crops out
            t[f"has_{a}_ha"] = (p[f"on_{a}"] * p["ha"]).groupby(p["insee"]).sum().reindex(t.index).fillna(0.0)
        t.loc[few, f"on_{a}"] = (shapely.area(shapely.intersection(towns.geometry.to_numpy(), outcrop)) / area)[few.to_numpy()]
        t[f"present_{a}"] = shapely.area(shapely.intersection(towns.geometry.to_numpy(), present)) / area >= 0.05
    cell = p.groupby(["insee", "cell_id"])["ha"].sum().reset_index().sort_values("ha").drop_duplicates("insee", keep="last").set_index("insee")["cell_id"]
    centre = gpd.GeoDataFrame({"insee": t.index}, geometry=towns.representative_point().to_numpy(), crs=CRS_L93)
    centre = gpd.sjoin_nearest(centre, cells[["cell_id", "geometry"]]).drop_duplicates("insee").set_index("insee")["cell_id"]
    t["cell_id"] = cell.reindex(t.index).fillna(centre)
    census = pd.read_parquet(INTERIM / "ra2020_irrigation_66.parquet").set_index("insee")
    t["census_ha"] = census["irrigated_ha"].reindex(t.index)
    t["census_secret"] = census["secret"].reindex(t.index).eq(True)
    t.loc[~t.index.isin(census.index), "census_ha"] = 0.0               # not in the file: no farm there
    known = t["census_ha"].notna()
    ratio = t[known].groupby("unit")["census_ha"].sum() / t[known].groupby("unit")["registered_ha"].sum()
    t.loc[~known, "census_ha"] = (t["registered_ha"] * t["unit"].map(ratio))[~known]
    return t, mix.reindex(t.index)


def pumping(units, table, declared):
    """Farm pumping per commune (m³ a year) for each aquifer, total and way of sharing. The volumes of a unit are conserved."""
    f = units.assign(f=units["km2"] / units.groupby("insee")["km2"].transform("sum")).merge(
        table.reset_index()[["insee", "registered_ha", *[f"has_{a}_ha" for a in AQUIFERS], *[f"present_{a}" for a in AQUIFERS]]], on="insee")
    f["declared"] = f["f"] * f["insee"].map(declared).fillna(0.0)
    unit_declared = f.groupby("unit")["declared"].sum()
    o = pd.read_csv(OFFICIAL_CSV).pivot(index="unit", columns=["aquifer", "estimate"], values="mm3_per_year") * 1e6
    totals = {("Pliocene", "study 2010"): o["Pliocene"]["study_2010"], ("Pliocene", "registered 2018"): o["Pliocene"]["registered_2018"],
              ("Quaternary", "study 2010"): o["Quaternary"]["study_2010"],
              ("Quaternary", "declared less registered"): (unit_declared - o["Pliocene"]["registered_2018"]).clip(lower=0.0)}
    out = {}
    for (a, estimate), v in totals.items():
        ways = {"declared wells": f["declared"] * f[f"present_{a}"], "irrigated parcels": f["f"] * f[f"has_{a}_ha"]}
        for way, w in ways.items():
            total = w.groupby(f["unit"]).transform("sum")
            assert (total > 0).all(), f"{a}, {way}: a unit without any weight"
            out[a, estimate, way] = (w / total * f["unit"].map(v)).groupby(f["insee"]).sum()
    return pd.DataFrame(out).reindex(table.index), pd.DataFrame(totals), unit_declared


def effects(table, mix, volumes, mm, irrigated_vines=False):
    """Every combination: m³ a year gained by each aquifer in each commune when SHARE of its irrigated land changes."""
    use = water()
    kind = pd.Series(FARM_TYPE)
    parts = []
    for (cap, formula), g in mm.groupby(["capacity", "formula"]):
        g = g.set_index(["cell_id", "crop"])

        def by_commune(col, factor=None):
            """Mean over the commune's crop mix (mm a year on its irrigated land)."""
            v = g[col].unstack("crop").loc[table["cell_id"], list(FARM_TYPE)].to_numpy()
            return (v * (1.0 if factor is None else factor) * mix[list(FARM_TYPE)].to_numpy()).sum(axis=1)
        need = g["need"].unstack("crop").loc[table["cell_id"], list(FARM_TYPE)].to_numpy()
        for leak, area in itertools.product(("leak_low", "leak_high"), ("registered_ha", "census_ha")):
            leaked = (need * use.loc[kind[list(FARM_TYPE)], leak].to_numpy() * mix[list(FARM_TYPE)].to_numpy()).sum(axis=1)
            applied = (need * use.loc[kind[list(FARM_TYPE)], "applied"].to_numpy() * mix[list(FARM_TYPE)].to_numpy()).sum(axis=1)
            new_perc, new_leak, kept = by_commune("perc_vine"), 0.0, 0.0
            if irrigated_vines:
                vine = by_commune("need_vine")
                new_perc, new_leak = by_commune("perc_vine_irrigated"), vine / METHODS["micro"] * ((1 - METHODS["micro"]) if leak == "leak_high" else 0.0)
                kept = np.minimum(vine / METHODS["micro"] / applied, 1.0)            # share of the pumping that goes on
            m3 = SHARE * table[area].to_numpy() * 10.0                               # 1 mm on 1 ha = 10 m³
            for a, estimate, way in volumes.columns:
                on = table[f"on_{a}"].to_numpy()
                parts.append(pd.DataFrame({
                    "insee": table.index, "aquifer": a, "estimate": estimate, "way": way, "capacity": cap, "formula": formula, "leak": leak, "area": area,
                    "pumping": SHARE * volumes[a, estimate, way].to_numpy() * (1 - kept), "return_flow": -(leaked - new_leak) * on * m3,
                    "rain": (new_perc - by_commune("perc_crop")) * on * m3}))
    e = pd.concat(parts, ignore_index=True)
    return e.assign(total=e[["pumping", "return_flow", "rain"]].sum(axis=1))


def summary(e, table):
    """Per commune and aquifer: lowest, mean and highest effect, the mean of each part, the class and the robustness of the rank."""
    g = e.groupby(["aquifer", "insee"])
    s = g["total"].agg(low="min", mean="mean", high="max")
    s = s.join(g[["pumping", "return_flow", "rain"]].mean())
    s["class"] = np.select([s["low"] > 0, s["high"] < 0], ["gain", "loss"], "depends")
    s["rank"] = s.groupby("aquifer")["mean"].rank(ascending=False, method="first").astype(int)
    r = e.groupby(["aquifer", "estimate", "way", "insee"])["total"].mean()
    r = r.groupby(level=["aquifer", "estimate", "way"]).rank(ascending=False, method="first").groupby(level=["aquifer", "insee"]).max()
    s["worst_rank"] = r.astype(int)
    s["robust"] = (s["worst_rank"] <= FIRST) & (s["low"] > 0)
    s = s.reset_index().merge(table[["name", "unit", "registered_ha", "census_ha"]], left_on="insee", right_index=True)
    # the census counts hectares where the farm has its office, the register misses many orchards: the larger of the two
    s["per_ha"] = s["mean"] / (SHARE * s[["registered_ha", "census_ha"]].max(axis=1))
    return s.sort_values(["aquifer", "rank"], ignore_index=True)


def per_hectare(mm):
    """One hectare changed from each irrigated crop to rain-fed vines, for the water it uses (m³ a year; low, mean, high over soils and leaks)."""
    use = water()
    t = mm.assign(kind=mm["crop"].map(FARM_TYPE)).merge(use, left_on="kind", right_index=True)
    rows = []
    for crop, g in t.groupby("crop", sort=False):
        applied, rain = g["need"] * g["applied"] * 10, (g["perc_vine"] - g["perc_crop"]) * 10
        lost = pd.concat([g["need"] * g["leak_low"], g["need"] * g["leak_high"]]) * 10
        surface = pd.concat([rain, rain]) - lost                                     # what the aquifer at the surface gains without any well
        share = (-surface / pd.concat([applied, applied])).clip(lower=0.0)
        rows.append({"crop": crop, "need": g["need"].mean() * 10, "applied": applied.mean(), "applied_low": applied.min(), "applied_high": applied.max(),
                     "surface_low": surface.min(), "surface": surface.mean(), "surface_high": surface.max(), "break_even_low": share.min(),
                     "break_even": share.mean(), "break_even_high": share.max(),
                     "saved_if_vines_irrigated": (applied - g["need_vine"] / METHODS["micro"] * 10).mean()})
    return pd.DataFrame(rows)


def compute(irrigated_vines=False, same_winter=False):
    units = pd.read_csv(UNITS_CSV, dtype={"insee": str})
    table, mix = land(units)
    declared = FZ.declared()["pumped_irrigation"]
    volumes, totals, unit_declared = pumping(units, table, declared)
    mm = per_mm(table["cell_id"], same_winter)
    e = effects(table, mix, volumes, mm, irrigated_vines)
    return {"units": units, "table": table, "mix": mix, "volumes": volumes, "totals": totals, "declared": unit_declared, "mm": mm, "all": e,
            "summary": summary(e, table)}


def main():
    r = compute()
    r["all"].to_parquet(OUT_ALL, index=False)
    r["summary"].to_parquet(OUT, index=False)
    s = r["summary"]
    print(f"{r['table'].shape[0]} communes; irrigated land {r['table']['registered_ha'].sum():,.0f} ha registered, {r['table']['census_ha'].sum():,.0f} ha census")
    print(r["mm"].groupby("crop")[["need", "perc_crop", "perc_vine", "need_vine", "perc_vine_irrigated"]].mean().round(0).to_string())
    print(per_hectare(r["mm"]).round(2).to_string())
    for a in AQUIFERS:
        x = r["all"][r["all"]["aquifer"] == a]
        tot = x.groupby(["estimate", "way", "capacity", "formula", "leak", "area"])[["pumping", "return_flow", "rain", "total"]].sum() / 1e6
        print(f"\n{a}: total {tot['total'].min():.2f} to {tot['total'].max():.2f} Mm³/yr, mean {tot['total'].mean():.2f}; parts", tot.mean().round(3).to_dict())
        print(s[s["aquifer"] == a]["class"].value_counts().to_dict(), "robust:", list(s[(s["aquifer"] == a) & s["robust"]]["name"]))
        print(s[s["aquifer"] == a].head(12)[["rank", "worst_rank", "name", "unit", "low", "mean", "high", "pumping", "return_flow", "rain", "per_ha", "class"]].round(0).to_string(index=False))


if __name__ == "__main__":
    main()
