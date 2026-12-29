"""Report validation-only Hybrid-GNN tuning (analysis plan v3 §3 point 7, §9 item 1).

Read the Optuna journals and saved re-selection files without importing the model or
fitting anything. Missing files stay pending so a copy of an unfinished run is useful.
The detached-pumping tuning is shown separately because it must never supply settings.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.analysis.hgnn_tuning_report
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from statistics import mean, median, pstdev

import optuna
from optuna.storages import JournalStorage
from optuna.storages.journal import JournalFileBackend
from optuna.trial import TrialState

from src.config import ROOT

ARMS = ("A", "B", "C", "D")
SETTINGS = ("epochs", "epochs_b", "lr", "lam_shape", "lam_gain", "r", "lam_delta")
DEFAULT_ROOT = ROOT / "results/v5"
DEFAULT_SUPERSEDED = DEFAULT_ROOT / "_superseded/hidden_2026-11-28"
DEFAULT_OUT = ROOT / "docs/hgnn_tuning_v5.md"


def fmt(value):
    """Keep absent values explicit and very negative scores readable."""
    if value is None:
        return "pending"
    return f"{value:.3e}" if value < -1000 else f"{value:.3f}"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def read_arm(root, arm):
    """Load an existing journal only; never create a missing study or journal."""
    folder = Path(root) / f"hgnn_{arm}_tuning"
    path = folder / "study.log"
    trials = []
    if path.exists():
        storage = JournalStorage(JournalFileBackend(str(path)))
        study = optuna.load_study(study_name=f"hgnn_{arm}", storage=storage)
        trials = study.get_trials(deepcopy=False)
    return {"trials": trials, "journal_exists": path.exists(),
            "reselect": read_json(folder / "reselect.json"),
            "best": read_json(folder / "best.json")}


RESTART_MINUTES = 360   # no fit takes 6 h: a longer span is a trial resumed after a stopped run


def summary(record):
    """Count finished seed-0 scores; elapsed times exclude failed and running trials, and trials
    resumed after a stopped run (their journal start is the first run's)."""
    trials = record["trials"]
    complete = [t for t in trials if t.state == TrialState.COMPLETE]
    values = [t.value for t in complete]
    spans = [(t.datetime_complete - t.datetime_start).total_seconds() / 60
             for t in complete
             if t.datetime_start is not None and t.datetime_complete is not None]
    durations = [m for m in spans if m <= RESTART_MINUTES]
    best = min(complete, key=lambda t: (-t.value, t.number)) if complete else None
    return {
        "complete": len(complete),
        "failed": sum(t.state == TrialState.FAIL for t in trials),
        "running": sum(t.state == TrialState.RUNNING for t in trials),
        "min": min(values) if values else None,
        "median": median(values) if values else None,
        "max": max(values) if values else None,
        "negative": sum(v < 0 for v in values),
        "blown": sum(v < -1 for v in values),
        "best_trial": best.number if best is not None else None,
        "best_value": best.value if best is not None else None,
        "duration_median": median(durations) if durations else None,
        "duration_max": max(durations) if durations else None,
        "resumed": len(spans) - len(durations),
    }


def at_edge(value, distribution):
    """Measure the nearest bound in the scale Optuna searched, including integer logs."""
    low, high = distribution.low, distribution.high
    if distribution.log:
        value, low, high = math.log(value), math.log(low), math.log(high)
    if low == high:
        return True
    distance = min(value - low, high - value) / (high - low)
    return distance <= 0.05 or math.isclose(distance, 0.05, abs_tol=1e-12)


def table(header, rows):
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
            *("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows), ""]


def reselect_rows(record):
    """Use the tuner's top-three ordering; incomplete seed triples have no mean or sd."""
    complete = [t for t in record["trials"] if t.state == TrialState.COMPLETE]
    candidates = sorted(complete, key=lambda t: (-t.value, t.number))[:3]
    cache = record["reselect"] or {}
    best = record["best"]
    rows = []
    for trial in candidates:
        entry = cache.get(str(trial.number), {})
        values = [entry.get(str(seed)) for seed in (0, 1, 2)]
        ready = all(value is not None for value in values)
        winner = "**winner**" if best is not None and best["trial"] == trial.number else ""
        rows.append([str(trial.number), *(fmt(value) for value in values),
                     fmt(mean(values) if ready else None),
                     fmt(pstdev(values) if ready else None), winner])
    return rows or [["pending"] * 7]


def settings_rows(record):
    """Read search bounds from the winning trial, not from today's tuning defaults."""
    best = record["best"]
    if best is None:
        return []
    trial = next(t for t in record["trials"] if t.number == best["trial"])
    params = best["params"]
    rows = []
    for name in SETTINGS:
        value = params["r"] * params["lam_shape"] if name == "lam_gain" else params[name]
        if name == "lam_gain":
            rows.append([name, fmt(value), "derived: r × lam_shape", "—", "—"])
        else:
            distribution = trial.distributions[name]
            rows.append([name, fmt(value), f"{fmt(distribution.low)} to {fmt(distribution.high)}",
                         "log" if distribution.log else "linear",
                         "**at edge**" if at_edge(value, distribution) else "no"])
    return rows


def shown(path):
    """A path relative to the repository when it is inside it (the docs are public)."""
    path = Path(os.path.abspath(path))      # absolute, without following links: the data may be linked from another disk
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name


def render(root, superseded):
    records = {arm: read_arm(root, arm) for arm in ARMS}
    lines = [
        "# Hybrid-GNN v2 tuning (dataset v5)", "",
        f"Generated by `src/analysis/hgnn_tuning_report.py` from `{shown(root)}`; first tuning: "
        f"`{shown(superseded)}`.",
        "Plan v3 §3 point 7 and §9 item 1 (`docs/analysis_plan_v3.md`).",
        "Validation period only: no test-period score is read or written.", "",
        "Each arm has a budget of 24 Optuna trials on seed 0; the top three are re-checked with seeds 1 and 2.",
        "The winner has the highest mean of the three validation median NSE values.",
        "NSE summaries and negative/blown counts use complete trials only: negative < 0; blown < −1.",
        "Durations are elapsed minutes from complete trials' start and completion timestamps; a trial "
        "resumed after a stopped run (a span over 6 h) is left out of them and counted as resumed.", "",
        "## Seed-0 summary", "",
    ]
    rows = []
    for arm, record in records.items():
        s = summary(record)
        rows.append([arm, *(str(s[key]) if record["journal_exists"] else "pending"
                            for key in ("complete", "failed", "running")),
                     *(fmt(s[key]) for key in ("min", "median", "max")),
                     *(str(s[key]) if record["journal_exists"] else "pending"
                       for key in ("negative", "blown")),
                     str(s["best_trial"]) if s["best_trial"] is not None else "pending",
                     *(fmt(s[key]) for key in ("best_value", "duration_median", "duration_max")),
                     str(s["resumed"]) if record["journal_exists"] else "pending"])
    lines += table(["arm", "complete", "failed", "running", "NSE min", "NSE median", "NSE max",
                    "negative", "blown", "best trial", "best NSE", "minutes median", "minutes max",
                    "resumed"], rows)
    for arm, record in records.items():
        lines += [f"## Arm {arm}", "", "### Re-selection", "",
                  "Seed scores are validation median NSE; sd is the population sd over seeds 0, 1 and 2.", ""]
        lines += table(["trial", "seed 0", "seed 1", "seed 2", "mean", "sd", "selection"],
                       reselect_rows(record))
        lines += ["### Winner's settings", ""]
        best = record["best"]
        if best is None:
            lines += ["pending (`best.json` missing).", ""]
            continue
        version = best.get("code_version") or {}
        commit, digest = version.get("git_commit"), version.get("src_sha256")
        code = (f"git commit `{commit}`" if commit else
                f"source hash `{digest[:16]}` (the remote runtime has no git)" if digest else "not recorded")
        lines += [f"Winner: trial {best['trial']}; code: {code}.", "",
                  "**at edge** means within 5% of a search bound, measured in the searched scale.", ""]
        lines += table(["setting", "value", "search range", "scale", "at edge"], settings_rows(record))
    lines += ["## Superseded first tuning", "",
              "**superseded (imputed pumping detached), never used**.",
              "Plan v3 §9 item 1 replaced detached imputed pumping with flat imputed years for training",
              "and ordinary gradients after the first tuning's failures. The same tuning budget was re-run.", ""]
    rows = []
    for arm in ARMS:
        record = read_arm(superseded, arm)
        s = summary(record)
        best = record["best"]
        rows.append([arm, *(str(s[key]) if record["journal_exists"] else "pending"
                            for key in ("negative", "blown")),
                     fmt(best.get("validation_median_nse_3seed") if best is not None else None)])
    lines += table(["arm", "negative", "blown", "3-seed winner NSE"], rows)
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--superseded", type=Path, default=DEFAULT_SUPERSEDED)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    text = render(args.root, args.superseded)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
