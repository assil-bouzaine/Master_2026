"""The keep-or-drop rule of plan v3 §9 item 18 on made-up scores (src/analysis/land_cover_reading.py). No model result is read.

    PYTHONIOENCODING=utf-8 .venv/bin/python -m tests.test_land_cover_reading
"""
import numpy as np
import pandas as pd

from src.analysis import land_cover_reading as R


def table(own, shuffled, own_hi=0.1):
    rows = []
    for g, e, s in zip(("R1", "R2"), own, shuffled):
        rows += [{"regime": g, "a": "own", "b": "without", "effect": e, "hi": e + 0.05},
                 {"regime": g, "a": "own", "b": "shuffled", "effect": s, "hi": s + own_hi},
                 {"regime": g, "a": "shuffled", "b": "without", "effect": 0.0, "hi": 0.1}]
    return pd.DataFrame(rows)


def main():
    cases = [((0.02, 0.02), (0, 0), 0.1, True, False), ((0.021, -0.3), (0, 0), 0.1, False, False),
             ((-0.3, 0.021), (0, 0), 0.1, False, False), ((-0.1, 0.0), (-0.2, 0.3), 0.1, True, True),
             ((0.5, 0.0), (-0.2, -0.2), 0.1, False, False), ((0.0, 0.0), (-0.1, -0.1), 0.1, True, False)]
    for own, shuffled, hi, keep, claim in cases:
        d = R.decide(table(own, shuffled, hi))
        assert (d["keep"], d["claim_own_land_cover"]) == (keep, claim), (own, shuffled, d)

    # the sign convention: a run with 10 % smaller errors has a negative effect, on the asked weeks only
    rng = np.random.default_rng(0)
    wells = pd.DataFrame({"code_bss": [f"w{i}" for i in range(R.N_CORE)], "x": rng.uniform(2.55, 3.06, R.N_CORE),
                          "y": rng.uniform(42.5, 42.88, R.N_CORE)})
    base = pd.concat([pd.DataFrame({"code_bss": wells["code_bss"], "task": "simulation", "horizon": 0, "split": s, "variant": "all",
                                    "n_weeks": 100, "support": "x", "core": True, "RMSE": rng.uniform(0.3, 1.0, R.N_CORE)})
                      for s in ("validation", "test_drought")])
    better = base.assign(RMSE=np.where(base["split"] == "validation", 0.9, 2.0) * base["RMSE"])
    c = R.contrast(better, base, wells, "validation")
    assert np.isclose(c["effect"], np.log(0.9)) and c["hi"] < 0 and c["share a better"] == 1.0
    assert np.isclose(R.contrast(better, base, wells, "test_drought")["effect"], np.log(2.0))
    print(f"test_land_cover_reading: {len(cases)} cases of the rule and the sign of the effect pass")


if __name__ == "__main__":
    main()
