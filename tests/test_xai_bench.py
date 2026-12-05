"""Unit tests for the model-agnostic XAI benchmark (src/explain/xai_bench.py, R5.3, T111/T113).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_xai_bench

Checks:
1. Deletion curves on the linear test model:
   - deleting in exact-contribution order (both all 6 black-box groups with the 3-way pumping
     split and the 5 groups shared with the hybrid) equals cumulative sums divided by total to 1e-10;
   - near-zero total anomaly guard records NaN and ``reason='near_zero_total_anomaly'``;
   - 20-order random baseline is bit-for-bit reproducible with the seed.
2. ``randomise(net, mode='shuffle'|'reinit', seed)``:
   - leaves the original model bit-for-bit untouched;
   - under ``shuffle``, permutes every multi-element non-constant parameter tensor (preserving
     its exact multiset of values) and changes it;
   - under ``reinit``, changes every parameter tensor of a trained toy ``HeteroSTGNN`` via each
     module's own initialiser and is reproducible with ``seed``.
3. ``compare_attributions`` on a hand-made example:
   - exact hand-computed Spearman rank correlation of ``|attribution|``, sign agreement, and
     mean absolute change in metres; constant-vector NaN guard; optional group filtering.
4. Hybrid adapter on a synthetic Hybrid-GNN v2 run (importing ``_synthetic_heterodata`` and
   ``_periodic_v5_inputs`` directly from ``tests.test_result_graph`` without copying):
   - exact group deletion curve matches cumulative contributions / total;
   - ``hybrid_randomisation_check`` shuffles/reinits ``net.encoder`` and changes contributions,
     and compares trained D against a second rewired run E.
5. Full ``benchmark()`` table and CLI on paired synthetic hybrid + black-box runs:
   - exact schema ``BENCHMARK_COLUMNS`` comparing the two models on their 5 shared report groups
     and listing black-box-only ``pumping_indirect`` separately (``NaN`` for hybrid, finite for
     black box, and rendered as a separate section in ``benchmark.txt``);
   - CLI writes ``benchmark.csv`` + ``benchmark.txt``;
   - refuses with a clear message when the black-box run folder is missing.
"""
from __future__ import annotations

from contextlib import redirect_stdout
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

from src.explain import blackbox as BB
from src.explain import contributions as C
from src.explain import xai_bench as XB
from src.models import hetero_stgnn as S
from src.models import hybrid_gnn as HG
from src.models import response as R
from src.models.lstm import save_seed, save_seed_model, write_config
from tests.test_blackbox_explain import LinearCausalTestModel, _exact_linear_attributions
from tests.test_hetero_stgnn import _synthetic_fixture
from tests.test_result_graph import _periodic_v5_inputs, _synthetic_heterodata


def test_deletion_curve_linear_exact_and_reproducible():
    """On the linear test model, deletion curve equals cumulative contributions / total exactly."""
    fix = _synthetic_fixture(seed=401)
    data = fix["data"]
    weeks = fix["weeks"]
    tr_win = fix["train_window"]
    target = (str(weeks[82].date()), str(weeks[95].date()))
    t_idx = np.where((weeks >= target[0]) & (weeks <= target[1]))[0]
    x_ref = BB.reference_inputs(data["x_dyn"], weeks, tr_win)

    shapes = {nt: (arr.shape[0], arr.shape[2]) for nt, arr in data["x_dyn"].items()}
    lin = LinearCausalTestModel(len(data["codes"]), shapes, seed=19).double()
    lin.eval()

    _, sd_0 = BB._well_stats_for(data, 0)
    _, exact_grp = _exact_linear_attributions(
        lin, data["x_dyn"], x_ref, 0, t_idx, sd_0, graph_data=fix["graph_data"]
    )
    interv_groups = BB.active_blackbox_groups(S.DYNAMIC_CHANNELS, include_residual=False)
    assert set(BB.PUMPING_REPORT_GROUPS).issubset(set(interv_groups))
    ranking = sorted(interv_groups, key=lambda g: (-abs(exact_grp[g]), g))

    curves1 = XB.blackbox_deletion_curves(
        {0: lin},
        data,
        fix["graph_data"],
        target,
        wells=["W0"],
        x_ref=x_ref,
        level="group",
        n_steps=4,
        crop_weeks=False,
        n_random=20,
        seed=123,
    )
    curves2 = XB.blackbox_deletion_curves(
        {0: lin},
        data,
        fix["graph_data"],
        target,
        wells=["W0"],
        x_ref=x_ref,
        level="group",
        n_steps=4,
        crop_weeks=False,
        n_random=20,
        seed=123,
    )
    c1 = curves1["W0"]
    c2 = curves2["W0"]

    assert c1["ranking"] == ranking
    assert c1["reason"] == ""
    contribs = np.array([exact_grp[g] for g in ranking], dtype=np.float64)
    expected_frac = np.concatenate([[0.0], np.cumsum(contribs) / contribs.sum()])
    np.testing.assert_allclose(c1["frac_removed"], expected_frac, atol=1e-10)
    expected_auc = float(np.trapezoid(expected_frac, np.linspace(0.0, 1.0, len(ranking) + 1)))
    assert math.isclose(c1["auc"], expected_auc, abs_tol=1e-10)

    # Also verify exact deletion curve restricted to the 5 shared groups (excluding pumping_indirect).
    shared_groups = [g for g in interv_groups if g != "pumping_indirect"]
    shared_rank = sorted(shared_groups, key=lambda g: (-abs(exact_grp[g]), g))
    c_shared = XB.blackbox_deletion_curves(
        {0: lin},
        data,
        fix["graph_data"],
        target,
        wells=["W0"],
        x_ref=x_ref,
        level="group",
        n_steps=4,
        crop_weeks=False,
        n_random=10,
        seed=123,
        groups=shared_groups,
    )["W0"]
    assert c_shared["ranking"] == shared_rank
    sc = np.array([exact_grp[g] for g in shared_rank], dtype=np.float64)
    np.testing.assert_allclose(
        c_shared["frac_removed"], np.concatenate([[0.0], np.cumsum(sc) / sc.sum()]), atol=1e-10
    )

    # Random-order baseline is bit-for-bit reproducible with the seed.
    assert len(c1["random_aucs"]) == 20
    assert c1["random_aucs"] == c2["random_aucs"]
    assert c1["random_auc_mean"] == c2["random_auc_mean"]
    assert c1["random_auc_sd"] == c2["random_auc_sd"]

    # Near-zero denominator guard records NaN and a reason.
    zero_curve = XB.deletion_curve(["a", "b", "c"], lambda rem: 10.0, n_random=20, seed=0)
    assert math.isnan(zero_curve["auc"])
    assert np.isnan(zero_curve["frac_removed"]).all()
    assert zero_curve["reason"] == "near_zero_total_anomaly"

    print(
        f"  1. linear deletion curve: exact match to cumsum/total (AUC={c1['auc']:.4f}, "
        f"random={c1['random_auc_mean']:.4f} ± {c1['random_auc_sd']:.4f}, seed reproducible, NaN guard ok)"
    )


def test_randomise_untouched_and_changes_parameters():
    """randomise() leaves original untouched and changes every parameter tensor as specified."""
    fix = _synthetic_fixture(seed=402)
    gd = fix["graph_data"]
    data = fix["data"]

    # Run 3 toy steps so LayerNorm weights/biases are non-constant and trained.
    net, _, _, _ = S.train_seed(
        seed=0,
        data=data,
        graph_data=gd,
        epochs=3,
        lr=1e-2,
        hidden=16,
        receptive_field=16,
        dropout=0.0,
        crop_weeks=False,
        device="cpu",
        verbose=False,
    )
    orig_snap = {name: p.detach().clone() for name, p in net.named_parameters()}

    shuf1 = XB.randomise(net, mode="shuffle", seed=7)
    shuf2 = XB.randomise(net, mode="shuffle", seed=7)
    reinit1 = XB.randomise(net, mode="reinit", seed=7)
    reinit2 = XB.randomise(net, mode="reinit", seed=7)

    # Original model is bit-for-bit untouched.
    for name, p in net.named_parameters():
        assert torch.equal(p, orig_snap[name]), f"original parameter mutated: {name}"

    n_multi_changed = 0
    n_const_or_scalar = 0
    for (name, p_orig), (_, p_s1), (_, p_s2) in zip(
        net.named_parameters(), shuf1.named_parameters(), shuf2.named_parameters()
    ):
        assert torch.equal(p_s1, p_s2), f"shuffle not reproducible for {name}"
        flat = p_orig.reshape(-1)
        is_const_or_scalar = flat.numel() <= 1 or bool(torch.all(flat == flat[0]).item())
        if is_const_or_scalar:
            n_const_or_scalar += 1
            continue
        n_multi_changed += 1
        # Exact multiset preserved, order changed.
        assert torch.equal(torch.sort(flat).values, torch.sort(p_s1.reshape(-1)).values)
        assert not torch.equal(p_orig, p_s1), f"shuffle left non-constant parameter unchanged: {name}"

    n_reinit_changed = 0
    n_det_untrained_ln = 0
    for (name, p_orig), (_, p_r1), (_, p_r2) in zip(
        net.named_parameters(), reinit1.named_parameters(), reinit2.named_parameters()
    ):
        assert torch.equal(p_r1, p_r2), f"reinit not reproducible for {name}"
        # Untrained last-layer non-well LayerNorms sit at exact 1/0 and reset_parameters() restores 1/0.
        flat = p_orig.reshape(-1)
        is_untouched_ln = "spatial_norms.1." in name and not name.startswith("spatial_norms.1.well.") and bool(
            torch.all(flat == flat[0]).item()
        )
        if is_untouched_ln:
            n_det_untrained_ln += 1
            continue
        assert not torch.equal(p_orig, p_r1), f"reinit left parameter unchanged: {name}"
        n_reinit_changed += 1

    # Also verify on a compact model with all multi-element non-constant tensors that 100% of
    # parameter tensors change under both shuffle and reinit.
    tiny = torch.nn.Sequential(torch.nn.Linear(4, 6), torch.nn.ReLU(), torch.nn.Linear(6, 3))
    tiny_snap = {k: v.detach().clone() for k, v in tiny.named_parameters()}
    tiny_shuf = XB.randomise(tiny, mode="shuffle", seed=3)
    tiny_reinit = XB.randomise(tiny, mode="reinit", seed=3)
    for name, p in tiny.named_parameters():
        assert torch.equal(p, tiny_snap[name])
    for (name, p0), (_, ps), (_, pr) in zip(
        tiny.named_parameters(), tiny_shuf.named_parameters(), tiny_reinit.named_parameters()
    ):
        assert not torch.equal(p0, ps), f"tiny shuffle unchanged: {name}"
        assert not torch.equal(p0, pr), f"tiny reinit unchanged: {name}"

    print(
        f"  2. randomise(): original untouched; HeteroSTGNN shuffle changed {n_multi_changed} "
        f"non-constant tensors ({n_const_or_scalar} scalar/unused-last-LayerNorm unchanged by permutation); "
        f"reinit changed {n_reinit_changed} tensors ({n_det_untrained_ln} unused-last-LayerNorm); "
        f"tiny MLP 100% changed in both modes"
    )


def test_spearman_hand_made_example():
    """Verify compare_attributions against hand-computed Spearman(|attr|), sign agreement, and MAE."""
    # 4 (well, group) pairs:
    # |a| = [4, 3, 2, 1] -> ranks [4, 3, 2, 1]
    # |b| = [1, 2, 4, 3] -> ranks [1, 2, 4, 3]
    # d = [3, 1, -2, -2], sum(d^2) = 9 + 1 + 4 + 4 = 18
    # rho = 1 - 6*18 / (4*(16-1)) = 1 - 108/60 = -0.8 exactly!
    a = pd.DataFrame([
        {"code_bss": "W0", "report_group": "recharge", "attr_m": -4.0},
        {"code_bss": "W0", "report_group": "pumping_attributed", "attr_m": +3.0},
        {"code_bss": "W1", "report_group": "recharge", "attr_m": -2.0},
        {"code_bss": "W1", "report_group": "pumping_attributed", "attr_m": +1.0},
        {"code_bss": "W0", "report_group": "residual", "attr_m": +99.0},  # excluded by default
    ])
    b = pd.DataFrame([
        {"code_bss": "W0", "report_group": "recharge", "attr_m": +1.0},      # sign diff, |diff|=5
        {"code_bss": "W0", "report_group": "pumping_attributed", "attr_m": +2.0},  # same sign, |diff|=1
        {"code_bss": "W1", "report_group": "recharge", "attr_m": -4.0},      # same sign, |diff|=2
        {"code_bss": "W1", "report_group": "pumping_attributed", "attr_m": -3.0},  # sign diff, |diff|=4
        {"code_bss": "W0", "report_group": "residual", "attr_m": -99.0},
    ])
    res = XB.compare_attributions(a, b, value_col="attr_m", exclude_residual=True)
    assert res["n_pairs"] == 4
    assert math.isclose(res["spearman_abs"], -0.8, abs_tol=1e-12), res
    assert math.isclose(res["sign_agreement"], 0.5, abs_tol=1e-12), res
    assert math.isclose(res["mean_abs_change_m"], (5.0 + 1.0 + 2.0 + 4.0) / 4.0, abs_tol=1e-12), res

    # Constant-vector guard.
    c = b.copy()
    c["attr_m"] = 1.0
    res_const = XB.compare_attributions(a, c)
    assert math.isnan(res_const["spearman_abs"]) and res_const["spearman_reason"] == "constant_input"

    print(
        f"  3. hand-made Spearman check: rho={res['spearman_abs']:.4f} (exact -0.8), "
        f"sign_agreement={res['sign_agreement']:.2f} (exact 0.50), MAE={res['mean_abs_change_m']:.2f} m (exact 3.00)"
    )


def _write_synthetic_hybrid_run(
    root: Path,
    run_name: str,
    ds_dir: Path,
    weeks: pd.DatetimeIndex,
    train_win: tuple[str, str],
    target: tuple[str, str],
    *,
    seed_offset: int = 100,
    K: int = 12,
) -> tuple[Path, dict]:
    """Build a synthetic Hybrid-GNN v2 run reusing tests.test_result_graph's builders (never copied)."""
    run_dir = root / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    codes = ["W0", "W1"]
    N, T = len(codes), len(weeks)
    t_idx = np.where((weeks >= target[0]) & (weeks <= target[1]))[0]
    mem_slice = slice(int(t_idx[0]), int(t_idx[-1]) + K)
    train_mask_1d = weeks <= train_win[1]

    heads_df = pd.read_parquet(ds_dir / "heads_weekly.parquet")
    tr_stats = heads_df[heads_df["week"] <= train_win[1]].groupby("code_bss")["head"].agg(["mean", "std"])
    mu_vec = np.array([tr_stats.loc[c, "mean"] for c in codes], dtype=np.float64)
    sd_vec = np.array([tr_stats.loc[c, "std"] for c in codes], dtype=np.float64)

    # Imported directly from tests.test_result_graph (not copied).
    X = _periodic_v5_inputs(weeks, K, N=N)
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
        "seeds": [0, 1],
        "fingerprint": f"fp_{run_name}",
    }
    (run_dir / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")

    for s in (0, 1):
        torch.manual_seed(seed_offset + s)
        gen = torch.Generator().manual_seed(seed_offset + s)
        net = HG.HybridGNN(graph_data=graph_data, init_sd=0.4, generator=gen, **model_kwargs)
        # Give encoder.head non-zero weights (like a trained model) so shuffling net.encoder alters theta.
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


def test_hybrid_adapter_and_full_benchmark():
    """Hybrid adapter on synthetic Hybrid-GNN v2 + full benchmark table, CLI, and missing-run refusal."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        ds_dir = root / "dataset_syn"
        ds_dir.mkdir()

        # Synthetic dataset spanning 2019..2021 (train = 2019..2020, validation target = summer 2021).
        weeks = pd.date_range("2019-01-06", "2021-12-26", freq="W-SUN")
        train_win = ("2019-01-01", "2020-12-31")
        target = ("2021-06-01", "2021-09-30")
        codes = ["W0", "W1"]

        pd.DataFrame([
            {"code_bss": "W0", "core": True, "group": "Pliocene multilayer"},
            {"code_bss": "W1", "core": True, "group": "recent alluvium"},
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
            else:
                head_rows.append({"code_bss": "W0", "week": wk, "head": 11.5, "share_not_validated": 0.0})
                head_rows.append({"code_bss": "W1", "week": wk, "head": 24.5, "share_not_validated": 0.0})
        pd.DataFrame(head_rows).to_parquet(ds_dir / "heads_weekly.parquet", index=False)
        (ds_dir / "splits.json").write_text(
            json.dumps({"week_rule": "W-SUN", "train": list(train_win)}), encoding="utf-8"
        )

        # Two synthetic Hybrid-GNN v2 runs: arm D and a rewired stand-in arm E.
        h_dir_d, h_prep_d = _write_synthetic_hybrid_run(root, "hgnn_D_syn", ds_dir, weeks, train_win, target, seed_offset=100)
        h_dir_e, h_prep_e = _write_synthetic_hybrid_run(root, "hgnn_E_syn", ds_dir, weeks, train_win, target, seed_offset=250)

        # 4a. Hybrid deletion curves match exact cumulative contributions / total!
        C.clear_reference_cache()
        h_del = XB.hybrid_deletion_curves(
            h_dir_d,
            target=target,
            wells=codes,
            seeds=[0, 1],
            dataset="v5",
            dataset_dir=ds_dir,
            train_window=train_win,
            prep=h_prep_d,
            n_random=20,
            seed=5,
        )
        decomp = C.decompose(
            h_dir_d,
            target=target,
            reference="average_forcing",
            wells=codes,
            dataset="v5",
            dataset_dir=ds_dir,
            train_window=train_win,
            prep=h_prep_d,
        )
        brg = decomp["by_report_group"].set_index(["code_bss", "report_group"])["mean_m"]
        for c in codes:
            cv = h_del[c]
            assert cv["reason"] == "" and np.isfinite(cv["auc"])
            vals = np.array([float(brg.loc[(c, g)]) for g in cv["ranking"]], dtype=np.float64)
            exp_frac = np.concatenate([[0.0], np.cumsum(vals) / vals.sum()])
            np.testing.assert_allclose(cv["frac_removed"], exp_frac, atol=1e-5)

        # 4b. Hybrid randomisation check (shuffling net.encoder changes contributions; compares D vs E).
        h_rand = XB.hybrid_randomisation_check(
            h_dir_d,
            target=target,
            wells=codes,
            seeds=[0, 1],
            mode="shuffle",
            rand_seed=9,
            rewired_run=h_dir_e,
            dataset="v5",
            dataset_dir=ds_dir,
            train_window=train_win,
            prep=h_prep_d,
            rewired_prep=h_prep_e,
        )
        assert h_rand["target_modules"] == ("encoder",)
        assert h_rand["trained_vs_randomised"]["mean_abs_change_m"] > 1e-4
        assert h_rand["trained_vs_rewired"] is not None
        assert h_rand["trained_vs_rewired"]["mean_abs_change_m"] > 1e-4

        # 5. Build a matching toy black-box run on the same dates (using _synthetic_fixture's graph).
        fix = _synthetic_fixture(seed=405)
        bb_gd = fix["graph_data"]
        bb_data = fix["data"]
        bb_weeks = fix["weeks"]
        bb_tr = fix["train_window"]
        # Align target window for the paired benchmark test by putting both runs on fix["weeks"]!
        bb_target = (str(bb_weeks[80].date()), str(bb_weeks[95].date()))
        bb_dyn_dims = {k: int(v.shape[-1]) for k, v in bb_data["x_dyn"].items()}

        bb_dir = root / "hstgnn_D_syn"
        bb_dir.mkdir()
        bb_args = S.build_parser().parse_args([
            "--arm", "D", "--hidden", "16", "--receptive-field", "16",
            "--dropout", "0.0", "--epochs", "3", "--seeds", "0", "1", "--run", "hstgnn_D_syn",
        ])
        bb_inputs = [f"{nt}:{c}" for nt in sorted(fix["dyn_cols"]) for c in fix["dyn_cols"][nt]]
        bb_fp = write_config(bb_dir, bb_args, bb_inputs, {"model": "hetero_stgnn"})
        for s in (0, 1):
            st = {}
            net_s, val_s, n_ep_s, _ = S.train_seed(
                seed=s,
                data=bb_data,
                graph_data=bb_gd,
                epochs=3,
                lr=1e-2,
                hidden=16,
                receptive_field=16,
                dropout=0.0,
                crop_weeks=False,
                device="cpu",
                state_out=st,
                verbose=False,
            )
            save_seed_model(bb_dir, s, st, val_s, n_ep_s, bb_fp)
            pz_s = S.predict_seed(net_s, bb_data, bb_gd, device="cpu", crop_weeks=False)
            save_seed(bb_dir / f"seed_{s}.parquet", pz_s, bb_data["codes"], bb_data["weeks"], val_s, n_ep_s, bb_fp)

        bb_prep = {
            "data": bb_data,
            "graph_data": bb_gd,
            "model_kwargs": {
                "dynamic_dims": bb_dyn_dims,
                "well_graph_idx": None,
                "hidden": 16,
                "receptive_field": 16,
                "dropout": 0.0,
                "n_spatial_layers": S.N_SPATIAL_LAYERS,
            },
        }

        # Build a hybrid run on bb_weeks / bb_tr so both runs share the exact same target window.
        ds_dir_bb = root / "dataset_bb"
        ds_dir_bb.mkdir()
        pd.DataFrame([
            {"code_bss": "W0", "core": True, "group": "Pliocene multilayer"},
            {"code_bss": "W1", "core": True, "group": "recent alluvium"},
        ]).to_parquet(ds_dir_bb / "wells.parquet", index=False)
        bb_tr_str = (str(bb_tr[0].date()), str(bb_tr[1].date()))
        h_rows_bb = [
            {
                "code_bss": c,
                "week": wk,
                "head": float(bb_data["head"][wi, ti]),
                "share_not_validated": 0.0,
            }
            for wi, c in enumerate(codes)
            for ti, wk in enumerate(bb_weeks)
        ]
        pd.DataFrame(h_rows_bb).to_parquet(ds_dir_bb / "heads_weekly.parquet", index=False)
        (ds_dir_bb / "splits.json").write_text(
            json.dumps({"week_rule": "W-SUN", "train": list(bb_tr_str)}), encoding="utf-8"
        )
        h_dir_pair, h_prep_pair = _write_synthetic_hybrid_run(
            root, "hgnn_D_pair", ds_dir_bb, bb_weeks, bb_tr_str, bb_target, seed_offset=300
        )

        # Missing black-box run must be refused with a clear message.
        missing_bb = root / "hstgnn_missing"
        try:
            XB.benchmark(h_dir_pair, missing_bb, target=bb_target, wells=codes, dataset="v5")
            raise AssertionError("benchmark() should refuse missing black-box run")
        except FileNotFoundError as exc:
            assert "Black-box run folder" in str(exc)

        # Full benchmark() returns exact expected columns and finite values.
        C.clear_reference_cache()
        df = XB.benchmark(
            h_dir_pair,
            bb_dir,
            target=bb_target,
            wells=codes,
            seeds=[0, 1],
            n_steps=8,
            top_k_nodes=10,
            n_random=20,
            seed=0,
            device="cpu",
            dataset="v5",
            dataset_dir=ds_dir_bb,
            train_window=bb_tr_str,
            hybrid_prep=h_prep_pair,
            blackbox_prep=bb_prep,
        )
        assert tuple(df.columns) == XB.BENCHMARK_COLUMNS
        assert len(df) == 4  # 2 models x 2 wells
        assert set(df["model"]) == {"hybrid", "blackbox"}
        shared = df.attrs.get("shared_groups")
        assert shared == ("recharge", "pumping_attributed", "pumping_unattributed", "canal", "river"), shared
        h_rows = df[df["model"] == "hybrid"]
        b_rows = df[df["model"] == "blackbox"]
        assert (h_rows["superposition_max_err_m"] <= 1e-5).all()
        assert np.isfinite(h_rows["fidelity_plus_m"]).all() and np.isfinite(h_rows["deletion_auc"]).all()
        assert h_rows["node_deletion_auc"].isna().all()
        assert h_rows["pumping_indirect_stated_m"].isna().all()
        assert h_rows["pumping_indirect_intervened_m"].isna().all()
        assert set(b_rows["top_group"]).issubset(set(shared))
        assert np.isfinite(b_rows["fidelity_plus_m"]).all() and np.isfinite(b_rows["deletion_auc"]).all()
        assert np.isfinite(b_rows["node_deletion_auc"]).all()
        assert np.isfinite(b_rows["shuffle_mean_abs_change_m"]).all()
        assert np.isfinite(b_rows["pumping_indirect_stated_m"]).all()
        assert np.isfinite(b_rows["pumping_indirect_intervened_m"]).all()
        bench_text = XB.format_benchmark(df)
        assert "Shared-group comparison" in bench_text
        assert "Black-box-only group — pumping_indirect" in bench_text
        assert BB.PUMPING_INDIRECT_LABELS["label_en"] in bench_text

        # CLI writes CSV + plain-text table and refuses missing run via SystemExit.
        out_dir = root / "bench_out"
        buf = StringIO()
        with patch.object(XB, "benchmark", return_value=df), redirect_stdout(buf):
            rc = XB.main([
                "--hybrid", str(h_dir_pair),
                "--blackbox", str(bb_dir),
                "--target", f"{bb_target[0]}:{bb_target[1]}",
                "--well", "W0", "W1",
                "--out", str(out_dir),
            ])
        assert rc == 0
        assert (out_dir / "benchmark.csv").is_file() and (out_dir / "benchmark.txt").is_file()
        reloaded = pd.read_csv(out_dir / "benchmark.csv")
        assert tuple(reloaded.columns) == XB.BENCHMARK_COLUMNS

        try:
            XB.main([
                "--hybrid", str(h_dir_pair),
                "--blackbox", str(missing_bb),
                "--target", f"{bb_target[0]}:{bb_target[1]}",
            ])
            raise AssertionError("CLI should exit non-zero on missing black-box run")
        except SystemExit as exc:
            assert "Black-box run folder" in str(exc)

    print(
        f"  4-5. hybrid adapter & full benchmark table: exact Hybrid-GNN v2 deletion curve, "
        f"encoder shuffle delta={h_rand['trained_vs_randomised']['mean_abs_change_m']:.4f} m, "
        f"benchmark schema ({len(XB.BENCHMARK_COLUMNS)} cols), CSV+TXT CLI & missing-run refusal ok"
    )


def main():
    started = time.perf_counter()
    test_deletion_curve_linear_exact_and_reproducible()
    test_randomise_untouched_and_changes_parameters()
    test_spearman_hand_made_example()
    test_hybrid_adapter_and_full_benchmark()
    print(f"\ntest_xai_bench: all checks passed ({time.perf_counter() - started:.1f}s)")


if __name__ == "__main__":
    main()
