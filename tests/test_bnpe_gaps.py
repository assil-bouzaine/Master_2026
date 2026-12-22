"""Rule 6 of src/dataset/bnpe_v3.py and the v5c corrections (docs/data_audit_2026-12-22.md).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_bnpe_gaps
"""
import numpy as np
import pandas as pd

from src.config import PROCESSED
from src.dataset.bnpe_v3 import fill_internal_gaps, harmonise

Y = list(range(2012, 2019))
N = np.nan


def table(rows, usage="drinking water"):
    idx = pd.MultiIndex.from_tuples([("groundwater", usage, "plain", c) for c in rows],
                                    names=["source", "usage", "zone", "code_ouvrage"])
    return pd.DataFrame(list(rows.values()), index=idx, columns=Y, dtype=float)


def test_rule():
    t = table({"one": [10, 20, N, 40, 40, 40, 40],        # one missing year: interpolated
               "two": [30, N, N, 60, 60, 60, 60],         # two: linear
               "three": [30, N, N, N, 60, 60, 60],        # three: left alone
               "ends": [N, 5, 5, 5, 5, N, N],             # not declared before or after: left alone
               "zero": [10, 0, 10, 10, 10, 10, 10],       # a declared zero is a declaration
               "old": [8, 8, N, 8, N, N, N],              # recoded in the gap year: left alone
               "new": [N, N, 8, N, N, N, N],
               "far": [8, 8, N, 8, 8, 8, 8]})             # same gap, no neighbour: filled
    pos = {c: (1000.0 * i, 0.0) for i, c in enumerate(t.index.get_level_values(3))}
    pos["new"] = (pos["old"][0] + 20, 0.0)
    f, m = fill_internal_gaps(t, pos)
    f, m = f.droplevel([0, 1, 2]), m.droplevel([0, 1, 2])
    assert f.loc["one", 2014] == 30 and f.loc["two", [2013, 2014]].tolist() == [40, 50]
    assert f.loc["far", 2014] == 8 and f.loc["zero", 2013] == 0
    assert m.sum(axis=1).to_dict() == {"one": 1, "two": 2, "three": 0, "ends": 0, "zero": 0, "old": 0,
                                       "new": 0, "far": 1}
    same = t.droplevel([0, 1, 2])
    assert f.where(~m).equals(same.where(~m)), "a declared volume changed"


def test_harmonise_flags():
    d = pd.DataFrame([("A", y, 100.0) for y in Y if y != 2014] + [(c, y, 50.0) for c in "BCDEFG" for y in Y],
                     columns=["code_ouvrage", "annee", "volume"])
    d["usage"], d["code_usage"], d["source"] = "drinking water", "AEP", "groundwater"
    restr = (set(), set(range(2012, 2020)))
    off, _ = harmonise(d, restr, 2010, 2019)
    on, log = harmonise(d, restr, 2010, 2019, gap_rule=True, position={})
    get = lambda t, y: t[(t.code_ouvrage == "A") & (t.annee == y)]
    assert get(off, 2014).empty
    r = get(on, 2014).iloc[0]
    assert r.volume == 100 and r.imputed and r.imputation == "gap_internal"
    assert np.isclose(get(off, 2010).volume.iloc[0], 200 / 3) and get(on, 2010).volume.iloc[0] == 100
    assert any("rule 6" in x for x in log)


def test_v5c():
    a, b = PROCESSED / "dataset_v5", PROCESSED / "dataset_v5c"
    if not b.exists():
        print("  (dataset_v5c not built: skipped)")
        return
    ha, hb = (pd.read_parquet(p / "heads_weekly.parquet").set_index(["code_bss", "week"])["head"] for p in (a, b))
    gone = ha.index.difference(hb.index)
    assert set(gone.get_level_values(0)) == {"10912X0024/F"} and gone.get_level_values(1).max() < pd.Timestamp("2013-12-15")
    d = (ha.loc[hb.index] - hb).abs()
    changed = d[d > 1e-9]
    assert set(changed.index.get_level_values(0)) <= {"BSS004PRUL/X", "10912X0024/F"} and len(changed) <= 2, changed
    assert hb.xs("BSS004PRUL/X").between(2200, 2300).all()
    ka, kb = (pd.read_parquet(p / "pumping_weekly.parquet") for p in (a, b))
    assert set(kb.code_ouvrage) == set(ka.code_ouvrage)
    key = ["code_ouvrage", "usage", "week"]
    m = ka[ka.week.dt.year.between(2012, 2022) & (ka.imputation == "")].merge(kb, on=key, suffixes=("", "_c"))
    assert np.allclose(m.volume_m3, m.volume_m3_c), "a declared volume changed"
    new = kb[kb.imputation == "gap_internal"]
    assert new.imputed.all() and not new.empty


if __name__ == "__main__":
    for f in (test_rule, test_harmonise_flags, test_v5c):
        f()
        print("ok", f.__name__)
