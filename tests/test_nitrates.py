"""Checks of the nitrate description (src/analysis/nitrates.py) on made-up analyses.

    PYTHONIOENCODING=utf-8 .venv/bin/python -m tests.test_nitrates

1. cleaning: what is left out, half of a detection limit, one value per day
2. the official rule by hand: mean of annual means (not of all analyses), the 20 % rule and its minimum of five, class edges
3. the depth check, and one group for every land cover of the project
4. rank correlation against scipy, and an interval that needs four cells
5. on the real files: the state of every point recomputed with plain Python, whatever the values are
"""
import math
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from src.analysis import nitrates as N


def raw(rows):
    base = {"symbole_unite": "mg(NO3)/L", "nom_qualification": "Correcte", "nom_type_qualito": "Point d'eau unique", "code_remarque_analyse": 1}
    return pd.DataFrame([base | r for r in rows]).assign(date_debut_prelevement=lambda t: t["d"] + "T08:00:00Z")


def test_clean():
    a, lost = N.clean(raw([{"bss_id": "a", "d": "2020-01-01", "resultat": 10.0}, {"bss_id": "a", "d": "2020-01-01", "resultat": 20.0},
                           {"bss_id": "a", "d": "2020-02-01", "resultat": 0.5, "code_remarque_analyse": 10},
                           {"bss_id": "a", "d": "2020-03-01", "resultat": None}, {"bss_id": "a", "d": "2020-04-01", "resultat": 9.0, "symbole_unite": None},
                           {"bss_id": "a", "d": "2020-05-01", "resultat": 9.0, "nom_qualification": "Incertaine"},
                           {"bss_id": "b", "d": "2020-05-01", "resultat": 9.0, "nom_type_qualito": "Groupement de points d'eau"}]))
    assert a["no3"].tolist() == [15.0, 0.25] and set(a["bss_id"]) == {"a"}
    assert lost == {"no result or unit": 2, "doubtful": 1, "mixed boreholes": 1, "analyses kept": 3}, lost


def test_state():
    rows = [("m", 2020, 10)] * 3 + [("m", 2021, 100)] + [("f", 2020, 10)] * 4 + [("f", 2021, 60)] * 2 + [("g", 2020, 10)] * 4 + [("g", 2021, 60)] \
        + [("few", 2020, 10)] * 3 + [("few", 2020, 60)] + [("e", 2020, 50)] + [("e2", 2020, 25)] + [("old", 2010, 99)]
    s = N.state(pd.DataFrame(rows, columns=["bss_id", "year", "no3"]).astype({"no3": float}), (2020, 2025))
    assert "old" not in s.index
    assert s.loc["m", "mean"] == 55 and s.loc["m", "poor"], "the mean of the annual means, not of the four analyses (32.5)"
    assert s.loc["f", "mean"] == 35 and s.loc["f", "poor"], "2 of 6 analyses above 50"
    assert not s.loc["g", "poor"], "1 of 5 is exactly 20 %: not more than 20 %"
    assert s.loc["few", "above"] == 0.25 and not s.loc["few", "poor"], "four analyses are too few for the 20 % rule"
    assert s.loc["e", "class"] == "50 and more" and not s.loc["e", "poor"] and s.loc["e2", "class"] == "25-40"


def test_groups():
    from src.dataset import land_cover as LC
    assert N.aquifer("718BP02", 96.0, ["718BP02", "671AA00"]) == ("Pliocene multilayer", True)
    assert N.aquifer("718BP02", 96.0, ["718BP02"]) == ("recent alluvium", False) == N.aquifer("718BP02", None, ["671AA00"])
    assert N.aquifer("671AA00", 5.0, []) == ("Pliocene multilayer", False) and N.aquifer(None, None, []) == ("other or unknown", False)
    covers = list(LC.sealed().index)
    groups = {c: N.cover_group(c) for c in covers}
    assert set(groups.values()) == set(N.COVER_GROUPS) and groups["crop:vine"] == "vines" and groups["clc:112"] == "towns" and groups["clc:221"].startswith("farmland")
    return len(covers)


def test_statistics():
    rng = np.random.default_rng(1)
    x, y = rng.integers(0, 6, 40).astype(float), rng.normal(size=40)
    assert math.isclose(N._spearman(x, y), spearmanr(x, y).statistic, rel_tol=1e-12)
    cells = np.repeat(list("abcd"), 10)
    lo, hi = N.interval(lambda i: np.median(y[i]), cells)
    assert lo <= np.median(y) <= hi and all(np.isnan(N.interval(lambda i: 0.0, cells[:30])))


def test_real():
    a, _ = N.clean(pd.read_parquet(N.ANALYSES))
    years, s = N.PERIODS[N.MAIN], N.state(a, N.PERIODS[N.MAIN])
    by = defaultdict(lambda: defaultdict(list))
    for r in a.itertuples():
        if years[0] <= r.year <= years[1]:
            by[r.bss_id][r.year].append(r.no3)
    assert set(by) == set(s.index)
    for k, v in by.items():
        mean, every = sum(sum(x) / len(x) for x in v.values()) / len(v), [x for y in v.values() for x in y]
        above = sum(x > 50 for x in every) / len(every)
        assert math.isclose(mean, s.at[k, "mean"], rel_tol=1e-9) and bool(s.at[k, "poor"]) == (mean > 50 or (len(every) >= 5 and above > 0.2)), k
    return len(by)


if __name__ == "__main__":
    test_clean(), test_state(), test_statistics()
    n, m = test_groups(), test_real()
    print(f"test_nitrates: cleaning, the official rule by hand, {n} land covers in one group each, statistics; {m} real points recomputed: all pass")
