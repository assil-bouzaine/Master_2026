"""Report and map of the functional water-use zones (plan v3 §9 item 19; step 7 of docs/final_plan.md).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c .venv/bin/python -m src.analysis.functional_zones_report

Reads the tables of src.dataset.functional_zones (run it first) and writes docs/results_zones.md and reports/figures/functional_zones.png.
"""
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from src.analysis.bdlisa_profile import COLORS
from src.config import FIGURES, INTERIM, ROOT
from src.dataset import functional_zones as FZ
from src.dataset import land_cover as LC

OUT, FIGURE = ROOT / "docs" / "results_zones.md", FIGURES / "functional_zones.png"
ZONES = INTERIM / "protection_zones_roussillon.parquet"
WATER_BODY = {"FRDG351": ("Quaternary", ["recent alluvium", "ancient alluvium"]), "FRDG243": ("Pliocene", ["Pliocene multilayer"])}
SURFACE, INK, INK2, OTHER = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3dd"
# one colour for both alluvia (one official water body): with four, orange and yellow are too close for a map
MAP_GROUPS = {"alluvium (recent and ancient)": ("recent alluvium", "ancient alluvium"), "Pliocene": ("Pliocene multilayer",), "Corbières karst": ("Corbières karst",)}
LEVELS = {"Confident": ("#0d366b", "flagged with the three soils"), "Probable": ("#4289dd", "flagged with two soils"),
          "SIM2 only": ("#b9d6f7", "only with Météo-France's lower recharge"), "none": (OTHER, "not shown by declared volumes")}


def official(sq, zones):
    """Share of the officially protected outcrop that lies in priority squares, against the share of all squares."""
    rows = []
    for wb, (name, aquifers) in WATER_BODY.items():
        s = sq[sq["aquifer"].isin(aquifers)]
        a = shapely.area(shapely.intersection(s.geometry.to_numpy(), zones[zones["water_body"] == wb].union_all()))
        p = (s["priority"] != "none").to_numpy()
        rows.append({"water body": f"{name} ({wb})", "protected km² in our squares": round(a.sum() / 1e6, 1),
                     "of it in priority squares": f"{a[p].sum() / a.sum():.0%}", "all squares that are priority": f"{p.mean():.0%}"})
    return pd.DataFrame(rows)


def drivers(sq):
    """Rank correlation of the recharge with what sets it, per aquifer."""
    share = LC.cover_areas(sq.geometry.to_numpy()).pivot(index="geom", columns="cover", values="m2").reindex(range(len(sq))).fillna(0.0)
    share = share.div(share.sum(axis=1), axis=0)
    k = LC.curves(pd.date_range("2019-01-06", "2019-12-29", freq="W"))[share.columns]
    t = sq.assign(evaporation=(k @ share.T).mean().to_numpy())
    return pd.DataFrame({a: g[["evaporation", "sealed", "rain"]].corrwith(g["recharge_100"], method="spearman") for a, g in t.groupby("aquifer")}).T.reindex(FZ.AQUIFERS)


def level(co):
    return np.where(co["intensive"] != "none", co["intensive"], np.where(co["pumped"] > co["recharge_m3_sim2"], "SIM2 only", "none"))


def figure(sq, co):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    towns = gpd.read_parquet(FZ.CO.OUT)
    fig, axes = plt.subplots(1, 2, figsize=(13, 7.2), facecolor=SURFACE)
    fig.subplots_adjust(left=0.015, right=0.985, top=0.85, bottom=0.1, wspace=0.03)
    x0, y0, x1, y1 = sq.total_bounds
    a, b = axes
    sq[sq["priority"] == "none"].plot(ax=a, color=OTHER, edgecolor=SURFACE, linewidth=0.4)
    for names in MAP_GROUPS.values():
        sq[(sq["priority"] != "none") & sq["aquifer"].isin(names)].plot(ax=a, color=COLORS[names[0]], edgecolor=SURFACE, linewidth=0.5)
    a.set_title("Priority recharge zones: the third of each aquifer's outcrop\nwhere most rain gets through the soil", loc="left", fontsize=11, color=INK)
    a.legend(handles=[*(Patch(color=COLORS[v[0]], label=k) for k, v in MAP_GROUPS.items()), Patch(color=OTHER, label="other outcrop")], loc="upper left",
             bbox_to_anchor=(0, -0.01), ncol=2, frameon=False, fontsize=9, labelcolor=INK2)
    lv = pd.Series(level(co), index=co.index)
    for k, (c, _) in LEVELS.items():
        if (lv == k).any():
            co[lv == k].plot(ax=b, color=c, edgecolor=SURFACE, linewidth=0.9)
    for r in co[co["intensive"] == "Confident"].itertuples():
        p = r.geometry.representative_point()
        dy = -20 if r.name == "Bompas" else 9                          # its neighbour's label sits above it
        b.annotate(r.name, (p.x, p.y), xytext=(0, dy), textcoords="offset points", ha="center", fontsize=8.5, color=INK,
                   bbox={"boxstyle": "round,pad=0.15", "fc": SURFACE, "ec": "none", "alpha": 0.85})
    b.set_title("Intensive pumping: communes where declared groundwater pumping\nexceeds the rain recharge of their own ground", loc="left", fontsize=11, color=INK)
    b.legend(handles=[Patch(color=c, label=t) for c, t in LEVELS.values()], loc="upper left", bbox_to_anchor=(0, -0.01), ncol=2, frameon=False,
             fontsize=9, labelcolor=INK2)
    for ax in axes:
        towns.boundary.plot(ax=ax, color="#a9a8a1", linewidth=0.35, zorder=5 if ax is a else 0)
        ax.set(xlim=(x0 - 1500, x1 + 1500), ylim=(y0 - 1500, y1 + 1500))
        ax.set_axis_off()
    a.plot([x1 - 9000, x1 + 1000], [y0, y0], color=INK, lw=2)
    a.annotate("10 km", (x1 - 4000, y0), xytext=(0, 5), textcoords="offset points", ha="center", fontsize=9, color=INK2)
    fig.suptitle("Functional water-use zones of the Roussillon plain", x=0.06, y=0.98, ha="left", fontsize=14, color=INK, fontweight="bold")
    fig.savefig(FIGURE, dpi=160, facecolor=SURFACE)
    plt.close(fig)


def main():
    sq, co = gpd.read_parquet(FZ.SQUARES), gpd.read_parquet(FZ.COMMUNES)
    p = sq["priority"] != "none"
    s = sq.assign(volume=sq["recharge_100"] / 1000 * sq["outcrop_m2"], p=p)
    t = s.groupby("aquifer").apply(lambda g: pd.Series({
        "squares": len(g), "priority squares": int(g["p"].sum()), "of them confident": int((g["priority"] == "Confident").sum()),
        "threshold (mm/yr)": round(g["threshold_100"].iloc[0]), "share of the rain recharge they carry": f"{g.loc[g['p'], 'volume'].sum() / g['volume'].sum():.0%}",
        "sealed ground, priority / other": f"{g.loc[g['p'], 'sealed'].mean():.0%} / {g.loc[~g['p'], 'sealed'].mean():.0%}"}), include_groups=False).reindex(FZ.AQUIFERS)
    lv = pd.Series(level(co), index=co.index)
    c = co.assign(level=lv, ratio=co["pumped"] / co["recharge_m3_100"], ratio2=co["pumped"] / co["recharge_m3_sim2"])
    c = c[c["level"] != "none"].sort_values("ratio", ascending=False)
    tab = pd.DataFrame({"commune": c["name"], "level": c["level"], "pumped (Mm³/yr)": (c["pumped"] / 1e6).round(2),
                        "for drinking water": (c["pumped_drinking_water"] / c["pumped"]).map("{:.0%}".format), "for irrigation": (c["pumped_irrigation"] / c["pumped"]).map("{:.0%}".format),
                        "pumped / rain recharge": c["ratio"].round(1), "same, Météo-France recharge": c["ratio2"].round(1)})
    n = lv.value_counts()
    dw = co.loc[co["intensive"] != "none"]
    text = f"""# Functional water-use zones (final plan step 7)

<!-- Generated by src.analysis.functional_zones_report; do not edit by hand. -->

Rules: `docs/analysis_plan_v3.md` §9 item 19, written before any zone was computed, with two changes after the first run (stated there). Descriptive: no model
reads these zones. Map: `reports/figures/functional_zones.png`. The same zones are classes of the ontology, derived by rules inside the knowledge graph with their confidence and evidence (CQ17,
`tests/cq/cq17_zones.rq`); `tests/test_zones_kg.py` checks that the graph and these tables give the same places.

## Priority recharge zones

1 km squares, at least half on the outcrop of an aquifer; the third of each aquifer's squares where most rain gets through the soil (mean {FZ.YEARS[0]} to {FZ.YEARS[1]}).

{t.to_markdown()}

**What sets the order** (rank correlation with the recharge; −1 to 1):

{drivers(sq).round(2).rename(columns={"evaporation": "evaporation of the plants", "sealed": "sealed ground"}).to_markdown()}

- The map is mostly a map of towns and crops, not of rain. On the plain, a square is a priority zone because it is not built over.
- Only the order of the squares is used. The amounts are too high: Météo-France's own soil model drains about half as much.
- The strip of squares along the beach is a priority zone by the rule (sand, few plants), but the rain that enters there soon leaves to the sea.
- Only rain is counted. Rivers, canals, the karst and the border hills also feed these aquifers, and they matter most along the Têt.

**Outside check** with the official protection zones ("zones de sauvegarde"), which were not used here:

{official(sq, gpd.read_parquet(ZONES)).to_markdown(index=False)}

A share above the last column means that the official zones favour our squares, below that they avoid them. No statistical test was made, and the official zones follow
drinking-water well fields and rivers, not rain: this neither validates nor refutes the map.

## Intensive abstraction zones

{len(co)} communes have at least half of their territory on the aquifers' outcrop. They declare {co["pumped"].sum() / 1e6:.1f} Mm³ of groundwater a year (mean {FZ.PUMP_YEARS[0]} to {FZ.PUMP_YEARS[1]}, {co["pumped_imputed"].sum() / co["pumped"].sum():.0%} imputed);
rain brings {co["recharge_m3_100"].sum() / 1e6:.0f} Mm³ with our soil and {co["recharge_m3_sim2"].sum() / 1e6:.0f} with Météo-France's.

- **{n.get("Confident", 0) + n.get("Probable", 0)} communes** pump more than the rain puts back ({n.get("Confident", 0)} confident, {n.get("Probable", 0)} probable). Our recharge is too high, so these are the safe ones.
- **{n.get("SIM2 only", 0)} more** pass only with Météo-France's lower recharge.
- In the {len(dw)} flagged communes, {dw["pumped_drinking_water"].sum() / dw["pumped"].sum():.0%} of the declared volume is drinking water.

{tab.to_markdown(index=False)}

- Wells that nobody declared are not in these volumes, so a commune missing from the list is "not shown", never "not intensive".
- The water of a well field serves other communes. The table says where water is taken, not who uses it.

## Agricultural drainage zones

Defined in the ontology, left empty: no public map of drained fields was found for the département. Answer: unknown.
"""
    OUT.write_text(text, encoding="utf-8")
    figure(sq, co)
    print(text)


if __name__ == "__main__":
    main()
