"""The reading of the final arms on made-up tables (src/analysis/final_arms_reading.py). No model result is read.

    PYTHONIOENCODING=utf-8 .venv/bin/python -m tests.test_final_arms_reading
"""
import pandas as pd

from src.analysis import final_arms_reading as F


def contrasts(effect, half, cls):
    names = [("D vs C", "R1"), ("D vs C", "R2"), ("B vs A", "R1"), ("hard vs none", "R1")]
    return pd.DataFrame([{"contrast": c, "regime": g, "effect": effect, "lo": effect - half, "hi": effect + half, "share_a_better": 0.5,
                          "p_cluster": 0.5, "p_holm": 1.0, "union": "[-0.01, 0.01]", "class": cls} for c, g in names])


def main():
    a = {"class": "undecided", "lo": -0.1, "hi": 0.1}
    assert F.holds(a, a | {"lo": 0.1, "hi": 0.3}) and not F.holds(a, a | {"lo": 0.11, "hi": 0.3}) and not F.holds(a, a | {"class": "improvement"})
    assert F.V.RUNS[F.WITH] | {k: F.V.RUNS[F.WITHOUT][k] for k in ("C", "D", "none")} == F.V.RUNS[F.WITHOUT], "A and B are block p5_G's"
    assert {F.V.RUNS[F.WITH][k] for k in ("C", "D", "none")} == {"p5_I_C_cover_r1", "p5_H_D_cover_r1", "p5_I_D_none_cover_r1"}

    scores = pd.DataFrame([{"arm": x, "regime": "R1", "validation NSE": 0.5} for x in ("A", "B", "C", "D", "none")])
    signs = pd.DataFrame({"slot": ["pumping"] * 4 + ["pumping_unattributed"] * 2, "sign": [-1, -1, -1, 0, -1, -1],
                          "wrong": [True, False, False, True, True, True]})
    text = F.report({F.WITHOUT: contrasts(0.0, 0.1, "undecided"), F.WITH: contrasts(0.5, 0.1, "undecided")},
                    {F.WITHOUT: scores, F.WITH: scores}, {F.WITHOUT: signs, F.WITH: signs})
    rows = [r for r in text.splitlines() if r.startswith("| ")]
    assert sum(r.startswith("| B vs A") for r in rows) == 1, "B vs A is shown once: it was not refitted"
    assert sum(r.endswith("| **no** |") for r in rows) == 3 and not any(r.endswith("| yes |") for r in rows)
    assert "| pumping | 1 / 3 (33%) | 1 / 3 (33%) |" in rows, "a pair without a sign is not counted"
    assert sum(r.startswith(("| A |", "| B |")) for r in rows) == 2
    print("test_final_arms_reading: the rule, the runs and the report on made-up tables pass")


if __name__ == "__main__":
    main()
