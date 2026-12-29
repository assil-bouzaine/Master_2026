"""Checks of the restrictions, farms and competing uses by commune (src/analysis/farms_and_uses.py; plan v3 §9 item 21).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c .venv/bin/python -m tests.test_farms_and_uses

1. restriction days counted by hand, crisis inside alert, other communes and years before 2012 left out
2. the three signs: limits, statistical secrecy and small communes give "unknown", never "no"
3. competing uses: both shares, the levels of item 19, and "possible" only with Météo-France's recharge
4. the cost per hectare and per cubic metre by hand, and the census sheet against its printed totals
5. the stored table recomputed with plain Python
"""
import os

os.environ.setdefault("PFE_DATASET_DIR", "data/processed/dataset_v5c")          # the dataset of record; scripts/run_tests.py gives only PFE_DATASET

import math  # noqa: E402

import geopandas as gpd  # noqa: E402
import pandas as pd  # noqa: E402

from src.analysis import farms_and_uses as F  # noqa: E402
from src.config import INTERIM  # noqa: E402


def test_days():
    d = pd.date_range("2011-12-30", "2012-01-04")
    v = pd.concat([pd.DataFrame({"commune": c, "date": d, "SUP": s, "SOU": g, "AEP": 0}) for c, s, g in (("a", [4, 4, 0, 1, 2, 4], [0, 0, 3, 3, 3, 3]), ("b", 4, 4), ("c", 0, 0))])
    r = F.restriction_days(v, {"a", "c"})
    assert set(r.index.get_level_values(0)) == {"a", "c"} and set(r.index.get_level_values(1)) == {2012}
    assert r.loc[("a", 2012), ("SUP", "alert")] == 2 and r.loc[("a", 2012), ("SUP", "crisis")] == 1 and r.loc[("a", 2012), ("SOU", "alert")] == 4
    assert (r.loc["c"] == 0).all().all()


def test_signs():
    rows = {"a": (12, 99.9, 50.0, 50.0), "b": (12, 100.0, 49.9, 49.9), "few": (9, 10.0, 90.0, 90.0), "secret": (30, 50.0, None, None)}
    cols = ("farms", "standard_output_per_farm_keur", "irrigated_share_pct", "managers_55_or_older_pct")
    s = F.signs(pd.DataFrame([{"insee": i, "indicator": c, "value": v} for i, r in rows.items() for c, v in zip(cols, r)]).astype({"value": float}))
    assert s.loc["a", list(F.SIGNS)].tolist() == [True, True, True] and s.loc["b", list(F.SIGNS)].tolist() == [False, False, False]
    assert s.loc["few", list(F.SIGNS)].isna().all() and s.loc["secret", "small"] and s.loc["secret", ["irrigated", "ageing"]].isna().all()


def test_competing():
    co = pd.DataFrame({"pumped": [10.0, 10.0, 10.0, 10.0, 0.0], "pumped_drinking_water": [2.0, 1.9, 5.0, 5.0, 0.0], "pumped_irrigation": [8.0, 8.0, 2.0, 5.0, 0.0],
                       "intensive": ["Confident", "Confident", "none", "none", "none"], "recharge_m3_sim2": [1.0, 1.0, 9.0, 10.0, 0.0]})
    assert F.competing(co).tolist() == ["Confident", "none", "Possible", "none", "none"]


def test_cost():
    types = pd.read_csv(F.TYPES)
    c = F.cost(types, pd.DataFrame({"crop": ["orchard_deciduous", "vegetable"], "applied": [5000.0, 6000.0]}))
    fruit, vines = 99420e3 / 6715, 19019e3 / 3107
    assert math.isclose(c.loc["fruit", "loss_eur_ha"], fruit - vines) and math.isclose(c.loc["fruit", "loss_eur_m3"], (fruit - vines) / 5000)
    assert math.isclose(c.loc["vegetables", "jobs_lost_ha"], 945 / 1113 - 306 / 3107)
    t = types.set_index("farm_type")                       # the sheet's own shares (p. 4 to 6)
    assert round(t.loc["fruit", "farms"] / 911, 2) == 0.44 and round(t.loc["fruit", "irrigated_ha"] / 9726, 2) == 0.54
    assert round(t.loc["vegetables", "standard_output_keur"] / 208158, 2) == 0.19 and round(t.loc["vines", "jobs_fte"] / 3464, 2) == 0.09


def test_stored():
    t = pd.read_parquet(F.OUT)
    ra = pd.read_parquet(INTERIM / "ra2020_communes_66.parquet").set_index(["insee", "indicator"])["value"]
    co = gpd.read_parquet(F.FZ.COMMUNES).set_index("insee")
    assert len(t) == 78
    for r in t.itertuples():
        x = ra[r.Index]
        for sign, ok in (("small", x["standard_output_per_farm_keur"] < 100), ("irrigated", x["irrigated_share_pct"] >= 50), ("ageing", x["managers_55_or_older_pct"] >= 50)):
            col = {"small": "standard_output_per_farm_keur", "irrigated": "irrigated_share_pct", "ageing": "managers_55_or_older_pct"}[sign]
            got = getattr(r, sign)
            assert pd.isna(got) if (x["farms"] < 10 or pd.isna(x[col])) else got == ok, (r.name, sign, got)
        if r.competing != "none":
            c = co.loc[r.Index]
            assert min(c["pumped_drinking_water"], c["pumped_irrigation"]) >= 0.2 * c["pumped"] and c["pumped"] > c["recharge_m3_sim2"]


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print(f"{name}: pass", flush=True)
