"""The R4 framework of scripts/run_v5_cpu.sh (docs/v5_runs.md): locked, dry-run only prints, tuned settings required.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_run_v5_r4

No fitting: the runner is only dry-run, and a fake interpreter proves that a refused dry run starts nothing.

Checks:
1. Without P5_CONFIRMED=1 an R4 block prints that it is locked and emits no command.
2. P5_DRYRUN=1 refuses any step that is not an R4 block (e.g. twin_v2) before it starts anything.
3. The dry run of p5_M2 (D vs C) gives exactly the planned fits: recon. 1 in all regimes (R1, five folds and their
   assembly with the model's sd floor, f25, f50, refit) and recon. 2 and 3 in R1, for arms C and D, 10 seeds each,
   each arm with its own tuned settings; scripts/p4_queue.py parses them (assembly after its folds, refits free).
4. A missing best.json, or one tuned before plan v3 §9 item 1 (imputed pumping not flat), stops the block: the
   runner never falls back to the model's defaults.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

from scripts import p4_queue as Q

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = {
    "C": {"epochs": 435, "epochs_b": 347, "lr": 0.0123456789, "lam_shape": 0.2, "lam_gain": 0.004, "lam_delta": 0.03},
    "D": {"epochs": 486, "epochs_b": 296, "lr": 0.0098765432, "lam_shape": 0.1, "lam_gain": 0.002, "lam_delta": 0.05},
}


def write_best(root, arm, imputed="flat"):
    folder = root / f"hgnn_{arm}_tuning"
    folder.mkdir(parents=True, exist_ok=True)
    config = dict(SETTINGS[arm], imputed_pumping=imputed, arm=arm)
    (folder / "best.json").write_text(json.dumps({"arm": arm, "config": config}), encoding="utf-8")


def run(env, steps):
    full = os.environ | {"PFE_DATASET": "v5", "STEPS": steps} | env
    full.pop("STATUS_FILE", None)
    return subprocess.run(["bash", "scripts/run_v5_cpu.sh"], cwd=ROOT, env=full, capture_output=True, text=True,
                          timeout=120)


def commands(stdout):
    return [line for line in stdout.splitlines() if line and not line.startswith("== ")]


def test_locked_and_refused():
    result = run({"PY": sys.executable}, "p5_M2")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "R4 is locked" in result.stdout and not commands(result.stdout.replace(
        "R4 is locked until Gate R3 and Assil's scope decision (docs/v5_runs.md)", ""))
    with TemporaryDirectory() as directory:
        marker = Path(directory) / "called"
        fake = Path(directory) / "fake_python"
        fake.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(marker))}\n")
        fake.chmod(0o755)
        result = run({"PY": str(fake), "P5_DRYRUN": "1", "P5_CONFIRMED": "1"}, "twin_v2")
        assert result.returncode == 1 and "accepts only p5_ steps" in result.stderr, result.stderr
        assert not marker.exists()
    print("  1-2. locked without P5_CONFIRMED; a dry run refuses non-R4 steps before starting anything")


def test_m2_dry_run():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for arm in ("C", "D"):
            write_best(root, arm)
        env = {"PY": sys.executable, "P5_DRYRUN": "1", "P5_CONFIRMED": "1", "P5_SETTINGS": str(root)}
        result = run(env, "p5_M2")
        assert result.returncode == 0, result.stdout + result.stderr
        lines = commands(result.stdout)
        plan = Q.build_plan_from_lines("p5_M2", lines)
        counts = plan.summary()
        assert counts["fits"] == 2 * (1 + 5 + 3) + 2 * 2 and counts["assemblies"] == 2, counts
        assert counts["refits"] == 0 and counts["dependencies"] == 2 * 5, counts
        runs = {task.run for task in plan.tasks}
        assert runs == {f"p5_M2_{arm}_r1{suffix}" for arm in "CD" for suffix in ("", "_lwo", "_f25", "_f50", "_refit")} \
            | {f"p5_M2_{arm}_r{recon}" for arm in "CD" for recon in (2, 3)}, runs
        for task in plan.tasks:
            argv = task.argv
            if task.kind == "assembly":
                assert "sd_floor=SD_FLOOR" in argv[2] and argv[4:] == [str(s) for s in range(10)], argv
                continue
            arm = argv[argv.index("--arm") + 1]
            settings = SETTINGS[arm]
            for flag, key in (("--epochs", "epochs"), ("--epochs-b", "epochs_b"), ("--lr", "lr"),
                              ("--lam-shape", "lam_shape"), ("--lam-gain", "lam_gain"), ("--lam-delta", "lam_delta")):
                assert float(argv[argv.index(flag) + 1]) == settings[key], (flag, argv)
            seeds = argv[argv.index("--seeds") + 1:argv.index("--seeds") + 11]
            assert seeds == [str(s) for s in range(10)], argv
            recon = argv[argv.index("--pumping-reconstruction") + 1]
            regime = argv[argv.index("--regime") + 1]
            assert recon == "1" or regime == "R1", argv
            assert (task.fold is not None) == (regime == "R2"), argv
    print(f"  3. p5_M2 dry run: {counts['fits']} fits, {counts['assemblies']} assemblies, tuned settings per arm")


def test_tuned_settings_required():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        write_best(root, "C")
        env = {"PY": sys.executable, "P5_DRYRUN": "1", "P5_CONFIRMED": "1", "P5_SETTINGS": str(root)}
        result = run(env, "p5_M2")
        assert result.returncode == 1 and "no tuned settings for arm D" in result.stderr, result.stderr
        write_best(root, "D", imputed="hidden")
        result = run(env, "p5_M2")
        assert result.returncode == 1 and "not a tuning of the amended model" in result.stderr, result.stderr
    print("  4. a missing or pre-amendment best.json stops the block")


if __name__ == "__main__":
    test_locked_and_refused()
    test_m2_dry_run()
    test_tuned_settings_required()
    print("test_run_v5_r4: all checks passed; nothing fitted")
