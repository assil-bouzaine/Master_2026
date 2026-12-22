"""The forecasts side by side: hybrid, Chronos-2 and anomaly persistence (plan v3 §9 item 16).

    PFE_DATASET=v5 python -m src.analysis.forecast_report      -> docs/results_forecast_v5.md

Every row is scored on the well-weeks that all compared forecasts share: the
common keys are taken first, then src.models.evaluate.score is applied to each. Nothing is fitted; the
only choices (rho, future recharge) were made on validation by src.models.hybrid_forecast.
"""
import json

import numpy as np
import pandas as pd

from src.analysis.hydro_errors import class_scores, masked_heads, monthly_classes, period_of, references
from src.analysis.stats import paired
from src.config import DATASET, DATASET_DIR, ROOT
from src.models.evaluate import RESULTS, score, summarise

RUNS = {"Anomaly persistence": "naive_anomaly_persist", "Chronos-2, zero-shot": "chronos2",
        "Chronos-2, fine-tuned": "chronos2_ft", "Hybrid D": "forecast_p5_M2_D_r1", "Hybrid C": "forecast_p5_M2_C_r1",
        "Hybrid D + Chronos-2 (average)": None, "Hybrid D, known forcing (upper bound)": "forecast_p5_M2_D_r1_known"}
KEYS = ["code_bss", "week", "horizon"]
PERIODS = {"test_drought": "drought", "test_recovery": "recovery"}
OUT = ROOT / "docs" / f"results_forecast_{DATASET}.md"


def tables():
    t = {}
    for name, run in RUNS.items():
        if run:
            p = pd.read_parquet(RESULTS / run / "predictions.parquet")
            t[name] = p[p["task"] == "forecast"].dropna(subset=["pred"]).set_index(KEYS)["pred"]
    a, b = t["Hybrid D"], t["Chronos-2, fine-tuned"]
    t["Hybrid D + Chronos-2 (average)"] = ((a + b) / 2).dropna()
    keys = None
    for s in t.values():
        keys = s.index if keys is None else keys.intersection(s.index)
    return {n: t[n].loc[keys].rename("pred").reset_index().assign(task="forecast") for n in RUNS}


def main():
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    t = tables()
    m = {n: score(p) for n, p in t.items()}
    heads = masked_heads(pd.read_parquet(DATASET_DIR / "heads_weekly.parquet"))
    heads = heads[heads["code_bss"].isin(wells.loc[wells["core"], "code_bss"])]
    refs = references(heads)
    L = ["# Forecasts 4 and 12 weeks ahead (generated)", "",
         f"`python -m src.analysis.forecast_report`, dataset {DATASET}. Rules fixed beforehand: "
         "`docs/analysis_plan_v3.md` §9 item 16. Exploratory. All rows share the same well-weeks; 33 core wells, medians. "
         "Skill is against anomaly persistence at the same horizon.", ""]
    for h in (4, 12):
        L += [f"## {h} weeks ahead", "",
              "| Forecast | Drought NSE | Drought skill | Drought RMSE (m) | Recovery NSE | Recovery skill |", "|---|--:|--:|--:|--:|--:|"]
        for n in RUNS:
            s = summarise(m[n])
            s = s[(s["group"] == "all core") & (s["variant"] == "all") & (s["horizon"] == h)].set_index("split")
            d, r = s.loc["test_drought"], s.loc["test_recovery"]
            L.append(f"| {n} | {d.NSE:.2f} | {d.skill:.2f} | {d.RMSE:.3f} | {r.NSE:.2f} | {r.skill:.2f} |")
        L += ["", "Per-well log RMSE ratio in the drought (negative: the first is more accurate), median with its "
              "cluster-bootstrap interval:", "", "| Contrast | Median | 95 % interval | Wells better |", "|---|--:|---|--:|"]
        for a, b in (("Hybrid D", "Anomaly persistence"), ("Hybrid D", "Chronos-2, fine-tuned"), ("Hybrid D", "Hybrid C"),
                     ("Chronos-2, fine-tuned", "Anomaly persistence"),
                     ("Hybrid D + Chronos-2 (average)", "Chronos-2, fine-tuned"),
                     ("Hybrid D, known forcing (upper bound)", "Hybrid D")):
            x, y = (m[k].assign(neg=-np.log(m[k]["RMSE"])) for k in (a, b))
            r = paired(x, y, wells, metric="neg", task="forecast", horizon=h, strict=True)
            L.append(f"| {a} vs {b} | {-r['median_diff']:+.3f} | [{-r['ci_hi']:+.3f}, {-r['ci_lo']:+.3f}] | "
                     f"{r['share_a_better']:.0%} of {r['n_wells']} |")
        L += ["", "Warnings of a low level (SGI below the 20 % quantile, monthly):", "",
              "| Forecast | Period | Low months observed | Detected | False alarms | Critical success index | Exact class |",
              "|---|---|--:|--:|--:|--:|--:|"]
        for n, p in t.items():
            d = heads[["code_bss", "week", "head"]].merge(p[p["horizon"] == h], on=["code_bss", "week"]).dropna(subset=["head"])
            d["period"] = period_of(d["week"])
            g = monthly_classes(d[d["period"].notna()], refs)
            for per, lab in PERIODS.items():
                c = class_scores(g[g["period"] == per])
                L.append(f"| {n} | {lab} | {c['share_low_obs']:.0%} | {c['pod_low']:.0%} | {c['far_low']:.0%} | "
                         f"{c['csi_low']:.2f} | {c['exact']:.0%} |")
        L.append("")
    L += ["## Choices made on validation", "", "| Run | Horizon | Future recharge | rho per week |", "|---|--:|---|--:|"]
    for n, run in RUNS.items():
        if run and run.startswith("forecast_"):
            for h, c in json.loads((RESULTS / run / "choices.json").read_text())["horizons"].items():
                L.append(f"| {n} | {h} | {c['mode']} | {c['rho']} |")
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
