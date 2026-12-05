"""Unit and real-graph plumbing tests for black-box Hetero-STGNN explanations (R5.3, T111/T113).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_blackbox_explain

Checks:
1. Linear test model with the ``HeteroSTGNN`` interface:
   - IG equals ``(input - reference) * weight`` exactly (per node and per report group,
     splitting facility pumping per target well into ``pumping_attributed``,
     ``pumping_unattributed``, and ``pumping_indirect``);
   - exact completeness (``< 1e-6 m``) and exact causality (0.0 after target window end);
   - exact linear fidelity+/− and zero superposition error;
   - strictly ISO-week-periodic calendar input equals its own reference and receives exact 0.0 IG.
2. Dedicated pumping-split toy graph (one attributed, one unattributed, one 2-hop indirect-only,
   and one disconnected facility with no path at all):
   - on the linear test model, the three pumping group sums equal the exact contributions of
     their facilities, add up to the old single pumping total, and match node-subset interventions;
   - on a toy 2-layer ``HeteroSTGNN``, the disconnected facility gets exact 0.0 attribution and
     0.0 intervention shift while the indirect-only facility enters ``pumping_indirect``;
   - ``facility_groups_for_well`` refuses a facility with both direct edge types to the same well.
3. Toy ``HeteroSTGNN`` on the synthetic 6-well fixture (5 toy training epochs, validation window):
   - IG completeness relative error ``< 1e-2`` at ``n_steps=64`` (both gausslegendre and
     riemann_middle);
   - exact causality (every week strictly after window end has attribution ``0.0``);
   - ``HeteroSTGNNEdgeMaskWrapper`` matches unmasked output to ``< 1e-6 m`` at ``+inf`` masks
     and matches deterministic ``relation_occlusion`` to ``< 1e-6 m`` at ``-inf`` masks;
   - GNNExplainer produces finite 2-hop edge masks in ``[0, 1]`` and exact 0 outside 2-hop;
   - fidelity+/− matches both ``|h_keep - h_orig|`` and ``|total_anom - anom_keep_only|``;
   - CLI writes parquet + JSON on a toy black-box run and refuses a non-black-box run folder.
4. Real v5 graph from ``hetero_stgnn.prepare()`` (arms C and D, untrained seeded model, one core
   well ``10964X0119/NYLS-1``, validation window ``2020-06-01:2020-09-30``, ``n_steps=4``,
   GNNExplainer ``epochs=5``):
   - every real v5 dynamic column is mapped exactly once in ``BLACKBOX_DRIVER_GROUPS`` (with
     facility columns mapped to the neutral ``"pumping"`` marker);
   - prints facility counts per pumping kind for ``10964X0119/NYLS-1`` in arms C and D (C has
     no ``pumping_unattributed`` edges, so its unattributed count is 0);
   - finite outputs, valid shapes, completeness error and per-step IG CPU run time printed.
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
import torch.nn as nn
from torch_geometric.data import HeteroData

from src.config import ROOT
from src.explain import blackbox as BB
from src.explain.contributions import _iso_week_of_year
from src.models import hetero_stgnn as S
from src.models.lstm import save_seed, save_seed_model, write_config
from tests.test_hetero_stgnn import _synthetic_fixture

VAL_WINDOW_REAL = "2020-06-01:2020-09-30"
REAL_WELL = "10964X0119/NYLS-1"


# ---------------------------------------------------------------------------
# Linear test model with the HeteroSTGNN forward(x_dyn, graph_data) interface
# ---------------------------------------------------------------------------

class LinearCausalTestModel(nn.Module):
    """Causal linear model mapping ``x_dyn[nt]`` ``(N_nt, T, F_nt)`` -> ``(N_wells, T)``.

    At week ``t``, output for well ``w`` is:
        ``bias[w] + sum_{nt, n, f} weight[nt][w, n, f] * (0.6 * x[n, t, f] + 0.4 * x[n, t-1, f])``
    so it has receptive field 2, is strictly causal, and its Integrated Gradients from ``x_ref``
    to ``x`` equal ``(x - x_ref) * exact_linear_sensitivity`` identically at any ``n_steps``.
    """

    def __init__(self, n_wells: int, x_dyn_shapes: dict[str, tuple[int, int]], seed: int = 7):
        super().__init__()
        self.n_wells = int(n_wells)
        self.receptive_field = 2
        self.node_types = list(x_dyn_shapes.keys())
        self.dynamic_dims = {nt: int(f) for nt, (_, f) in x_dyn_shapes.items()}
        gen = torch.Generator().manual_seed(seed)
        self.bias = nn.Parameter(torch.randn(self.n_wells, generator=gen) * 0.2)
        self.weights = nn.ParameterDict()
        for nt, (n_nodes, n_feat) in x_dyn_shapes.items():
            w = torch.randn((self.n_wells, int(n_nodes), int(n_feat)), generator=gen) * 0.15
            self.weights[nt] = nn.Parameter(w)

    def forward(self, x_dyn: dict[str, torch.Tensor], graph_data=None) -> torch.Tensor:
        sample = next(iter(x_dyn.values()))
        n_weeks = int(sample.shape[1])
        out = self.bias[:, None].expand(self.n_wells, n_weeks).clone()
        for nt in self.node_types:
            x = x_dyn[nt]  # (N_nt, T, F)
            x_prev = torch.cat([torch.zeros_like(x[:, :1, :]), x[:, :-1, :]], dim=1)
            eff = 0.6 * x + 0.4 * x_prev
            # (W, N, F) x (N, T, F) -> (W, T)
            out = out + torch.einsum("wnf,ntf->wt", self.weights[nt], eff)
        return out


def _exact_linear_attributions(
    model: LinearCausalTestModel,
    x_dyn: dict[str, np.ndarray],
    x_ref: dict[str, np.ndarray],
    well_idx: int,
    t_idx: np.ndarray,
    sd_safe_w: float,
    graph_data=None,
) -> tuple[dict[str, np.ndarray], dict[str, float]]:
    """Closed-form ``(x - x_ref) * d(target_m)/dx`` for ``LinearCausalTestModel``."""
    n_t = len(t_idx)
    t_set = set(int(t) for t in t_idx)
    n_weeks = next(iter(x_dyn.values())).shape[1]
    # Sensitivity of mean_{t in t_idx} (0.6 * x[t] + 0.4 * x[t-1]) to x[tau]:
    time_w = np.zeros(n_weeks, dtype=np.float64)
    for tau in range(n_weeks):
        c = 0.0
        if tau in t_set:
            c += 0.6
        if (tau + 1) in t_set:
            c += 0.4
        time_w[tau] = c / n_t

    fac_groups = (
        BB.facility_groups_for_well(graph_data, well_idx)
        if graph_data is not None and "facility" in model.node_types
        else None
    )

    per_nt: dict[str, np.ndarray] = {}
    by_group: dict[str, float] = {}
    for nt in model.node_types:
        w = model.weights[nt][well_idx].detach().cpu().numpy().astype(np.float64)  # (N, F)
        diff = x_dyn[nt].astype(np.float64) - x_ref[nt].astype(np.float64)  # (N, T, F)
        attr = sd_safe_w * diff * w[:, None, :] * time_w[None, :, None]
        per_nt[nt] = attr
        cols = S.DYNAMIC_CHANNELS[nt]
        for j, col in enumerate(cols):
            marker = BB.BLACKBOX_DRIVER_GROUPS[(nt, col)]
            if marker == BB.PUMPING_MARKER:
                if fac_groups is None:
                    raise ValueError("graph_data is required to split facility pumping in _exact_linear_attributions")
                for pg in BB.PUMPING_REPORT_GROUPS:
                    by_group.setdefault(pg, 0.0)
                per_fac = attr[:, :, j].sum(axis=1)
                for fi, fval in enumerate(per_fac):
                    by_group[fac_groups[fi]] += float(fval)
            else:
                by_group[marker] = by_group.get(marker, 0.0) + float(attr[:, :, j].sum())
    return per_nt, by_group


def test_linear_model_exactness_and_calendar_zero():
    """IG on a linear model equals (x - x_ref) * weight exactly; periodic calendar gets 0.0."""
    fix = _synthetic_fixture(seed=301)
    data = {k: (dict(v) if isinstance(v, dict) else v) for k, v in fix["data"].items()}
    weeks = fix["weeks"]
    tr_win = fix["train_window"]
    target = (str(weeks[82].date()), str(weeks[95].date()))  # validation weeks
    t_idx = np.where((weeks >= target[0]) & (weeks <= target[1]))[0]

    # Replace well calendar terms with strictly ISO-week-periodic sin/cos so x_ref == x identically.
    woy = _iso_week_of_year(weeks).astype(np.float64)
    phase = 2.0 * np.pi * (woy - 1.0) / 52.0
    cal = np.stack([np.sin(phase), np.cos(phase)], axis=-1).astype(np.float32)  # (T, 2)
    x_dyn = {k: v.copy() for k, v in data["x_dyn"].items()}
    x_dyn["well"] = np.broadcast_to(cal[None, :, :], x_dyn["well"].shape).copy()
    data["x_dyn"] = x_dyn

    x_ref = BB.reference_inputs(x_dyn, weeks, tr_win)
    # Periodic calendar input equals its own reference to float32 precision.
    cal_diff = float(np.abs(x_dyn["well"] - x_ref["well"]).max())
    assert cal_diff < 1e-6, f"ISO-week periodic calendar differed from reference by {cal_diff}"

    shapes = {nt: (arr.shape[0], arr.shape[2]) for nt, arr in x_dyn.items()}
    lin = LinearCausalTestModel(len(data["codes"]), shapes, seed=17).double()
    lin.eval()

    ig_res = BB.integrated_gradients(
        lin,
        data,
        fix["graph_data"],
        target,
        wells=["W0", "W1"],
        x_ref=x_ref,
        n_steps=4,
        method="gausslegendre",
        crop_weeks=False,
        return_raw=True,
    )

    # Exactness against hand-computed (x - x_ref) * weight, completeness, causality, calendar == 0.
    max_group_err = 0.0
    max_node_err = 0.0
    by_g = ig_res["by_group"].set_index(["code_bss", "report_group"])["attr_m"]
    by_n = ig_res["by_node"].set_index(["code_bss", "node_type", "node_idx"])["attr_m"]
    for wi, code in enumerate(["W0", "W1"]):
        _, sd_w = BB._well_stats_for(data, wi)
        exact_nt, exact_grp = _exact_linear_attributions(
            lin, x_dyn, x_ref, wi, t_idx, sd_w, graph_data=fix["graph_data"]
        )
        for rg, exp_val in exact_grp.items():
            got = float(by_g.loc[(code, rg)])
            max_group_err = max(max_group_err, abs(got - exp_val))
        for nt, arr in exact_nt.items():
            per_node = arr.sum(axis=(1, 2))
            for ni, exp_v in enumerate(per_node):
                got_v = float(by_n.loc[(code, nt, ni)])
                max_node_err = max(max_node_err, abs(got_v - exp_v))
        # Calendar term (mapped to residual) gets exact 0 attribution.
        assert abs(float(by_g.loc[(code, "residual")])) < 1e-10, float(by_g.loc[(code, "residual")])

    assert max_group_err < 1e-10, f"linear IG group error {max_group_err}"
    assert max_node_err < 1e-10, f"linear IG node error {max_node_err}"
    assert float(ig_res["summary"]["completeness_err_m"].abs().max()) < 1e-10
    assert float(ig_res["summary"]["post_window_max_abs"].max()) == 0.0

    # Linear fidelity+/−: stated == intervened and superposition == 0.
    fid = BB.fidelity_blackbox_models(
        {0: lin},
        data,
        fix["graph_data"],
        target,
        wells=["W0", "W1"],
        x_ref=x_ref,
        n_steps=4,
        crop_weeks=False,
    )
    rg_i = fid["by_report_group"][fid["by_report_group"]["report_group"] != "residual"]
    assert float(rg_i["abs_diff_m"].max()) < 1e-10
    assert fid["superposition"]["max_abs_err_m"] < 1e-10
    bw = fid["by_well"].set_index("code_bss")
    for code in ("W0", "W1"):
        row = bw.loc[code]
        assert math.isclose(row["fidelity_plus_m"], abs(row["top_intervened_m"]), abs_tol=1e-10)
        assert math.isclose(
            row["fidelity_minus_m"],
            abs(row["total_intervened_m"] - row["top_intervened_m"]),
            abs_tol=1e-10,
        )

    print(
        f"  1. linear test model & calendar reference: max group IG err={max_group_err:.2e} m, "
        f"max node IG err={max_node_err:.2e} m, calendar diff={cal_diff:.2e}, "
        f"post-window max=0.0, superposition={fid['superposition']['max_abs_err_m']:.2e} m"
    )


def _pumping_split_toy_graph() -> HeteroData:
    """Toy graph with 2 wells (W0, W1) and 4 facilities for target well W0:
    - F0: direct ``pumping`` edge to W0 (``pumping_attributed``);
    - F1: direct ``pumping_unattributed`` edge to W0 (``pumping_unattributed``);
    - F2: indirect only via 2-hop path ``F2 --pumping--> W1 --well_link--> W0`` (``pumping_indirect``);
    - F3: no path at all to W0 or W1 (``pumping_indirect``, 0.0 contribution in any GNN).
    """
    gd = HeteroData()
    gd["well"].x = torch.tensor([[1.0, 0.2], [0.5, 0.8]], dtype=torch.float32)
    gd["well"].node_codes = ["W0", "W1"]
    gd["facility"].x = torch.tensor([[0.1], [0.2], [0.3], [0.4]], dtype=torch.float32)
    gd["facility"].node_codes = ["F0", "F1", "F2", "F3"]
    gd["weather_cell"].x = torch.tensor([[0.5]], dtype=torch.float32)
    gd["weather_cell"].node_codes = ["C0"]
    gd["gauge"].x = torch.tensor([[0.7]], dtype=torch.float32)
    gd["gauge"].node_codes = ["G0"]
    gd["canal"].x = torch.tensor([[0.9]], dtype=torch.float32)
    gd["canal"].node_codes = ["CAN0"]

    def add_bi(st: str, rel: str, dt: str, src: list[int], dst: list[int], w: list[float]):
        ei = torch.tensor([src, dst], dtype=torch.long)
        ea = torch.tensor(w, dtype=torch.float32).unsqueeze(-1)
        gd[st, rel, dt].edge_index = ei
        gd[st, rel, dt].edge_attr = ea
        gd[dt, f"rev_{rel}", st].edge_index = torch.tensor([dst, src], dtype=torch.long)
        gd[dt, f"rev_{rel}", st].edge_attr = ea.clone()

    # F0 -> W0 (attributed), F2 -> W1 (indirect for W0 via W1 -> W0). F3 has no edges.
    add_bi("facility", "pumping", "well", [0, 2], [0, 1], [0.9, 0.8])
    # F1 -> W0 (unattributed).
    add_bi("facility", "pumping_unattributed", "well", [1], [0], [0.6])
    # W1 -> W0 links F2 to W0 in 2 hops.
    add_bi("well", "well_link", "well", [1], [0], [0.7])
    add_bi("weather_cell", "recharge", "well", [0, 0], [0, 1], [1.0, 1.0])
    add_bi("gauge", "river", "well", [0, 0], [0, 1], [1.0, 1.0])
    add_bi("canal", "canal", "well", [0], [0], [1.0])
    return gd


def test_pumping_split_toy_graph_and_overlap_refusal():
    """Toy graph with attributed, unattributed, indirect-only, and disconnected facilities + overlap refusal."""
    # Column table uses neutral marker "pumping" for facilities; pumping_indirect has EN/FR labels.
    assert BB.BLACKBOX_DRIVER_GROUPS[("facility", "volume")] == BB.PUMPING_MARKER
    assert BB.BLACKBOX_DRIVER_GROUPS[("facility", "imputed")] == BB.PUMPING_MARKER
    for key in ("report_group", "label_en", "label_fr", "to_en", "to_fr"):
        assert BB.PUMPING_INDIRECT_LABELS.get(key), f"Missing {key} in PUMPING_INDIRECT_LABELS"

    gd = _pumping_split_toy_graph()
    fac_groups_w0 = BB.facility_groups_for_well(gd, 0)
    assert fac_groups_w0 == {
        0: "pumping_attributed",
        1: "pumping_unattributed",
        2: "pumping_indirect",
        3: "pumping_indirect",
    }, fac_groups_w0

    # Verify W1 has a different split (F2 is attributed to W1, while F0, F1, F3 are indirect for W1).
    fac_groups_w1 = BB.facility_groups_for_well(gd, 1)
    assert fac_groups_w1 == {
        0: "pumping_indirect",
        1: "pumping_indirect",
        2: "pumping_attributed",
        3: "pumping_indirect",
    }, fac_groups_w1

    # Build 104-week synthetic dynamic inputs (52 train + 52 validation).
    rng = np.random.default_rng(777)
    weeks = pd.date_range("2010-01-03", periods=104, freq="W-SUN")
    tr_win = (weeks[0], weeks[51])
    target = (str(weeks[60].date()), str(weeks[71].date()))
    t_idx = np.where((weeks >= target[0]) & (weeks <= target[1]))[0]

    x_dyn = {
        "weather_cell": rng.normal(0.0, 1.0, (1, len(weeks), 3)).astype(np.float32),
        "facility": rng.normal(0.0, 1.0, (4, len(weeks), 2)).astype(np.float32),
        "gauge": rng.normal(0.0, 1.0, (1, len(weeks), 2)).astype(np.float32),
        "canal": rng.normal(0.0, 1.0, (1, len(weeks), 1)).astype(np.float32),
        "well": rng.normal(0.0, 1.0, (2, len(weeks), 2)).astype(np.float32),
    }
    x_ref = BB.reference_inputs(x_dyn, weeks, tr_win)
    data = {
        "codes": ["W0", "W1"],
        "weeks": weeks.to_numpy(),
        "x_dyn": x_dyn,
        "mu": np.array([15.0, 22.0], dtype=np.float64),
        "sd": np.array([1.2, 0.9], dtype=np.float64),
    }

    # 2a. Linear test model: three pumping group sums equal exact contributions of their facilities
    #     and sum to the old single pumping total; node-subset interventions match exactly.
    shapes = {nt: (arr.shape[0], arr.shape[2]) for nt, arr in x_dyn.items()}
    lin = LinearCausalTestModel(2, shapes, seed=29).double()
    lin.eval()

    ig_lin = BB.integrated_gradients(
        lin, data, gd, target, wells=["W0"], x_ref=x_ref, n_steps=4, crop_weeks=False
    )
    _, sd_0 = BB._well_stats_for(data, 0)
    exact_nt, exact_grp = _exact_linear_attributions(lin, x_dyn, x_ref, 0, t_idx, sd_0, graph_data=gd)
    exact_fac = exact_nt["facility"].sum(axis=(1, 2))  # shape (4,)
    old_single_total = float(exact_fac.sum())

    bg = ig_lin["by_group"].set_index("report_group")["attr_m"]
    assert math.isclose(float(bg["pumping_attributed"]), float(exact_fac[0]), abs_tol=1e-10)
    assert math.isclose(float(bg["pumping_unattributed"]), float(exact_fac[1]), abs_tol=1e-10)
    assert math.isclose(float(bg["pumping_indirect"]), float(exact_fac[2] + exact_fac[3]), abs_tol=1e-10)
    split_sum = float(bg["pumping_attributed"] + bg["pumping_unattributed"] + bg["pumping_indirect"])
    assert math.isclose(split_sum, old_single_total, abs_tol=1e-10)

    # Check per-node labels and that group interventions match node-subset interventions.
    bn_fac = ig_lin["by_node"][ig_lin["by_node"]["node_type"] == "facility"].set_index("node_idx")
    for fi, exp_g in fac_groups_w0.items():
        assert bn_fac.loc[fi, "report_group"] == exp_g
        assert math.isclose(float(bn_fac.loc[fi, "attr_m"]), float(exact_fac[fi]), abs_tol=1e-10)

    for pg, fac_idxs in (
        ("pumping_attributed", [0]),
        ("pumping_unattributed", [1]),
        ("pumping_indirect", [2, 3]),
    ):
        d_grp = float(BB.intervene_blackbox(lin, data, gd, pg, target, x_ref=x_ref, wells=["W0"], crop_weeks=False).loc["W0"])
        d_nod = float(
            BB.intervene_blackbox_nodes(
                lin, data, gd, [("facility", i) for i in fac_idxs], target, x_ref=x_ref, wells=["W0"], crop_weeks=False
            ).loc["W0"]
        )
        assert math.isclose(d_grp, d_nod, abs_tol=1e-10)
        assert math.isclose(-d_grp, exact_grp[pg], abs_tol=1e-10)

    # Neutral marker "pumping" must be refused for direct intervention.
    try:
        BB.intervene_blackbox(lin, data, gd, "pumping", target, x_ref=x_ref, wells=["W0"])
        raise AssertionError("intervene_blackbox should refuse neutral marker 'pumping'")
    except ValueError as exc:
        assert "pumping" in str(exc)

    # 2b. Toy 2-layer HeteroSTGNN: disconnected F3 gets exact 0.0 IG and 0.0 intervention shift,
    #     while 2-hop indirect F2 enters pumping_indirect (so pumping_indirect == attr(F2)).
    torch.manual_seed(5)
    stgnn = S.HeteroSTGNN.from_heterodata(
        gd,
        dynamic_dims={nt: int(arr.shape[-1]) for nt, arr in x_dyn.items()},
        hidden=8,
        receptive_field=16,
        dropout=0.0,
        n_spatial_layers=2,
    )
    stgnn.eval()
    ig_gnn = BB.integrated_gradients(
        stgnn, data, gd, target, wells=["W0"], x_ref=x_ref, n_steps=4, crop_weeks="window"
    )
    gnn_fac = ig_gnn["by_node"][ig_gnn["by_node"]["node_type"] == "facility"].set_index("node_idx")["attr_m"]
    gnn_bg = ig_gnn["by_group"].set_index("report_group")["attr_m"]
    assert abs(float(gnn_fac.loc[3])) == 0.0, f"disconnected facility F3 had non-zero IG: {gnn_fac.loc[3]}"
    d_f3 = float(
        BB.intervene_blackbox_nodes(
            stgnn, data, gd, [("facility", 3)], target, x_ref=x_ref, wells=["W0"], crop_weeks="window"
        ).loc["W0"]
    )
    assert abs(d_f3) == 0.0, f"disconnected facility F3 had non-zero intervention shift: {d_f3}"
    assert math.isclose(float(gnn_bg["pumping_indirect"]), float(gnn_fac.loc[2]), abs_tol=1e-12)

    # 2c. Overlap refusal: adding a pumping_unattributed edge for F0 -> W0 (already attributed) must fail.
    gd_bad = gd.clone()
    et_u = ("facility", "pumping_unattributed", "well")
    gd_bad[et_u].edge_index = torch.tensor([[1, 0], [0, 0]], dtype=torch.long)
    gd_bad[et_u].edge_attr = torch.tensor([[0.6], [0.5]], dtype=torch.float32)
    try:
        BB.facility_groups_for_well(gd_bad, 0)
        raise AssertionError("facility_groups_for_well should refuse facility with both direct edge types")
    except ValueError as exc:
        msg = str(exc)
        assert "F0" in msg and "W0" in msg, msg

    print(
        f"  2. pumping-split toy graph: linear attributed={bg['pumping_attributed']:.4f}, "
        f"unattributed={bg['pumping_unattributed']:.4f}, indirect={bg['pumping_indirect']:.4f} "
        f"(sum={split_sum:.4f} == old total {old_single_total:.4f}); "
        f"GNN disconnected F3=0.0, indirect F2={gnn_fac.loc[2]:.4f}; overlap refused ok"
    )


def test_toy_hetero_stgnn_ig_occlusion_gnnexplainer_fidelity_and_cli():
    """Toy HeteroSTGNN (5 epochs): completeness, causality, masks == occlusion, GNNExplainer, fidelity, CLI."""
    fix = _synthetic_fixture(seed=302)
    gd = fix["graph_data"]
    data = fix["data"]
    weeks = fix["weeks"]
    tr_win = fix["train_window"]
    target = (str(weeks[80].date()), str(weeks[95].date()))  # inside validation split
    t_idx = np.where((weeks >= target[0]) & (weeks <= target[1]))[0]
    dyn_dims = {k: int(v.shape[-1]) for k, v in data["x_dyn"].items()}

    state = {}
    net, val_nse, n_ep, _ = S.train_seed(
        seed=0,
        data=data,
        graph_data=gd,
        epochs=5,
        lr=1e-2,
        weight_decay=1e-4,
        hidden=16,
        receptive_field=16,
        dropout=0.0,
        crop_weeks=False,
        device="cpu",
        state_out=state,
        verbose=False,
    )
    net.eval()
    x_ref = BB.reference_inputs(data["x_dyn"], weeks, tr_win)

    # 2a. IG completeness (< 1e-2 at 64 steps) and exact causality (0.0 after target window).
    for method in ("gausslegendre", "riemann_middle"):
        ig_res = BB.integrated_gradients(
            net,
            data,
            gd,
            target,
            wells=["W0", "W1"],
            x_ref=x_ref,
            n_steps=64,
            method=method,
            crop_weeks=False,
        )
        max_rel = float(ig_res["summary"]["rel_completeness_err"].max())
        max_post = float(ig_res["summary"]["post_window_max_abs"].max())
        assert max_rel < 1e-2, f"{method} relative completeness err {max_rel} >= 1e-2"
        assert max_post == 0.0, f"{method} causality violated: post_window_max_abs={max_post}"

    # 2b. Relation occlusion & edge-mask wrapper checks (+inf == unmasked, -inf == occlusion to < 1e-6).
    occ = BB.relation_occlusion(net, data, gd, target, wells=["W0", "W1"], crop_weeks="window")
    rel_map = BB.canonical_relation_map(gd.edge_types)
    assert set(occ["relation"].unique()) == set(rel_map.keys())
    assert np.isfinite(occ["effect_m"]).all()

    start, stop = BB._resolve_crop_bounds(net, data, t_idx, "window")
    x_in_dev = S._to_device_dict(BB._slice_x_dyn(data["x_dyn"], start, stop), torch.device("cpu"))
    h_init = BB._encode_temporal_for_window(net, x_in_dev, gd, t_idx - start)
    mu_0, sd_0 = BB._well_stats_for(data, 0)
    wrapper = BB.HeteroSTGNNEdgeMaskWrapper(net, h_init, gd, 0, mu_0, sd_0)

    with torch.no_grad():
        base_m = float(occ[(occ["code_bss"] == "W0")].iloc[0]["base_head_m"])
        plus_inf = {et: torch.full((int(gd[et].edge_index.shape[1]),), 100.0) for et in net.edge_types}
        out_ones = float(wrapper(plus_inf, apply_sigmoid=True).item())
        ones_err = abs(out_ones - base_m)
        assert ones_err < 1e-6, f"all-+inf mask mismatch: {ones_err}"

        occ_w0 = occ[occ["code_bss"] == "W0"].set_index("relation")
        max_zero_err = 0.0
        for rel_name, ets in rel_map.items():
            masks = {
                et: torch.full((int(gd[et].edge_index.shape[1]),), -100.0 if et in ets else 100.0)
                for et in net.edge_types
            }
            out_zero = float(wrapper(masks, apply_sigmoid=True).item())
            exp_occ = float(occ_w0.loc[rel_name, "occluded_head_m"])
            max_zero_err = max(max_zero_err, abs(out_zero - exp_occ))
        assert max_zero_err < 1e-6, f"-inf mask vs occlusion mismatch: {max_zero_err}"

    # 2c. GNNExplainer: finite 2-hop masks in [0, 1], exact 0 outside 2-hop, deterministic with seed.
    gnn1 = BB.gnn_explainer(net, data, gd, target, wells=["W0", "W1"], epochs=15, seed=42)
    gnn2 = BB.gnn_explainer(net, data, gd, target, wells=["W0", "W1"], epochs=15, seed=42)
    br1 = gnn1["by_relation"]
    assert set(br1["relation"].unique()) == set(rel_map.keys())
    has_edges = br1["n_edges_2hop"] > 0
    assert has_edges.any()
    assert ((br1.loc[has_edges, "mean_mask"] >= 0.0) & (br1.loc[has_edges, "mean_mask"] <= 1.0)).all()
    np.testing.assert_allclose(
        br1["mean_mask"].fillna(-1.0).to_numpy(),
        gnn2["by_relation"]["mean_mask"].fillna(-1.0).to_numpy(),
        atol=1e-7,
    )
    # Outside 2-hop computation graph, edge masks are identically 0.0.
    comp_w0 = BB.computation_graph_edge_masks(gd, 0, n_hops=net.n_spatial_layers)
    for et, hm in comp_w0.items():
        outside = gnn1["edge_masks"]["W0"][et][~hm]
        if outside.size > 0:
            assert float(np.abs(outside).max()) == 0.0

    # 2d. Fidelity+/− definitions checked directly against raw head shifts.
    fid = BB.fidelity_blackbox_models(
        {0: net}, data, gd, target, wells=["W0", "W1"], x_ref=x_ref, n_steps=32, crop_weeks="window"
    )
    bw = fid["by_well"].set_index("code_bss")
    for code in ("W0", "W1"):
        row = bw.loc[code]
        tg = row["top_group"]
        d_rem = float(BB.intervene_blackbox(net, data, gd, tg, target, x_ref=x_ref, wells=[code]).loc[code])
        others = [g for g in fid["intervenable_groups"] if g != tg]
        d_keep = float(BB.intervene_blackbox(net, data, gd, others, target, x_ref=x_ref, wells=[code]).loc[code])
        d_all = float(BB.intervene_blackbox(net, data, gd, fid["intervenable_groups"], target, x_ref=x_ref, wells=[code]).loc[code])
        # fidelity+ = |shift when top group set to reference|
        assert math.isclose(row["fidelity_plus_m"], abs(d_rem), abs_tol=1e-6)
        # fidelity- = |total anomaly - anomaly with only top group kept| = |(-d_all) - (d_keep - d_all)| = |d_keep|
        tot_anom = -d_all
        keep_only_anom = d_keep - d_all
        assert math.isclose(row["fidelity_minus_m"], abs(tot_anom - keep_only_anom), abs_tol=1e-6)
        assert math.isclose(row["fidelity_minus_m"], abs(d_keep), abs_tol=1e-6)

    # Residual is refused for intervention and has NaN intervened_m in by_report_group.
    try:
        BB.intervene_blackbox(net, data, gd, "residual", target, x_ref=x_ref)
        raise AssertionError("residual intervention should be refused")
    except ValueError as exc:
        assert "residual" in str(exc)
    rg_res = fid["by_report_group"][fid["by_report_group"]["report_group"] == "residual"]
    assert rg_res["intervened_m"].isna().all()

    # 2e. CLI end-to-end on toy run folder + refusal of non-black-box run folder.
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        bb_dir = tmp_path / "hstgnn_toy"
        bb_dir.mkdir()
        args = S.build_parser().parse_args([
            "--arm", "D", "--hidden", "16", "--receptive-field", "16",
            "--dropout", "0.0", "--epochs", "5", "--seeds", "0", "--run", "hstgnn_toy",
        ])
        inputs = [f"{nt}:{c}" for nt in sorted(fix["dyn_cols"]) for c in fix["dyn_cols"][nt]]
        fp = write_config(bb_dir, args, inputs, {"model": "hetero_stgnn"})
        save_seed_model(bb_dir, 0, state, val_nse, n_ep, fp)
        pz = S.predict_seed(net, data, gd, device="cpu", crop_weeks=False)
        save_seed(bb_dir / "seed_0.parquet", pz, data["codes"], data["weeks"], val_nse, n_ep, fp)

        prep_stub = {
            "data": data,
            "graph_data": gd,
            "model_kwargs": {
                "dynamic_dims": dyn_dims,
                "well_graph_idx": None,
                "hidden": 16,
                "receptive_field": 16,
                "dropout": 0.0,
                "n_spatial_layers": S.N_SPATIAL_LAYERS,
            },
        }
        buf = StringIO()
        with (
            patch.object(S, "prepare", return_value=prep_stub),
            patch.object(BB, "training_window", return_value=tr_win),
            redirect_stdout(buf),
        ):
            rc = BB.main([
                str(bb_dir),
                "--target", f"{target[0]}:{target[1]}",
                "--well", "W0", "W1",
                "--seeds", "0",
                "--steps", "8",
                "--gnnexplainer",
                "--gnn-epochs", "5",
                "--device", "cpu",
            ])
        assert rc == 0
        pq = bb_dir / f"explain_blackbox_{target[0]}_{target[1]}.parquet"
        js = bb_dir / f"explain_blackbox_{target[0]}_{target[1]}.json"
        assert pq.is_file() and js.is_file()
        out_df = pd.read_parquet(pq)
        assert set(out_df["method"].unique()) == {"ig", "intervention", "relation_occlusion", "gnnexplainer"}
        assert set(out_df["code_bss"].unique()) == {"W0", "W1"}
        summary_js = json.loads(js.read_text(encoding="utf-8"))
        assert summary_js["gnnexplainer_enabled"] is True

        # Non-black-box run folder must be refused cleanly.
        non_bb = tmp_path / "hgnn_not_bb"
        non_bb.mkdir()
        (non_bb / "config.json").write_text(json.dumps({"model": "hybrid_gnn_v2"}), encoding="utf-8")
        try:
            BB.main([str(non_bb), "--target", f"{target[0]}:{target[1]}", "--well", "W0"])
            raise AssertionError("CLI should refuse non-black-box run")
        except ValueError as exc:
            assert "hetero_stgnn" in str(exc)

    print(
        f"  3. toy HeteroSTGNN (5 epochs): IG 64-step rel completeness={max_rel:.2e} (<1e-2), "
        f"post-window=0.0, +inf err={ones_err:.2e}, -inf vs occlusion err={max_zero_err:.2e}, "
        f"superposition={fid['superposition']['max_abs_err_m']:.4f} m, GNNExplainer + CLI ok"
    )


def test_real_v5_graph_plumbing_and_timing():
    """Real v5 graph (arms C and D, untrained seeded model, validation window, n_steps=4, epochs=5)."""
    t_prep0 = time.perf_counter()
    args = S.build_parser().parse_args(["--arm", "D", "--hidden", "16", "--receptive-field", "52", "--dropout", "0.0"])
    prep = S.prepare(args, verbose=False)
    t_prep = time.perf_counter() - t_prep0

    data = prep["data"]
    gd = prep["graph_data"]
    dyn_cols = prep["schema"]["dynamic_cols"]

    # Every dynamic column of the real v5 inputs must be mapped exactly once in BLACKBOX_DRIVER_GROUPS
    # (with facility columns mapped to the neutral "pumping" marker).
    resolved = BB.validate_driver_group_mapping(dyn_cols)
    real_pairs = {(nt, col) for nt, cols in dyn_cols.items() for col in cols}
    assert set(resolved.keys()) == real_pairs
    assert set(BB.BLACKBOX_DRIVER_GROUPS.keys()) == real_pairs
    assert resolved[("facility", "volume")] == BB.PUMPING_MARKER
    assert resolved[("facility", "imputed")] == BB.PUMPING_MARKER

    torch.manual_seed(0)
    net = S.HeteroSTGNN.from_heterodata(gd, **prep["model_kwargs"])
    net.eval()

    # Check facility pumping split counts for 10964X0119/NYLS-1 in arms D and C.
    w_idx_d = list(data["codes"]).index(REAL_WELL)
    g_w_idx_d = BB._well_graph_index(net, gd, data, w_idx_d)
    fac_by_grp_d = BB.facility_indices_by_group(gd, g_w_idx_d)
    n_fac_d = int(gd["facility"].x.shape[0])
    counts_d = {g: len(fac_by_grp_d[g]) for g in BB.PUMPING_REPORT_GROUPS}
    assert sum(counts_d.values()) == n_fac_d
    assert counts_d["pumping_attributed"] > 0
    assert counts_d["pumping_unattributed"] > 0
    assert counts_d["pumping_indirect"] > 0

    gd_c, gidx_c, _ = S._build_graph_for_arm("C")
    assert ("facility", "pumping_unattributed", "well") not in gd_c.edge_types
    g_w_idx_c = gidx_c["well"][REAL_WELL]
    fac_by_grp_c = BB.facility_indices_by_group(gd_c, g_w_idx_c)
    n_fac_c = int(gd_c["facility"].x.shape[0])
    counts_c = {g: len(fac_by_grp_c[g]) for g in BB.PUMPING_REPORT_GROUPS}
    assert sum(counts_c.values()) == n_fac_c
    assert counts_c["pumping_unattributed"] == 0, counts_c
    assert counts_c["pumping_attributed"] > 0 and counts_c["pumping_indirect"] > 0

    tr_win = (pd.Timestamp("2005-01-01"), pd.Timestamp("2019-12-31"))
    x_ref = BB.reference_inputs(data["x_dyn"], data["weeks"], tr_win)

    # Run IG with crop_weeks="first_needed" (matching hetero_stgnn.replay) to measure real laptop CPU budget,
    # and also verify crop_weeks="window" matches it to float32 precision.
    t_ig0 = time.perf_counter()
    ig_fn = BB.integrated_gradients(
        net,
        data,
        gd,
        VAL_WINDOW_REAL,
        wells=[REAL_WELL],
        x_ref=x_ref,
        dyn_cols=dyn_cols,
        n_steps=4,
        method="gausslegendre",
        device="cpu",
        crop_weeks="first_needed",
    )
    t_ig_fn = time.perf_counter() - t_ig0

    t_igw0 = time.perf_counter()
    ig_win = BB.integrated_gradients(
        net,
        data,
        gd,
        VAL_WINDOW_REAL,
        wells=[REAL_WELL],
        x_ref=x_ref,
        dyn_cols=dyn_cols,
        n_steps=4,
        method="gausslegendre",
        device="cpu",
        crop_weeks="window",
    )
    t_ig_win = time.perf_counter() - t_igw0

    assert np.isfinite(ig_fn["by_group"]["attr_m"]).all()
    assert np.isfinite(ig_fn["by_node"]["attr_m"]).all()
    assert set(BB.PUMPING_REPORT_GROUPS).issubset(set(ig_fn["by_group"]["report_group"]))
    # Per-node facility sums equal the three pumping group totals identically.
    fac_node_sums = (
        ig_win["by_node"][ig_win["by_node"]["node_type"] == "facility"]
        .groupby("report_group")["attr_m"]
        .sum()
    )
    win_bg = ig_win["by_group"].set_index("report_group")["attr_m"]
    for pg in BB.PUMPING_REPORT_GROUPS:
        assert math.isclose(float(win_bg.loc[pg]), float(fac_node_sums.loc[pg]), abs_tol=1e-10)
        d_pg = float(
            BB.intervene_blackbox(
                net, data, gd, pg, VAL_WINDOW_REAL, x_ref=x_ref, wells=[REAL_WELL], dyn_cols=dyn_cols, crop_weeks="window"
            ).loc[REAL_WELL]
        )
        assert np.isfinite(d_pg)

    assert float(ig_fn["summary"]["post_window_max_abs"].iloc[0]) == 0.0
    crop_diff = float(
        np.abs(
            ig_fn["by_group"]["attr_m"].to_numpy() - ig_win["by_group"]["attr_m"].to_numpy()
        ).max()
    )
    assert crop_diff < 1e-5, f"first_needed vs window crop IG mismatch: {crop_diff}"

    # GNNExplainer epochs=5 on real v5 graph.
    t_gnn0 = time.perf_counter()
    gnn_res = BB.gnn_explainer(
        net, data, gd, VAL_WINDOW_REAL, wells=[REAL_WELL], epochs=5, seed=0, device="cpu", crop_weeks="window"
    )
    t_gnn = time.perf_counter() - t_gnn0
    br = gnn_res["by_relation"]
    assert len(br) == len(BB.canonical_relation_map(gd.edge_types))
    has_e = br["n_edges_2hop"] > 0
    assert has_e.any()
    assert np.isfinite(br.loc[has_e, "mean_mask"]).all()

    # Relation occlusion on real v5 graph.
    occ = BB.relation_occlusion(net, data, gd, VAL_WINDOW_REAL, wells=[REAL_WELL], device="cpu", crop_weeks="window")
    assert len(occ) == len(br) and np.isfinite(occ["effect_m"]).all()

    # Refusal of real non-black-box smoke run (if present).
    smoke_hgnn = ROOT / "results" / "v5" / "_smoke" / "hgnn_D"
    if smoke_hgnn.is_dir():
        try:
            BB.validate_blackbox_run(smoke_hgnn, dataset="v5")
            raise AssertionError("validate_blackbox_run should refuse Hybrid-GNN smoke run")
        except ValueError:
            pass

    s_row = ig_fn["summary"].iloc[0]
    print(
        f"  4. real v5 graph ({REAL_WELL}, {VAL_WINDOW_REAL}, d=16, rf=52, prep={t_prep:.1f}s): "
        f"{len(real_pairs)} dynamic cols mapped; "
        f"facilities arm D (n={n_fac_d}): attributed={counts_d['pumping_attributed']}, "
        f"unattributed={counts_d['pumping_unattributed']}, indirect={counts_d['pumping_indirect']}; "
        f"arm C (n={n_fac_c}, no pumping_unattributed edges -> all direct links are 'pumping'): "
        f"attributed={counts_c['pumping_attributed']}, unattributed={counts_c['pumping_unattributed']}, "
        f"indirect={counts_c['pumping_indirect']}; "
        f"IG n_steps=4 first_needed={t_ig_fn:.2f}s ({t_ig_fn / 4:.2f}s/step), "
        f"window={t_ig_win:.2f}s ({t_ig_win / 4:.2f}s/step), crop_diff={crop_diff:.2e} m, "
        f"rel_completeness={s_row['rel_completeness_err']:.2e}, post_window=0.0; "
        f"GNNExplainer 5 ep={t_gnn:.2f}s ({int(br['n_edges_2hop'].sum())} 2-hop edges)"
    )


def main():
    started = time.perf_counter()
    test_linear_model_exactness_and_calendar_zero()
    test_pumping_split_toy_graph_and_overlap_refusal()
    test_toy_hetero_stgnn_ig_occlusion_gnnexplainer_fidelity_and_cli()
    test_real_v5_graph_plumbing_and_timing()
    print(f"\ntest_blackbox_explain: all checks passed ({time.perf_counter() - started:.1f}s)")


if __name__ == "__main__":
    main()
