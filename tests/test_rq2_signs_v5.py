"""Check RQ2 v5 saved-gain counts and Gate R4 criterion 2 without fitting.

    PFE_DATASET=v5 python -m tests.test_rq2_signs_v5

Temporary runs have known signs, inactive inputs and held-out folds. The
input-building function is always patched so these checks need no real KG.
"""
import contextlib
import io
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.analysis import rq2_signs_v5 as R

CORE = {"A", "B"}
LWO = {"n_folds": 2, "fold_of_well": {"A": 0, "B": 1, "C": 0}}


def config(**changes):
    cfg = {"arm": "D", "policy": "main", "regime": "R1", "fold": None,
           "seeds": [0, 1], "signs": "none", "sign_ref": None, "soft": None,
           "dataset": "v5", "river_constrained_wells": ["A"],
           "canal_constrained_wells": ["B"]}
    cfg.update(changes)
    return cfg


def activity(cfg):
    """Use a different well order from the CSV to expose positional joins."""
    frame = pd.DataFrame(True, index=["B", "C", "A"], columns=R.H.CHANNELS)
    frame["recharge_leakage"] = False
    frame.loc["B", "recharge_regional"] = False
    for slot in ("river", "canal"):
        frame[f"{slot}_c"] = frame.index.isin(cfg[f"{slot}_constrained_wells"])
        frame[slot] = ~frame[f"{slot}_c"]
    return frame


def params(seed):
    frame = pd.DataFrame({"code_bss": ["A", "B", "C"], "group": ["test"] * 3,
                          "river_constrained": [True, False, False],
                          "canal_constrained": [False, True, False]})
    for slot in R.SLOTS:
        frame[f"gain_{slot}"] = -1 if slot in R.H.PUMPING_CHANNELS else 1
    frame["gain_recharge_local"] = [-1, 2, -100] if seed == 0 else [0, -3, -100]
    frame["gain_recharge_regional"] = [1, -100, -100]
    frame["gain_recharge_leakage"] = [-100] * 3
    frame["gain_pumping"] = [4, -2, 100] if seed == 0 else [0, 3, 100]
    frame["gain_river"] = [-2 if seed == 0 else 0, -100, -100]
    frame["gain_canal"] = [-100, -1 if seed == 0 else 1, -100]
    return frame


def make_run(root, name, cfg=None, transform=None):
    """Write only configs and CSVs; sign checks do not need model checkpoints."""
    cfg = config() if cfg is None else cfg
    run = root / name
    folders = [(run / f"fold_{k}", k) for k in range(LWO["n_folds"])] \
        if name.endswith("_lwo") else [(run, None)]
    for folder, fold in folders:
        folder.mkdir(parents=True)
        saved = cfg | {"fold": fold, "regime": "R2" if fold is not None else cfg["regime"]}
        (folder / "config.json").write_text(json.dumps(saved))
        for seed in saved["seeds"]:
            frame = params(seed)
            if transform:
                frame = transform(frame, fold, seed)
            frame.to_csv(folder / f"params_seed_{seed}.csv", index=False)
    return run


def invoke(root, names):
    """Exercise CLI behavior, including its report, with all real inputs stubbed."""
    stream = io.StringIO()
    report = root / "report.md"
    with patch.object(R, "RESULTS", root), patch.object(R, "REPORT", report), \
            patch.object(R, "DATASET", "v5"), \
            patch.object(R, "core_inputs", return_value=(CORE, LWO)), \
            patch.object(R, "build_activity", side_effect=activity) as prepare, \
            contextlib.redirect_stdout(stream):
        status = R.main(names)
    return status, stream.getvalue(), report, prepare.call_count


def test_counts_and_none():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        run = make_run(root, "p5_M4_none")
        with patch.object(R, "build_activity", side_effect=activity) as prepare:
            gains, _, setting = R.load_run(run, CORE, LWO, False)
        assert prepare.call_count == 1
        assert setting == "none"
        summary = R.summarise(gains)
        expected = {"recharge_local": (4, 4, 2, 0.5), "recharge_regional": (2, 2, 0, 0),
                    "recharge_leakage": (0, 0, 0, np.nan), "pumping": (4, 4, 2, 0.5),
                    "pumping_unattributed": (4, 4, 0, 0), "river": (4, 2, 1, 0.5),
                    "canal": (4, 2, 1, 0.5)}
        for slot, (active, signed, wrong, rate) in expected.items():
            row = summary.loc[slot]
            assert tuple(row[["active", "signed", "wrong"]]) == (active, signed, wrong), row
            assert np.isnan(row["rate"]) if np.isnan(rate) else row["rate"] == rate
        assert set(gains.code_bss) == CORE
        status, output, report, calls = invoke(root, [run.name])
        assert status == 0 and "HARD SIGN VIOLATION" not in output
        assert calls == 1 and "| pumping | 4 | 4 | 2 | 50.00% |" in report.read_text()
    print("  1. exact counts, zero gains, core-only support, inactive slots and none exit pass")


def one_wrong_pump(frame, fold, seed):
    for slot in R.SLOTS:
        frame[f"gain_{slot}"] = 0.0
    if seed == 1:
        frame.loc[frame.code_bss.eq("A"), "gain_pumping"] = 2.0
    return frame


def test_hard_and_soft():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        hard = make_run(root, "p5_M4_hard", config(signs="gate3"), one_wrong_pump)
        status, output, report, _ = invoke(root, [hard.name])
        assert status == 1 and report.is_file()
        assert "HARD SIGN VIOLATION: p5_M4_hard, pumping: A seed 1" in output
        soft = make_run(root, "p5_M4_soft", config(soft=10))
        status, output, report, _ = invoke(root, [soft.name])
        assert status == 0 and "soft10" in output
        assert "| pumping | 4 | 4 | 2 | 50.00% |" in report.read_text()
        structure = make_run(root, "p5_structure", config(signs="structure"), one_wrong_pump)
        status, output, _, _ = invoke(root, [structure.name])
        assert status == 1 and "p5_structure, pumping: A seed 1" in output
    print("  2. hard gate3/structure violations name run, slot, well and seed; soft counts pass")


def test_lwo_selection():
    def fold_gains(frame, fold, seed):
        frame = one_wrong_pump(frame, fold, 0)
        frame["gain_recharge_local"] = [-1, 1, -100] if fold == 0 else [1, -1, -100]
        return frame

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        run = make_run(root, "p5_M4_none_lwo", transform=fold_gains)
        with patch.object(R, "build_activity", side_effect=activity) as prepare:
            gains, _, _ = R.load_run(run, CORE, LWO, False)
        row = R.summarise(gains).loc["recharge_local"]
        assert (row["active"], row["wrong"], row["rate"]) == (4, 4, 1)
        assert prepare.call_count == 2
        assert not gains.duplicated(["code_bss", "seed", "slot"]).any()
        status, _, report, _ = invoke(root, [run.name])
        assert status == 0 and "| recharge_local | 4 | 4 | 4 | 100.00% |" in report.read_text()
    print("  3. R2 counts each core well's held-out fold once across all seeds")


def test_incomplete_and_discovery():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        run = make_run(root, "p5_partial_lwo")
        (run / "fold_1" / "params_seed_1.csv").unlink()
        status, output, report, calls = invoke(root, [])
        assert status == 0 and "SKIP incomplete run:" in output
        assert "params_seed_1.csv" in output and calls == 0
        text = report.read_text()
        assert "No complete runs were counted" in text and "| pumping |" not in text
        make_run(root, "_smoke")
        with patch.object(R, "RESULTS", root):
            assert R.discover_runs([]) == [run]
        status, output, _, calls = invoke(root, ["_smoke"])
        assert status == 1 and "smoke runs are not R4 evidence" in output and calls == 0
        status, output, _, calls = invoke(root, ["missing"])
        assert status == 0 and "missing run folder" in output and calls == 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        status, output, report, calls = invoke(root, [])
        assert status == 0 and "No p5_ runs found" in output
        assert not report.exists() and calls == 0
    print("  4. incomplete seed support skips the whole run before prepare; empty discovery writes nothing")


def test_free_canal_and_references():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cfg = config(sign_ref="structure", canal_sign="free", canal_constrained_wells=[])

        def free_flags(frame, fold, seed):
            return frame.assign(canal_constrained=False)

        run = make_run(root, "p5_free_canal", cfg, free_flags)
        with patch.object(R, "build_activity", side_effect=activity):
            gains, _, _ = R.load_run(run, CORE, LWO, False)
        summary = R.summarise(gains)
        assert summary.loc["canal", "active"] == 4
        assert summary.loc["canal", "signed"] == 0
        assert np.isnan(summary.loc["canal", "rate"])
        assert summary.loc["river", "signed"] == 2
    print("  5. structure reference and free canal obey the brief's constrained-well eligibility")


def test_invalid_support():
    cases = {
        "missing_core": lambda f: f.loc[f.code_bss.ne("B")],
        "duplicate_well": lambda f: pd.concat([f, f.iloc[:1]]),
        "nonfinite": lambda f: f.assign(gain_pumping=np.nan),
        "wrong_flag": lambda f: f.assign(river_constrained=False),
        "missing_column": lambda f: f.drop(columns="gain_pumping"),
    }
    for label, transform in cases.items():
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_run(root, "p5_invalid", transform=lambda f, fold, seed: transform(f))
            status, output, report, _ = invoke(root, [])
            assert status == 1 and "ERROR:" in output, (label, output)
            assert not report.exists(), label
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        run = make_run(root, "p5_bad_folds_lwo")
        path = run / "fold_1" / "config.json"
        cfg = json.loads(path.read_text()) | {"seeds": [0]}
        path.write_text(json.dumps(cfg))
        status, output, _, calls = invoke(root, [])
        assert status == 1 and "inconsistent configuration or seeds" in output and calls == 0
    print("  6. malformed gains, flags, well support and inconsistent fold seeds fail closed")


def test_response_model_run_skipped():
    """Ladder rung 1 (v4's response model, no "model" key, a "mode") is skipped with its reason, never counted and
    never an error; the Hybrid-GNN v2 runs beside it are counted as usual."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        make_run(root, "p5_M2_D_r1")
        rung1 = root / "p5_L1_r1"
        rung1.mkdir()
        (rung1 / "config.json").write_text(json.dumps({"mode": "pooled", "signs": "gate3", "seeds": [0, 1],
                                                       "arm": "D", "run": "p5_L1_r1"}))
        status, output, report, calls = invoke(root, [])
        assert status == 0, output
        assert "SKIP not a Hybrid-GNN v2 run: p5_L1_r1" in output and "ERROR" not in output
        text = report.read_text()
        assert "p5_L1_r1" in text and "p5_M2_D_r1" in text
    print("  7. a response-model run (ladder rung 1) is skipped with its reason; hybrid runs are still counted")


if __name__ == "__main__":
    started = time.perf_counter()
    # Any accidental unpatched real preparation is a test failure.
    with patch.object(R.H, "prepare", side_effect=AssertionError("Real prepare called")):
        test_counts_and_none()
        test_hard_and_soft()
        test_lwo_selection()
        test_incomplete_and_discovery()
        test_free_canal_and_references()
        test_invalid_support()
        test_response_model_run_skipped()
    print(f"test_rq2_signs_v5: all checks passed ({time.perf_counter() - started:.2f}s)")
