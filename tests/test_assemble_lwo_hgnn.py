"""Check Hybrid-GNN leave-wells-out assembly (analysis plan v3 §4; v5_runs §5.5).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_assemble_lwo_hgnn

Hand-written seeds predict every well, so only its held-out fold may contribute.
All inputs and outputs live in a temporary folder; no model is fitted or scored.
"""
import io
import json
import math
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd

from src.models import regimes


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(TemporaryDirectory()))
        self.codes = list("ABCDE")
        self.weeks = pd.date_range("2024-01-07", periods=2, freq="W-SUN").as_unit("ns")
        self.panel = pd.DataFrame({"code_bss": self.codes, "mu": [10., 20., 30., 40., 50.],
                                   "sd": [1e-4, .2, .002, 0., 2.]})
        splits = {"leave_wells_out": {"fold_of_well": dict(zip(self.codes, range(5)))}}
        (self.root / "splits.json").write_text(json.dumps(splits))
        self.stack.enter_context(patch.object(regimes, "RESULTS", self.root))
        self.stack.enter_context(patch.object(regimes, "DS", self.root))
        self.build_panel = self.stack.enter_context(
            patch.object(regimes, "build_panel", return_value=self.panel))
        self.evaluate = self.stack.enter_context(patch.object(regimes, "evaluate_run"))

    def make_run(self, run):
        """Two seeds per fold, with large wrong-fold values to expose accidental mixing."""
        for fold in range(5):
            out = self.root / run / f"fold_{fold}"
            out.mkdir(parents=True)
            config = {"fold": fold, "run": run, "fingerprint": f"fold-{fold}",
                      "seeds": [0, 1], "train_start": None, "dataset": "v5",
                      "arm": "D", "hidden": 16, "inputs": ["rain", "pump_gw"]}
            (out / "config.json").write_text(json.dumps(config))
            for seed in range(2):
                rows = [(code, week, 2. * fold + 3 * t + 1 + 2 * seed
                         if i == fold else 10000. + 100 * fold + seed)
                        for i, code in enumerate(self.codes) for t, week in enumerate(self.weeks)]
                pd.DataFrame(rows, columns=["code_bss", "week", "z"]).to_parquet(
                    out / f"seed_{seed}.parquet", index=False)

    def change_config(self, run, fold, updates=None, remove=()):
        path = self.root / run / f"fold_{fold}" / "config.json"
        config = json.loads(path.read_text())
        config.update(updates or {})
        for key in remove:
            del config[key]
        path.write_text(json.dumps(config))

    def assert_predictions(self, run, floor):
        """Check both dates of every well against its own held-out seeds in metres."""
        scale = [max(sd, floor) if floor is not None else sd for sd in self.panel["sd"]]
        expected = pd.DataFrame([
            (code, week, mu + scale[k] * (2 * k + 3 * t + 2), scale[k] * math.sqrt(2),
             "simulation", 0)
            for k, (code, mu) in enumerate(zip(self.codes, self.panel["mu"]))
            for t, week in enumerate(self.weeks)
        ], columns=["code_bss", "week", "pred", "pred_seed_sd", "task", "horizon"])
        actual = pd.read_parquet(self.root / run / "predictions.parquet")
        pd.testing.assert_frame_equal(actual, expected, rtol=1e-13, atol=1e-13)

    def test_explicit_floor_and_held_out_wells(self):
        for run in ("p5_hgnn_lwo", "hgnn_example_lwo", "lstm_explicit_lwo"):
            with self.subTest(run=run):
                self.make_run(run)
                result = regimes.assemble_lwo(run, seeds=[1, 0], sd_floor=1e-3)
                self.assertIs(result, self.evaluate.return_value)
                self.assert_predictions(run, 1e-3)
        self.assertEqual(self.evaluate.call_count, 3)

    def test_default_floor_keeps_name_rule(self):
        for run, floor in (("p4_example_lwo", 1e-3), ("resp_example_lwo", 1e-3),
                           ("lstm_example_lwo", None), ("p5_default_lwo", None)):
            with self.subTest(run=run):
                self.make_run(run)
                regimes.assemble_lwo(run, seeds=[0, 1], sd_floor=None)
                self.assert_predictions(run, floor)

    def test_explicit_floor_overrides_response_default(self):
        run = "p4_override_lwo"
        self.make_run(run)
        regimes.assemble_lwo(run, seeds=[0, 1], sd_floor=0.)
        self.assert_predictions(run, 0.)

    def test_default_expected_seeds(self):
        run = "p5_default_seeds_lwo"
        self.make_run(run)
        with patch.object(regimes, "DEFAULT_SEEDS", [0, 1]):
            regimes.assemble_lwo(run, sd_floor=1e-3)
        self.assert_predictions(run, 1e-3)

    def test_missing_seed(self):
        run = "p5_missing_seed_lwo"
        self.make_run(run)
        (self.root / run / "fold_3" / "seed_1.parquet").unlink()
        with self.assertRaisesRegex(FileNotFoundError, r"fold_3 has seeds \[0\], expected \[0, 1\]"):
            regimes.assemble_lwo(run, seeds=[0, 1], sd_floor=1e-3)
        self.assertFalse((self.root / run / "predictions.parquet").exists())
        self.evaluate.assert_not_called()

    def test_extra_seed(self):
        run = "p5_extra_seed_lwo"
        self.make_run(run)
        out = self.root / run / "fold_4"
        (out / "seed_2.parquet").write_bytes((out / "seed_0.parquet").read_bytes())
        with self.assertRaisesRegex(FileNotFoundError, r"fold_4 has seeds \[0, 1, 2\]"):
            regimes.assemble_lwo(run, seeds=[0, 1], sd_floor=1e-3)
        self.assertFalse((self.root / run / "predictions.parquet").exists())
        self.evaluate.assert_not_called()

    def test_config_settings_must_match(self):
        run = "p5_mixed_configs_lwo"
        self.make_run(run)
        self.change_config(run, 2, {"arm": "C"})
        self.change_config(run, 4, {"hidden": 32})
        with self.assertRaisesRegex(ValueError, "arm, hidden"):
            regimes.assemble_lwo(run, seeds=[0, 1], sd_floor=1e-3)
        self.assertFalse((self.root / run / "predictions.parquet").exists())
        self.build_panel.assert_not_called()
        self.evaluate.assert_not_called()

    def test_missing_config_key_is_not_null(self):
        run = "p5_missing_key_lwo"
        self.make_run(run)
        for fold in range(4):
            self.change_config(run, fold, {"residual": None})
        with self.assertRaisesRegex(ValueError, "residual"):
            regimes.assemble_lwo(run, seeds=[0, 1], sd_floor=1e-3)
        self.evaluate.assert_not_called()

    def test_allowed_config_differences(self):
        run = "p5_bookkeeping_lwo"
        self.make_run(run)
        for fold in range(5):
            self.change_config(run, fold, {"fold": fold, "run": f"fold-run-{fold}",
                                          "fingerprint": f"fingerprint-{fold}",
                                          "seeds": [fold], "train_start": f"201{fold}-01-01"})
        regimes.assemble_lwo(run, seeds=[0, 1], sd_floor=1e-3)
        self.assert_predictions(run, 1e-3)

    def test_missing_config_skips_guard_with_note(self):
        run = "p5_old_configs_lwo"
        self.make_run(run)
        (self.root / run / "fold_2" / "config.json").unlink()
        self.change_config(run, 4, {"arm": "C"})
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            regimes.assemble_lwo(run, seeds=[0, 1], sd_floor=1e-3)
        self.assertIn(run, stdout.getvalue())
        self.assertIn("skipping fold config guard", stdout.getvalue())
        self.assertIn("missing config.json in fold_2", stdout.getvalue())
        self.assert_predictions(run, 1e-3)
        self.evaluate.assert_called_once_with(run)


if __name__ == "__main__":
    unittest.main()
