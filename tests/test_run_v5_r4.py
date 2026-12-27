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
    "A": {"epochs": 579, "epochs_b": 268, "lr": 0.009, "lam_shape": 0.08, "lam_gain": 0.001, "lam_delta": 0.026},
    "B": {"epochs": 1352, "epochs_b": 285, "lr": 0.016, "lam_shape": 0.05, "lam_gain": 0.0006, "lam_delta": 0.032},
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
        for step in ("twin_v2", "p5_queue", "p5_queue2", "p5_M4_select"):
            result = run({"PY": str(fake), "P5_DRYRUN": "1", "P5_CONFIRMED": "1",
                          "P5_QUEUE_STEPS": "p5_M2", "P5_QUEUE2_STEPS": "p5_M4b"}, step)
            assert result.returncode == 1 and "accepts only R4 blocks" in result.stderr, (step, result.stderr)
            assert not marker.exists(), step
        # the second queue is locked like the first
        result = run({"PY": str(fake), "P5_QUEUE2_STEPS": "p5_M4b"}, "p5_queue2")
        assert result.returncode == 0 and "R4 is locked" in result.stdout, result.stdout + result.stderr
        assert not marker.exists()
    print("  1-2. locked without P5_CONFIRMED (both queues); a dry run refuses non-R4 steps (the queues and the "
          "RQ2 choice included) before starting anything")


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


def test_land_cover_block():
    """Block p5_H (plan v3 §9 item 18): 12 fits of arm D, own and shuffled land cover, R1 and the five folds, tuned settings."""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        write_best(root, "D")
        result = run({"PY": sys.executable, "P5_DRYRUN": "1", "P5_CONFIRMED": "1", "P5_SETTINGS": str(root)}, "p5_H")
        assert result.returncode == 0, result.stdout + result.stderr
        plan = Q.build_plan_from_lines("p5_H", commands(result.stdout))
        assert (plan.summary()["fits"], plan.summary()["assemblies"]) == (12, 2), plan.summary()
        seen = set()
        for task in plan.tasks:
            if task.kind != "fit":
                continue
            argv = task.argv
            value = lambda flag: argv[argv.index(flag) + 1]  # noqa: E731
            assert value("--arm") == "D" and value("--pumping-reconstruction") == "1", argv
            assert float(value("--lr")) == SETTINGS["D"]["lr"] and float(value("--epochs")) == SETTINGS["D"]["epochs"], argv
            assert argv[argv.index("--seeds") + 1:argv.index("--seeds") + 11] == [str(s) for s in range(10)], argv
            assert value("--run").startswith({"own": "p5_H_D_cover_r1", "shuffled": "p5_H_D_shuffled_r1"}[value("--land-cover")])
            seen.add((value("--land-cover"), value("--regime"), task.fold))
        assert len(seen) == 12, seen
    print("  4b. p5_H dry run: 12 fits (own and shuffled land cover, R1 and five folds), 2 assemblies")


def test_final_arms_block():
    """Block p5_I (plan v3 §9 item 18, land cover kept): arm C in R1 and the five folds, D without sign rules in R1, all with land cover."""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for arm in "CD":
            write_best(root, arm)
        result = run({"PY": sys.executable, "P5_DRYRUN": "1", "P5_CONFIRMED": "1", "P5_SETTINGS": str(root)}, "p5_I")
        assert result.returncode == 0, result.stdout + result.stderr
        plan = Q.build_plan_from_lines("p5_I", commands(result.stdout))
        assert (plan.summary()["fits"], plan.summary()["assemblies"]) == (7, 1), plan.summary()
        seen = set()
        for task in plan.tasks:
            if task.kind != "fit":
                continue
            argv = task.argv
            value = lambda flag: argv[argv.index(flag) + 1]  # noqa: E731
            arm = value("--arm")
            assert value("--land-cover") == "own" and value("--pumping-reconstruction") == "1", argv
            assert float(value("--lr")) == SETTINGS[arm]["lr"] and float(value("--epochs")) == SETTINGS[arm]["epochs"], argv
            assert argv[argv.index("--seeds") + 1:argv.index("--seeds") + 11] == [str(s) for s in range(10)], argv
            assert ("--signs" in argv and value("--signs") == "none") == (arm == "D"), argv
            assert value("--run").startswith({"C": "p5_I_C_cover_r1", "D": "p5_I_D_none_cover_r1"}[arm])
            seen.add((arm, value("--regime"), task.fold))
        assert len(seen) == 7 and {s[:2] for s in seen} == {("C", "R1"), ("D", "R1"), ("C", "R2")}, seen
        assert len({fold for arm, regime, fold in seen if regime == "R2"}) == 5, seen
    print("  4c. p5_I dry run: 7 fits (arm C in R1 and five folds, D without sign rules in R1), 1 assembly")


def test_lean_matrix_counts():
    """Every lean block dry-runs to the planned fits (docs/v5_runs.md §3, plan v3 §9 item 4)."""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for arm in SETTINGS:
            write_best(root, arm)
        results = ROOT / "results" / "v5"
        choice = results / "p5_M4_choice.json"
        existed = choice.exists()
        env = {"PY": sys.executable, "P5_DRYRUN": "1", "P5_CONFIRMED": "1", "P5_SETTINGS": str(root)}
        expected = {  # block: (fit tasks, assemblies, seed fits)
            "p5_M1": (22, 2, 220), "p5_M2": (22, 2, 220), "p5_M4a": (4, 0, 40), "p5_K_ref": (2, 0, 20),
            "p5_M3": (16, 0, 80), "p5_M5": (4, 0, 40), "p5_M6": (3, 0, 30), "p5_L": (5, 0, 50)}
        total = 0
        for block, (fits, assemblies, seed_fits) in expected.items():
            result = run(env, block)
            assert result.returncode == 0, (block, result.stdout + result.stderr)
            plan = Q.build_plan_from_lines(block, commands(result.stdout))
            counts = plan.summary()
            assert (counts["fits"], counts["assemblies"]) == (fits, assemblies), (block, counts)
            n = 0
            for task in plan.tasks:
                if task.kind != "fit":
                    continue
                argv = task.argv
                at = argv.index("--seeds")
                end = next((i for i in range(at + 1, len(argv)) if argv[i].startswith("--")), len(argv))
                n += end - at - 1
                if argv[2] == "src.models.hybrid_gnn":
                    arm = argv[argv.index("--arm") + 1]
                    tuned = SETTINGS["D" if arm.startswith(("E_", "F_")) else arm]
                    assert float(argv[argv.index("--epochs") + 1]) == tuned["epochs"], argv
            assert n == seed_fits, (block, n)
            total += seed_fits
        # M4b needs the choice of p5_M4_select; without it the block stops.
        if not existed:
            result = run(env, "p5_M4b")
            assert result.returncode == 1 and "p5_M4_select" in result.stderr, result.stderr
            choice.write_text('{"chosen": 10}', encoding="utf-8")
        try:
            result = run(env, "p5_M4b")
            assert result.returncode == 0, result.stdout + result.stderr
            plan = Q.build_plan_from_lines("p5_M4b", commands(result.stdout))
            counts = plan.summary()
            assert (counts["fits"], counts["assemblies"]) == (2 * 6 + 4, 2), counts
        finally:
            if not existed:
                choice.unlink()
        # Ladder: rung 1 is v4's response model with the pre-record fill; rung 2 switches every v5 piece off.
        result = run(env, "p5_L")
        lines = commands(result.stdout)
        rung1 = [line for line in lines if "src.models.response" in line]
        assert len(rung1) == 1 and "--pre-record mean" in rung1[0] and "--mode pooled --lam 0.01" in rung1[0]
        rung2 = next(line for line in lines if "p5_L2_r1" in line)
        for flag in ("--encoder none", "--imputed-pumping asis", "--recharge-channels local", "--canal-series plain",
                     "--recharge-model linear", "--kernels single", "--lam-gain 0.1"):
            assert flag in rung2, (flag, rung2)
    print(f"  5. lean blocks: planned fits match (M4b after its selection); {total + 160} seed fits in all")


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


def test_replay_check_step():
    """replay_check (Gate R4 criterion 3 on the machine type that made the checkpoints) only replays: it calls
    scripts.replay_check_v5 with the named runs, the same-machine tolerance 1e-5 m by default, one thread per worker
    and a CSV under results/v5/_diag/replay_check/ (imported by the pulls); a dry run refuses it like every non-R4 step."""
    with TemporaryDirectory() as directory:
        record = Path(directory) / "args"
        fake = Path(directory) / "fake_python"
        fake.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {shlex.quote(str(record))}\n"
                        f"echo OMP=$OMP_NUM_THREADS >> {shlex.quote(str(record))}\n")
        fake.chmod(0o755)
        result = run({"PY": str(fake), "REPLAY_RUNS": "p5_M1_A_r1_refit p5_M1_B_r1_refit", "REPLAY_WORKERS": "3",
                      "REPLAY_TAG": "test"}, "replay_check")
        assert result.returncode == 0, result.stdout + result.stderr
        assert record.read_text().splitlines() == [
            "-m", "scripts.replay_check_v5", "p5_M1_A_r1_refit", "p5_M1_B_r1_refit", "--tol", "1e-5",
            "--workers", "3", "--out", "results/v5/_diag/replay_check/replay_check_v5_test.csv", "OMP=1"]
        result = run({"PY": str(fake), "REPLAY_TOL": "1e-4", "REPLAY_WORKERS": "2", "REPLAY_TAG": "all"},
                     "replay_check")
        assert result.returncode == 0, result.stdout + result.stderr
        assert record.read_text().splitlines()[:6] == ["-m", "scripts.replay_check_v5", "--tol", "1e-4", "--workers", "2"]
        record.unlink()
        result = run({"PY": str(fake), "P5_DRYRUN": "1"}, "replay_check")
        assert result.returncode == 1 and "accepts only R4 blocks" in result.stderr and not record.exists()
    print("  6. replay_check replays the named runs (default: all) at 1e-5 m, one thread per worker, CSV under "
          "results/v5/_diag/replay_check/; a dry run refuses it")


if __name__ == "__main__":
    test_locked_and_refused()
    test_m2_dry_run()
    test_land_cover_block()
    test_final_arms_block()
    test_lean_matrix_counts()
    test_tuned_settings_required()
    test_replay_check_step()
    print("test_run_v5_r4: all checks passed; nothing fitted")
