"""Unit and toy-fit tests for semi-synthetic twin v2 (src/models/twin_v2.py, twin_v2_report.py).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_twin_v2

Runs entirely on a small in-memory fixture (6 wells, K = 32, tiny 6+3-epoch fits for the
end-to-end check) so it never depends on a live KG export rebuild and never trains on real data.
If the real v5 KG release is valid (``src.kg.release.check()``), a final zero-training check
also verifies one generated world and ``learner_data`` against the real v5 export.

Checks:
1. Generator determinism: same seed -> identical world; different seed -> different world.
2. Nesting across eps and u: larger u adds more of the same unattributed pairs; larger eps
   drops more of the same attributed pairs; eps = u = 0 matches arm D's attributed pumping.
3. Realised pumping share close to pi on core wells with true pumping; active recharge channels
   share recharge variance equally while their sum carries the well's recharge variance share;
   AR(1) noise variance = nu * clean variance.
4. Hidden variation only on imputed facility-years (including within a partially imputed year
   where one facility is declared and another is imputed); mean-1 log-normal factor.
5. Recharge is identically zero for a well without any recharge channel in the truth (no
   initial soil-bucket storage leak), and placeholder weeks are masked out of synthetic heads.
6. Learner's mu_i and sd_i equal the synthetic heads' training statistics (matching build_panel),
   and learner inputs stay bit-for-bit identical when only the real heads change (same world,
   different real head values -> nothing real reaches the learner except the observation pattern).
7. Toy fit (6 wells, tiny epochs, seeds 0..2, arms C/D/T) through run_cell: every score finite
   and in range, sign-violation rate = 0, per-well cut isolates each well's true facilities,
   pilot vs tuned settings loading, resumability & identity mismatch stop, CLI train guard.
8. Sign test function on known counts (20 of 30 -> p 0.049, 19 of 30 -> p 0.100) and report
   rendering (Gate R3 PASS/FAIL/PENDING/PILOT verdicts, descriptive slices, mixed-cell stop).
9. Optional real-v5 export check (runs only when ``src.kg.release.check()`` succeeds; zero fits).
"""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import HeteroData

from src.analysis import twin_v2_report as REP
from src.models import hybrid_gnn as H
from src.models import routing as RT
from src.models import twin as TWIN
from src.models import twin_v2 as TV2

EDGE_COLS = [
    "relation", "src_type", "src", "dst", "weight", "distance_m",
    "n_paths", "sign", "eligible", "constrained", "depth_diff_m", "association_types",
]


# ---------------------------------------------------------------------------
# Small self-contained fixture (6 wells, 2010..2023, K = 32)
# ---------------------------------------------------------------------------

def _edge(rel, st, src, dst, w, dist=1000.0, sign=None, eligible=False, constrained=False):
    return {
        "relation": rel,
        "src_type": st,
        "src": src,
        "dst": dst,
        "weight": float(w),
        "distance_m": None if dist is None else float(dist),
        "n_paths": 1,
        "sign": sign,
        "eligible": bool(eligible),
        "constrained": bool(constrained),
        "depth_diff_m": None,
        "association_types": None,
    }


def _toy_heterodata(codes, edges, seed=0):
    """Build a small static HeteroData matching hetero_graph.py's conventions (no disk reads)."""
    rng = np.random.default_rng(seed)
    gd = HeteroData()

    facs = sorted(edges.loc[edges["src_type"] == "facility", "src"].unique())
    cells = sorted(edges.loc[edges["src_type"] == "weather_cell", "src"].unique())
    gauges = sorted(edges.loc[edges["src_type"] == "gauge", "src"].unique())
    canals = sorted(edges.loc[edges["src_type"] == "canal", "src"].unique())
    units = sorted(edges.loc[edges["src_type"] == "aquifer_unit", "src"].unique())

    node_specs = [
        ("well", list(codes), 6),
        ("facility", facs, 4),
        ("weather_cell", cells, 3),
        ("gauge", gauges, 1),
        ("canal", canals, 1),
        ("aquifer_unit", units, 5),
    ]
    index = {}
    for ntype, ncodes, dim in node_specs:
        if not ncodes and ntype != "well":
            continue
        index[ntype] = {c: i for i, c in enumerate(ncodes)}
        gd[ntype].x = torch.from_numpy(rng.normal(0.0, 1.0, (len(ncodes), dim)).astype(np.float32))
        gd[ntype].node_codes = list(ncodes)

    if len(edges):
        for (st, rel), grp in edges.groupby(["src_type", "relation"], sort=True):
            dt = "aquifer_unit" if rel == "overlies" else "well"
            if st not in index or dt not in index:
                continue
            s_idx = [index[st][c] for c in grp["src"]]
            d_idx = [index[dt][c] for c in grp["dst"]]
            ei = torch.tensor([s_idx, d_idx], dtype=torch.long)
            ea = torch.tensor(
                [[float(w), float(np.log1p((0.0 if pd.isna(d) else float(d)) / 1000.0)), 1.0, float(el), float(co)]
                 for w, d, el, co in zip(grp["weight"], grp["distance_m"], grp["eligible"], grp["constrained"])],
                dtype=torch.float32,
            )
            gd[(st, rel, dt)].edge_index = ei
            gd[(st, rel, dt)].edge_attr = ea
            gd[(dt, f"rev_{rel}", st)].edge_index = ei.flip(0).contiguous()
            gd[(dt, f"rev_{rel}", st)].edge_attr = ea.clone()
    return gd, index


def make_toy_base(seed=42, K=32, start="2010-01-03", end="2023-06-25"):
    """Build a small, realistic 6-well v5-shaped fixture completely in memory."""
    rng = np.random.default_rng(seed)
    weeks = pd.date_range(start, end, freq="W-SUN")
    T = len(weeks)
    codes = ["W0", "W1", "W2", "W3", "W4", "W5"]
    N = len(codes)
    core_flags = [True, True, True, True, True, False]
    groups = ["recent alluvium", "Pliocene multilayer", "Pliocene multilayer",
              "Pliocene multilayer", "recent alluvium", "recent alluvium"]

    split_1d = np.where(
        weeks <= pd.Timestamp("2019-12-31"),
        "train",
        np.where(weeks <= pd.Timestamp("2022-04-30"), "validation", "test"),
    )
    train_1d = split_1d == "train"

    # Weather cells (4 cells with realistic seasonal rain and ETP in mm/week).
    cell_ids = ["C0", "C1", "C2", "C3"]
    doy = weeks.dayofyear.to_numpy() / 365.25 * 2 * np.pi
    rain_by_cell = {}
    etp_by_cell = {}
    for ci, cid in enumerate(cell_ids):
        season_r = 1.0 + 0.5 * np.cos(doy + 0.2 * ci)
        rain_by_cell[cid] = np.where(rng.random(T) < 0.35, 0.0, rng.gamma(0.7, 18.0, T) * season_r)
        etp_by_cell[cid] = np.clip(22.0 - 15.0 * np.cos(doy) + rng.normal(0.0, 2.0, T), 2.0, 60.0)

    # River gauges (2 gauges, log(1 + q)).
    gauges = ["G0", "G1"]
    riv_by_gauge = {
        g: np.clip(1.5 + 0.6 * np.cos(doy + 0.3 * gi) + rng.normal(0.0, 0.25, T), 0.1, 5.0)
        for gi, g in enumerate(gauges)
    }

    # Basin canals (Tet, Agly, Mm3/week).
    canal_by_basin = {
        "Tet": np.clip(0.8 - 0.6 * np.cos(doy) + rng.gamma(1.2, 0.2, T), 0.0, 4.0),
        "Agly": np.clip(0.4 - 0.3 * np.cos(doy) + rng.gamma(1.2, 0.12, T), 0.0, 2.5),
    }

    # 12 groundwater facilities with distinct seasonal + inter-annual variation.
    # Years 2010-2011: all imputed; 2012-2015: even facilities declared, odd facilities imputed;
    # 2016-2019: all declared; 2020-2023: F0..F7 declared, F8..F11 imputed.
    facs = [f"F{j}" for j in range(12)]
    years = weeks.year.to_numpy()
    unique_years = sorted(int(y) for y in np.unique(years))
    imp_data = {}
    for j, f in enumerate(facs):
        imp_col = []
        for y in unique_years:
            if y <= 2011:
                imp_col.append(True)
            elif 2012 <= y <= 2015:
                imp_col.append(bool(j % 2 == 1))
            elif 2016 <= y <= 2019:
                imp_col.append(False)
            else:
                imp_col.append(bool(j >= 8))
        imp_data[f] = imp_col
    imputed_fy = pd.DataFrame(imp_data, index=pd.Index(unique_years, name="year"))

    vol_data = {}
    for j, f in enumerate(facs):
        base_level = rng.uniform(15.0, 60.0)
        season_p = np.clip(1.0 - 0.6 * np.cos(doy + 0.15 * j), 0.2, 2.0)
        yr_mult = {y: float(rng.lognormal(0.0, 0.3)) for y in unique_years}
        series = np.array([base_level * yr_mult[int(y)] for y in years]) * season_p
        # Increase drought pumping slightly so signal is clear in test_drought.
        series = np.where(weeks >= pd.Timestamp("2022-05-01"), series * 1.25, series)
        vol_data[f] = series
    vol = pd.DataFrame(vol_data, index=weeks)
    vol_decl = vol.copy()
    for y in unique_years:
        for f in facs:
            if imputed_fy.loc[y, f]:
                vol_decl.loc[years == y, f] = 0.0

    # Edges for arm D:
    # - W0: local + regional + leakage, river constrained, canal:Tet constrained, 4 attributed + 4 unattributed
    # - W1: local + regional, river free, canal:Agly free, 3 attributed + 4 unattributed
    # - W2: local only, no river/canal, 4 attributed + 4 unattributed
    # - W3: NO recharge channels at all, 3 attributed + 3 unattributed (tests zero recharge!)
    # - W4: regional + leakage, river free, canal:Tet free, 3 attributed + 3 unattributed
    # - W5 (non-core): local only, 0 attributed + 3 unattributed
    ed_rows = [
        # Recharge
        _edge("recharge", "weather_cell", "C0", "W0", 0.7, None, "PositiveResponse", True, True),
        _edge("recharge", "weather_cell", "C1", "W0", 0.3, None, "PositiveResponse", True, True),
        _edge("recharge_unitwide", "weather_cell", "C0", "W0", 0.5, None, "PositiveResponse", True, True),
        _edge("recharge_unitwide", "weather_cell", "C2", "W0", 0.5, None, "PositiveResponse", True, True),
        _edge("recharge_leakage", "weather_cell", "C1", "W0", 1.0, None, "PositiveResponse", True, True),
        _edge("recharge", "weather_cell", "C1", "W1", 1.0, None, "PositiveResponse", True, True),
        _edge("recharge_unitwide", "weather_cell", "C2", "W1", 1.0, None, "PositiveResponse", True, True),
        _edge("recharge", "weather_cell", "C2", "W2", 1.0, None, "PositiveResponse", True, True),
        # W3 intentionally has NO recharge edges!
        _edge("recharge_unitwide", "weather_cell", "C3", "W4", 1.0, None, "PositiveResponse", True, True),
        _edge("recharge_leakage", "weather_cell", "C0", "W4", 1.0, None, "PositiveResponse", True, True),
        _edge("recharge", "weather_cell", "C3", "W5", 1.0, None, "PositiveResponse", True, True),
        # River & canal
        _edge("river", "gauge", "G0", "W0", 1.0, 500.0, "PositiveResponse", True, True),
        _edge("river", "gauge", "G1", "W1", 1.0, 900.0, "PositiveResponse", False, False),
        _edge("river", "gauge", "G0", "W4", 1.0, 1200.0, "PositiveResponse", False, False),
        _edge("canal", "canal", "canal:Tet", "W0", 1.0, None, "PositiveResponse", True, True),
        _edge("canal", "canal", "canal:Agly", "W1", 1.0, None, "UnknownResponse", False, False),
        _edge("canal", "canal", "canal:Tet", "W4", 1.0, None, "UnknownResponse", False, False),
        # Structural edges
        _edge("monitors", "aquifer_unit", "U_ALLUV", "W0", 1.0, None),
        _edge("monitors", "aquifer_unit", "U_PLIO", "W1", 1.0, None),
        _edge("monitors", "aquifer_unit", "U_PLIO", "W2", 1.0, None),
        _edge("monitors", "aquifer_unit", "U_PLIO", "W3", 1.0, None),
        _edge("monitors", "aquifer_unit", "U_ALLUV", "W4", 1.0, None),
        _edge("monitors", "aquifer_unit", "U_ALLUV", "W5", 1.0, None),
        _edge("overlies", "aquifer_unit", "U_ALLUV", "U_PLIO", 1.0, None),
        _edge("well_link", "well", "W0", "W4", 0.7, 1500.0),
        _edge("well_link", "well", "W4", "W0", 0.7, 1500.0),
        _edge("well_link", "well", "W1", "W2", 0.6, 2000.0),
        _edge("well_link", "well", "W2", "W1", 0.6, 2000.0),
    ]
    pump_assign = {
        "W0": (["F0", "F1", "F2", "F3"], ["F4", "F5", "F6", "F7"]),
        "W1": (["F1", "F2", "F4"], ["F5", "F6", "F8", "F9"]),
        "W2": (["F2", "F3", "F5", "F6"], ["F7", "F8", "F9", "F10"]),
        "W3": (["F3", "F4", "F7"], ["F8", "F9", "F11"]),
        "W4": (["F0", "F5", "F8"], ["F9", "F10", "F11"]),
        "W5": ([], ["F9", "F10", "F11"]),
    }
    for w, (att, unatt) in pump_assign.items():
        for k, f in enumerate(att):
            d = 800.0 + 500.0 * k
            ed_rows.append(_edge("pumping", "facility", f, w, np.exp(-d / 5000.0), d, "NegativeResponse", True, True))
        for k, f in enumerate(unatt):
            d = 1200.0 + 600.0 * k
            ed_rows.append(_edge("pumping_unattributed", "facility", f, w, np.exp(-d / 5000.0), d))
    ed = pd.DataFrame(ed_rows, columns=EDGE_COLS)

    # Edges for arm C (distance-only: own cell for every well, 10 km pumping = all 12 facilities,
    # nearest gauge, canal for all plain wells).
    ec_rows = []
    for i, w in enumerate(codes):
        ec_rows.append(_edge("recharge", "weather_cell", cell_ids[i % len(cell_ids)], w, 1.0, None))
        ec_rows.append(_edge("river", "gauge", gauges[i % len(gauges)], w, 0.8, 1500.0))
        ec_rows.append(_edge("canal", "canal", "canal:Tet" if i % 2 == 0 else "canal:Agly", w, 1.0, None))
        for j, f in enumerate(facs):
            d = 1000.0 + 700.0 * ((i + j) % 10)
            ec_rows.append(_edge("pumping", "facility", f, w, np.exp(-d / 5000.0), d))
        nbr = codes[(i + 1) % N]
        ec_rows.append(_edge("well_link", "well", nbr, w, 0.7, 1800.0))
    ec = pd.DataFrame(ec_rows, columns=EDGE_COLS)

    # Real-head panel (with realistic missing weeks + 10 placeholder weeks on W0 in test_drought).
    p_rows = []
    for i, w in enumerate(codes):
        h = 20.0 + 5.0 * i + rng.normal(0.0, 1.2 + 0.3 * i, T)
        miss = rng.random(T) < 0.08
        h = np.where(miss, np.nan, h)
        tr_vals = h[train_1d]
        mu_i = float(np.nanmean(tr_vals))
        sd_i = float(np.nanstd(tr_vals, ddof=1))
        p_rows.append(pd.DataFrame({
            "code_bss": w,
            "week": weeks,
            "split": split_1d,
            "core": core_flags[i],
            "group": groups[i],
            "head": h,
            "mu": mu_i,
            "sd": sd_i,
        }))
    P = pd.concat(p_rows, ignore_index=True).sort_values(["code_bss", "week"]).reset_index(drop=True)

    # Mark 10 weeks of W0 inside test_drought as suspect placeholders.
    dr_weeks = weeks[TWIN.drought(weeks)]
    ph_df = pd.DataFrame({"code_bss": "W0", "week": dr_weeks[:10]})
    ph_mask = TV2.placeholder_mask(codes, weeks, mask_df=ph_df)

    # In-memory routing function mirroring hybrid_gnn.routed_v5_inputs exactly.
    rec_start_str = str(weeks[0].date())
    rec_start_ts = pd.Timestamp(weeks[0])

    def route_fn(edges, r_codes, r_weeks):
        r_N, r_T = len(r_codes), len(r_weeks)
        out = {"codes": list(r_codes), "weeks": pd.DatetimeIndex(r_weeks), "pumping_record_start": rec_start_str}
        for ch, rel in H.RECHARGE_RELATIONS.items():
            e_rel = edges[edges["relation"] == rel]
            c_list = sorted(e_rel["src"].unique())
            if c_list:
                W = RT._matrix(edges, rel, r_codes, c_list)
                tot = W.sum(axis=1, keepdims=True)
                has = tot[:, 0] > 0
                Wn = np.divide(W, tot, out=np.zeros_like(W), where=tot > 0)
                rmat = np.vstack([rain_by_cell[c] for c in c_list])
                emat = np.vstack([etp_by_cell[c] for c in c_list])
                out[f"rain_{ch}"] = Wn @ rmat
                out[f"ETP_{ch}"] = Wn @ emat
            else:
                has = np.zeros(r_N, dtype=bool)
                out[f"rain_{ch}"] = np.zeros((r_N, r_T), dtype=float)
                out[f"ETP_{ch}"] = np.zeros((r_N, r_T), dtype=float)
            out[f"has_{ch}"] = has

        out = TV2._override_pumping(out, edges, r_codes, r_weeks, vol, vol_decl, rec_start_ts)

        g_list = sorted(edges.loc[edges["relation"] == "river", "src"].unique())
        if g_list:
            Wr = RT._matrix(edges, "river", r_codes, g_list)
            tot = Wr.sum(axis=1, keepdims=True)
            out["has_river"] = tot[:, 0] > 0
            out["river"] = np.divide(Wr, tot, out=np.zeros_like(Wr), where=tot > 0) @ np.vstack(
                [riv_by_gauge[g] for g in g_list]
            )
        else:
            out["has_river"] = np.zeros(r_N, dtype=bool)
            out["river"] = np.zeros((r_N, r_T), dtype=float)

        c_edges = edges[edges["relation"] == "canal"]
        c_set = set(c_edges["dst"].unique())
        out["has_canal"] = np.array([c in c_set for c in r_codes], dtype=bool)
        c_arr = np.zeros((r_N, r_T), dtype=float)
        for src_val, dst_val in zip(c_edges["src"], c_edges["dst"]):
            if dst_val in r_codes:
                basin = str(src_val).split(":", 1)[-1]
                c_arr[r_codes.index(dst_val)] = canal_by_basin[basin]
        out["canal"] = c_arr
        out["canal_mode"] = "basin"
        return out

    def graph_fn(arm, edges):
        # Deterministic per-arm static HeteroData (same node x regardless of real heads).
        return _toy_heterodata(codes, edges, seed=100 + {"C": 1, "D": 2, "T": 3}.get(arm, 0))

    graphs, w_idx = {}, {}
    for arm, e in (("C", ec), ("D", ed)):
        gd, idx = graph_fn(arm, e)
        graphs[arm] = gd
        w_idx[arm] = np.array([idx["well"][c] for c in codes], dtype=np.int64)

    return {
        "P": P,
        "codes": codes,
        "weeks": weeks,
        "split": np.tile(split_1d, (N, 1)),
        "train": train_1d,
        "ec": ec,
        "ed": ed,
        "vol": vol,
        "vol_decl": vol_decl,
        "record_start": rec_start_ts,
        "imputed_fy": imputed_fy,
        "placeholder_mask": ph_mask,
        "river_c_wells": H.constrained_wells("river", edges_d=ed),
        "canal_c_wells": H.constrained_wells("canal", edges_d=ed),
        "graphs": graphs,
        "well_graph_idx": w_idx,
        "route_fn": route_fn,
        "graph_fn": graph_fn,
        "K": K,
        "export": "toy-release",
        "policy": "main",
        "river_rule": TV2.RIVER_RULE,
        "inputs_sha256": "toy-inputs-sha256",
    }


# ---------------------------------------------------------------------------
# 1. Determinism
# ---------------------------------------------------------------------------

def test_determinism():
    base = make_toy_base()
    w0a = TV2.make_world_v2(base, 0, **TV2.BASE)
    w0b = TV2.make_world_v2(base, 0, **TV2.BASE)
    w1 = TV2.make_world_v2(base, 1, **TV2.BASE)
    assert np.array_equal(w0a["head"], w0b["head"], equal_nan=True)
    assert np.array_equal(w0a["contrib"]["pumping"], w0b["contrib"]["pumping"])
    assert np.array_equal(w0a["contrib"]["recharge"], w0b["contrib"]["recharge"])
    assert not np.allclose(w0a["head"], w1["head"], equal_nan=True)
    print("  1. determinism: same seed -> bit-identical world; different seed -> different world")


# ---------------------------------------------------------------------------
# 2. Nesting across eps and u
# ---------------------------------------------------------------------------

def test_nesting_eps_u():
    base = make_toy_base()
    ed = base["ed"]
    A = ed[ed["relation"] == "pumping"]
    attributed = set(zip(A["src"], A["dst"]))

    pairs = {}
    for eps, u in ((0.0, 0.0), (0.0, 0.3), (0.0, 0.6), (0.1, 0.3), (0.3, 0.3), (0.5, 0.3)):
        e_tr, _ = TV2.truth_graph_v2(base, eps, u, seed=7)
        tp = e_tr[e_tr["relation"] == "pumping"]
        pairs[(eps, u)] = set(zip(tp["src"], tp["dst"]))

    assert pairs[(0.0, 0.0)] == attributed, "eps=0, u=0 must equal D's attributed pumping pairs"
    assert attributed <= pairs[(0.0, 0.3)] <= pairs[(0.0, 0.6)], "truth must nest monotonically in u"
    dropped_01 = attributed - pairs[(0.1, 0.3)]
    dropped_03 = attributed - pairs[(0.3, 0.3)]
    dropped_05 = attributed - pairs[(0.5, 0.3)]
    assert dropped_01 <= dropped_03 <= dropped_05, "false attributed pairs must nest monotonically in eps"

    # Non-pumping edges in normal world match D; in slice G match C.
    e_norm, _ = TV2.truth_graph_v2(base, 0.1, 0.3, seed=7, variant=None)
    e_g, _ = TV2.truth_graph_v2(base, 0.1, 0.3, seed=7, variant="G")
    for rel in ("recharge", "recharge_unitwide", "recharge_leakage", "river", "canal"):
        assert len(e_norm[e_norm["relation"] == rel]) == len(ed[ed["relation"] == rel]), rel
    assert set(e_g.loc[e_g["relation"].str.startswith("recharge"), "relation"]) == {"recharge"}
    assert len(e_g[e_g["relation"] == "river"]) == len(base["ec"][base["ec"]["relation"] == "river"])
    print("  2. nesting across eps and u: exact match at (0, 0), nested in u and eps; slice G uses C's non-pumping edges")


# ---------------------------------------------------------------------------
# 3. Variance shares (pi, recharge equal sharing, noise nu)
# ---------------------------------------------------------------------------

def test_variance_shares_and_pi():
    base = make_toy_base()
    tr = base["train"]
    for pi in (0.1, 0.3, 0.5):
        w = TV2.make_world_v2(base, 2, **dict(TV2.BASE, pi=pi))
        pump_idx = TV2.TRUTH_CHANNELS.index("pumping")
        sh = w["params"]["share"]
        core_pump = w["core"] & (sh[:, pump_idx] > 0)
        assert core_pump.sum() >= 4
        # Marginal pumping share is exact; realised pumping share on core wells with true pumping is close to pi.
        assert np.allclose(sh[core_pump, pump_idx], pi)
        pi_real = w["realised"]["pi_explained_median_core"]
        assert abs(pi_real - pi) < 0.15, f"pi={pi}: realised={pi_real}"

        # Total recharge training variance matches total_rch_share * sd_real^2, and active recharge channels
        # within each well have identical training variance (equal sharing).
        sd_real = np.maximum(
            H.hybrid_arrays(base["P"], w["routed"]["truth"], kernel_weeks=base["K"])["sd"][:, 0], H.SD_FLOOR
        )
        for i in range(len(base["codes"])):
            act = [ch for c, ch in enumerate(TV2.RECHARGE_CHANNELS) if sh[i, c] > 0]
            if not act:
                continue
            want_var = w["params"]["total_rch_share"][i] * sd_real[i] ** 2
            got_var = float(w["contrib"]["recharge"][i, tr].var())
            assert np.isclose(got_var, want_var, rtol=1e-6), (i, got_var, want_var)
            ch_vars = [float(w["contrib"][ch][i, tr].var()) for ch in act]
            assert np.allclose(ch_vars, ch_vars[0], rtol=1e-6), (i, ch_vars)

        # AR(1) noise variance = nu * clean signal variance on training weeks.
        clean_var = w["clean"][:, tr].var(axis=1)
        noise_var = w["noise"][:, tr].var(axis=1)
        pos = clean_var > 0
        assert np.allclose(noise_var[pos] / clean_var[pos], TV2.BASE["nu"], rtol=1e-6)
    print("  3. variance shares: realised pi close to dial across 0.1/0.3/0.5; equal recharge channel shares; exact nu")


# ---------------------------------------------------------------------------
# 4. Hidden variation only on imputed facility-years
# ---------------------------------------------------------------------------

def test_hidden_variation_imputed_facility_years_only():
    base = make_toy_base()
    w = TV2.make_world_v2(base, 5, **TV2.BASE)
    vol, vol_t = w["vol"], w["vol_truth"]
    imp = base["imputed_fy"]
    years = vol.index.year

    n_decl_checked = 0
    n_imp_changed = 0
    for y in imp.index:
        row_sel = years == y
        for f in vol.columns:
            a = vol.loc[row_sel, f].to_numpy()
            b = vol_t.loc[row_sel, f].to_numpy()
            if imp.loc[y, f]:
                if (a > 0).any() and not np.allclose(a, b):
                    n_imp_changed += 1
            else:
                # Declared facility-years must be bit-for-bit untouched (including in 2012-2015 where
                # other facilities in the SAME calendar year ARE imputed!).
                assert np.array_equal(a, b), f"declared ({f}, {y}) was modified!"
                n_decl_checked += 1

    assert n_decl_checked > 50 and n_imp_changed > 30, (n_decl_checked, n_imp_changed)
    # Specifically verify partial-imputation year 2013: F0 (declared) unchanged, F1 (imputed) changed.
    assert np.array_equal(vol.loc[years == 2013, "F0"].to_numpy(), vol_t.loc[years == 2013, "F0"].to_numpy())
    assert not np.allclose(vol.loc[years == 2013, "F1"].to_numpy(), vol_t.loc[years == 2013, "F1"].to_numpy())

    # Mean-1 check across many facilities for log-normal hidden variation.
    idx = pd.date_range("2010-01-03", "2019-12-29", freq="W-SUN")
    rng = np.random.default_rng(0)
    many = pd.DataFrame(np.ones((len(idx), 2000)), index=idx, columns=[f"F{k}" for k in range(2000)])
    for y in range(2012, 2020):
        many.loc[idx.year == y] *= rng.lognormal(0.0, 0.4, 2000)
    imp_many = pd.DataFrame(
        {c: [y < 2012 for y in range(2010, 2020)] for c in many.columns},
        index=pd.Index(range(2010, 2020), name="year"),
    )
    out_many, _ = TV2.hidden_variation_facility_years(
        many, imp_many, np.ones(len(idx), dtype=bool), np.random.default_rng(1)
    )
    mean_factor = float((out_many.loc[idx.year == 2010].sum() / many.loc[idx.year == 2010].sum()).mean())
    assert abs(mean_factor - 1.0) < 0.03, mean_factor
    print(f"  4. hidden variation: {n_decl_checked} declared facility-years bit-identical, "
          f"{n_imp_changed} imputed facility-years perturbed (partial year 2013 verified; mean factor {mean_factor:.3f})")


# ---------------------------------------------------------------------------
# 5. Zero recharge without a recharge channel & placeholder masking
# ---------------------------------------------------------------------------

def test_zero_recharge_and_placeholders():
    base = make_toy_base()
    w = TV2.make_world_v2(base, 3, **TV2.BASE)
    i_w3 = base["codes"].index("W3")
    assert float(np.abs(w["contrib"]["recharge"][i_w3]).max()) == 0.0
    for ch in TV2.RECHARGE_CHANNELS:
        assert float(np.abs(w["contrib"][ch][i_w3]).max()) == 0.0
        assert w["params"]["gain"][i_w3, TV2.TRUTH_CHANNELS.index(ch)] == 0.0

    # Placeholder weeks on W0 must be NaN in synthetic heads even where real heads were finite.
    ph = base["placeholder_mask"]
    assert ph.sum() == 10
    assert np.isnan(w["head"][ph]).all()
    real_head = base["P"]["head"].to_numpy().reshape(len(base["codes"]), len(base["weeks"]))
    expected_obs = np.isfinite(real_head) & (~ph)
    assert np.array_equal(np.isfinite(w["head"]), expected_obs)
    print("  5. zero recharge for well without truth recharge channel (W3 == 0.0); 10 placeholder weeks masked")


# ---------------------------------------------------------------------------
# 6. Synthetic mu/sd and zero real-head leakage into learner
# ---------------------------------------------------------------------------

def test_no_real_head_leakage():
    base1 = make_toy_base(seed=42)
    w = TV2.make_world_v2(base1, 4, **TV2.BASE)

    # Check learner's mu_i and sd_i equal the synthetic heads' training mean/std (build_panel ddof=1).
    tr = base1["train"]
    synth_tr = np.where(tr[None, :], w["head"], np.nan)
    want_mu = np.nanmean(synth_tr, axis=1)
    want_sd = np.nanstd(synth_tr, axis=1, ddof=1)

    for arm in TV2.ARMS:
        d1 = TV2.learner_data(base1, w, arm)
        assert np.allclose(d1["mu"][:, 0], want_mu, rtol=1e-12, atol=1e-12), arm
        assert np.allclose(d1["sd"][:, 0], want_sd, rtol=1e-12, atol=1e-12), arm

    # Wildly change EVERY real head value (preserving only which weeks are observed/NaN),
    # recompute real mu/sd in base2["P"], and verify learner_data & arm_graph are bit-identical!
    base2 = dict(base1)
    P2 = base1["P"].copy()
    finite = P2["head"].notna()
    P2.loc[finite, "head"] = P2.loc[finite, "head"] * -7.3 + 9999.0
    tr2 = P2[P2["split"] == "train"].groupby("code_bss")["head"].agg(["mean", "std"])
    P2 = P2.drop(columns=["mu", "sd"]).merge(tr2.rename(columns={"mean": "mu", "std": "sd"}), on="code_bss")
    base2["P"] = P2

    for arm in TV2.ARMS:
        d1 = TV2.learner_data(base1, w, arm)
        d2 = TV2.learner_data(base2, w, arm)
        assert np.array_equal(d1["head"], d2["head"], equal_nan=True), arm
        assert np.array_equal(d1["mu"], d2["mu"]), arm
        assert np.array_equal(d1["sd"], d2["sd"]), arm
        assert np.array_equal(d1["channel_mask"], d2["channel_mask"]), arm
        for k in d1["X"]:
            assert np.array_equal(d1["X"][k], d2["X"][k]), (arm, k)
        g1, idx1 = TV2.arm_graph(base1, w, arm)
        g2, idx2 = TV2.arm_graph(base2, w, arm)
        assert np.array_equal(idx1, idx2)
        for nt in g1.node_types:
            assert torch.equal(g1[nt].x, g2[nt].x), (arm, nt)

    print("  6. learner mu/sd match synthetic training statistics; altering all real head values changes 0 learner bytes")


# ---------------------------------------------------------------------------
# 7. Toy fit, scores, sign-violation == 0, per-well cut, settings, resume, guard
# ---------------------------------------------------------------------------

def test_toy_fit_and_run_cell():
    base = make_toy_base(seed=42, K=32, start="2018-01-07", end="2023-02-26")
    # Tiny settings for a fast toy fit (4 stage-A + 2 stage-B epochs, seeds 0, 1, 2).
    toy_settings, pilot_flag = TV2.load_settings(None, kernel_weeks=base["K"])
    assert pilot_flag is True
    for arm in TV2.ARMS:
        toy_settings[arm]["epochs"] = 4
        toy_settings[arm]["epochs_b"] = 2

    # Verify per_well_cut_v2 isolates each well's own true facilities.
    w_cut = TV2.make_world_v2(base, 0, **TV2.BASE)
    dr = TWIN.drought(base["weeks"])
    cut_c = TV2.per_well_cut_v2(w_cut, "C")
    assert np.allclose(cut_c["pump_gw"][:, ~dr], w_cut["routed"]["C"]["pump_gw"][:, ~dr], equal_nan=True)
    assert float((cut_c["pump_gw"][:, dr] - w_cut["routed"]["C"]["pump_gw"][:, dr]).min()) < 0.0
    # On oracle T, per-well cut == plain-wide cut (only true pairs exist).
    cut_t = TV2.per_well_cut_v2(w_cut, "T")
    tr = w_cut["edges"]["truth"]
    true_fac = sorted(set(tr.loc[tr["relation"] == "pumping", "src"]))
    v_plain = w_cut["vol"].copy()
    v_plain.loc[dr, [f for f in true_fac if f in v_plain.columns]] *= 1.0 - TV2.CUT
    rt_plain = TV2._override_pumping(
        w_cut["routed"]["T"], tr, base["codes"], base["weeks"], v_plain, None, base["record_start"]
    )
    assert np.allclose(cut_t["pump_gw"], rt_plain["pump_gw"], rtol=0, atol=1e-9, equal_nan=True)

    # Verify independent timing slice preserves annual volume totals and keeps declared <= total.
    w_ind = TV2.make_world_v2(base, 0, **dict(TV2.BASE, timing="independent"))
    a0 = base["vol"].groupby(base["weeks"].year).sum().to_numpy()
    a1 = w_ind["vol"].groupby(base["weeks"].year).sum().to_numpy()
    assert np.allclose(a0, a1, rtol=1e-9)
    assert (w_ind["vol_decl"].to_numpy() <= w_ind["vol"].to_numpy() + 1e-12).all()

    # End-to-end toy fit through run_cell (timed on 1 thread for expected cost measurement).
    t0 = time.perf_counter()
    with patch.dict(os.environ, {"PFE_THREADS": "1"}), TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        TV2.run_cell(
            base, TV2.BASE, [0], "toy_twin_v2",
            arm_settings=toy_settings, pilot=True, seeds=(0, 1, 2), arms=TV2.ARMS,
            results_dir=tmp_path,
        )
        elapsed = time.perf_counter() - t0
        cell_dir = tmp_path / "toy_twin_v2" / TWIN.cell_tag(TV2.BASE)
        wf = cell_dir / "world_0.json"
        assert wf.is_file() and (cell_dir / "world_0_nets.pt").is_file() and (cell_dir / "manifest.json").is_file()
        rec = json.loads(wf.read_text(encoding="utf-8"))
        assert rec["twin_version"] == 2 and rec["pilot"] is True
        s = rec["scores"]
        assert s["wells"] == 5 and s["true_pumping_wells"] > 0
        for arm in TV2.ARMS:
            assert s[f"violation_rate_{arm}"] == 0.0, (arm, s[f"violation_rate_{arm}"])
            assert np.isfinite(s[f"pumping_error_{arm}"]) and s[f"pumping_error_{arm}"] >= 0.0
            assert np.isfinite(s[f"seed_spread_{arm}"]) and s[f"seed_spread_{arm}"] >= 0.0
            assert np.isfinite(s[f"nse_drought_{arm}"])
            assert np.isfinite(s[f"intervention_well_rel_error_{arm}"])
            assert 0.0 <= s[f"intervention_well_sign_{arm}"] <= 1.0
        for k in ("log_rmse_D_over_C", "log_rmse_T_over_C", "log_rmse_D_over_T"):
            assert np.isfinite(s[k]), k
        assert len(rec["per_well"]["code_bss"]) == s["wells"]

        # Resume with identical settings skips immediately; changed settings stop.
        t_skip = time.perf_counter()
        TV2.run_cell(
            base, TV2.BASE, [0], "toy_twin_v2",
            arm_settings=toy_settings, pilot=True, seeds=(0, 1, 2), arms=TV2.ARMS,
            results_dir=tmp_path,
        )
        assert time.perf_counter() - t_skip < 0.5
        bad_settings = json.loads(json.dumps(toy_settings))
        bad_settings["D"]["epochs"] = 7
        try:
            TV2.run_cell(
                base, TV2.BASE, [0, 1], "toy_twin_v2",
                arm_settings=bad_settings, pilot=True, seeds=(0, 1, 2), arms=TV2.ARMS,
                results_dir=tmp_path,
            )
        except SystemExit as err:
            assert "arm_settings" in str(err), err
        else:
            raise AssertionError("resuming with changed settings must raise SystemExit")
        assert not (cell_dir / "world_1.json").exists()

        # Verify load_settings from a tune_hgnn-style directory and from a JSON file.
        tune_dir = tmp_path / "tuned"
        for arm, ep in (("C", 400), ("D", 600)):
            d = tune_dir / f"hgnn_{arm}_tuning"
            d.mkdir(parents=True)
            (d / "best.json").write_text(json.dumps({
                "params": {"epochs": ep, "epochs_b": 100, "lr": 0.008, "lam_shape": 0.2, "r": 0.1, "lam_delta": 0.05},
                "config": {"arm": arm, "epochs": ep, "epochs_b": 100, "lr": 0.008, "lam_shape": 0.2, "lam_gain": 0.02, "lam_delta": 0.05,
                           "imputed_pumping": "flat"},
            }), encoding="utf-8")
        loaded, is_pilot = TV2.load_settings(tune_dir)
        assert is_pilot is False
        assert loaded["C"]["epochs"] == 400 and loaded["D"]["epochs"] == 600 and loaded["T"]["epochs"] == 600
        assert np.isclose(loaded["D"]["lam_gain"], 0.02)
        assert loaded["T"]["imputed_pumping"] == "flat"
        # Settings tuned before the imputed-pumping amendment (2026-11-28) are refused.
        old = tmp_path / "tuned_old"
        for arm in ("C", "D"):
            (old / f"hgnn_{arm}_tuning").mkdir(parents=True)
            (old / f"hgnn_{arm}_tuning" / "best.json").write_text(json.dumps(
                {"params": {"epochs": 400}, "config": {"arm": arm, "epochs": 400}}), encoding="utf-8")
        try:
            TV2.load_settings(old)
        except ValueError as err:
            assert "imputed-pumping amendment" in str(err), err
        else:
            raise AssertionError("pre-amendment tuned settings must be refused")

        cfg_json = tmp_path / "settings.json"
        cfg_json.write_text(json.dumps({"C": {"epochs": 350, "lam_shape": 0.5, "r": 0.2}, "D": {"epochs": 450}}))
        loaded2, is_pilot2 = TV2.load_settings(cfg_json)
        assert is_pilot2 is False and loaded2["C"]["epochs"] == 350 and np.isclose(loaded2["C"]["lam_gain"], 0.1)
        assert loaded2["T"]["epochs"] == 450

    # CLI refuses to train without PFE_ALLOW_TRAIN=1.
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop(H.ALLOW_TRAIN_ENV, None)
        try:
            TV2.main(["--run", "_guard_test", "--worlds", "0"])
        except SystemExit as err:
            assert H.ALLOW_TRAIN_ENV in str(err)
        else:
            raise AssertionError("twin_v2 CLI must refuse without PFE_ALLOW_TRAIN=1")

    print(f"  7. toy fit end-to-end (6 wells, 4+2 epochs, 3 arms x 3 seeds, 1 thread in {elapsed:.2f}s): "
          f"all scores finite, violation_rate=0.0, per-well cut ok, settings/resume/guard ok")
    return elapsed


# ---------------------------------------------------------------------------
# 8. Sign test & twin_v2_report
# ---------------------------------------------------------------------------

def test_sign_test_and_report():
    p20 = REP.sign_test_one_sided(20, 30)
    assert abs(p20 - 0.04936857335269451) < 1e-12 and round(p20, 3) == 0.049, p20
    p19 = REP.sign_test_one_sided(19, 30)
    assert abs(p19 - 0.10024421103298664) < 1e-12 and p19 > 0.05, p19
    assert REP.sign_test_one_sided(30, 30) == 2 ** -30
    assert REP.sign_test_one_sided(0, 30) == 1.0
    assert np.isnan(REP.sign_test_one_sided(0, 0))

    def _fake_world(cell_dir, w, *, pilot, err_c, err_d, err_t=0.15, dials=None):
        d = TV2.BASE if dials is None else dials
        cfg = {
            "twin_version": 2, "dials": d, "arms": ["C", "D", "T"], "seeds": [0, 1, 2],
            "arm_settings": {"C": {"epochs": 500}, "D": {"epochs": 500}, "T": {"epochs": 500}},
            "pilot": pilot, "export_release": "r1", "policy": "main",
            "kernel_weeks": 416, "river_rule": "declared", "inputs_sha256": "abc",
        }
        rec = {
            "twin_version": 2, "scores_version": 1, "world": w, "pilot": pilot, "dials": d,
            "realised": {"u_median_core": 0.3, "eps": 0.1, "pi_explained_median_core": d["pi"],
                         "core_with_true_pumping": 25, "core_with_recharge": 32},
            "scores": {
                "pumping_error_C": err_c, "pumping_error_D": err_d, "pumping_error_T": err_t,
                "seed_spread_C": 0.03, "seed_spread_D": 0.02, "seed_spread_T": 0.01,
                "log_rmse_D_over_C": -0.02, "log_rmse_T_over_C": -0.05, "log_rmse_D_over_T": 0.03,
                "nse_drought_C": 0.55, "nse_drought_D": 0.58, "nse_drought_T": 0.63,
                "violation_rate_C": 0.0, "violation_rate_D": 0.0, "violation_rate_T": 0.0,
                "intervention_well_rel_error_C": 0.45, "intervention_well_rel_error_D": 0.30,
                "intervention_well_rel_error_T": 0.20,
                "intervention_well_sign_C": 0.90, "intervention_well_sign_D": 0.95,
                "intervention_well_sign_T": 1.00,
                "seconds_C": 120.0, "seconds_D": 130.0, "seconds_T": 125.0,
            },
            "config": cfg,
        }
        cell_dir.mkdir(parents=True, exist_ok=True)
        (cell_dir / f"world_{w}.json").write_text(json.dumps(rec), encoding="utf-8")

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        # 30 tuned base worlds: 20 where D < C -> PASS (p = 0.0494).
        base_dir = root / "twin_v2" / REP.BASE_CELL
        for w in range(30):
            _fake_world(base_dir, w, pilot=False, err_c=0.40, err_d=0.30 if w < 20 else 0.45)
        # 10 descriptive slice worlds (pi 0.1).
        sl_dials = dict(TV2.BASE, pi=0.1)
        sl_dir = root / "twin_v2_slices" / TWIN.cell_tag(sl_dials)
        for w in range(10):
            _fake_world(sl_dir, w, pilot=False, err_c=0.42, err_d=0.35 if w < 7 else 0.48, dials=sl_dials)

        df = REP.load(["twin_v2", "twin_v2_slices"], results_dir=root)
        v = REP.base_cell_verdict(df[df["cell"] == REP.BASE_CELL])
        assert v["wins_d"] == 20 and v["wins_c"] == 10 and v["ties"] == 0 and v["verdict"] == "PASS", v
        md = REP.render(df)
        assert "PILOT OUTPUT" not in md and "| PASS |" in md and "0.0494" in md and "Descriptive slices" in md

        # Pilot run must carry the pilot banner and never PASS Gate R3.
        pilot_dir = root / "twin_v2_pilot" / REP.BASE_CELL
        for w in range(30):
            _fake_world(pilot_dir, w, pilot=True, err_c=0.40, err_d=0.25)
        df_p = REP.load(["twin_v2_pilot"], results_dir=root)
        vp = REP.base_cell_verdict(df_p)
        assert vp["pilot"] is True and vp["verdict"].startswith("PILOT"), vp
        md_p = REP.render(df_p)
        assert "PILOT OUTPUT" in md_p and "**pilot**" in md_p

        # Mixed settings in one cell must raise SystemExit.
        _fake_world(pilot_dir, 30, pilot=False, err_c=0.40, err_d=0.25)
        try:
            REP.load(["twin_v2_pilot"], results_dir=root)
        except SystemExit as err:
            assert "must not mix" in str(err)
        else:
            raise AssertionError("report loader must stop on mixed settings in one cell")

    print(f"  8. sign test & report: 20/30 -> p={p20:.4f} (PASS), 19/30 -> p={p19:.4f}, "
          "pilot label & descriptive slices & mixed-cell guard ok")


# ---------------------------------------------------------------------------
# 9. Optional real-v5 export check (runs only when release.check() passes)
# ---------------------------------------------------------------------------

def test_real_v5_export_if_ready():
    try:
        from src.kg import release
        release.check()
    except Exception as exc:
        print(f"  9. real v5 export check: skipped (release.check() not ready: {exc})")
        return

    exp_dir = H._export_dir("main")
    if not (exp_dir / "edges_D.parquet").is_file():
        print(f"  9. real v5 export check: skipped ({exp_dir} missing edges_D.parquet)")
        return

    base = TV2.load_base(policy="main")
    w = TV2.make_world_v2(base, 0, **TV2.BASE)
    n_wells = len(base["codes"])
    assert n_wells == len(w["codes"]) >= 60 and int(w["core"].sum()) == 33, (n_wells, int(w["core"].sum()))
    # Verify placeholder weeks (CORNEILLA PD5: 60 weeks) are masked in synthetic heads.
    assert int(base["placeholder_mask"].sum()) == 60
    assert np.isnan(w["head"][base["placeholder_mask"]]).all()
    # Verify CARRIE (and any other well without a recharge channel in v5 main D) has zero truth recharge.
    has_any_rch = (
        w["routed"]["truth"]["has_recharge_local"]
        | w["routed"]["truth"]["has_recharge_regional"]
        | w["routed"]["truth"]["has_recharge_leakage"]
    )
    assert w["realised"]["core_with_recharge"] == 32
    assert (~has_any_rch).any()
    for i in np.flatnonzero(~has_any_rch):
        assert float(np.abs(w["contrib"]["recharge"][i]).max()) == 0.0
    # Verify slice G and independent timing build cleanly on real v5.
    w_g = TV2.make_world_v2(base, 0, **dict(TV2.BASE, variant="G"))
    assert w_g["realised"]["core_with_recharge"] == 33
    w_ind = TV2.make_world_v2(base, 0, **dict(TV2.BASE, timing="independent"))
    assert np.isfinite(w_ind["clean"]).all()
    # Verify learner_data, arm_graph, and zero-training HybridGNN forward pass for C, D, and T.
    max_centre_err = 0.0
    for arm in TV2.ARMS:
        d = TV2.learner_data(base, w, arm)
        gd, w_idx = TV2.arm_graph(base, w, arm)
        assert len(d["codes"]) == n_wells and len(w_idx) == n_wells
        assert gd["well"].x.shape[0] == 65
        for i, code in enumerate(d["codes"]):
            assert gd["well"].node_codes[int(w_idx[i])] == code
        net = H.HybridGNN(
            graph_data=gd, group_of=d["group_of"], n_groups=len(d["groups"]),
            well_graph_idx=w_idx, gain_scale=np.maximum(d["sd"][:, 0], H.SD_FLOOR),
            channel_mask=d["channel_mask"], stage="B", signs="gate3", kernel_weeks=base["K"],
        )
        net.eval()
        X_t = {k: torch.from_numpy(v) for k, v in d["X"].items()}
        obs = torch.from_numpy(np.isfinite(d["head"]) & (d["split"] == "train"))
        net.estimate_centres(X_t, obs)
        with torch.no_grad():
            y = net(X_t).numpy()
            c = net.contributions(X_t).numpy()
        assert np.isfinite(y).all() and np.isfinite(c).all(), arm
        err = max(abs(float(y[i, obs[i].numpy()].mean())) for i in range(n_wells) if obs[i].any())
        assert err < 1e-5, (arm, err)
        max_centre_err = max(max_centre_err, err)
    print(f"  9. real v5 export check: passed ({n_wells} modelled / 65 graph wells, 33 core, "
          f"{int(base['placeholder_mask'].sum())} placeholder weeks masked, "
          f"max zero-train centre err {max_centre_err:.2e}, realised={w['realised']})")


def test_tuned_settings_resolved():
    """Tuned settings (best.json keeps the CLI's unresolved sign_ref: null) reach the learner resolved exactly as
    the model's own preparation resolves them for the tuner's fits (hybrid_gnn._canonicalize_args)."""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for arm in ("C", "D"):
            config = H._parser_defaults() | {"arm": arm, "epochs": 486, "epochs_b": 296, "lr": 0.005,
                                             "lam_shape": 0.04, "lam_gain": 0.002, "lam_delta": 0.09}
            assert config["sign_ref"] is None and config["imputed_pumping"] == "flat"
            folder = root / f"hgnn_{arm}_tuning"
            folder.mkdir()
            (folder / "best.json").write_text(json.dumps({"arm": arm, "config": config, "params": {}}))
        settings, pilot = TV2.load_settings(root)
        assert not pilot
        for arm in ("C", "D", "T"):
            opt = H._canonicalize_args(H.args_from_config(H._parser_defaults() | {"arm": "D"}))
            assert settings[arm]["sign_ref"] == opt["sign_ref"] == "gate3", settings[arm]
            assert settings[arm]["signs"] == opt["signs"] and settings[arm]["stage"] == opt["stage"]
    real = Path(__file__).resolve().parents[1] / "results" / "v5"
    if (real / "hgnn_D_tuning" / "best.json").exists():
        settings, pilot = TV2.load_settings(real)
        assert not pilot and all(settings[a]["sign_ref"] == "gate3" for a in ("C", "D", "T"))
    print("  tuned settings resolved (sign_ref gate3 from a null in best.json): passed")


def _fake_pool_job(job):
    """A pool child for the test: records itself, sees the parent's inputs, fails on purpose for one world."""
    import json as _json

    run, dials, w = job
    folder = Path(TV2._POOL["base"]["folder"])
    lock = folder / "running"
    lock.mkdir(exist_ok=True)
    me = lock / str(os.getpid())
    me.touch()
    peak = len(list(lock.iterdir()))
    time.sleep(0.3)
    me.unlink()
    with (folder / "jobs.jsonl").open("a") as handle:
        handle.write(_json.dumps({"run": run, "tag": TWIN.cell_tag(dials), "world": w, "peak": peak,
                                  "parent_marker": TV2._POOL["base"]["marker"]}) + "\n")
    if w == 1 and run == "base_run":
        raise RuntimeError("planted failure")


def test_slice_cli_and_runner_pool():
    """--slice picks one slice's cell; the job list puts the base cell's worlds first; the forked pool runs at most
    --pool jobs at once, children see the parent's loaded inputs, and a failed job is reported while the others run;
    the v5 runner calls one twin process per step with one thread per child (no fitting anywhere)."""
    import subprocess
    import sys

    parser = TV2.build_parser()
    args = parser.parse_args(["--run", "x", "--slice", "independent"])
    assert TV2.cells(args) == [dict(TV2.BASE, timing="independent")]
    for name, dials in zip(TV2.SLICE_NAMES, TV2.SLICES):
        assert TV2.cells(parser.parse_args(["--run", "x", "--slice", name])) == [dict(TV2.BASE, **dials)]
    assert len(TV2.cells(parser.parse_args(["--run", "x", "--slices"]))) == len(TV2.SLICES)
    for bad in (["--slice", "G", "--slices"], ["--pool", "0"]):
        try:
            TV2.main(["--run", "x", *bad])
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"{bad} accepted")
    jobs = TV2.job_list(parser.parse_args(["--run", "base_run", "--worlds", "0-1", "--add-slices", "sl",
                                            "--slice-worlds", "0"]))
    want = [("base_run", TWIN.cell_tag(TV2.BASE), w) for w in (0, 1)] + \
        [("sl", TWIN.cell_tag(dict(TV2.BASE, **d)), 0) for d in TV2.SLICES]
    assert [(r, TWIN.cell_tag(d), w) for r, d, w in jobs] == want, jobs

    with TemporaryDirectory() as directory:
        folder = Path(directory)
        base = {"folder": str(folder), "marker": "loaded once in the parent"}
        with redirect_stdout(io.StringIO()) as out:
            failed = TV2.run_pool(jobs, base, {}, True, seeds=(0,), arms=("C",), save_nets=False, processes=2,
                                  target=_fake_pool_job)
        records = [json.loads(line) for line in (folder / "jobs.jsonl").read_text().splitlines()]
        assert sorted((r["run"], r["world"]) for r in records) == sorted((r, w) for r, _, w in want)
        assert max(r["peak"] for r in records) <= 2
        assert all(r["parent_marker"] == "loaded once in the parent" for r in records)
        assert [(r, w) for r, _, w in failed] == [("base_run", 1)]
        assert "FAILED (exit code 1)" in out.getvalue() and "(6 of 6)" in out.getvalue()

    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        fake = folder / "fake_python"
        fake.write_text(f"#!{sys.executable}\n" + '''import json, os, sys
from pathlib import Path
folder = Path(os.environ["FAKE_EVENTS"])
with (folder / "calls.jsonl").open("a") as handle:
    handle.write(json.dumps({"argv": sys.argv[1:], **{k: os.environ.get(k) for k in (
        "PFE_THREADS", "PFE_ALLOW_TRAIN", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}) + "\\n")
''')
        fake.chmod(0o755)
        env = os.environ | {"PY": str(fake), "STEPS": "twin_v2_all twin_v2 twin_v2_slices", "FAKE_EVENTS": directory,
                            "TWIN_V2_END": "1", "TWIN_V2_SLICES_END": "0", "TWIN_V2_PARALLEL": "2",
                            "TWIN_V2_SETTINGS": "results/v5"}
        result = subprocess.run(["bash", "scripts/run_v5_cpu.sh"], cwd=root, env=env,
                                capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stdout + result.stderr
        calls = [json.loads(line) for line in (folder / "calls.jsonl").read_text().splitlines()]
        tail = ["--pool", "2", "--settings", "results/v5"]
        assert [c["argv"] for c in calls] == [
            ["-m", "src.models.twin_v2", "--run", "twin_v2", "--worlds", "0-1", "--add-slices", "twin_v2_slices",
             "--slice-worlds", "0-0", *tail],
            ["-m", "src.models.twin_v2", "--run", "twin_v2", "--worlds", "0-1", *tail],
            ["-m", "src.models.twin_v2", "--run", "twin_v2_slices", "--slices", "--worlds", "0-0", *tail],
        ], calls
        assert all(c["PFE_THREADS"] == c["OMP_NUM_THREADS"] == c["OPENBLAS_NUM_THREADS"] == c["MKL_NUM_THREADS"]
                   == "1" and c["PFE_ALLOW_TRAIN"] == "1" for c in calls)
    print("  slice CLI, job order, forked pool and runner: passed")


if __name__ == "__main__":
    started = time.perf_counter()
    test_determinism()
    test_nesting_eps_u()
    test_variance_shares_and_pi()
    test_hidden_variation_imputed_facility_years_only()
    test_zero_recharge_and_placeholders()
    test_no_real_head_leakage()
    test_toy_fit_and_run_cell()
    test_sign_test_and_report()
    test_tuned_settings_resolved()
    test_slice_cli_and_runner_pool()
    test_real_v5_export_if_ready()
    print(f"test_twin_v2: all checks passed ({time.perf_counter() - started:.2f}s)")
