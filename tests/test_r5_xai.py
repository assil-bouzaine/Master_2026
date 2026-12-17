"""Unit tests for the Gate R5 explanation benchmark runner and report (src/explain/r5_xai.py).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_r5_xai

Checks (validation-window targets only; never evaluates a model on a test window):
1. Test-window guard refuses test-period windows without ``--allow-test-period`` (Python API
   and CLI exit code 1) and allows validation-period windows.
2. Pure verdict & summary rules on hand-made tables:
   - randomisation pass (``median(shuffled) < median(between_seed)``), fail (greater), and
     boundary tie (equal -> fail);
   - deletion reading rule (> 50 % positive -> ``better than chance``, <= 50 % -> ``not better
     than chance``, and excluded-well counting).
3. End-to-end synthetic Hybrid-GNN v2 run (4 trained seeds, 2 rewired draws, 2 core + 1 non-core
   wells, validation-window targets only; reuses ``_periodic_v5_inputs`` and
   ``_synthetic_heterodata`` from ``tests.test_result_graph``):
   - ``load_core_wells`` selects only ``core == True`` wells;
   - exact ``randomisation_pairs.parquet`` schema and row counts (4 shuffled, 6 between-seed,
     2 rewired) plus saved trained/shuffled/rewired attribution parquets;
   - exact fidelity, deletion summary/curves/random-curves parquets and ``manifest.json``;
   - determinism: running ``run_hybrid`` twice writes bit-for-bit identical parquet tables;
   - ``generate_report`` builds Markdown and both PNG figures strictly from saved files (verified
     by patching model-loading/replay functions to fail if called) and marks black-box rows
     ``pending``.
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

import numpy as np
import pandas as pd
import torch

from src.config import ROOT
from src.explain import blackbox as BB
from src.explain import contributions as C
from src.explain import faithfulness as FF
from src.explain import r5_xai as R5
from src.explain import xai_bench as XB
from src.models import hetero_stgnn as ST
from src.models import hybrid_gnn as HG
from src.models.lstm import save_seed, save_seed_model, write_config
from tests.test_hetero_stgnn import _synthetic_fixture
from tests.test_result_graph import _periodic_v5_inputs, _synthetic_heterodata


def test_test_window_guard():
    """Refuse test-period windows without allow_test_period=True / --allow-test-period."""
    # Python API refuses default 2023/2024 windows without allow_test_period=True.
    for win_arg in ("primary", "secondary", "both"):
        try:
            R5.run_hybrid(window=win_arg, allow_test_period=False)
            raise AssertionError(f"run_hybrid(window={win_arg!r}) should refuse without allow_test_period")
        except ValueError as exc:
            msg = str(exc)
            assert "allow_test_period" in msg and "item 11" in msg, msg

    # CLI returns exit code 1 with an error message on stderr (both hybrid and blackbox).
    for cmd in ("hybrid", "blackbox"):
        err = StringIO()
        with redirect_stderr(err):
            rc = R5.main([cmd, "--window", "primary"])
        assert rc == 1, f"Expected exit code 1 for {cmd}, got {rc}"
        assert "allow-test-period" in err.getvalue(), err.getvalue()

    for win_arg in ("primary", "secondary", "both"):
        try:
            R5.run_blackbox(window=win_arg, allow_test_period=False)
            raise AssertionError(f"run_blackbox(window={win_arg!r}) should refuse without allow_test_period")
        except ValueError as exc:
            msg = str(exc)
            assert "allow_test_period" in msg and "item 11" in msg, msg

    # Validation-period windows pass check_windows_allowed even when allow_test_period=False.
    ok = R5.check_windows_allowed(
        {"primary": ("2021-06-01", "2021-09-30")},
        allow_test_period=False,
    )
    assert ok == {"primary": ("2021-06-01", "2021-09-30")}
    print("  1. test-window guard: refuses 2023/2024 test windows (hybrid + blackbox, API + CLI rc=1), allows validation ok")


def test_verdict_and_deletion_rules_hand_made():
    """Verify item-11 randomisation pass/fail rule and deletion reading rule on hand-made numbers."""
    def _pairs(shuf_vals, bet_vals, rew_vals):
        rows = []
        for idx, v in enumerate(shuf_vals):
            rows.append({
                "kind": "shuffled", "model": "hybrid", "window": "primary",
                "seed_a": idx, "seed_b": idx, "draw": pd.NA,
                "spearman_abs": v, "sign_agreement": 0.6, "mean_abs_change_m": 0.30,
                "n_pairs": 10, "spearman_reason": "",
            })
        for idx, v in enumerate(bet_vals):
            rows.append({
                "kind": "between_seed", "model": "hybrid", "window": "primary",
                "seed_a": 0, "seed_b": idx + 1, "draw": pd.NA,
                "spearman_abs": v, "sign_agreement": 0.95, "mean_abs_change_m": 0.05,
                "n_pairs": 10, "spearman_reason": "",
            })
        for idx, v in enumerate(rew_vals):
            rows.append({
                "kind": "rewired", "model": "hybrid", "window": "primary",
                "seed_a": pd.NA, "seed_b": pd.NA, "draw": idx,
                "spearman_abs": v, "sign_agreement": 0.85, "mean_abs_change_m": 0.12,
                "n_pairs": 10, "spearman_reason": "",
            })
        return pd.DataFrame(rows, columns=list(R5.RANDOMISATION_PAIR_COLUMNS))

    # Pass case: median(shuffled) = 0.40 < median(between_seed) = 0.90.
    pass_res = R5.randomisation_summary_stats(_pairs([0.2, 0.4, 0.6], [0.85, 0.90, 0.95], [0.70, 0.80]))
    assert pass_res["verdict"] == "passes", pass_res
    assert math.isclose(pass_res["by_kind"]["shuffled"]["spearman_med"], 0.40, abs_tol=1e-12)
    assert math.isclose(pass_res["by_kind"]["between_seed"]["spearman_med"], 0.90, abs_tol=1e-12)
    assert math.isclose(pass_res["by_kind"]["rewired"]["spearman_med"], 0.75, abs_tol=1e-12)

    # Fail case: median(shuffled) = 0.92 > median(between_seed) = 0.80.
    fail_res = R5.randomisation_summary_stats(_pairs([0.90, 0.92, 0.94], [0.75, 0.80, 0.85], [0.70]))
    assert fail_res["verdict"] == "fails", fail_res

    # Tie boundary case: median(shuffled) == median(between_seed) -> fails (strict '<' rule).
    tie_res = R5.randomisation_summary_stats(_pairs([0.80, 0.80], [0.80, 0.80], [0.70]))
    assert tie_res["verdict"] == "fails", tie_res

    # Deletion reading rule: strictly > 0.5 of non-excluded wells -> better than chance.
    del_pass = pd.DataFrame([
        {"code_bss": "W0", "auc_minus_random_median": +0.12, "excluded": False, "reason": ""},
        {"code_bss": "W1", "auc_minus_random_median": +0.05, "excluded": False, "reason": ""},
        {"code_bss": "W2", "auc_minus_random_median": -0.01, "excluded": False, "reason": ""},
        {"code_bss": "W3", "auc_minus_random_median": float("nan"), "excluded": True, "reason": "near_zero_total_anomaly"},
    ])
    dp = R5.deletion_summary_stats(del_pass)
    assert dp["n_wells"] == 4 and dp["n_valid"] == 3 and dp["n_excluded"] == 1
    assert dp["n_gt_zero"] == 2 and math.isclose(dp["share_gt_zero"], 2.0 / 3.0, abs_tol=1e-12)
    assert dp["reading"] == "better than chance"

    # Exactly 50% (1/2) -> NOT better than chance.
    del_half = pd.DataFrame([
        {"code_bss": "W0", "auc_minus_random_median": +0.10, "excluded": False, "reason": ""},
        {"code_bss": "W1", "auc_minus_random_median": -0.10, "excluded": False, "reason": ""},
    ])
    dh = R5.deletion_summary_stats(del_half)
    assert dh["reading"] == "not better than chance"

    print("  2. hand-made verdict & deletion rules: pass/fail/tie and >50%/<=50% readings ok")


def _write_toy_hybrid_run(
    root: Path,
    run_name: str,
    ds_dir: Path,
    weeks: pd.DatetimeIndex,
    train_win: tuple[str, str],
    target_windows: list[tuple[str, str]],
    *,
    seeds: tuple[int, ...] = (0, 1, 2, 3),
    seed_offset: int = 100,
    K: int = 12,
) -> tuple[Path, dict]:
    """Build a synthetic Hybrid-GNN v2 run with 2 core wells and arbitrary seeds."""
    run_dir = root / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    codes = ["W0", "W1"]
    N, T = len(codes), len(weeks)
    train_mask_1d = weeks <= train_win[1]

    heads_df = pd.read_parquet(ds_dir / "heads_weekly.parquet")
    tr_stats = heads_df[heads_df["week"] <= train_win[1]].groupby("code_bss")["head"].agg(["mean", "std"])
    mu_vec = np.array([tr_stats.loc[c, "mean"] for c in codes], dtype=np.float64)
    sd_vec = np.array([tr_stats.loc[c, "std"] for c in codes], dtype=np.float64)

    X = _periodic_v5_inputs(weeks, K, N=N)
    for win in target_windows:
        t_idx = np.where((weeks >= win[0]) & (weeks <= win[1]))[0]
        mem_slice = slice(int(t_idx[0]), int(t_idx[-1]) + K)
        X["rain_recharge_local"][:, mem_slice] = np.clip(X["rain_recharge_local"][:, mem_slice] - 6.0, 0.0, None)
        X["rain_recharge_regional"][:, mem_slice] = np.clip(X["rain_recharge_regional"][:, mem_slice] - 4.0, 0.0, None)
        X["rain_recharge_leakage"][:, mem_slice] = np.clip(X["rain_recharge_leakage"][:, mem_slice] - 3.0, 0.0, None)
        X["pump_gw"][:, mem_slice] += np.array([[0.8], [-0.4]], dtype=np.float32)
        X["pump_un"][:, mem_slice] += np.array([[0.5], [0.3]], dtype=np.float32)
        X["pump_gw_decl"][:, mem_slice] = X["pump_gw"][:, mem_slice] * np.array([[0.8], [1.0]], dtype=np.float32)
        X["pump_un_decl"][:, mem_slice] = X["pump_un"][:, mem_slice] * np.array([[0.8], [1.0]], dtype=np.float32)
        X["river_c"][0, mem_slice] -= 0.7
        X["river"][1, mem_slice] += 0.5
        X["canal_c"][0, mem_slice] -= 0.2
        X["canal"][1, mem_slice] += 0.25

    channel_mask = np.ones((N, HG.N_CHANNELS), dtype=bool)
    channel_mask[0, HG.CHANNELS.index("river")] = False
    channel_mask[1, HG.CHANNELS.index("river_c")] = False
    channel_mask[0, HG.CHANNELS.index("canal")] = False
    channel_mask[1, HG.CHANNELS.index("canal_c")] = False

    data = {
        "codes": codes,
        "weeks": weeks.to_numpy(),
        "X": X,
        "head": np.broadcast_to(mu_vec[:, None], (N, T)).copy(),
        "mu": np.broadcast_to(mu_vec[:, None], (N, T)).copy(),
        "sd": np.broadcast_to(sd_vec[:, None], (N, T)).copy(),
        "split": np.where(train_mask_1d, "train", "validation")[None, :].repeat(N, 0),
        "core": np.ones((N, T), dtype=bool),
        "groups": ["Pliocene multilayer", "recent alluvium"],
        "group_of": np.array([0, 1], dtype=np.int64),
        "channel_mask": channel_mask,
        "river_c_mask": np.array([True, False], dtype=bool),
        "canal_c_mask": np.array([True, False], dtype=bool),
    }
    graph_data = _synthetic_heterodata(N)
    obs_train = torch.from_numpy(train_mask_1d[None, :].repeat(N, 0))
    X_t = {k: torch.from_numpy(v) for k, v in X.items()}

    model_kwargs = {
        "group_of": data["group_of"],
        "n_groups": 2,
        "well_graph_idx": np.arange(N, dtype=np.int64),
        "gain_scale": np.maximum(sd_vec, HG.SD_FLOOR),
        "channel_mask": channel_mask,
        "stage": "B",
        "signs": "gate3",
        "sign_ref": "gate3",
        "soft_stresses": None,
        "kernel_weeks": K,
        "hidden": 8,
        "heads": 2,
        "dropout": 0.0,
        "n_layers": 1,
        "bucket_smooth": 0.0,
        "residual": "none",
        "residual_basis": None,
        "residual_bound": None,
        "train_well_mask": np.ones(N, dtype=bool),
        "encoder": "gnn",
        "recharge_channels": "three",
        "recharge_model": "bucket",
        "kernels": "mixture",
        "canal_sign": "export",
    }
    cfg = {
        "model": "hybrid_gnn_v2",
        "dataset": "v5",
        "run": run_name,
        "arm": "D",
        "policy": "main",
        "regime": "R1",
        "stage": "B",
        "signs": "gate3",
        "residual": "none",
        "pumping_reconstruction": 1,
        "kernel_weeks": K,
        "epochs": 5,
        "epochs_b": 2,
        "lam_shape": 0.1,
        "lam_gain": 0.01,
        "lam_delta": 0.1,
        "hidden": 8,
        "heads": 2,
        "dropout": 0.0,
        "n_layers": 1,
        "seeds": list(seeds),
        "fingerprint": f"fp_{run_name}",
    }
    (run_dir / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")

    for s in seeds:
        torch.manual_seed(seed_offset + s)
        gen = torch.Generator().manual_seed(seed_offset + s)
        net = HG.HybridGNN(graph_data=graph_data, init_sd=0.35, generator=gen, **model_kwargs)
        with torch.no_grad():
            net.encoder.head.weight.normal_(0.0, 0.35, generator=gen)
            net.encoder.head.bias.normal_(0.0, 0.20, generator=gen)
            net.delta.normal_(0.0, 0.10, generator=gen)
        net.eval()
        net.estimate_centres(X_t, obs_train, graph_data)
        pz, contrib_df, params_df = HG.seed_outputs(net, data, graph_data)
        contrib_df.to_parquet(run_dir / f"contrib_seed_{s}.parquet", index=False)
        params_df.to_csv(run_dir / f"params_seed_{s}.csv", index=False)
        save_seed_model(run_dir, s, net.state_dict(), 0.0, 0, f"fp_{run_name}")
        save_seed(run_dir / f"seed_{s}.parquet", pz, codes, data["weeks"], 0.0, 0, f"fp_{run_name}")

    fake_prep = {"data": data, "graph_data": graph_data, "model_kwargs": model_kwargs}
    return run_dir, fake_prep


def test_end_to_end_determinism_and_report():
    """Run hybrid twice on toy validation windows (determinism), check row counts, build report + figures."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        ds_dir = root / "dataset_syn"
        ds_dir.mkdir()

        # Train 2019..2020; two validation-period targets in 2021 (never a test window!).
        weeks = pd.date_range("2019-01-06", "2021-12-26", freq="W-SUN")
        train_win = ("2019-01-01", "2020-12-31")
        val_windows = {
            "primary": ("2021-05-01", "2021-08-31"),
            "secondary": ("2021-09-01", "2021-12-26"),
        }
        codes = ["W0", "W1", "W_NONCORE"]
        pd.DataFrame([
            {"code_bss": "W0", "core": True, "group": "Pliocene multilayer"},
            {"code_bss": "W1", "core": True, "group": "recent alluvium"},
            {"code_bss": "W_NONCORE", "core": False, "group": "Pliocene multilayer"},
        ]).to_parquet(ds_dir / "wells.parquet", index=False)

        train_mask_1d = weeks <= train_win[1]
        offsets = np.linspace(-1.0, 1.0, int(train_mask_1d.sum()))
        head_rows = []
        pos = 0
        for wk in weeks:
            if wk <= pd.Timestamp(train_win[1]):
                off = offsets[pos]
                pos += 1
                head_rows.append({"code_bss": "W0", "week": wk, "head": 12.0 + off, "share_not_validated": 0.0})
                head_rows.append({"code_bss": "W1", "week": wk, "head": 25.0 + 1.5 * off, "share_not_validated": 0.0})
                head_rows.append({"code_bss": "W_NONCORE", "week": wk, "head": 18.0 + 0.8 * off, "share_not_validated": 0.0})
            else:
                head_rows.append({"code_bss": "W0", "week": wk, "head": 11.5, "share_not_validated": 0.0})
                head_rows.append({"code_bss": "W1", "week": wk, "head": 24.5, "share_not_validated": 0.0})
                head_rows.append({"code_bss": "W_NONCORE", "week": wk, "head": 17.5, "share_not_validated": 0.0})
        pd.DataFrame(head_rows).to_parquet(ds_dir / "heads_weekly.parquet", index=False)
        (ds_dir / "splits.json").write_text(
            json.dumps({"week_rule": "W-SUN", "train": list(train_win)}), encoding="utf-8"
        )

        # Core-well filter must drop W_NONCORE.
        core_wells = R5.load_core_wells(codes, dataset="v5", dataset_dir=ds_dir)
        assert core_wells == ["W0", "W1"], core_wells

        # 4 trained seeds for main run, 2 rewired draws (2 seeds each) ->
        # expected row counts: 4 shuffled, 4*3/2 = 6 between_seed, 2 rewired.
        win_list = list(val_windows.values())
        main_dir, main_prep = _write_toy_hybrid_run(
            root, "toy_D", ds_dir, weeks, train_win, win_list, seeds=(0, 1, 2, 3), seed_offset=100
        )
        rew0_dir, rew0_prep = _write_toy_hybrid_run(
            root, "toy_E0", ds_dir, weeks, train_win, win_list, seeds=(0, 1), seed_offset=200
        )
        rew1_dir, rew1_prep = _write_toy_hybrid_run(
            root, "toy_E1", ds_dir, weeks, train_win, win_list, seeds=(0, 1), seed_offset=300
        )

        out1 = root / "out_run1"
        out2 = root / "out_run2"
        buf = StringIO()
        C.clear_reference_cache()
        with redirect_stdout(buf):
            mf1 = R5.run_hybrid(
                window="both",
                allow_test_period=False,  # validation windows only!
                out_dir=out1,
                dataset="v5",
                n_random=10,
                rand_seed=0,
                main_run=main_dir,
                rewired_runs=(rew0_dir, rew1_dir),
                windows=val_windows,
                dataset_dir=ds_dir,
                train_window=train_win,
                main_prep=main_prep,
                rewired_preps=(rew0_prep, rew1_prep),
            )
            C.clear_reference_cache()
            mf2 = R5.run_hybrid(
                window="both",
                allow_test_period=False,
                out_dir=out2,
                dataset="v5",
                n_random=10,
                rand_seed=0,
                main_run=main_dir,
                rewired_runs=(rew0_dir, rew1_dir),
                windows=val_windows,
                dataset_dir=ds_dir,
                train_window=train_win,
                main_prep=main_prep,
                rewired_preps=(rew0_prep, rew1_prep),
            )

        assert set(mf1.keys()) == {"primary", "secondary"}
        assert set(mf2.keys()) == {"primary", "secondary"}

        # Check schemas, row counts, manifest fields, and determinism across both runs.
        for wn in ("primary", "secondary"):
            d1 = out1 / f"hybrid_{wn}"
            d2 = out2 / f"hybrid_{wn}"

            m1 = json.loads((d1 / "manifest.json").read_text(encoding="utf-8"))
            assert m1["n_wells"] == 2 and m1["wells"] == ["W0", "W1"]
            assert m1["seeds"]["main"] == [0, 1, 2, 3]
            assert m1["superposition"]["max_abs_err_m"] <= 1e-5
            assert "git_commit" in m1["code_version"] and "src_sha256" in m1["code_version"]
            assert set(m1["timings_s"].keys()) >= {"fidelity", "deletion_curves", "randomisation"}

            pairs = pd.read_parquet(d1 / "randomisation_pairs.parquet")
            assert tuple(pairs.columns) == R5.RANDOMISATION_PAIR_COLUMNS
            counts = pairs["kind"].value_counts().to_dict()
            assert counts == {"shuffled": 4, "between_seed": 6, "rewired": 2}, counts
            assert (pairs["n_pairs"] == 2 * 5).all()  # 2 core wells x 5 non-residual report groups

            tr_attr = pd.read_parquet(d1 / "attributions_trained.parquet")
            sh_attr = pd.read_parquet(d1 / "attributions_shuffled.parquet")
            assert len(tr_attr) == 4 * 2 * 5 and len(sh_attr) == 4 * 2 * 5

            del_sum = pd.read_parquet(d1 / "deletion_summary.parquet")
            del_crv = pd.read_parquet(d1 / "deletion_curves.parquet")
            del_rnd = pd.read_parquet(d1 / "deletion_random_curves.parquet")
            assert len(del_sum) == 2
            assert len(del_crv) == 2 * 6  # steps 0..5
            assert len(del_rnd) == 2 * 10 * 6  # 2 wells x 10 random orders x 6 steps

            # Determinism: every parquet written by run 1 and run 2 must be identical.
            for fname in (
                "fidelity_by_well.parquet",
                "fidelity_by_report_group.parquet",
                "fidelity_per_seed_by_report_group.parquet",
                "fidelity_per_seed_superposition.parquet",
                "deletion_summary.parquet",
                "deletion_curves.parquet",
                "deletion_random_curves.parquet",
                "randomisation_pairs.parquet",
                "attributions_trained.parquet",
                "attributions_shuffled.parquet",
                "attributions_rewired.parquet",
            ):
                df1 = pd.read_parquet(d1 / fname)
                df2 = pd.read_parquet(d2 / fname)
                pd.testing.assert_frame_equal(df1, df2, check_exact=True)

        # Report must build Markdown + both PNGs strictly from saved files (never calling replay/fidelity).
        md_out = root / "docs" / "xai_benchmark_v5.md"
        fig_dir = root / "reports" / "figures"

        def _forbid(*_args, **_kwargs):
            raise AssertionError("report() must never recompute or load models!")

        with patch.object(XB, "_load_hybrid_seeds", side_effect=_forbid), \
             patch.object(FF, "fidelity", side_effect=_forbid), \
             patch.object(XB, "hybrid_deletion_curves", side_effect=_forbid), \
             patch.object(XB, "randomise", side_effect=_forbid):
            rep = R5.generate_report(in_dir=out1, md_path=md_out, fig_dir=fig_dir, dataset="v5")

        assert md_out.is_file() and md_out.stat().st_size > 500
        assert rep["figure_randomisation"].is_file() and rep["figure_randomisation"].stat().st_size > 5000
        assert rep["figure_deletion"].is_file() and rep["figure_deletion"].stat().st_size > 5000
        # Verify PNG magic bytes.
        assert rep["figure_randomisation"].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert rep["figure_deletion"].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

        md_text = md_out.read_text(encoding="utf-8")
        assert R5.EXPLORATORY_LABEL in md_text
        assert R5.BLACKBOX_PENDING_TEXT in md_text
        assert "Table 1 — Fidelity" in md_text
        assert "Table 2 — Deletion curves" in md_text
        assert "Table 3 — Randomisation sanity check" in md_text
        assert "How to read this" in md_text
        assert "r5_randomisation_v5.png" in md_text
        assert "r5_deletion_v5.png" in md_text

    print(
        "  3. synthetic end-to-end (4 seeds, 2 rewired draws, validation windows): "
        "row counts (4/6/2), determinism (exact), report & both PNGs from saved files only ok"
    )


def _write_toy_blackbox_run(
    root: Path,
    run_name: str,
    fix: dict,
    *,
    arm: str = "D",
    seeds: tuple[int, ...] = (0, 1, 2),
    seed_offset: int = 0,
    hidden: int = 8,
    receptive_field: int = 8,
    epochs: int = 3,
    drop_unattributed: bool = False,
) -> tuple[Path, dict]:
    """Train a tiny CPU HeteroSTGNN for a few epochs and write a complete toy run folder."""
    run_dir = root / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    gd = fix["graph_data"].clone()
    if drop_unattributed:
        for et in list(gd.edge_types):
            if "pumping_unattributed" in et[1]:
                del gd[et]
    data = fix["data"]
    dyn_dims = {k: int(v.shape[-1]) for k, v in data["x_dyn"].items()}
    inputs = [f"{nt}:{c}" for nt in sorted(fix["dyn_cols"]) for c in fix["dyn_cols"][nt]]

    args = ST.build_parser().parse_args([
        "--arm", arm,
        "--hidden", str(hidden),
        "--receptive-field", str(receptive_field),
        "--dropout", "0.0",
        "--epochs", str(epochs),
        "--no-crop-weeks",
        "--amp", "none",
        "--run", run_name,
        "--seeds", *(str(s) for s in seeds),
    ])
    fp = write_config(run_dir, args, inputs, {"model": "hetero_stgnn"})

    pz_list = []
    for s in seeds:
        state: dict = {}
        net, val_nse, n_ep, _ = ST.train_seed(
            seed=int(seed_offset) + int(s),
            data=data,
            graph_data=gd,
            epochs=epochs,
            lr=1e-2,
            weight_decay=1e-4,
            hidden=hidden,
            receptive_field=receptive_field,
            dropout=0.0,
            crop_weeks=False,
            amp="none",
            device="cpu",
            state_out=state,
            verbose=False,
        )
        pz = ST.predict_seed(net, data, gd, device="cpu", crop_weeks=False)
        pz_list.append(pz)
        save_seed_model(run_dir, int(s), state, val_nse, n_ep, fp)
        save_seed(run_dir / f"seed_{s}.parquet", pz, data["codes"], data["weeks"], val_nse, n_ep, fp)

    # Also write predictions.parquet (seed mean in metres) for replay cross-check coverage.
    sd_safe = np.maximum(data["sd"], ST.SD_FLOOR)
    pz_mean = np.mean(np.stack(pz_list, axis=0), axis=0)
    pz_sd = np.std(np.stack(pz_list, axis=0), axis=0, ddof=1) if len(pz_list) > 1 else np.zeros_like(pz_mean)
    pred_m = data["mu"] + sd_safe * pz_mean
    pred_sd_m = sd_safe * pz_sd
    idx = pd.MultiIndex.from_product([data["codes"], pd.DatetimeIndex(data["weeks"])], names=["code_bss", "week"])
    pd.DataFrame(
        {
            "pred": pred_m.reshape(-1),
            "pred_seed_sd": pred_sd_m.reshape(-1),
            "task": "simulation",
            "horizon": 0,
        },
        index=idx,
    ).reset_index().to_parquet(run_dir / "predictions.parquet", index=False)

    prep_stub = {
        "data": data,
        "graph_data": gd,
        "model_kwargs": {
            "dynamic_dims": dyn_dims,
            "well_graph_idx": None,
            "hidden": hidden,
            "receptive_field": receptive_field,
            "dropout": 0.0,
            "n_spatial_layers": ST.N_SPATIAL_LAYERS,
        },
    }
    return run_dir, prep_stub


def test_blackbox_refusal_missing_and_wrong_type():
    """Refuse missing black-box folders and non-hetero_stgnn runs with clear errors."""
    val_win = {"primary": ("2021-05-01", "2021-08-31")}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        missing_d = root / "does_not_exist_D"
        missing_c = root / "does_not_exist_C"

        try:
            R5.run_blackbox(
                window="primary",
                allow_test_period=False,
                run_d=missing_d,
                run_c=missing_c,
                windows=val_win,
                out_dir=root / "out",
            )
            raise AssertionError("run_blackbox should refuse missing run folder")
        except FileNotFoundError as exc:
            assert "not found" in str(exc).lower(), str(exc)

        wrong_dir = root / "not_blackbox"
        wrong_dir.mkdir()
        (wrong_dir / "config.json").write_text(json.dumps({"model": "hybrid_gnn_v2"}), encoding="utf-8")
        try:
            R5.run_blackbox(
                window="primary",
                allow_test_period=False,
                run_d=wrong_dir,
                run_c=wrong_dir,
                windows=val_win,
                out_dir=root / "out",
            )
            raise AssertionError("run_blackbox should refuse non-hetero_stgnn run")
        except ValueError as exc:
            assert "hetero_stgnn" in str(exc), str(exc)

    print("  4. blackbox refusal: missing folder (FileNotFoundError) and wrong model type (ValueError) ok")


def test_blackbox_end_to_end_determinism_replay_and_report():
    """Toy HeteroSTGNN end-to-end (3 D seeds, 2 C seeds, validation windows): counts, replay, determinism, report."""
    fix = _synthetic_fixture(seed=501)
    weeks = fix["weeks"]
    tr_win = (str(fix["train_window"][0].date()), str(fix["train_window"][1].date()))
    # Two validation windows strictly before 2022-04-30 (synthetic fixture runs 2010..2012).
    val_windows = {
        "primary": (str(weeks[74].date()), str(weeks[81].date())),
        "secondary": (str(weeks[84].date()), str(weeks[91].date())),
    }

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        ds_dir = root / "dataset_bb_syn"
        ds_dir.mkdir()
        # Mark only W0 and W1 as core=True; W2..W5 are non-core.
        well_rows = [
            {"code_bss": c, "core": (c in ("W0", "W1")), "group": "Pliocene multilayer"}
            for c in fix["data"]["codes"]
        ]
        pd.DataFrame(well_rows).to_parquet(ds_dir / "wells.parquet", index=False)
        (ds_dir / "splits.json").write_text(
            json.dumps({"week_rule": "W-SUN", "train": list(tr_win)}), encoding="utf-8"
        )

        # Build toy arm D (3 seeds -> 3 shuffled, 3 between-seed, 1 other_graph) and toy arm C (2 seeds).
        d_dir, d_prep = _write_toy_blackbox_run(
            root, "hstgnn_toy_D", fix, arm="D", seeds=(0, 1, 2), seed_offset=10
        )
        c_dir, c_prep = _write_toy_blackbox_run(
            root, "hstgnn_toy_C", fix, arm="C", seeds=(0, 1), seed_offset=50, drop_unattributed=True
        )

        # Verify SpatialNodeInterventionCache matches intervene_blackbox_nodes exactly.
        net0, _, _ = ST.load_seed_model(d_dir, 0, prep=d_prep, device="cpu")
        x_ref_chk = BB.reference_inputs(fix["data"]["x_dyn"], weeks, tr_win)
        t_idx_chk, _ = BB._target_week_indices(weeks, val_windows["primary"])
        cache0 = BB.SpatialNodeInterventionCache(
            net0, fix["data"], d_prep["graph_data"], t_idx_chk, x_ref_chk, device="cpu", crop_weeks="window"
        )
        test_nodes = [("weather_cell", 0), ("facility", 0), ("gauge", 0)]
        d_direct = BB.intervene_blackbox_nodes(
            net0,
            fix["data"],
            d_prep["graph_data"],
            test_nodes,
            val_windows["primary"],
            x_ref=x_ref_chk,
            wells=["W0", "W1"],
            device="cpu",
            crop_weeks="window",
        )
        m_cached = cache0.predict_means_m(test_nodes)
        for wi, code in enumerate(["W0", "W1"]):
            d_cached = float(m_cached[wi] - cache0.base_means_m[wi])
            assert abs(d_cached - float(d_direct.loc[code])) < 1e-6, (d_cached, float(d_direct.loc[code]))

        out1 = root / "out_bb_1"
        out2 = root / "out_bb_2"
        buf = StringIO()
        with redirect_stdout(buf):
            mf1 = R5.run_blackbox(
                window="both",
                allow_test_period=False,
                device="cpu",
                out_dir=out1,
                dataset="v5",
                seeds="all",
                n_random=6,
                rand_seed=0,
                n_steps=4,
                top_k_nodes=4,
                gnn_epochs=5,
                run_d=d_dir,
                run_c=c_dir,
                windows=val_windows,
                dataset_dir=ds_dir,
                train_window=tr_win,
                prep_d=d_prep,
                prep_c=c_prep,
            )
            mf2 = R5.run_blackbox(
                window="both",
                allow_test_period=False,
                device="cpu",
                out_dir=out2,
                dataset="v5",
                seeds="all",
                n_random=6,
                rand_seed=0,
                n_steps=4,
                top_k_nodes=4,
                gnn_epochs=5,
                run_d=d_dir,
                run_c=c_dir,
                windows=val_windows,
                dataset_dir=ds_dir,
                train_window=tr_win,
                prep_d=d_prep,
                prep_c=c_prep,
            )

        assert set(mf1.keys()) == {"primary", "secondary"}
        assert set(mf2.keys()) == {"primary", "secondary"}

        expected_rels = set(BB.canonical_relation_map(d_prep["graph_data"].edge_types).keys())

        for wn in ("primary", "secondary"):
            b1 = out1 / f"blackbox_{wn}"
            b2 = out2 / f"blackbox_{wn}"
            m1 = json.loads((b1 / "manifest.json").read_text(encoding="utf-8"))

            assert m1["model"] == "blackbox"
            assert m1["device"] == "cpu" and m1["gpu_name"] is None
            assert m1["torch_version"] == torch.__version__
            assert m1["n_wells"] == 2 and m1["wells"] == ["W0", "W1"]
            assert m1["seeds"]["main"] == [0, 1, 2]
            assert m1["seeds"]["other_graph"] == [0, 1]
            assert m1["precision"]["explanation_dtype"] == "fp32"
            assert m1["precision"]["autocast"] is False
            assert m1["precision"]["matches_saved_predictions_forward_pass"] is True

            # Replay-difference fields for both D and C must be present and tiny (< 1e-5 m).
            rep_d = m1["replay_check"]["D"]
            rep_c = m1["replay_check"]["C"]
            assert set(rep_d["per_seed_max_abs_diff_m"].keys()) == {"0", "1", "2"}
            assert set(rep_c["per_seed_max_abs_diff_m"].keys()) == {"0", "1"}
            assert rep_d["max_abs_diff_m"] is not None and rep_d["max_abs_diff_m"] < 1e-5, rep_d
            assert rep_c["max_abs_diff_m"] is not None and rep_c["max_abs_diff_m"] < 1e-5, rep_c
            assert rep_d["seed_mean_vs_predictions_parquet_max_abs_diff_m"] < 1e-5
            assert rep_c["seed_mean_vs_predictions_parquet_max_abs_diff_m"] < 1e-5

            # Row counts: 3 seeds -> 3 shuffled, 3*2/2 = 3 between_seed, 1 other_graph.
            pairs = pd.read_parquet(b1 / "randomisation_pairs.parquet")
            assert tuple(pairs.columns) == R5.RANDOMISATION_PAIR_COLUMNS
            assert (pairs["model"] == "blackbox").all()
            counts = pairs["kind"].value_counts().to_dict()
            assert counts == {"shuffled": 3, "between_seed": 3, "other_graph": 1}, counts
            og_row = pairs[pairs["kind"] == "other_graph"].iloc[0]
            assert pd.isna(og_row["draw"]) and pd.isna(og_row["seed_a"]) and pd.isna(og_row["seed_b"])
            assert (pairs["n_pairs"] == 2 * 5).all()

            tr_attr = pd.read_parquet(b1 / "attributions_trained.parquet")
            sh_attr = pd.read_parquet(b1 / "attributions_shuffled.parquet")
            og_attr = pd.read_parquet(b1 / "attributions_other_graph.parquet")
            assert len(tr_attr) == 3 * 2 * 5 and len(sh_attr) == 3 * 2 * 5
            assert len(og_attr) == 2 * 2 * 5

            # Group and node deletion curves.
            del_sum = pd.read_parquet(b1 / "deletion_summary.parquet")
            del_nsum = pd.read_parquet(b1 / "deletion_nodes_summary.parquet")
            del_ncrv = pd.read_parquet(b1 / "deletion_nodes_curves.parquet")
            assert len(del_sum) == 2 and len(del_nsum) == 2
            assert len(del_ncrv) == 2 * 5  # steps 0..4 for top_k_nodes=4

            # GNNExplainer and relation occlusion tables.
            gnn_rel = pd.read_parquet(b1 / "gnnexplainer_relations.parquet")
            occ_rel = pd.read_parquet(b1 / "relation_occlusion.parquet")
            assert set(gnn_rel["scope"].unique()) == {"per_seed", "seed_mean"}
            assert set(occ_rel["scope"].unique()) == {"per_seed", "seed_mean"}
            assert set(gnn_rel["relation"].unique()) == expected_rels
            assert set(occ_rel["relation"].unique()) == expected_rels

            # Determinism across two CPU runs: every parquet must match bit-for-bit.
            for fname in (
                "fidelity_by_well.parquet",
                "fidelity_by_report_group.parquet",
                "fidelity_per_seed_by_report_group.parquet",
                "fidelity_per_seed_superposition.parquet",
                "deletion_summary.parquet",
                "deletion_curves.parquet",
                "deletion_random_curves.parquet",
                "deletion_nodes_summary.parquet",
                "deletion_nodes_curves.parquet",
                "deletion_nodes_random_curves.parquet",
                "randomisation_pairs.parquet",
                "attributions_trained.parquet",
                "attributions_shuffled.parquet",
                "attributions_other_graph.parquet",
                "gnnexplainer_relations.parquet",
                "relation_occlusion.parquet",
            ):
                df1 = pd.read_parquet(b1 / fname)
                df2 = pd.read_parquet(b2 / fname)
                pd.testing.assert_frame_equal(df1, df2, check_exact=True)

        # Build paired hybrid outputs in out1 so we can test report WITH black-box folders.
        h_weeks = pd.date_range("2019-01-06", "2021-12-26", freq="W-SUN")
        h_tr = ("2019-01-01", "2020-12-31")
        h_wins = {"primary": ("2021-05-01", "2021-08-31"), "secondary": ("2021-09-01", "2021-12-26")}
        h_ds = root / "h_ds"
        h_ds.mkdir()
        pd.DataFrame([
            {"code_bss": "W0", "core": True, "group": "Pliocene multilayer"},
            {"code_bss": "W1", "core": True, "group": "recent alluvium"},
        ]).to_parquet(h_ds / "wells.parquet", index=False)
        tr_m = h_weeks <= h_tr[1]
        offs = np.linspace(-1.0, 1.0, int(tr_m.sum()))
        hrows, pos = [], 0
        for wk in h_weeks:
            if wk <= pd.Timestamp(h_tr[1]):
                off = offs[pos]
                pos += 1
                hrows.append({"code_bss": "W0", "week": wk, "head": 12.0 + off, "share_not_validated": 0.0})
                hrows.append({"code_bss": "W1", "week": wk, "head": 25.0 + 1.5 * off, "share_not_validated": 0.0})
            else:
                hrows.append({"code_bss": "W0", "week": wk, "head": 11.5, "share_not_validated": 0.0})
                hrows.append({"code_bss": "W1", "week": wk, "head": 24.5, "share_not_validated": 0.0})
        pd.DataFrame(hrows).to_parquet(h_ds / "heads_weekly.parquet", index=False)
        (h_ds / "splits.json").write_text(json.dumps({"week_rule": "W-SUN", "train": list(h_tr)}), encoding="utf-8")

        h_main_dir, h_main_prep = _write_toy_hybrid_run(
            root, "h_D", h_ds, h_weeks, h_tr, list(h_wins.values()), seeds=(0, 1, 2), seed_offset=100
        )
        h_rew_dir, h_rew_prep = _write_toy_hybrid_run(
            root, "h_E0", h_ds, h_weeks, h_tr, list(h_wins.values()), seeds=(0, 1), seed_offset=200
        )
        C.clear_reference_cache()
        with redirect_stdout(buf):
            R5.run_hybrid(
                window="both",
                allow_test_period=False,
                out_dir=out1,
                dataset="v5",
                n_random=6,
                rand_seed=0,
                main_run=h_main_dir,
                rewired_runs=(h_rew_dir,),
                windows=h_wins,
                dataset_dir=h_ds,
                train_window=h_tr,
                main_prep=h_main_prep,
                rewired_preps=(h_rew_prep,),
            )

        # Report WITH both hybrid and black-box folders (strictly from saved files).
        md_both = root / "docs" / "xai_benchmark_both.md"
        fig_both = root / "figs_both"

        def _forbid(*_args, **_kwargs):
            raise AssertionError("report() must never load or run models!")

        with patch.object(XB, "_load_hybrid_seeds", side_effect=_forbid), \
             patch.object(BB, "load_blackbox_run", side_effect=_forbid), \
             patch.object(BB, "fidelity_blackbox_models", side_effect=_forbid), \
             patch.object(BB, "gnn_explainer", side_effect=_forbid), \
             patch.object(BB, "relation_occlusion", side_effect=_forbid):
            rep_both = R5.generate_report(in_dir=out1, md_path=md_both, fig_dir=fig_both, dataset="v5")

        md_txt = md_both.read_text(encoding="utf-8")
        assert "pending" not in md_txt.lower(), f"Found unexpected 'pending' in complete report:\n{md_txt}"
        assert "Table 4 — The black box's relations" in md_txt
        assert "other graph (D vs C)" in md_txt
        assert "shuffled (all layers)" in md_txt
        assert "Black-box Hetero-STGNN (groups)" in md_txt
        assert "Black-box Hetero-STGNN (top-4 nodes)" in md_txt
        assert rep_both["figure_randomisation"].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert rep_both["figure_deletion"].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

        # Report WITHOUT black-box folders on real results/v5/r5_xai must match today's docs/xai_benchmark_v5.md exactly.
        real_r5 = ROOT / "results" / "v5" / "r5_xai"
        real_md = ROOT / "docs" / "xai_benchmark_v5.md"
        if (
            (real_r5 / "hybrid_primary" / "manifest.json").is_file()
            and not (real_r5 / "blackbox_primary" / "manifest.json").is_file()
            and real_md.is_file()
        ):
            tmp_md = root / "docs" / "xai_benchmark_v5.md"
            tmp_figs = root / "reports" / "figures"
            R5.generate_report(in_dir=real_r5, md_path=tmp_md, fig_dir=tmp_figs, dataset="v5")
            assert tmp_md.read_text(encoding="utf-8") == real_md.read_text(encoding="utf-8"), (
                "Report without black-box folders drifted from existing docs/xai_benchmark_v5.md"
            )

    print(
        "  5. blackbox toy end-to-end (3 D seeds, 2 C seeds, validation windows): "
        "row counts (3/3/1), replay check (<1e-5 m), spatial cache exact, CPU determinism exact, "
        "report with & without blackbox ok"
    )


def main():
    started = time.perf_counter()
    test_test_window_guard()
    test_verdict_and_deletion_rules_hand_made()
    test_end_to_end_determinism_and_report()
    test_blackbox_refusal_missing_and_wrong_type()
    test_blackbox_end_to_end_determinism_replay_and_report()
    print(f"\ntest_r5_xai: all checks passed ({time.perf_counter() - started:.1f}s)")


if __name__ == "__main__":
    main()
