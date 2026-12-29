"""Restriction days, signs of fragile farming and competing uses, by commune (plan v3 §9 item 21; step 11 of docs/final_plan.md).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c .venv/bin/python -m src.analysis.farms_and_uses

After src.dataset.functional_zones and src.dataset.crop_change. A description by commune: no farm is singled out, and no model reads it.
Writes data/interim/farms_and_uses_communes.parquet, docs/results_farms_and_uses.md and reports/figures/farms_and_uses.png.
"""
import geopandas as gpd
import numpy as np
import pandas as pd

from src.config import FIGURES, INTERIM, ROOT
from src.dataset import crop_change as CC
from src.dataset import functional_zones as FZ
from src.ingest import communes as CO

OUT, OUT_MD, FIGURE = INTERIM / "farms_and_uses_communes.parquet", ROOT / "docs" / "results_farms_and_uses.md", FIGURES / "farms_and_uses.png"
TYPES = ROOT / "configs" / "farm_types_2020.csv"
RESTRICTIONS = INTERIM / "vigieau_communes_66.parquet"
FIRST_YEAR, ALERT, CRISIS = 2012, 2, 4
MIN_FARMS, SMALL_KEUR, HALF, BOTH = 10, 100.0, 50.0, 0.20
SIGNS = {"small": "small farms", "irrigated": "depends on irrigation", "ageing": "ageing managers"}


def restriction_days(v, communes):
    """Days per commune and year at alert or above and at crisis, for surface water (SUP) and groundwater (SOU)."""
    v = v[v["commune"].isin(communes) & (v["date"].dt.year >= FIRST_YEAR)]
    year = v["date"].dt.year.rename("year")
    return pd.concat({(w, name): (v[w] >= level).groupby([v["commune"], year]).sum() for w in ("SUP", "SOU") for name, level in (("alert", ALERT), ("crisis", CRISIS))}, axis=1)


def signs(ra):
    """Three signs per commune: True, False or missing (statistical secrecy, or fewer than MIN_FARMS farms)."""
    w = ra.pivot(index="insee", columns="indicator", values="value")
    out = pd.DataFrame({"farms": w["farms"]})
    for name, col, ok in (("small", "standard_output_per_farm_keur", lambda x: x < SMALL_KEUR), ("irrigated", "irrigated_share_pct", lambda x: x >= HALF),
                          ("ageing", "managers_55_or_older_pct", lambda x: x >= HALF)):
        out[name] = ok(w[col]).astype("boolean").where(w[col].notna() & (w["farms"] >= MIN_FARMS))
    return out.join(w[["standard_output_per_farm_keur", "irrigated_share_pct", "managers_55_or_older_pct"]])


def competing(co):
    """'Confident', 'Probable', 'Possible' (only with Météo-France's recharge) or 'none'."""
    both = (co["pumped_drinking_water"] >= BOTH * co["pumped"]) & (co["pumped_irrigation"] >= BOTH * co["pumped"]) & (co["pumped"] > 0)
    level = np.where(co["intensive"] != "none", co["intensive"], np.where(co["pumped"] > co["recharge_m3_sim2"], "Possible", "none"))
    return pd.Series(np.where(both, level, "none"), index=co.index)


def cost(types, per_ha):
    """What one hectare turned into vines costs in standard output (EUR) and jobs, and per cubic metre left in the pumped aquifer."""
    t = types.set_index("farm_type")
    out, jobs = t["standard_output_keur"] * 1000 / t["farmland_ha"], t["jobs_fte"] / t["farmland_ha"]
    water = per_ha.set_index("crop")["applied"]
    rows = [{"from": k, "output_eur_ha": out[k], "vines_eur_ha": out["vines"], "loss_eur_ha": out[k] - out["vines"], "jobs_ha": jobs[k], "jobs_lost_ha": jobs[k] - jobs["vines"],
             "saved_m3_ha": water[c], "loss_eur_m3": (out[k] - out["vines"]) / water[c]} for k, c in (("fruit", "orchard_deciduous"), ("vegetables", "vegetable"))]
    return pd.DataFrame(rows).set_index("from")


def figure(days, t):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    surface, ink, ink2, grid, other = "#fcfcfb", "#0b0b0b", "#52514e", "#e1e0d9", "#e4e3dd"
    med = days.groupby(level="year").median()
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.4), facecolor=surface, gridspec_kw={"width_ratios": [1.15, 0.8, 0.8]})
    fig.subplots_adjust(left=0.045, right=0.99, top=0.8, bottom=0.17, wspace=0.12)
    a, b, c = axes
    x = np.arange(len(med))
    for i, (w, name) in enumerate((("SUP", "surface water"), ("SOU", "groundwater"))):
        off = -0.21 + 0.42 * i
        light, dark = (("#f6bd9f", "#b3400f") if w == "SUP" else ("#84b9f3", "#0d366b"))
        a.bar(x + off, med[w, "alert"] - med[w, "crisis"], 0.38, bottom=med[w, "crisis"], color=light, edgecolor=surface, linewidth=0.8, label=f"{name}: alert", zorder=2)
        a.bar(x + off, med[w, "crisis"], 0.38, color=dark, edgecolor=surface, linewidth=0.8, label=f"{name}: crisis", zorder=2)
    a.set(xticks=x, ylim=(0, 372), ylabel="days a year, median commune")
    a.set_xticklabels([str(y) if y != med.index.max() else f"{y}*" for y in med.index], fontsize=8.5, rotation=0)
    a.set_title("Days under water restrictions", loc="left", fontsize=11, color=ink, fontweight="bold")
    a.legend(loc="upper left", frameon=False, fontsize=8.5, labelcolor=ink2)
    a.grid(True, axis="y", color=grid, linewidth=0.7, zorder=0)
    a.set_facecolor(surface)
    a.tick_params(colors=ink2, length=0)
    a.yaxis.label.set_color(ink2)
    for side in a.spines.values():
        side.set_visible(False)
    towns = CO.fetch().set_index("insee")
    g = towns.loc[t.index]
    box = g.total_bounds
    # two plain facts, not a count of signs: the rule forbids adding them into a score
    small, wet = t["small"].fillna(False).astype(bool), t["irrigated"].fillna(False).astype(bool)
    kinds = {"small farms": (small & ~wet, "#2a78d6"), "half of the land irrigated": (wet & ~small, "#eb6834"), "both": (small & wet, "#4a3aa7"),
             "neither": (~small & ~wet, other)}
    unknown = t["farms"] < MIN_FARMS
    for mask, col in kinds.values():
        s = g[(mask & ~unknown).to_numpy()]
        if len(s):
            s.plot(ax=b, color=col, edgecolor=surface, linewidth=0.7)
    if unknown.any():
        g[unknown.to_numpy()].plot(ax=b, facecolor=surface, edgecolor="#a9a8a1", linewidth=0.6, hatch="////")
    b.set_title("Small farms, and farms that need irrigation", loc="left", fontsize=11, color=ink, fontweight="bold")
    b.legend(handles=[*(Patch(color=col, label=k) for k, (mask, col) in kinds.items() if (mask & ~unknown).any()), Patch(facecolor=surface, edgecolor="#a9a8a1", hatch="////", label="under 10 farms")], loc="upper left",
             bbox_to_anchor=(0, -0.01), ncol=2, frameon=False, fontsize=8.5, labelcolor=ink2, columnspacing=0.9, handlelength=1.4)
    level = {"Confident": "#0d366b", "Probable": "#4289dd", "Possible": "#b9d6f7", "none": other}
    for k, col in level.items():
        s = g[(t["competing"] == k).to_numpy()]
        if len(s):
            s.plot(ax=c, color=col, edgecolor=surface, linewidth=0.7)
    for r in g[t["competing"].isin(["Confident", "Probable"]).to_numpy()].itertuples():
        p = r.geometry.representative_point()
        dx, dy = {"Bompas": (-14, -14), "Sainte-Marie-la-Mer": (8, -16), "Pia": (-14, 4)}.get(r.name, (-18, 6))      # neighbours: one label each way
        c.annotate(r.name, (p.x, p.y), xytext=(dx, dy), textcoords="offset points", ha="right" if dx < 0 else "center", va="center", fontsize=8, color=ink, bbox={"boxstyle": "round,pad=0.12", "fc": surface, "ec": "none", "alpha": 0.85})
    c.set_title("Drinking water and farming compete", loc="left", fontsize=11, color=ink, fontweight="bold")
    c.legend(handles=[Patch(color=v, label=k.lower() if k != "none" else "not shown") for k, v in level.items()], loc="upper left", bbox_to_anchor=(0, -0.01), ncol=2, frameon=False, fontsize=8.5,
             labelcolor=ink2, columnspacing=0.9, handlelength=1.4)
    for ax in (b, c):
        ax.set(xlim=(box[0] - 1000, box[2] + 1000), ylim=(box[1] - 1000, box[3] + 1000))
        ax.set_axis_off()
    a.annotate(f"* to {pd.read_parquet(RESTRICTIONS, columns=['date'])['date'].max():%d %B %Y}", (1, -0.13), xycoords="axes fraction", ha="right", fontsize=8, color=ink2)
    fig.suptitle("Restrictions, farms and competing uses in the Roussillon plain", x=0.015, y=0.95, ha="left", fontsize=13.5, color=ink, fontweight="bold")
    fig.savefig(FIGURE, dpi=150, facecolor=surface)
    plt.close(fig)


def main():
    units = pd.read_csv(CC.UNITS_CSV, dtype={"insee": str})
    codes = sorted(units["insee"].unique())
    v = pd.read_parquet(RESTRICTIONS)
    days = restriction_days(v, set(codes))
    t = signs(pd.read_parquet(INTERIM / "ra2020_communes_66.parquet")).reindex(codes)
    names = CO.fetch().set_index("insee")["name"]
    t.insert(0, "name", names.reindex(codes))
    t["unit"] = units.sort_values("km2").drop_duplicates("insee", keep="last").set_index("insee")["unit"].reindex(codes)
    co = gpd.read_parquet(FZ.COMMUNES).set_index("insee")
    t["competing"] = competing(co).reindex(codes).fillna("none")
    t["drinking_share"] = (co["pumped_drinking_water"] / co["pumped"]).reindex(codes)
    t["farm_share"] = (co["pumped_irrigation"] / co["pumped"]).reindex(codes)
    t.to_parquet(OUT)
    r = CC.compute()
    c = cost(pd.read_csv(TYPES), CC.per_hectare(r["mm"]))
    ha = CC.SHARE * (r["mix"].mul(r["table"]["census_ha"], axis=0)).sum()
    fruit, veg = ha[["orchard_deciduous", "citrus"]].sum(), ha[["vegetable", "artichoke"]].sum()
    loss = (fruit * c.loc["fruit", "loss_eur_ha"] + veg * c.loc["vegetables", "loss_eur_ha"]) / 1e6
    jobs = fruit * c.loc["fruit", "jobs_lost_ha"] + veg * c.loc["vegetables", "jobs_lost_ha"]
    med, lo, hi = (days.groupby(level="year").agg(f).astype(int) for f in ("median", "min", "max"))
    timeline = pd.DataFrame({"surface water, alert or above": [f"{a} ({b} to {d})" for a, b, d in zip(med["SUP", "alert"], lo["SUP", "alert"], hi["SUP", "alert"])], "of which crisis": med["SUP", "crisis"],
                             "groundwater, alert or above": [f"{a} ({b} to {d})" for a, b, d in zip(med["SOU", "alert"], lo["SOU", "alert"], hi["SOU", "alert"])], "of which crisis ": med["SOU", "crisis"]}, index=med.index)
    same = int((lo["SOU", "alert"] == hi["SOU", "alert"]).sum())
    e = r["all"].groupby(["aquifer", "estimate", "way", "capacity", "formula", "leak", "area"])["total"].sum()
    gain = e.groupby(level="aquifer").min().sum(), e.groupby(level="aquifer").max().sum()
    ra = pd.read_parquet(INTERIM / "ra2020_communes_66.parquet")
    output = ra.loc[ra["indicator"] == "standard_output_keur", "value"].sum() / 1000
    judged = t[t["farms"] >= MIN_FARMS]
    three = judged[judged[list(SIGNS)].fillna(False).all(axis=1)].sort_values("farms", ascending=False)
    two = list(judged.loc[(judged["small"].fillna(False) & judged["irrigated"].fillna(False)).astype(bool), "name"])
    first = pd.read_parquet(CC.OUT)
    first = first[first["robust"]].drop_duplicates("insee").set_index("insee")
    who = t.loc[first.index]
    k = t[t["competing"] != "none"].sort_values(["competing", "name"])
    mark = lambda x: "unknown" if pd.isna(x) else ("yes" if x else "no")  # noqa: E731
    text = f"""# Restrictions, farms and competing uses, by commune (final plan step 11)

<!-- Generated by src.analysis.farms_and_uses; do not edit by hand. -->

A small description of the subject's "social vulnerability" and "use conflicts". Rule: `docs/analysis_plan_v3.md` §9 item 21, written before the communes were classified. It is about places, not people. No model reads it.
Figure: `reports/figures/farms_and_uses.png`.

## Days under restriction

Days a year at the median commune of the 78 of the groundwater plan (range over the communes); {med.index.max()} stops on {v["date"].max():%d %B}.

{timeline.to_markdown()}

- Groundwater was under restriction at the median commune in every year since {next(y for y in med.index if (med.loc[y:, ("SOU", "alert")] > 0).all())}, and at crisis level for {med.loc[2024, ("SOU", "crisis")]} days in 2024.
- For groundwater, every commune of the plain has the same number of days in {same} of the {len(med)} years: the restrictions are shared, so they do not say who suffers most. Surface water differs more, by river.

## Signs of fragile farming

{len(judged)} communes have at least {MIN_FARMS} farms. Signs: small farms in {judged["small"].fillna(False).sum()} communes, dependence on irrigation in {judged["irrigated"].fillna(False).sum()} ({judged["irrigated"].isna().sum()} unknown),
ageing managers in {judged["ageing"].fillna(False).sum()} ({judged["ageing"].isna().sum()} unknown). The three together: {", ".join(f"{n} ({f:.0f} farms)" for n, f in zip(three["name"], three["farms"])) or "none"}.
Small farms **and** dependence on irrigation: {", ".join(two) or "no commune where both are known"}. The irrigated land belongs mostly to larger fruit and vegetable farms, along the Têt and around Elne.

**In the communes that step 8 puts first,** the mean output per farm is {who["standard_output_per_farm_keur"].min():.0f},000 to {who["standard_output_per_farm_keur"].max():.0f},000 €: the farms concerned are mostly not the small ones.

{pd.DataFrame({"commune": who["name"], "farms": who["farms"].astype(int), "output per farm (thousand €)": who["standard_output_per_farm_keur"].round(0), "farmland irrigated": who["irrigated_share_pct"].map("{:.0f}%".format), **{v2: who[k2].map(mark) for k2, v2 in SIGNS.items()}}).to_markdown(index=False)}

## Drinking water and farming on the same water

{len(k)} communes: each use takes at least a fifth of the groundwater declared there, and more is pumped than the rain puts back.

{pd.DataFrame({"commune": k["name"], "level": k["competing"].str.lower(), "drinking water": k["drinking_share"].map("{:.0%}".format), "farming": k["farm_share"].map("{:.0%}".format), "management unit": k["unit"]}).to_markdown(index=False)}

"Possible" means only with Météo-France's lower recharge (`docs/results_zones.md`). This says that two uses draw on the same short resource. It does not say that people are in conflict.

## What less thirsty crops would cost farmers

Standard output (potential production at average prices, not income) of irrigating farms, census 2020:

{pd.DataFrame({"replaced by vines": c.index, "output (€ per ha)": c["output_eur_ha"].round(-2).map("{:,.0f}".format), "vines (€ per ha)": c["vines_eur_ha"].round(-2).map("{:,.0f}".format), "loss (€ per ha)": c["loss_eur_ha"].round(-2).map("{:,.0f}".format), "jobs lost per 100 ha": (c["jobs_lost_ha"] * 100).round(0), "loss per m³ left in the aquifer (€)": c["loss_eur_m3"].round(1)}).to_markdown(index=False)}

- For one tenth of the irrigated land of the plain (step 8), about {loss:.0f} million € of output a year and {round(jobs, -1):.0f} full-time jobs. The département's farms produce {output:.0f} million €.
- The vines of the sheet belong to farms that irrigate; vines without irrigation may give less, so the loss is a low estimate.
- **Read with step 8:** the farmer loses the same wherever the water came from, but the aquifers gain only where it came from a well. Changing one tenth of the land everywhere would cost {loss * 1e6 / gain[1]:.1f} to {loss * 1e6 / gain[0]:.1f} € per m³ gained by the two
  aquifers together; changing fruit trees watered from a well, {c.loc["fruit", "loss_eur_m3"]:.1f} €.

## What it does not say

- A farm is counted where its main site is. Means per farm hide the spread: one large farm lifts a commune of small ones.
- No figure on incomes, debts, tenants or seasonal workers was found by commune. "Fragile" here means three public signs, nothing more.
"""
    OUT_MD.write_text(text, encoding="utf-8")
    figure(days, t)
    print(text)


if __name__ == "__main__":
    main()
