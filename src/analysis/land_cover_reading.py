"""Land cover inside the recharge: keep it or drop it (plan v3 §9 item 18, fixed before any such model existed).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c PFE_RESULTS=results/v5c \
        .venv/bin/python -m src.analysis.land_cover_reading                     # the decision, validation weeks only
    ... -m src.analysis.land_cover_reading --allow-test-period                  # after it: the drought and recovery scores, once

Three rows of arm D on dataset v5c, 10 seeds each, all wells (R1) and left-out wells (R2): with the outcrops' own land cover, without,
and with a shuffled one. The rule, and nothing else, decides:

- KEEP if the median over the 33 core wells of log(RMSE with / RMSE without), on the validation weeks (January 2020 to April
  2022), is at most +0.02 in R1 and in R2; DROP otherwise;
- "the model uses the wells' own land cover" may be claimed only if own beats shuffled: the cluster-bootstrap interval of
  log(RMSE own / RMSE shuffled) lies below 0 on the same weeks, in R1 or in R2.

The first command never reads a test-period score. The second one first repeats the decision from the validation weeks and refuses to run if
the saved decision differs, so the drought scores cannot change it. Outputs: <results>/_diag/land_cover/*.csv, decision.json and docs/results_land_cover_v5c.md.
"""
import argparse
import json

import numpy as np
import pandas as pd

from src.analysis import stats
from src.config import DATASET_DIR, RESULTS_DIR, ROOT

RUNS = {"own": "p5_H_D_cover_r1", "without": "p5_G_D_r1", "shuffled": "p5_H_D_shuffled_r1"}
REGIMES = {"R1": "", "R2": "_lwo"}
CONTRASTS = (("own", "without"), ("own", "shuffled"), ("shuffled", "without"))
MARGIN = 0.02
N_SEEDS = 10
N_CORE = 33
OUT = RESULTS_DIR / "_diag" / "land_cover"
OUT_MD = ROOT / "docs" / "results_land_cover_v5c.md"


def metrics(run):
    folder = RESULTS_DIR / run
    seeds = {f.stem for f in folder.rglob("seed_*.parquet") if "fold_" not in str(f)} or \
            set.intersection(*({f.stem for f in d.glob("seed_*.parquet")} for d in folder.glob("fold_*")))
    if len(seeds) != N_SEEDS:
        raise SystemExit(f"{run}: {len(seeds)} seeds, {N_SEEDS} planned")
    return pd.read_csv(folder / "metrics_per_well.csv")


def contrast(ma, mb, wells, split):
    """log(RMSE a / RMSE b) per core well: median, cluster-bootstrap interval, share of wells where a is better."""
    f = lambda m: m.assign(neg_log_rmse=-np.log(m["RMSE"]))  # noqa: E731
    r = stats.paired(f(ma), f(mb), wells, split=split, metric="neg_log_rmse", strict=True)
    if r["n_wells"] != N_CORE and split == "validation":
        raise SystemExit(f"{r['n_wells']} core wells scored on the validation weeks, {N_CORE} expected")
    return {"effect": -r["median_diff"], "lo": -r["ci_hi"], "hi": -r["ci_lo"], "share a better": r["share_a_better"],
            "wells": r["n_wells"]}


def compare(tables, wells, split):
    return pd.DataFrame([{"regime": g, "a": a, "b": b} | contrast(tables[a, g], tables[b, g], wells, split)
                         for g in REGIMES for a, b in CONTRASTS])


def decide(t):
    """The rule of plan v3 §9 item 18 on the validation contrasts."""
    pick = lambda a, b, col: t[(t["a"] == a) & (t["b"] == b)].set_index("regime")[col]  # noqa: E731
    keep = bool((pick("own", "without", "effect") <= MARGIN).all() and len(pick("own", "without", "effect")) == len(REGIMES))
    claim = bool((pick("own", "shuffled", "hi") < 0).any())
    return {"keep": keep, "claim_own_land_cover": keep and claim, "own_beats_shuffled": claim, "margin": MARGIN,
            "own_vs_without": {g: round(float(v), 6) for g, v in pick("own", "without", "effect").items()}}


def scores(tables, splits):
    rows = []
    for (arm, g), m in tables.items():
        s = m[(m["task"] == "simulation") & (m["variant"] == "all") & m["core"]]
        rows.append({"land cover": arm, "regime": g} | {f"{x} {k}": s[s["split"] == x][k].median() for x in splits for k in ("NSE", "skill")})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--allow-test-period", action="store_true", help="after the decision is saved: add the drought and recovery scores")
    args = ap.parse_args()
    if DATASET_DIR.name != "dataset_v5c":
        raise SystemExit("set PFE_DATASET_DIR=data/processed/dataset_v5c and PFE_RESULTS=results/v5c")
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    tables = {(arm, g): metrics(run + suffix) for g, suffix in REGIMES.items() for arm, run in RUNS.items()}
    OUT.mkdir(parents=True, exist_ok=True)
    val = compare(tables, wells, "validation")
    verdict, saved = decide(val), OUT / "decision.json"
    if args.allow_test_period:
        if not saved.exists() or json.loads(saved.read_text()) != verdict:
            raise SystemExit(f"{saved}: missing or different from the validation weeks; run without --allow-test-period first")
    else:
        saved.write_text(json.dumps(verdict, indent=1))
    val.to_csv(OUT / "validation.csv", index=False)
    splits = ["validation"] + (["test_drought", "test_recovery"] if args.allow_test_period else [])
    fmt = lambda t: t.to_markdown(index=False, floatfmt="+.3f")  # noqa: E731
    lines = ["# Land cover inside the recharge", "",
             "> **Exploratory** (plan v3 §9 item 18): one more model round, planned after v5's test scores were known.", "",
             "Generated by `python -m src.analysis.land_cover_reading`. Arm D on dataset v5c, 10 seeds per row. Effects are the median "
             "over the 33 core wells of log(RMSE a / RMSE b), with a cluster-bootstrap interval; below 0 favours a.", "",
             "## The decision (validation weeks, January 2020 to April 2022)", "", fmt(val), "",
             f"- **Land cover is {'kept' if verdict['keep'] else 'dropped'}.** The rule: at most +{MARGIN} in R1 and in R2 against the model without it.",
             f"- Own against shuffled: {'better' if verdict['own_beats_shuffled'] else 'no measured difference'} (interval below 0 in R1 or R2 needed). "
             + ("The model uses the wells' own land cover." if verdict["claim_own_land_cover"] else
                "It may not be said that the model uses the wells' own land cover."), "",
             "## Median scores of the core wells", "", fmt(scores(tables, splits))]
    if args.allow_test_period:
        for split, name in (("test_drought", "drought"), ("test_recovery", "recovery, provisional")):
            t = compare(tables, wells, split)
            t.to_csv(OUT / f"{split}.csv", index=False)
            lines += ["", f"## Read once, after the decision: {name}", "", fmt(t)]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("->", OUT_MD.relative_to(ROOT))


if __name__ == "__main__":
    main()
