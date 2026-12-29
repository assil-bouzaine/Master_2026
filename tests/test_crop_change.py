"""Checks of the crop change (src/dataset/crop_change.py, src/explain/crop_change_heads.py; plan v3 §9 item 20).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c .venv/bin/python -m tests.test_crop_change

1. the soil: its water balance closes, the irrigated crop never lacks water, the rain-fed evaporation equals a fine numerical solution
2. the water of the methods by hand, and limits (no loss at all when every hectare is under a perfect method)
3. pumping: the official volume of every unit is conserved whatever the way of sharing, and an absent aquifer gets nothing
4. effects: one commune and aquifer recomputed with plain Python for every combination; no change of land gives no effect; half gives half
5. the summary: classes, ranks and the robust flag recomputed by hand
6. the official table adds up to the plan's printed totals; the units' areas are close to the published ones
7. the model's land cover: no share changes nothing, and a whole conversion gives the coefficients of vines on the irrigated part
"""
import os

os.environ.setdefault("PFE_DATASET_DIR", "data/processed/dataset_v5c")          # the dataset of record; scripts/run_tests.py gives only PFE_DATASET

import itertools  # noqa: E402
import math  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src.dataset import crop_change as CC  # noqa: E402


def weather(weeks=600, places=5, seed=1):
    rng = np.random.default_rng(seed)
    rain = rng.gamma(0.35, 32, (weeks, places))
    etp = (22 - 16 * np.cos(2 * np.pi * np.arange(weeks) / 52))[:, None] * rng.uniform(0.8, 1.2, places)
    return rain, etp


def test_soil():
    rain, etp = weather()
    season = np.arange(len(rain)) % 52
    season = (season > 13) & (season < 40)
    for cap, formula in CC.SOILS:
        for irrigated in (None, season):
            perc, water = CC.soil(rain, etp, cap, formula, irrigated)
            assert (perc >= 0).all() and (water >= 0).all() and (water[~season] == 0).all()
            # storage rebuilt from the outputs: it must stay in the soil, and evaporation must not exceed the need
            s = np.full(rain.shape[1], cap / 2)
            for t in range(len(rain)):
                w = s + rain[t] + water[t]
                nxt = _next(s, rain[t], etp[t], water[t], cap, formula, irrigated is not None and irrigated[t])
                evaporated = w - nxt - perc[t]
                assert (nxt >= -1e-9).all() and (nxt <= cap + 1e-9).all()
                assert (evaporated >= -1e-9).all()
                assert formula == "bucket" or (evaporated <= etp[t] + 1e-9).all()        # the bucket's formula has no such limit
                if irrigated is not None and irrigated[t]:
                    assert np.allclose(evaporated, etp[t]) and (nxt >= cap / 2 - 1e-9).all()
                s = nxt
    # FAO-56 stress solved with 20,000 small steps
    for w0, e, cap in ((90.0, 35.0, 100), (40.0, 35.0, 100), (160.0, 20.0, 150), (5.0, 30.0, 200)):
        s = w0
        for _ in range(20000):
            s -= e / 20000 * min(1.0, s / (0.5 * cap))
        got = CC.soil(np.array([[w0 - cap / 2]]), np.array([[e]]), cap, "fao56")[0]
        left = _next(np.array([cap / 2]), np.array([w0 - cap / 2]), np.array([e]), 0.0, cap, "fao56", False)
        assert abs(min(s, cap) - left[0]) < 0.01 and abs(got[0, 0] - max(s - cap, 0)) < 0.01, (w0, s, left, got)


def _next(s, p, e, water, cap, formula, irrigated):
    """One week written a second time, place by place."""
    out = []
    for si, pi, ei, wi in zip(s, np.broadcast_to(p, s.shape), np.broadcast_to(e, s.shape), np.broadcast_to(water, s.shape)):
        w = si + pi + wi
        if irrigated:
            left = w - ei
        elif formula == "bucket":
            left = w * math.exp(-ei / cap)
        else:
            free = max(w - cap / 2, 0.0)
            left = w - ei if free >= ei else min(w, cap / 2) * math.exp(-(ei - free) / (cap / 2))
        out.append(min(left, cap))
    return np.array(out)


def test_water():
    m = pd.DataFrame({"micro": [0.8, 1.0], "sprinkler": [0.1, 0.0], "gravity": [0.1, 0.0]}, index=["x", "drip"])
    u = CC.water(m)
    assert math.isclose(u.loc["x", "applied"], 0.8 / 0.9 + 0.1 / 0.75 + 0.1 / 0.6)
    assert math.isclose(u.loc["x", "leak_low"], 0.1 / 0.6 * 0.4)
    assert math.isclose(u.loc["x", "leak_high"], 0.8 / 0.9 * 0.1 + 0.1 / 0.75 * 0.25 + 0.1 / 0.6 * 0.53)
    assert u.loc["drip", "leak_low"] == 0 and math.isclose(u.loc["drip", "applied"], 1 / 0.9)


def example():
    units = pd.DataFrame({"insee": ["a", "b", "b", "c"], "unit": ["Vallée du Tech", "Vallée du Tech", "Agly-Salanque", "Agly-Salanque"], "km2": [10.0, 6.0, 2.0, 5.0]})
    rest = [u for u in pd.read_csv(CC.OFFICIAL_CSV)["unit"].unique() if u not in set(units["unit"])]
    units = pd.concat([units, pd.DataFrame({"insee": [f"z{i}" for i in range(len(rest))], "unit": rest, "km2": 1.0})], ignore_index=True)
    t = pd.DataFrame(index=pd.Index(units["insee"].unique(), name="insee"))
    t["name"], t["unit"], t["cell_id"] = t.index, "u", "k"
    t["registered_ha"], t["census_ha"] = 100.0, 250.0
    for a, on in (("Pliocene", 0.25), ("Quaternary", 0.5)):
        t[f"on_{a}"], t[f"has_{a}_ha"], t[f"present_{a}"] = on, 40.0, True
    t.loc["c", ["present_Quaternary", "has_Quaternary_ha", "on_Quaternary"]] = [False, 0.0, 0.0]
    declared = pd.Series({i: 1000.0 * (k + 1) for k, i in enumerate(t.index)})
    mix = pd.DataFrame(0.0, index=t.index, columns=list(CC.FARM_TYPE))
    mix["orchard_deciduous"], mix["vegetable"] = 0.75, 0.25
    mm = pd.DataFrame([{"cell_id": "k", "crop": c, "capacity": cap, "formula": f, "need": 400.0 + 10 * i + cap / 10, "perc_crop": 120.0 + i, "perc_vine": 170.0 - cap / 10 + (f == "fao56"),
                        "perc_vine_irrigated": 190.0, "need_vine": 200.0} for (cap, f) in CC.SOILS for i, c in enumerate(CC.FARM_TYPE)])
    return units, t, declared, mix, mm


def test_pumping():
    units, t, declared, _, _ = example()
    v, totals, unit_declared = CC.pumping(units, t, declared)
    for (a, estimate, way) in v.columns:
        assert math.isclose(v[a, estimate, way].sum(), totals[a, estimate].sum(), rel_tol=1e-9), (a, estimate, way)
    assert (v.loc["c", "Quaternary"] == 0).all() and (v.loc["c", "Pliocene"] > 0).all()
    assert math.isclose(unit_declared.sum(), declared.sum())
    # commune b: 6/8 of it in the Tech unit, 2/8 in Agly-Salanque; by declared wells in the Tech unit: a 1000, b 2000 x 0.75
    tech, agly = totals["Pliocene", "study 2010"]["Vallée du Tech"], totals["Pliocene", "study 2010"]["Agly-Salanque"]
    want = tech * 1500 / 2500 + agly * 500 / (500 + 3000)
    assert math.isclose(v.loc["b", ("Pliocene", "study 2010", "declared wells")], want), "a commune in two units"


def test_effects(monkey=None):
    units, t, declared, mix, mm = example()
    v, _, _ = CC.pumping(units, t, declared)
    e = CC.effects(t, mix, v, mm)
    assert len(e) == len(t) * v.shape[1] * len(CC.SOILS) * 2 * 2
    use = CC.water()
    for a, estimate, way in v.columns:
        for (cap, f), leak, area in itertools.product(CC.SOILS, ("leak_low", "leak_high"), ("registered_ha", "census_ha")):
            g = mm[(mm["capacity"] == cap) & (mm["formula"] == f)].set_index("crop")
            ha = 0.10 * t.loc["a", area] * t.loc["a", f"on_{a}"]
            lost = sum(mix.loc["a", c] * g.loc[c, "need"] * use.loc[CC.FARM_TYPE[c], leak] for c in CC.FARM_TYPE)
            rain = sum(mix.loc["a", c] * (g.loc[c, "perc_vine"] - g.loc[c, "perc_crop"]) for c in CC.FARM_TYPE)
            want = 0.10 * v.loc["a", (a, estimate, way)] + (rain - lost) * ha * 10
            r = e[(e["insee"] == "a") & (e["aquifer"] == a) & (e["estimate"] == estimate) & (e["way"] == way) & (e["capacity"] == cap) & (e["formula"] == f)
                  & (e["leak"] == leak) & (e["area"] == area)]
            assert len(r) == 1 and math.isclose(r["total"].iloc[0], want, rel_tol=1e-9)
            assert math.isclose(r[["pumping", "return_flow", "rain"]].sum(axis=1).iloc[0], want, rel_tol=1e-9)
    share = CC.SHARE
    try:
        CC.SHARE = 0.0
        assert (CC.effects(t, mix, v, mm)["total"] == 0).all()
        CC.SHARE = share / 2
        assert np.allclose(CC.effects(t, mix, v, mm)["total"] * 2, e["total"])
    finally:
        CC.SHARE = share
    wet = CC.effects(t, mix, v, mm, irrigated_vines=True)
    assert (wet["pumping"] <= e["pumping"] + 1e-9).all() and (wet["pumping"] >= 0).all(), "vines that are irrigated too cannot save more"


def test_summary():
    e = pd.DataFrame([{"insee": i, "aquifer": "Pliocene", "estimate": s, "way": w, "capacity": 100, "formula": "x", "leak": k, "area": "y",
                       "pumping": p, "return_flow": 0.0, "rain": 0.0, "total": p + (5 if k == "h" else -5)}
                      for s, w, k in itertools.product("12", "ab", "lh") for i, p in ((f"c{n:02d}", 100.0 - 7 * n if not (n == 3 and w == "b") else 1.0) for n in range(15))])
    t = pd.DataFrame({"name": [f"c{n:02d}" for n in range(15)], "unit": "u", "registered_ha": 10.0, "census_ha": 4.0}, index=[f"c{n:02d}" for n in range(15)])
    s = CC.summary(e, t).set_index("insee")
    assert s.loc["c00", "rank"] == 1 and s.loc["c00", "robust"] and s.loc["c00", "low"] == 95 and s.loc["c00", "high"] == 105
    assert not s.loc["c03", "robust"] and s.loc["c03", "worst_rank"] > 10, "last in one way of sharing: not robust"
    assert s.loc["c14", "class"] == "depends" and s.loc["c13", "class"] == "gain" and s.loc["c00", "class"] == "gain"
    assert math.isclose(s.loc["c00", "per_ha"], 100 / (0.10 * 10.0)), "per hectare of the larger of the two areas"


def test_official():
    o = pd.read_csv(CC.OFFICIAL_CSV)
    total = o.groupby(["aquifer", "estimate"])["mm3_per_year"].sum()
    assert math.isclose(total["Pliocene", "study_2010"], 14.3) and math.isclose(total["Quaternary", "study_2010"], 18.8)       # PAGD tables 5 and 8
    assert math.isclose(total["Pliocene", "registered_2018"], 9.58)
    from src.ingest.management_units import UNITS
    u = pd.read_csv(CC.UNITS_CSV, dtype={"insee": str})
    assert set(u["unit"]) == set(UNITS) == set(o["unit"]) and u["insee"].nunique() == 78
    for unit, (_, km2) in UNITS.items():
        # the northern coastal unit goes on into Leucate, in the next département (9.5 km² of what the map shows)
        assert abs(u.loc[u["unit"] == unit, "km2"].sum() / km2 - 1) < (0.18 if unit == "Bordure côtière Nord" else 0.08), unit


def test_winter():
    """With the crop's own winter coefficient, vines let less rain through wherever that coefficient is the higher one."""
    from src.dataset import land_cover as LC
    cells = pd.read_parquet(CC.DATASET_DIR / "wells.parquet")["cell_id"].unique()[:3]
    own, same = CC.per_mm(cells), CC.per_mm(cells, same_winter=True)
    assert np.allclose(own[["need", "perc_crop"]], same[["need", "perc_crop"]]), "the irrigated crop does not change"
    k = LC.curves(pd.date_range("2019-01-06", "2019-12-29", freq="W"))
    winter = ~k.index.month.isin(CC.IRRIGATION_MONTHS)
    higher = [c for c in CC.FARM_TYPE if (k.loc[winter, f"crop:{c}"] >= k.loc[winter, "crop:vine"]).all()]
    assert {"orchard_deciduous", "citrus", "vegetable", "artichoke"} <= set(higher)
    rows = own["crop"].isin(higher)
    assert (same.loc[rows, "perc_vine"] <= own.loc[rows, "perc_vine"] + 1e-9).all() and (same.loc[rows, "perc_vine"] < own.loc[rows, "perc_vine"] - 1).any()


def test_model_cover():
    from src.dataset import land_cover as LC
    from src.explain import crop_change_heads as CH
    weeks = pd.date_range("2019-01-06", periods=60, freq="W")
    shares = pd.DataFrame({"surface": ["s", "s", "t"], "cover": ["crop:orchard_deciduous", "clc:221", "clc:221"], "share": [0.4, 0.6, 1.0]})
    curves = LC.curves(weeks)
    kc = pd.DataFrame({"s": 0.4 * curves["crop:orchard_deciduous"] + 0.6 * curves["clc:221"], "t": curves["clc:221"]})
    assert np.allclose(CH.changed_kc(shares, kc, 0.0), kc)
    whole = CH.changed_kc(shares, kc, 1.0)
    assert np.allclose(whole["s"], 0.4 * curves["crop:vine"] + 0.6 * curves["clc:221"]) and np.allclose(whole["t"], kc["t"])
    original = CH.H.with_land_cover
    with CH.other_cover():
        assert CH.H.with_land_cover is not original
    assert CH.H.with_land_cover is original


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print(f"{name}: pass", flush=True)
