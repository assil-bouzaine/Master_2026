"""Offline checks of the Kaggle CPU runner for analysis plan v2 and v3 R4 (docs/v5_runs.md §6).

Run with PFE_DATASET=v5 python -m tests.test_kaggle_runner. Use temporary folders
and stand-ins for Kaggle and for the shell's model commands.
"""
import ast
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import textwrap
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import kaggle_cpu as local
with patch.dict(os.environ, PFE_DATASET="v4"):
    from scripts import kaggle_cpu_run as remote


def test_dispatcher(root):
    script = Path("scripts/run_v4_cpu.sh")
    (root / script).parent.mkdir()
    shutil.copy2(local.ROOT / script, root / script)
    status = root / "failed.txt"
    worker = root / "worker"
    worker.write_text('#!/bin/bash\n[[ "$*" != *"--run twin_slices"* ]]\n')
    worker.chmod(0o755)
    cases = [
        ("/bin/false", "twin_grid", ["twin_grid"]),
        ("/bin/false", "naive", ["naive"]),
        ("/bin/true", "twin_grid naive", []),
        ("/bin/true", "naive nosuchstep", ["nosuchstep"]),
        ("/bin/false", "ladder ladder2 twin_pilot twin_slices", ["ladder", "ladder2", "twin_pilot", "twin_slices"]),
        (str(worker), "twin_slices naive", ["twin_slices"]),
    ]
    for python, steps, failed in cases:
        result = subprocess.run(["bash", str(script)], cwd=root, capture_output=True, text=True,
                                env=dict(os.environ, PY=python, STEPS=steps, STATUS_FILE=str(status)))
        assert result.returncode == int(bool(failed)), result.stdout + result.stderr
        assert status.read_text().splitlines() == failed
        if failed:
            assert f"== failed steps: {' '.join(failed)}" in result.stdout
            assert "done" in result.stdout
    print("  1. dispatcher: all worker groups, foreground failures, unknown steps, and continuation")


def test_status(root):
    failed_file = root / "dispatcher.txt"
    status_file = root / "run_status.json"
    steps = "naive twin_grid"
    for rc, budget, failed in [(0, False, []), (1, False, ["twin_grid"]), (-signal.SIGTERM, True, [])]:
        failed_file.write_text("".join(f"{step}\n" for step in failed))
        remote.write_run_status(status_file, failed_file, rc, budget, steps)
        status = json.loads(status_file.read_text())
        assert status["exit"] == rc and status["budget_stop"] is budget
        assert status["failed_steps"] == failed and status["steps"] == steps
        assert status["env"] == {}
        assert datetime.fromisoformat(status["finished_utc"]).utcoffset() == timedelta(0)

    worker = root / "worker"
    worker.write_text("#!/bin/bash\nexec /bin/sleep 30\n")
    with (patch.object(remote, "CODE", root), patch.object(remote, "LOG", root / "runner.log"),
          patch.object(remote, "DEADLINE", time.time() + 1)):
        worker.chmod(0o755)
        rc, budget = remote.run("nosuchstep naive",
                                dict(os.environ, PY=str(worker), STATUS_FILE=str(failed_file)))
    assert rc == -signal.SIGTERM and budget
    assert failed_file.read_text().splitlines() == ["nosuchstep"]
    print("  2. run status: clean, failed, budget stop, and a failure before the deadline")


def test_kernel_env(root):
    stdout = io.StringIO()
    source = local.ROOT / "scripts" / "kaggle_cpu_run.py"
    staged = root / "kernel" / source.name
    extra = {"P4_CONFIRMED": "1", "P4_FIXED": "3000", "P4_SEEDS": "0 1 2",
             "EMPTY": "", "LABEL": 'é="quoted" \\ tab\t\nnext line'}
    args = [arg for key, value in extra.items() for arg in ("--env", f"{key}={value}")]
    with (patch.object(local, "STAGE", root), patch.object(local, "user", return_value="fixture"),
          patch.object(local, "kg", return_value="ready"), patch.object(local, "bundle", return_value=root),
          patch.object(local, "upload") as upload, patch.object(local, "push_kernel"), redirect_stdout(stdout)):
        local.main(["push"])
        assert staged.read_bytes() == source.read_bytes()
        local.main(["push", *args])
        assert upload.call_count == 2

    code = staged.read_text()
    ast.parse(code)
    staged_env = next(line for line in code.splitlines() if line.startswith("KERNEL_ENV = "))
    env = ast.literal_eval(staged_env.removeprefix("KERNEL_ENV = "))
    assert env == extra
    assert code.replace(staged_env, "KERNEL_ENV = {}", 1) == source.read_text()
    assert json.loads(stdout.getvalue().split("kernel environment overrides: ")[1]) == extra

    failed = root / "failed_steps.txt"
    status = root / "run_status.json"
    with patch.object(remote, "KERNEL_ENV", env), patch.dict(os.environ, {"P4_FIXED": "100", "JOBS": "12345"}):
        shell = remote.shell_env(failed)
        assert {key: shell[key] for key in extra} == extra
        assert shell["PY"] == sys.executable and shell["PYTHONPATH"] == remote.pythonpath()
        assert shell["JOBS"] == str(len(os.sched_getaffinity(0))) and shell["STATUS_FILE"] == str(failed)
        assert os.environ["P4_FIXED"] == "100"
        remote.write_run_status(status, failed, 0, False, "p4_B1")
    assert json.loads(status.read_text())["env"] == extra
    print("  3. push stages literal overrides, and the shell and status receive those values")


def test_invalid_kernel_env():
    protected = ["PY", "PYTHONPATH", "STEPS", "JOBS", "STATUS_FILE", "PYTHONIOENCODING",
                 "PYTHONUNBUFFERED", "PFE_DATASET", "PFE_THREADS", "PFE_RESULTS", "BUDGET_H",
                 "SYNC_S", "KAGGLE_INPUT", "KAGGLE_WORK", "PFE_CODE", "PIN_TARGET", "PFE_STATE"]
    assignments = [(f"{key}=value", f"cannot override {key}") for key in protected]
    assignments += [(value, "expects KEY=VALUE") for value in ("NO_VALUE", "lower=1", "A-B=1", "=empty")]
    with (patch.object(local, "user") as user, patch.object(local, "kg") as kg,
          patch.object(local, "bundle") as bundle, patch.object(local, "upload") as upload):
        for assignment, expected in assignments:
            try:
                local.main(["push", "--env", "P4_CONFIRMED=1", "--env", assignment])
            except SystemExit as error:
                assert expected in str(error)
            else:
                raise AssertionError(f"push accepted {assignment}")
        for call in (user, kg, bundle, upload):
            call.assert_not_called()
    print("     rejected protected names and malformed assignments before any Kaggle work")


def fixture_output(folder, run, seed):
    path = folder / local.CPU_RESULTS / run / "seed_0.json"
    path.parent.mkdir(parents=True)
    path.write_text(seed)
    (folder / "run_kaggle_cpu.log").write_text(f"session for {run}\n")
    return path.relative_to(folder)


def snapshot(folder):
    return {path.relative_to(folder): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def test_pull_merge(root):
    stage = root / "stage"
    results = root / "local_results"
    output = stage / "output"
    previous = stage / "output_prev"
    state = stage / "state"
    incoming = stage / "output_incoming"
    legacy = fixture_output(output, "legacy", "legacy seed")
    archive = root / "state.zip"
    assert local.bundle_state(stage, archive)
    with zipfile.ZipFile(archive) as z:
        assert z.read(legacy.as_posix()) == b"legacy seed"

    first, second = root / "first", root / "second"
    seed_a = fixture_output(first, "runA", "seed A")
    seed_b = fixture_output(second, "runB", "seed B")
    incoming.mkdir()
    (incoming / "leftover").touch()
    for fixture in (first, second):
        with patch.object(local, "download_output", side_effect=lambda dst: shutil.copytree(
                fixture, dst, dirs_exist_ok=True)):
            local.pull(stage, results)
        assert snapshot(output) == snapshot(fixture)
        assert (state / seed_a).read_text() == "seed A"
        assert (state / legacy).read_text() == "legacy seed"
    assert snapshot(previous) == snapshot(first)
    assert not results.exists()
    assert local.bundle_state(stage, archive)
    with zipfile.ZipFile(archive) as z:
        assert z.read(seed_a.as_posix()) == b"seed A"
        assert z.read(seed_b.as_posix()) == b"seed B"
    # --state-runs: only the named runs are sent for resume, and no archive when none match
    assert local.bundle_state(stage, archive, state_runs=["runA*"])
    with zipfile.ZipFile(archive) as z:
        assert z.namelist() == [seed_a.as_posix()]
    archive.unlink()
    assert not local.bundle_state(stage, archive, state_runs=[]) and not archive.exists()

    folders = (output, previous, state)
    before = [snapshot(folder) for folder in folders]

    def interrupted_download(destination):
        (destination / "partial_download").touch()
        raise OSError("mock download failed")

    with patch.object(local, "download_output", side_effect=interrupted_download):
        try:
            local.pull(stage, results)
        except OSError as error:
            assert str(error) == "mock download failed"
        else:
            raise AssertionError("The interrupted download should fail")
    assert [snapshot(folder) for folder in folders] == before
    with patch.object(local, "download_output"):  # download returns without a log
        try:
            local.pull(stage, results)
        except SystemExit as error:
            assert "run_kaggle_cpu.log" in str(error)
        else:
            raise AssertionError("The download without a log should fail")
    assert [snapshot(folder) for folder in folders] == before
    print("  4. pull merge: remembered both partial runs and the older download after failed pulls")


def test_pull_status(root):
    stage, results, fixture = root / "stage", root / "local_results", root / "fixture"
    seed = fixture_output(fixture, "finished", "")
    prediction = fixture / seed.with_name("predictions.parquet")
    prediction.touch()
    world = fixture / local.CPU_RESULTS / "twin" / "cell" / "world_0.json"
    world.parent.mkdir(parents=True)
    world.write_text("{}")
    cases = [(0, False, [], 0), (1, False, ["naive"], 1), (2, False, [], 1),
             (-signal.SIGTERM, True, [], 0), (-signal.SIGTERM, True, ["naive"], 1)]
    for count, (rc, budget, failed, expected) in enumerate(cases):
        (fixture / seed).write_text(str(count))
        (fixture / "run_status.json").write_text(json.dumps(
            {"exit": rc, "budget_stop": budget, "failed_steps": failed}))
        with (patch.object(local, "download_output", side_effect=lambda dst: shutil.copytree(
                  fixture, dst, dirs_exist_ok=True)),
              patch.object(local.subprocess, "run") as evaluate):
            exit_code = 0
            try:
                local.pull(stage, results)
            except SystemExit as error:
                exit_code = error.code
            assert exit_code == expected
            evaluate.assert_called_once()
            assert evaluate.call_args.args[0][1:] == ["-m", "src.models.evaluate", "finished"]
            assert evaluate.call_args.kwargs["env"]["PFE_RESULTS"] == str(results)
        assert (results / "finished" / prediction.name).is_file()
        assert (results / "twin" / "cell" / world.name).is_file()
        assert (stage / "state" / seed).read_text() == str(count)
    print("  5. pull status: new files replace old copies, predictions and twins survive failures")


def test_bundle(root):
    started = time.perf_counter()
    archive = local.bundle(root / "stage") / "cpu_bundle.zip"
    print(f"     archive: {archive.stat().st_size} bytes in {time.perf_counter() - started:.2f}s")
    extracted = root / "extracted"
    with zipfile.ZipFile(archive) as z:
        z.extractall(extracted)
    code = textwrap.dedent("""
        from pathlib import Path

        from src.config import ROOT
        from src.models import message, routing, statics, twin

        assert ROOT == Path.cwd()
        for arm, reconstruction in (("baseline", 1), ("C", 3), ("D", 3), ("E_degree:0", 3)):
            data = routing.routed_inputs(arm, reconstruction=reconstruction)
            assert data["reconstruction"] == reconstruction and data["codes"] and len(data["weeks"])
            print(f"     {arm} R{reconstruction}: {len(data['codes'])} wells x {len(data['weeks'])} weeks")
        facts = statics.static_table("B")
        assert not facts.empty
        print(f"     rung 3: {facts.shape[0]} wells x {facts.shape[1]} facts")
        links, record = message.regime_links("E_degree:0")
        assert record["threshold"]["regime"] == "R1" and record["edges"] == len(links) > 0
        print(f"     regime R1: {len(links)} control well links")
        base = twin.load_base()
        assert len(base["P"]) == len(base["codes"]) * len(base["weeks"]) > 0
        print(f"     twin base: {len(base['codes'])} wells x {len(base['weeks'])} weeks")
    """)
    env = dict(os.environ, PYTHONPATH=str(extracted), PYTHONNOUSERSITE="1", PFE_DATASET="v4")
    env.pop("PFE_RESULTS", None)
    subprocess.run([sys.executable, "-c", code], cwd=extracted, env=env, check=True)
    print("  6. bundle: routed inputs, facts, regime links and twin base loaded from the archive")


def test_v5_bundle(root):
    """Build only inputs from an unpacked v5 archive, without training permission."""
    started = time.perf_counter()
    archive = local.bundle(root / "stage", slim=True, dataset="v5") / "cpu_bundle.zip"
    extracted = root / "extracted"
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        assert any(name.startswith("data/processed/dataset_v5/") for name in names)
        folders = [local.ROOT / "data/processed/dataset_v5"]
        folders += [local.ROOT / f"data/processed/kg/export_v5_{policy}" for policy in local.EXPORT_POLICIES]
        expected = {path.relative_to(local.ROOT).as_posix() for folder in folders
                    for path in folder.rglob("*") if path.is_file()}
        expected.update({"data/raw/safran/grid_cells_66.parquet",
                         "data/interim/pumping_weekly_cropcal_v5.parquet"})
        assert expected <= set(names)
        for policy in local.EXPORT_POLICIES:
            base = f"data/processed/kg/export_v5_{policy}"
            for relative in ("manifest.json", "nodes.parquet", "edges_C.parquet", "edges_D.parquet",
                             "controls/manifest.json"):
                assert f"{base}/{relative}" in names
        assert "scripts/run_v5_cpu.sh" in names and "src/models/hybrid_gnn.py" in names
        assert "scripts/p4_queue.py" in names
        assert "scripts/replay_check_v5.py" in names        # the replay_check step's module (2026-12-14)
        assert not any("dataset_v4" in name or name.startswith("results/v4/") for name in names)
        assert not any("export_v4_" in name or name == "scripts/run_v4_cpu.sh" for name in names)
        settings = sorted((local.ROOT / "results/v5").glob("hgnn_*_tuning/best.json"))
        assert len(settings) == 4
        # the frozen legacy selections staged by scripts/v5_from_v4.py (the CPU baselines read lgbm_noclim_tuned)
        settings += [path for name in ("lgbm_noclim_tuned", "lstm_tuning", "ealstm_tuning", "stgnn_tuning",
                                       "taccari_tuning")
                     if (path := local.ROOT / "results/v5" / name / "best.json").is_file()]
        for path in settings:
            relative = path.relative_to(local.ROOT).as_posix()
            assert relative in names and z.read(relative) == path.read_bytes()
        # the remote RQ2 choice (step p5_M4_select) reads the contrast configuration
        assert "configs/phase5_contrasts.json" in names
        # the Pastas reference (step pastas_trainobs) reads the daily SAFRAN files, also in a slim v5 bundle
        daily = sorted((local.ROOT / "data/raw/safran").glob("sim2_66_[0-9]*.parquet"))
        assert daily and all(path.relative_to(local.ROOT).as_posix() in names for path in daily)
        z.extractall(extracted)
    env = dict(os.environ, PY=sys.executable, STEPS="prepare_check", PFE_DATASET="v5",
               PYTHONPATH=str(extracted), PYTHONNOUSERSITE="1")
    for key in ("PFE_RESULTS", "PFE_ALLOW_TRAIN", "STATUS_FILE"):
        env.pop(key, None)
    result = subprocess.run(["bash", "scripts/run_v5_cpu.sh"], cwd=extracted, env=env,
                            capture_output=True, text=True)
    print(result.stdout + result.stderr, end="", flush=True)
    assert result.returncode == 0
    assert all(f"HybridGNN arm {arm}" in result.stdout and f"arm {arm}: pumping_record_start=" in result.stdout
               for arm in ("C", "D"))
    assert not list((extracted / "results/v5").rglob("seed_*"))
    print(f"  7. v5 bundle: {len(names)} entries, {archive.stat().st_size} bytes; "
          f"prepare_check passed in {time.perf_counter() - started:.2f}s (including bundle).")


def test_v5c_bundle(root):
    """The corrected dataset travels under v5's paths: every file under such a path must be the corrected one."""
    archive = local.bundle(root / "stage", slim=True, dataset="v5c") / "cpu_bundle.zip"
    with zipfile.ZipFile(archive) as z:
        packed = {"data/processed/dataset_v5/pumping_weekly.parquet": local.ROOT / "data/processed/dataset_v5c/pumping_weekly.parquet",
                  "data/processed/dataset_v5/heads_weekly.parquet": local.ROOT / "data/processed/dataset_v5c/heads_weekly.parquet",
                  "data/interim/pumping_weekly_cropcal_v5.parquet": local.ROOT / "data/interim/pumping_weekly_cropcal_v5c.parquet"}
        for name, source in packed.items():
            assert z.read(name) == source.read_bytes(), name
        assert not any("v5c" in name and name.startswith("data/") for name in z.namelist())
    print("  7b. v5c bundle: volumes, levels and crop-calendar pumping are the corrected ones")


def test_dataset_paths(root):
    """Use fresh interpreters so the environment is read before runner paths are set."""
    root.mkdir(parents=True)
    code = textwrap.dedent("""
        import json
        from pathlib import Path
        from unittest.mock import patch
        from scripts import kaggle_cpu_run as runner
        with patch.object(runner.subprocess, "Popen") as spawn:
            spawn.return_value.stdout.__enter__.return_value = []
            spawn.return_value.wait.return_value = 0
            runner.WORK.mkdir(parents=True, exist_ok=True)
            assert runner.run("prepare_check", runner.shell_env(Path("failed.txt"))) == (0, False)
            command = spawn.call_args.args[0]
        print(json.dumps(dict(dataset=runner.DATASET, results=str(runner.RESULTS), out=str(runner.OUT),
                              dispatcher=runner.DISPATCHER, command=command,
                              shell_dataset=runner.shell_env(Path("failed.txt"))["PFE_DATASET"])))
    """)
    for dataset in (None, "v5"):
        selected = dataset or "v4"
        env = dict(os.environ, PFE_CODE=str(root / "code"), KAGGLE_WORK=str(root / selected),
                   BUDGET_H="1")
        env.pop("PFE_DATASET", None)
        if dataset:
            env["PFE_DATASET"] = dataset
        result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                                text=True, check=True)
        paths = json.loads(result.stdout)
        assert paths == dict(dataset=selected, results=str(root / "code/results" / selected),
                             out=str(root / selected / "results_cpu" / selected),
                             dispatcher=f"scripts/run_{selected}_cpu.sh",
                             command=["bash", f"scripts/run_{selected}_cpu.sh"], shell_dataset=selected)
    with (patch.object(remote, "DATASET", "v5"), patch.object(remote, "DISPATCHER", "scripts/run_v5_cpu.sh"),
          patch.multiple(remote, INPUT=root / "inputs", STATE=root / "state", WORK=root / "work",
                         CODE=root / "unpacked", RESULTS=root / "restored"), patch.object(remote, "log")):
        tree = remote.INPUT / "bundle"
        dispatcher = tree / remote.DISPATCHER
        dispatcher.parent.mkdir(parents=True)
        dispatcher.write_text("# v5 dispatcher fixture\n")
        remote.unpack()
        assert (remote.CODE / remote.DISPATCHER).read_text() == dispatcher.read_text()
        for base, value in ((remote.STATE, "state"), (tree, "input"), (remote.WORK, "work")):
            path = base / "results_cpu/v5/run/seed_0.json"
            path.parent.mkdir(parents=True)
            path.write_text(value)
        remote.restore()
        assert (remote.RESULTS / "run/seed_0.json").read_text() == "work"
    print("  8. Default paths stay v4; v5 selects its dispatcher, results, state and extracted input.")


def test_v5_dispatcher(root):
    """Check failure bookkeeping using prepare_check only; never execute the smoke branch."""
    script = root / "scripts/run_v5_cpu.sh"
    script.parent.mkdir(parents=True)
    shutil.copy2(local.ROOT / "scripts/run_v5_cpu.sh", script)
    status = root / "failed.txt"
    cases = [("/bin/true", "prepare_check", []),
             ("/bin/false", "prepare_check", ["prepare_check"]),
             ("/bin/true", "unknown prepare_check", ["unknown"])]
    for python, steps, failed in cases:
        result = subprocess.run(["bash", str(script)], cwd=root, capture_output=True, text=True,
                                env=dict(os.environ, PY=python, STEPS=steps, STATUS_FILE=str(status)))
        assert result.returncode == int(bool(failed)), result.stdout + result.stderr
        assert status.read_text().splitlines() == failed
        assert "== prepare_check:" in result.stdout
    # the LSTM steps use the frozen settings: the dispatcher never starts a search
    result = subprocess.run(["bash", str(script)], cwd=root, capture_output=True, text=True,
                            env=dict(os.environ, PY="/bin/echo", STEPS="lstm_final lstm_lwo", STATUS_FILE=str(status)))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "-m src.models.tune --model lstm --final-only" in result.stdout
    assert "-m src.models.regimes --model lstm --only lwo" in result.stdout
    print(" 10. v5 prepare-only dispatcher records failures, times steps and continues after an unknown step.")


def test_v5_pull(root):
    fixture, stage, results = (root / name for name in ("fixture", "stage", "results"))
    checkpoint = fixture / "results_cpu/v5/_smoke/hgnn_C/seed_0.pt"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_bytes(b"smoke checkpoint")
    prediction = fixture / "results_cpu/v5/finished/predictions.parquet"
    prediction.parent.mkdir(parents=True)
    prediction.touch()
    best = fixture / "results_cpu/v5/hgnn_D_tuning/best.json"
    best.parent.mkdir(parents=True)
    best.write_text('{"arm": "D"}')
    r4 = {
        "p5_K_C_r1/predictions.parquet": b"predictions",
        "p5_M2_D_r1_lwo/fold_0/seed_0.pt": b"LWO checkpoint",
        "p5_L1_r1/seed_0.json": b"partial seed",
        "_p4_logs/p5_L1_r1.log": b"queue log",
    }
    for relative, content in r4.items():
        path = fixture / "results_cpu/v5" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    v4 = fixture / "results_cpu/v4/frozen/seed_0.json"
    v4.parent.mkdir(parents=True)
    v4.write_text("v4 must stay out")
    (fixture / "results_cpu/v5/unfinished_tuning").mkdir()    # no best.json, no study.db: left out
    (fixture / "run_kaggle_cpu.log").write_text("v5 log\n")
    with patch.object(local.subprocess, "run") as evaluate:
        local.pull(stage=stage, results=results, dataset="v5",
                   download=lambda dst: shutil.copytree(fixture, dst, dirs_exist_ok=True))
        evaluate.assert_called_once()
        assert evaluate.call_args.kwargs["env"]["PFE_DATASET"] == "v5"
        assert evaluate.call_args.args[0][3:] == ["finished", "p5_K_C_r1"]
    assert (results / "_smoke/hgnn_C/seed_0.pt").read_bytes() == b"smoke checkpoint"
    # Tuning studies are copied (the twin and the arms read best.json) but never scored.
    assert (results / "hgnn_D_tuning/best.json").read_text() == '{"arm": "D"}'
    assert not (results / "unfinished_tuning").exists()
    assert not (results / "frozen").exists()
    for relative, content in r4.items():
        assert (results / relative).read_bytes() == content
    archive = root / "state.zip"
    assert local.bundle_state(stage, archive, dataset="v5")
    with zipfile.ZipFile(archive) as z:
        assert "results_cpu/v5/_smoke/hgnn_C/seed_0.pt" in z.namelist()
        assert not any("/v4/" in name for name in z.namelist())
    print("  9. v5 pull and resume keep R4 runs, unfinished LWO folds, queue logs, smoke and tuning.")


def test_v5_resources(root):
    """Stage the real kernel with fake Kaggle calls, then run it with a fake dispatcher."""
    extra = {"P5_CONFIRMED": "1", "P5_QUEUE_STEPS": "p5_K_ref p5_M3 p5_M5 p5_M6 p5_L",
             "P5_PARALLEL": "4"}
    args = [arg for key, value in extra.items() for arg in ("--env", f"{key}={value}")]
    with (patch.object(local, "STAGE", root), patch.object(local, "user", return_value="fixture"),
          patch.object(local, "kg", return_value="ready") as kg,
          patch.object(local, "bundle", return_value=root / "bundle") as bundle,
          patch.object(local, "upload") as upload, patch.object(local, "push_kernel") as kernel,
          redirect_stdout(io.StringIO())):
        assert local.resources() == (root, local.BUNDLE, local.WHEELS, local.KERNEL)
        local.main(["push", "--dataset", "v5", "--steps", "p5_queue", *args])
        kg.assert_called_once_with("datasets", "status", "fixture/pfe-wheels-cp313-v5", check=False)
        bundle.assert_called_once_with(stage=root / "v5", export_override={}, dataset="v5")
        upload.assert_called_once_with(root / "bundle", "pfe-v5-cpu-bundle")
        kernel.assert_called_once_with(dataset="v5")
        source = root / "v5/kernel/kaggle_cpu_run.py"
        metadata = json.loads(source.with_name("kernel-metadata.json").read_text())
        assert metadata["id"] == "fixture/pfe-v5-cpu"
        assert metadata["dataset_sources"] == ["fixture/pfe-v5-cpu-bundle", "fixture/pfe-wheels-cp313-v5"]
        assert metadata["enable_internet"] is False and metadata["enable_gpu"] is False
        assert not (root / "kernel").exists()

    # Exercise main through the staged source. Every external action is replaced before it runs.
    fake = textwrap.dedent("""
        import json
        import runpy
        import sys
        from pathlib import Path
        from unittest.mock import patch

        ns = runpy.run_path(sys.argv[1])
        expected = json.loads(sys.argv[2])
        replacements = dict(unpack=lambda: None, restore=lambda: None, install=lambda: None,
                            save=lambda: None)
        with (patch.dict(ns['main'].__globals__, replacements),
              patch.object(ns['subprocess'], 'Popen') as spawn):
            spawn.return_value.stdout.__enter__.return_value = []
            spawn.return_value.wait.return_value = 0
            ns['main']()
        assert spawn.call_args.args[0] == ['bash', 'scripts/run_v5_cpu.sh']
        env = spawn.call_args.kwargs['env']
        assert env['STEPS'] == 'p5_queue' and env['PFE_DATASET'] == 'v5'
        assert {key: env[key] for key in expected} == expected
        assert ns['RESULTS'].parts[-2:] == ('results', 'v5')
        assert ns['OUT'].parts[-2:] == ('results_cpu', 'v5')
        status = json.loads((ns['WORK'] / 'run_status.json').read_text())
        assert status['exit'] == 0 and status['env'] == json.loads(sys.argv[2])
    """)
    env = dict(os.environ, KAGGLE_WORK=str(root / "work"), PFE_CODE=str(root / "code"))
    for key in ("PFE_DATASET", "STEPS", "PIP_ONLINE"):
        env.pop(key, None)
    subprocess.run([sys.executable, "-c", fake, str(source), json.dumps(extra)], env=env, check=True)
    # All other CLI actions must use the selected resources too.
    with (patch.object(local, "STAGE", root), patch.object(local, "user", return_value="fixture"),
          patch.object(local, "kg", return_value="complete") as kg, redirect_stdout(io.StringIO())):
        local.main(["status", "--dataset", "v5"])
        local.main(["log", "--dataset", "v5"])
        with patch.object(local, "kernel_output_pages", return_value=iter(())) as pages:
            local.download_output(root / "download", dataset="v5")
        pages.assert_called_once_with("fixture", "pfe-v5-cpu")
        assert all("fixture/pfe-v5-cpu" in call.args for call in kg.call_args_list)
        with patch.object(local.time, "sleep"):
            local.main(["kernel", "--dataset", "v5"])
        assert kg.call_args_list[-2].args == ("kernels", "push", "-p", str(root / "v5/kernel"))
    with patch.object(local, "pull") as pull, patch.object(local, "wheels") as wheels:
        local.main(["pull", "--dataset", "v5"])
        local.main(["wheels", "--dataset", "v5"])
        pull.assert_called_once_with(dataset="v5")
        wheels.assert_called_once_with(dataset="v5")
    print(" 11. v5 CLI uses separate slugs/staging; staged main forwards P5 env and selects run_v5_cpu.sh.")


def test_v5_wheels(root):
    """Record the download command and supply fixture wheels without a network request."""
    pins = dict(re.findall(r"^([A-Za-z0-9_.-]+)==([^\s#]+)",
                           (local.ROOT / "requirements.txt").read_text(), flags=re.M))
    assert len(local.PINNED_V5) == len(set(local.PINNED_V5))
    assert set(local.PINNED) < set(local.PINNED_V5)
    required = {"torch_geometric": "2.8.1", "optuna": "5.0.0", "torch": "2.14.1+cpu"}
    assert {name: pins[name] for name in required if name in local.PINNED_V5} == required

    def fake_download(command, **kwargs):
        assert command[:3] == ["uvx", "pip", "download"]
        assert command[command.index("--python-version") + 1] == "3.13"
        assert command[command.index("--abi") + 1] == "cp313"
        assert "--no-deps" in command and "--only-binary=:all:" in command
        assert all(platform in command for platform in local.PLATFORMS)
        folder = Path(command[command.index("-d") + 1])
        assert folder == root / "v5/wheels"
        assert "https://download.pytorch.org/whl/cpu" in command
        for name in local.PINNED_V5:
            assert f"{name}=={pins[name]}" in command
            normal = name.replace("-", "_").replace(".", "_")
            tag = "cp313-cp313-manylinux_2_28_x86_64" if name == "torch" else "py3-none-any"
            (folder / f"{normal}-{pins[name]}-{tag}.whl").touch()

    with (patch.object(local, "STAGE", root), patch.object(local.subprocess, "run", side_effect=fake_download) as run,
          redirect_stdout(io.StringIO())):
        folder = local.download_wheels(dataset="v5")
        local.download_wheels(dataset="v5")
        assert run.call_count == 1       # A matching cache needs no download.
        path = next(folder.glob("optuna-*.whl"))
        path.rename(path.with_name(path.name.replace("5.0.0", "0.0.0")))
        local.download_wheels(dataset="v5")
        assert run.call_count == 2       # A stale pin with the same file count must be replaced.
        with patch.object(local, "upload") as upload:
            local.main(["wheels", "--dataset", "v5"])
            upload.assert_called_once_with(folder, "pfe-wheels-cp313-v5")
    print(f" 12. v5 pins {len(local.PINNED_V5)} offline wheels; cp313 command, pure Python wheels and stale cache checked.")


def test_v5_offline_install(root):
    """The v5 kernel must use offline wheels and reject a mismatched CPU torch before dispatch."""
    inputs = root / "inputs"
    inputs.mkdir(parents=True)
    (inputs / "fixture.whl").touch()
    versions = "numpy==2.2.6\ntorch==2.14.1+cpu\ntorch_geometric==2.8.1\noptuna==5.0.0\n"
    with (patch.dict(os.environ, PIP_ONLINE="0"),
          patch.multiple(remote, INPUT=inputs, CODE=local.ROOT, PINS=root / "pins",
                         DATASET="v5", CHECKED=["numpy"]), patch.object(remote, "log")):
        for version, good in (("2.14.1+cpu", True), ("0.0.0", False)):
            output = [subprocess.CompletedProcess([], 0, "", ""),
                      subprocess.CompletedProcess([], 0, versions.replace("2.14.1+cpu", version), "")]
            with patch.object(remote.subprocess, "run", side_effect=output) as run:
                try:
                    remote.install()
                except SystemExit as error:
                    assert not good and "torch 0.0.0 (pin 2.14.1+cpu)" in str(error)
                else:
                    assert good
                install, check = run.call_args_list
                assert "--no-index" in install.args[0] and "--no-deps" in install.args[0]
                for module in ("src.models.hybrid_gnn", "src.models.response", "src.models.twin_v2",
                               "src.models.tune_hgnn", "scripts.p4_queue", "src.analysis.rq2_soft_select"):
                    assert module in check.args[0][2]
                assert check.kwargs["env"]["PFE_DATASET"] == "v5"
    print(" 13. v5 preflight imports the CPU modules offline and rejects a mismatched torch pin.")


def test_wheel_name_restore(root):
    """Kaggle drops "+" from uploaded file names; the kernel links the wheel back under its real name."""
    inputs, links = root / "inputs", root / "links"
    inputs.mkdir(parents=True)
    names = ["torch-2.14.1cpu-cp313-cp313-manylinux_2_28_x86_64.whl", "torch_geometric-2.8.1-py3-none-any.whl",
             "numpy-2.2.6-cp313-cp313-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
             "torch-2.14.1+cpu-cp313-cp313-manylinux_2_28_x86_64.whl"]
    for name in names:
        (inputs / name).write_bytes(name.encode())
    out = remote.restore_local_versions([inputs / n for n in names], links)
    assert [p.name for p in out] == ["torch-2.14.1+cpu-cp313-cp313-manylinux_2_28_x86_64.whl", names[1], names[2],
                                     names[3]]
    assert out[0].is_symlink() and out[0].read_bytes() == names[0].encode()
    assert out[1] == inputs / names[1] and out[3] == inputs / names[3]     # untouched when nothing was lost
    again = remote.restore_local_versions([inputs / names[0]], links)       # idempotent
    assert again[0] == out[0] and again[0].read_bytes() == names[0].encode()
    print(" 14. A wheel whose \"+\" Kaggle dropped (torch-2.14.1cpu) is linked back as torch-2.14.1+cpu for pip.")


def test_fetch_pages(root):
    """The parallel output download writes every page's files, retries a failed request, refuses a name that
    leaves the destination, and checks pages in order (2026-12-14: the CLI's one-by-one download)."""
    blobs = {f"u{i}": f"content {i}".encode() for i in range(7)}
    failures = {"u3": 1}

    def get(url):
        if failures.get(url):
            failures[url] -= 1
            raise OSError("transient")
        return blobs[url]

    pages = [[("results_cpu/v5/p5_K_C_r1/seed_0.json", "u0"), ("results_cpu/v5/p5_K_C_r1/seed_0.pt", "u1")],
             [("results_cpu/v5/_p4_logs/p5_K_C_r1.log", "u2"), ("run_kaggle_cpu.log", "u3")],
             [("results_cpu/v5/p5_M3_E_degree_0_r1/seed_4.parquet", "u4")]]
    with redirect_stdout(io.StringIO()), patch.object(local.time, "sleep"):
        files, size = local.fetch_pages(root, iter(pages), get, workers=3)
    assert files == 5 and size == sum(len(blobs[f"u{i}"]) for i in range(5))
    for page in pages:
        for name, url in page:
            assert (root / name).read_bytes() == blobs[url], name
    assert failures["u3"] == 0                                   # failed once, then fetched
    try:
        with redirect_stdout(io.StringIO()):
            local.fetch_pages(root, iter([[("../outside.txt", "u5")]]), get)
    except ValueError as error:
        assert "outside" in str(error)
    else:
        raise AssertionError("a name outside the destination was accepted")
    assert not (root.parent / "outside.txt").exists()
    print("  10. output download: pages fetched in parallel, a failed request retried, names kept inside")


def dispatcher_and_status(root):
    test_dispatcher(root)
    test_status(root)            # reads the dispatcher's folder


# Every case has its own folder, so the file runs them as separate processes, WORKERS at a time (longest first).
CASES = {"v5_bundle": test_v5_bundle, "v5c_bundle": test_v5c_bundle, "bundle": test_bundle, "v5_offline_install": test_v5_offline_install,
         "dataset_paths": test_dataset_paths, "v5_resources": test_v5_resources, "v5_wheels": test_v5_wheels,
         "dispatcher": dispatcher_and_status, "kernel_env": test_kernel_env,
         "invalid_kernel_env": lambda root: test_invalid_kernel_env(), "pull_merge": test_pull_merge,
         "pull_status": test_pull_status, "v5_dispatcher": test_v5_dispatcher, "v5_pull": test_v5_pull,
         "wheel_name_restore": test_wheel_name_restore, "fetch_pages": test_fetch_pages}
WORKERS = 3


def run_case(name):
    started = time.time()
    r = subprocess.run([sys.executable, "-m", "tests.test_kaggle_runner", name], cwd=local.ROOT,
                       capture_output=True, text=True)
    print(f"-- {name}: exit {r.returncode}, {time.time() - started:.0f} s\n{r.stdout}{r.stderr}", flush=True)
    return r.returncode


if __name__ == "__main__":
    names = sys.argv[1:]
    if names:
        for name in names:
            with TemporaryDirectory() as folder:
                case = Path(folder) / name
                if name == "dispatcher":
                    case.mkdir()
                CASES[name](case)
    else:
        with ThreadPoolExecutor(WORKERS) as pool:
            failed = [name for name, code in zip(CASES, pool.map(run_case, CASES)) if code]
        if failed:
            sys.exit(f"test_kaggle_runner: failed: {', '.join(failed)}")
        print(f"test_kaggle_runner: all checks passed ({len(CASES)} cases)")
