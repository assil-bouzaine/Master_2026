"""Unit tests for the v5 checkpoint replay checker (scripts/replay_check_v5.py).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_replay_check_v5

Why these tests exist
---------------------
Gate R4 criterion 3 (``docs/gate_r4_checklist.md``) relies on ``scripts/replay_check_v5.py``
to catch any checkpoint that cannot reproduce its saved predictions (or contributions) within
1e-5 m, and any seed whose checkpoint file is missing, without ever touching the run folders.

Only a tiny synthetic problem (3 wells, 48 weeks, 3 + 2 epochs) is trained here inside a
temporary directory; nothing real is fitted and ``results/v5/`` is never touched.

Checks:
1. Head-difference scaling with ``SD_FLOOR`` and row-order alignment.
2. Clean pass on synthetic ``p5_*`` and ``p5_*_lwo/fold_0`` runs (via ``PFE_RESULTS`` and
   ``--workers 2``), exact CSV schema, interim-pull case without ``contrib_seed_*.parquet``,
   and identical SHA-256 hashes of every file in the run folders before and after.
3. Moving one saved prediction by 1e-4 m fails with exit 1, names the seed, records the
   difference in the CSV, and leaves the run folder untouched.
4. Moving one saved contribution by 1e-4 m fails with exit 1 and names the seed.
5. Deleting a ``seed_<k>.pt`` checkpoint reports the seed as ``missing`` (exit 1, no crash)
   and leaves the run folder untouched.
6. Real subprocess invocation against an empty ``PFE_RESULTS`` directory prints that no
   ``p5_*`` runs were found, writes no CSV, and exits 0.
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import HeteroData

from scripts import replay_check_v5 as RC
from src.models import hybrid_gnn as H
from src.models.lstm import save_seed, save_seed_model


# ---------------------------------------------------------------------------
# Synthetic toy fixtures (copied from tests/test_hybrid_gnn.py check 5)
# ---------------------------------------------------------------------------

def _toy_graph(n_wells=3, seed=101):
    rng = np.random.default_rng(seed)
    data = HeteroData()
    data["well"].x = torch.from_numpy(rng.normal(0.0, 1.0, (n_wells, 6)).astype(np.float32))
    data["facility"].x = torch.from_numpy(rng.normal(0.0, 1.0, (3, 4)).astype(np.float32))
    data["weather_cell"].x = torch.from_numpy(rng.normal(0.0, 1.0, (2, 3)).astype(np.float32))
    data["gauge"].x = torch.from_numpy(rng.normal(0.0, 1.0, (2, 1)).astype(np.float32))
    data["canal"].x = torch.from_numpy(rng.normal(0.0, 1.0, (1, 1)).astype(np.float32))

    edge_specs = [
        ("weather_cell", "recharge", "well", [[0, 1, 0][:n_wells], list(range(n_wells))]),
        ("facility", "pumping", "well", [[0, 1, 2][:n_wells], list(range(n_wells))]),
        ("gauge", "river", "well", [[0, 1, 0][:n_wells], list(range(n_wells))]),
        ("canal", "canal", "well", [[0] * n_wells, list(range(n_wells))]),
        ("well", "well_link", "well", [[0, 1], [1, 0]]),
    ]
    for st, rel, dt, ei_list in edge_specs:
        ei = torch.tensor(ei_list, dtype=torch.long)
        ea = torch.from_numpy(rng.uniform(0.1, 1.0, (ei.shape[1], 5)).astype(np.float32))
        data[(st, rel, dt)].edge_index = ei
        data[(st, rel, dt)].edge_attr = ea
        data[(dt, f"rev_{rel}", st)].edge_index = ei.flip(0).contiguous()
        data[(dt, f"rev_{rel}", st)].edge_attr = ea.clone()
    return data


def _toy_stresses(N=3, T=48, K=16, seed=102):
    rng = np.random.default_rng(seed)
    L = T + K - 1
    X = {}
    for ch in H.RECHARGE_CHANNELS:
        rain = np.where(rng.random((N, L)) < 0.3, 0.0, rng.gamma(0.6, 20.0, (N, L)))
        etp = 2.0 + rng.gamma(2.0, 12.0, (N, L))
        X[f"rain_{ch}"] = rain.astype(np.float32)
        X[f"ETP_{ch}"] = etp.astype(np.float32)
    X["pump_gw"] = rng.gamma(2.0, 0.4, (N, L)).astype(np.float32)
    X["pump_un"] = rng.gamma(2.0, 0.3, (N, L)).astype(np.float32)
    riv = (0.5 + rng.random((N, L))).astype(np.float32)
    can = rng.gamma(1.5, 0.4, (N, L)).astype(np.float32)
    river_c_mask = np.array([i % 2 == 0 for i in range(N)], dtype=bool)
    canal_c_mask = np.array([i == 0 for i in range(N)], dtype=bool)
    X["river_c"] = np.where(river_c_mask[:, None], riv, 0.0).astype(np.float32)
    X["river"] = np.where(river_c_mask[:, None], 0.0, riv).astype(np.float32)
    X["canal_c"] = np.where(canal_c_mask[:, None], can, 0.0).astype(np.float32)
    X["canal"] = np.where(canal_c_mask[:, None], 0.0, can).astype(np.float32)
    return X, river_c_mask, canal_c_mask


def _build_synthetic_problem():
    """Return ``(prep_stub, toy_data, graph, K)`` for a tiny 3-well synthetic problem."""
    N, T, K = 3, 48, 16
    weeks = pd.date_range("2011-01-02", periods=T, freq="W-SUN")
    graph = _toy_graph(N, seed=101)
    X_np, river_c_mask, canal_c_mask = _toy_stresses(N, T, K, seed=102)
    ch_mask = np.ones((N, H.N_CHANNELS), dtype=bool)
    ch_mask[:, H.CHANNELS.index("river_c")] = river_c_mask
    ch_mask[:, H.CHANNELS.index("river")] = ~river_c_mask
    ch_mask[:, H.CHANNELS.index("canal_c")] = canal_c_mask
    ch_mask[:, H.CHANNELS.index("canal")] = ~canal_c_mask

    rng = np.random.default_rng(103)
    head = np.cumsum(rng.normal(0.0, 0.2, (N, T)), axis=1)
    split = np.array(["train"] * 36 + ["validation"] * (T - 36))[None, :].repeat(N, axis=0)
    mu = head[:, :36].mean(axis=1, keepdims=True).repeat(T, axis=1)
    sd = np.maximum(head[:, :36].std(axis=1, keepdims=True), 0.25).repeat(T, axis=1)
    toy_data = {
        "codes": [f"w{i}" for i in range(N)],
        "weeks": weeks.to_numpy(),
        "X": X_np,
        "head": head.astype(np.float64),
        "mu": mu.astype(np.float64),
        "sd": sd.astype(np.float64),
        "split": split,
        "core": np.ones((N, T), dtype=bool),
        "groups": ["g0"],
        "group_of": np.zeros(N, dtype=np.int64),
        "channel_mask": ch_mask,
        "river_c_mask": river_c_mask,
        "canal_c_mask": canal_c_mask,
    }
    sd_safe = np.maximum(toy_data["sd"], H.SD_FLOOR)
    model_kwargs = {
        "group_of": toy_data["group_of"],
        "n_groups": len(toy_data["groups"]),
        "well_graph_idx": np.arange(N, dtype=np.int64),
        "gain_scale": sd_safe[:, 0],
        "channel_mask": ch_mask,
        "stage": "B",
        "signs": "gate3",
        "kernel_weeks": K,
        "dropout": 0.0,
    }
    prep_stub = {
        "graph_data": graph,
        "data": toy_data,
        "model_kwargs": model_kwargs,
    }
    return prep_stub, toy_data, graph, K


def _train_and_save_run(out_dir: Path, prep_stub: dict, seeds: list[int], *, fold: int | None = None):
    """Fit tiny toy seeds on synthetic tensors and write standard Hybrid-GNN run files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    toy_data = prep_stub["data"]
    graph = prep_stub["graph_data"]
    K = prep_stub["model_kwargs"]["kernel_weeks"]

    cli_args = [
        "--arm", "D", "--stage", "B", "--epochs", "3", "--epochs-b", "2",
        "--kernel-weeks", str(K), "--dropout", "0.0", "--seeds", *[str(s) for s in seeds],
    ]
    if fold is not None:
        cli_args += ["--regime", "R2", "--fold", str(fold)]
    args = H.build_parser().parse_args(cli_args)
    fp = H.write_config(out_dir, args, ["toy"], {"model": "hybrid_gnn_v2"})

    for s in seeds:
        state = {}
        net, val_score, n_ep, _ = H.train_seed(
            seed=s,
            data=toy_data,
            graph_data=graph,
            epochs=3,
            epochs_b=2,
            lr=1e-2,
            lam_shape=0.05,
            lam_gain=0.01,
            lam_delta=0.05,
            stage="B",
            signs="gate3",
            kernel_weeks=K,
            dropout=0.0,
            device="cpu",
            state_out=state,
            verbose=False,
        )
        pz, contrib_df, params_df = H.seed_outputs(net, toy_data, graph)
        save_seed_model(out_dir, s, state, val_score, n_ep, fp)
        save_seed(out_dir / f"seed_{s}.parquet", pz, toy_data["codes"], toy_data["weeks"], val_score, n_ep, fp)
        contrib_df.to_parquet(out_dir / f"contrib_seed_{s}.parquet", index=False)
        params_df.to_csv(out_dir / f"params_seed_{s}.csv", index=False)


def _folder_hashes(folder: Path) -> dict[str, str]:
    """Map every file under ``folder`` to its SHA-256 hex digest."""
    hashes = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            rel = path.relative_to(folder).as_posix()
            hashes[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def _run_in_process(argv: list[str], results_dir: Path, prep_stub: dict) -> tuple[int, str, str]:
    """Invoke ``RC.main`` with ``PFE_RESULTS`` pointed at ``results_dir`` and ``H.prepare`` stubbed."""
    stdout = io.StringIO()
    stderr = io.StringIO()
    with (
        patch.dict(os.environ, {"PFE_RESULTS": str(results_dir)}),
        patch.object(H, "prepare", return_value=prep_stub),
        redirect_stdout(stdout),
        redirect_stderr(stderr),
    ):
        rc = RC.main(argv)
    return rc, stdout.getvalue(), stderr.getvalue()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_head_diff_scaling():
    """Check SD_FLOOR scaling and row-order alignment in metres."""
    rebuilt = pd.DataFrame({
        "code_bss": ["ordinary", "floored"],
        "week": pd.Timestamp("2024-01-07"),
        "z": [0.0, 0.0],
    })
    sd = np.array([[1.0], [1e-8]])
    saved = rebuilt.iloc[::-1].copy()
    saved.loc[saved["code_bss"] == "floored", "z"] = 1e-4
    got_floored = RC.max_head_diff_m(rebuilt, saved, sd, H.SD_FLOOR, "seed_0.parquet")
    np.testing.assert_allclose(got_floored, 1e-4 * H.SD_FLOOR, rtol=1e-12, atol=0.0)
    assert got_floored < RC.HEAD_TOL_M

    saved.loc[saved["code_bss"] == "ordinary", "z"] = 1e-4
    got_ordinary = RC.max_head_diff_m(rebuilt, saved, sd, H.SD_FLOOR, "seed_0.parquet")
    np.testing.assert_allclose(got_ordinary, 1e-4, rtol=1e-12, atol=0.0)
    assert got_ordinary > RC.HEAD_TOL_M
    print("  1. head-diff scaling: SD_FLOOR and row alignment pass")


def test_replay_check_suite():
    """Train one tiny synthetic run, then exercise pass, perturbation, missing .pt, and read-only checks."""
    torch.set_num_threads(1)
    prep_stub, toy_data, _, _ = _build_synthetic_problem()

    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        base_results = tmp_path / "results_base"
        run_dir = base_results / "p5_toy_r1"
        _train_and_save_run(run_dir, prep_stub, seeds=[0, 1])

        # Also create an LWO fold folder to verify p5_*_lwo/fold_<f> discovery and --workers 2.
        lwo_fold = base_results / "p5_toy_r1_lwo" / "fold_0"
        _train_and_save_run(lwo_fold, prep_stub, seeds=[0], fold=0)

        # 2a. Clean pass with PFE_RESULTS, LWO fold discovery, --workers 2, and read-only check.
        before_hashes = _folder_hashes(base_results)
        csv_ok = tmp_path / "out_ok.csv"
        rc, out, err = _run_in_process(["--workers", "2", "--out", str(csv_ok)], base_results, prep_stub)
        after_hashes = _folder_hashes(base_results)
        assert rc == 0, f"expected exit 0, got {rc}\nstdout:\n{out}\nstderr:\n{err}"
        assert err == "", f"unexpected stderr:\n{err}"
        assert before_hashes == after_hashes, "replay_check_v5 modified files inside the run folders"
        assert csv_ok.is_file(), "expected CSV output to be written"

        df_ok = pd.read_csv(csv_ok, keep_default_na=True)
        assert list(df_ok.columns) == RC.CSV_COLUMNS, list(df_ok.columns)
        assert len(df_ok) == 3, df_ok
        assert (df_ok["status"] == "ok").all(), df_ok
        assert (df_ok["max_abs_head_m"] <= RC.HEAD_TOL_M).all(), df_ok
        assert (df_ok["max_abs_contrib_m"] <= RC.CONTRIB_TOL_M).all(), df_ok
        assert set(zip(df_ok["run"], df_ok["fold"].fillna(""), df_ok["seed"])) == {
            ("p5_toy_r1", "", 0),
            ("p5_toy_r1", "", 1),
            ("p5_toy_r1_lwo", "fold_0", 0),
        }
        print(
            f"  2a. clean pass (2 folders, 3 seeds, --workers 2, read-only verified): "
            f"max_head={df_ok['max_abs_head_m'].max():.2e} m, "
            f"max_contrib={df_ok['max_abs_contrib_m'].max():.2e} m"
        )

        # Explicit RUN argument checks only that run.
        csv_one = tmp_path / "out_one.csv"
        rc, out, err = _run_in_process(["p5_toy_r1", "--out", str(csv_one)], base_results, prep_stub)
        assert rc == 0 and err == "", (rc, err)
        df_one = pd.read_csv(csv_one)
        assert len(df_one) == 2 and (df_one["run"] == "p5_toy_r1").all() and (df_one["status"] == "ok").all()
        assert _folder_hashes(base_results) == before_hashes

        # 2b. Interim pull without contrib_seed_*.parquet still passes.
        no_contrib_results = tmp_path / "results_no_contrib"
        shutil.copytree(run_dir, no_contrib_results / "p5_toy_r1")
        for p in (no_contrib_results / "p5_toy_r1").glob("contrib_seed_*.parquet"):
            p.unlink()
        before_nc = _folder_hashes(no_contrib_results)
        csv_nc = tmp_path / "out_no_contrib.csv"
        rc, out, err = _run_in_process(["--out", str(csv_nc)], no_contrib_results, prep_stub)
        assert rc == 0, f"expected exit 0 without contrib files, got {rc}\n{err}"
        assert _folder_hashes(no_contrib_results) == before_nc
        df_nc = pd.read_csv(csv_nc)
        assert (df_nc["status"] == "ok").all()
        assert df_nc["max_abs_contrib_m"].isna().all(), df_nc
        print("  2b. missing contrib_seed_*.parquet (interim pull): passes with NaN max_abs_contrib_m")

        # 3. Perturb one saved prediction by 1e-4 m -> exit 1, seed named, run folder untouched.
        pert_results = tmp_path / "results_pert_pred"
        pert_run = pert_results / "p5_toy_r1"
        shutil.copytree(run_dir, pert_run)
        pred_file = pert_run / "seed_1.parquet"
        pred_df = pd.read_parquet(pred_file)
        well0 = toy_data["codes"][0]
        sd0 = max(float(toy_data["sd"][0, 0]), H.SD_FLOOR)
        idx0 = pred_df.index[pred_df["code_bss"] == well0][0]
        pred_df.loc[idx0, "z"] = np.float32(float(pred_df.loc[idx0, "z"]) + 1e-4 / sd0)
        pred_df.to_parquet(pred_file, index=False)

        before_pert = _folder_hashes(pert_results)
        csv_pert = tmp_path / "out_pert.csv"
        rc, out, err = _run_in_process(["--out", str(csv_pert)], pert_results, prep_stub)
        assert rc == 1, f"expected exit 1 on 1e-4 m prediction shift, got {rc}"
        assert "seed 1" in err and "p5_toy_r1" in err, f"expected seed 1 named in stderr, got:\n{err}"
        assert _folder_hashes(pert_results) == before_pert
        df_pert = pd.read_csv(csv_pert).set_index("seed")
        assert df_pert.loc[0, "status"] == "ok"
        assert df_pert.loc[1, "status"] == "fail"
        assert abs(float(df_pert.loc[1, "max_abs_head_m"]) - 1e-4) < 1e-6, df_pert.loc[1]
        print(
            f"  3. prediction shifted by 1e-4 m: exit 1, seed 1 named, "
            f"recorded max_abs_head_m={df_pert.loc[1, 'max_abs_head_m']:.2e} m, read-only verified"
        )

        # 4. Perturb one saved contribution by 1e-4 m -> exit 1, seed named.
        pert_c_results = tmp_path / "results_pert_contrib"
        pert_c_run = pert_c_results / "p5_toy_r1"
        shutil.copytree(run_dir, pert_c_run)
        contrib_file = pert_c_run / "contrib_seed_0.parquet"
        c_df = pd.read_parquet(contrib_file)
        c_df.loc[0, "recharge_local"] = np.float32(float(c_df.loc[0, "recharge_local"]) + 1e-4)
        c_df.to_parquet(contrib_file, index=False)

        before_pert_c = _folder_hashes(pert_c_results)
        csv_pert_c = tmp_path / "out_pert_c.csv"
        rc, out, err = _run_in_process(["--out", str(csv_pert_c)], pert_c_results, prep_stub)
        assert rc == 1, f"expected exit 1 on 1e-4 m contrib shift, got {rc}"
        assert "seed 0" in err, f"expected seed 0 named in stderr, got:\n{err}"
        assert _folder_hashes(pert_c_results) == before_pert_c
        df_pert_c = pd.read_csv(csv_pert_c).set_index("seed")
        assert df_pert_c.loc[0, "status"] == "fail"
        assert df_pert_c.loc[1, "status"] == "ok"
        assert abs(float(df_pert_c.loc[0, "max_abs_contrib_m"]) - 1e-4) < 1e-6, df_pert_c.loc[0]
        print(
            f"  4. contribution shifted by 1e-4 m: exit 1, seed 0 named, "
            f"recorded max_abs_contrib_m={df_pert_c.loc[0, 'max_abs_contrib_m']:.2e} m, read-only verified"
        )

        # 5. Deleted .pt checkpoint -> reported as missing (exit 1, no crash), read-only verified.
        miss_results = tmp_path / "results_missing_pt"
        miss_run = miss_results / "p5_toy_r1"
        shutil.copytree(run_dir, miss_run)
        (miss_run / "seed_1.pt").unlink()

        before_miss = _folder_hashes(miss_results)
        csv_miss = tmp_path / "out_miss.csv"
        rc, out, err = _run_in_process(["--out", str(csv_miss)], miss_results, prep_stub)
        assert rc == 1, f"expected exit 1 on deleted seed_1.pt, got {rc}"
        assert "seed 1" in err and "missing" in err.lower(), f"expected seed 1 missing in stderr:\n{err}"
        assert _folder_hashes(miss_results) == before_miss
        df_miss = pd.read_csv(csv_miss).set_index("seed")
        assert df_miss.loc[0, "status"] == "ok"
        assert df_miss.loc[1, "status"] == "missing"
        assert math.isnan(float(df_miss.loc[1, "max_abs_head_m"]))
        print("  5. deleted seed_1.pt: exit 1, reported as missing, seed 0 still checked, read-only verified")


def test_empty_results_subprocess():
    """Subprocess check with PFE_RESULTS pointing at an empty folder: exits 0 and writes no CSV."""
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        empty_results = tmp_path / "empty_v5"
        empty_results.mkdir()
        csv_path = tmp_path / "should_not_exist.csv"
        env = dict(os.environ, PFE_DATASET="v5", PFE_RESULTS=str(empty_results), PYTHONIOENCODING="utf-8")
        proc = subprocess.run(
            [sys.executable, "-m", "scripts.replay_check_v5", "--out", str(csv_path)],
            env=env,
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, f"expected exit 0, got {proc.returncode}\nstderr:\n{proc.stderr}"
        assert "No p5_* run folders found" in proc.stdout, proc.stdout
        assert not csv_path.exists(), "CSV must not be written when no runs are found"
        print("  6. empty PFE_RESULTS subprocess: exit 0, clear message, no CSV written")


if __name__ == "__main__":
    test_head_diff_scaling()
    test_replay_check_suite()
    test_empty_results_subprocess()
    print("test_replay_check_v5: all checks passed")
