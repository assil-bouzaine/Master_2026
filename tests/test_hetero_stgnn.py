"""Unit tests for the black-box Hetero-STGNN competitor (analysis plan v3 §6, T95).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_hetero_stgnn

Runs on a tiny synthetic fixture (6 wells, 10 facilities, 4 weather cells, 2 gauges, 1 canal,
2 aquifer units, 120 weeks) with at most a 3-epoch toy fit. No real-data training happens here.

Checks:
1. Causality through the entire network (temporal encoders + 2 HeteroConv layers + decoder):
   perturbing any dynamic node input at week t leaves all outputs before t unchanged to 0.0
   exactly, while outputs at/after t move; dilations match exact receptive fields {52, 104, 156};
   TemporalGraphConv sparse aggregation equals naive PyG message passing; chunked checkpointed
   TemporalEncoder matches unchunked outputs and gradients.
2. Dynamic input rules: training-window-only standardisation (validation/test edits never alter
   training inputs), facility pre-record weeks take each facility's training mean with imputed=1,
   gauge missing weeks take 0 with missing=1, wells carry season sin/cos only (no head/stress),
   aquifer units have no dynamic input.
3. Held-out well isolation: changing held-out wells' heads (to +/-1e6 or NaN) leaves the masked
   loss and every parameter gradient bit-for-bit identical; placeholder weeks are masked identically.
4. Training guard: both hetero_stgnn.main and tune_hstgnn.main refuse without PFE_ALLOW_TRAIN=1.
5. 3-epoch toy fit, predictions.parquet schema matching hybrid_gnn, replay (< 1e-5 m), and
   config lock refusing a changed hyperparameter on the same run folder.
6. Tuner (tune_hstgnn): 24-trial search space, 3-seed re-selection, fixed speed settings recorded
   and locked, resumable cache (mocked fits).
7. GPU runner syntax (`bash -n scripts/run_gpu.sh`), stubbed `hstgnn_tune` and `hstgnn` steps
   (including R2 folds + assembly and default 10 seeds), and `make_gpu_bundle.bundle_files()`.
8. Real v5 week-crop exactness at initialisation (arm D, hidden 16, rf 52, float64): max |diff|
   <= 1e-9 on every needed week, cropped weeks NaN.
9. Toy-fixture 3-step training equivalence with and without week crop (losses and parameters
   within 1e-6 in float32) and save/mean/replay with NaN warmup weeks.
10. bf16 mixed precision on CPU: forward+backward run cleanly, `torch.sparse.mm` always receives
    float32, `predict_seed` stays float32, and init bf16 output matches fp32 within 5e-2.
11. `tcn_chunk=0` matches chunked/checkpointed outputs and gradients on the full network.
12. Legacy config compatibility (missing keys load as crop_weeks=False, amp='none', tcn_chunk=256
    and replay uncropped), new config recording & lock, and `hstgnn_profile` RuntimeError capture.
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

import numpy as np
import optuna
from optuna.trial import TrialState
import pandas as pd
import torch

from src.config import ROOT
from src.models import hetero_graph as HG
from src.models import hetero_stgnn as S
from src.models import hstgnn_profile as P_PROF
from src.models import tune_hstgnn as T
from src.models.lstm import save_seed, save_seed_model, seed_mean_predictions, write_config
from src.models.manifest import write_manifest, write_schema


# ---------------------------------------------------------------------------
# Tiny synthetic fixture: 6 wells, 10 facilities, 4 cells, 2 gauges, 1 canal,
# 2 aquifer units, 120 weeks.
# ---------------------------------------------------------------------------

def _synthetic_fixture(seed: int = 2026):
    """Build synthetic export tables, weekly tables, HeteroData, dynamic inputs, and panel targets."""
    rng = np.random.default_rng(seed)
    n_wells, n_fac, n_cells, n_gauges, n_canals, n_units = 6, 10, 4, 2, 1, 2
    n_weeks = 120
    # 2009-07-05..2009-12-27 (26 warmup), 2010 (52 train), 2011 (28 val + 14 test).
    weeks = pd.date_range("2009-07-05", periods=n_weeks, freq="W-SUN")
    train_start, train_end = weeks[26], weeks[77]   # exact calendar year 2010 (52 weeks)

    well_codes = [f"W{i}" for i in range(n_wells)]
    fac_codes = [f"F{i}" for i in range(n_fac)]
    cell_codes = [f"C{i}" for i in range(n_cells)]
    gauge_codes = [f"G{i}" for i in range(n_gauges)]
    canal_codes = ["canal:Tet"]
    unit_codes = [f"U{i}" for i in range(n_units)]

    node_rows = []
    nid = 0
    for c in well_codes:
        node_rows.append({"node_id": nid, "type": "well", "code": c, "unit_type": None})
        nid += 1
    for c in fac_codes:
        node_rows.append({"node_id": nid, "type": "facility", "code": c, "unit_type": None})
        nid += 1
    for c in cell_codes:
        node_rows.append({"node_id": nid, "type": "weather_cell", "code": c, "unit_type": None})
        nid += 1
    for c in gauge_codes:
        node_rows.append({"node_id": nid, "type": "gauge", "code": c, "unit_type": None})
        nid += 1
    for c in canal_codes:
        node_rows.append({"node_id": nid, "type": "canal", "code": c, "unit_type": None})
        nid += 1
    unit_types = ["alluvial_aquifer", "multilayer_aquifer_system"]
    for c, ut in zip(unit_codes, unit_types):
        node_rows.append({"node_id": nid, "type": "aquifer_unit", "code": c, "unit_type": ut})
        nid += 1
    nodes_df = pd.DataFrame(node_rows)

    edge_rows = []

    def add_edge(rel, st, src, dst, w, dist=1000.0, sign="PositiveResponse", elig=True, cons=True, assoc=""):
        edge_rows.append({
            "relation": rel, "src_type": st, "src": src, "dst": dst,
            "weight": w, "distance_m": dist, "sign": sign,
            "eligible": elig, "constrained": cons, "association_types": assoc,
        })

    for i, w in enumerate(well_codes):
        add_edge("recharge", "weather_cell", cell_codes[i % n_cells], w, 0.7)
        add_edge("recharge_leakage", "weather_cell", cell_codes[(i + 1) % n_cells], w, 0.3)
        add_edge("pumping", "facility", fac_codes[i % n_fac], w, 0.8, 1200.0, "NegativeResponse")
        add_edge("pumping_unattributed", "facility", fac_codes[(i + 4) % n_fac], w, 0.4, 2400.0, "NegativeResponse")
        add_edge("river", "gauge", gauge_codes[i % n_gauges], w, 1.0, 800.0, "PositiveResponse", True, True, "OnOutcrop")
        add_edge("canal", "canal", canal_codes[0], w, 1.0, np.nan, "PositiveResponse", i == 0, i == 0)
        add_edge("monitors", "aquifer_unit", unit_codes[i % n_units], w, 1.0, np.nan, None, None, None)
        add_edge("well_link", "well", well_codes[(i + 1) % n_wells], w, 0.5, 1500.0, None, None, None)
    add_edge("overlies", "aquifer_unit", unit_codes[0], unit_codes[1], 1.0, np.nan, None, None, None)
    edges_df = pd.DataFrame(edge_rows)

    wells_df = pd.DataFrame({
        "code_bss": well_codes,
        "profondeur_investigation": np.linspace(12.0, 95.0, n_wells),
        "altitude_station": np.linspace(10.0, 60.0, n_wells),
        "pos_in_stack": [1.0, 2.0, 1.0, 2.0, 1.0, 2.0],
        "pct_days_artesian": np.linspace(0.0, 0.3, n_wells),
        "pct_days_artesian_f25": np.linspace(0.0, 0.3, n_wells),
        "pct_days_artesian_f50": np.linspace(0.0, 0.3, n_wells),
        "core": [True] * n_wells,
        "group": ["recent alluvium", "Pliocene multilayer"] * 3,
    })

    # Weather forcing for all 120 weeks.
    f_rows = []
    for c in cell_codes:
        rain = rng.gamma(1.2, 12.0, n_weeks)
        etp = 15.0 + 10.0 * np.sin(np.linspace(0, 4 * np.pi, n_weeks)) + rng.uniform(0, 3, n_weeks)
        pe = np.maximum(rain - etp, 0.0)
        f_rows.append(pd.DataFrame({"cell_id": c, "week": weeks, "rain": rain, "ETP": etp, "PE": pe}))
    forcing_df = pd.concat(f_rows, ignore_index=True)

    # Pumping record starts at week 20 (weeks 0..19 are pre-record -> facility training mean, imputed=1).
    pump_weeks = weeks[20:]
    pts_df = pd.DataFrame({
        "code_ouvrage": fac_codes + ["CAN0"],
        "source": ["groundwater"] * n_fac + ["surface"],
        "cell_id": [cell_codes[i % n_cells] for i in range(n_fac)] + [cell_codes[0]],
        "zone": ["plain"] * (n_fac + 1),
    })
    p_rows = []
    for i, fcode in enumerate(fac_codes):
        usage = "drinking water" if i % 2 == 0 else "irrigation"
        base = 500.0 * (i + 1)
        vols = base + rng.uniform(0.0, 200.0, len(pump_weeks))
        imp = np.array([wk < weeks[40] for wk in pump_weeks], dtype=bool)
        p_rows.append(pd.DataFrame({
            "code_ouvrage": fcode, "usage": usage, "week": pump_weeks,
            "volume_m3": vols, "imputed": imp,
        }))
    # Surface canal intake row for plain fallback.
    p_rows.append(pd.DataFrame({
        "code_ouvrage": "CAN0", "usage": "canals", "week": pump_weeks,
        "volume_m3": 1e5 + rng.uniform(0.0, 5e4, len(pump_weeks)), "imputed": False,
    }))
    pumping_df = pd.concat(p_rows, ignore_index=True)

    # Rivers: start at week 15, plus an internal gap at weeks 50..54 for G0.
    r_rows = []
    for g_idx, gcode in enumerate(gauge_codes):
        for w_idx in range(15, n_weeks):
            if g_idx == 0 and 50 <= w_idx <= 54:
                continue
            r_rows.append({"code_station": gcode, "week": weeks[w_idx], "q_m3s": float(rng.gamma(2.0, 4.0))})
    rivers_df = pd.DataFrame(r_rows)

    # Canal basins: start at week 20.
    canal_df = pd.DataFrame({
        "week": pump_weeks,
        "basin": "Tet",
        "volume_m3": 2e5 + rng.uniform(0.0, 1e5, len(pump_weeks)),
    })

    tables = {
        "nodes": nodes_df,
        "edges": edges_df,
        "static_edges": edges_df,
        "wells": wells_df,
        "forcing_weekly": forcing_df,
        "pumping_weekly": pumping_df,
        "pumping_points": pts_df,
        "rivers_weekly": rivers_df,
        "canal_basins_weekly": canal_df,
        "train_window": (train_start, train_end),
    }

    with patch.object(HG.statics, "training_window", return_value=(train_start, train_end, None)):
        graph_data, graph_index = HG.build_heterodata(Path("/nonexistent"), "D", tables=tables)

    x_dyn, dyn_cols, dyn_stats = S.build_dynamic_inputs(graph_data, graph_index, weeks, tables=tables)

    # Synthetic heads driven smoothly by weather + season + per-well baseline so a 3-epoch fit learns.
    rain_sig = x_dyn["weather_cell"][:, :, 0]
    t_grid = np.linspace(0.0, 6.0 * np.pi, n_weeks)
    head = np.zeros((n_wells, n_weeks), dtype=np.float64)
    for i in range(n_wells):
        smooth = pd.Series(rain_sig[i % n_cells]).rolling(8, min_periods=1).mean().to_numpy()
        head[i] = 20.0 + 3.0 * i + 1.2 * smooth + 0.6 * np.sin(t_grid + 0.3 * i) + rng.normal(0, 0.05, n_weeks)

    split_1d = np.array(
        ["warmup"] * 26 + ["train"] * 52 + ["validation"] * 28 + ["test"] * 14, dtype=object
    )
    split = np.broadcast_to(split_1d[None, :], (n_wells, n_weeks)).copy()
    tr_mask = split == "train"
    mu_1d = np.array([head[i, tr_mask[i]].mean() for i in range(n_wells)])
    sd_1d = np.maximum(np.array([head[i, tr_mask[i]].std(ddof=1) for i in range(n_wells)]), S.SD_FLOOR)
    mu = np.repeat(mu_1d[:, None], n_weeks, axis=1)
    sd = np.repeat(sd_1d[:, None], n_weeks, axis=1)

    data = {
        "codes": well_codes,
        "weeks": weeks.to_numpy(),
        "x_dyn": x_dyn,
        "head": head,
        "mu": mu,
        "sd": sd,
        "split": split,
        "core": np.ones((n_wells, n_weeks), dtype=bool),
        "placeholder_mask": np.zeros((n_wells, n_weeks), dtype=bool),
    }

    # Panel DataFrame matching seed_mean_predictions' expected columns.
    panel_rows = []
    for i, code in enumerate(well_codes):
        panel_rows.append(pd.DataFrame({
            "code_bss": code, "week": weeks, "mu": mu_1d[i], "sd": sd_1d[i],
            "head": head[i], "split": split_1d, "core": True,
        }))
    P = pd.concat(panel_rows, ignore_index=True)

    return {
        "tables": tables,
        "graph_data": graph_data,
        "graph_index": graph_index,
        "data": data,
        "P": P,
        "weeks": weeks,
        "dyn_cols": dyn_cols,
        "dyn_stats": dyn_stats,
        "train_window": (train_start, train_end),
    }


# ---------------------------------------------------------------------------
# 1. Causality, dilation schedule, TemporalGraphConv & chunking equivalence
# ---------------------------------------------------------------------------

def test_causality_and_architecture():
    # Exact receptive fields with zero holes.
    for rf in (8, 16, 52, 104, 156):
        dils = S.dilations_for_receptive_field(rf)
        assert S.receptive_field_of(dils) == rf, (rf, dils)
        covered = 1
        for d in dils:
            assert d <= covered, f"hole in dilation schedule {dils} for rf={rf}"
            covered += d

    fix = _synthetic_fixture(seed=101)
    gd = fix["graph_data"]
    x_dyn = {k: torch.from_numpy(v.copy()) for k, v in fix["data"]["x_dyn"].items()}
    dyn_dims = {k: int(v.shape[-1]) for k, v in x_dyn.items()}

    torch.manual_seed(11)
    net = S.HeteroSTGNN.from_heterodata(gd, dynamic_dims=dyn_dims, hidden=16, receptive_field=52, dropout=0.0)
    net.eval()

    with torch.no_grad():
        y_base = net(x_dyn, gd)
    assert y_base.shape == (6, 120)

    t0 = 60
    # Perturb each dynamic node type individually at week t0 and also all together.
    targets = list(x_dyn.keys()) + ["ALL"]
    for which in targets:
        x_pert = {k: v.clone() for k, v in x_dyn.items()}
        if which == "ALL":
            for k in x_pert:
                x_pert[k][:, t0, :] += 5.0
        else:
            x_pert[which][:, t0, :] += 5.0
        with torch.no_grad():
            y_pert = net(x_pert, gd)
        before_diff = float((y_pert[:, :t0] - y_base[:, :t0]).abs().max().item())
        after_diff = float((y_pert[:, t0:] - y_base[:, t0:]).abs().max().item())
        assert before_diff == 0.0, f"causality violated for {which}: max diff before t0 = {before_diff}"
        assert after_diff > 1e-5, f"perturbation of {which} at t0 had no effect on weeks >= t0"

    # TemporalGraphConv sparse path equals explicit message-passing propagate().
    torch.manual_seed(12)
    conv = S.TemporalGraphConv((8, 8), 8, aggr="add", node_dim=0)
    x_src = torch.randn(5, 12, 8, requires_grad=True)
    x_dst = torch.randn(4, 12, 8, requires_grad=True)
    ei = torch.tensor([[0, 1, 2, 3, 4, 1], [0, 0, 1, 2, 3, 0]], dtype=torch.long)
    ew = torch.tensor([0.3, 0.7, 1.2, 0.5, 0.9, 0.4], dtype=torch.float32)
    out_sparse = conv((x_src, x_dst), ei, edge_weight=ew)
    # Naive GraphConv propagate with 3D message()
    agg_naive = conv.propagate(ei, x=(x_src, x_dst), edge_weight=ew, size=(5, 4))
    out_naive = conv.lin_rel(agg_naive) + conv.lin_root(x_dst)
    conv_err = float((out_sparse - out_naive).abs().max().item())
    assert conv_err < 1e-5, f"TemporalGraphConv sparse vs naive mismatch: {conv_err}"

    # Chunked checkpointed TemporalEncoder matches unchunked outputs and gradients.
    torch.manual_seed(13)
    enc_full = S.TemporalEncoder(in_dyn=2, in_stat=3, hidden=8, receptive_field=16, dropout=0.0, chunk_size=100)
    enc_chunk = S.TemporalEncoder(in_dyn=2, in_stat=3, hidden=8, receptive_field=16, dropout=0.0, chunk_size=3)
    enc_chunk.load_state_dict(enc_full.state_dict())
    xd = torch.randn(10, 30, 2)
    xs = torch.randn(10, 3)
    enc_full.train()
    enc_chunk.train()
    o1 = enc_full(xd, xs)
    o1.mean().backward()
    o2 = enc_chunk(xd, xs)
    o2.mean().backward()
    assert torch.allclose(o1, o2, atol=1e-5, rtol=1e-5)
    for (n1, p1), (n2, p2) in zip(enc_full.named_parameters(), enc_chunk.named_parameters()):
        assert n1 == n2
        assert torch.allclose(p1.grad, p2.grad, atol=1e-5, rtol=1e-5), (n1, (p1.grad - p2.grad).abs().max().item())

    print(f"  1. causality & architecture: 0.0 exact diff before t={t0} for every node type; "
          f"TemporalGraphConv err {conv_err:.1e}; chunked checkpointed TCN matches unchunked")


# ---------------------------------------------------------------------------
# 2. Dynamic input rules (pre-record, missing, training-window standardisation)
# ---------------------------------------------------------------------------

def test_dynamic_inputs():
    fix = _synthetic_fixture(seed=102)
    x_dyn = fix["data"]["x_dyn"]
    weeks = fix["weeks"]
    t_start, t_end = fix["train_window"]
    tr_mask = np.asarray((weeks >= t_start) & (weeks <= t_end), dtype=bool)

    assert "aquifer_unit" not in x_dyn, "aquifer_unit must not have dynamic inputs"
    assert x_dyn["well"].shape == (6, 120, 2)
    assert fix["dyn_cols"]["well"] == ["season_sin", "season_cos"]
    assert x_dyn["weather_cell"].shape == (4, 120, 3)
    assert x_dyn["facility"].shape == (10, 120, 2)
    assert x_dyn["gauge"].shape == (2, 120, 2)
    assert x_dyn["canal"].shape == (1, 120, 1)

    # Facility pre-record weeks (0..19): imputed == 1.0, volume == facility's training mean (standardised).
    fac = x_dyn["facility"]
    assert np.all(fac[:, :20, 1] == 1.0), "pre-record facility weeks must have imputed=1"
    for i in range(fac.shape[0]):
        tr_mean = float(fac[i, tr_mask, 0].mean())
        assert np.allclose(fac[i, :20, 0], tr_mean, atol=1e-5), f"facility {i} pre-record != training mean"

    # Gauge missing weeks (0..14 and G0 weeks 50..54): value == 0.0, missing == 1.0.
    gauge = x_dyn["gauge"]
    assert np.all(gauge[:, :15, 0] == 0.0) and np.all(gauge[:, :15, 1] == 1.0)
    assert np.all(gauge[0, 50:55, 0] == 0.0) and np.all(gauge[0, 50:55, 1] == 1.0)
    assert np.all(gauge[1, 50:55, 1] == 0.0)

    # Standardisation uses training window only: perturbing post-train weeks leaves train inputs untouched.
    tables2 = {k: (v.copy() if isinstance(v, pd.DataFrame) else v) for k, v in fix["tables"].items()}
    post = tables2["forcing_weekly"]["week"] > t_end
    tables2["forcing_weekly"].loc[post, "rain"] += 500.0
    post_r = tables2["rivers_weekly"]["week"] > t_end
    tables2["rivers_weekly"].loc[post_r, "q_m3s"] += 500.0
    x_dyn2, _, stats2 = S.build_dynamic_inputs(fix["graph_data"], fix["graph_index"], weeks, tables=tables2)
    assert stats2 == fix["dyn_stats"], "post-training data changed training standardisation stats"
    for nt in ("weather_cell", "gauge", "facility", "canal", "well"):
        assert np.array_equal(x_dyn[nt][:, tr_mask, :], x_dyn2[nt][:, tr_mask, :]), nt

    print("  2. dynamic inputs: pre-record facility mean + imputed=1, gauge missing=0/1, "
          "training-window-only standardisation, no dynamic input on aquifer_unit")


# ---------------------------------------------------------------------------
# 3. Held-out well isolation (loss & gradients identical)
# ---------------------------------------------------------------------------

def test_held_out_well_isolation():
    fix = _synthetic_fixture(seed=103)
    gd = fix["graph_data"]
    data = fix["data"]
    x_dyn = {k: torch.from_numpy(v.copy()) for k, v in data["x_dyn"].items()}
    dyn_dims = {k: int(v.shape[-1]) for k, v in x_dyn.items()}

    torch.manual_seed(21)
    net = S.HeteroSTGNN.from_heterodata(gd, dynamic_dims=dyn_dims, hidden=16, receptive_field=52, dropout=0.0)
    net.train()

    keep_wells = np.array([True, True, True, True, False, False], dtype=bool)
    placeholder = np.zeros_like(data["placeholder_mask"])
    placeholder[0, 30:35] = True  # also verify placeholder weeks never enter loss
    obs_loss = np.isfinite(data["head"]) & (data["split"] == "train") & keep_wells[:, None] & ~placeholder
    sd_safe = np.maximum(data["sd"], S.SD_FLOOR)

    def run_grad(head_arr):
        net.zero_grad()
        y_hat = net(x_dyn, gd)
        loss = S.masked_mse_loss(y_hat, head_arr, data["mu"], sd_safe, obs_loss)
        loss.backward()
        grads = {name: p.grad.detach().clone() for name, p in net.named_parameters() if p.grad is not None}
        return float(loss.detach().item()), grads

    loss1, grads1 = run_grad(data["head"])

    # Corrupt held-out wells' heads AND placeholder weeks wildly (including NaN).
    head_bad = data["head"].copy()
    head_bad[4, :] = 1e6
    head_bad[5, :] = np.nan
    head_bad[0, 30:35] = -1e6
    loss2, grads2 = run_grad(head_bad)

    assert loss1 == loss2, f"held-out/placeholder heads changed loss: {loss1} vs {loss2}"
    assert set(grads1) == set(grads2) and len(grads1) > 0
    for name in grads1:
        assert torch.equal(grads1[name], grads2[name]), f"gradient changed for {name}"

    print(f"  3. held-out isolation: loss ({loss1:.6f}) and all {len(grads1)} parameter gradients "
          f"bit-for-bit identical under +/-1e6 and NaN on held-out wells & placeholders")


# ---------------------------------------------------------------------------
# 4. Training guard refuses without PFE_ALLOW_TRAIN=1
# ---------------------------------------------------------------------------

def test_training_guard():
    for val in (None, "0", ""):
        env = {k: v for k, v in os.environ.items() if k != S.ALLOW_TRAIN_ENV}
        if val is not None:
            env[S.ALLOW_TRAIN_ENV] = val
        with (
            patch.dict(os.environ, env, clear=True),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            for fn, argv in (
                (S.main, ["--arm", "D", "--epochs", "1", "--seeds", "0"]),
                (T.main, ["--arm", "D", "--trials", "1"]),
            ):
                try:
                    fn(argv)
                except SystemExit as exc:
                    assert S.ALLOW_TRAIN_ENV in str(exc), str(exc)
                else:
                    raise AssertionError(f"{fn.__module__} ran without {S.ALLOW_TRAIN_ENV}=1 (val={val!r})")
    print(f"  4. training guard: hetero_stgnn and tune_hstgnn refuse without {S.ALLOW_TRAIN_ENV}=1")


# ---------------------------------------------------------------------------
# 5. 3-epoch toy fit, predictions.parquet schema, replay (< 1e-5 m), config lock
# ---------------------------------------------------------------------------

def test_toy_fit_replay_and_config_lock():
    fix = _synthetic_fixture(seed=105)
    gd = fix["graph_data"]
    data = fix["data"]
    P = fix["P"]
    dyn_dims = {k: int(v.shape[-1]) for k, v in data["x_dyn"].items()}

    state = {}
    net, val_nse, n_ep, losses = S.train_seed(
        seed=0,
        data=data,
        graph_data=gd,
        epochs=3,
        lr=1e-2,
        weight_decay=1e-4,
        hidden=16,
        receptive_field=52,
        dropout=0.0,
        device="cpu",
        state_out=state,
        verbose=False,
    )
    assert n_ep == 3 and len(losses) == 3
    assert losses[-1] < losses[0], f"3-epoch toy fit did not lower training loss: {losses}"

    pz = S.predict_seed(net, data, gd, device="cpu")
    assert pz.shape == (6, 120) and np.isfinite(pz).all()

    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "hstgnn_toy"
        out.mkdir()
        args = S.build_parser().parse_args([
            "--arm", "D", "--hidden", "16", "--receptive-field", "52",
            "--dropout", "0.0", "--epochs", "3", "--lr", "0.01", "--seeds", "0", "--run", "hstgnn_toy",
        ])
        inputs = [f"{nt}:{c}" for nt in sorted(fix["dyn_cols"]) for c in fix["dyn_cols"][nt]]
        fp = write_config(out, args, inputs, {"model": "hetero_stgnn"})
        write_schema(out, {"model": "hetero_stgnn", "nodes": data["codes"], "inputs": inputs})
        save_seed_model(out, 0, state, val_nse, n_ep, fp)
        save_seed(out / "seed_0.parquet", pz, data["codes"], data["weeks"], val_nse, n_ep, fp)
        write_manifest(out, vars(args) | {"fingerprint": fp}, [0])

        pred, n_seeds = seed_mean_predictions(out, P.assign(sd=P["sd"].clip(lower=S.SD_FLOOR)), [0])
        pred_path = out / "predictions.parquet"
        pred.to_parquet(pred_path, index=False)
        saved = pd.read_parquet(pred_path)
        assert list(saved.columns) == ["code_bss", "week", "pred", "pred_seed_sd", "task", "horizon"]
        assert n_seeds == 1 and len(saved) == 6 * 120
        assert (saved["task"] == "simulation").all() and (saved["horizon"] == 0).all()
        assert np.isfinite(saved["pred"]).all()

        # Replay reproduces predictions to < 1e-5 m.
        prep_stub = {
            "data": data,
            "graph_data": gd,
            "model_kwargs": {
                "dynamic_dims": dyn_dims,
                "well_graph_idx": None,
                "hidden": 16,
                "receptive_field": 52,
                "dropout": 0.0,
                "n_spatial_layers": S.N_SPATIAL_LAYERS,
            },
        }
        replayed = S.replay(out, 0, prep=prep_stub, device="cpu")
        merged = saved.merge(replayed, on=["code_bss", "week"], suffixes=("_saved", "_replay"))
        assert len(merged) == len(saved)
        max_err = float(np.abs(merged["pred_saved"] - merged["pred_replay"]).max())
        assert max_err < 1e-5, f"replay error {max_err} >= 1e-5 m"

        # Config lock refuses a changed setting on the same run folder.
        changed = S.build_parser().parse_args([
            "--arm", "D", "--hidden", "32", "--receptive-field", "52",
            "--dropout", "0.0", "--epochs", "3", "--lr", "0.01", "--seeds", "0", "--run", "hstgnn_toy",
        ])
        try:
            write_config(out, changed, inputs, {"model": "hetero_stgnn"})
        except SystemExit as exc:
            assert "other settings" in str(exc)
        else:
            raise AssertionError("config lock accepted a changed setting")

    print(f"  5. 3-epoch toy fit & replay: loss {losses[0]:.4f} -> {losses[-1]:.4f}; "
          f"predictions.parquet columns ok; replay max err {max_err:.2e} m (< 1e-5); config lock ok")


# ---------------------------------------------------------------------------
# 6. Tuner (tune_hstgnn): 24-trial search space, 3-seed re-selection, resume
# ---------------------------------------------------------------------------

def test_tuner_mocked():
    calls = []

    def fake_prepare(args, *, verbose=False):
        assert verbose is False
        return {
            "data": {}, "graph_data": "fake", "well_graph_idx": None,
            "train_mask": None, "keep_wells": None,
        }

    def hand_score(hidden, rf, epochs, lr, seed):
        base = hidden / 64.0 + rf / 156.0 + epochs / 800.0 + lr
        # Seed 0 rewards large base; seeds 1 & 2 invert it so re-selection must change the winner.
        return base if seed == 0 else 4.0 - base

    def fake_train(seed, data, graph_data, well_graph_idx, **kwargs):
        calls.append((
            seed, kwargs["hidden"], kwargs["receptive_field"], kwargs["epochs"],
            kwargs["crop_weeks"], kwargs["amp"], kwargs["tcn_chunk"],
        ))
        val = hand_score(kwargs["hidden"], kwargs["receptive_field"], kwargs["epochs"], kwargs["lr"], seed)
        return object(), val, kwargs["epochs"], []

    with (
        TemporaryDirectory() as tmp,
        patch.dict(os.environ, {S.ALLOW_TRAIN_ENV: "1"}),
        patch.object(T, "RESULTS_DIR", Path(tmp)),
        patch.object(S, "prepare", side_effect=fake_prepare),
        patch.object(S, "train_seed", side_effect=fake_train),
        redirect_stdout(io.StringIO()),
    ):
        args = T.build_parser().parse_args(["--arm", "D", "--amp", "bf16", "--tcn-chunk", "0"])
        assert args.trials == 24
        assert args.crop_weeks is True and args.amp == "bf16" and args.tcn_chunk == 0
        best = T.run(args)
        out = Path(tmp) / "hstgnn_D_tuning"
        study = T.open_study(out, "D")
        assert len(study.trials) == 24
        assert all(t.state == TrialState.COMPLETE for t in study.trials)
        for tr in study.trials:
            p = tr.params
            assert set(p) == {"hidden", "receptive_field", "lr", "weight_decay", "dropout", "epochs"}
            assert p["hidden"] in (16, 32, 64)
            assert p["receptive_field"] in (52, 104, 156)
            assert 1e-3 <= p["lr"] <= 1e-2 and tr.distributions["lr"].log
            assert 1e-5 <= p["weight_decay"] <= 1e-2 and tr.distributions["weight_decay"].log
            assert 0.0 <= p["dropout"] <= 0.3 and not tr.distributions["dropout"].log
            assert 100 <= p["epochs"] <= 800 and isinstance(p["epochs"], int)
        # 24 seed-0 trials + 3 * 2 re-selection fits = 30 calls total, all with fixed settings.
        assert len(calls) == 30
        assert all((c[4], c[5], c[6]) == (True, "bf16", 0) for c in calls)
        assert sum(c[0] == 0 for c in calls) == 24
        assert sum(c[0] == 1 for c in calls) == sum(c[0] == 2 for c in calls) == 3
        top3 = sorted(study.trials, key=lambda t: (-t.value, t.number))[:3]
        expected_winner = min(top3, key=lambda t: (t.value, t.number))
        assert best["trial"] == expected_winner.number
        assert json.loads((out / "best.json").read_text()) == best
        # Study identity and best.json config record the three fixed settings.
        id_def = study.user_attrs["identity"]["defaults"]
        assert (id_def["crop_weeks"], id_def["amp"], id_def["tcn_chunk"]) == (True, "bf16", 0)
        assert (best["config"]["crop_weeks"], best["config"]["amp"], best["config"]["tcn_chunk"]) == (True, "bf16", 0)

        # Resume does zero extra fits.
        resumed = T.run(args)
        assert resumed == best and len(calls) == 30

        # Changing a fixed setting on the same study folder is refused.
        other = T.build_parser().parse_args(["--arm", "D", "--amp", "none", "--tcn-chunk", "0"])
        try:
            T.run(other)
        except ValueError as exc:
            assert "defaults" in str(exc)
        else:
            raise AssertionError("tuner accepted a changed fixed setting on an existing study")

    print("  6. tuner (mocked): 24-trial search space, 3-seed re-selection (30 fits total), "
          "fixed speed settings recorded & locked, resume ok")


# ---------------------------------------------------------------------------
# 7. GPU script syntax, stubbed GPU steps, and bundle contents
# ---------------------------------------------------------------------------

def test_gpu_script_and_bundle():
    subprocess.run(["bash", "-n", "scripts/run_gpu.sh"], cwd=ROOT, check=True)

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        stub = root / "python-stub"
        stub.write_text(
            '#!/usr/bin/env bash\n'
            'if [ "$1" = -m ]; then printf "MODEL allow=%s %s\\n" "${PFE_ALLOW_TRAIN:-}" "$*"; fi\n'
            'if [ "$1" = -c ] && [[ "$2" == *assemble_lwo* ]]; then printf "ASSEMBLE %s %s\\n" "$3" "$4"; fi\n'
        )
        stub.chmod(0o755)
        results = root / "results"
        arm_specs = (
            ("C", 16, {"crop_weeks": True, "amp": "bf16", "tcn_chunk": 256}),
            ("D", 32, {"crop_weeks": False, "amp": "none", "tcn_chunk": 0}),
        )
        for arm, hidden, cfg in arm_specs:
            tdir = results / f"hstgnn_{arm}_tuning"
            tdir.mkdir(parents=True)
            (tdir / "best.json").write_text(json.dumps({
                "params": {
                    "hidden": hidden, "receptive_field": 104,
                    "lr": 0.002, "weight_decay": 1e-4, "dropout": 0.1, "epochs": 200,
                },
                "config": cfg,
            }))

        def check_fixed_flags(cmd, crop_weeks, amp, tcn_chunk):
            want = "--crop-weeks" if crop_weeks else "--no-crop-weeks"
            unwanted = "--no-crop-weeks" if crop_weeks else "--crop-weeks"
            assert want in cmd and unwanted not in cmd, (want, cmd)
            assert cmd[cmd.index("--amp") + 1] == amp, (amp, cmd)
            assert cmd[cmd.index("--tcn-chunk") + 1] == str(tcn_chunk), (tcn_chunk, cmd)

        env = dict(
            os.environ,
            PY=str(stub),
            SKIP_PIP="1",
            PIN_TARGET=str(root / "pins"),
            PFE_DATASET="v5",
            PFE_RESULTS=str(results),
            STEPS="hstgnn_tune:D hstgnn:C hstgnn:E_degree:0 hstgnn:D:R2",
        )
        env.pop("HSTGNN_SEEDS", None)
        env.pop("HSTGNN_N_SEEDS", None)
        env.pop("HSTGNN_AMP", None)
        res = subprocess.run(
            ["bash", "scripts/run_gpu.sh"], cwd=ROOT, env=env,
            capture_output=True, text=True, check=True, timeout=30,
        )
        assert "failed, continuing" not in res.stdout, res.stdout + res.stderr
        model_lines = [shlex.split(ln) for ln in res.stdout.splitlines() if ln.startswith("MODEL ")]
        # Expected: 1 tune + 1 arm C R1 + 1 arm E_degree:0 R1 + 5 folds of arm D R2 = 8 commands.
        assert len(model_lines) == 8, (len(model_lines), model_lines)
        assert all(ln[1] == "allow=1" for ln in model_lines)
        tune_cmd = model_lines[0][2:]
        assert tune_cmd[:4] == ["-m", "src.models.tune_hstgnn", "--arm", "D"]
        assert tune_cmd[tune_cmd.index("--amp") + 1] == "none"
        # Default 10 seeds: 0..9; arm C carries C's fixed settings.
        c_cmd = model_lines[1][2:]
        assert "--arm" in c_cmd and c_cmd[c_cmd.index("--arm") + 1] == "C"
        assert c_cmd[c_cmd.index("--hidden") + 1] == "16"
        assert c_cmd[c_cmd.index("--seeds") + 1:] == [str(i) for i in range(10)]
        check_fixed_flags(c_cmd, True, "bf16", 256)
        # E_degree:0 reuses D's hidden=32 and D's fixed settings.
        e_cmd = model_lines[2][2:]
        assert e_cmd[e_cmd.index("--arm") + 1] == "E_degree:0"
        assert e_cmd[e_cmd.index("--hidden") + 1] == "32"
        assert e_cmd[e_cmd.index("--run") + 1] == "hstgnn_E_degree_0"
        check_fixed_flags(e_cmd, False, "none", 0)
        # D:R2 runs folds 0..4 with D's fixed settings and calls assemble_lwo.
        r2_folds = [ln[2:][ln[2:].index("--fold") + 1] for ln in model_lines[3:8]]
        assert r2_folds == ["0", "1", "2", "3", "4"]
        for ln in model_lines[3:8]:
            check_fixed_flags(ln[2:], False, "none", 0)
        assert any(ln.startswith("ASSEMBLE hstgnn_D_lwo") for ln in res.stdout.splitlines())

        # Override seeds via HSTGNN_SEEDS; f25 also carries D's fixed settings.
        env2 = dict(env, STEPS="hstgnn:D:R3_f25", HSTGNN_SEEDS="0 1 2")
        res2 = subprocess.run(
            ["bash", "scripts/run_gpu.sh"], cwd=ROOT, env=env2,
            capture_output=True, text=True, check=True, timeout=30,
        )
        assert "failed, continuing" not in res2.stdout, res2.stdout + res2.stderr
        m2 = [shlex.split(ln) for ln in res2.stdout.splitlines() if ln.startswith("MODEL ")][0][2:]
        assert m2[m2.index("--regime") + 1] == "R3_f25"
        assert m2[m2.index("--run") + 1] == "hstgnn_D_f25"
        assert m2[m2.index("--seeds") + 1:] == ["0", "1", "2"]
        check_fixed_flags(m2, False, "none", 0)

        # HSTGNN_AMP=bf16 reaches tune_hstgnn as --amp bf16.
        res_bf16 = subprocess.run(
            ["bash", "scripts/run_gpu.sh"], cwd=ROOT,
            env=dict(env, STEPS="hstgnn_tune:D", HSTGNN_AMP="bf16"),
            capture_output=True, text=True, check=True, timeout=30,
        )
        assert "failed, continuing" not in res_bf16.stdout, res_bf16.stdout + res_bf16.stderr
        m_bf16 = [shlex.split(ln) for ln in res_bf16.stdout.splitlines() if ln.startswith("MODEL ")]
        assert len(m_bf16) == 1
        assert m_bf16[0][2:][m_bf16[0][2:].index("--amp") + 1] == "bf16"

        # Invalid HSTGNN_AMP=fp16 fails the tuning step before any MODEL line is printed.
        res_fp16 = subprocess.run(
            ["bash", "scripts/run_gpu.sh"], cwd=ROOT,
            env=dict(env, STEPS="hstgnn_tune:D", HSTGNN_AMP="fp16"),
            capture_output=True, text=True, check=True, timeout=30,
        )
        assert "!! step hstgnn_tune:D failed, continuing" in res_fp16.stdout, res_fp16.stdout + res_fp16.stderr
        assert "Invalid HSTGNN_AMP=fp16" in res_fp16.stderr, res_fp16.stderr
        assert not any(ln.startswith("MODEL ") for ln in res_fp16.stdout.splitlines()), res_fp16.stdout

        # Missing config in best.json fails the final step with file name & missing keys, and no MODEL line.
        results_nocfg = root / "results_nocfg"
        nocfg_best = results_nocfg / "hstgnn_C_tuning" / "best.json"
        nocfg_best.parent.mkdir(parents=True)
        nocfg_best.write_text(json.dumps({
            "params": {
                "hidden": 16, "receptive_field": 104,
                "lr": 0.002, "weight_decay": 1e-4, "dropout": 0.1, "epochs": 200,
            }
        }))
        res_nocfg = subprocess.run(
            ["bash", "scripts/run_gpu.sh"], cwd=ROOT,
            env=dict(env, PFE_RESULTS=str(results_nocfg), STEPS="hstgnn:C"),
            capture_output=True, text=True, check=True, timeout=30,
        )
        assert "!! step hstgnn:C failed, continuing" in res_nocfg.stdout, res_nocfg.stdout + res_nocfg.stderr
        assert str(nocfg_best) in res_nocfg.stderr, res_nocfg.stderr
        for key in ("crop_weeks", "amp", "tcn_chunk"):
            assert key in res_nocfg.stderr, (key, res_nocfg.stderr)
        assert not any(ln.startswith("MODEL ") for ln in res_nocfg.stdout.splitlines()), res_nocfg.stdout

        # HSTGNN_AMP=none at a final step whose tuning used bf16 fails before any MODEL line.
        res_mismatch = subprocess.run(
            ["bash", "scripts/run_gpu.sh"], cwd=ROOT,
            env=dict(env, STEPS="hstgnn:C", HSTGNN_AMP="none"),
            capture_output=True, text=True, check=True, timeout=30,
        )
        assert "!! step hstgnn:C failed, continuing" in res_mismatch.stdout, res_mismatch.stdout + res_mismatch.stderr
        assert "HSTGNN_AMP='none'" in res_mismatch.stderr and "amp='bf16'" in res_mismatch.stderr, res_mismatch.stderr
        assert not any(ln.startswith("MODEL ") for ln in res_mismatch.stdout.splitlines()), res_mismatch.stdout

        # Partial config (missing tcn_chunk) fails naming the file and the missing key; matching HSTGNN_AMP=bf16 succeeds.
        nocfg_best.write_text(json.dumps({
            "params": {
                "hidden": 16, "receptive_field": 104,
                "lr": 0.002, "weight_decay": 1e-4, "dropout": 0.1, "epochs": 200,
            },
            "config": {"crop_weeks": True, "amp": "bf16"},
        }))
        res_partial = subprocess.run(
            ["bash", "scripts/run_gpu.sh"], cwd=ROOT,
            env=dict(env, PFE_RESULTS=str(results_nocfg), STEPS="hstgnn:C"),
            capture_output=True, text=True, check=True, timeout=30,
        )
        assert "!! step hstgnn:C failed, continuing" in res_partial.stdout, res_partial.stdout + res_partial.stderr
        assert str(nocfg_best) in res_partial.stderr and "tcn_chunk" in res_partial.stderr, res_partial.stderr
        assert not any(ln.startswith("MODEL ") for ln in res_partial.stdout.splitlines()), res_partial.stdout

        res_match = subprocess.run(
            ["bash", "scripts/run_gpu.sh"], cwd=ROOT,
            env=dict(env, STEPS="hstgnn:C", HSTGNN_AMP="bf16"),
            capture_output=True, text=True, check=True, timeout=30,
        )
        assert "failed, continuing" not in res_match.stdout, res_match.stdout + res_match.stderr
        m_match = [shlex.split(ln) for ln in res_match.stdout.splitlines() if ln.startswith("MODEL ")]
        assert len(m_match) == 1
        check_fixed_flags(m_match[0][2:], True, "bf16", 256)

    from scripts.make_gpu_bundle import bundle_files
    from src.config import DATASET, PROCESSED

    files = set(bundle_files())
    export = PROCESSED / "kg" / f"export_{DATASET}_main"
    for needed in (
        export / "nodes.parquet",
        export / "edges_C.parquet",
        export / "edges_D.parquet",
        export / "manifest.json",
        ROOT / "tests" / "test_hetero_stgnn.py",
    ):
        assert needed in files, f"missing from gpu bundle: {needed}"
    # every bundled base panel travels with its identity record (features.check_panel_cache)
    panels = [f for f in files if f.parent.name == "_cache" and f.suffix == ".parquet"]
    for panel in panels:
        if panel.with_suffix(".json").exists():
            assert panel.with_suffix(".json") in files, f"identity record missing from gpu bundle: {panel}"

    print("  7. GPU runner & bundle: bash -n ok, hstgnn_tune/hstgnn steps + R2 assembly + "
          "HSTGNN_SEEDS ok, bundle includes nodes/edges_C/edges_D/controls")


# ---------------------------------------------------------------------------
# 8. Week crop exactness on real v5 export (float64) and 3-step toy fit
# ---------------------------------------------------------------------------

def test_crop_exactness_real_v5():
    """Real v5 export (arm D, hidden 16, rf 52) at init in float64: max |diff| <= 1e-9."""
    args = S.build_parser().parse_args(["--arm", "D", "--hidden", "16", "--receptive-field", "52"])
    prep = S.prepare(args, verbose=False)
    data = prep["data"]
    gd = prep["graph_data"]
    weeks = pd.DatetimeIndex(data["weeks"])
    start, first_needed = S.first_needed_week(data, 52)
    assert start > 0 and first_needed > start

    torch.manual_seed(0)
    net = S.HeteroSTGNN.from_heterodata(gd, **prep["model_kwargs"]).double()
    net.eval()

    y_full = S.predict_seed(net, data, gd, device="cpu", crop_weeks=False)
    y_crop = S.predict_seed(net, data, gd, device="cpu", crop_weeks=True)
    assert y_full.shape == y_crop.shape == (len(data["codes"]), len(weeks))
    assert y_full.dtype == np.float64 and y_crop.dtype == np.float64
    assert np.isnan(y_crop[:, :start]).all(), "cropped weeks before start must be NaN"
    assert np.isfinite(y_crop[:, start:]).all(), "un-cropped weeks from start must be finite"

    max_diff = float(np.abs(y_full[:, first_needed:] - y_crop[:, first_needed:]).max())
    assert max_diff <= 1e-9, f"real v5 float64 crop max |diff| = {max_diff:.2e} > 1e-9"
    print(
        f"  8. real v5 crop exactness (arm D, d=16, rf=52, float64): "
        f"first_needed={first_needed} ({weeks[first_needed].date()}), "
        f"start={start} ({weeks[start].date()}), kept={len(weeks) - start}/{len(weeks)} weeks, "
        f"max |diff|={max_diff:.2e} (<= 1e-9), cropped weeks all NaN"
    )


def test_crop_training_and_replay_toy():
    """3 optimiser steps with and without crop give identical losses and parameters (tol 1e-6)."""
    fix = _synthetic_fixture(seed=108)
    gd = fix["graph_data"]
    data = fix["data"]
    P = fix["P"]
    dyn_dims = {k: int(v.shape[-1]) for k, v in data["x_dyn"].items()}
    # On the toy fixture first_needed=26, so rf=16 gives start=11 > 0 (11 weeks dropped).
    rf = 16
    start, first_needed = S.first_needed_week(data, rf)
    assert start == 11 and first_needed == 26

    common = dict(
        seed=0,
        data=data,
        graph_data=gd,
        epochs=3,
        lr=1e-3,
        weight_decay=1e-4,
        hidden=16,
        receptive_field=rf,
        dropout=0.0,
        device="cpu",
        verbose=False,
    )
    state_crop = {}
    net_full, val_full, _, losses_full = S.train_seed(crop_weeks=False, **common)
    net_crop, val_crop, _, losses_crop = S.train_seed(crop_weeks=True, state_out=state_crop, **common)

    loss_diff = float(np.abs(np.array(losses_full) - np.array(losses_crop)).max())
    assert loss_diff <= 1e-6, f"crop vs uncropped losses differ by {loss_diff:.2e}"
    assert abs(val_full - val_crop) <= 1e-6, f"val NSE differs: {val_full} vs {val_crop}"

    max_param_diff = 0.0
    for (n1, p1), (n2, p2) in zip(net_full.named_parameters(), net_crop.named_parameters()):
        assert n1 == n2
        d = float((p1 - p2).abs().max().item())
        max_param_diff = max(max_param_diff, d)
        assert d <= 1e-6, f"parameter {n1} differs by {d:.2e} > 1e-6"

    pz_full = S.predict_seed(net_full, data, gd, device="cpu", crop_weeks=False)
    pz_crop = S.predict_seed(net_crop, data, gd, device="cpu", crop_weeks=True)
    assert pz_crop.shape == (6, 120) and pz_crop.dtype == np.float32
    assert np.isnan(pz_crop[:, :start]).all()
    assert np.isfinite(pz_crop[:, start:]).all()
    assert float(np.abs(pz_full[:, first_needed:] - pz_crop[:, first_needed:]).max()) <= 1e-5

    # Verify save_seed -> seed_mean_predictions -> replay with NaN cropped weeks.
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "hstgnn_cropped_toy"
        out.mkdir()
        args = S.build_parser().parse_args([
            "--arm", "D", "--hidden", "16", "--receptive-field", str(rf),
            "--dropout", "0.0", "--epochs", "3", "--lr", "0.01", "--seeds", "0",
            "--crop-weeks", "--run", "hstgnn_cropped_toy",
        ])
        inputs = [f"{nt}:{c}" for nt in sorted(fix["dyn_cols"]) for c in fix["dyn_cols"][nt]]
        fp = write_config(out, args, inputs, {"model": "hetero_stgnn"})
        save_seed_model(out, 0, state_crop, val_crop, 3, fp)
        save_seed(out / "seed_0.parquet", pz_crop, data["codes"], data["weeks"], val_crop, 3, fp)
        pred, n_seeds = seed_mean_predictions(out, P.assign(sd=P["sd"].clip(lower=S.SD_FLOOR)), [0])
        assert n_seeds == 1 and len(pred) == 6 * (120 - start) and np.isfinite(pred["pred"]).all()

        prep_stub = {
            "data": data,
            "graph_data": gd,
            "model_kwargs": {
                "dynamic_dims": dyn_dims,
                "well_graph_idx": None,
                "hidden": 16,
                "receptive_field": rf,
                "dropout": 0.0,
                "n_spatial_layers": S.N_SPATIAL_LAYERS,
                "chunk_size": S.TCN_NODE_CHUNK,
            },
        }
        replayed = S.replay(out, 0, prep=prep_stub, device="cpu")
        assert replayed["pred"].isna().sum() == 6 * start
        merged = pred.merge(replayed, on=["code_bss", "week"], suffixes=("_saved", "_replay"))
        assert len(merged) == len(pred)
        assert float(np.abs(merged["pred_saved"] - merged["pred_replay"]).max()) < 1e-5

    print(
        f"  9. toy crop training & replay (rf={rf}, start={start}): 3-step max loss diff {loss_diff:.2e}, "
        f"max param diff {max_param_diff:.2e} (<= 1e-6); NaN warmup weeks handled by save/mean/replay"
    )


# ---------------------------------------------------------------------------
# 10. bf16 mixed precision on CPU (fp32 sparse product + fp32 predictions)
# ---------------------------------------------------------------------------

def test_bf16_cpu():
    """amp='bf16' runs forward+backward on CPU, keeps sparse.mm in fp32, outputs fp32 predictions."""
    fix = _synthetic_fixture(seed=110)
    gd = fix["graph_data"]
    data = fix["data"]
    dyn_dims = {k: int(v.shape[-1]) for k, v in data["x_dyn"].items()}
    x_dyn_t = {k: torch.from_numpy(v.copy()) for k, v in data["x_dyn"].items()}

    torch.manual_seed(31)
    net = S.HeteroSTGNN.from_heterodata(gd, dynamic_dims=dyn_dims, hidden=16, receptive_field=16, dropout=0.0, chunk_size=2)
    net.eval()
    with torch.no_grad():
        y_fp32 = net(x_dyn_t, gd)

    recorded_dtypes = []
    real_sparse_mm = torch.sparse.mm

    def spy_sparse_mm(mat1, mat2):
        recorded_dtypes.append((mat1.dtype, mat2.dtype))
        return real_sparse_mm(mat1, mat2)

    with patch.object(torch.sparse, "mm", side_effect=spy_sparse_mm):
        with torch.no_grad(), S._amp_context(torch.device("cpu"), "bf16"):
            y_bf16 = net(x_dyn_t, gd)
        # Forward + backward with checkpointing (chunk_size=2) under bf16 autocast.
        net.train()
        net.zero_grad()
        with S._amp_context(torch.device("cpu"), "bf16"):
            y_tr = net(x_dyn_t, gd)
            loss = (y_tr.float() ** 2).mean()
        assert loss.dtype == torch.float32
        loss.backward()
        grads = [p.grad for p in net.parameters() if p.grad is not None]
        assert len(grads) > 0 and all(torch.isfinite(g).all() for g in grads)

        # Also exercise train_seed(..., amp="bf16") end to end on CPU.
        net_trained, val_nse, _, losses = S.train_seed(
            seed=0,
            data=data,
            graph_data=gd,
            epochs=2,
            lr=1e-2,
            hidden=16,
            receptive_field=16,
            dropout=0.0,
            amp="bf16",
            tcn_chunk=2,
            device="cpu",
            verbose=False,
        )

    assert len(recorded_dtypes) > 0, "torch.sparse.mm was not invoked"
    assert all(dt == (torch.float32, torch.float32) for dt in recorded_dtypes), f"non-fp32 sparse.mm: {set(recorded_dtypes)}"
    assert np.isfinite(val_nse) and all(np.isfinite(losses))

    init_diff = float((y_bf16.float() - y_fp32).abs().max().item())
    # bfloat16 has 7 mantissa bits (~0.8% relative rounding per layer), so across TCN + 2 GNN
    # layers + decoder a 0.05 tolerance on standardised z-units verifies numeric agreement.
    assert init_diff < 5e-2, f"bf16 vs fp32 init max |diff| = {init_diff:.3e} >= 5e-2"

    pz = S.predict_seed(net_trained, data, gd, device="cpu", crop_weeks=True)
    assert pz.dtype == np.float32, f"predict_seed returned {pz.dtype}, expected float32"
    # Even if called inside an active bf16 autocast, predict_seed must stay float32.
    with S._amp_context(torch.device("cpu"), "bf16"):
        pz_nested = S.predict_seed(net_trained, data, gd, device="cpu", crop_weeks=True)
    assert pz_nested.dtype == np.float32
    assert np.array_equal(pz, pz_nested, equal_nan=True)

    print(
        f" 10. bf16 CPU: {len(recorded_dtypes)} sparse.mm calls all float32; "
        f"init max |bf16 - fp32| = {init_diff:.3e} (< 5e-2); predict_seed stays float32"
    )


# ---------------------------------------------------------------------------
# 11. tcn_chunk=0 equivalence on full HeteroSTGNN (outputs & gradients)
# ---------------------------------------------------------------------------

def test_tcn_chunk_zero_equivalence():
    """tcn_chunk=0 matches chunked/checkpointed outputs and gradients when N_nodes > chunk."""
    fix = _synthetic_fixture(seed=111)
    gd = fix["graph_data"]
    data = fix["data"]
    dyn_dims = {k: int(v.shape[-1]) for k, v in data["x_dyn"].items()}
    x_dyn_t = {k: torch.from_numpy(v.copy()) for k, v in data["x_dyn"].items()}
    # Toy fixture has 10 facilities, 6 wells, 4 weather cells: all > chunk_size=2.
    assert x_dyn_t["facility"].shape[0] == 10 > 2

    torch.manual_seed(41)
    net_chunk = S.HeteroSTGNN.from_heterodata(
        gd, dynamic_dims=dyn_dims, hidden=16, receptive_field=16, dropout=0.0, chunk_size=2
    )
    net_nockpt = S.HeteroSTGNN.from_heterodata(
        gd, dynamic_dims=dyn_dims, hidden=16, receptive_field=16, dropout=0.0, chunk_size=0
    )
    net_nockpt.load_state_dict(net_chunk.state_dict())

    net_chunk.train()
    net_nockpt.train()
    y1 = net_chunk(x_dyn_t, gd)
    y1.pow(2).mean().backward()
    y2 = net_nockpt(x_dyn_t, gd)
    y2.pow(2).mean().backward()

    out_diff = float((y1 - y2).abs().max().item())
    assert torch.allclose(y1, y2, atol=1e-5, rtol=1e-5), f"tcn_chunk=0 output diff {out_diff:.2e}"
    max_gdiff = 0.0
    n_grads = 0
    for (n1, p1), (n2, p2) in zip(net_chunk.named_parameters(), net_nockpt.named_parameters()):
        assert n1 == n2
        assert (p1.grad is None) == (p2.grad is None), n1
        if p1.grad is None:
            continue
        n_grads += 1
        gd_err = float((p1.grad - p2.grad).abs().max().item())
        max_gdiff = max(max_gdiff, gd_err)
        assert torch.allclose(p1.grad, p2.grad, atol=1e-5, rtol=1e-5), (n1, gd_err)
    assert n_grads > 0

    print(
        f" 11. tcn_chunk=0 vs chunk=2 (N_fac=10): max output diff {out_diff:.2e}, "
        f"max grad diff {max_gdiff:.2e}"
    )


# ---------------------------------------------------------------------------
# 12. Config backward compatibility, new keys, and profile error handling
# ---------------------------------------------------------------------------

def test_config_legacy_and_profile():
    """Old config without the 3 keys loads as (False, 'none', 256); new config records & locks them."""
    fix = _synthetic_fixture(seed=112)
    gd = fix["graph_data"]
    data = fix["data"]
    dyn_dims = {k: int(v.shape[-1]) for k, v in data["x_dyn"].items()}
    rf = 16  # start=11 > 0 on toy fixture

    old_cfg = {
        "arm": "D",
        "policy": "main",
        "regime": "R1",
        "hidden": 16,
        "receptive_field": rf,
        "dropout": 0.0,
        "epochs": 2,
        "lr": 0.01,
        "weight_decay": 1e-4,
        "seeds": [0],
    }
    loaded_old = S.args_from_config(old_cfg)
    assert loaded_old.crop_weeks is False, loaded_old.crop_weeks
    assert loaded_old.amp == "none", loaded_old.amp
    assert loaded_old.tcn_chunk == 256, loaded_old.tcn_chunk

    # An old run folder without those keys replays as uncropped (all 120 weeks finite).
    torch.manual_seed(51)
    net = S.HeteroSTGNN.from_heterodata(gd, dynamic_dims=dyn_dims, hidden=16, receptive_field=rf, dropout=0.0)
    with TemporaryDirectory() as tmp:
        old_dir = Path(tmp) / "legacy_run"
        old_dir.mkdir()
        (old_dir / "config.json").write_text(json.dumps(old_cfg), encoding="utf-8")
        save_seed_model(old_dir, 0, net.state_dict(), 0.5, 2, "legacyfp")
        prep_stub = {
            "data": data,
            "graph_data": gd,
            "model_kwargs": {
                "dynamic_dims": dyn_dims,
                "well_graph_idx": None,
                "hidden": 16,
                "receptive_field": rf,
                "dropout": 0.0,
                "n_spatial_layers": S.N_SPATIAL_LAYERS,
                "chunk_size": 256,
            },
        }
        rep_old = S.replay(old_dir, 0, prep=prep_stub, device="cpu")
        assert np.isfinite(rep_old["pred"]).all(), "legacy config without crop_weeks must replay uncropped"

        # New config records the three keys and config lock rejects changes to any of them.
        new_dir = Path(tmp) / "new_run"
        new_dir.mkdir()
        args_new = S.build_parser().parse_args([
            "--arm", "D", "--hidden", "16", "--receptive-field", str(rf),
            "--crop-weeks", "--amp", "bf16", "--tcn-chunk", "0", "--run", "new_run",
        ])
        write_config(new_dir, args_new, ["well:season_sin"], {"model": "hetero_stgnn"})
        saved_cfg = json.loads((new_dir / "config.json").read_text(encoding="utf-8"))
        assert saved_cfg["crop_weeks"] is True
        assert saved_cfg["amp"] == "bf16"
        assert saved_cfg["tcn_chunk"] == 0
        reloaded = S.args_from_config(saved_cfg)
        assert (reloaded.crop_weeks, reloaded.amp, reloaded.tcn_chunk) == (True, "bf16", 0)

        for flag_override in (["--no-crop-weeks"], ["--amp", "none"], ["--tcn-chunk", "128"]):
            base = ["--arm", "D", "--hidden", "16", "--receptive-field", str(rf),
                    "--crop-weeks", "--amp", "bf16", "--tcn-chunk", "0", "--run", "new_run"]
            mutated = S.build_parser().parse_args(base + flag_override)
            try:
                write_config(new_dir, mutated, ["well:season_sin"], {"model": "hetero_stgnn"})
            except SystemExit as exc:
                assert "other settings" in str(exc)
            else:
                raise AssertionError(f"config lock accepted override {flag_override}")

    # Profile: uses hetero_stgnn's first_needed_week, keeps crop_bf16_nockpt, --settings works,
    # and any RuntimeError is recorded under "error" while continuing.
    assert P_PROF.first_needed_week is S.first_needed_week
    assert "crop_bf16_nockpt" in P_PROF.VARIANTS
    assert P_PROF._resolve_settings(["heavy"]) == ["heavy"]
    assert P_PROF._resolve_settings(["typical"]) == ["typical"]
    assert P_PROF._resolve_settings(["both"]) == ["heavy", "typical"]

    def fake_time_variant(prep, setting, variant, dev, warmup, steps):
        if variant["amp"]:
            raise RuntimeError("simulated bf16 error")
        return {"s_per_step": 0.1, "weeks": 100, "crop_start": 10, "peak_gb": 1.0,
                "loss_first": 1.0, "loss_last": 0.5}

    with (
        TemporaryDirectory() as tmp,
        patch.dict(os.environ, {S.ALLOW_TRAIN_ENV: "1"}),
        patch.object(P_PROF, "OUT", Path(tmp)),
        patch.object(torch.cuda, "is_available", return_value=True),
        patch.object(torch.cuda, "get_device_name", return_value="Fake GPU"),
        patch.object(torch.cuda, "empty_cache", return_value=None),
        patch.object(S, "prepare", return_value={"data": data, "graph_data": gd, "well_graph_idx": None,
                                                 "train_mask": data["split"] == "train",
                                                 "keep_wells": np.ones(6, dtype=bool)}),
        patch.object(P_PROF, "crop_exactness", return_value=0.0),
        patch.object(P_PROF, "time_variant", side_effect=fake_time_variant),
        redirect_stdout(io.StringIO()),
    ):
        P_PROF.main(["--arms", "D", "--settings", "heavy", "--warmup", "1", "--steps", "1"])
        prof_out = json.loads((Path(tmp) / "Fake_GPU.json").read_text(encoding="utf-8"))
        assert len(prof_out["runs"]) == len(P_PROF.VARIANTS)
        errs = [r for r in prof_out["runs"] if "error" in r]
        oks = [r for r in prof_out["runs"] if "s_per_step" in r]
        assert len(errs) == 2 and len(oks) == 3
        assert all(r["error"] == "RuntimeError: simulated bf16 error" for r in errs)

    print(" 12. config legacy/new & profile: old config loads (False, 'none', 256) and replays uncropped; "
          "new config records & locks keys; profile records RuntimeError and continues")


def test_profile_grid_loop():
    """hstgnn_profile --grid times every (hidden, receptive field) pair of the tuner's space for the chosen variants
    (stubbed timing and preparation: no fit, no GPU) and refuses unknown variants."""
    import json as _json
    from tempfile import TemporaryDirectory as _TD
    from unittest.mock import patch as _patch

    from src.models import hstgnn_profile as HP

    assert HP.build_parser().parse_args(["--grid"]).grid == []
    assert HP.build_parser().parse_args(["--grid", "crop", "crop_bf16"]).grid == ["crop", "crop_bf16"]
    calls = []

    def fake_time(prep, setting, variant, dev, warmup, steps):
        calls.append((setting["hidden"], setting["receptive_field"], variant["amp"]))
        return {"s_per_step": 0.01 * setting["hidden"], "weeks": 1200, "peak_gb": 1.0}

    with _TD() as directory, _patch.object(HP.S, "prepare", return_value={}), \
            _patch.object(HP, "time_variant", side_effect=fake_time):
        record = {"runs": []}
        path = Path(directory) / "grid.json"
        HP.time_grid("C", ["crop", "crop_bf16"], "cpu", 1, 2, record, path)
        saved = _json.loads(path.read_text())
    pairs = {(h, rf) for h, rf, _ in calls}
    assert pairs == {(h, rf) for h in S.HIDDEN_CHOICES for rf in S.RECEPTIVE_FIELD_CHOICES}
    assert len(calls) == 2 * len(pairs) and len(saved["runs"]) == len(calls)
    assert all(r["grid"] and r["arm"] == "C" for r in saved["runs"])
    print("  profile --grid: every (hidden, receptive field) pair timed per variant")


if __name__ == "__main__":
    optuna.logging.set_verbosity(optuna.logging.ERROR)
    t0 = time.perf_counter()
    for fn in (
        test_causality_and_architecture,
        test_dynamic_inputs,
        test_held_out_well_isolation,
        test_training_guard,
        test_toy_fit_replay_and_config_lock,
        test_tuner_mocked,
        test_gpu_script_and_bundle,
        test_crop_exactness_real_v5,
        test_crop_training_and_replay_toy,
        test_bf16_cpu,
        test_tcn_chunk_zero_equivalence,
        test_config_legacy_and_profile,
        test_profile_grid_loop,
    ):
        fn()
    print(f"test_hetero_stgnn: all checks passed ({time.perf_counter() - t0:.2f}s)")
