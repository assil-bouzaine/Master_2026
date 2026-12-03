"""Run the RQ1 regimes for a tuned neural model (docs/analysis_plan.md section 4).

    python -m src.models.regimes --model lstm                 # all regimes, resumable
    python -m src.models.regimes --model stgnn --only lwo f25

Uses the configuration chosen by src.models.tune (results/<v>/<model>_tuning/best.json):
    <model>_tuned_lwo     left-out monitored wells: 5 leave-wells-out folds x 5 seeds; each fold's
                          held-out wells are predicted by the models trained without them,
                          then the five folds are assembled into one prediction file
    <model>_tuned_f25     less data: training period 2016-04-01 .. 2019-12-31 (25 %)
    <model>_tuned_f50     less data: training period 2012-07-01 .. 2019-12-31 (50 %)
    <model>_tuned_refit   trained on train + validation, epochs fixed by <model>_tuned
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from src.config import R3_STARTS
from src.models.evaluate import DS, RESULTS, evaluate_run
from src.models.features import build_panel

N_FOLDS = 5
FRACTIONS = R3_STARTS
DEFAULT_SEEDS = [0, 1, 2, 3, 4]   # the default --seeds of src.models.lstm and stgnn
# The v4 response and LSTM folds differ only in fold/fingerprint. The other three
# are run bookkeeping allowed by the assembly contract; model settings must agree.
FOLD_CONFIG_ALLOWED_DIFFERENCES = {"fold", "run", "fingerprint", "seeds", "train_start"}


EXTRA = []


def base_cmd(model, run):
    from src.models.tune import MODULE

    p = json.loads((RESULTS / f"{model}_tuning" / "best.json").read_text())["params"]
    cmd = [sys.executable, "-m", MODULE[model], "--run", run, "--lookback", str(p["lookback"]),
           "--hidden", str(p["hidden"]), "--dropout", str(p["dropout"]), "--lr", str(p["lr"])]
    return cmd + (["--arch", model] if model in ("lstm", "ealstm") else []) + EXTRA


def expected_seeds():
    """The seeds every fold must have: --seeds among the extra arguments, else the default."""
    if "--seeds" in EXTRA:
        i = EXTRA.index("--seeds") + 1
        out = []
        while i < len(EXTRA) and not EXTRA[i].startswith("--"):
            out.append(int(EXTRA[i]))
            i += 1
        return out
    return DEFAULT_SEEDS


def fold_seed_files(run, k, want):
    """The seed files of fold k, which must be exactly the seeds `want`."""
    files = sorted((RESULTS / run / f"fold_{k}").glob("seed_*.parquet"))
    got = sorted(int(f.stem.split("_")[1]) for f in files)
    if got != list(want):
        raise FileNotFoundError(f"{run}/fold_{k} has seeds {got}, expected {list(want)}")
    return files


def _check_fold_configs(run):
    """Refuse mixed settings before writing predictions. Old runs may have no configs."""
    paths = [RESULTS / run / f"fold_{k}" / "config.json" for k in range(N_FOLDS)]
    missing = [path.parent.name for path in paths if not path.is_file()]
    if missing:
        print(f"{run}: skipping fold config guard; missing config.json in {', '.join(missing)}")
        return
    configs = [json.loads(path.read_text()) for path in paths]
    keys = set().union(*(set(config) for config in configs)) - FOLD_CONFIG_ALLOWED_DIFFERENCES
    absent = object()  # A missing setting is different from an explicitly null setting.
    differing = sorted(key for key in keys
                       if any(config.get(key, absent) != configs[0].get(key, absent)
                              for config in configs[1:]))
    if differing:
        raise ValueError(f"{run}: fold configs differ in keys: {', '.join(differing)}")


def assemble_lwo(run, seeds=None, *, sd_floor=None):
    """Held-out predictions of every fold -> one predictions.parquet, then score it. Every
    fold must hold exactly the expected seeds: a partly finished fold is not an ensemble
    (third review, docs/review_codex_2026-10-24.md §7). An explicit sd_floor restores
    Hybrid-GNN seeds to heads (docs/v5_runs.md §5.5); None keeps the v4 name rule."""
    _check_fold_configs(run)
    folds = json.loads((DS / "splits.json").read_text())["leave_wells_out"]["fold_of_well"]
    P = build_panel()
    musd = P.drop_duplicates("code_bss").set_index("code_bss")[["mu", "sd"]]
    want = sorted(expected_seeds() if seeds is None else seeds)
    parts = []
    for k in range(N_FOLDS):
        seeds = fold_seed_files(run, k, want)
        z = pd.concat(pd.read_parquet(f) for f in seeds)
        z = z[z["code_bss"].map(folds) == k]
        parts.append(z.groupby(["code_bss", "week"])["z"].agg(["mean", "std"]).reset_index()
                     .assign(n_seeds=len(seeds)))
    z = pd.concat(parts).join(musd, on="code_bss")
    sd = z["sd"]
    if sd_floor is not None:
        sd = sd.clip(lower=sd_floor)
    elif Path(run).parts[0].startswith(("resp_", "p4_")):
        from src.models.response import SD_FLOOR

        sd = sd.clip(lower=SD_FLOOR)
    pred = pd.DataFrame({"code_bss": z["code_bss"], "week": z["week"],
                         "pred": z["mu"] + sd * z["mean"], "pred_seed_sd": sd * z["std"],
                         "task": "simulation", "horizon": 0}).dropna(subset=["pred"])
    pred.to_parquet(RESULTS / run / "predictions.parquet", index=False)
    return evaluate_run(run)


def main():
    # The standalone Kaggle assembler has no tuning dependency.
    from src.models.tune import MODULE

    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=list(MODULE), required=True)
    ap.add_argument("--only", nargs="*", default=["lwo", "f25", "f50", "refit"])
    ap.add_argument("--extra", nargs=argparse.REMAINDER, default=[],
                    help="arguments passed to every training command (e.g. --seeds 0 --epochs 2)")
    args = ap.parse_args()
    m = args.model
    EXTRA.extend(args.extra)
    if "lwo" in args.only:
        run = f"{m}_tuned_lwo"
        for k in range(N_FOLDS):
            subprocess.run(base_cmd(m, run) + ["--fold", str(k)], check=True)
        s = assemble_lwo(run)
        print(s[(s["group"] == "all core") & (s["variant"] == "all")].round(3).to_string(index=False))
    for name, start in FRACTIONS.items():
        if name in args.only:
            subprocess.run(base_cmd(m, f"{m}_tuned_{name}") + ["--train-start", start], check=True)
    if "refit" in args.only:
        subprocess.run(base_cmd(m, f"{m}_tuned_refit") + ["--refit-from", f"{m}_tuned"],
                       check=True)


if __name__ == "__main__":
    main()
