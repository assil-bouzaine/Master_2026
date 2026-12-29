"""Report and figure of the crop change (plan v3 §9 item 20; step 8 of docs/final_plan.md).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c PFE_RESULTS=results/v5c \\
        .venv/bin/python -m src.analysis.crop_change_report

Computes the water balance (src.dataset.crop_change, about 10 s), reads the runs of the frozen model (src.explain.crop_change_heads, run it
first) and writes docs/results_crop_change.md and reports/figures/crop_change.png.
"""
import geopandas as gpd
import numpy as np
import pandas as pd

from src.config import DATASET_DIR, FIGURES, ROOT
from src.dataset import crop_change as CC
from src.explain.crop_change_heads import OUT as HEADS
from src.explain.crop_change_heads import RUN, TARGET
from src.ingest import communes as CO

OUT, FIGURE = ROOT / "docs" / "results_crop_change.md", FIGURES / "crop_change.png"
SURFACE, INK, INK2, OTHER, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3dd", "#e1e0d9"
RAMP = ("#b9d6f7", "#84b9f3", "#4289dd", "#1f5fb0", "#0d366b")
STEPS = (0, 10, 25, 50, 75)                         # thousand m³ a year: lower bound of each colour
CROPS = {"orchard_deciduous": "fruit trees", "citrus": "citrus", "vegetable": "vegetables", "artichoke": "artichokes", "maize": "maize"}
SOURCES = "census 2020: 31 % of the irrigated land on groundwater, 27 % on several sources"


def k(x):
    """Thousands of m³, without a minus sign on zero."""
    return f"{round(x / 1000) + 0:,}"


def groundwater_share(r):
    """Farm pumping over the water applied on the irrigated land of the census: (mean, lowest, highest over the soils) for the declared
    and for the study's volumes."""
    mm = r["mm"].assign(a=r["mm"]["need"] * r["mm"]["crop"].map(CC.FARM_TYPE).map(CC.water()["applied"]))
    totals = []
    for _, g in mm.groupby(["capacity", "formula"]):
        a = g.pivot(index="cell_id", columns="crop", values="a").loc[r["table"]["cell_id"], list(CC.FARM_TYPE)].to_numpy()
        totals.append(((a * r["mix"][list(CC.FARM_TYPE)].to_numpy()).sum(axis=1) * r["table"]["census_ha"].to_numpy() * 10).sum())
    t, totals = r["totals"], np.array(totals)
    study = (t["Pliocene", "study 2010"] + t["Quaternary", "study 2010"]).sum()
    return {name: (v / totals.mean(), v / totals.max(), v / totals.min()) for name, v in (("declared", r["declared"].sum()), ("study", study))}


def figure(s):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    towns = CO.fetch().set_index("insee")
    fig, axes = plt.subplots(2, 2, figsize=(13, 11), facecolor=SURFACE, gridspec_kw={"width_ratios": [1, 1.05]})
    fig.subplots_adjust(left=0.02, right=0.98, top=0.9, bottom=0.07, wspace=0.3, hspace=0.17)
    box = gpd.GeoSeries(towns.loc[s["insee"].unique(), "geometry"]).total_bounds
    for (m, p), aquifer in zip(axes, CC.AQUIFERS):
        t = s[s["aquifer"] == aquifer].set_index("insee")
        g = towns.loc[t.index].assign(v=t["mean"] / 1000, robust=t["robust"])
        towns.boundary.plot(ax=m, color="#a9a8a1", linewidth=0.3, zorder=1)
        for i, lo in enumerate(STEPS):
            hi = STEPS[i + 1] if i + 1 < len(STEPS) else np.inf
            c = g[(g["v"] >= lo) & (g["v"] < hi)]
            if len(c):
                c.plot(ax=m, color=RAMP[i], edgecolor=SURFACE, linewidth=0.7, zorder=2)
        if (g["v"] < 0).any():
            g[g["v"] < 0].plot(ax=m, color=OTHER, edgecolor=SURFACE, linewidth=0.7, zorder=2)
        g[g["robust"]].boundary.plot(ax=m, color=INK, linewidth=1.6, zorder=4)
        m.set(xlim=(box[0] - 1500, box[2] + 1500), ylim=(box[1] - 1500, box[3] + 1500))
        m.set_axis_off()
        m.set_title(f"{aquifer}: water gained each year", loc="left", fontsize=11.5, color=INK, fontweight="bold")
        top = t[t["rank"] <= 12].sort_values("rank", ascending=False)
        y = np.arange(len(top))
        p.hlines(y, top["low"] / 1000, top["high"] / 1000, color="#84b9f3", linewidth=5, zorder=2)
        p.scatter(top["mean"] / 1000, y, s=60, color="#0d366b", edgecolors=SURFACE, linewidths=1.2, zorder=3)
        p.axvline(0, color=INK2, linewidth=1, zorder=1)
        p.set_yticks(y)
        p.set_yticklabels(top["name"], fontsize=9.5)
        for label, robust in zip(p.get_yticklabels(), top["robust"]):
            label.set_color(INK if robust else INK2)
            label.set_fontweight("bold" if robust else "normal")
        p.set_xlabel("thousand m³ a year (dot: mean, bar: lowest to highest)", color=INK2, fontsize=9.5)
        p.set_title("First twelve communes (bold: robust first choice)", loc="left", fontsize=11, color=INK)
        p.grid(True, axis="x", color=GRID, linewidth=0.7, zorder=0)
        p.set_facecolor(SURFACE)
        p.tick_params(colors=INK2, length=0)
        for side in p.spines.values():
            side.set_visible(False)
    names = ["under 10", "10 to 25", "25 to 50", "50 to 75", "75 and more"]
    fig.legend(handles=[Patch(color=OTHER, label="a loss"), *(Patch(color=c, label=n) for c, n in zip(RAMP, names)), Patch(facecolor="none", edgecolor=INK, linewidth=1.6, label="robust first choice")],
               title="thousand m³ a year", loc="lower left", bbox_to_anchor=(0.02, 0.0), ncol=7, frameon=False, fontsize=9, title_fontsize=9, labelcolor=INK2, alignment="left")
    fig.suptitle("If one tenth of the irrigated land became vines without irrigation", x=0.02, y=0.965, ha="left", fontsize=14, color=INK, fontweight="bold")
    fig.savefig(FIGURE, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def first_table(s, aquifer, n=10):
    t = s[(s["aquifer"] == aquifer) & (s["rank"] <= n)]
    return pd.DataFrame({"": t["rank"], "commune": np.where(t["robust"], "**" + t["name"] + "**", t["name"]), "management unit": t["unit"],
                         "gain: lowest": t["low"].map(k), "mean": t["mean"].map(k), "highest": t["high"].map(k), "less pumping": t["pumping"].map(k),
                         "less irrigation leaking": t["return_flow"].map(k), "rain": t["rain"].map(k), "m³ per hectare changed": t["per_ha"].round(-1).map("{:,.0f}".format),
                         "worst rank": t["worst_rank"]}).to_markdown(index=False)


def totals_text(e, aquifer):
    t = e[e["aquifer"] == aquifer].groupby(["estimate", "way", "capacity", "formula", "leak", "area"])[["pumping", "return_flow", "rain", "total"]].sum() / 1e6
    return t["total"].min(), t["total"].mean(), t["total"].max(), t.mean()


def heads_table():
    w = pd.read_parquet(DATASET_DIR / "wells.parquet").set_index("code_bss")
    h = pd.read_parquet(HEADS)
    h = h[h["code_bss"].isin(w.index[w["core"]])]
    q = h.groupby(["scenario", "code_bss"])["delta_head_m"].agg(["median", "min", "max"]).mul(100).unstack("scenario")
    return q, w.loc[q.index, ["nom_commune", "group"]]


def main():
    r = CC.compute()
    r["all"].to_parquet(CC.OUT_ALL, index=False)
    s, e = r["summary"], r["all"]
    s.to_parquet(CC.OUT, index=False)
    irrigated, winter = CC.compute(irrigated_vines=True), CC.compute(same_winter=True)
    share = groundwater_share(r)
    ha, hw = CC.per_hectare(r["mm"]), CC.per_hectare(winter["mm"]).set_index("crop")
    q, wells = heads_table()
    m = pd.read_csv(HEADS.parents[1] / RUN / "metrics_per_well.csv").query("split == 'test_drought' and variant == 'all'").set_index("code_bss")
    error = m["RMSE"].reindex(q.index)
    assert error.rank(ascending=False)["10963X0090/CARRIE"] == 2, "the sentence on CARRIE says second"
    both, pump, cover = (q["median"][c] for c in ("both", "pumping", "cover"))
    o = pd.read_csv(CC.OFFICIAL_CSV).pivot(index="unit", columns=["aquifer", "estimate"], values="mm3_per_year")
    over = pd.DataFrame({"farm share set by the plan": o["Pliocene"]["study_2010"], "registered in 2018": o["Pliocene"]["registered_2018"]})
    over["above its share"] = (over["registered in 2018"] - over["farm share set by the plan"]).clip(lower=0)
    over["part of the land watered from the Pliocene that would have to change"] = (over["above its share"] / over["registered in 2018"]).map(lambda v: f"{v:.0%}" if v > 0 else "none")
    above = [u for u in over.index if over.loc[u, "above its share"] > 0]
    pt, qt = (totals_text(e, a) for a in CC.AQUIFERS)
    pi, qi = (totals_text(irrigated["all"], a) for a in CC.AQUIFERS)
    pw, qw = (totals_text(winter["all"], a) for a in CC.AQUIFERS)
    names = lambda t, a: set(t[(t["aquifer"] == a) & t["robust"]]["name"])  # noqa: E731
    robust = {a: ", ".join(s[(s["aquifer"] == a) & s["robust"]]["name"]) for a in CC.AQUIFERS}
    lost = {a: sorted(names(s, a) - names(winter["summary"], a)) for a in CC.AQUIFERS}
    nw = {a: winter["summary"][winter["summary"]["aquifer"] == a]["class"].value_counts() for a in CC.AQUIFERS}
    n = {a: s[s["aquifer"] == a]["class"].value_counts() for a in CC.AQUIFERS}
    span = lambda t: [f"{a:+,.0f} ({b:+,.0f} to {c:+,.0f})" for a, b, c in zip(t["surface"].round(-1), t["surface_low"].round(-1), t["surface_high"].round(-1))]  # noqa: E731
    hw = hw.loc[ha["crop"]].reset_index()
    tab = pd.DataFrame({"crop replaced by vines": ha["crop"].map(CROPS), "watered from a well: the pumped aquifer keeps": ha["applied"].round(-2).map("{:,.0f}".format),
                        "watered by a canal: the aquifer at the surface": span(ha), "same, with equal winter evaporation": span(hw),
                        "groundwater share above which the surface aquifer gains": [f"{a:.0%} to {b:.0%}" for a, b in zip(np.minimum(ha["break_even_low"], hw["break_even_low"]), np.maximum(ha["break_even_high"], hw["break_even_high"]))]})
    lo, hi = min(ha["surface_low"].min(), hw["surface_low"].min()), max(ha["surface_high"].max(), hw["surface_high"].max())
    top = pd.DataFrame({"well": q.index, "commune": wells["nom_commune"], "aquifer": wells["group"], "level, both (cm)": both.round(1),
                        "range of the 10 seeds": [f"{a:.1f} to {b:.1f}" for a, b in zip(q["min"]["both"], q["max"]["both"])], "less pumping only": pump.round(1), "land cover only": cover.round(2)})
    top = top.sort_values("level, both (cm)", ascending=False).head(8)
    need = pd.concat([s[(s["aquifer"] == "Pliocene") & (s["unit"] == u)].head(3) for u in above])
    text = f"""# Where would less thirsty crops help each aquifer most? (final plan step 8)

<!-- Generated by src.analysis.crop_change_report; do not edit by hand. -->

The subject's own question. Rule: `docs/analysis_plan_v3.md` §9 item 20, written before any effect was computed. **The change:** in every commune, one tenth of the irrigated land
goes from orchards, vegetables, artichokes, maize and citrus to vines without irrigation. Everything is proportional. Figure: `reports/figures/crop_change.png`.

## In short

- **What decides is where the water comes from, not the crop's place on the map.** A field watered from an aquifer leaves {ha["applied"].min():,.0f} to {ha["applied"].max():,.0f} m³ per hectare a year in it. A field watered by a canal gives the aquifer below
  little or nothing, and can cost it water ({lo:,.0f} to {hi:+,.0f} m³): less irrigation water leaks down, and more rain only partly makes up for it.
- **Pliocene: {min(pt[0], pw[0]):.1f} to {pt[2]:.1f} Mm³ a year in total,** most of it in the Têt valley. First choices whatever the assumptions: {robust["Pliocene"]}.
- **Quaternary: {min(qt[0], qw[0]):.1f} to {qt[2]:.1f} Mm³ a year.** First choices: {robust["Quaternary"]}{f" ({', '.join(lost['Quaternary'])} no longer if winter evaporation is the same under both crops)" if lost["Quaternary"] else ""}.
- **The places with the most water are not those most in need.** The two units that pump more from the Pliocene than their official farm share are {" and ".join(above)}; the Têt valley is below its share.
- **The frozen model agrees on the cause.** Its levels rise by {both.median():.1f} cm at the median well and by more than 5 cm at {(both > 5).sum()} of 33, almost all of it from pumping less.

## Why it is a range: how much irrigation water comes from the ground?

| Source | Farm pumping | Share of the water applied on the irrigated land |
|---|---|---|
| Declared (BNPE, 2020 to 2024) | {r["declared"].sum() / 1e6:.1f} Mm³ a year | {share["declared"][0]:.0%} ({share["declared"][1]:.0%} to {share["declared"][2]:.0%} by soil) |
| Estimated by the official study (2010) | {o.xs("study_2010", axis=1, level=1).to_numpy().sum():.1f} Mm³ a year | {share["study"][0]:.0%} ({share["study"][1]:.0%} to {share["study"][2]:.0%} by soil) |
| Census 2020, counted in hectares | | 31 % groundwater only, 58 % with the farms that use several sources |

Cubic metres and hectares, counted by different services, give similar ranges.

## One hectare changed, in m³ a year

Mean, with the lowest and highest over the soils and the leaks.

{tab.to_markdown(index=False)}

- **Equal winter evaporation** was added after the first results. FAO-56 (table 12, note 1) warns that its starting coefficients, 0.30 for vines, rise a lot when rain wets the soil often, as in winter. If vines evaporate like the crop they
  replace from October to March, the canal-watered field costs the aquifer below water in nearly every case. For the Quaternary the total becomes {qw[0]:.1f} to {qw[2]:.1f} Mm³ and {nw["Quaternary"].get("gain", 0)} communes gain in every case instead of {n["Quaternary"].get("gain", 0)}; the Pliocene hardly changes
  ({pw[0]:.1f} to {pw[2]:.1f}). The tables below follow the rule as it was written.
- **If the new vines are irrigated by drip,** only the difference in need is saved: {ha.set_index("crop").loc["orchard_deciduous", "saved_if_vines_irrigated"] / ha.set_index("crop").loc["orchard_deciduous", "applied"]:.0%} of it for fruit trees. The totals become
  {pi[0]:.1f} to {pi[2]:.1f} Mm³ for the Pliocene and {qi[0]:.1f} to {qi[2]:.1f} for the Quaternary.

## Pliocene: the first ten communes (thousand m³ a year)

{first_table(s, "Pliocene")}

Bold: a robust first choice, among the first ten for each of the four ways to place the pumping, with a gain in every case. "Worst rank" is the lowest place it takes. Of the 78 communes, {n["Pliocene"].get("gain", 0)} gain in every case,
{n["Pliocene"].get("depends", 0)} depend on the assumptions and {n["Pliocene"].get("loss", 0)} lose in every case.

**Where the official share is exceeded** (farm pumping from the Pliocene, Mm³ a year; volumes of the groundwater plan and of the 2018 registration, which its authors call provisional):

{over.round(2).reset_index().rename(columns={"unit": "management unit"}).to_markdown(index=False)}

First communes in those two units: {"; ".join(f"{a.name} ({a.unit}, {k(a.low)} to {k(a.high)} thousand m³)" for a in need.itertuples())}.

## Quaternary: the first ten communes (thousand m³ a year)

{first_table(s, "Quaternary")}

Of the 78 communes, {n["Quaternary"].get("gain", 0)} gain in every case, {n["Quaternary"].get("depends", 0)} depend on the assumptions, mainly on how much is really pumped, and {n["Quaternary"].get("loss", 0)} lose in every case.

## What the frozen model says about the levels

`{RUN}` run forward from the start of the record with the same change; mean difference over {TARGET[0][:4]} to {TARGET[1][:4]}, median of 10 seeds. Nothing was trained.

{top.to_markdown(index=False)}

- At the median well: {both.median():.2f} cm for both causes, {pump.median():.2f} for less pumping alone, {cover.median():.2f} for the land cover alone.
- {(both < 1).sum()} of the 33 wells move by less than 1 cm.
- **How far to trust it.** The model received the declared volumes only, mostly without knowing the aquifer, and its soil receives no irrigation water. At CARRIE, the well that moves most, it misses the
  level by {error["10963X0090/CARRIE"]:.1f} m in the drought ({error.rank(ascending=False)["10963X0090/CARRIE"]:.0f}nd largest error of the 33 wells). This is a simulation under assumptions, not a measurement.

## Outside comparison

The plan itself expects farms to save 8 % of their Pliocene pumping, 1.14 Mm³ a year (PGRE, table 16). One tenth of the land changed gives {pt[0]:.1f} to {pt[2]:.1f} Mm³: about the same effort.

## What it does not say

- Not counted: leaks of the canals themselves (they stay if the canals keep their flow), leakage from the Quaternary down to the Pliocene, runoff, soils, income, markets and water rights.
- The volume of a unit is known, its place inside the unit is not: this is why few communes are robust.
- The unit borders were read from a map of the plan, with an error of a few hundred metres.
- Farm wells must not be placed with our graph: it gives the Pliocene 3.8 Mm³ of farm pumping in 2018 where the registration counted 9.6. They were "possible" links only, outside the main model.
"""
    OUT.write_text(text, encoding="utf-8")
    figure(s)
    print(text)


if __name__ == "__main__":
    main()
