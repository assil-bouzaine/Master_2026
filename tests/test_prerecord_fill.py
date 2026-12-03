"""Check the unknown pumping warm-up of plan v3 §3.6 and ladder rung 1 (§4).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_prerecord_fill
    PYTHONIOENCODING=utf-8 PFE_DATASET=v4 .venv/bin/python -m tests.test_prerecord_fill

Only input arrays are built. No model is fitted, and existing data and results stay untouched.
"""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.config import DATASET
from src.dataset.pumping import canal_series
from src.models import response as R
from src.models import routing as RT
from src.models.lstm import run_fingerprint


def arguments(*options):
    return R.build_parser().parse_args(["--mode", "pooled", "--lam", "0.01", "--conv", "fft", *options])


def assert_bits(left, right):
    assert left.shape == right.shape and left.dtype == right.dtype
    assert left.tobytes() == right.tobytes()


def test_routing():
    default = RT.routed_inputs("D")
    zero = RT.routed_inputs("D", pre_record="zero")
    unknown = RT.routed_inputs("D", pre_record="nan")
    for name, value in default.items():
        if isinstance(value, np.ndarray):
            assert_bits(value, zero[name])
    pw = RT.pumping_table()
    pumping_start, canal_start = RT.volume_record_starts(pw, canal_series(pw))
    from src.models.hybrid_gnn import routed_v5_inputs
    hybrid = routed_v5_inputs("D", codes=default["codes"][:1], weeks=default["weeks"])
    assert pumping_start == pd.Timestamp(hybrid["pumping_record_start"])
    for name in ("pump_gw", "pump_un", "canal"):
        start = canal_start if name == "canal" else pumping_start
        before = default["weeks"] < start
        assert before.any() and np.isnan(unknown[name][:, before]).all(), name
        assert_bits(unknown[name][:, ~before], zero[name][:, ~before])
        first = default["weeks"][np.isfinite(unknown[name]).any(axis=0)][0]
        assert first == start, (name, first, start)
    for name in ("rain", "ETP", "PE", "river"):
        assert_bits(unknown[name], zero[name])
    print(f"  routing: {len(default['codes'])} wells, {len(default['weeks'])} weeks; "
          f"pumping starts {pumping_start.date()}, canal starts {canal_start.date()}")

    # A later canal start and an internal gap must not inherit the pumping boundary.
    weeks = pd.date_range(pumping_start - pd.Timedelta(weeks=1), periods=5, freq="W-SUN")
    edges, _ = RT.load_edges("D")
    edges = edges.loc[edges["dst"] == default["codes"][0]]
    facilities = sorted(edges.loc[edges["relation"].isin(("pumping", "pumping_unattributed")), "src"].unique())
    volumes = pd.DataFrame(1.0, index=weeks[[1, 2, 4]], columns=facilities)
    canal = pd.Series([2e6, 4e6], index=weeks[[2, 4]])
    with patch.object(RT, "canal_series", return_value=canal):
        gap = RT.routed_inputs(edges=edges, codes=default["codes"][:1], weeks=weeks,
                               volumes=volumes, pre_record="nan")
    for name in ("pump_gw", "pump_un"):
        assert np.isnan(gap[name][:, :1]).all()
        assert np.isfinite(gap[name][:, 1:]).all()
        assert (gap[name][:, 3] == 0).all()
    assert np.isnan(gap["canal"][:, :2]).all()
    assert (gap["canal"][:, 3] == 0).all()
    print("  separate canal boundary and zero-filled internal facility/canal gaps pass")


def check_prepare(arm):
    options = ["--arm", arm] if arm else []
    zero = R.prepare(arguments(*options), verbose=False)
    mean = R.prepare(arguments(*options, "--pre-record", "mean"), verbose=False)
    data, reference = mean["data"], zero["data"]
    pad = mean["config_args"].kernel_weeks - 1
    pumping_start, canal_start = RT.volume_record_starts()
    train = data["split"] == "train"
    means = {}
    for name in ("pump_gw", "pump_un", "pump_pp", "pump_sp", "canal"):
        if name not in data["X"]:
            continue
        before = data["weeks"] < np.datetime64(canal_start if name == "canal" else pumping_start)
        values = data["X"][name][:, pad:]
        expected = np.nanmean(np.where(train, reference["X"][name][:, pad:], np.nan), axis=1)
        np.testing.assert_allclose(data["X"][name][:, 0], expected, rtol=2e-7, atol=1e-8)
        np.testing.assert_array_equal(values[:, before],
                                      np.repeat(data["X"][name][:, :1], before.sum(), axis=1))
        assert_bits(values[:, ~before], reference["X"][name][:, pad:][:, ~before])
        means[name] = (float(reference["X"][name][:, pad:][:, before].mean()),
                       float(values[:, before].mean()))
    for name in ("rain", "ETP", "PE", "river"):
        if name in data["X"]:
            assert_bits(data["X"][name], reference["X"][name])
    assert mean["fingerprint"] != zero["fingerprint"]
    print(f"  prepare {arm or 'panel'}: pre-record means before -> after (model-scaled units): {means}")
    return zero


def test_panel_and_prepare():
    from src.models.features import CACHE
    panel = pd.read_parquet(CACHE)
    before = panel.loc[panel["week"] < "2003-01-01", ["pump_gw", "canal"]]
    print(f"  panel before 2003: {len(before)} rows; means {before.mean().to_dict()}; "
          f"missing {before.isna().sum().to_dict()}")
    check_prepare("D")
    check_prepare(None)


def test_fingerprint():
    old = vars(arguments("--arm", "D")).copy()
    old.pop("pre_record")
    assert R.args_from_config(old).pre_record == "zero"
    canonical = []
    for cfg in (old, old | {"pre_record": "zero"}):
        args = R.args_from_config(cfg)
        R._canonicalize_args(args)
        canonical.append(args)
    assert vars(canonical[0]) == vars(canonical[1])
    assert "pre_record" not in vars(canonical[0])
    inputs = [f"{name}/{R.SCALE[name]:g}" for name in R.ROUTED]
    fingerprints = [run_fingerprint(args, inputs) for args in canonical]
    assert fingerprints[0] == fingerprints[1]
    changed = argparse.Namespace(**(vars(canonical[0]) | {"pre_record": "mean"}))
    assert run_fingerprint(changed, inputs) != fingerprints[0]
    print(f"  {DATASET} fingerprint: default key present/absent identical ({fingerprints[0]})")


def test_config_record():
    """Exercise config writing, stopping the CLI before schema, outputs or any fit."""
    class StopBeforeFit(Exception):
        pass

    for value in ("zero", "mean"):
        with TemporaryDirectory(prefix="T104_", dir="/tmp") as folder:
            args = arguments("--arm", "D", "--pre-record", value)
            prep = {"P": None, "data": None, "Z0": None,
                    "run": "check", "pumping": "arm", "signs": "structure", "sign_ref": "structure",
                    "soft": None, "soft_stresses": None, "conv": "fft", "residual": "none",
                    "gain_units": "m", "fixed_steps": None, "static_control": None,
                    "static_net": "linear", "static_l2": 0.0, "inputs": [], "fp_extra": {},
                    "pre_record": value, "schema": {}}
            with (patch.object(sys, "argv", ["response", "--mode", "pooled", "--lam", "0.01",
                                             "--conv", "fft", "--arm", "D", "--pre-record", value]),
                  patch.object(R, "RESULTS", Path(folder)),
                  patch.object(R, "prepare", return_value=prep),
                  patch.object(R, "write_schema", side_effect=StopBeforeFit),
                  patch.object(R, "train_seed", side_effect=AssertionError("no fitting allowed"))):
                try:
                    R.main()
                except StopBeforeFit:
                    pass
                else:
                    raise AssertionError("CLI did not stop before fitting")
            config = json.loads((Path(folder) / "check" / "config.json").read_text())
            assert config["pre_record"] == value
            R._canonicalize_args(args)
            assert config["fingerprint"] == run_fingerprint(args, [])
            replay = R.args_from_config(config)
            R._canonicalize_args(replay)
            assert run_fingerprint(replay, []) == config["fingerprint"]
    print("  config.json: zero and mean recorded; fingerprints replay without fitting")


if __name__ == "__main__":
    started = time.perf_counter()
    checks = [test_fingerprint, test_config_record]
    if DATASET == "v5":
        checks += [test_routing, test_panel_and_prepare]
    else:
        assert DATASET == "v4", "run with PFE_DATASET=v4 or v5"
    for check in checks:
        began = time.perf_counter()
        check()
        print(f"  {check.__name__}: passed ({time.perf_counter() - began:.2f}s)", flush=True)
    print(f"test_prerecord_fill: all checks passed ({time.perf_counter() - started:.2f}s)")
