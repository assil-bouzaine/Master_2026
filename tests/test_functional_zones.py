"""Checks of the functional water-use zones (src/dataset/functional_zones.py; plan v3 §9 item 19).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c .venv/bin/python -m tests.test_functional_zones

1. the soil by hand, its water balance, and its signs (more rain never lowers the recharge, more evaporation never raises it)
2. the rules on made-up squares and communes: one third per aquifer, the minimum of 12 squares, the four confidence levels, the strict ">"
3. the stored tables: no lagoon or marsh inside a square's outcrop, shares in range, every rule recomputed with plain Python
4. the declared volumes against the annual sums of the raw weekly table, facility by facility
"""
import os

os.environ.setdefault("PFE_DATASET_DIR", "data/processed/dataset_v5c")          # the dataset of record; scripts/run_tests.py gives only PFE_DATASET

import math  # noqa: E402

import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import shapely  # noqa: E402

from src.config import DATASET_DIR, RAW  # noqa: E402
from src.dataset import functional_zones as FZ  # noqa: E402
from src.dataset import land_cover as LC  # noqa: E402


def test_soil():
    rain, etp = np.array([[80.0], [0.0], [200.0]]), np.array([[10.0], [50.0], [20.0]])
    s, want = 50.0, []
    for p, e in zip(rain[:, 0], etp[:, 0]):
        s = (s + p) * math.exp(-e / 100)
        want.append(max(s - 100, 0))
        s = min(s, 100)
    got = FZ.soil_recharge(rain, etp, 100)[:, 0]
    assert np.allclose(got, want) and got[0] > 0 and got[1] == 0
    rng = np.random.default_rng(0)
    p, e = rng.gamma(0.3, 40, (400, 6)), rng.uniform(2, 45, (400, 6))
    base = FZ.soil_recharge(p, e, 100)
    assert (base >= 0).all() and (base.sum(axis=0) <= p.sum(axis=0) + 50).all()
    wetter, drier = p.copy(), e.copy()
    wetter[100] += 30
    drier[100] += 30
    assert (FZ.soil_recharge(wetter, e, 100) >= base - 1e-12).all() and (FZ.soil_recharge(p, drier, 100) <= base + 1e-12).all()


def test_rules():
    n = 30
    sq = pd.DataFrame({"square": range(n + 11), "aquifer": ["a"] * n + ["b"] * 11})
    for c in FZ.SOILS_MM:
        sq[f"recharge_{c}"] = np.arange(n + 11, dtype=float)
    sq.loc[29, "recharge_50"] = 0.0
    sq.loc[28, ["recharge_50", "recharge_150"]] = 0.0
    co = pd.DataFrame({"pumped": [10.0, 10.0, 5.0], **{f"recharge_m3_{c}": [9.0, 10.0, 9.0] for c in FZ.SOILS_MM}})
    s, k = FZ.classify(sq, co)
    a = s[s["aquifer"] == "a"]
    assert (a["priority"] != "none").sum() == 10 and s.loc[29, "priority"] == "Probable" and s.loc[28, "priority"] == "Possible"
    assert (s.loc[s["aquifer"] == "b", "priority"] == "none").all(), "fewer than 12 squares: no zone"
    assert k["intensive"].tolist() == ["Confident", "none", "none"], "equal is not more"


def test_tables():
    sq, co = gpd.read_parquet(FZ.SQUARES), gpd.read_parquet(FZ.COMMUNES)
    assert sq["square"].is_unique and (sq["outcrop_m2"] <= FZ.SIDE_M ** 2 + 1).all() and sq["sealed"].between(0, 0.9).all()
    land = LC.corine()
    wet = shapely.union_all(land.geometry[land["clc"].str[0].isin(["4", "5"])].to_numpy())
    dry = FZ.SIDE_M ** 2 - shapely.area(shapely.intersection(sq.geometry.to_numpy(), wet))
    assert (sq["outcrop_m2"] <= dry + 1).all(), "a lagoon or a marsh is counted as outcrop"
    for aquifer, g in sq.groupby("aquifer"):
        for r in g.itertuples():
            ok = []
            for c in FZ.SOILS_MM:
                v = sorted(g[f"recharge_{c}"])
                h = (len(v) - 1) * (1 - 1 / 3)
                thr = v[int(h)] + (h - int(h)) * (v[min(int(h) + 1, len(v) - 1)] - v[int(h)])
                ok.append(getattr(r, f"recharge_{c}") >= thr - 1e-9)
            want = "none" if not ok[0] else {2: "Confident", 1: "Probable", 0: "Possible"}[sum(ok[1:])]
            assert r.priority == want, (aquifer, r.square, r.priority, want)
    for r in co.itertuples():
        ok = [r.pumped > getattr(r, f"recharge_m3_{c}") for c in FZ.SOILS_MM]
        assert r.intensive == ("none" if not ok[0] else {2: "Confident", 1: "Probable", 0: "Possible"}[sum(ok[1:])])
        assert r.outcrop_m2 >= 0.5 * r.area_m2


def test_volumes():
    co = gpd.read_parquet(FZ.COMMUNES).set_index("insee")
    pts = pd.read_parquet(DATASET_DIR / "pumping_points.parquet").query("source == 'groundwater'")
    raw = pd.read_parquet(RAW / "hubeau_bnpe" / "2026-10-20" / "chroniques_66.parquet")
    w = pd.read_parquet(DATASET_DIR / "pumping_weekly.parquet")
    for insee in co["pumped"].nlargest(5).index:
        fac = set(raw.loc[raw["code_commune_insee"].astype(str) == insee, "code_ouvrage"]) & set(pts["code_ouvrage"])
        v = w[w["code_ouvrage"].isin(fac) & (w["week"].dt.year >= 2020) & (w["week"].dt.year <= 2024)]["volume_m3"].sum() / 5
        assert math.isclose(v, co.loc[insee, "pumped"], rel_tol=1e-9), (insee, v)
        declared = raw[raw["code_ouvrage"].isin(fac) & raw["annee"].between(2020, 2024)]["volume"].sum() / 5
        assert abs(co.loc[insee, "pumped"] - co.loc[insee, "pumped_imputed"] - declared) < 0.05 * v, (insee, declared, v)


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print(f"{name}: pass")
