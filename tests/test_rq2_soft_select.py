"""Check v5's lean contrasts and validation-only choice (plan v3 §4, §5, §9 item 4).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_rq2_soft_select

Every run and dataset here is synthetic and temporary. Nothing is fitted.
The original v4 checks remain in tests.test_arms_report without edits.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.analysis import arms_report as A, rq2_soft_select as S
from src.models import evaluate as E
from src.models.manifest import code_version


CONFIG = json.loads(S.CONFIG.read_text(encoding="utf-8"))


@contextmanager
def fixture():
    """Use six wells and two periods with known variance and no placeholder mask."""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        dataset, results = root / "dataset", root / "results"
        dataset.mkdir()
        (results / "_cache").mkdir(parents=True)
        validation = pd.date_range("2020-01-05", periods=28, freq="W-SUN")
        drought = pd.date_range("2023-01-01", periods=28, freq="W-SUN")
        weeks = validation.append(drought)
        codes = list("ABCDEF")
        wells = pd.DataFrame({"code_bss": codes, "core": [True] * 5 + [False],
                              "group": "Pliocene multilayer", "libelle_pe": codes,
                              "x": np.linspace(2.6, 3.1, 6), "y": 42.7})
        heads = pd.MultiIndex.from_product([codes, weeks], names=["code_bss", "week"]).to_frame(index=False)
        heads = heads.assign(head=np.tile([-1.0, 1.0], len(heads) // 2), share_not_validated=0.0)
        panel = heads[["code_bss", "week"]].assign(mu=0.0, sd=1.0)
        splits = {"train": ["2000-01-01", "2019-12-31"],
                  "validation": [str(validation[0].date()), str(validation[-1].date())],
                  "test": ["2022-05-01", "2025-11-30"],
                  "r3_starts": {"f25": "2016-04-01", "f50": "2012-07-01"},
                  "leave_wells_out": {"n_folds": 2, "fold_of_well": {code: i % 2 for i, code in enumerate(codes)}}}
        wells.to_parquet(dataset / "wells.parquet", index=False)
        heads.to_parquet(dataset / "heads_weekly.parquet", index=False)
        panel.to_parquet(results / "_cache/panel.parquet", index=False)
        panel.assign(mu=10.0).to_parquet(results / "_cache/panel_f25.parquet", index=False)
        benchmark = results / "naive_climatology"
        benchmark.mkdir()
        heads[["code_bss", "week"]].assign(pred=0.0, task="simulation", horizon=0).to_parquet(
            benchmark / "predictions.parquet", index=False)
        (dataset / "splits.json").write_text(json.dumps(splits), encoding="utf-8")
        mask = heads.iloc[:0][["code_bss", "week"]]
        mask.to_parquet(dataset / "placeholder_weeks.parquet", index=False)
        with (patch.object(A, "DS", dataset), patch.object(E, "DS", dataset),
              patch.object(E, "RESULTS", results), patch.object(A, "load_mask", return_value=mask),
              patch.object(E, "load_mask", return_value=mask)):
            yield results, heads, wells, splits


def write_run(results, run, heads, offsets, test_offset=None):
    """Save the same z encoding as response and Hybrid-GNN, with deliberate test errors if requested."""
    folder = results / run
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "config.json").write_text(json.dumps({"seeds": list(range(len(offsets)))}), encoding="utf-8")
    for seed, offset in enumerate(offsets):
        z = heads[["code_bss", "week"]].assign(z=heads["head"] + offset)
        if test_offset is not None:
            z.loc[z["week"] >= "2022-05-01", "z"] = test_offset * (seed + 1)
        z.to_parquet(folder / f"seed_{seed}.parquet", index=False)
    return folder


def runs_at(results, wells, splits):
    runs = A.SavedRuns(results, planned_seeds=CONFIG["planned_seeds"])
    runs.wells, runs.splits = wells, splits
    return runs


def test_planned_seeds_and_support():
    with fixture() as (results, heads, wells, splits):
        name = "p5_M3_Edeg0_r1"
        folder = write_run(results, name, heads, [1.0] * 5)
        sample = pd.read_parquet(folder / "seed_0.parquet")
        print("  synthetic seed columns/sample:", list(sample.columns), sample.head(1).to_dict("records"))
        print("  synthetic heads columns/sample:", list(heads.columns), heads.head(1).to_dict("records"))
        # Stale aggregate files cannot make an incomplete run appear complete.
        (folder / "metrics_per_well.csv").write_text("stale\n", encoding="utf-8")
        runs = runs_at(results, wells, splits)
        metrics = runs.metrics(name, "")
        np.testing.assert_allclose(A.ladder.per_well(metrics, metric="RMSE"), 1.0)
        assert runs.aggregate_seeds[name, ""] == tuple(range(5))
        (folder / "seed_4.parquet").unlink()
        assert runs_at(results, wells, splits).metrics(name, "") is None
        write_run(results, name, heads, [1.0] * 5)
        extra = sample.copy()
        extra.to_parquet(folder / "seed_5.parquet", index=False)
        assert runs_at(results, wells, splits).metrics(name, "") is None
        (folder / "seed_5.parquet").unlink()
        # A missing well-week in one seed must also leave the mean prediction.
        sample.iloc[1:].to_parquet(folder / "seed_4.parquet", index=False)
        with patch.object(A, "score", side_effect=lambda pred: pred):
            predictions = runs_at(results, wells, splits).metrics(name, "")
        assert len(predictions) == len(heads) - 1
        assert not ((predictions["code_bss"] == sample.iloc[0]["code_bss"])
                    & (predictions["week"] == sample.iloc[0]["week"])).any()
        # p5 defaults to ten seeds outside the planned five-seed control prefix.
        write_run(results, "p5_K_D_r1", heads, [1.0] * 5)
        assert runs_at(results, wells, splits).metrics("p5_K_D_r1", "") is None
    print("  1. Five planned seeds complete a control; four or six stay pending; shared support is enforced.")


def small_config(spec, section="controls"):
    config = {"smallest_effect": 0.05, "alpha": 0.05, "regimes": [""], "reconstructions": [1],
              "planned_seeds": CONFIG["planned_seeds"], "families": {}, "controls": [], "exploratory": []}
    config[section] = [spec]
    return config


def test_subset_and_ladder():
    with fixture() as (results, heads, wells, splits):
        a, b = "p5_K_D_r1", "p5_M3_Fcomp_r1"
        write_run(results, a, heads, [1.0] * 5 + [9.0] * 5)
        write_run(results, b, heads, [2.0] * 5)
        spec = dict(name="subset", a=a, b=b, seeds=list(range(5)))
        runs = runs_at(results, wells, splits)
        runs.observed = heads.loc[heads["week"] >= "2022-05-01"].pivot(index="week", columns="code_bss", values="head")
        report = A.compute(small_config(spec), runs)
        row = report["controls"][0]["rows"][0]
        np.testing.assert_allclose(row[A.EFFECT], np.log(1.0 / 2.0))
        for arm in ("a", "b"):
            assert row[f"aggregate_seeds_{arm}"] == row[f"band_seeds_{arm}"] == tuple(range(5))
        assert row["band_a"] == row["band_b"] == (0.0, 0.0)
        # The full ten-seed metric has RMSE 5, so caching it must not alter the subset metric.
        np.testing.assert_allclose(A.ladder.per_well(runs.metrics(a, ""), metric="RMSE"), 5.0)
        np.testing.assert_allclose(A.ladder.per_well(runs.metrics(a, "", list(range(5))), metric="RMSE"), 1.0)
        # Three-seed contrasts remain scoreable, with an explicit unavailable-band explanation.
        config = small_config(spec | {"seeds": [0, 1, 2]})
        short = A.compute(config, runs)
        assert short["controls"][0]["rows"][0]["band_a"] is None
        assert "unavailable (needs at least 4 seeds)" in A.render(config, short)
        # No hypothesis test is executed by the descriptive ladder, even internally.
        config = small_config(spec, "ladder")
        with (patch.object(A.stats, "paired", side_effect=AssertionError("hypothesis test")),
              patch.object(A.stats, "sign_flip_p", side_effect=AssertionError("sign flip")),
              patch.object(A.stats, "holm", wraps=A.stats.holm) as holm):
            descriptive = A.compute(config, runs)
            holm.assert_not_called()
        row = descriptive["ladder"][0]
        np.testing.assert_allclose([row[A.EFFECT], *row["interval"]], [np.log(0.5)] * 3)
        assert not any(key.startswith("p_") for key in row)
        rendered = A.render(config, descriptive).split("## Ablation ladder (descriptive)")[1]
        assert "Cluster p" not in rendered and "Holm p" not in rendered
        assert "95% interval" in rendered and "Band a" in rendered
    print("  2. Matched five-seed log ratio = log(1/2); subset caches and bands agree; ladder runs no test.")


def test_cases_and_scaling():
    cases = list(A._cases(CONFIG, {}))
    assert cases == [("", 1), ("", 2), ("", 3), ("_lwo", 1), ("_f25", 1), ("_f50", 1), ("_refit", 1)]
    assert list(A._cases(CONFIG, {"regimes": ["_lwo"], "reconstructions": [2, 1]})) == [("_lwo", 1)]
    v4 = {key: value for key, value in CONFIG.items() if key != "reconstruction_regimes"}
    assert len(list(A._cases(v4, {}))) == 15
    assert list(A._cases(v4, {"regimes": ["custom"]})) == [("custom", r) for r in (1, 2, 3)]
    with fixture() as (results, heads, wells, splits):
        for fold in (0, 1):
            write_run(results, f"p5_fixture_lwo/fold_{fold}", heads, [float(fold + 1)] * 10)
        runs = runs_at(results, wells, splits)
        metrics = runs.metrics("p5_fixture_lwo", "_lwo")
        errors = A.ladder.per_well(metrics, metric="RMSE")
        assert errors.to_dict() == {code: 1.0 + i % 2 for i, code in enumerate("ABCDE")}
        (results / "p5_fixture_lwo/fold_1/seed_9.parquet").unlink()
        assert runs_at(results, wells, splits).metrics("p5_fixture_lwo", "_lwo") is None
        for name in ("p5_L1_r1", "p5_L2_r1", "p5_fixture_f25"):
            write_run(results, name, heads, [1.0] * 10)
        one, two = (runs.frames(name, "")[0] for name in ("p5_L1_r1", "p5_L2_r1"))
        pd.testing.assert_frame_equal(one, two)
        np.testing.assert_allclose(runs.frames("p5_fixture_f25", "_f25")[0]["pred"], one["pred"] + 10.0)
    print("  3. Lean cases, per-fold completeness, response/hybrid decoding and R3 window scale agree.")


def write_soft_grid(results, heads):
    write_run(results, "p5_M4_D_none_r1", heads, [0.8] * 10, test_offset=1e6)
    write_run(results, "p5_M4_D_soft1_r1", heads, [0.0] * 5 + [0.5] * 5, test_offset=1e6)
    write_run(results, "p5_M4_D_soft10_r1", heads, [np.sqrt(0.125)] * 10, test_offset=1e6)
    write_run(results, "p5_M4_D_soft100_r1", heads, [0.6] * 10, test_offset=1e6)


def test_choice_file_and_refusal():
    with fixture() as (results, heads, wells, splits):
        write_soft_grid(results, heads)
        output = results / "p5_M4_choice.json"
        real_score = A.score

        def validation_score(pred):
            assert pred["week"].between(*map(pd.Timestamp, splits["validation"])).all()
            return real_score(pred)

        with (patch.object(S, "DATASET", "v5"), patch.object(S, "RESULTS", results),
              patch.object(A.pd, "read_csv", side_effect=AssertionError("saved scores must not be read")),
              patch.object(A, "score", side_effect=validation_score) as score):
            S.main()
            assert score.call_count == 4
            choice = json.loads(output.read_text(encoding="utf-8"))
            assert choice["chosen"] == 10 and choice["reason"] == "within the band of the best"
            assert choice["rule"] == "arms_report._select_soft (plan v3 §9 item 4)"
            assert choice["code_version"] == code_version()
            np.testing.assert_allclose([entry[2] for entry in choice["entries"]], [0.9375, 0.875, 0.64])
            assert [entry[:2] for entry in choice["entries"]] == [
                [setting, f"p5_M4_D_soft{setting}_r1"] for setting in (1, 10, 100)]
            # If none is incomplete, preserve an existing choice byte for byte.
            saved = output.read_bytes()
            (results / "p5_M4_D_none_r1/seed_9.parquet").unlink()
            try:
                S.main()
            except SystemExit as error:
                assert error.code and "p5_M4_D_none_r1" in str(error)
            else:
                raise AssertionError("incomplete none run accepted")
            assert output.read_bytes() == saved
            output.unlink()
            write_soft_grid(results, heads)
            (results / "p5_M4_D_soft10_r1/seed_9.parquet").unlink()
            try:
                S.main()
            except SystemExit as error:
                assert "p5_M4_D_soft10_r1" in str(error)
            else:
                raise AssertionError("incomplete candidate accepted")
            assert not output.exists()
            write_soft_grid(results, heads)
            # Missing whole candidate run: nothing is written, even with stale saved metrics elsewhere.
            for path in (results / "p5_M4_D_soft100_r1").glob("seed_*.parquet"):
                path.unlink()
            try:
                S.main()
            except SystemExit as error:
                assert error.code and "p5_M4_D_soft100_r1" in str(error)
            else:
                raise AssertionError("missing candidate accepted")
            assert not output.exists()
        # Exercise the actual CLI refusal in a subprocess, still against temporary data only.
        empty_results = results / "empty"
        env = os.environ | {"PFE_DATASET": "v5", "PFE_RESULTS": str(empty_results), "PYTHONIOENCODING": "utf-8"}
        completed = subprocess.run([sys.executable, "-m", "src.analysis.rq2_soft_select"],
                                   env=env, capture_output=True, text=True, timeout=30)
        assert completed.returncode != 0 and not (empty_results / output.name).exists(), completed.stdout + completed.stderr
        assert "requires complete validation runs" in completed.stderr, completed.stderr
        # Outside the best run's 0.15 band, the original best must remain selected.
        write_soft_grid(results, heads)
        write_run(results, "p5_M4_D_soft10_r1", heads, [0.7] * 10, test_offset=1e6)
        runs = A.SavedRuns(results, validation_only=True)
        chosen, reason, _ = A._select_soft(runs, "p5_M4_D_soft{best}_r1", 1, [1, 10, 100], set())
        assert (chosen, reason) == (1, "best")
    print("  4. Best λ=1 selects λ=10 within the band; JSON fields, validation-only scoring and refusal pass.")


def test_lean_soft_reuse_and_defaults():
    # Read all declared real matrix names without opening any real run folder.
    class MemoryRuns(A.SavedRuns):
        wells = None

        def __init__(self):
            super().__init__()
            self.calls = []

        def metrics(self, run, regime):
            self.calls.append(run)
            return None

    runs = MemoryRuns()
    with patch.object(A, "_select_soft", return_value=(10, "best", [])) as select:
        config = CONFIG | {"families": {"RQ2": CONFIG["families"]["RQ2"]}, "controls": [], "exploratory": [], "ladder": []}
        report = A.compute(config, runs)
    assert select.call_count == 1 and select.call_args.args[2] == 1
    assert report["soft"] == {1: (10, "best", [])}
    assert not any("soft1_r2" in run or "soft100_r2" in run for run in runs.calls)
    assert all(f"p5_M4_D_soft10_r{r}" in runs.calls for r in (1, 2, 3))
    assert len(report["families"]) == 8
    assert A.CONFIG.name == ("phase5_contrasts.json" if A.DATASET == "v5" else "phase4_contrasts.json")
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "docs").mkdir()
        with (patch.object(A, "ROOT", root), patch.object(A, "SavedRuns", return_value=runs),
              patch.object(A, "compute", return_value=report) as compute):
            A.main([])
        assert compute.call_args.args[0] == json.loads(A.CONFIG.read_text(encoding="utf-8"))
        assert (root / "docs" / f"results_arms_{A.DATASET}.md").exists()
    print("  5. Lean RQ2 reuses reconstruction 1's selection in all eight declared cases; config follows dataset.")


def main():
    test_planned_seeds_and_support()
    test_subset_and_ladder()
    test_cases_and_scaling()
    test_choice_file_and_refusal()
    test_lean_soft_reuse_and_defaults()
    print("test_rq2_soft_select: all checks passed; synthetic runs only; nothing fitted")


if __name__ == "__main__":
    main()
