"""The automatic dataset checks (src/dataset/checks.py): quiet on v5c, and each finds its fault in the old v5.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_dataset_checks
"""
import pandas as pd

from src.config import PROCESSED
from src.dataset import checks as K


def test_pumping_gaps():
    d = pd.DataFrame([("A", y, 100.0) for y in (2012, 2013, 2015)] + [("B", y, 5.0) for y in (2012, 2013, 2014, 2015)]
                     + [("Z", 2012, 9.0), ("Z", 2013, 0.0), ("Z", 2014, 9.0)], columns=["code_ouvrage", "annee", "volume"])
    d["source"], d["usage"] = "groundwater", "drinking water"
    w = d.assign(week=pd.to_datetime(d["annee"].astype(str) + "-06-07"), volume_m3=d["volume"])
    g = K.pumping_gaps(d, w)
    assert g[["code_ouvrage", "annee"]].values.tolist() == [["A", 2014]]       # Z's declared zero is not a gap
    fixed = pd.concat([w, w.head(1).assign(week=pd.Timestamp("2014-06-08"), volume_m3=100.0)])
    assert K.pumping_gaps(d, fixed).empty


def test_reference_changes():
    days = pd.to_datetime(["2010-01-01", "2010-01-02", "2010-01-03", "2010-06-01", "2010-06-02"])
    raw = pd.DataFrame({"date_mesure": days, "niveau_nappe_eau": [3.0, 3.1, 3.0, 2.0, 2.1]})
    raw["profondeur_nappe"] = [1.0, 0.9, 1.2, 1.2, 1.1]      # +0.2 m without a gap; -1.0 m after 149 days
    c = K.reference_changes(raw)
    assert len(c) == 1 and c["date"].iloc[0] == pd.Timestamp("2010-06-01") and c["gap_days"].iloc[0] == 149
    c = c.assign(code_bss="W")
    heads = pd.DataFrame({"code_bss": "W", "week": pd.to_datetime(["2010-01-03", "2010-06-06"])})
    review = lambda v: pd.DataFrame({"code_bss": ["W"], "date": ["2010-06-01"], "verdict": [v]})  # noqa: E731
    assert "not reviewed" in K.reference_faults(c, heads, review("kept").head(0))[0]
    assert K.reference_faults(c, heads, review("kept")) == []
    assert "1 earlier weeks" in K.reference_faults(c, heads, review("cut"))[0]
    assert K.reference_faults(c, heads.tail(1), review("cut")) == []
    try:
        K.reference_faults(c, heads, review("maybe"))
    except ValueError:
        return
    raise AssertionError("an unknown verdict was accepted")


def test_values():
    week = pd.to_datetime(["2020-01-05", "2020-01-12", "2020-01-19"])
    t = {"heads_weekly": pd.DataFrame({"code_bss": "W", "week": week, "head": [10.0, 10.5, -1e5]}),
         "forcing_weekly": pd.DataFrame({"cell_id": 1, "week": week, "rain": [0.0, -1.0, 2.0], "ETP": 1.0}),
         "rivers_weekly": pd.DataFrame({"code_station": "Y", "week": week, "q_m3s": 1.0}),
         "pumping_weekly": pd.DataFrame({"code_ouvrage": "P", "usage": "u", "week": [week[0], week[0], week[1]],
                                         "volume_m3": [1.0, 1.0, None]})}
    f = K.value_faults(t)
    assert len(f) == 4 and "duplicate" in f[0] and "head -100000" in f[1] and "rain" in f[2] and "missing" in f[3], f


def test_real_datasets():
    if not (PROCESSED / "dataset_v5c").exists():
        print("  (datasets not built: skipped)")
        return
    assert not any(K.run(PROCESSED / "dataset_v5c").values()), "v5c has a fault"
    old = K.run(PROCESSED / "dataset_v5")
    assert any("groundwater drinking water 2014: 39 facilities" in x for x in old["missing pumping reports"])
    assert len(old["changed reference heights"]) == 1 and "10912X0024/F" in old["changed reference heights"][0]
    assert len(old["impossible values"]) == 1 and "BSS004PRUL/X" in old["impossible values"][0]


if __name__ == "__main__":
    for f in (test_pumping_gaps, test_reference_changes, test_values, test_real_datasets):
        f()
        print("ok", f.__name__)
