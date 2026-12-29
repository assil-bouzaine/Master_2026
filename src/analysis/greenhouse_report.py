"""Report and figure of the greenhouse question (plan v3 §9 item 23; Gate 3 of docs/final_plan.md).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c .venv/bin/python -m src.analysis.greenhouse_report

Runs src.dataset.greenhouse (about 40 s) and writes docs/results_greenhouse.md and reports/figures/greenhouse.png.
"""
import json

import numpy as np
import pandas as pd

from src.analysis import farms_and_uses as FU
from src.config import FIGURES, INTERIM, RAW, ROOT
from src.dataset import functional_zones as FZ
from src.dataset import greenhouse as G
from src.ingest import greenhouses as GH

OUT, FIGURE = ROOT / "docs" / "results_greenhouse.md", FIGURES / "greenhouse.png"
SURFACE, INK, INK2, OTHER, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3dd", "#e1e0d9"
LIGHT, DARK = "#84b9f3", "#0d366b"
RAMP, STEPS = ("#b9d6f7", "#84b9f3", "#4289dd", "#1f5fb0", "#0d366b"), (0, 5, 10, 20, 40)          # hectares of roof: lower bound of each colour
CASE = {("well", "lost"): "well, roof water led away", ("well", "kept"): "well, roof water kept", ("canal", "lost"): "canal, roof water led away", ("canal", "kept"): "canal, roof water kept"}
SMALL_FARM_EUR = FU.SMALL_KEUR * 1000


def ranges(ax, low, mean, high, labels, title, xlabel):
    y = np.arange(len(low))[::-1]
    ax.hlines(y, low, high, color=LIGHT, linewidth=6, zorder=2, capstyle="round")
    ax.scatter(mean, y, s=64, color=DARK, edgecolors=SURFACE, linewidths=1.6, zorder=3)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9.5, color=INK)
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold", pad=10)
    ax.set_xlabel(xlabel, fontsize=9.5, color=INK2)
    ax.grid(True, axis="x", color=GRID, linewidth=0.8, zorder=0)
    ax.set_facecolor(SURFACE)
    ax.tick_params(colors=INK2, length=0, labelsize=9)
    for label in ax.get_yticklabels():
        label.set_color(INK)
    for side in ax.spines.values():
        side.set_visible(False)


def figure(s, n, t, towns):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    fig = plt.figure(figsize=(16.5, 5.6), facecolor=SURFACE)
    a, b, m = (fig.add_axes(box) for box in ([0.17, 0.2, 0.25, 0.58], [0.535, 0.2, 0.2, 0.58], [0.765, 0.17, 0.225, 0.63]))
    names = [f"{kind}: {CASE[w, r]}" for kind, w, r in zip(s["kind"], s["water"], s["roof"])]
    ranges(a, s["low"] / 1000, s["mean"] / 1000, s["high"] / 1000, names, "Groundwater gained or lost", "thousand m³ per hectare of roof and per year")
    a.axvline(0, color=INK2, linewidth=1.5, zorder=1)
    a.set_xticks(range(-12, 9, 4))
    ranges(b, n["low"], n[["low", "high"]].mean(axis=1), n["high"], list(n.index), "Nitrogen washed down to the groundwater", "kg per hectare and per year")
    b.set_xlim(left=-12)
    g = towns.assign(ha=t["roof_m2"] / 1e4)
    g[g["ha"] == 0].plot(ax=m, color=OTHER, edgecolor=SURFACE, linewidth=0.7)
    for i, lo in enumerate(STEPS):
        c = g[(g["ha"] > lo if lo == 0 else g["ha"] >= lo) & (g["ha"] < (STEPS[i + 1] if i + 1 < len(STEPS) else np.inf))]
        if len(c):
            c.plot(ax=m, color=RAMP[i], edgecolor=SURFACE, linewidth=0.7)
    box = g.total_bounds
    m.set(xlim=(box[0] - 1000, box[2] + 1000), ylim=(box[1] - 1000, box[3] + 1000))
    m.set_axis_off()
    for r in g.sort_values("ha", ascending=False).head(3).itertuples():
        q = r.geometry.representative_point()
        dx, dy = {"Pézilla-la-Rivière": (-34, 26), "Perpignan": (4, -4)}.get(r.name, (0, 0))
        m.annotate(r.name, (q.x, q.y), xytext=(dx, dy), textcoords="offset points", ha="center", va="center", fontsize=8.5, color=INK, bbox={"boxstyle": "round,pad=0.15", "fc": SURFACE, "ec": "none", "alpha": 0.88},
                   arrowprops={"arrowstyle": "-", "color": INK2, "lw": 0.8} if abs(dx) > 10 else None)
    m.set_title("Greenhouse roofs today, by commune", loc="center", fontsize=11, color=INK, fontweight="bold", pad=10)
    m.legend(handles=[Patch(color=OTHER, label="none"), *(Patch(color=c, label=k) for c, k in zip(RAMP, ("under 5 ha", "5 to 10", "10 to 20", "20 to 40", "40 and more")))], loc="upper center",
             bbox_to_anchor=(0.5, 0.0), ncol=3, frameon=False, fontsize=9, labelcolor=INK2, columnspacing=1.1, handlelength=1.3)
    fig.suptitle("One hectare of rain-fed olive grove turned into a greenhouse", x=0.012, y=0.95, ha="left", fontsize=14, color=INK, fontweight="bold")
    fig.text(0.012, 0.02, "Bar: lowest to highest of all combinations of assumptions. Dot: their mean (left), middle of the range (centre).", fontsize=9, color=INK2)
    fig.savefig(FIGURE, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def k(x):
    return f"{round(x, -2) + 0:,.0f}"


def main():
    towns = G.units()
    parcels = G.olive_parcels(G.OLIVE_YEAR, towns)
    perc, rain = G.olive_grove(parcels)
    e = G.effects(perc, rain)
    s, n, f, u = G.summary(e), G.nitrogen(), G.figures(), G.profiles()
    p = G.mapped(towns)
    t = G.by_commune(p, towns, parcels)
    e.to_parquet(G.OUT, index=False), t.reset_index().to_parquet(G.OUT_MAP, index=False), u.to_parquet(G.OUT_PROFILES, index=False), G.farm_facts(towns).to_parquet(G.OUT_FARMS, index=False)
    h = G.olive_history(towns, GH.load().geometry.to_numpy())
    near = {r: G.association(G.near_points(r)).set_index("layer") for r in (G.RADIUS_KM, *G.OTHER_RADII)}
    lo, hi = f["low"], f["high"]
    figure(s, n, t, towns)

    mean_perc, low_perc = np.mean(list(perc.values())) * 10, G.meteo_france(parcels) * 10
    case = lambda kind, w, r: s[(s["kind"] == kind) & (s["water"] == w) & (s["roof"] == r)].iloc[0]  # noqa: E731
    wells = s[(s["water"] == "well") & (s["roof"] == "lost")]
    away = s[(s["water"] == "canal") & (s["roof"] == "lost")]
    kept = s[(s["water"] == "canal") & (s["roof"] == "kept")]
    table = pd.DataFrame({"greenhouse": s["kind"], "water and roof": [CASE[a, b] for a, b in zip(s["water"], s["roof"])], "rain": s["rain"].map(k), "pumping": s["pumping"].map(k), "drainage leaking down": s["drainage"].map(k),
                          "total: mean": s["mean"].map(k), "lowest to highest": [f"{k(a)} to {k(b)}" for a, b in zip(s["low"], s["high"])], "verdict": s["direction"]})
    nt = pd.DataFrame({"land use": n.index, "nitrogen leached (kg)": [f"{a:,.0f} to {b:,.0f}" for a, b in zip(n["low"], n["high"])], "clean water to dilute it to 50 mg/L (m³)": [f"{k(a)} to {k(b)}" for a, b in zip(n["water_low"], n["water_high"])],
                       "same, in hectares of olive grove": [f"{a / mean_perc:.0f} to {b / mean_perc:.0f}" for a, b in zip(n["water_low"], n["water_high"])]})
    c = pd.read_parquet(FU.OUT)
    olive = parcels.assign(ha=parcels.area / 1e4).groupby("insee")["ha"].sum()
    small = c["small"].reindex(olive.index)
    known = olive[small.notna()]
    days = FU.restriction_days(pd.read_parquet(FU.RESTRICTIONS), set(towns.index)).groupby(level="year").median()["SOU", "alert"]
    ratio = lo["size_weight_greenhouse"] / lo["size_weight_olive"]
    price = lo["structure_price"] * 1e4, hi["structure_price"] * 1e4
    a = p.groupby("aquifer")["m2"].agg(["size", "sum"])
    outcrop = {name: shape.area for name, shape in FZ.outcrops().items()}
    ground = pd.DataFrame({"aquifer at the surface": a.index, "greenhouses": a["size"], "roof (ha)": (a["sum"] / 1e4).round(1), "share of its outcrop": [f"{v / outcrop[i]:.2%}" if i in outcrop else "" for i, v in a["sum"].items()],
                           "rain recharge taken (m³ a year)": [k(p.loc[p["aquifer"] == i, "lost_m3_100"].sum()) if i in outcrop else "" for i in a.index]}).sort_values("greenhouses", ascending=False)
    lost = [p[f"lost_m3_{mm}"].sum() for mm in (150, 100, 50)]
    top = t.sort_values("roof_m2", ascending=False).head(8)
    crops = u[u["crop"]]
    level = u.set_index("land use")["water_level"]
    main_a, far_a = near[G.RADIUS_KM].loc["alluvium"], near[3.0].loc["alluvium"]
    assert main_a["lo"] < 0 < main_a["hi"] and far_a["lo"] > 0 and h.set_index("year")["with_greenhouse"].loc[2020:].eq(0).all() and days.loc[2023:2025].ge(365).all() and \
        away["high"].max() > mean_perc and all(G.direction(a + mean_perc - low_perc, b + mean_perc - low_perc) == d for a, b, d in zip(s["low"], s["high"], s["direction"])), "the sentences below no longer fit the numbers"
    figures = pd.read_csv(G.FIGURES_CSV, dtype={"page": str})
    titles = {key: d["title"] for key, d in json.loads((RAW / "documents" / "documents.json").read_text()).items()}
    sources = figures.groupby("document", sort=False)["page"].agg(lambda v: ", ".join(dict.fromkeys(v)))
    text = f"""# One hectare of olive grove turned into an intensive greenhouse (Gate 3 of the final plan)

<!-- Generated by src.analysis.greenhouse_report; do not edit by hand. -->

The subject's first question: *"Comment la conversion d'une oliveraie traditionnelle en serre intensive (changement d'usage) impacte-t-elle à la fois la recharge des nappes, la qualité chimique de l'eau (nitrates) et la
vulnérabilité sociale des petits agriculteurs ?"* Rule: `docs/analysis_plan_v3.md` §9 item 23, written before the computation. Figure: `reports/figures/greenhouse.png`. A description under stated assumptions, not advice.

## In short

- **Recharge: what decides is the water source and the roof.** Watered from a well, with its roof water led away, one hectare costs groundwater {k(-wells["high"].max())} to {k(-wells["low"].min())} m³ a year in every case. Watered by a canal, with the roof
  water let into the ground, it gives {k(kept["low"].min())} to {k(kept["high"].max())} m³ more than the grove did. The grove itself lets {min(perc.values()):.0f} to {max(perc.values()):.0f} mm of rain through, out of {rain:.0f}.
- **Nitrates: this is the worst effect, and no water choice removes it.** A greenhouse washes down {n.loc["soil-grown", "low"]:.0f} to {n.loc["soilless, free drainage", "high"]:.0f} kg of nitrogen per hectare and year, a grove {n.loc["olive grove", "high"]:.0f} at most. Diluting that to the drinking-water limit takes the
  recharge of {n.loc["soil-grown", "water_low"] / mean_perc:.0f} to {n.loc["soilless, free drainage", "water_high"] / mean_perc:.0f} hectares of olive grove, or {n.loc["soil-grown", "water_low"] / low_perc:.0f} to {n.loc["soilless, free drainage", "water_high"] / low_perc:.0f} with Météo-France's lower recharge. Collecting and reusing the drainage cuts it by 85 %.
- **It has already happened in the plain.** At Pia, BRGM measured {lo["pia_discharge_nitrate"]:,.0f} mg/L of nitrate in the water leaving a soilless greenhouse and traced the nitrate of the shallow aquifer there to it (BRGM/RP-52745-FR, 2003). Around Pia as a whole, wastewater was the main source.
- **Small farmers: more output per hectare, but a price they can hardly pay, and a need for water that is restricted.** In the region's farm-size rule one hectare of greenhouse counts as {ratio:.0f} hectares of olives. Its bare structure costs {price[0]:,.0f} to {price[1]:,.0f} €,
  or {price[0] / SMALL_FARM_EUR:.1f} to {price[1] / SMALL_FARM_EUR:.0f} years of the whole output of a farm at the limit of a "small farm". Groundwater was under restriction all year in 2023, 2024 and 2025; a rain-fed grove does not feel it.
- **The change in the example is not happening here.** Registered olive land grows ({h["ha"].iloc[0]:.0f} ha in {h["year"].iloc[0]}, {h["ha"].iloc[-1]:.0f} in {h["year"].iloc[-1]}). At most {h["with_greenhouse"].max()} olive parcels have held a greenhouse since 2015, none since 2020.

## Water: one hectare, in m³ a year

Mean of each effect; the last columns give every combination of six soils, two water needs and drainage that leaks or not. "Kept" is the best case: all the roof water enters the ground or replaces pumped water.

{table.to_markdown(index=False)}

- Rain and drainage act on the aquifer at the surface, pumping on the aquifer the well reaches, often the Pliocene below. A loss in one is not made good by a gain in the other.
- **Clean rain is replaced by drainage full of nitrate.** With canal water and the roof water led away, the amount that reaches the shallow aquifer is about the same on average ({k(away["mean"].mean())} m³), but it can be anything from nothing at all to more than twice
  what the grove let through ({k(away["low"].min())} to {k(away["high"].max())} m³).
- Water applied: {k(u.set_index("land use").loc["soil-grown", "water_low"])} to {k(u.set_index("land use").loc["soil-grown", "water_high"])} m³ in soil, {k(u.set_index("land use").loc["soilless", "water_low"])} to {k(u.set_index("land use").loc["soilless", "water_high"])} soilless. The grove needs none.

## Is it a "very high" water use, as the subject writes?

The crops usually irrigated here take {k(crops["water_mean"].min())} (citrus) to {k(crops["water_mean"].max())} m³ (vegetables) when they are watered from a well. By the rule: a soilless greenhouse is **{level["soilless"]}**, a soil-grown one is **{level["soil-grown"]}**,
like an orchard or a field of vegetables, and the rain-fed grove is **{level["olive grove"]}**. The plant itself does not drink more under a roof: its demand is lower there than outside (Orgaz et al. 2005). A greenhouse takes more because no rain helps it and because it is cropped all year.

## Nitrates: one hectare, per year

{nt.to_markdown(index=False)}

- The grove: from no fertiliser to the regional dose, counted as if the trees took nothing. The greenhouses: measured below real crops at Almería (Spain), a warmer place; we found no such measurement for the Roussillon.
- The official water plan says the same in words: nitrate pollution "en particulier pour les activités sous serres" (SAGE 2020, p. 53).

**Nitrate near the greenhouses that exist.** At the {int(main_a["points"])} points of the alluvium, nitrate does not follow the share of greenhouses within 1 km (rank correlation {main_a["rho"]:+.2f}, interval {main_a["lo"]:+.2f} to {main_a["hi"]:+.2f}); nor in the Pliocene ({near[1.0].loc["Pliocene", "rho"]:+.2f},
{near[1.0].loc["Pliocene", "lo"]:+.2f} to {near[1.0].loc["Pliocene", "hi"]:+.2f}). 1 km was the radius chosen beforehand. At 0.5 km the picture is the same ({near[0.5].loc["alluvium", "rho"]:+.2f}). At 3 km there is more nitrate in the alluvium where there are more greenhouses ({far_a["rho"]:+.2f}, {far_a["lo"]:+.2f} to {far_a["hi"]:+.2f}): such a circle covers
28 km², so this describes whole market-gardening districts, not the effect of a greenhouse.

## Small farmers: facts side by side, no score

| Fact | Traditional olive grove | Greenhouse |
|---|---|---|
| Weight of one hectare in the regional farm-size rule | {lo["size_weight_olive"]} | {lo["size_weight_greenhouse"]:.0f} |
| Price of the bare structure, per hectare | none | {price[0]:,.0f} € (plastic) to {price[1]:,.0f} € (glass), without heating, irrigation or land |
| Same, in years of output of a farm at the census's "small" limit (100,000 €) | | {price[0] / SMALL_FARM_EUR:.1f} to {price[1] / SMALL_FARM_EUR:.0f} |
| Needs water while groundwater is restricted | no | every week |
| Farms in the département (census 2020) | not published apart | {lo["greenhouse_farms"]:.0f} grow vegetables under glass or plastic, {lo["heated_greenhouse_farms"]:.0f} of them heated |

- Days with groundwater under alert or worse, median commune: {", ".join(f"{int(v)} in {y}" for y, v in days.loc[2020:2025].items())}.
- Of the {olive.sum():.0f} ha of registered olives in {G.OLIVE_YEAR}, {known[small[small.notna()].astype(bool)].sum():.0f} ha lie in communes where the average farm is small, {known[~small[small.notna()].astype(bool)].sum():.0f} ha where it is not; for the others the census gives no answer.
- Jobs: the census counts them for vegetables, not for olives, so they are not compared.

## The greenhouses that exist

{len(p):,} greenhouses in service in the 78 communes of the water plan, {p["m2"].sum() / 1e4:,.0f} ha of roof (IGN BD TOPO, {GH.snapshot().name}).

{ground.to_markdown(index=False)}

- Their roofs take {k(lost[0])} to {k(lost[2])} m³ of rain recharge a year ({k(lost[1])} with the main soil), nearly all from the alluvium. {p.loc[p["priority"], "m2"].sum() / p["m2"].sum():.0%} of the roof area stands in priority recharge zones.
- Most roof: {", ".join(f"{r.name} ({r.roof_m2 / 1e4:.0f} ha)" for r in top.itertuples(index=False))}.
- The map does not say which are cultivated, heated, soilless, covered with solar panels or abandoned.

**Olive parcels that hold at least {G.MIN_GREENHOUSE_M2} m² of today's greenhouses,** by year of the land register:

{h.assign(ha=h["ha"].round(0).astype(int))[["year", "parcels", "ha", "with_greenhouse"]].rename(columns={"parcels": "olive parcels", "with_greenhouse": "with a greenhouse"}).set_index("year").T.to_markdown()}

Part of the growth may be parcels that were not declared before.

## What it does not say

- Not counted: energy, plastic waste, pesticides, landscape, markets, subsidies, water rights. The chemistry of the soil can remove part of the nitrate on its way down.
- **Our recharge is probably too high** (added after the first results). At the same olive parcels Météo-France's own soil model lets {low_perc / 10:.0f} mm through where ours lets {mean_perc / 10:.0f}. With theirs, the rain lost under a roof is smaller and the hectares needed to dilute the nitrate are
  {mean_perc / low_perc:.1f} times more. No verdict of the first table changes: it shifts every total by about {k(mean_perc - low_perc)} m³.
- The water and nitrogen of the greenhouses come from Almería and from trade figures, not from farms of the Roussillon.
- The balance is for one hectare. It says nothing about where in the plain a greenhouse would do most harm.

## Sources of the figures

Each figure is in `configs/greenhouse_figures.csv` with a quote; `tests/test_greenhouse.py` finds every quote again on its page. Pages are those of the file.

{chr(10).join(f"- {titles[d]} Page {v}." for d, v in sources.items())}
"""
    OUT.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
