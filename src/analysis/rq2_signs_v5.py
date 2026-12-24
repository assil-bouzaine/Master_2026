"""Count active core-well gain signs in saved Hybrid-GNN v2 runs.

Analysis plan v3 section 5 (RQ2) and Gate R4 criterion 2 need descriptive
wrong-sign rates and a check of hard signs. Read complete runs only, rebuild
input activity without fitting, and use each R2 well's held-out fold once.

    PFE_DATASET=v5 python -m src.analysis.rq2_signs_v5 [RUN ...]
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import DATASET, DATASET_DIR, RESULTS_DIR, ROOT
from src.models import hybrid_gnn as H

# PFE_DATASET_DIR and PFE_RESULTS select a corrected copy of v5 (dataset v5c); its report gets its own name.
RESULTS = RESULTS_DIR if DATASET == "v5" else ROOT / "results" / "v5"
DS = DATASET_DIR if DATASET == "v5" else ROOT / "data" / "processed" / "dataset_v5"
REPORT = ROOT / "docs" / f"rq2_signs_{DS.name.removeprefix('dataset_')}.md"
SLOTS = H.RECHARGE_CHANNELS + H.PUMPING_CHANNELS + ("river", "canal")


class IncompleteRun(ValueError):
    """Missing files must skip the whole run, rather than shrink support."""


class NotHybridRun(ValueError):
    """A run of another model (ablation ladder rung 1: v4's response model on v5 data, ``p5_L1_r1``) has no
    Hybrid-GNN v2 gain table to count, so it is skipped with its reason instead of failing the check
    (2026-12-14: the full Gate R4 run stopped on it)."""


def is_response_config(cfg):
    """True for v4-style response-model runs (as scripts/replay_check_v5.py tells them apart)."""
    return cfg.get("model") != "hybrid_gnn_v2" and "mode" in cfg


def read_table(path, verbose=True):
    """Print the schema and a sample before using a saved table's columns."""
    frame = pd.read_csv(path) if path.suffix == ".csv" else pd.read_parquet(path)
    if verbose:
        print(f"{path}: {len(frame)} rows\n  columns: {list(frame.columns)}\n"
              f"  sample: {frame.head(1).to_dict('records')}", flush=True)
    return frame


def core_inputs(verbose=True):
    """Read the fixed core and fold assignments, refusing missing support."""
    wells = read_table(DS / "wells.parquet", verbose)
    if not {"code_bss", "core"}.issubset(wells.columns):
        raise ValueError("wells.parquet: missing code_bss or core")
    if wells.code_bss.isna().any() or wells.code_bss.duplicated().any() \
            or not wells.core.isin([True, False]).all():
        raise ValueError("wells.parquet: invalid well IDs or core flags")
    core = set(wells.loc[wells.core.eq(True), "code_bss"])
    lwo = json.loads((DS / "splits.json").read_text())["leave_wells_out"]
    if not core or not core.issubset(lwo["fold_of_well"]) \
            or any(lwo["fold_of_well"][c] not in range(lwo["n_folds"]) for c in core):
        raise ValueError("Missing core wells or invalid held-out fold assignments")
    return core, lwo


def build_activity(cfg):
    """Build model inputs once per folder; never instantiate or fit a model."""
    prep = H.prepare(H.args_from_config(cfg), verbose=False)
    for slot in ("river", "canal"):
        key = f"{slot}_constrained_wells"
        if set(prep["fp_extra"][key]) != set(cfg[key]):
            raise ValueError(f"Rebuilt inputs differ from config's {key}")
    data = prep["data"]
    return pd.DataFrame(data["channel_mask"], index=data["codes"], columns=H.CHANNELS)


def validate_config(cfg, folder, fold):
    """Reject ambiguous sign settings and empty or duplicate seed lists."""
    required = {"arm", "policy", "regime", "fold", "seeds", "signs", "dataset",
                "river_constrained_wells", "canal_constrained_wells"}
    if not required.issubset(cfg):
        raise ValueError(f"{folder}: missing config keys {sorted(required - cfg.keys())}")
    seeds = cfg["seeds"]
    if not isinstance(seeds, list) or not seeds \
            or any(type(s) is not int for s in seeds) or len(seeds) != len(set(seeds)):
        raise ValueError(f"{folder}: empty, duplicate or invalid seeds")
    if cfg["dataset"] != "v5" or cfg["signs"] not in H.SIGN_SETS \
            or cfg.get("canal_sign", "export") not in H.CANAL_SIGN_MODES:
        raise ValueError(f"{folder}: invalid dataset or sign policy")
    ref = cfg.get("sign_ref") or ("structure" if cfg["signs"] == "structure" else "gate3")
    if ref not in ("gate3", "structure"):
        raise ValueError(f"{folder}: invalid sign_ref {ref!r}")
    soft = cfg.get("soft")
    if soft is not None and (isinstance(soft, bool) or not isinstance(soft, (float, int))
                             or not np.isfinite(soft) or soft < 0):
        raise ValueError(f"{folder}: invalid soft penalty")
    if cfg["fold"] != fold or (fold is not None) != (cfg["regime"] == "R2"):
        raise ValueError(f"{folder}: config regime/fold differs from run layout")
    for slot in ("river", "canal"):
        codes = cfg[f"{slot}_constrained_wells"]
        if not isinstance(codes, list) or any(not isinstance(c, str) for c in codes) \
                or len(codes) != len(set(codes)):
            raise ValueError(f"{folder}: invalid {slot}_constrained_wells")
    if cfg.get("canal_sign", "export") == "free" and cfg["canal_constrained_wells"]:
        raise ValueError(f"{folder}: free canals cannot have constrained wells")
    H._canonicalize_args(H.args_from_config(cfg))
    return f"soft{soft:g}" if soft is not None else (
        "none" if cfg["signs"] == "none" else "hard")


def run_folders(run, lwo):
    """Require every expected fold before reading any seeds or building inputs."""
    if not run.is_dir():
        raise IncompleteRun(f"{run}: missing run folder")
    if not run.name.endswith("_lwo"):
        return [(run, None)]
    expected = {f"fold_{k}" for k in range(lwo["n_folds"])}
    actual = {p.name for p in run.glob("fold_*") if p.is_dir()}
    if actual - expected:
        raise ValueError(f"{run}: unexpected fold folders {sorted(actual - expected)}")
    if expected - actual:
        raise IncompleteRun(f"{run}: missing folds {sorted(expected - actual)}")
    return [(run / f"fold_{k}", k) for k in range(lwo["n_folds"])]


def saved_params(path, cfg, activity, core, verbose=True):
    """Require exact input-well coverage, finite gains and matching flags."""
    frame = read_table(path, verbose)
    required = {"code_bss", "group", "river_constrained", "canal_constrained"} | {
        f"gain_{s}" for s in SLOTS}
    if not required.issubset(frame.columns):
        raise ValueError(f"{path}: missing columns {sorted(required - set(frame.columns))}")
    if frame.code_bss.isna().any() or frame.code_bss.duplicated().any():
        raise ValueError(f"{path}: missing or duplicate well IDs")
    if set(frame.code_bss) != set(activity.index) or not core.issubset(set(frame.code_bss)):
        raise ValueError(f"{path}: incomplete or unexpected well support")
    frame = frame.set_index("code_bss").loc[activity.index].copy()
    if not np.isfinite(frame[[f"gain_{s}" for s in SLOTS]].to_numpy(dtype=float)).all():
        raise ValueError(f"{path}: non-finite gain; refusing to shrink support")
    for slot in ("river", "canal"):
        flag = frame[f"{slot}_constrained"]
        expected = frame.index.isin(cfg[f"{slot}_constrained_wells"])
        if not flag.isin([True, False]).all() or not np.array_equal(flag, expected):
            raise ValueError(f"{path}: {slot}_constrained differs from config")
        if (activity[f"{slot}_c"] & ~expected).any() \
                or (activity[slot] & expected).any():
            raise ValueError(f"{path}: {slot} activity differs from constraint flags")
    return frame


def load_run(run, core, lwo, verbose=True):
    """Read a whole run atomically, selecting R2 wells only in held-out folds."""
    if "_smoke" in run.parts:
        raise ValueError(f"{run}: smoke runs are not R4 evidence and must not be counted")
    inventory, signature = [], None
    for folder, fold in run_folders(run, lwo):
        config = folder / "config.json"
        if not config.is_file():
            raise IncompleteRun(f"{folder}: missing config.json")
        cfg = json.loads(config.read_text())
        if is_response_config(cfg):
            raise NotHybridRun(f"{run.name}: not a Hybrid-GNN v2 run (v4's response model, mode {cfg['mode']!r}, "
                               "ablation ladder rung 1); its signs are not this tool's channels")
        setting = validate_config(cfg, folder, fold)
        # Fold fingerprints differ. All model options and seed lists must agree.
        options = vars(H.args_from_config(cfg))
        current = {k: v for k, v in options.items() if k not in ("fold", "run")}
        current["seeds"] = sorted(cfg["seeds"])
        for slot in ("river", "canal"):
            current[f"{slot}_constrained_wells"] = sorted(cfg[f"{slot}_constrained_wells"])
        if signature is not None and current != signature:
            raise ValueError(f"{folder}: inconsistent configuration or seeds across folds")
        signature = current
        expected = {f"params_seed_{s}.csv" for s in cfg["seeds"]}
        actual = {p.name for p in folder.glob("params_seed_*.csv")}
        if actual - expected:
            raise ValueError(f"{folder}: unexpected parameter files {sorted(actual - expected)}")
        if expected - actual:
            raise IncompleteRun(f"{folder}: missing seed files {sorted(expected - actual)}")
        inventory.append((folder, fold, cfg, setting))

    parts = []
    for folder, fold, cfg, setting in inventory:
        activity = build_activity(cfg)
        if set(activity.columns) != set(H.CHANNELS) or activity.index.has_duplicates \
                or activity.index.isna().any() or not activity.isin([True, False]).all().all():
            raise ValueError(f"{folder}: invalid input activity mask")
        activity = activity.astype(bool)
        selected = sorted(c for c in core if fold is None or lwo["fold_of_well"][c] == fold)
        ref = cfg.get("sign_ref") or ("structure" if cfg["signs"] == "structure" else "gate3")
        reference = H._sign_map_for(ref, cfg.get("canal_sign", "export"))
        enforced = H._sign_map_for(cfg["signs"], cfg.get("canal_sign", "export"))
        for seed in sorted(cfg["seeds"]):
            frame = saved_params(folder / f"params_seed_{seed}.csv", cfg, activity, core, verbose)
            for slot in SLOTS:
                active = activity[slot]
                sign = pd.Series(reference[slot], index=activity.index)
                hard = pd.Series(enforced[slot], index=activity.index)
                if slot in ("river", "canal"):
                    active = active | activity[f"{slot}_c"]
                    # Free river/canal wells have no reference rule in this audit.
                    constrained = frame[f"{slot}_constrained"].eq(True)
                    sign = constrained.astype(float) * reference[f"{slot}_c"]
                    hard = constrained.astype(float) * enforced[f"{slot}_c"]
                codes = [c for c in selected if active.loc[c]]
                part = pd.DataFrame({"code_bss": codes, "seed": seed, "slot": slot,
                                     "gain": frame.loc[codes, f"gain_{slot}"].to_numpy(),
                                     "sign": sign.loc[codes].to_numpy(),
                                     "enforced": hard.loc[codes].to_numpy()})
                parts.append(part)
    params = pd.concat(parts, ignore_index=True)
    if params.duplicated(["code_bss", "seed", "slot"]).any():
        raise ValueError(f"{run}: repeated core well × seed × slot support")
    return params, inventory[0][2], inventory[0][3]


def summarise(params):
    """Keep no-rule active pairs visible, but out of wrong-sign denominators."""
    rows = []
    for slot in SLOTS:
        active = params.loc[params.slot.eq(slot)]
        signed = active.loc[active.sign.ne(0)]
        wrong = int((signed.gain * signed.sign < 0).sum())
        rows.append({"slot": slot, "active": len(active), "signed": len(signed),
                     "wrong": wrong, "rate": wrong / len(signed) if len(signed) else np.nan})
    return pd.DataFrame(rows).set_index("slot")


def discover_runs(names):
    """Default to p5 folders only; the smoke run is never included by default."""
    if names:
        return sorted({Path(n) if Path(n).is_dir() or Path(n).is_absolute() else RESULTS / n
                       for n in names})
    return sorted(p for p in RESULTS.glob("p5_*") if p.is_dir() and (
        (p / "config.json").is_file() or (p.name.endswith("_lwo")
                                          and any(p.glob("fold_*")))))


def write_report(runs, skipped):
    """Write one plain table per run family and preserve skipped-run coverage."""
    lines = ["# RQ2: wrong-signed Hybrid-GNN v2 gains in v5", "",
             "Analysis plan v3 §5 and Gate R4 criterion 2. No model is fitted. "
             "Counts use active core well × seed pairs from the model's rebuilt channel mask. "
             "Every declared seed and fold must be present; incomplete runs are skipped in full. "
             "R2 counts each core well only in its held-out fold.", "",
             "Recharge (three slots) must be ≥ 0; pumping (two slots) ≤ 0. "
             "River and canal must be ≥ 0 only where their saved constrained flag is true; "
             "free river/canal wells have no reference rule. `canal_sign=free` removes the canal rule. "
             "Reference signs use `sign_ref`, defaulting to structure for `signs=structure`, "
             "otherwise gate3, including none and soft runs. Exactly zero is not wrong.", "",
             "Active pairs include no-rule inputs. Signed pairs are the active pairs with a reference "
             "rule; the rate is wrong / signed pairs. An absent rate means no signed support. "
             "Settings are hard (gate3/structure), softλ, or none. Failures check only rules the "
             "run enforces by construction, including any built-in signs alongside a soft penalty.", ""]
    families = sorted({name.removesuffix("_lwo") for name in runs})
    for family in families:
        lines += [f"## {family}", "",
                  "| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |",
                  "| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |"]
        for name, (summary, cfg, setting) in sorted(runs.items()):
            if name.removesuffix("_lwo") != family:
                continue
            ref = cfg.get("sign_ref") or ("structure" if cfg["signs"] == "structure" else "gate3")
            for slot, row in summary.iterrows():
                rate = f"{row['rate']:.2%}" if row["signed"] else "—"
                lines.append(f"| {name} | {cfg['regime']} | {setting} | {cfg['signs']} | {ref} | {slot} | "
                             f"{int(row['active'])} | {int(row['signed'])} | {int(row['wrong'])} | {rate} |")
        lines.append("")
    if not runs:
        lines += ["No complete runs were counted.", ""]
    if skipped:
        lines += ["## Skipped incomplete runs", ""] + [f"- {reason}" for reason in skipped] + [""]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="*", metavar="RUN")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    if DATASET != "v5":
        print("ERROR: requires PFE_DATASET=v5", flush=True)
        return 1
    paths = discover_runs(args.runs)
    if not paths:
        print("No p5_ runs found in results/v5; no report written.", flush=True)
        return 0
    runs, skipped, failed = {}, [], False
    try:
        core, lwo = core_inputs()
        for run in paths:
            if run.name in runs:
                raise ValueError(f"Repeated run name: {run.name}")
            try:
                params, cfg, setting = load_run(run, core, lwo)
            except IncompleteRun as error:
                reason = str(error)
                print(f"SKIP incomplete run: {reason}", flush=True)
                skipped.append(reason)
                continue
            except NotHybridRun as error:
                reason = str(error)
                print(f"SKIP not a Hybrid-GNN v2 run: {reason}", flush=True)
                skipped.append(reason)
                continue
            summary = summarise(params)
            runs[run.name] = (summary, cfg, setting)
            print(f"{run.name} ({setting}):\n{summary.to_string()}", flush=True)
            bad = params.loc[(params.gain * params.sign < 0) & (params.sign * params.enforced > 0)]
            for slot, group in bad.groupby("slot"):
                pairs = ", ".join(f"{r.code_bss} seed {r.seed}" for r in group.itertuples())
                print(f"HARD SIGN VIOLATION: {run.name}, {slot}: {pairs}", flush=True)
                failed = True
        write_report(runs, skipped)
    except (ValueError, KeyError, OSError) as error:
        print(f"ERROR: {error}", flush=True)
        return 1
    print(f"Wrote {REPORT}; {len(runs)} complete runs, {len(skipped)} skipped; "
          f"{time.perf_counter() - started:.2f}s", flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
