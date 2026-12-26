"""Unit tests for Hybrid-GNN v2 (src/models/hybrid_gnn.py, analysis plan v3 §3 and §7).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_hybrid_gnn

No real-data training happens here: at most 5 optimisation steps are run on a single
3-well toy problem.

Checks:
1. Finite-difference sign test (plan v3 §7): random parameters and stresses with the bounded
   residual row active; 200 perturbations per signed stress (rain and ETP for every recharge
   channel, pumping, unattributed pumping, constrained river, constrained canal) with centres
   held fixed -> 0 violations; slow kernel shape n_slow >= 1; |rho| <= 0.20 * sd.
2. Centring: under observed forcing, mean of y_hat_i over each well's observed training weeks
   is 0 (< 1e-6), including a held-out well (delta = 0); counterfactual forward passes leave
   the stored centres buffer unchanged; inactive channels have strictly zero stress and
   contribution (no initial bucket-storage leak).
3. Pumping reliability (plan v3 §3.6): gradient of a loss restricted to weeks before
   RELIABLE_PUMPING_FROM ("2012-01-01") with respect to pumping gains and kernels is exactly
   0, while gradient with respect to recharge gains is non-zero; post-2012 loss produces
   non-zero pumping gradients; a probe loss linear in the post-2012 predictions has the same
   pumping gradients when every imputed pumping week is multiplied by 100 (no path through the
   centres or the kernel's memory: docs/v5_bugs_to_fix.md item 1); training values = inference values;
   the same with declared facility-year arrays (pump_gw_decl, pump_un_decl): scaling only their
   imputed part moves no pumping gradient, and a well's weeks before its first declared week give
   its delta no pumping gradient. (These check the "hidden" mode, the design of 2026-11-26.)
3f. Flat imputed pumping (plan v3 §3.6, amended 2026-11-28, the default): every year's total kept, the
   imputed part flat within each calendar year, declared weeks and the other inputs unchanged,
   reshuffling imputed weeks inside a year invisible to training; "flat" training equals ordinary
   training on the flat inputs (identical losses over 4 + 2 toy steps); the monitor hook sees every step.
4. Stage A has no delta parameter; stage B = the stage-A fit followed by a delta-only refinement
   (its first phase equals a stage-A run, every parameter but delta is unchanged after it, the
   held-out well's predictions equal stage A's: docs/v5_bugs_to_fix.md item 4); a held-out
   well's delta stays identically 0.
5. Replay: save checkpoint + outputs, reload into a fresh HybridGNN (restoring centres buffer
   without re-estimating), predict on observed and counterfactual forcings -> identical to
   < 1e-5 m; exact additive decomposition of saved centred contributions.
6. Tiny fit (5 steps, 3 wells, toy data): loss decreases; CLI refuses to train without
   PFE_ALLOW_TRAIN=1; RQ2 --signs none and --soft penalty match hand calculation.
7. Encoder never sees a stress: forward pre-hook proves only static HeteroData tensors
   (x, edge_index, edge_attr) reach HeteroEncoder, and perturbing stresses leaves encoder
   output and physical parameters bit-for-bit unchanged; zero-training real v5 forward pass
   (arms C and D, K = 416, basin canals) checks shapes, alignment, masking, and centring, and that
   pumping before the pumping record (1990-2002) is the well's training mean, not 0; verifies
   real v5 default fingerprints for arms A–D match pre-T103 reference values.
8. Defaults unchanged (R4 prep): initial state_dict, 3+2-epoch losses, predictions, saved
   outputs and run_fingerprint match pre-T103 reference values bit for bit; config.json omits
   default R4 keys and records non-default ones; args_from_config fills missing R4 keys with the
   main model's defaults.
9. Each R4 option changes what it should and nothing else: recharge_channels=local,
   canal_series=plain, recharge_model=linear, kernels=single, encoder=none, imputed_pumping=asis,
   --irrigated-share (set B +1 col, arm A unchanged, training-window isolation, missing flag),
   --canal-sign free, plus rung-2 replay.
10. Finite-difference sign test passes with 0 violations for ladder rungs 2–6.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch_geometric.data import HeteroData

from src.models import hybrid_gnn as H
from src.models import response as R
from src.models.lstm import save_seed, save_seed_model, write_config
from src.models.manifest import load_checkpoint


# ---------------------------------------------------------------------------
# Toy fixtures
# ---------------------------------------------------------------------------

def _toy_graph(n_wells=4, seed=0):
    """Small static HeteroData with wells, facilities, weather cells, gauges, and canals."""
    rng = np.random.default_rng(seed)
    data = HeteroData()
    data["well"].x = torch.from_numpy(rng.normal(0.0, 1.0, (n_wells, 6)).astype(np.float32))
    data["facility"].x = torch.from_numpy(rng.normal(0.0, 1.0, (3, 4)).astype(np.float32))
    data["weather_cell"].x = torch.from_numpy(rng.normal(0.0, 1.0, (2, 3)).astype(np.float32))
    data["gauge"].x = torch.from_numpy(rng.normal(0.0, 1.0, (2, 1)).astype(np.float32))
    data["canal"].x = torch.from_numpy(rng.normal(0.0, 1.0, (1, 1)).astype(np.float32))

    # Edges (forward + reverse, matching hetero_graph.py convention)
    edge_specs = [
        ("weather_cell", "recharge", "well", [[0, 1, 0, 1][:n_wells], list(range(n_wells))]),
        ("facility", "pumping", "well", [[0, 1, 2, 0][:n_wells], list(range(n_wells))]),
        ("gauge", "river", "well", [[0, 1, 0, 1][:n_wells], list(range(n_wells))]),
        ("canal", "canal", "well", [[0] * n_wells, list(range(n_wells))]),
        ("well", "well_link", "well", [[0, 1], [1, 0]] if n_wells >= 2 else [[0], [0]]),
    ]
    for st, rel, dt, ei_list in edge_specs:
        ei = torch.tensor(ei_list, dtype=torch.long)
        ea = torch.from_numpy(rng.uniform(0.1, 1.0, (ei.shape[1], 5)).astype(np.float32))
        data[(st, rel, dt)].edge_index = ei
        data[(st, rel, dt)].edge_attr = ea
        data[(dt, f"rev_{rel}", st)].edge_index = ei.flip(0).contiguous()
        data[(dt, f"rev_{rel}", st)].edge_attr = ea.clone()
    return data


def _toy_stresses(N=4, T=48, K=24, seed=0):
    """Positive toy stresses (N, T + K - 1) in HybridGNN's expected units."""
    rng = np.random.default_rng(seed)
    L = T + K - 1
    X = {}
    for ch in H.RECHARGE_CHANNELS:
        # Include dry weeks (rain = 0) and storms (mm/week) to hit all bucket regimes.
        rain = np.where(rng.random((N, L)) < 0.3, 0.0, rng.gamma(0.6, 20.0, (N, L)))
        etp = 2.0 + rng.gamma(2.0, 12.0, (N, L))
        X[f"rain_{ch}"] = rain.astype(np.float32)
        X[f"ETP_{ch}"] = etp.astype(np.float32)
    X["pump_gw"] = rng.gamma(2.0, 0.4, (N, L)).astype(np.float32)
    X["pump_un"] = rng.gamma(2.0, 0.3, (N, L)).astype(np.float32)
    riv = (0.5 + rng.random((N, L))).astype(np.float32)
    can = rng.gamma(1.5, 0.4, (N, L)).astype(np.float32)
    # Well 0 and 2 are river_c; well 1 and 3 are free river.
    # Well 0 is canal_c; wells 1..3 are free canal.
    river_c_mask = np.array([i % 2 == 0 for i in range(N)], dtype=bool)
    canal_c_mask = np.array([i == 0 for i in range(N)], dtype=bool)
    X["river_c"] = np.where(river_c_mask[:, None], riv, 0.0).astype(np.float32)
    X["river"] = np.where(river_c_mask[:, None], 0.0, riv).astype(np.float32)
    X["canal_c"] = np.where(canal_c_mask[:, None], can, 0.0).astype(np.float32)
    X["canal"] = np.where(canal_c_mask[:, None], 0.0, can).astype(np.float32)
    return X, river_c_mask, canal_c_mask


def _to_torch(X):
    return {k: torch.from_numpy(v.copy()) for k, v in X.items()}


def _randomise_net(net, seed=7, spread=2.0):
    """Randomise group means, encoder output head (when present), delta, and residual MLP weights."""
    g = torch.Generator().manual_seed(seed)
    with torch.no_grad():
        net.theta_group.normal_(0.0, spread, generator=g)
        if net.encoder is not None:
            net.encoder.head.weight.normal_(0.0, 0.5, generator=g)
            net.encoder.head.bias.normal_(0.0, 0.3, generator=g)
        if net.delta is not None:
            net.delta.normal_(0.0, spread * 0.5, generator=g)
        if net.residual_mlp is not None:
            for p in net.residual_mlp.parameters():
                p.normal_(0.0, 0.8, generator=g)


def _graph_to_dtype(graph, dtype):
    """Copy a HeteroData casting only floating tensors (x, edge_attr) to `dtype`."""
    g = graph.clone()
    for nt in g.node_types:
        g[nt].x = g[nt].x.to(dtype)
    for et in g.edge_types:
        g[et].edge_attr = g[et].edge_attr.to(dtype)
    return g


# ---------------------------------------------------------------------------
# 1. Finite-difference sign test (plan v3 §7)
# ---------------------------------------------------------------------------

def test_finite_difference_signs():
    torch.manual_seed(10)
    N, T, K = 4, 48, 24
    L = T + K - 1
    weeks = pd.date_range("2010-01-03", periods=T, freq="W-SUN")
    graph = _toy_graph(N, seed=11)
    X_np, river_c_mask, canal_c_mask = _toy_stresses(N, T, K, seed=12)
    sd = np.linspace(0.4, 2.0, N).astype(np.float32)

    # All channels active where their slot applies; leave one well (well 3) without leakage to also
    # test inactive channel invariance inside the same model.
    ch_mask = np.ones((N, H.N_CHANNELS), dtype=bool)
    ch_mask[:, H.CHANNELS.index("river_c")] = river_c_mask
    ch_mask[:, H.CHANNELS.index("river")] = ~river_c_mask
    ch_mask[:, H.CHANNELS.index("canal_c")] = canal_c_mask
    ch_mask[:, H.CHANNELS.index("canal")] = ~canal_c_mask
    ch_mask[3, H.CHANNELS.index("recharge_leakage")] = False

    res_basis = R.seasonal_basis(weeks, harmonics=H.RESIDUAL_HARMONICS)
    res_bound = H.RESIDUAL_BOUND_SD * sd
    net = H.HybridGNN(
        graph_data=graph,
        group_of=np.arange(N) % 2,
        n_groups=2,
        gain_scale=sd,
        channel_mask=ch_mask,
        stage="B",
        signs="gate3",
        kernel_weeks=K,
        residual="bounded",
        residual_basis=res_basis,
        residual_bound=res_bound,
    )
    _randomise_net(net, seed=13, spread=2.0)
    # Run the 200-perturbation-per-stress finite-difference check in float64 (tol = 1e-9, matching
    # tests/test_bucket.py) to separate exact sign monotonicity from float32 FFT rounding noise.
    net = net.double()
    net.graph_data = _graph_to_dtype(graph, torch.float64)
    net.eval()

    # Check slow kernel shape bound n_slow >= 1 and residual bound |rho| <= 0.2 * sd.
    with torch.no_grad():
        params = net.parameters_physical()
        assert float(params.n_slow.min()) >= 1.0, f"n_slow < 1: {params.n_slow.min()}"
        res = net.residual()
        assert res is not None and float(res.abs().max()) > 1e-3, "residual must be active and non-zero"
        assert (res.abs() <= torch.from_numpy(res_bound.astype(np.float64))[:, None] + 1e-12).all()

    X_base = {k: torch.from_numpy(v.astype(np.float64)) for k, v in X_np.items()}
    obs_mask = torch.zeros((N, T), dtype=torch.bool)
    obs_mask[:, :30] = True
    centres_before = net.estimate_centres(X_base, obs_mask)

    with torch.no_grad():
        y_base = net(X_base).numpy()

    rng = np.random.default_rng(14)
    n_perturb = 200
    tol = 1e-9

    # Every signed stress channel: (label, X_key, expected_sign, affected_wells_slice, delta_range)
    specs = [
        ("rain_local", "rain_recharge_local", +1.0, np.arange(N), (0.5, 40.0)),
        ("rain_regional", "rain_recharge_regional", +1.0, np.arange(N), (0.5, 40.0)),
        ("rain_leakage", "rain_recharge_leakage", +1.0, np.array([0, 1, 2]), (0.5, 40.0)),
        ("ETP_local", "ETP_recharge_local", -1.0, np.arange(N), (0.5, 25.0)),
        ("ETP_regional", "ETP_recharge_regional", -1.0, np.arange(N), (0.5, 25.0)),
        ("ETP_leakage", "ETP_recharge_leakage", -1.0, np.array([0, 1, 2]), (0.5, 25.0)),
        ("pumping", "pump_gw", -1.0, np.arange(N), (0.1, 3.0)),
        ("pumping_unattributed", "pump_un", -1.0, np.arange(N), (0.1, 3.0)),
        ("river_c", "river_c", +1.0, np.where(river_c_mask)[0], (0.1, 3.0)),
        ("canal_c", "canal_c", +1.0, np.where(canal_c_mask)[0], (0.1, 3.0)),
    ]

    counts = {}
    worst_margin = float("inf")
    for label, key, sign, wells_idx, (lo, hi) in specs:
        violations = 0
        any_effect = False
        for _ in range(n_perturb):
            t0 = int(rng.integers(0, L))
            delta_val = float(rng.uniform(lo, hi))
            X_pert = {k: v.clone() for k, v in X_base.items()}
            X_pert[key][:, t0] += delta_val
            with torch.no_grad():
                y_pert = net(X_pert).numpy()
            dy = y_pert[wells_idx] - y_base[wells_idx]
            signed = sign * dy
            worst_margin = min(worst_margin, float(signed.min()))
            if float(signed.min()) < -tol:
                violations += 1
            if float(signed.max()) > 1e-7:
                any_effect = True
            # Inactive well 3 for leakage must stay completely unaffected.
            if key.endswith("leakage"):
                assert float(np.abs(y_pert[3] - y_base[3]).max()) == 0.0
        assert violations == 0, f"{label}: {violations}/{n_perturb} sign violations"
        assert any_effect, f"{label}: perturbations produced zero effect"
        counts[label] = (violations, n_perturb)

    # Centres buffer must remain untouched across all counterfactual passes.
    assert torch.equal(net.centres, centres_before)

    # Free river and free canal channels may have negative gains and lower y_hat.
    with torch.no_grad():
        net.theta_group[:, H.CHANNELS.index("river")] = -2.0
        net.delta[:, H.CHANNELS.index("river")] = 0.0
        net.encoder.head.weight[H.CHANNELS.index("river")] = 0.0
        net.encoder.head.bias[H.CHANNELS.index("river")] = 0.0
        y_b2 = net(X_base).numpy()
        X_r = {k: v.clone() for k, v in X_base.items()}
        X_r["river"][:, K:] += 2.0
        y_r2 = net(X_r).numpy()
        assert float((y_r2[~river_c_mask] - y_b2[~river_c_mask]).min()) < -1e-4

    summary = ", ".join(f"{k}={v}/{n}" for k, (v, n) in counts.items())
    print(f"  1. finite-difference signs (residual ON, centres fixed, n_slow>=1): "
          f"0 violations across {len(specs) * n_perturb} perturbations [{summary}]; "
          f"worst signed delta {worst_margin:+.2e}")


# ---------------------------------------------------------------------------
# 2. Centring (observed forcing & held-out well)
# ---------------------------------------------------------------------------

def test_centring():
    torch.manual_seed(20)
    N, T, K = 4, 60, 24
    graph = _toy_graph(N, seed=21)
    X_np, river_c_mask, canal_c_mask = _toy_stresses(N, T, K, seed=22)
    sd = np.array([0.5, 1.0, 1.5, 0.8], dtype=np.float32)

    # Well 3 is held out (LWO: train_well_mask[3] = False) and also lacks recharge_leakage & canal.
    train_well_mask = np.array([True, True, True, False], dtype=bool)
    ch_mask = np.ones((N, H.N_CHANNELS), dtype=bool)
    ch_mask[:, H.CHANNELS.index("river_c")] = river_c_mask
    ch_mask[:, H.CHANNELS.index("river")] = ~river_c_mask
    ch_mask[:, H.CHANNELS.index("canal_c")] = canal_c_mask
    ch_mask[:, H.CHANNELS.index("canal")] = ~canal_c_mask
    ch_mask[3, H.CHANNELS.index("recharge_leakage")] = False
    ch_mask[3, H.CHANNELS.index("canal")] = False

    net = H.HybridGNN(
        graph_data=graph,
        group_of=np.array([0, 0, 1, 1]),
        n_groups=2,
        gain_scale=sd,
        channel_mask=ch_mask,
        stage="B",
        signs="gate3",
        kernel_weeks=K,
        train_well_mask=train_well_mask,
    )
    _randomise_net(net, seed=23, spread=1.0)
    # Zero out held-out well's raw delta explicitly (as during training); effective_delta is 0 anyway.
    with torch.no_grad():
        net.delta[3].zero_()
    net.eval()

    # Verify there is no free intercept parameter.
    param_names = set(dict(net.named_parameters()).keys())
    assert "d" not in param_names and "intercept" not in param_names

    # Different observed-training masks per well (with gaps).
    rng = np.random.default_rng(24)
    obs_mask = torch.zeros((N, T), dtype=torch.bool)
    for i in range(N):
        obs_mask[i, :40] = torch.from_numpy(rng.random(40) > 0.2)
        obs_mask[i, 0] = True

    X_obs = _to_torch(X_np)
    net.estimate_centres(X_obs, obs_mask)

    with torch.no_grad():
        c = net.contributions(X_obs)
        yhat = net(X_obs)

    # Inactive channels (including inactive recharge_leakage despite s0 = s_max/2) must be identically 0.
    leak_idx = H.CHANNELS.index("recharge_leakage")
    can_idx = H.CHANNELS.index("canal")
    assert float(c[3, leak_idx].abs().max()) == 0.0
    assert float(net.centres[3, leak_idx].abs()) == 0.0
    assert float(c[3, can_idx].abs().max()) == 0.0
    assert float(net.centres[3, can_idx].abs()) == 0.0

    # Mean of y_hat over each well's observed training weeks is 0 (< 1e-6), including held-out well 3.
    max_mean_err = 0.0
    for i in range(N):
        m_i = float(yhat[i, obs_mask[i]].mean().item())
        max_mean_err = max(max_mean_err, abs(m_i))
        assert abs(m_i) < 1e-6, f"well {i} (held_out={not train_well_mask[i]}): mean={m_i}"

    # Counterfactual forward pass must NOT modify stored centres.
    saved_centres = net.centres.clone()
    X_cf = {k: v.clone() for k, v in X_obs.items()}
    X_cf["rain_recharge_local"] += 15.0
    with torch.no_grad():
        y_cf = net(X_cf)
    assert torch.equal(net.centres, saved_centres)
    assert float((y_cf - yhat).mean()) > 0.0

    print(f"  2. centring: max |mean_train(y_hat)| = {max_mean_err:.2e} (< 1e-6) across trained and "
          f"held-out wells; counterfactual keeps centres fixed; inactive recharge bucket = 0")


# ---------------------------------------------------------------------------
# 3. Pumping reliability (pre-2012 detached pumping parameters)
# ---------------------------------------------------------------------------

def test_pumping_reliability():
    torch.manual_seed(30)
    assert H.RELIABLE_PUMPING_FROM == "2012-01-01"
    N, K = 3, 16
    weeks = pd.date_range("2010-01-03", "2013-12-29", freq="W-SUN")
    T = len(weeks)
    reliable_mask = torch.from_numpy(np.asarray(weeks >= pd.Timestamp(H.RELIABLE_PUMPING_FROM), dtype=bool))
    assert (~reliable_mask).any() and reliable_mask.any()

    graph = _toy_graph(N, seed=31)
    X_np, _, _ = _toy_stresses(N, T, K, seed=32)
    X_t = _to_torch(X_np)
    rng = np.random.default_rng(33)
    y_target = torch.from_numpy(rng.normal(0.0, 1.0, (N, T)).astype(np.float32))
    obs_train = torch.ones((N, T), dtype=torch.bool)

    net = H.HybridGNN(
        graph_data=graph,
        group_of=np.zeros(N, dtype=np.int64),
        n_groups=1,
        gain_scale=np.ones(N, dtype=np.float32),
        stage="B",
        signs="gate3",
        kernel_weeks=K,
        dropout=0.0,
    )
    _randomise_net(net, seed=34, spread=0.5)
    net.train()

    # 3a. Loss strictly on pre-2012 weeks: pumping gain & kernel gradients MUST be exactly 0;
    # recharge gain gradient MUST be non-zero.
    pred, _, _, _ = net.training_forward(X_t, obs_train, reliable_mask)
    pre_w = (~reliable_mask).to(torch.float32)[None, :]
    loss_pre = (pre_w * (pred - y_target) ** 2).mean()
    net.zero_grad()
    loss_pre.backward()

    p_idx = H.CHANNELS.index("pumping")
    pu_idx = H.CHANNELS.index("pumping_unattributed")
    rl_idx = H.CHANNELS.index("recharge_local")

    def _kernel_slice(ch_idx):
        s = H.N_CHANNELS + ch_idx * H.N_KERNEL_PARAMS
        return slice(s, s + H.N_KERNEL_PARAMS)

    for pname, param in (("theta_group", net.theta_group), ("delta", net.delta)):
        assert param.grad is not None
        assert float(param.grad[:, p_idx].abs().max()) == 0.0, f"{pname} pumping gain grad != 0"
        assert float(param.grad[:, pu_idx].abs().max()) == 0.0, f"{pname} pump_un gain grad != 0"
        assert float(param.grad[:, _kernel_slice(p_idx)].abs().max()) == 0.0, f"{pname} pumping kernel grad != 0"
        assert float(param.grad[:, _kernel_slice(pu_idx)].abs().max()) == 0.0, f"{pname} pump_un kernel grad != 0"
        assert float(param.grad[:, rl_idx].abs().max()) > 1e-6, f"{pname} recharge gain grad unexpectedly 0"

    pre_rch_grad = float(net.theta_group.grad[:, rl_idx].abs().max())

    # 3b. Loss on post-2012 weeks: pumping gain gradient MUST be non-zero.
    pred2, _, _, _ = net.training_forward(X_t, obs_train, reliable_mask)
    post_w = reliable_mask.to(torch.float32)[None, :]
    loss_post = (post_w * (pred2 - y_target) ** 2).mean()
    net.zero_grad()
    loss_post.backward()
    post_pump_grad = float(net.theta_group.grad[:, p_idx].abs().max())
    post_pu_grad = float(net.theta_group.grad[:, pu_idx].abs().max())
    assert post_pump_grad > 1e-6 and post_pu_grad > 1e-6

    # 3c. No path from imputed pumping to a pumping parameter (docs/v5_bugs_to_fix.md item 1). A probe
    # loss that is linear in the predictions on declared weeks has a gradient that depends on imputed
    # pumping only through gradient paths (no residual-value effect): multiplying every imputed
    # pumping week (warm-up and pre-2012) by 100 must leave the pumping gradients unchanged. The first
    # version leaked through the training-mean centres and through the kernel's memory after 2012.
    net64 = net.double()
    net64.graph_data = _graph_to_dtype(graph, torch.float64)
    probe = torch.from_numpy(rng.normal(0.0, 1.0, (N, T))) * reliable_mask.to(torch.float64)[None, :]
    first = int(np.argmax(reliable_mask.numpy()))

    def _probe_grads(scale):
        X = {k: torch.from_numpy(v.astype(np.float64)) for k, v in X_np.items()}
        for key in ("pump_gw", "pump_un"):
            X[key] = X[key].clone()
            X[key][:, : K - 1 + first] *= scale
        net64.zero_grad()
        pred_p, _, _, _ = net64.training_forward(X, obs_train, reliable_mask)
        (probe * pred_p).sum().backward()
        grads = {}
        for pname, param in (("theta_group", net64.theta_group), ("delta", net64.delta)):
            for ch_idx in (p_idx, pu_idx):
                grads[(pname, ch_idx, "gain")] = param.grad[:, ch_idx].clone()
                grads[(pname, ch_idx, "kernel")] = param.grad[:, _kernel_slice(ch_idx)].clone()
        enc_grad = torch.cat([q.grad.reshape(-1) for q in net64.encoder.head.parameters()])
        return grads, enc_grad, pred_p.detach()

    g1, enc1, pred1 = _probe_grads(1.0)
    g100, enc100, pred100 = _probe_grads(100.0)
    leak = max(float((g1[k] - g100[k]).abs().max()) for k in g1)
    size = max(float(g1[k].abs().max()) for k in g1)
    assert size > 1e-6, "declared pumping must still train the pumping parameters"
    assert leak <= 1e-10 * max(1.0, size), f"imputed pumping reaches a pumping parameter: {leak:.3e}"
    assert float((pred1 - pred100).abs().max()) > 1e-3, "the imputed values must still enter the predictions"

    # 3d. Values unchanged: the training pass equals the inference pass (centres from estimate_centres).
    X64 = {k: torch.from_numpy(v.astype(np.float64)) for k, v in X_np.items()}
    with torch.no_grad():
        pred_train, _, _, _ = net64.training_forward(X64, obs_train, reliable_mask)
        net64.estimate_centres(X64, obs_train)
        pred_inf = net64(X64)
    value_err = float((pred_train - pred_inf).abs().max())
    assert value_err < 1e-9, value_err

    # 3e. Declared facility-years (Assil, 2026-11-26): the declared part comes from the routed arrays
    # (pump_gw_decl, pump_un_decl), not from a date. Well 0: everything from 2012 declared; well 1: nothing
    # declared before mid-2013 (a back-filled borehole); well 2: 85 % declared from 2012. Scaling only the
    # imputed part (total - declared) by 100 must leave the pumping gradients unchanged, and a loss on
    # well 1's weeks before its first declared week must give its delta no pumping gradient.
    L = T + K - 1
    stress_weeks = pd.date_range(end=weeks[-1], periods=L, freq="W-SUN")
    share = np.zeros((N, L))
    share[0, stress_weeks >= pd.Timestamp("2012-01-01")] = 1.0
    share[1, stress_weeks >= pd.Timestamp("2013-06-30")] = 1.0
    share[2, stress_weeks >= pd.Timestamp("2012-01-01")] = 0.85

    def _with_declared(scale_imputed):
        X = {k: torch.from_numpy(v.astype(np.float64)) for k, v in X_np.items()}
        for key in ("pump_gw", "pump_un"):
            decl = X[key] * torch.from_numpy(share)
            X[key] = decl + (X[key] - decl) * scale_imputed
            X[f"{key}_decl"] = decl
        return X

    def _grads(X, loss_fn):
        net64.zero_grad()
        pred_d, _, _, _ = net64.training_forward(X, obs_train, reliable_mask)
        loss_fn(pred_d).backward()
        return {(pn, ch, kind): prm.grad[:, sl].clone()
                for pn, prm in (("theta_group", net64.theta_group), ("delta", net64.delta))
                for ch in (p_idx, pu_idx)
                for kind, sl in (("gain", slice(ch, ch + 1)), ("kernel", _kernel_slice(ch)))}, pred_d.detach()

    probe_loss = lambda pr: (probe * pr).sum()  # noqa: E731
    gd1, pd1 = _grads(_with_declared(1.0), probe_loss)
    gd100, pd100 = _grads(_with_declared(100.0), probe_loss)
    leak_d = max(float((gd1[k] - gd100[k]).abs().max()) for k in gd1)
    size_d = max(float(gd1[k].abs().max()) for k in gd1)
    assert size_d > 1e-6 and leak_d <= 1e-10 * max(1.0, size_d), (leak_d, size_d)
    assert float((pd1 - pd100).abs().max()) > 1e-3
    first_1 = int(np.argmax(np.asarray(weeks >= pd.Timestamp("2013-06-30"))))
    well1_pre = torch.zeros((N, T), dtype=torch.float64)
    well1_pre[1, :first_1] = 1.0
    g_pre, _ = _grads(_with_declared(1.0), lambda pr: (well1_pre * (pr - y_target.double()) ** 2).sum())
    pre_1 = max(float(g_pre[("delta", ch, kind)][1].abs().max())
                for ch in (p_idx, pu_idx) for kind in ("gain", "kernel"))
    assert pre_1 == 0.0, f"well 1's imputed weeks moved its pumping parameters: {pre_1}"
    with torch.no_grad():
        Xd = _with_declared(1.0)
        pred_tr, _, _, _ = net64.training_forward(Xd, obs_train, reliable_mask)
        net64.estimate_centres(Xd, obs_train)
        value_err_d = float((pred_tr - net64(Xd)).abs().max())
    assert value_err_d < 1e-9, value_err_d

    print(f"  3. pumping reliability ({H.RELIABLE_PUMPING_FROM}): pre-2012 pumping & pump_un gain/kernel "
          f"grads = 0.0 exactly, recharge grad = {pre_rch_grad:.3e}; post-2012 pumping grad = {post_pump_grad:.3e}; "
          f"imputed pumping x100 moves no pumping gradient (max change {leak:.1e} vs size {size:.2e}); "
          f"training values = inference values ({value_err:.1e}); declared facility-years: imputed part x100 "
          f"moves none ({leak_d:.1e} vs {size_d:.2e}), a back-filled well's early weeks give its delta "
          f"pumping grad {pre_1:.1f}, values {value_err_d:.1e}")


# ---------------------------------------------------------------------------
# 4 & 6. Stage A vs Stage B held-out delta + 5-step 3-well toy fit + CLI guard + RQ2 soft
# ---------------------------------------------------------------------------

def test_flat_imputed_pumping():
    """Plan v3 §3.6, amended 2026-11-28 (Assil): imputed facility-years train flat, with ordinary gradients."""
    N, T, K = 3, 120, 16
    weeks = pd.date_range("2010-01-03", periods=T, freq="W-SUN")
    X_np, river_c_mask, canal_c_mask = _toy_stresses(N, T, K, seed=51)
    L = T + K - 1
    all_weeks = (weeks[0] - pd.to_timedelta(7 * np.arange(K - 1, 0, -1), unit="D")).append(weeks)
    years = all_weeks.year.to_numpy()
    # Well 0 declares everything from 2012; well 1 declares 70 % from 2011 (a back-filled facility beside
    # declared ones); well 2 declares nothing (every facility-year imputed).
    share = np.zeros((N, L))
    share[0, years >= 2012] = 1.0
    share[1, years >= 2011] = 0.7
    for key in ("pump_gw", "pump_un"):
        X_np[f"{key}_decl"] = (X_np[key].astype(np.float64) * share).astype(np.float32)

    flat = H.flat_imputed_pumping(X_np, weeks)
    assert not any(k.endswith("_decl") for k in flat), "the training inputs must carry no declared arrays"
    for key in ("pump_gw", "pump_un"):
        tot, dec, fl = (np.asarray(a, dtype=np.float64) for a in (X_np[key], X_np[f"{key}_decl"], flat[key]))
        for year in np.unique(years):
            cols = years == year
            assert np.allclose(fl[:, cols].sum(1), tot[:, cols].sum(1), rtol=1e-5), (key, year)
            imp = fl[:, cols] - dec[:, cols]
            assert np.allclose(imp, imp[:, :1], atol=1e-5), f"imputed part not flat in {year} ({key})"
        assert np.allclose(fl[0, years >= 2012], tot[0, years >= 2012]), "declared weeks must be unchanged"
        assert not np.allclose(fl[2], tot[2]), "an all-imputed well must lose its within-year shape"
    for k, v in X_np.items():
        if k not in ("pump_gw", "pump_un") and not k.endswith("_decl"):
            assert np.array_equal(flat[k], v), f"{k} must be unchanged"

    # Reshuffling the imputed volumes inside each year changes nothing that training sees.
    rng = np.random.default_rng(52)
    X_shuf = {k: v.copy() for k, v in X_np.items()}
    for key in ("pump_gw", "pump_un"):
        imp = X_np[key] - X_np[f"{key}_decl"]
        for year in np.unique(years):
            cols = np.flatnonzero(years == year)
            X_shuf[key][:, cols] = X_np[f"{key}_decl"][:, cols] + imp[:, rng.permutation(cols)]
    flat_shuf = H.flat_imputed_pumping(X_shuf, weeks)
    for key in ("pump_gw", "pump_un"):
        assert np.allclose(flat_shuf[key], flat[key], atol=1e-5), key

    # Without declared arrays the weeks before RELIABLE_PUMPING_FROM count as imputed; with no cut, nothing moves.
    X_nodecl = {k: v for k, v in X_np.items() if not k.endswith("_decl")}
    f_cut = H.flat_imputed_pumping(X_nodecl, weeks)
    post = np.asarray(all_weeks >= pd.Timestamp(H.RELIABLE_PUMPING_FROM))
    assert np.array_equal(f_cut["pump_gw"][:, post], X_nodecl["pump_gw"][:, post])
    for year in np.unique(years[~post]):
        cols = years == year
        assert np.allclose(f_cut["pump_gw"][:, cols], f_cut["pump_gw"][:, cols][:, :1], atol=1e-6), year
    f_none = H.flat_imputed_pumping(X_nodecl, weeks, reliable_from=None)
    assert all(np.array_equal(f_none[k], X_nodecl[k]) for k in X_nodecl)

    # "flat" training = ordinary training on the flat inputs: the same loss at every step as a "hidden" run
    # given those inputs with nothing to hide (no declared arrays, no cut). The monitor sees every step.
    graph = _toy_graph(N, seed=53)
    ch_mask = np.ones((N, H.N_CHANNELS), dtype=bool)
    ch_mask[:, H.CHANNELS.index("river_c")] = river_c_mask
    ch_mask[:, H.CHANNELS.index("river")] = ~river_c_mask
    ch_mask[:, H.CHANNELS.index("canal_c")] = canal_c_mask
    ch_mask[:, H.CHANNELS.index("canal")] = ~canal_c_mask
    head = np.cumsum(rng.normal(0.0, 0.1, (N, T)), axis=1)
    n_train = 90
    split = np.array(["train"] * n_train + ["validation"] * (T - n_train))[None, :].repeat(N, axis=0)
    mu = head[:, :n_train].mean(axis=1, keepdims=True).repeat(T, axis=1)
    sd = np.maximum(head[:, :n_train].std(axis=1, keepdims=True), 0.1).repeat(T, axis=1)
    toy = {
        "codes": [f"w{i}" for i in range(N)], "weeks": weeks.to_numpy(), "X": X_np, "head": head,
        "mu": mu, "sd": sd, "split": split, "core": np.ones((N, T), dtype=bool), "groups": ["g0"],
        "group_of": np.zeros(N, dtype=np.int64), "channel_mask": ch_mask,
        "river_c_mask": river_c_mask, "canal_c_mask": canal_c_mask,
    }
    calls = []
    fit = dict(seed=0, graph_data=graph, epochs=4, epochs_b=2, lr=1e-2, lam_shape=0.05, lam_gain=0.01,
               lam_delta=0.05, kernel_weeks=K, dropout=0.0, device="cpu", verbose=False)
    _, _, _, losses_flat = H.train_seed(data=toy, imputed_pumping="flat",
                                        monitor=lambda phase, step, loss, net: calls.append((phase, step, loss)),
                                        **fit)
    toy_flat = dict(toy, X=flat)
    _, _, _, losses_plain = H.train_seed(data=toy_flat, imputed_pumping="hidden", reliable_from=None, **fit)
    assert losses_flat == losses_plain, (losses_flat, losses_plain)
    assert [c[0] for c in calls] == ["A"] * 4 + ["B"] * 2 and [c[2] for c in calls] == losses_flat
    _, _, _, losses_hidden = H.train_seed(data=toy, imputed_pumping="hidden", **fit)
    assert losses_hidden != losses_flat, "the two modes must train differently on imputed pumping"
    try:
        H.train_seed(data=toy, imputed_pumping="zero", **fit)
    except ValueError as err:
        assert "imputed_pumping" in str(err)
    else:
        raise AssertionError("an unknown imputed_pumping mode must be refused")
    # Configs saved before the amendment trained "hidden"; the CLI default is "flat".
    assert H.args_from_config({}).imputed_pumping == "hidden"
    assert H.build_parser().parse_args([]).imputed_pumping == "flat"
    print("  3f. flat imputed pumping (amendment 2026-11-28): annual totals kept, imputed part flat in every "
          "year, declared weeks and other inputs unchanged, within-year reshuffles invisible; training = "
          "ordinary gradients on the flat inputs (losses identical); monitor sees every step; old configs = hidden")


def test_stages_tiny_fit_and_guards():
    N, T, K = 3, 60, 16
    weeks = pd.date_range("2011-01-02", periods=T, freq="W-SUN")
    graph = _toy_graph(N, seed=41)
    X_np, river_c_mask, canal_c_mask = _toy_stresses(N, T, K, seed=42)
    ch_mask = np.ones((N, H.N_CHANNELS), dtype=bool)
    ch_mask[:, H.CHANNELS.index("river_c")] = river_c_mask
    ch_mask[:, H.CHANNELS.index("river")] = ~river_c_mask
    ch_mask[:, H.CHANNELS.index("canal_c")] = canal_c_mask
    ch_mask[:, H.CHANNELS.index("canal")] = ~canal_c_mask

    # 4a. Stage A has NO delta parameter at all.
    net_a = H.HybridGNN(
        graph_data=graph,
        group_of=np.zeros(N, dtype=np.int64),
        n_groups=1,
        gain_scale=np.ones(N, dtype=np.float32),
        channel_mask=ch_mask,
        stage="A",
        kernel_weeks=K,
    )
    assert net_a.delta is None
    assert "delta" not in dict(net_a.named_parameters())
    assert float(net_a.delta_penalty().item()) == 0.0

    # 4b & 6a. ONE tiny fit: 5 optimisation steps on a 3-well toy problem (stage B, well 2 held out).
    rng = np.random.default_rng(43)
    # Build synthetic target heads from a ground-truth HybridGNN (no training needed for truth).
    truth = H.HybridGNN(
        graph_data=graph,
        group_of=np.zeros(N, dtype=np.int64),
        n_groups=1,
        gain_scale=np.ones(N, dtype=np.float32),
        channel_mask=ch_mask,
        stage="A",
        kernel_weeks=K,
    )
    _randomise_net(truth, seed=44, spread=1.0)
    truth.eval()
    obs_tr = torch.zeros((N, T), dtype=torch.bool)
    obs_tr[:, :45] = True
    truth.estimate_centres(_to_torch(X_np), obs_tr)
    with torch.no_grad():
        head = truth(_to_torch(X_np)).numpy() + rng.normal(0.0, 0.05, (N, T)).astype(np.float32)

    split = np.array(["train"] * 45 + ["validation"] * (T - 45))[None, :].repeat(N, axis=0)
    mu = head[:, :45].mean(axis=1, keepdims=True).repeat(T, axis=1)
    sd = np.maximum(head[:, :45].std(axis=1, keepdims=True), 0.1).repeat(T, axis=1)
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
    keep_wells = np.array([True, True, False], dtype=bool)
    train_mask = (split == "train") & keep_wells[:, None]

    fit_kwargs = dict(
        seed=0,
        data=toy_data,
        graph_data=graph,
        epochs=5,
        lr=1e-2,
        lam_shape=0.05,
        lam_gain=0.01,
        lam_delta=0.05,
        signs="gate3",
        kernel_weeks=K,
        dropout=0.0,
        train_mask=train_mask,
        keep_wells=keep_wells,
        device="cpu",
        verbose=False,
    )
    state_out = {}
    net_b, _, n_ep, losses = H.train_seed(stage="B", epochs_b=5, state_out=state_out, **fit_kwargs)
    assert n_ep == 10 and len(losses) == 10, (n_ep, len(losses))
    assert losses[-1] < losses[0], f"loss did not decrease over 5 + 5 steps: {losses}"
    assert losses[-1] <= losses[4] + 1e-6, f"the delta-only refinement raised the loss: {losses}"

    # Stage B checks: delta exists; trained wells moved; held-out well 2 stayed identically 0.
    assert "delta" in dict(net_b.named_parameters())
    assert float(net_b.delta[:2].detach().abs().max()) > 1e-4, "trained wells' delta should update"
    assert torch.equal(net_b.delta[2], torch.zeros_like(net_b.delta[2])), "held-out delta must stay 0"
    assert torch.equal(net_b.effective_delta()[2], torch.zeros_like(net_b.delta[2]))

    # 4c. Stage B refines stage A (docs/v5_bugs_to_fix.md item 4): its first phase is exactly a stage-A
    # fit, and the refinement changes only delta. So every parameter but delta equals a stage-A run's
    # bit for bit, and the held-out well's predictions are exactly stage A's.
    net_a_fit, _, n_ep_a, losses_a = H.train_seed(stage="A", **fit_kwargs)
    assert n_ep_a == 5 and losses_a == losses[:5], "stage B's first phase must be the stage-A fit"
    params_a = dict(net_a_fit.named_parameters())
    for name, param in net_b.named_parameters():
        if name != "delta":
            assert torch.equal(param, params_a[name]), f"stage B changed {name}"
    X_toy = _to_torch(X_np)
    with torch.no_grad():
        y_a, y_b = net_a_fit(X_toy).numpy(), net_b(X_toy).numpy()
    held_diff = float(np.abs(y_a[2] - y_b[2]).max())
    assert held_diff < 1e-6, f"held-out well differs from stage A: {held_diff}"
    assert float(np.abs(y_a[:2] - y_b[:2]).max()) > 1e-6, "the refinement must move the trained wells"

    # Held-out well centring after train_seed (eval mode): mean over its observed training weeks == 0.
    with torch.no_grad():
        y_after = net_b(_to_torch(X_np)).numpy()
    held_mean = float(y_after[2, :45].mean())
    assert abs(held_mean) < 1e-6, f"held-out well mean after train_seed = {held_mean}"

    # 6b. RQ2 --signs none and --soft penalty check (no fitting).
    net_none = H.HybridGNN(
        graph_data=graph,
        group_of=np.zeros(N, dtype=np.int64),
        n_groups=1,
        gain_scale=sd[:, 0],
        channel_mask=ch_mask,
        stage="B",
        signs="none",
        sign_ref="gate3",
        kernel_weeks=K,
    )
    raw_g = torch.tensor(
        [[-0.3, 0.2, 0.1, 0.4, -0.2, 0.5, -0.1, 0.2, -0.3],
         [0.3, 0.2, 0.1, -0.4, -0.2, 0.5, -0.1, 0.2, -0.3],
         [0.3, 0.2, 0.1, -0.4, 0.2, -0.5, -0.1, 0.2, -0.3]],
        dtype=torch.float32,
    )
    with torch.no_grad():
        net_none.theta_group[:, :H.N_CHANNELS] = 0.0
        net_none.delta[:, :H.N_CHANNELS] = raw_g
    gain = net_none.parameters_physical().gain.detach()
    assert torch.allclose(gain, raw_g * torch.from_numpy(sd[:, 0])[:, None], atol=1e-6)
    mask_t = torch.zeros((N, T), dtype=torch.bool)
    mask_t[:, :45] = True
    sd_t = torch.from_numpy(sd[:, 0].astype(np.float32))
    c_none = net_none.contributions(_to_torch(X_np))
    pen = net_none.soft_penalty(c_none, mask_t, sd_t)
    cn = c_none.detach().numpy()[:, :, :45]
    wrong = (net_none.expected[None, :] * gain < 0).numpy()
    want = float(np.mean([(wrong[i] * cn[i].var(-1)).sum() / sd[i, 0] ** 2 for i in range(N)]))
    assert abs(pen.item() - want) < 1e-5 * max(1.0, want), (pen.item(), want)
    pen.backward()
    # Well 1 has all gate3-signed channels right -> zero soft-penalty grad on well 1.
    assert float(net_none.delta.grad[1, :H.N_CHANNELS].abs().max()) == 0.0
    # Well 0 recharge_local is negative (wrong) -> positive gradient pulls it up (Wait: wrong negative -> grad < 0 pushes up).
    assert float(net_none.delta.grad[0, H.CHANNELS.index("recharge_local")]) < 0.0

    # 6c. CLI refuses to train without PFE_ALLOW_TRAIN=1.
    for val in (None, "0", ""):
        env = {k: v for k, v in os.environ.items() if k != H.ALLOW_TRAIN_ENV}
        if val is not None:
            env[H.ALLOW_TRAIN_ENV] = val
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(sys, "argv", ["hybrid_gnn", "--arm", "D", "--epochs", "1", "--seeds", "0"]),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            try:
                H.main()
            except SystemExit as exc:
                assert H.ALLOW_TRAIN_ENV in str(exc)
            else:
                raise AssertionError(f"CLI trained without {H.ALLOW_TRAIN_ENV}=1 (val={val!r})")

    print(f"  4&6. stage A has no delta; 3-well stage B fit (5 stage-A + 5 delta-only steps) loss "
          f"{losses[0]:.4f} -> {losses[4]:.4f} -> {losses[-1]:.4f}; its first phase = the stage-A fit and only "
          f"delta changes after it; held-out well = stage A (max diff {held_diff:.1e}), held-out delta = 0.0, "
          f"held-out mean = {held_mean:.2e}; RQ2 soft penalty ok; CLI refuses without {H.ALLOW_TRAIN_ENV}=1")


# ---------------------------------------------------------------------------
# 5. Replay (save, reload, predict identical to < 1e-5 m)
# ---------------------------------------------------------------------------

def test_replay():
    torch.manual_seed(50)
    N, T, K = 4, 48, 24
    weeks = pd.date_range("2012-01-01", periods=T, freq="W-SUN")
    graph = _toy_graph(N, seed=51)
    X_np, river_c_mask, canal_c_mask = _toy_stresses(N, T, K, seed=52)
    sd = np.linspace(0.5, 1.8, N).astype(np.float32)
    ch_mask = np.ones((N, H.N_CHANNELS), dtype=bool)
    ch_mask[:, H.CHANNELS.index("river_c")] = river_c_mask
    ch_mask[:, H.CHANNELS.index("river")] = ~river_c_mask
    ch_mask[:, H.CHANNELS.index("canal_c")] = canal_c_mask
    ch_mask[:, H.CHANNELS.index("canal")] = ~canal_c_mask

    res_basis = R.seasonal_basis(weeks, harmonics=H.RESIDUAL_HARMONICS)
    res_bound = H.RESIDUAL_BOUND_SD * sd
    kwargs = dict(
        group_of=np.arange(N) % 2,
        n_groups=2,
        gain_scale=sd,
        channel_mask=ch_mask,
        stage="B",
        signs="gate3",
        kernel_weeks=K,
        residual="bounded",
        residual_basis=res_basis,
        residual_bound=res_bound,
    )
    net = H.HybridGNN(graph_data=graph, **kwargs)
    _randomise_net(net, seed=53, spread=1.2)
    net.eval()

    X_obs = _to_torch(X_np)
    obs_mask = torch.ones((N, T), dtype=torch.bool)
    obs_mask[:, 35:] = False
    net.estimate_centres(X_obs, obs_mask)

    data = {
        "codes": [f"w{i}" for i in range(N)],
        "weeks": weeks.to_numpy(),
        "X": X_np,
        "sd": sd[:, None].repeat(T, axis=1).astype(np.float64),
        "groups": ["g0", "g1"],
        "group_of": np.arange(N) % 2,
        "river_c_mask": river_c_mask,
        "canal_c_mask": canal_c_mask,
    }
    pz, contrib_df, params_df = H.seed_outputs(net, data, graph)

    # Exact additive decomposition check on saved contrib_df (merged river & canal + residual).
    with torch.no_grad():
        y_orig = net(X_obs).numpy()
    c_cols = [c for c in contrib_df.columns if c not in ("code_bss", "week")]
    assert "river_c" not in c_cols and "canal_c" not in c_cols
    assert "river" in c_cols and "canal" in c_cols and "residual" in c_cols
    assert "river_constrained" in params_df.columns and "canal_constrained" in params_df.columns
    summed = contrib_df[c_cols].sum(axis=1).to_numpy().reshape(N, T)
    decomp_err = float(np.abs(summed - y_orig).max())
    assert decomp_err < 1e-5, f"decomposition error {decomp_err}"

    # Counterfactual input for replay check.
    X_cf = {k: v.clone() for k, v in X_obs.items()}
    X_cf["rain_recharge_local"][:, K + 5] += 25.0
    with torch.no_grad():
        y_cf_orig = net(X_cf).numpy()

    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        args = H.build_parser().parse_args(["--arm", "D", "--residual", "bounded", "--seeds", "0"])
        fp = write_config(out, args, ["toy"], {"model": "hybrid_gnn_v2"})
        save_seed_model(out, 0, net.state_dict(), 0.5, 5, fp)
        save_seed(out / "seed_0.parquet", pz, data["codes"], data["weeks"], 0.5, 5, fp)
        contrib_df.to_parquet(out / "contrib_seed_0.parquet", index=False)
        params_df.to_csv(out / "params_seed_0.csv", index=False)

        # Reload into a brand-new model via replay() using injected prep (and verify direct load_checkpoint).
        prep_stub = {"graph_data": graph, "data": data, "model_kwargs": kwargs}
        reloaded, _, _ = H.replay(out, 0, prep=prep_stub)
        ckpt = load_checkpoint(out / "seed_0.pt")
        assert "centres" in ckpt["state_dict"]
        assert torch.equal(reloaded.centres, net.centres)

        with torch.no_grad():
            y_rep = reloaded(X_obs).numpy()
            y_cf_rep = reloaded(X_cf).numpy()

    obs_diff = float(np.abs(y_rep - y_orig).max())
    cf_diff = float(np.abs(y_cf_rep - y_cf_orig).max())
    assert obs_diff < 1e-5 and cf_diff < 1e-5, (obs_diff, cf_diff)
    print(f"  5. replay: obs max diff = {obs_diff:.2e} m, counterfactual max diff = {cf_diff:.2e} m, "
          f"additive decomposition err = {decomp_err:.2e} m (< 1e-5 m)")


# ---------------------------------------------------------------------------
# 7. Encoder never sees a stress + real v5 forward pass (zero training)
# ---------------------------------------------------------------------------

def test_encoder_never_sees_stress_and_v5_forward():
    torch.manual_seed(70)
    N, T, K = 4, 48, 24
    graph = _toy_graph(N, seed=71)
    X_np, river_c_mask, canal_c_mask = _toy_stresses(N, T, K, seed=72)
    X_t = _to_torch(X_np)

    net = H.HybridGNN(
        graph_data=graph,
        group_of=np.arange(N) % 2,
        n_groups=2,
        gain_scale=np.ones(N, dtype=np.float32),
        stage="B",
        kernel_weeks=K,
    )
    _randomise_net(net, seed=73, spread=1.0)
    net.eval()

    # Record every argument passed to HeteroEncoder.forward via a PyTorch pre-hook.
    seen_calls = []

    def _pre_hook(_mod, inputs):
        seen_calls.append(inputs)

    handle = net.encoder.register_forward_pre_hook(_pre_hook)
    try:
        obs_mask = torch.ones((N, T), dtype=torch.bool)
        net.estimate_centres(X_t, obs_mask)
        with torch.no_grad():
            _ = net(X_t)
            _ = net.contributions(X_t)
            _ = net.training_forward(X_t, obs_mask)
            p1 = net.parameters_physical()
            e1 = net.encode()

        # Wildly alter every stress tensor: encoder output and physical parameters must be bit-for-bit identical.
        X_wild = {k: v * 100.0 + 50.0 for k, v in X_t.items()}
        with torch.no_grad():
            _ = net(X_wild)
            p2 = net.parameters_physical()
            e2 = net.encode()
    finally:
        handle.remove()

    assert len(seen_calls) >= 4
    for args_tuple in seen_calls:
        assert len(args_tuple) == 1 and isinstance(args_tuple[0], HeteroData)
        gd = args_tuple[0]
        for nt in gd.node_types:
            tensor_keys = {k for k, v in gd[nt].items() if isinstance(v, torch.Tensor)}
            assert tensor_keys == {"x"}, f"unexpected tensor keys on {nt}: {tensor_keys}"
        for et in gd.edge_types:
            tensor_keys = {k for k, v in gd[et].items() if isinstance(v, torch.Tensor)}
            assert tensor_keys == {"edge_index", "edge_attr"}, f"unexpected tensor keys on {et}: {tensor_keys}"

    assert torch.equal(e1, e2)
    for a, b in zip(p1, p2):
        assert torch.equal(a, b)

    # Zero-training real v5 verification (only when export_v5_main is present for active dataset).
    # Redirect panel cache to a TemporaryDirectory so tests never write into results/.
    v5_msg = "skipped (not v5)"
    exp_dir = H._export_dir("main")
    if exp_dir.is_dir() and (exp_dir / "edges_D.parquet").is_file():
        from src.models import features as F_mod

        summaries = []
        # A rebuilt graph release changes the date in the fingerprint and nothing else as long as the edges, the well
        # facts and the settings are the same: the date of the release behind the frozen v5 runs is pinned here.
        load_arm = H.RT.load_arm

        def pinned_release(*a, **k):
            edges, meta = load_arm(*a, **k)
            return edges, meta | ({} if meta["release"] is None else {"release": "2026-11-28T13:39:45+00:00"})

        with TemporaryDirectory() as tmp_cache, patch.object(
            F_mod, "CACHE", Path(tmp_cache) / "panel.parquet"
        ), patch.object(H.RT, "load_arm", pinned_release):
            v5_ref_fp = {
                "A": "67b7fcde9d23dea4",
                "B": "7e88f27a51db3465",
                "C": "00526114bdc8a9e8",
                "D": "cc1f3314de173da8",
            }
            for arm in ("C", "D"):
                args = H.build_parser().parse_args(["--arm", arm, "--stage", "B", "--epochs", "1"])
                prep = H.prepare(args, verbose=False)
                # Default real-v5 fingerprint unchanged from pre-T103 main model (verified at default epochs).
                prep_def = H.prepare(H.build_parser().parse_args(["--arm", arm]), verbose=False)
                assert prep_def["fingerprint"] == v5_ref_fp[arm], (arm, prep_def["fingerprint"])
                data = prep["data"]
                gd = prep["graph_data"]
                # Check well-order alignment between data["codes"] and graph_data["well"].node_codes.
                graph_codes = gd["well"].node_codes
                for i, code in enumerate(data["codes"]):
                    assert graph_codes[int(prep["well_graph_idx"][i])] == code

                net_real = H.HybridGNN(graph_data=gd, **prep["model_kwargs"])
                net_real.eval()
                X_real = {k: torch.from_numpy(v) for k, v in data["X"].items()}
                obs_real = torch.from_numpy(np.isfinite(data["head"]) & (data["split"] == "train"))
                net_real.estimate_centres(X_real, obs_real)
                with torch.no_grad():
                    c_real = net_real.contributions(X_real).numpy()
                    y_real = net_real(X_real).numpy()
                assert np.isfinite(c_real).all() and np.isfinite(y_real).all()
                # Every inactive (well, channel) must have exact 0 contribution.
                inactive = ~data["channel_mask"]
                if inactive.any():
                    assert float(np.abs(c_real[inactive]).max()) == 0.0
                # Centring on all 65 real wells with training observations.
                real_err = max(
                    abs(float(y_real[i, obs_real[i].numpy()].mean()))
                    for i in range(len(data["codes"]))
                    if obs_real[i].any()
                )
                assert real_err < 1e-5, (arm, real_err)
                # Pumping before the pumping record is unknown, not zero: the warm-up and the weeks before
                # the record's first week carry the well's training mean (no step from 0 in 2003).
                rec = pd.Timestamp(prep["routed"]["pumping_record_start"])
                n_pre = int(np.sum(pd.DatetimeIndex(data["weeks"]) < rec))
                kw = prep["config_args"].kernel_weeks
                train_w = data["split"][0] == "train"
                for key, ch in (("pump_gw", "pumping"), ("pump_un", "pumping_unattributed")):
                    active = data["channel_mask"][:, H.CHANNELS.index(ch)]
                    arr = data["X"][key][active]
                    if n_pre and arr.size:
                        pre = arr[:, : kw - 1 + n_pre]
                        mean = arr[:, kw - 1:][:, train_w].mean(axis=1, keepdims=True)
                        assert np.allclose(pre, mean, rtol=1e-5, atol=1e-6), (arm, key)
                        assert (mean > 0).any(), (arm, key)
                # Declared facility-years (plan v3 §3.6, Assil 2026-11-26): the declared part never exceeds
                # the total, is 0 in the warm-up and before 2012, equals the total in 2019 (every groundwater
                # volume declared that year) and falls short of it in 2012-2017 (the 2018-break back-fill).
                wk = pd.DatetimeIndex(data["weeks"])
                n_cut = int(np.sum(wk < pd.Timestamp(H.RELIABLE_PUMPING_FROM)))
                y2019 = kw - 1 + np.flatnonzero(wk.year == 2019)
                y1217 = kw - 1 + np.flatnonzero((wk.year >= 2012) & (wk.year <= 2017))
                backfill = 0.0
                for key in ("pump_gw", "pump_un"):
                    tot, dec = data["X"][key], data["X"][f"{key}_decl"]
                    assert (dec >= 0).all() and (dec <= tot + 1e-6).all(), (arm, key)
                    assert float(np.abs(dec[:, : kw - 1 + n_cut]).max()) == 0.0, (arm, key)
                    assert np.allclose(dec[:, y2019], tot[:, y2019], rtol=1e-5, atol=1e-6), (arm, key)
                    backfill += float((tot[:, y1217] - dec[:, y1217]).sum())
                assert backfill > 0.0, arm

                summaries.append(
                    f"arm {arm}: {len(data['codes'])}x{len(data['weeks'])}, "
                    f"canal_mode={prep['routed']['canal_mode']}, max_centre_err={real_err:.2e}"
                )

            # Arms A and B (plan v3 §5, "facts, no graph"): the baseline inputs, the plain canal series, a
            # graph of wells only with fact set A or B, and no message passing: a well's parameters do not move
            # when every other well's facts change.
            for arm, width in (("A", 6), ("B", 14)):
                args = H.build_parser().parse_args(["--arm", arm, "--stage", "B", "--epochs", "1"])
                prep = H.prepare(args, verbose=False)
                prep_def = H.prepare(H.build_parser().parse_args(["--arm", arm]), verbose=False)
                assert prep_def["fingerprint"] == v5_ref_fp[arm], (arm, prep_def["fingerprint"])
                gd = prep["graph_data"]
                assert gd.node_types == ["well"] and gd.edge_types == [], (arm, gd.node_types, gd.edge_types)
                assert tuple(gd["well"].x.shape) == (65, width), (arm, tuple(gd["well"].x.shape))
                assert prep["routed"]["canal_mode"] == "plain", arm
                assert prep["fp_extra"]["well_facts"] == arm and prep["fp_extra"]["message_passing"] is False
                net_ab = H.HybridGNN(graph_data=gd, **prep["model_kwargs"])
                net_ab.eval()
                k = int(net_ab.well_graph_idx[0])
                with torch.no_grad():
                    net_ab.encoder.head.weight.normal_(generator=torch.Generator().manual_seed(74))
                    e1 = net_ab.encode().clone()
                    gd2 = gd.clone()
                    others = torch.ones(gd2["well"].x.shape[0], dtype=torch.bool)
                    others[k] = False
                    gd2["well"].x[others] += 5.0
                    e2 = net_ab.encode(gd2)
                assert torch.equal(e1[0], e2[0]) and bool((e1[1:] != e2[1:]).any()), arm
                X_ab = {kk: torch.from_numpy(v) for kk, v in prep["data"]["X"].items()}
                obs_ab = torch.from_numpy(np.isfinite(prep["data"]["head"]) & (prep["data"]["split"] == "train"))
                net_ab.estimate_centres(X_ab, obs_ab)
                with torch.no_grad():
                    assert np.isfinite(net_ab(X_ab).numpy()).all(), arm
                summaries.append(f"arm {arm}: wells only, {width} facts, no message passing, canal_mode=plain")
        v5_msg = "; ".join(summaries)

    print(f"  7. encoder never sees stresses ({len(seen_calls)} hooked calls, only x/edge_index/edge_attr; "
          f"wild stresses -> identical params); real export check: {v5_msg}")


# ---------------------------------------------------------------------------
# 8. Defaults unchanged (bit-identical to pre-T103 main model)
# ---------------------------------------------------------------------------

def _default_ref_fixture():
    """Deterministic 3-well toy fixture used to verify bit-identical defaults against pre-T103."""
    N, T, K = 3, 60, 16
    weeks = pd.date_range("2011-01-02", periods=T, freq="W-SUN")
    graph = _toy_graph(N, seed=91)
    X_np, river_c_mask, canal_c_mask = _toy_stresses(N, T, K, seed=92)
    ch_mask = np.ones((N, H.N_CHANNELS), dtype=bool)
    ch_mask[:, H.CHANNELS.index("river_c")] = river_c_mask
    ch_mask[:, H.CHANNELS.index("river")] = ~river_c_mask
    ch_mask[:, H.CHANNELS.index("canal_c")] = canal_c_mask
    ch_mask[:, H.CHANNELS.index("canal")] = ~canal_c_mask

    rng = np.random.default_rng(93)
    head = np.cumsum(rng.normal(0.0, 0.15, (N, T)), axis=1)
    split = np.array(["train"] * 45 + ["validation"] * (T - 45))[None, :].repeat(N, axis=0)
    mu = head[:, :45].mean(axis=1, keepdims=True).repeat(T, axis=1)
    sd = np.maximum(head[:, :45].std(axis=1, keepdims=True), 0.1).repeat(T, axis=1)
    toy = {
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
    return toy, graph, K


def test_defaults_unchanged():
    """Every new R4 option at its default reproduces pre-T103 Hybrid-GNN v2 bit for bit.

    Reference hashes and losses below were printed from the untouched pre-T103 module
    before editing src/models/hybrid_gnn.py (documented in results/_agents/reports/T103.md).
    """
    toy, graph, K = _default_ref_fixture()

    # 8a. Initial state_dict keys and exact float32 bytes unchanged.
    torch.manual_seed(0)
    gen = torch.Generator().manual_seed(0)
    net0 = H.HybridGNN(
        graph_data=graph,
        group_of=toy["group_of"],
        n_groups=1,
        gain_scale=toy["sd"][:, 0],
        channel_mask=toy["channel_mask"],
        stage="B",
        signs="gate3",
        kernel_weeks=K,
        dropout=0.0,
        init_sd=0.2,
        generator=gen,
    )
    init_sha = hashlib.sha256(b"".join(
        k.encode() + np.ascontiguousarray(v.detach().cpu().numpy()).tobytes()
        for k, v in net0.state_dict().items()
    )).hexdigest()
    assert len(net0.state_dict()) == 161, len(net0.state_dict())
    assert init_sha == "a0f20171c6eff207f6a98248c7b43b6f8cac295d7d89f2d118317dc666f6d3f0", init_sha

    # 8b. Exact losses over 3 stage-A + 2 stage-B epochs, exact predictions, exact saved outputs.
    net, _, n_ep, losses = H.train_seed(
        seed=0,
        data=toy,
        graph_data=graph,
        epochs=3,
        epochs_b=2,
        lr=1e-2,
        lam_shape=0.05,
        lam_gain=0.01,
        lam_delta=0.05,
        kernel_weeks=K,
        dropout=0.0,
        device="cpu",
        verbose=False,
    )
    want_losses = [
        0.9899513125419617,
        0.9274183511734009,
        0.7840827107429504,
        0.7108814120292664,
        0.706919252872467,
    ]
    assert n_ep == 5 and losses == want_losses, (n_ep, losses, want_losses)

    with torch.no_grad():
        pred = net(_to_torch(toy["X"])).numpy()
    pz, c_df, p_df = H.seed_outputs(net, toy, graph)
    pred_sha = hashlib.sha256(np.ascontiguousarray(pred, dtype=np.float32).tobytes()).hexdigest()
    pz_sha = hashlib.sha256(np.ascontiguousarray(pz, dtype=np.float32).tobytes()).hexdigest()
    contrib_sha = hashlib.sha256(
        c_df.drop(columns=["code_bss", "week"]).to_numpy(dtype=np.float32).tobytes()
    ).hexdigest()
    params_sha = hashlib.sha256(
        p_df.drop(columns=["code_bss", "group", "river_constrained", "canal_constrained"])
        .to_numpy(dtype=np.float64)
        .tobytes()
    ).hexdigest()
    assert pred_sha == "cd5883e470e5b56aa3f4581e114b22c2ccf7c52a5e463db9abe497dbefb0d7de", pred_sha
    assert pz_sha == "1ec29630b12f1516899c1c18491b02fec9071704028c467b828fcb5c1e957c25", pz_sha
    assert contrib_sha == "81d543ab4d6ab1a01e2e57f32e824a25e666ffe3a31cac4c3f9d4c6ee6291db9", contrib_sha
    assert len(p_df.columns) == 76, len(p_df.columns)
    assert params_sha == "fcf6bda4c26578fd0eb8c29264b8eaa45975e7e2217e6ef7b6fee61af968bd39", params_sha

    # 8c. run_fingerprint and config.json omit default R4 keys; non-default values are recorded and
    # change the fingerprint; args_from_config on an old config (no new keys) equals the main model.
    args_def = H.build_parser().parse_args(["--arm", "D"])
    fp_def = H.run_fingerprint(args_def, ["toy"], {"model": "hybrid_gnn_v2"})
    assert fp_def == "46eb376213f950df", fp_def

    with TemporaryDirectory() as tmp:
        out_def = Path(tmp) / "def"
        out_def.mkdir()
        fp_written = H.write_config(out_def, args_def, ["toy"], {"model": "hybrid_gnn_v2"})
        assert fp_written == fp_def
        cfg_def = json.loads((out_def / "config.json").read_text(encoding="utf-8"))
        for k in H.R4_OPTION_DEFAULTS:
            assert k not in cfg_def, f"default R4 option {k!r} must not enter default config.json"
        # Old main-model config (has imputed_pumping='flat', no R4 keys) loads identically to default CLI.
        rebuilt = H.args_from_config(cfg_def)
        assert vars(rebuilt) == vars(args_def), (vars(rebuilt), vars(args_def))

        # Every non-default R4 option IS recorded in config.json and changes the fingerprint.
        non_defaults = [
            (["--encoder", "none"], "encoder", "none"),
            (["--recharge-channels", "local"], "recharge_channels", "local"),
            (["--canal-series", "plain"], "canal_series", "plain"),
            (["--recharge-model", "linear"], "recharge_model", "linear"),
            (["--kernels", "single"], "kernels", "single"),
            (["--imputed-pumping", "asis"], "imputed_pumping", "asis"),
            (["--irrigated-share"], "irrigated_share", True),
            (["--canal-sign", "free"], "canal_sign", "free"),
            (["--land-cover", "own"], "land_cover", "own"),
            (["--land-cover", "shuffled"], "land_cover", "shuffled"),
        ]
        for idx_opt, (flags, key, want_val) in enumerate(non_defaults):
            a_mod = H.build_parser().parse_args(["--arm", "D", *flags])
            fp_mod = H.run_fingerprint(a_mod, ["toy"], {"model": "hybrid_gnn_v2"})
            assert fp_mod != fp_def, f"{flags} did not change fingerprint"
            out_mod = Path(tmp) / f"mod_{idx_opt}"
            out_mod.mkdir()
            H.write_config(out_mod, a_mod, ["toy"], {"model": "hybrid_gnn_v2"})
            cfg_mod = json.loads((out_mod / "config.json").read_text(encoding="utf-8"))
            assert cfg_mod[key] == want_val, (key, cfg_mod.get(key))
            assert getattr(H.args_from_config(cfg_mod), key) == want_val

    print("  8. defaults unchanged: init state_dict (161 tensors), 3+2-epoch losses, pred, pz, contrib, "
          f"params (76 cols) and run_fingerprint ({fp_def}) bit-identical to pre-T103; "
          "args_from_config(old) == main model; non-default R4 keys recorded & change fingerprint")


# ---------------------------------------------------------------------------
# 9. Each R4 option changes what it should and nothing else
# ---------------------------------------------------------------------------

def test_r4_options_individually():
    toy, graph, K = _default_ref_fixture()
    N, T = toy["head"].shape
    X_t = _to_torch(toy["X"])

    # 9a. --recharge-channels local: regional & leakage stresses/contributions = 0, no params trained.
    net_loc = H.HybridGNN(
        graph_data=graph,
        group_of=toy["group_of"],
        n_groups=1,
        gain_scale=toy["sd"][:, 0],
        channel_mask=toy["channel_mask"],
        kernel_weeks=K,
        dropout=0.0,
        recharge_channels="local",
    )
    reg_idx = H.CHANNELS.index("recharge_regional")
    leak_idx = H.CHANNELS.index("recharge_leakage")
    loc_idx = H.CHANNELS.index("recharge_local")
    assert float(net_loc.channel_mask[:, reg_idx].sum()) == 0.0
    assert float(net_loc.channel_mask[:, leak_idx].sum()) == 0.0
    assert float(net_loc.channel_mask[:, loc_idx].sum()) == N
    with torch.no_grad():
        p_loc = net_loc.parameters_physical()
        S_loc = net_loc.stresses(X_t, p_loc)
        c_loc = net_loc.contributions(X_t)
    assert float(S_loc[:, reg_idx].abs().max()) == 0.0
    assert float(S_loc[:, leak_idx].abs().max()) == 0.0
    assert float(c_loc[:, reg_idx].abs().max()) == 0.0
    assert float(c_loc[:, leak_idx].abs().max()) == 0.0
    assert float(c_loc[:, loc_idx].abs().max()) > 1e-4

    # Train 2+1 steps with encoder='none' and recharge_channels='local': inactive channel params untouched.
    torch.manual_seed(0)
    gen_loc = torch.Generator().manual_seed(0)
    ref_loc = H.HybridGNN(
        graph_data=None, group_of=toy["group_of"], n_groups=1, gain_scale=toy["sd"][:, 0],
        channel_mask=toy["channel_mask"], kernel_weeks=K, init_sd=0.2, generator=gen_loc,
        encoder="none", recharge_channels="local",
    )
    init_tg = ref_loc.theta_group.detach().clone()
    fit_loc, _, _, _ = H.train_seed(
        seed=0, data=toy, graph_data=None, epochs=2, epochs_b=1, lr=1e-2,
        lam_shape=0.05, lam_gain=0.05, lam_delta=0.05, kernel_weeks=K,
        encoder="none", recharge_channels="local", device="cpu", verbose=False,
    )
    inactive_cols = ~fit_loc.active_param_mask
    assert torch.equal(fit_loc.theta_group.detach()[:, inactive_cols], init_tg[:, inactive_cols])
    assert float(fit_loc.delta.detach()[:, inactive_cols].abs().max()) == 0.0
    assert float(fit_loc.delta.detach()[:, loc_idx].abs().max()) > 1e-5

    # 9b. --recharge-model linear: no bucket parameters, stress == (rain - f * ETP) / 10.0.
    net_lin = H.HybridGNN(
        graph_data=graph,
        group_of=toy["group_of"],
        n_groups=1,
        gain_scale=toy["sd"][:, 0],
        channel_mask=toy["channel_mask"],
        kernel_weeks=K,
        recharge_model="linear",
    )
    assert net_lin.n_raw_params == H.N_RAW_PARAMS - H.N_RECHARGE * (H.N_BUCKET_PARAMS - 1)
    _randomise_net(net_lin, seed=94, spread=1.0)
    net_lin.eval()
    with torch.no_grad():
        p_lin = net_lin.parameters_physical()
        assert hasattr(p_lin, "f") and not hasattr(p_lin, "s_max")
        assert (p_lin.f > 0.0).all() and (p_lin.f < R.F_MAX).all()
        S_lin = net_lin.stresses(X_t, p_lin)
        for c_i, rch in enumerate(H.RECHARGE_CHANNELS):
            want = (X_t[f"rain_{rch}"] - p_lin.f[:, c_i:c_i + 1] * X_t[f"ETP_{rch}"]) / H.RECHARGE_SCALE
            assert torch.allclose(S_lin[:, c_i], want, atol=1e-6), rch
    _, _, p_lin_df = H.seed_outputs(net_lin, toy, graph)
    assert all(f"f_{rch}" in p_lin_df.columns for rch in H.RECHARGE_CHANNELS)
    assert not any(col.startswith(("s_max_", "kappa_", "beta_")) for col in p_lin_df.columns)

    # 9c. --kernels single: one Gamma component inside v4's bounds, summing to 1, matching response.py.
    net_sng = H.HybridGNN(
        graph_data=graph,
        group_of=toy["group_of"],
        n_groups=1,
        gain_scale=toy["sd"][:, 0],
        channel_mask=toy["channel_mask"],
        kernel_weeks=K,
        kernels="single",
    )
    assert net_sng.n_raw_params == H.N_RAW_PARAMS - H.N_CHANNELS * (H.N_KERNEL_PARAMS - 2)
    _randomise_net(net_sng, seed=95, spread=1.5)
    net_sng.eval()
    with torch.no_grad():
        p_sng = net_sng.parameters_physical()
        assert hasattr(p_sng, "a") and hasattr(p_sng, "n") and not hasattr(p_sng, "w_slow")
        assert (p_sng.a > R.A_MIN).all() and (p_sng.a < R.A_MAX).all()
        assert (p_sng.n > R.N_MIN).all() and (p_sng.n < R.N_MAX).all()
        kw_sng = net_sng.kernels(p_sng)
        assert kw_sng.shape == (N, H.N_CHANNELS, K)
        assert (kw_sng >= 0.0).all()
        assert torch.allclose(kw_sng.sum(dim=-1), torch.ones((N, H.N_CHANNELS)), atol=1e-6)
        lag = torch.arange(K, dtype=torch.float32) + 0.5
        ref_k = torch.softmax((p_sng.n[..., None] - 1.0) * torch.log(lag) - lag / p_sng.a[..., None], dim=-1)
        assert torch.allclose(kw_sng, ref_k, atol=1e-6)
    _, _, p_sng_df = H.seed_outputs(net_sng, toy, graph)
    assert "a_recharge_local_wk" in p_sng_df.columns and "n_recharge_local" in p_sng_df.columns
    assert not any(col.startswith(("mean_fast_", "mean_slow_", "w_slow_")) for col in p_sng_df.columns)

    # 9d. --encoder none: no encoder params, delta trains from epoch 0, held-out well delta = 0,
    # total epochs = epochs + epochs_b, and replay works.
    keep_w = np.array([True, True, False], dtype=bool)
    tr_mask = (toy["split"] == "train") & keep_w[:, None]
    delta_norms = []
    net_none, _, n_ep_none, losses_none = H.train_seed(
        seed=0,
        data=toy,
        graph_data=None,
        epochs=3,
        epochs_b=2,
        lr=1e-2,
        lam_shape=0.05,
        lam_gain=0.05,
        lam_delta=0.05,
        kernel_weeks=K,
        train_mask=tr_mask,
        keep_wells=keep_w,
        encoder="none",
        recharge_channels="local",
        recharge_model="linear",
        kernels="single",
        imputed_pumping="asis",
        device="cpu",
        verbose=False,
        monitor=lambda phase, step, loss, m: delta_norms.append(
            float(m.delta.detach()[:2].abs().max())
        ),
    )
    assert net_none.encoder is None
    assert not any(name.startswith("encoder.") for name, _ in net_none.named_parameters())
    assert n_ep_none == 5 and len(losses_none) == 5
    assert delta_norms[0] > 1e-5, f"delta did not train from epoch 0: {delta_norms}"
    assert torch.equal(net_none.delta[2], torch.zeros_like(net_none.delta[2]))
    assert torch.equal(net_none.effective_delta()[2], torch.zeros_like(net_none.delta[2]))
    # Replay a rung-2 checkpoint cleanly.
    with TemporaryDirectory() as tmp:
        out_r2 = Path(tmp)
        args_r2 = H.build_parser().parse_args([
            "--arm", "D", "--encoder", "none", "--recharge-channels", "local",
            "--canal-series", "plain", "--recharge-model", "linear", "--kernels", "single",
            "--imputed-pumping", "asis", "--seeds", "0",
        ])
        fp_r2 = H.write_config(out_r2, args_r2, ["toy"], {"model": "hybrid_gnn_v2"})
        save_seed_model(out_r2, 0, net_none.state_dict(), 0.0, 5, fp_r2)
        prep_r2 = {
            "graph_data": None,
            "data": toy,
            "model_kwargs": dict(
                group_of=toy["group_of"], n_groups=1, gain_scale=toy["sd"][:, 0],
                channel_mask=toy["channel_mask"], kernel_weeks=K, train_well_mask=keep_w,
                encoder="none", recharge_channels="local", recharge_model="linear", kernels="single",
            ),
        }
        rep_r2, _, _ = H.replay(out_r2, 0, prep=prep_r2)
        with torch.no_grad():
            assert torch.allclose(rep_r2(X_t), net_none(X_t), atol=1e-6)

    # 9e. --imputed-pumping asis: imputed weeks carry gradients (unlike hidden & flat).
    weeks_imp = pd.date_range("2010-01-03", periods=120, freq="W-SUN")
    X_imp, rcm_i, ccm_i = _toy_stresses(N, 120, K, seed=96)
    L_imp = 120 + K - 1
    all_w = (weeks_imp[0] - pd.to_timedelta(7 * np.arange(K - 1, 0, -1), unit="D")).append(weeks_imp)
    yrs = all_w.year.to_numpy()
    for key in ("pump_gw", "pump_un"):
        X_imp[f"{key}_decl"] = np.where((yrs >= 2012)[None, :], X_imp[key], 0.0).astype(np.float32)
    rng_i = np.random.default_rng(97)
    head_i = np.cumsum(rng_i.normal(0.0, 0.1, (N, 120)), axis=1)
    split_i = np.array(["train"] * 90 + ["validation"] * 30)[None, :].repeat(N, axis=0)
    mu_i = head_i[:, :90].mean(axis=1, keepdims=True).repeat(120, axis=1)
    sd_i = np.maximum(head_i[:, :90].std(axis=1, keepdims=True), 0.1).repeat(120, axis=1)
    ch_i = np.ones((N, H.N_CHANNELS), dtype=bool)
    ch_i[:, H.CHANNELS.index("river_c")] = rcm_i
    ch_i[:, H.CHANNELS.index("river")] = ~rcm_i
    ch_i[:, H.CHANNELS.index("canal_c")] = ccm_i
    ch_i[:, H.CHANNELS.index("canal")] = ~ccm_i
    toy_imp = {
        "codes": [f"w{i}" for i in range(N)], "weeks": weeks_imp.to_numpy(), "X": X_imp,
        "head": head_i, "mu": mu_i, "sd": sd_i, "split": split_i,
        "core": np.ones((N, 120), dtype=bool), "groups": ["g0"],
        "group_of": np.zeros(N, dtype=np.int64), "channel_mask": ch_i,
        "river_c_mask": rcm_i, "canal_c_mask": ccm_i,
    }
    # Restrict loss strictly to pre-2012 (all-imputed) weeks: asis moves pumping params, hidden does not.
    pre2012_mask = np.asarray(weeks_imp < pd.Timestamp(H.RELIABLE_PUMPING_FROM), dtype=bool)[None, :].repeat(N, axis=0)
    fit_imp_kw = dict(
        seed=0, data=toy_imp, graph_data=None, epochs=3, epochs_b=0, lr=1e-2,
        lam_shape=0.0, lam_gain=0.0, lam_delta=0.0, kernel_weeks=K,
        train_mask=pre2012_mask, encoder="none", device="cpu", verbose=False,
    )
    net_asis, _, _, losses_asis = H.train_seed(imputed_pumping="asis", **fit_imp_kw)
    net_hid, _, _, losses_hid = H.train_seed(imputed_pumping="hidden", **fit_imp_kw)
    net_fl, _, _, losses_fl = H.train_seed(imputed_pumping="flat", **fit_imp_kw)
    p_idx = H.CHANNELS.index("pumping")
    assert float(net_asis.delta.detach()[:, p_idx].abs().max()) > 1e-4, "asis must train pumping on imputed weeks"
    assert float(net_hid.delta.detach()[:, p_idx].abs().max()) == 0.0, "hidden must not train pumping on pre-2012"
    assert losses_asis != losses_fl and losses_asis != losses_hid

    # 9f. --canal-sign free (model-level check: neither canal_c nor canal is constrained).
    net_cf = H.HybridGNN(
        graph_data=graph, group_of=toy["group_of"], n_groups=1, gain_scale=toy["sd"][:, 0],
        channel_mask=toy["channel_mask"], kernel_weeks=K, signs="gate3", canal_sign="free",
    )
    assert float(net_cf.sign[H.CHANNELS.index("canal_c")]) == 0.0
    assert float(net_cf.sign[H.CHANNELS.index("canal")]) == 0.0
    with torch.no_grad():
        net_cf.theta_group[:, H.CHANNELS.index("canal_c")] = -1.5
        net_cf.theta_group[:, H.CHANNELS.index("canal")] = -1.2
        g_cf = net_cf.parameters_physical().gain
    assert (g_cf[:, H.CHANNELS.index("canal_c")] < 0.0).all()
    assert (g_cf[:, H.CHANNELS.index("canal")] < 0.0).all()

    # 9g. Real v5 checks for --canal-series plain, --irrigated-share (B/C/D +1 col, A unchanged,
    # training-window isolation, missing flag), and --canal-sign free.
    v5_note = "skipped (not v5)"
    exp_dir = H._export_dir("main")
    if exp_dir.is_dir() and (exp_dir / "edges_D.parquet").is_file():
        from src.config import DATASET_DIR
        from src.dataset.pumping import canal_series as plain_canal
        from src.models import features as F_mod
        from src.models.hetero_graph import build_heterodata, build_well_graph

        # --canal-series plain: every active canal well receives the plain-wide summed series.
        r_basin = H.routed_v5_inputs("D", "main", canal_series="basin")
        r_plain = H.routed_v5_inputs("D", "main", canal_series="plain")
        assert r_basin["canal_mode"] == "basin" and r_plain["canal_mode"] == "plain"
        assert np.array_equal(r_basin["has_canal"], r_plain["has_canal"])
        pw_tbl = H.RT.pumping_table(1)
        pts_tbl = pd.read_parquet(DATASET_DIR / "pumping_points.parquet")
        plain_s = plain_canal(pw_tbl, pts_tbl)
        wk = pd.DatetimeIndex(r_plain["weeks"])
        want_plain = (plain_s / 1e6).reindex(wk).to_numpy(dtype=float)
        in_rec = wk >= pd.Timestamp(plain_s.index.min())
        want_plain = np.where(in_rec & ~np.isfinite(want_plain), 0.0, want_plain)
        active_c = np.flatnonzero(r_plain["has_canal"])
        assert len(active_c) > 0
        for wi in active_c:
            assert np.allclose(r_plain["canal"][wi], want_plain, equal_nan=True), wi
        assert not np.allclose(r_plain["canal"][active_c], r_basin["canal"][active_c], equal_nan=True)

        # --irrigated-share & --canal-sign free via prepare().
        with TemporaryDirectory() as tmp_cache, patch.object(
            F_mod, "CACHE", Path(tmp_cache) / "panel.parquet"
        ):
            prep_a_irr = H.prepare(H.build_parser().parse_args(["--arm", "A", "--irrigated-share"]), verbose=False)
            assert tuple(prep_a_irr["graph_data"]["well"].x.shape) == (65, 6), "arm A must never get irrigated_share"
            assert "irrigated_share" not in prep_a_irr["graph_data"]["well"].feature_names

            prep_b_base = H.prepare(H.build_parser().parse_args(["--arm", "B"]), verbose=False)
            prep_b_irr = H.prepare(H.build_parser().parse_args(["--arm", "B", "--irrigated-share"]), verbose=False)
            assert tuple(prep_b_irr["graph_data"]["well"].x.shape) == (65, 15)
            assert prep_b_irr["graph_data"]["well"].feature_names[-1] == "irrigated_share"
            assert torch.equal(prep_b_irr["graph_data"]["well"].x[:, :14], prep_b_base["graph_data"]["well"].x)

            prep_d_base = H.prepare(H.build_parser().parse_args(["--arm", "D"]), verbose=False)
            prep_d_irr = H.prepare(H.build_parser().parse_args(["--arm", "D", "--irrigated-share"]), verbose=False)
            assert tuple(prep_d_irr["graph_data"]["well"].x.shape) == (65, 15)
            assert prep_d_irr["graph_data"]["well"].feature_names[-1] == "irrigated_share"
            col = prep_d_irr["graph_data"]["well"].x[:, -1].numpy()
            assert abs(float(col.mean())) < 1e-5 and abs(float(col.std()) - 1.0) < 1e-5

            # Training-window isolation: altering 2020-2025 rows must not change irrigated_share.
            irr_df = pd.read_parquet(DATASET_DIR / "irrigation_s2_wells.parquet")
            irr_mod = irr_df.copy()
            yr_num = pd.to_numeric(irr_mod["year"], errors="coerce")
            irr_mod.loc[yr_num >= 2020, "share_positive"] = 0.999
            gd_iso, _ = build_heterodata(
                exp_dir, "D", tables={"irrigation_s2_wells": irr_mod}, irrigated_share=True
            )
            assert torch.equal(gd_iso["well"].x, prep_d_irr["graph_data"]["well"].x)

            # Missing-value handling: a well with NaN share gets 0.0 standardised + missing flag 1.0.
            irr_na = irr_df.copy()
            first_well = prep_d_irr["graph_data"]["well"].node_codes[0]
            irr_na.loc[irr_na["code_bss"] == first_well, "share_positive"] = np.nan
            gd_na, _ = build_well_graph(
                exp_dir, "B", tables={"irrigation_s2_wells": irr_na}, irrigated_share=True
            )
            assert gd_na["well"].feature_names[-2:] == ["irrigated_share", "irrigated_share_missing"]
            assert float(gd_na["well"].x[0, -2]) == 0.0
            assert float(gd_na["well"].x[0, -1]) == 1.0
            assert float(gd_na["well"].x[1:, -1].sum()) == 0.0

            # --canal-sign free on real v5 arm D: every canal edge lands in free canal slot.
            prep_cf = H.prepare(H.build_parser().parse_args(["--arm", "D", "--canal-sign", "free"]), verbose=False)
            cc_i, c_i = H.CHANNELS.index("canal_c"), H.CHANNELS.index("canal")
            n_c_base = int(prep_d_base["data"]["channel_mask"][:, cc_i].sum()
                           + prep_d_base["data"]["channel_mask"][:, c_i].sum())
            assert int(prep_d_base["data"]["channel_mask"][:, cc_i].sum()) > 0
            assert int(prep_cf["data"]["channel_mask"][:, cc_i].sum()) == 0
            assert int(prep_cf["data"]["channel_mask"][:, c_i].sum()) == n_c_base
            assert prep_cf["fp_extra"]["canal_constrained_wells"] == []
            assert prep_cf["schema"]["signs"]["canal_c"] == 0.0
            net_cf_real = H.HybridGNN(graph_data=prep_cf["graph_data"], **prep_cf["model_kwargs"])
            _, _, p_cf_df = H.seed_outputs(net_cf_real, prep_cf["data"], prep_cf["graph_data"])
            assert not bool(p_cf_df["canal_constrained"].any())

        v5_note = f"plain canal ok ({len(active_c)} wells), irrigated_share B/D=15 & A=6 + missing flag ok, canal_sign=free ok"

    print(f"  9. R4 options individually: local, linear, single, encoder=none (+rung-2 replay), "
          f"asis, canal_sign=free ok; real v5: {v5_note}")


# ---------------------------------------------------------------------------
# 10. Finite-difference sign test across ladder rungs 2-6
# ---------------------------------------------------------------------------

def test_finite_difference_signs_rungs():
    """Finite-difference monotonicity holds with 0 violations for ladder rungs 2 through 6."""
    N, T, K = 4, 48, 24
    L = T + K - 1
    graph = _toy_graph(N, seed=101)
    X_np, river_c_mask, canal_c_mask = _toy_stresses(N, T, K, seed=102)
    sd = np.linspace(0.4, 2.0, N).astype(np.float32)

    ch_mask = np.ones((N, H.N_CHANNELS), dtype=bool)
    ch_mask[:, H.CHANNELS.index("river_c")] = river_c_mask
    ch_mask[:, H.CHANNELS.index("river")] = ~river_c_mask
    ch_mask[:, H.CHANNELS.index("canal_c")] = canal_c_mask
    ch_mask[:, H.CHANNELS.index("canal")] = ~canal_c_mask
    ch_mask[3, H.CHANNELS.index("recharge_leakage")] = False

    X_base = {k: torch.from_numpy(v.astype(np.float64)) for k, v in X_np.items()}
    obs_mask = torch.zeros((N, T), dtype=torch.bool)
    obs_mask[:, :30] = True
    graph64 = _graph_to_dtype(graph, torch.float64)

    rungs = [
        ("rung2", dict(encoder="none", recharge_channels="local", recharge_model="linear", kernels="single")),
        ("rung3", dict(encoder="none", recharge_channels="three", recharge_model="linear", kernels="single")),
        ("rung4", dict(encoder="none", recharge_channels="three", recharge_model="bucket", kernels="mixture")),
        ("rung5", dict(encoder="none", recharge_channels="three", recharge_model="bucket", kernels="mixture")),
        ("rung6", dict(encoder="gnn", recharge_channels="three", recharge_model="bucket", kernels="mixture")),
    ]

    rng = np.random.default_rng(103)
    n_perturb = 30
    tol = 1e-9
    summary = []
    for r_idx, (label, opts) in enumerate(rungs):
        torch.manual_seed(110 + r_idx)
        net = H.HybridGNN(
            graph_data=graph if opts["encoder"] == "gnn" else None,
            group_of=np.arange(N) % 2,
            n_groups=2,
            gain_scale=sd,
            channel_mask=ch_mask,
            stage="B",
            signs="gate3",
            kernel_weeks=K,
            **opts,
        )
        _randomise_net(net, seed=120 + r_idx, spread=2.0)
        net = net.double()
        if net.graph_data is not None:
            net.graph_data = graph64
        net.eval()
        net.estimate_centres(X_base, obs_mask)

        with torch.no_grad():
            y_base = net(X_base).numpy()

        specs = [
            ("rain_local", "rain_recharge_local", +1.0, np.arange(N), (0.5, 40.0)),
            ("ETP_local", "ETP_recharge_local", -1.0, np.arange(N), (0.5, 25.0)),
            ("pumping", "pump_gw", -1.0, np.arange(N), (0.1, 3.0)),
            ("pumping_unattributed", "pump_un", -1.0, np.arange(N), (0.1, 3.0)),
            ("river_c", "river_c", +1.0, np.where(river_c_mask)[0], (0.1, 3.0)),
            ("canal_c", "canal_c", +1.0, np.where(canal_c_mask)[0], (0.1, 3.0)),
        ]
        if opts["recharge_channels"] == "three":
            specs.extend([
                ("rain_regional", "rain_recharge_regional", +1.0, np.arange(N), (0.5, 40.0)),
                ("ETP_regional", "ETP_recharge_regional", -1.0, np.arange(N), (0.5, 25.0)),
                ("rain_leakage", "rain_recharge_leakage", +1.0, np.array([0, 1, 2]), (0.5, 40.0)),
                ("ETP_leakage", "ETP_recharge_leakage", -1.0, np.array([0, 1, 2]), (0.5, 25.0)),
            ])

        total_pert = 0
        for s_name, key, sign, wells_idx, (lo, hi) in specs:
            any_effect = False
            for _ in range(n_perturb):
                t0 = int(rng.integers(0, L))
                delta_val = float(rng.uniform(lo, hi))
                X_pert = {k: v.clone() for k, v in X_base.items()}
                X_pert[key][:, t0] += delta_val
                with torch.no_grad():
                    y_pert = net(X_pert).numpy()
                signed = sign * (y_pert[wells_idx] - y_base[wells_idx])
                assert float(signed.min()) >= -tol, f"{label} {s_name}: min signed delta {signed.min()}"
                if float(signed.max()) > 1e-7:
                    any_effect = True
                total_pert += 1
            assert any_effect, f"{label} {s_name}: zero effect"

        # Rung 2 (local only): perturbing regional or leakage rain/ETP must have zero effect.
        if opts["recharge_channels"] == "local":
            for key in ("rain_recharge_regional", "ETP_recharge_regional",
                        "rain_recharge_leakage", "ETP_recharge_leakage"):
                X_pert = {k: v.clone() for k, v in X_base.items()}
                X_pert[key][:, K:] += 20.0
                with torch.no_grad():
                    assert float(np.abs(net(X_pert).numpy() - y_base).max()) == 0.0, (label, key)

        summary.append(f"{label}=0/{total_pert}")

    print(f"  10. finite-difference signs across ladder rungs 2-6: 0 violations [{', '.join(summary)}]")


if __name__ == "__main__":
    started = time.perf_counter()
    test_finite_difference_signs()
    test_centring()
    test_pumping_reliability()
    test_flat_imputed_pumping()
    test_stages_tiny_fit_and_guards()
    test_replay()
    test_encoder_never_sees_stress_and_v5_forward()
    test_defaults_unchanged()
    test_r4_options_individually()
    test_finite_difference_signs_rungs()
    print(f"test_hybrid_gnn: all checks passed ({time.perf_counter() - started:.2f}s)")
