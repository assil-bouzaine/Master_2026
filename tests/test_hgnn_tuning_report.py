"""Check tuning reports on synthetic journals, without fitting (plan v3 §3.7, §9.1).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_hgnn_tuning_report
"""
from contextlib import redirect_stdout
from datetime import datetime, timedelta
import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import optuna
from optuna.distributions import FloatDistribution, IntDistribution
from optuna.storages import JournalStorage
from optuna.storages.journal import JournalFileBackend
from optuna.trial import TrialState, create_trial

from src.analysis import hgnn_tuning_report as R

DISTRIBUTIONS = {
    "epochs": IntDistribution(300, 1500, log=True),
    "epochs_b": IntDistribution(0, 400),
    "lr": FloatDistribution(0.003, 0.03, log=True),
    "lam_shape": FloatDistribution(0.001, 1, log=True),
    "r": FloatDistribution(0.01, 0.5, log=True),
    "lam_delta": FloatDistribution(0.001, 1, log=True),
}
PARAMS = {"epochs": 300, "epochs_b": 200, "lr": 0.003,
          "lam_shape": math.sqrt(0.001), "r": 0.5, "lam_delta": 1.0}


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def fixtures(root):
    """Seven complete trials have 2–14 minute durations; other states must not count."""
    for arm in R.ARMS:
        folder = root / f"hgnn_{arm}_tuning"
        folder.mkdir(parents=True)
        storage = JournalStorage(JournalFileBackend(str(folder / "study.log")))
        study = optuna.create_study(study_name=f"hgnn_{arm}", direction="maximize", storage=storage)
        for number, value in enumerate((0.9, 0.8, 0.7, 0, -0.5, -1, -2000)):
            trial = create_trial(params=PARAMS, distributions=DISTRIBUTIONS, value=value)
            # create_trial has no timestamp arguments. Set them before journalling the trial.
            trial.datetime_start = datetime(2026, 1, 1) + timedelta(hours=number)
            trial.datetime_complete = trial.datetime_start + timedelta(minutes=2 * (number + 1))
            study.add_trial(trial)
        failed = create_trial(state=TrialState.FAIL, params=PARAMS, distributions=DISTRIBUTIONS)
        failed.datetime_start = datetime(2026, 1, 1)
        failed.datetime_complete = failed.datetime_start + timedelta(minutes=100)
        study.add_trial(failed)
        if arm == "D":
            study.add_trial(create_trial(state=TrialState.RUNNING, params=PARAMS,
                                         distributions=DISTRIBUTIONS))
        params = dict(PARAMS, lam_gain=999)  # The report must derive the gain, not trust this value.
        entries = {str(n): {"params": params, "0": scores[0], "1": scores[1],
                             "2": scores[2], "mean": sum(scores) / 3}
                   for n, scores in enumerate(((0.9, 0.1, 0.2), (0.8, 0.85, 0.9), (0.7, 0.6, 0.5)))}
        if arm == "B":
            del entries["1"]["2"]  # A stale mean must not make this row complete.
        if arm in ("A", "B"):
            write_json(folder / "reselect.json", entries)
        if arm == "A":
            write_json(folder / "best.json", {
                "trial": 1, "params": params, "scores": {str(s): entries["1"][str(s)] for s in (0, 1, 2)},
                "validation_median_nse_3seed": 0.85, "single_seed_best": 0.9,
                "arm": arm, "policy": "main", "dataset": "v5", "n_trials": 8,
                "config": {}, "code_version": {"git_commit": "synthetic-commit"},
            })


def test_counts_and_durations(root):
    for arm in R.ARMS:
        s = R.summary(R.read_arm(root, arm))
        assert (s["complete"], s["failed"], s["running"]) == (7, 1, int(arm == "D")), s
        assert (s["negative"], s["blown"]) == (3, 1), s
        assert (s["min"], s["median"], s["max"]) == (-2000, 0, 0.9), s
        assert (s["best_trial"], s["best_value"]) == (0, 0.9), s
        assert (s["duration_median"], s["duration_max"]) == (8, 14), s


def test_edges(root):
    for distribution in DISTRIBUTIONS.values():
        assert R.at_edge(distribution.low, distribution)
        assert R.at_edge(distribution.high, distribution)
        midpoint = (math.sqrt(distribution.low * distribution.high) if distribution.log
                    else (distribution.low + distribution.high) / 2)
        assert not R.at_edge(midpoint, distribution)
    for log in (False, True):
        distribution = FloatDistribution(1, 100, log=log)
        for fraction in (0.05, 0.95):
            value = math.exp(fraction * math.log(100)) if log else 1 + fraction * 99
            assert R.at_edge(value, distribution)
        value = math.exp(0.06 * math.log(100)) if log else 1 + 0.06 * 99
        assert not R.at_edge(value, distribution)
    rows = {row[0]: row for row in R.settings_rows(R.read_arm(root, "A"))}
    assert rows["epochs"][-1] == rows["lr"][-1] == "**at edge**"
    assert rows["epochs_b"][-1] == rows["lam_shape"][-1] == "no"
    assert rows["lam_gain"][1] == R.fmt(PARAMS["r"] * PARAMS["lam_shape"])
    # Different historical bounds must control the flag; no current search limits are assumed.
    record = R.read_arm(root, "A")
    record["trials"][1].distributions["epochs"] = IntDistribution(100, 900)
    assert R.settings_rows(record)[0][2:] == ["100.000 to 900.000", "linear", "no"]


def test_markdown(root, superseded, output):
    before = {p: p.read_bytes() for source in (root, superseded) for p in source.rglob("*") if p.is_file()}
    with redirect_stdout(io.StringIO()):
        R.main(["--root", str(root), "--superseded", str(superseded), "--out", str(output)])
    text = output.read_text(encoding="utf-8")
    assert "Validation period only: no test-period score is read or written" in text
    assert "§3 point 7 and §9 item 1" in text
    assert "| A | 7 | 1 | 0 | -2.000e+03 | 0.000 | 0.900 | 3 | 1 | 0 | 0.900 | 8.000 | 14.000 |" in text
    assert "| D | 7 | 1 | 1 |" in text
    assert "| 1 | 0.800 | 0.850 | 0.900 | 0.850 | 0.041 | **winner** |" in text
    assert "`synthetic-commit`" in text
    arm_b = text.split("## Arm B")[1].split("## Arm C")[0]
    assert "| 1 | 0.800 | 0.850 | pending | pending | pending |" in arm_b
    assert "pending (`best.json` missing)" in arm_b
    for arm in ("C", "D"):
        record = R.read_arm(root, arm)
        assert R.reselect_rows(record)[0][1:6] == ["pending"] * 5
    assert "superseded (imputed pumping detached), never used" in text
    assert "| A | 3 | 1 | 0.850 |" in text
    assert "| B | 3 | 1 | pending |" in text
    after = {p: p.read_bytes() for source in (root, superseded) for p in source.rglob("*") if p.is_file()}
    assert before == after, "Report reader changed an input or created an input file"
    assert R.fmt(-1000) == "-1000.000" and R.fmt(-1000.1) == "-1.000e+03"


def test_missing(root):
    absent = root / "absent"
    text = R.render(absent, absent)
    assert "| A | " + " | ".join(["pending"] * 12) + " |" in text
    assert not absent.exists(), "Missing inputs must not be created"


def test_resumed_and_source_hash(root):
    """A trial resumed after a stopped run (journal start days earlier) is counted, not timed; a remote
    best.json without git names its source hash."""
    folder = root / "hgnn_A_tuning"
    folder.mkdir(parents=True)
    storage = JournalStorage(JournalFileBackend(str(folder / "study.log")))
    study = optuna.create_study(study_name="hgnn_A", direction="maximize", storage=storage)
    for minutes in (10, 5 * 24 * 60):
        trial = create_trial(params=PARAMS, distributions=DISTRIBUTIONS, value=0.5)
        trial.datetime_start = datetime(2026, 11, 28)
        trial.datetime_complete = trial.datetime_start + timedelta(minutes=minutes)
        study.add_trial(trial)
    write_json(folder / "best.json", {
        "trial": 0, "params": dict(PARAMS), "scores": {"0": 0.5, "1": 0.5, "2": 0.5},
        "validation_median_nse_3seed": 0.5, "single_seed_best": 0.5, "arm": "A", "policy": "main",
        "dataset": "v5", "n_trials": 2, "config": {},
        "code_version": {"git_commit": None, "src_sha256": "0123456789abcdef" * 4}})
    s = R.summary(R.read_arm(root, "A"))
    assert (s["duration_median"], s["duration_max"], s["resumed"]) == (10, 10, 1), s
    text = R.render(root, root / "absent")
    assert "source hash `0123456789abcdef` (the remote runtime has no git)" in text
    assert "| A | 2 | 0 | 0 |" in text and text.split("| A | 2 | 0 | 0 |")[1].split("\n")[0].endswith("| 1 |")


if __name__ == "__main__":
    optuna.logging.set_verbosity(optuna.logging.ERROR)
    started = time.perf_counter()
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        root, superseded = folder / "current", folder / "old"
        fixtures(root)
        fixtures(superseded)
        test_counts_and_durations(root)
        test_edges(root)
        test_markdown(root, superseded, folder / "out/report.md")
        test_missing(folder)
        test_resumed_and_source_hash(folder / "resumed")
    print(f"test_hgnn_tuning_report: all checks passed ({time.perf_counter() - started:.2f}s); no fitting")
