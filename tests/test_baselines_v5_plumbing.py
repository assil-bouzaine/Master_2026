"""Check frozen baseline staging and remote dispatch for v5 plan R4.1.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_baselines_v5_plumbing

All outputs live in temporary trees. Fits, Optuna and scoring are stubbed; shell
commands use a fake interpreter. The Pastas fixture makes test-period selection
choose the wrong start, so only the frozen training-heads rule can pass.
"""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import pandas as pd

from scripts import v5_from_v4 as copier
from src.analysis import pastas_stability as pastas
from src.models import tune

ROOT = Path(__file__).resolve().parents[1]
BASELINE_STEPS = ("naive", "lgbm_final", "lgbm_regimes", "pastas_trainobs", "pastas_reference")


def snapshot(root):
    """Include mtimes to prove a repeated copy never rewrites a file."""
    return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in root.rglob("*") if p.is_file()}


def write_sources(results):
    sources = {}
    for index, name in enumerate(copier.SELECTIONS):
        best = {"params": {"hidden": index + 1}, "trial": index,
                "copied_from": f"results/v3/{name}/best.json", "copied_on": "2026-10-23",
                "reason": "dataset v4 re-run with the v3 selection (analysis plan v2, section 5)"}
        folder = results / "v4" / name
        folder.mkdir(parents=True)
        (folder / "best.json").write_text(json.dumps(best), encoding="utf-8")
        (folder / "predictions.parquet").write_bytes(b"must not be copied")
        (folder / "checkpoint.pt").write_bytes(b"must not be copied")
        sources[name] = best
    return sources


def copy_cli(results, *arguments):
    return subprocess.run([sys.executable, "-m", "scripts.v5_from_v4", "--results-root", str(results),
                           *arguments], cwd=ROOT, capture_output=True, text=True, timeout=15)


def test_copier():
    assert copier.SELECTIONS == ("lgbm_noclim_tuned", "lstm_tuning", "ealstm_tuning",
                                 "stgnn_tuning", "taccari_tuning")
    with TemporaryDirectory() as directory:
        results = Path(directory)
        sources = write_sources(results)
        before = snapshot(results)
        checked = copy_cli(results, "--check")
        assert checked.returncode == 0 and checked.stdout.count("would copy") == 5, checked
        assert snapshot(results) == before and not (results / "v5").exists()
        copied = copy_cli(results)
        assert copied.returncode == 0, copied.stderr
        assert len(snapshot(results / "v5")) == 5
        for name, original in sources.items():
            path = results / "v5" / name / "best.json"
            best = json.loads(path.read_text())
            assert best["copied_from"] == f"results/v4/{name}/best.json"
            assert best["source_provenance"] == {key: original[key]
                                                  for key in ("copied_from", "copied_on", "reason")}
            assert {key: best[key] for key in original if key != "copied_from"} == {
                key: value for key, value in original.items() if key != "copied_from"}
        staged = snapshot(results)
        for flags in ((), ("--check",)):
            repeated = copy_cli(results, *flags)
            assert repeated.returncode == 0 and repeated.stdout.count("identical") == 5
            assert snapshot(results) == staged

    # A conflict in the last folder must be detected before copying earlier folders.
    with TemporaryDirectory() as directory:
        results = Path(directory)
        write_sources(results)
        conflict = results / "v5" / copier.SELECTIONS[-1] / "best.json"
        conflict.parent.mkdir(parents=True)
        conflict.write_text('{"params": {"hidden": 999}}', encoding="utf-8")
        before = snapshot(results)
        for flags in ((), ("--check",)):
            refused = copy_cli(results, *flags)
            assert refused.returncode == 1 and "refusing to overwrite" in refused.stderr
            assert str(conflict) in refused.stderr and snapshot(results) == before

    with TemporaryDirectory() as directory:
        results = Path(directory)
        write_sources(results)
        (results / "v4" / copier.SELECTIONS[-1] / "best.json").unlink()
        before = snapshot(results)
        missing = copy_cli(results)
        assert missing.returncode == 1 and "missing frozen selection" in missing.stderr
        assert snapshot(results) == before and not (results / "v5").exists()


def test_final_only():
    """Missing means stop before any study or input creation; existing v4 commands stay identical."""
    with TemporaryDirectory() as directory:
        results = Path(directory) / "v5"
        for model in tune.MODULE:
            stderr = io.StringIO()
            with (patch.object(tune, "RESULTS", results),
                  patch.object(sys, "argv", ["tune", "--model", model, "--final-only"]),
                  patch.object(tune.optuna, "create_study") as study,
                  patch.object(tune, "build_panel") as panel,
                  patch.object(tune, "score_factory") as fit,
                  patch.object(tune, "reselect") as reselect,
                  patch.object(tune.subprocess, "run") as run,
                  redirect_stderr(stderr)):
                try:
                    tune.main()
                except SystemExit as error:
                    assert error.code == 2
                else:
                    raise AssertionError("missing --final-only selection was accepted")
            assert "--final-only requires the frozen selection" in stderr.getvalue()
            assert str(results / f"{model}_tuning" / "best.json") in stderr.getvalue()
            assert "No tuning or re-selection was run" in stderr.getvalue()
            for mocked in (study, panel, fit, reselect, run):
                mocked.assert_not_called()
        assert not results.exists()

        results = Path(directory) / "v4"
        params = {"lookback": 104, "hidden": 128, "dropout": 0.25, "lr": 0.001}
        for model, module in tune.MODULE.items():
            out = results / f"{model}_tuning"
            out.mkdir(parents=True)
            best = out / "best.json"
            best.write_text(json.dumps({"params": params}), encoding="utf-8")
            before = snapshot(results)
            with (patch.object(tune, "RESULTS", results),
                  patch.object(sys, "argv", ["tune", "--model", model, "--final-only"]),
                  patch.object(tune.optuna, "create_study") as study,
                  patch.object(tune, "build_panel") as panel,
                  patch.object(tune, "score_factory") as fit,
                  patch.object(tune, "reselect") as reselect,
                  patch.object(tune.subprocess, "run") as run):
                tune.main()
            command = [sys.executable, "-m", module, "--run", f"{model}_tuned",
                       "--lookback", "104", "--hidden", "128", "--dropout", "0.25", "--lr", "0.001"]
            if model in ("lstm", "ealstm"):
                command += ["--arch", model]
            run.assert_called_once_with(command, check=True)
            study.assert_called_once()
            for mocked in (panel, fit, reselect):
                mocked.assert_not_called()
            assert snapshot(results) == before


def test_cpu_steps():
    subprocess.run(["bash", "-n", "scripts/run_v5_cpu.sh"], cwd=ROOT, check=True)
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "scripts").mkdir()
        for version in ("v4", "v5"):
            shutil.copy2(ROOT / "scripts" / f"run_{version}_cpu.sh", root / "scripts")
        events = root / "events.jsonl"
        fake = root / "fake_python"
        fake.write_text(f"#!{sys.executable}\n" + '''import json, os, sys
from pathlib import Path
with Path(os.environ["FAKE_EVENTS"]).open("a") as stream:
    stream.write(json.dumps({"argv": sys.argv[1:], "dataset": os.environ["PFE_DATASET"]}) + "\\n")
''', encoding="utf-8")
        fake.chmod(0o755)
        env = os.environ | {"PY": str(fake), "FAKE_EVENTS": str(events)}
        for key in ("P5_DRYRUN", "STATUS_FILE", "JOBS"):
            env.pop(key, None)

        def dispatch(version, steps, **overrides):
            return subprocess.run(["bash", f"scripts/run_{version}_cpu.sh"], cwd=root,
                                  env=env | {"STEPS": steps, "PFE_DATASET": "wrong"} | overrides,
                                  capture_output=True, text=True, timeout=15)

        for jobs in (None, "7"):
            options = {} if jobs is None else {"JOBS": jobs}
            old = dispatch("v4", " ".join(BASELINE_STEPS[:-1]), **options)
            assert old.returncode == 0, old.stdout + old.stderr
            old_calls = [json.loads(line) for line in events.read_text().splitlines()]
            events.unlink()
            new = dispatch("v5", " ".join(BASELINE_STEPS), **options)
            assert new.returncode == 0, new.stdout + new.stderr
            new_calls = [json.loads(line) for line in events.read_text().splitlines()]
            assert new_calls[:-1] == [dict(call, dataset="v5") for call in old_calls]
            assert all(call["dataset"] == "v4" for call in old_calls)
            assert new_calls[-1] == {"argv": ["-m", "src.analysis.pastas_stability", "--reference-only"],
                                     "dataset": "v5"}
            assert new_calls[0]["argv"] == ["-m", "src.models.naive"]
            assert new_calls[1]["argv"] == ["-m", "src.models.lgbm", "--no-clim", "--final-only"]
            assert new_calls[2]["argv"] == ["-m", "src.models.lgbm", "--no-clim", "--regimes",
                                             "lwo", "f25", "f50"]
            assert new_calls[3]["argv"] == ["-m", "src.models.pastas_baseline", "--variant",
                                             "pastas_seasonal_canal", "--starts", *map(str, range(10)),
                                             "--train-obs", "--workers", jobs or "2"]
            events.unlink()
        for step in BASELINE_STEPS:
            refused = dispatch("v5", step, P5_DRYRUN="1", P5_CONFIRMED="1")
            assert refused.returncode == 1 and "accepts only R4 blocks" in refused.stderr
            assert not events.exists(), step


def pastas_fixture(root):
    dataset, results = root / "dataset", root / "results"
    dataset.mkdir()
    results.mkdir()
    weeks = pd.to_datetime(["2004-12-26", "2018-12-30", "2019-12-29", "2023-01-01"])
    heads = pd.DataFrame({"code_bss": ["W"] * 4 + ["V"] * 4, "week": list(weeks) * 2,
                          "head": 10.0})
    print("  fixture heads:", list(heads.columns), heads.head(1).to_dict("records"))
    heads.to_parquet(dataset / "heads_weekly.parquet", index=False)
    (dataset / "splits.json").write_text(json.dumps({"model_start": "2005-01-01",
                                                    "train": ["2005-01-01", "2019-12-31"]}))
    prefix = f"{pastas.BASE}_trainobs"
    for start in (1, 0):
        folder = results / f"{prefix}_start{start}"
        folder.mkdir()
        # W: start 1 wins on training heads; start 0 wins on earlier and test heads.
        # V: both training scores tie, so start 0 must win.
        preds = heads.drop(columns="head").assign(
            pred=([100.0, 10.0, 10.0, 100.0] if start else [10.0, 11.0, 11.0, 10.0])
                 + [10.0, 10.5, 10.5, 10.0], task="simulation", horizon=0)
        params = pd.DataFrame({"code_bss": ["W", "V"], "simple_rfuncs": [False, True],
                               "error": ["", ""], "p_constant_d": [start + 10.0, start + 20.0],
                               "train_objective": [float(start), float(1 - start)]})
        if start == 0:
            print("  fixture predictions:", list(preds.columns), preds.head(1).to_dict("records"))
            print("  fixture parameters:", list(params.columns), params.head(1).to_dict("records"))
        preds.to_parquet(folder / "predictions.parquet", index=False)
        params.to_csv(folder / "params.csv", index=False)
    return dataset, results, prefix


def test_reference_only():
    with TemporaryDirectory() as directory:
        dataset, results, prefix = pastas_fixture(Path(directory))
        original = snapshot(results)
        with (patch.multiple(pastas, DS=dataset, RESULTS=results),
              patch.object(pastas, "evaluate_run") as score,
              patch.object(pastas, "core_drought", side_effect=AssertionError("historical metrics read")),
              patch.object(pastas, "well_drought", side_effect=AssertionError("start metrics read")),
              redirect_stdout(io.StringIO()) as stdout):
            pastas.main(["--reference-only"])
        name = f"{prefix}_beststart"
        score.assert_called_once_with(name)
        assert name in stdout.getvalue() and "training-period simulation RMSE" in stdout.getvalue()
        out = results / name
        chosen = pd.read_csv(out / "params.csv").set_index("code_bss")
        assert chosen["start"].to_dict() == {"W": 1, "V": 0}
        assert chosen["train_rmse"].to_dict() == {"W": 0.0, "V": 0.5}
        assert chosen["p_constant_d"].to_dict() == {"W": 11.0, "V": 20.0}
        assert set(chosen["criterion"]) == {"training-period simulation RMSE"}
        predictions = pd.read_parquet(out / "predictions.parquet")
        assert len(predictions) == 8
        for code, start in (("W", 1), ("V", 0)):
            source = pd.read_parquet(results / f"{prefix}_start{start}" / "predictions.parquet")
            pd.testing.assert_frame_equal(predictions[predictions["code_bss"] == code].reset_index(drop=True),
                                          source[source["code_bss"] == code].reset_index(drop=True))
        after = snapshot(results)
        assert all(after[key] == value for key, value in original.items())

    with TemporaryDirectory() as directory:
        stderr = io.StringIO()
        with (patch.object(pastas, "RESULTS", Path(directory)),
              patch.object(pastas, "evaluate_run") as score, redirect_stderr(stderr)):
            try:
                pastas.main(["--reference-only"])
            except SystemExit as error:
                assert error.code == 2
            else:
                raise AssertionError("missing training-heads starts were accepted")
        assert "run pastas_trainobs on remote compute first" in stderr.getvalue()
        score.assert_not_called()
        assert not list(Path(directory).iterdir())


def test_historical_report():
    """The default still reports both constructions, including the full-series comparison."""
    def starts(prefix):
        return [Path(f"{prefix}_start0"), Path(f"{prefix}_start1")]

    def assemble(prefix, runs):
        return (f"{prefix}_beststart", pd.Series({0: 2, 1: 1}), (2, 3),
                pd.DataFrame({"simple": [0, 1], "failed": [0, 0]}))

    with (patch.object(pastas, "start_runs", side_effect=starts) as found,
          patch.object(pastas, "core_drought", return_value=0.25) as metric,
          patch.object(pastas, "well_drought", return_value=pd.Series({"W": 0.25})),
          patch.object(pastas, "best_start", side_effect=assemble) as best,
          redirect_stdout(io.StringIO()) as stdout):
        pastas.main([])
    assert [call.args[0] for call in found.call_args_list] == [pastas.BASE, f"{pastas.BASE}_trainobs"]
    assert best.call_count == 2 and metric.call_args_list[0].args == (pastas.BASE,)
    text = stdout.getvalue()
    for expected in (f"run of record {pastas.BASE}", "drought median NSE per start", "starts picked",
                     "same start as the solver's objective", "simplified-response fallbacks / failed wells",
                     "start 0 vs the run of record"):
        assert expected in text, expected


def gpu_steps(dataset, override=None):
    env = os.environ | {"PFE_DATASET": dataset}
    env.pop("STEPS", None)
    if override is not None:
        env["STEPS"] = override
    result = subprocess.run([sys.executable, "-c",
                             "from scripts.colab_run import STEPS; print(STEPS)"], cwd=ROOT,
                            env=env, capture_output=True, text=True, check=True, timeout=15)
    return result.stdout.strip()


def test_gpu_defaults():
    expected = ("final:lstm regimes:lstm final:stgnn regimes:stgnn final:taccari regimes:taccari "
                "chronos2 chronos2_xl chronos2_ft")
    assert gpu_steps("v5") == expected
    assert not any(step.startswith("tune:") for step in gpu_steps("v5").split())
    assert gpu_steps("v4") == ("final:lstm final:stgnn final:taccari final:ealstm regimes:lstm regimes:stgnn "
                                "regimes:taccari regimes:ealstm chronos2 chronos2_xl chronos2_ft")
    assert gpu_steps("v3") == "taccari tune:taccari regimes:taccari"
    assert gpu_steps("v5", "extract") == "extract"


if __name__ == "__main__":
    for test in (test_copier, test_final_only, test_cpu_steps, test_reference_only,
                 test_historical_report, test_gpu_defaults):
        started = time.perf_counter()
        test()
        print(f"  {test.__name__}: passed ({time.perf_counter() - started:.2f}s)")
    print("test_baselines_v5_plumbing: all checks passed; no fitting")
