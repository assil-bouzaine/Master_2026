"""Nitrates in the groundwater of the Roussillon plain: a small, descriptive view (step 10 of docs/final_plan.md).

    PYTHONIOENCODING=utf-8 .venv/bin/python -m src.analysis.nitrates        # after src.ingest.hubeau_nitrates

It describes; it explains nothing and feeds no model. The rules below were written before any concentration was read.

Analyses. Hub'Eau qualite_nappes, parameter 1340, points inside PLAIN_BBOX. Left out: no result, no unit, a qualification "Incorrecte" or
"Incertaine", and "groupements" (water mixed from several boreholes). Raw and filtered water are pooled: nitrate is dissolved. A value under
a detection or quantification limit counts as half of that limit. Several analyses of a point on one day count as their mean.

State of a point, over six full calendar years (main: 2020-2025; earlier: 2014-2019 and 2008-2013). It is the French rule for the chemical
status of groundwater (guide of September 2012 for the order of 17 December 2008, section 4.2): "poor" if the mean of the annual means is
above 50 mg/L, or if more than 20 % of at least five analyses are above 50 mg/L. Classes of the mean: under 25, 25-40, 40-50, 50 and more
(those of the European reporting).

Aquifer. The BD LISA entity recorded for the point (src.analysis.bdlisa_profile.GROUPS). As in src.kg.pump_attribution, a point recorded in the
alluvium but deeper than 50 m, where the Pliocene lies below, counts as Pliocene; the points moved are listed.

Land cover. Shares of the 2019 crop parcels and CORINE 2018 (src.dataset.land_cover) inside a circle of 1 km around the point (0.5 and 3 km as
sensitivity), in seven groups. Two tables: the median nitrate by dominant group, and Spearman's rank correlation of the mean with each share,
with a cluster-bootstrap interval (10 km cells). The alluvium (unconfined, exposed) is the reading; the Pliocene, mostly confined, is shown
beside it as a contrast. Every group is reported. A circle is not the area that feeds a well, and the points are mostly drinking-water
wells, so nothing here measures the effect of a crop.

Change. The same points in 2014-2019 and in 2020-2025: median change of the mean, with its interval.

Check of the method. The official sheet of the alluvium (water body FRDG351) counts, for 2006-2011, about forty points with nitrate data and
one in poor state; the same rule applied here to that period and water body is printed beside it.

Added after the first results were seen (2026-12-27), descriptions only, no rule changed: the list of the poor points with their number of
analyses, and the share of the circles that carries a registered crop.

Outputs: data/interim/nitrates_points.parquet, docs/results_nitrates.md, reports/figures/nitrates_plain.png
"""
import json
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio

from src.analysis import stats
from src.analysis.bdlisa_profile import GPKG, group_of, stacks_of
from src.analysis.piezo_profile import PLAIN_BBOX
from src.config import CRS_L93, CRS_WGS84, FIGURES, INTERIM, RAW, ROOT

ANALYSES = RAW / "hubeau_qualite" / "nitrates_66.parquet"
STATIONS = RAW / "hubeau_qualite" / "stations_66.parquet"
OUT, OUT_MD, FIGURE = INTERIM / "nitrates_points.parquet", ROOT / "docs" / "results_nitrates.md", FIGURES / "nitrates_plain.png"

LIMIT = 50.0                                   # mg NO3/L
MAX_FREQUENCY, MIN_FOR_FREQUENCY = 0.20, 5
UNDER_LIMIT = (2, 7, 10)                       # Sandre remark codes: under detection, traces, under quantification
DOUBTFUL = ("Incorrecte", "Incertaine")
PERIODS = {"2008-2013": (2008, 2013), "2014-2019": (2014, 2019), "2020-2025": (2020, 2025)}
MAIN, BEFORE = "2020-2025", "2014-2019"
OFFICIAL = {"years": (2006, 2011), "water_body": "DG351", "points": "about 40", "poor": 1}
CLASSES = ("under 25", "25-40", "40-50", "50 and more")
DEEP_M, PLIOCENE = 50.0, "671AA00"
AQUIFERS = ("recent alluvium", "ancient alluvium", "Pliocene multilayer", "Corbières karst", "other or unknown")
ALLUVIUM = ("recent alluvium", "ancient alluvium")
RADIUS_KM, OTHER_RADII = 1.0, (0.5, 3.0)
COVER_GROUPS = {
    "market gardening": ("crop:vegetable", "crop:artichoke"),
    "orchards": ("crop:orchard_deciduous", "crop:citrus"),
    "vines": ("crop:vine",),
    "other crops": ("crop:olive", "crop:nut", "crop:maize", "crop:winter_cereal", "crop:oilseed", "crop:fodder", "crop:other_annual"),
    "farmland without a registered crop": ("clc:21", "clc:22", "clc:24"),
    "grass and nature": ("crop:grassland", "clc:23", "clc:3", "clc:4", "clc:5"),
    "towns": ("clc:1",),
}
CROPS = ["market gardening", "orchards", "vines", "other crops"]
MIN_CELLS = 4                                  # no interval from fewer 10 km cells


def clean(raw):
    """One row per point and sampling day: bss_id, day, year, no3 (mg/L); and what was left out."""
    lost = pd.DataFrame({"no result or unit": raw["resultat"].isna() | raw["symbole_unite"].ne("mg(NO3)/L"),
                         "doubtful": raw["nom_qualification"].isin(DOUBTFUL),
                         "mixed boreholes": raw["nom_type_qualito"].ne("Point d'eau unique")})
    a = raw[~lost.any(axis=1)]
    day = pd.to_datetime(a["date_debut_prelevement"]).dt.tz_localize(None).dt.normalize()
    no3 = a["resultat"].where(~a["code_remarque_analyse"].isin(UNDER_LIMIT), a["resultat"] / 2)
    out = pd.DataFrame({"bss_id": a["bss_id"], "day": day, "no3": no3}).groupby(["bss_id", "day"], as_index=False)["no3"].mean()
    return out.assign(year=out["day"].dt.year), lost.sum().to_dict() | {"analyses kept": len(a)}


def state(a, years):
    """The official rule for one period: mean of annual means, share of analyses above the limit, class and state per point."""
    a = a[a["year"].between(*years)]
    annual = a.groupby(["bss_id", "year"])["no3"].mean()
    g = a.groupby("bss_id")["no3"]
    out = pd.DataFrame({"mean": annual.groupby("bss_id").mean(), "n": g.size(), "years": annual.groupby("bss_id").size(),
                        "highest": g.max(), "above": g.agg(lambda v: (v > LIMIT).mean())})
    out["poor"] = (out["mean"] > LIMIT) | ((out["n"] >= MIN_FOR_FREQUENCY) & (out["above"] > MAX_FREQUENCY))
    out["class"] = pd.cut(out["mean"], [-np.inf, 25, 40, LIMIT, np.inf], right=False, labels=CLASSES).astype(str)
    return out


def aquifer(entity, depth, stack):
    """(group, moved): the recorded unit's group; an alluvial record too deep for the alluvium goes to the Pliocene below it."""
    group = group_of(entity)
    if group in ALLUVIUM and depth is not None and depth > DEEP_M and PLIOCENE in stack:
        return "Pliocene multilayer", True
    return (group if group in AQUIFERS else "other or unknown"), False


def points(ids):
    """The points inside the plain: position, commune, depth, water body and aquifer group."""
    s = pd.read_parquet(STATIONS).drop_duplicates("bss_id").set_index("bss_id")
    raw = pd.read_parquet(ANALYSES).drop_duplicates("bss_id").set_index("bss_id").loc[ids]
    lon0, lat0, lon1, lat1 = PLAIN_BBOX
    raw = raw[raw["longitude"].between(lon0, lon1) & raw["latitude"].between(lat0, lat1)]
    p = gpd.GeoDataFrame({"code_bss": raw["code_bss"], "commune": raw["nom_commune_actuel"], "entity": raw["codes_entite_hg_bdlisa"],
                          "water_body": raw["codes_masse_eau_edl"].fillna(""), "x": raw["longitude"], "y": raw["latitude"],
                          "nature": s["nom_nature_pe"].reindex(raw.index),
                          "depth": pd.to_numeric(s["profondeur_investigation"].reindex(raw.index), errors="coerce")},
                         geometry=gpd.points_from_xy(raw["longitude"], raw["latitude"]), crs=CRS_WGS84).to_crs(CRS_L93)
    poly = pyogrio.read_dataframe(GPKG, layer="POLYG_ELEMENTAIRES", columns=["codepoly"], bbox=tuple(p.total_bounds))
    pile = pyogrio.read_dataframe(GPKG, layer="TABLE_PILE_ENTITES_NIV3", read_geometry=False)
    j = gpd.sjoin(p[["geometry"]], poly, how="left", predicate="within")
    code = j[~j.index.duplicated()]["codepoly"].reindex(p.index)
    stacks = stacks_of(pile, code.dropna())
    got = [aquifer(e, None if np.isnan(d) else d, stacks.get(c, [])) for e, d, c in zip(p["entity"], p["depth"], code)]
    return p.assign(aquifer=[g for g, _ in got], moved=[m for _, m in got])


def cover_group(cover):
    hits = [g for g, keys in COVER_GROUPS.items() if any(cover == k if k.startswith("crop:") else cover.startswith(k) for k in keys)]
    if len(hits) != 1:
        raise ValueError(f"cover {cover} belongs to {len(hits)} groups")
    return hits[0]


def cover_shares(geometry, radius_km):
    """Share of each cover group inside a circle around each point (the sea left out)."""
    from src.dataset import land_cover as LC
    a = LC.cover_areas(geometry.buffer(radius_km * 1000).to_numpy())
    a = a[a["cover"] != LC.SEA]
    w = a.assign(group=a["cover"].map(cover_group)).pivot_table(index="geom", columns="group", values="m2", aggfunc="sum")
    w = w.reindex(index=range(len(geometry)), columns=list(COVER_GROUPS)).fillna(0.0)
    return w.div(w.sum(axis=1), axis=0).set_axis(geometry.index)


def _spearman(x, y):
    return np.corrcoef(pd.Series(x).rank(), pd.Series(y).rank())[0, 1] if len(set(x)) > 1 and len(set(y)) > 1 else np.nan


def _resample(cells, seed, n=1000):
    """Positions of the points of randomly drawn 10 km cells, one array per draw."""
    rng, members = np.random.default_rng(seed), [np.flatnonzero(cells == c) for c in np.unique(cells)]
    for _ in range(n):
        yield np.concatenate([members[k] for k in rng.integers(0, len(members), len(members))])


def interval(statistic, cells, seed=2026):
    if len(np.unique(cells)) < MIN_CELLS:
        return np.nan, np.nan
    return tuple(np.nanpercentile([statistic(i) for i in _resample(cells, seed)], [2.5, 97.5]))


def cells_of(p):
    return stats.clusters(p[["x", "y"]].assign(code_bss=p.index)).loc[p.index].to_numpy()


def by_aquifer(t):
    rows = []
    for g in AQUIFERS:
        q = t[t["aquifer"] == g]
        if len(q):
            rows.append({"aquifer": g, "points": len(q), "median": q["mean"].median(), "highest mean": q["mean"].max()}
                        | {c: int((q["class"] == c).sum()) for c in CLASSES}
                        | {"poor": int(q["poor"].sum()), "one analysis only": int((q["n"] == 1).sum())})
    return pd.DataFrame(rows)


def layers(t):
    return {"alluvium": t["aquifer"].isin(ALLUVIUM), "Pliocene": t["aquifer"].eq("Pliocene multilayer")}


def around(t, radius_km):
    shares = cover_shares(t.geometry, radius_km)
    return shares, by_cover(t, shares)


def by_cover(t, shares):
    """Correlation of the mean with each share, and the median nitrate where the group dominates."""
    rows = []
    for layer, mask in layers(t).items():
        q = t[mask]
        w, cells, top = shares.loc[q.index], cells_of(q), shares.loc[q.index].idxmax(axis=1)
        for g in COVER_GROUPS:
            x, y = w[g].to_numpy(), q["mean"].to_numpy()
            lo, hi = interval(lambda i: _spearman(x[i], y[i]), cells)
            rows.append({"layer": layer, "points": len(q), "cover": g, "median share": w[g].median(), "rho": _spearman(x, y), "lo": lo, "hi": hi,
                         "points dominated": int((top == g).sum()), "median nitrate there": q.loc[top == g, "mean"].median()})
    return pd.DataFrame(rows)


def change(p, a):
    old, new = (state(a, PERIODS[k]) for k in (BEFORE, MAIN))
    d = (new["mean"] - old["mean"]).dropna()
    d = d[d.index.isin(p.index)]
    rows = []
    for g in AQUIFERS:
        q = d[p.loc[d.index, "aquifer"] == g]
        if len(q) >= 5:
            lo, hi = interval(lambda i, v=q.to_numpy(): np.median(v[i]), cells_of(p.loc[q.index]))
            rows.append({"aquifer": g, "points": len(q), "median change": q.median(), "lo": lo, "hi": hi,
                         "up by over 5": int((q > 5).sum()), "down by over 5": int((q < -5).sum())})
    return pd.DataFrame(rows)


def figure(t):
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    ink, ink2, grid, surface = "#0b0b0b", "#52514e", "#e1e0d9", "#fcfcfb"
    ramp = dict(zip(CLASSES, ("#84b9f3", "#4289dd", "#1f5fb0", "#0d366b")))            # one hue, light to dark: more nitrate
    shape = {"recent alluvium": "o", "ancient alluvium": "s", "Pliocene multilayer": "^", "Corbières karst": "D", "other or unknown": "v"}
    fig, (m, s) = plt.subplots(1, 2, figsize=(12, 5.6), facecolor=surface, gridspec_kw={"width_ratios": [1.25, 1]})
    fig.subplots_adjust(left=0.05, right=0.985, top=0.86, bottom=0.2, wspace=0.34)
    for z, c in enumerate(CLASSES):                                    # the higher classes on top, whatever the aquifer
        for g, k in shape.items():
            r = t[(t["aquifer"] == g) & (t["class"] == c)]
            m.scatter(r["x"], r["y"], marker=k, s=52, color=ramp[c], edgecolors=surface, linewidths=0.9, zorder=3 + z / 10)
            poor = r[r["poor"]]
            m.scatter(poor["x"], poor["y"], marker=k, s=130, facecolors="none", edgecolors=ink, linewidths=1.3, zorder=4)
    lon0, lat0, lon1, lat1 = PLAIN_BBOX
    m.set(xlim=(lon0, lon1), ylim=(lat0, lat1), aspect=1 / np.cos(np.radians(42.7)), xlabel="longitude (°E)", ylabel="latitude (°N)")
    m.set_title(f"Mean nitrate per point, {MAIN}", loc="left", fontsize=11, color=ink)
    dots = [Line2D([], [], marker="o", ls="", ms=8, color=c, label=f"{k} mg/L") for k, c in ramp.items()]
    dots.append(Line2D([], [], marker="o", ls="", ms=10, mfc="none", mec=ink, mew=1.3, label="poor state (official rule)"))
    kinds = [Line2D([], [], marker=k, ls="", ms=7, color=ink2, label=g) for g, k in shape.items()]
    fig.legend(handles=dots, loc="lower left", bbox_to_anchor=(0.04, 0.045), ncol=5, frameon=False, fontsize=9, handletextpad=0.2, columnspacing=1.1)
    fig.legend(handles=kinds, loc="lower left", bbox_to_anchor=(0.04, 0.0), ncol=5, frameon=False, fontsize=9, handletextpad=0.2, columnspacing=1.1)
    names, rng = [g for g in AQUIFERS if (t["aquifer"] == g).any()], np.random.default_rng(0)
    for i, g in enumerate(names):
        r = t[t["aquifer"] == g]
        s.scatter(r["mean"], len(names) - 1 - i + rng.uniform(-0.24, 0.24, len(r)), marker=shape[g], s=30, c=r["class"].map(ramp),
                  edgecolors=surface, linewidths=0.6, zorder=3)
        s.plot([r["mean"].median()] * 2, [len(names) - 1.36 - i, len(names) - 0.64 - i], color=ink, lw=2, zorder=4)
    s.axvline(LIMIT, color=ink2, lw=1.2, ls=(0, (4, 3)), zorder=2)
    s.annotate("limit 50 mg/L", (LIMIT, len(names) - 0.42), xytext=(4, 0), textcoords="offset points", fontsize=9, color=ink2, va="center")
    s.set(yticks=range(len(names)), ylim=(-0.55, len(names) - 0.3), xlabel="mean nitrate (mg NO₃/L)")
    s.set_yticklabels([f"{g}\n({(t['aquifer'] == g).sum()} points)" for g in reversed(names)])
    s.set_xlim(left=0)
    s.set_title("By aquifer (bar: median)", loc="left", fontsize=11, color=ink)
    for ax in (m, s):
        ax.set_facecolor(surface)
        ax.grid(True, color=grid, lw=0.7, zorder=0)
        ax.tick_params(colors=ink2, labelsize=9, length=0)
        for side in ax.spines.values():
            side.set_visible(False)
        ax.xaxis.label.set_color(ink2), ax.yaxis.label.set_color(ink2)
    fig.suptitle("Nitrate in the groundwater of the Roussillon plain", x=0.05, y=0.965, ha="left", fontsize=13, color=ink, fontweight="bold")
    fig.savefig(FIGURE, dpi=170, facecolor=surface)
    plt.close(fig)


def table(df, digits=1):
    f = df.copy()
    for c in f.columns:
        if f[c].dtype.kind == "f":
            f[c] = f[c].map(lambda v: "–" if pd.isna(v) else f"{v:.{digits}f}")
    return f.to_markdown(index=False, disable_numparse=True)


def poor_points(t):
    q = t[t["poor"]].sort_values("mean", ascending=False)
    return pd.DataFrame({"point": "`" + q["code_bss"] + "`", "commune": q["commune"], "aquifer": q["aquifer"],
                         "depth (m)": q["depth"], "mean": q["mean"], "analyses": q["n"], "years": q["years"],
                         "above 50": [f"{v:.0%}" for v in q["above"]]})


def report(p, a, left_out, t, wells, covers, moves, record):
    official = state(a, OFFICIAL["years"])
    official = official[official.index.isin(p.index[p["water_body"].str.contains(OFFICIAL["water_body"])])]
    earlier = [{"period": k, "points": len(s), "median": s["mean"].median(), "poor": int(s["poor"].sum())}
               for k, y in PERIODS.items() for s in [state(a, y).pipe(lambda s: s[s.index.isin(p.index)])]]
    lines = ["# Nitrates in the groundwater of the Roussillon plain", "",
             "> **Descriptive** (step 10 of `docs/final_plan.md`). No model uses these data, and nothing here measures the effect of a crop.", "",
             "Generated by `python -m src.analysis.nitrates`; its docstring gives the rules, written before any concentration was read. Source: "
             f"Hub'Eau *qualite_nappes* (ADES), pulled {record['pulled_utc'][:10]}: {record['rows']:,} analyses at {record['points']} points of the "
             f"département, {len(p)} of them in the plain. Left out in the département: " + ", ".join(f"{v} {k}" for k, v in left_out.items() if k != "analyses kept")
             + ".", "", "![Map and distribution](../reports/figures/nitrates_plain.png)", "",
             f"## By aquifer, {MAIN}", "", "Mean of the annual means per point (mg NO₃/L). *Poor*: the French rule for groundwater (mean above 50, or more than "
             "20 % of at least five analyses above 50).", "", table(wells), "",
             f"{int(p['moved'].sum())} points recorded in the alluvium are deeper than {DEEP_M:.0f} m and count as Pliocene: "
             + (", ".join(f"`{c}`" for c in p.loc[p["moved"], "code_bss"]) or "none") + ".", "",
             "The points in poor state, with what their state rests on:", "", table(poor_points(t)), "",
             f"## Land cover within {RADIUS_KM:g} km, {MAIN}", "",
             "*rho*: rank correlation over the points between the mean nitrate and the share of the circle under that cover, with a 95 % interval from "
             "resampling 10 km cells.", "",
             "**Registered crops cover little of these circles** (median "
             + ", ".join(f"{100 * t.loc[mask, CROPS].sum(axis=1).median():.0f} % around the {name} points" for name, mask in layers(t).items())
             + "): much of the farmland there has no registered parcel, and CORINE's classes are too coarse to tell its crops apart. The crop rows below "
             "are weak evidence whatever they show.", ""]
    main = covers[RADIUS_KM]
    lines += [table(main.assign(**{"median share": (100 * main["median share"]).round().astype(int).astype(str) + " %"}), 2), "", "The same correlation with other circles:", ""]
    wide = pd.DataFrame({f"{r:g} km": c.set_index(["layer", "cover"])["rho"] for r, c in sorted(covers.items())}).reset_index()
    lines += [table(wide, 2), "", f"## Change at the same points, {BEFORE} to {MAIN}", "", table(moves), "", "## All periods, all points of the plain", "",
              table(pd.DataFrame(earlier)), "", "The points differ from one period to the next: read the change in the table above it.", "",
              "## Check against the official assessment", "",
              f"Alluvium (water body FRDG351), {OFFICIAL['years'][0]}-{OFFICIAL['years'][1]}: the official sheet counts {OFFICIAL['points']} points with nitrate data and "
              f"{OFFICIAL['poor']} in poor state; this script finds {len(official)} and {int(official['poor'].sum())}.", "",
              "## Limits", "",
              "- The points are not a random sample: most are drinking-water wells, chosen for good water and closed when it turns bad.",
              "- A circle is not the area that feeds a well, and towns, greenhouses and crops share the same places.",
              "- Some points may be attached to the wrong layer; the official sheet of the alluvium reports the same problem.",
              "- Near Pia, BRGM (RP-52745-FR, 2003) traced most of the nitrate to domestic wastewater with isotopes, and locally to greenhouses."]
    return "\n".join(lines) + "\n"


def main():
    raw = pd.read_parquet(ANALYSES)
    a, left_out = clean(raw)
    p = points(a["bss_id"].unique())
    t = p.join(state(a, PERIODS[MAIN]), how="inner")
    radii = (RADIUS_KM, *OTHER_RADII)
    with ProcessPoolExecutor(len(radii)) as pool:
        got = dict(zip(radii, pool.map(around, [t] * len(radii), radii)))
    covers, t = {r: c for r, (_, c) in got.items()}, t.join(got[RADIUS_KM][0])
    text = report(p, a, left_out, t, by_aquifer(t), covers, change(p, a), json.loads(ANALYSES.with_suffix(".json").read_text()))
    t.to_parquet(OUT)
    figure(t)
    OUT_MD.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
