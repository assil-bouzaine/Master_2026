"""Land cover on the outcrops where the rain enters, and what it does to the recharge (plan v3 §9 item 18).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.dataset.land_cover      # the map (cached), then a summary

One fixed map: the registered crop parcels of 2019 (RPG, crop classes of configs/lu_crop_classes.csv) and CORINE 2018 wherever
no crop parcel is registered (parcels without a crop, class ``no_crop``, count as not registered). A cover is named
``crop:<class>`` or ``clc:<code>``.

  fragments()     every crop parcel cut by the CORINE polygons: the pieces carry both names, so the crop area of any place is the
                  sum of its pieces and its CORINE area is the CORINE polygons minus those pieces
  cover_areas()   m² of each cover inside each of the given geometries
  curves()        evaporation coefficient of each cover, weekly mean over the 7 days ending on the week label: the FAO-56 calendar
                  for crops, where an annual crop keeps its initial-stage value off season (bare soil still evaporates), and the
                  four seasonal values of Nistor 2018 for CORINE (configs/lu_clc_factors.csv), capped at KC_CAP
  cell_cover()    the same for whole weather cells without the sea: arm C, whose edges know no outcrop
  sealed()        impermeable share of each cover (0 for crops)
  donors()        the shuffled control: which surface lends its cover to which

The knowledge graph states the areas (src.kg.landcover), a rule turns them into shares, and src.kg.export writes K(t) and F per
well and channel. This module is the geometry behind the facts and the independent oracle of tests/test_landcover.py.
"""
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from scipy.optimize import linear_sum_assignment

from src.config import INTERIM, RAW, ROOT
from src.dataset.crop_demand import code_to_class, kc_weekly, load_classes

RPG_EDITION, CLC_EDITION = 2019, 2018
RPG_FILE = INTERIM / f"rpg_dept_{RPG_EDITION}.parquet"
CLC_FILE = RAW / "corine" / f"clc_{CLC_EDITION}.parquet"
FRAGMENTS = INTERIM / f"land_cover_fragments_{RPG_EDITION}_{CLC_EDITION}.parquet"
TILES = INTERIM / f"land_cover_corine_tiles_{CLC_EDITION}.parquet"
CLC_FACTORS = ROOT / "configs" / "lu_clc_factors.csv"
KC_CAP = 1.30                  # FAO-56 chapter 7: upper limit of a coefficient on the grass reference
MIN_AREA_M2 = 1.0              # smaller pieces are slivers of coincident edges
TILE_M = 2000
SEA = "clc:523"
DONOR_KM = 2.0                 # shuffled control: a local or leakage donor well is farther than this
SHUFFLE_SEED = 20261226
SEASON_OF_MONTH = {3: "kc_ini", 4: "kc_ini", 5: "kc_ini", 6: "kc_mid", 7: "kc_mid", 8: "kc_mid", 9: "kc_end", 10: "kc_end",
                   11: "kc_cold", 12: "kc_cold", 1: "kc_cold", 2: "kc_cold"}


def crop_classes():
    """The crop classes that have a coefficient (``no_crop`` has none)."""
    c = load_classes()
    return c[c["kc_ini"] != ""]


def clc_factors(path=CLC_FACTORS):
    """Coefficients and sealed share per CORINE code; a missing cold-season value takes the initial one."""
    t = pd.read_csv(path, dtype={"clc": str}).set_index("clc")
    assert t.index.is_unique and not t[["kc_ini", "kc_mid", "kc_end", "sealed_share"]].isna().any().any()
    t["kc_cold"] = t["kc_cold"].fillna(t["kc_ini"])
    return t


def curves(weeks, crops=None, clc=None):
    """Capped evaporation coefficient, week x cover."""
    weeks = pd.DatetimeIndex(weeks)
    crops = crop_classes() if crops is None else crops
    clc = clc_factors() if clc is None else clc
    # perennial = "yes" is how kc_on_dates keeps the initial-stage value off season
    crop = kc_weekly(weeks, crops.assign(perennial="yes")).add_prefix("crop:")
    days = pd.date_range(weeks.min() - pd.Timedelta(days=6), weeks.max(), freq="D")
    season = pd.Series(days.month, index=days).map(SEASON_OF_MONTH)
    daily = clc[["kc_ini", "kc_mid", "kc_end", "kc_cold"]].clip(upper=KC_CAP).T.loc[season.to_numpy()]
    daily.index = days
    return pd.concat([crop.clip(upper=KC_CAP), daily.rolling(7).mean().reindex(weeks).add_prefix("clc:")], axis=1)


def sealed(crops=None, clc=None):
    crops = crop_classes() if crops is None else crops
    clc = clc_factors() if clc is None else clc
    return pd.concat([pd.Series(0.0, index="crop:" + crops.index), clc["sealed_share"].rename(index=lambda c: f"clc:{c}")])


def corine(rebuild=False):
    """The CORINE polygons cut on a TILE_M grid (cached): small pieces make every later intersection fast, areas are unchanged."""
    if TILES.exists() and not rebuild and TILES.stat().st_mtime > CLC_FILE.stat().st_mtime:
        return gpd.read_parquet(TILES)
    g = gpd.read_parquet(CLC_FILE).explode(ignore_index=True)
    x0, y0, x1, y1 = (g.total_bounds // TILE_M).astype(int)
    tiles = np.array([shapely.box(x * TILE_M, y * TILE_M, (x + 1) * TILE_M, (y + 1) * TILE_M)
                      for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)])
    i, _, geom, _ = _intersections(g.geometry.to_numpy(), tiles)
    out = gpd.GeoDataFrame({"clc": g["clc"].to_numpy()[i]}, geometry=geom, crs=g.crs)
    assert abs(out.area.sum() / g.area.sum() - 1) < 1e-6, "cutting CORINE changed its area"
    out.to_parquet(TILES)
    return out


def _intersections(a, b):
    """Pairs (i, j) of two geometry arrays that share an area, and the shared geometry (the whole of a when b contains it)."""
    tree = shapely.STRtree(b)
    i, j = tree.query(a, predicate="intersects")
    shapely.prepare(b)
    whole = shapely.contains_properly(b[j], a[i])
    out = a[i].copy()
    out[~whole] = shapely.intersection(a[i[~whole]], b[j[~whole]])
    area = shapely.area(out)
    keep = area >= MIN_AREA_M2
    return i[keep], j[keep], out[keep], area[keep]


def fragments(rebuild=False):
    """The crop parcels of 2019 cut by CORINE 2018: cover (the crop class), clc, geometry."""
    if FRAGMENTS.exists() and not rebuild and FRAGMENTS.stat().st_mtime > max(RPG_FILE.stat().st_mtime, CLC_FILE.stat().st_mtime):
        return gpd.read_parquet(FRAGMENTS)
    parcels = gpd.read_parquet(RPG_FILE, columns=["CODE_CULTU", "CODE_GROUP", "geometry"])
    parcels["cover"] = code_to_class(parcels["CODE_CULTU"], parcels["CODE_GROUP"], load_classes()).to_numpy()
    parcels = parcels[parcels["cover"].isin(crop_classes().index)]
    land = corine()
    i, j, geom, _ = _intersections(parcels.geometry.make_valid().to_numpy(), land.geometry.to_numpy())
    out = gpd.GeoDataFrame({"cover": ("crop:" + parcels["cover"]).to_numpy()[i], "clc": ("clc:" + land["clc"]).to_numpy()[j]},
                           geometry=geom, crs=parcels.crs)
    out.to_parquet(FRAGMENTS)
    return out


def cover_areas(geoms, pieces=None, land=None):
    """m² of each cover inside each geometry: DataFrame (geom = position in ``geoms``, cover, m2)."""
    geoms = np.asarray(geoms, dtype=object)
    pieces = fragments() if pieces is None else pieces
    land = corine() if land is None else land
    i, j, _, a = _intersections(pieces.geometry.to_numpy(), geoms.copy())
    crop = pd.DataFrame({"geom": j, "cover": pieces["cover"].to_numpy()[i], "clc": pieces["clc"].to_numpy()[i], "m2": a})
    i, j, _, a = _intersections(land.geometry.to_numpy(), geoms.copy())
    clc = pd.DataFrame({"geom": j, "cover": ("clc:" + land["clc"]).to_numpy()[i], "m2": a})
    # CORINE keeps what no crop parcel covers
    taken = crop.rename(columns={"cover": "crop", "clc": "cover"}).assign(m2=lambda t: -t["m2"])[["geom", "cover", "m2"]]
    out = pd.concat([crop[["geom", "cover", "m2"]], clc, taken]).groupby(["geom", "cover"], as_index=False)["m2"].sum()
    # parcels that overlap by a few m² can leave a tiny negative rest
    assert out["m2"].min() > -0.001 * shapely.area(geoms).max(), f"more crop than land: {out['m2'].min():.0f} m²"
    return out[out["m2"] >= MIN_AREA_M2].reset_index(drop=True)


def cell_cover(cells, weeks):
    """Land cover of whole weather cells, for arm C, whose edges know no outcrop: shares (surface, cover, share), sealed share and
    K(t) (week x surface). The sea is left out: rain on it recharges no aquifer, and the mapped outcrops of arm D stop at the coast.

    ``cells``: GeoSeries of the cells, indexed by their code.
    """
    a = cover_areas(cells.to_numpy())
    a = a[a["cover"] != SEA]
    w = a.pivot(index="geom", columns="cover", values="m2").reindex(range(len(cells))).fillna(0.0).set_axis(cells.index)
    assert (w.sum(axis=1) > 0).all(), "a weather cell without land"
    w = w.div(w.sum(axis=1), axis=0)
    shares = w.rename_axis(index="surface", columns="cover").stack().rename("share")
    kc = curves(weeks)[w.columns] @ w.T
    return shares[shares > 0].reset_index(), w @ sealed()[w.columns], kc.rename_axis(index="week", columns=None)


def donors(surfaces, xy, draw):
    """Shuffled control: the surface whose cover each surface receives, one permutation per channel.

    ``surfaces``: dst, relation, surface (one row per well and recharge channel); ``xy``: well -> Lambert-93 coordinates (m).
    Every surface gets the cover of a different one, and every cover is used once. In the channels where each well has its own
    surface (local, leakage) the donor well is more than DONOR_KM away; wells that share a surface (regional) share the donor.
    """
    out = []
    for k, (relation, t) in enumerate(sorted(surfaces.groupby("relation"))):
        rng = np.random.default_rng([SHUFFLE_SEED, k, draw])
        names = np.sort(t["surface"].unique())
        forbidden = np.eye(len(names), dtype=bool)
        if relation != "recharge_unitwide":
            assert t["surface"].is_unique, f"{relation}: two wells share a surface"
            pos = np.array([xy[w] for w in t.set_index("surface").loc[names, "dst"]], dtype=float)
            forbidden |= np.hypot(*(pos[:, None] - pos[None]).transpose(2, 0, 1)) <= DONOR_KM * 1000
        cost = np.where(forbidden, 1e6, rng.random(forbidden.shape))
        i, j = linear_sum_assignment(cost)                  # a random permutation that avoids the forbidden pairs
        assert not forbidden[i, j].any(), f"{relation}: no permutation avoids the forbidden pairs"
        out.append(pd.DataFrame({"relation": relation, "surface": names[i], "donor": names[j]}))
    return pd.concat(out, ignore_index=True)


def main():
    f = fragments()
    print(f"{len(f):,} pieces of crop parcels; {f.area.sum() / 1e6:,.1f} km² of crops, {corine().area.sum() / 1e6:,.0f} km² of CORINE")
    print((f.assign(km2=f.area / 1e6).groupby("cover")["km2"].sum().sort_values(ascending=False)).round(1).to_string())


if __name__ == "__main__":
    main()
