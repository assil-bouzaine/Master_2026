"""Semi-synthetic twin v2 for Hybrid-GNN v2 (analysis plan v3 §7 and §7.1).

    PFE_DATASET=v5 PFE_ALLOW_TRAIN=1 python -m src.models.twin_v2 --run twin_v2 --worlds 0-29
    PFE_DATASET=v5 PFE_ALLOW_TRAIN=1 python -m src.models.twin_v2 --run twin_v2_slices --slices --worlds 0-9
    PFE_DATASET=v5 PFE_ALLOW_TRAIN=1 python -m src.models.twin_v2 --run twin_v2 --worlds 0-29 --settings results/v5/

Why this module exists
----------------------
Twin v1 (``src/models/twin.py``) tested the v4 linear-recharge response model. Hybrid-GNN v2
introduces a monotone soil bucket, three recharge channels (local, regional, overlying leakage),
two-component fast+slow Gamma kernels, river-basin canals, a static heterogeneous GATv2 parameter
encoder, and declared-only pumping calibration (``docs/analysis_plan_v3.md`` §3). Twin v2
reuses v1's truth-graph dials, nested random streams, AR(1) noise, and intervention scoring on
the **v5** inputs with **Hybrid-GNN v2** as the learner (§7.1).

What each synthetic world keeps from reality:
- the 65 wells, v5 weekly calendar (from 1990), weather cells, facility volumes (with per
  facility-year ``imputed`` flags), river gauges, basin-canal series, observed-head mask
  (with suspect placeholder weeks masked out), and train/validation/test splits.

How synthetic heads are generated (§7.1 points 1–3):
1. **Truth graph:** arm D's v5 export (three recharge channels, pumping, river, basin canals,
   plus structural edges) with v1's pumping dials ``eps`` (share of D's attributed pairs that
   are false) and ``u`` (share of true pumping volume carried by unattributed pairs), nested
   across cells via v1's ``pumping_graphs``. Slice G replaces the truth's recharge, river,
   canal, and well links with arm C's. Wells with no recharge edge in the truth get 0 recharge.
2. **Truth contributions (metres):**
   - each active recharge channel passes its routed rain and ETP through ``bucket.bucket``
     (``S_max`` log-uniform 20–200 mm, ``kappa`` log-uniform 0.05–0.5, ``beta`` uniform 0–0.3,
     per well and channel), then a fast+slow Gamma mixture (fast lag 2–12 wk, slow 20–104 wk,
     slow weight 0.2–0.8, shapes in 1.0–2.5). Active recharge channels carry equal training
     variance and their sum carries the well's total recharge variance share;
   - pumping: true facility volumes through one Gamma kernel (mean lag 2–12 wk); **imputed
     facility-years always carry hidden log-normal year-to-year variation** (truth differs from
     the dataset's imputed values while declared facility-years are untouched);
   - river (truth river edges) and canal (well's basin series): one Gamma kernel each (4–20 wk);
   - variance shares (training period): pumping ``pi``, river 0.1, canal 0.1, recharge the rest
     (at least 0.2); AR(1) noise with variance ``nu`` times the clean signal's, ``phi`` in 0.8–0.97.
3. **Learner:** Hybrid-GNN v2 in regime R1, stage B, signs ``gate3``, arms C, D and T (the
   truth's own edges routed through ``hybrid_gnn.routed_v5_inputs``), seeds 0, 1, 2. The
   learner's ``mu_i`` and ``sd_i`` come strictly from the world's synthetic training heads
   (computed exactly as ``features.build_panel`` does); no real head value ever reaches it.
   Without ``--settings``, arms use ``hybrid_gnn.build_parser`` defaults and every output is
   labelled **pilot** (never used for the Gate R3 criterion).
4. **Primary score (§7.1 point 5):** per world and arm, the pumping-contribution RMSE over
   drought weeks (3-seed mean fitted pumping contribution, centred on training weeks, against
   the truth's) divided by the sd of the well's clean training head, median over core wells
   with true pumping. Reported beside it: seed spread, drought log RMSE ratios D/C and T/C,
   sign-violation rate (0 by construction), and v1's per-well −20 % drought intervention score.

Output: ``results/<dataset>/<run>/<cell>/world_<k>.json``, ``world_<k>_nets.pt`` and
``manifest.json`` per cell (resumable, with identity verification so mixed settings stop).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import time
import warnings

import numpy as np
import pandas as pd
import torch

from src.config import DATASET, DATASET_DIR
from src.dataset import placeholders as PH
from src.models import bucket as BK
from src.models import hybrid_gnn as H
from src.models import kernels as KN
from src.models import routing as RT
from src.models import twin as TWIN
from src.models.evaluate import MIN_WEEKS, RESULTS
from src.models.features import build_panel, river_series
from src.models.hetero_graph import build_heterodata
from src.models.manifest import code_version, write_manifest

# ---------------------------------------------------------------------------
# Constants (docs/analysis_plan_v3.md §7.1)
# ---------------------------------------------------------------------------

TWIN_VERSION = 2
SCORES_VERSION = 1

ARMS = TWIN.ARMS                                       # ("C", "D", "T")
SEEDS = (0, 1, 2)
BASE = dict(TWIN.BASE)                                 # eps 0.1, u 0.3, pi 0.3, nu 0.25, reconstructed, None
SLICES = (
    {"pi": 0.1},
    {"pi": 0.5},
    {"timing": "independent"},
    {"variant": "G"},
)
SLICE_NAMES = ("pi0.1", "pi0.5", "independent", "G")   # CLI names of SLICES, in the same order
BASE_WORLDS = 30
SLICE_WORLDS = 10

RECHARGE_CHANNELS = H.RECHARGE_CHANNELS
RECHARGE_RELS = tuple(H.RECHARGE_RELATIONS.values())
NON_RECHARGE_TRUTH = ("pumping", "river", "canal")
TRUTH_CHANNELS = RECHARGE_CHANNELS + NON_RECHARGE_TRUTH
TRUTH_GROUPS = ("recharge", "pumping", "river", "canal")
TRUTH_SIGN = {
    "recharge_local": 1.0,
    "recharge_regional": 1.0,
    "recharge_leakage": 1.0,
    "pumping": -1.0,
    "river": 1.0,
    "canal": 1.0,
}

# Parameter ranges for twin v2 truth generator (§7.1 point 2).
BUCKET_S_MAX = (20.0, 200.0)       # mm, log-uniform per (well, channel)
BUCKET_KAPPA = (0.05, 0.5)         # weekly percolation fraction, log-uniform
BUCKET_BETA = (0.0, 0.3)           # fast bypass fraction, uniform
RCH_FAST_LAG = (2.0, 12.0)         # weeks, log-uniform
RCH_SLOW_LAG = (20.0, 104.0)       # weeks, log-uniform
RCH_W_SLOW = (0.2, 0.8)            # slow-component weight, uniform
SHAPE = TWIN.SHAPE                 # (1.0, 2.5): satisfies n_slow >= 1.0
WELL_SD = TWIN.WELL_SD
LAG_WEEKS = {
    "pumping": TWIN.LAG_WEEKS["pumping"],   # (2.0, 12.0)
    "river": TWIN.LAG_WEEKS["river"],       # (4.0, 20.0)
    "canal": TWIN.LAG_WEEKS["canal"],       # (4.0, 20.0)
}
SHARE_RIVER = TWIN.SHARE_RIVER
SHARE_CANAL = TWIN.SHARE_CANAL
MIN_RECHARGE_SHARE = TWIN.MIN_RECHARGE_SHARE
AR_RANGE = TWIN.AR_RANGE
CUT = TWIN.CUT
RIVER_RULE = "declared"

# Hyperparameters of Hybrid-GNN v2 that a settings file may override per arm.
SETTING_KEYS = (
    "epochs", "epochs_b", "lr", "weight_decay",
    "lam_shape", "lam_gain", "lam_delta", "lam_res",
    "stage", "signs", "sign_ref", "soft", "soft_stresses", "residual",
    "kernel_weeks", "hidden", "heads", "dropout", "n_layers", "bucket_smooth",
    "imputed_pumping",     # plan v3 §3.6, amended 2026-11-28 (flat imputed facility-years)
)

IDENTITY = (
    "twin_version", "dials", "arms", "seeds", "arm_settings", "pilot",
    "export_release", "policy", "kernel_weeks", "river_rule", "inputs_sha256",
)


# ---------------------------------------------------------------------------
# Dataset & base loading
# ---------------------------------------------------------------------------

def imputed_facility_years(weeks, pumping_weekly=None, pumping_points=None, facilities=None):
    """Boolean (year x facility) table: True where a groundwater facility-year is flagged imputed.

    In v5, pumping before 2012 is imputed and back-filled facility-years after 2012 (BNPE's 2018
    reporting break, plus post-2022 gaps) carry ``imputed=True`` per facility and year rather than
    on whole calendar years.
    """
    pw = pd.read_parquet(
        DATASET_DIR / "pumping_weekly.parquet",
        columns=["code_ouvrage", "week", "imputed"],
    ) if pumping_weekly is None else pumping_weekly
    pts = pd.read_parquet(
        DATASET_DIR / "pumping_points.parquet",
        columns=["code_ouvrage", "source"],
    ) if pumping_points is None else pumping_points

    gw = sorted(pts.loc[pts["source"] == "groundwater", "code_ouvrage"].unique())
    facs = list(facilities) if facilities is not None else gw
    years = sorted(int(y) for y in pd.DatetimeIndex(weeks).year.unique())
    if not len(pw) or not facs:
        return pd.DataFrame(False, index=pd.Index(years, name="year"), columns=facs)

    sub = pw.loc[pw["code_ouvrage"].isin(facs), ["code_ouvrage", "week", "imputed"]].copy()
    sub["year"] = pd.to_datetime(sub["week"]).dt.year
    sub["imputed"] = sub["imputed"].astype(bool)
    piv = (
        sub.groupby(["year", "code_ouvrage"])["imputed"]
        .any()
        .unstack("code_ouvrage")
        .reindex(index=years, columns=facs)
        .eq(True)
    )
    piv.index.name = "year"
    return piv


def placeholder_mask(codes, weeks, mask_df=None):
    """Boolean (N, T) array: True on suspect placeholder (well, week) pairs to mask out."""
    N, T = len(codes), len(weeks)
    out = np.zeros((N, T), dtype=bool)
    df = PH.load_mask() if mask_df is None else mask_df
    if df is None or df.empty:
        return out
    row = {c: i for i, c in enumerate(codes)}
    col = {pd.Timestamp(w): j for j, w in enumerate(pd.DatetimeIndex(weeks))}
    for code, wk in zip(df["code_bss"], pd.to_datetime(df["week"])):
        i, j = row.get(code), col.get(wk)
        if i is not None and j is not None:
            out[i, j] = True
    return out


def _filter_edges(edges, codes):
    """Keep all edges targeting the panel's wells, plus unit-to-unit ``overlies`` contacts."""
    code_set = set(codes)
    keep = (edges["relation"] == "overlies") | edges["dst"].isin(code_set)
    return edges.loc[keep].reset_index(drop=True)


def inputs_sha256_v2(P, vol, vol_decl, imputed_fy, ph_mask, weeks, river_rule=RIVER_RULE):
    """Digest of what every world shares besides the export (for cell identity checks)."""
    h = hashlib.sha256()
    key = P[["code_bss", "week", "split", "core"]].assign(obs=P["head"].notna())
    h.update(pd.util.hash_pandas_object(key, index=False).to_numpy().tobytes())
    h.update(np.ascontiguousarray(ph_mask, dtype=np.uint8).tobytes())
    h.update(np.ascontiguousarray(vol.reindex(index=weeks).to_numpy(dtype=float)).tobytes())
    h.update(np.ascontiguousarray(vol_decl.reindex(index=weeks).to_numpy(dtype=float)).tobytes())
    h.update(np.ascontiguousarray(imputed_fy.to_numpy(dtype=np.uint8)).tobytes())
    h.update("|".join(map(str, vol.columns)).encode())
    splits_path = DATASET_DIR / "splits.json"
    if splits_path.is_file():
        splits = json.loads(splits_path.read_text(encoding="utf-8"))
        h.update(np.ascontiguousarray(
            river_series(weeks, splits["train"][1], rule=river_rule)
            .sort_index(axis=1).to_numpy(dtype=float)
        ).tobytes())
        cb_path = DATASET_DIR / "canal_basins_weekly.parquet"
        if cb_path.is_file():
            cb = pd.read_parquet(cb_path).sort_values(["basin", "week"])
            h.update(pd.util.hash_pandas_object(cb, index=False).to_numpy().tobytes())
    return h.hexdigest()


def load_base(policy="main", kernel_weeks=H.KERNEL_WEEKS):
    """Load what every twin v2 world reuses on the active v5 dataset and main export.

    Real heads in ``P`` are used ONLY for: (a) the observed-week pattern (with placeholder weeks
    masked), and (b) the generator's realistic level/sd scaling. Nothing from the real heads ever
    reaches the learner (see ``synthetic_panel`` and ``learner_data``).
    """
    P = build_panel()
    P = P[P["mu"].notna()].sort_values(["code_bss", "week"]).reset_index(drop=True)
    codes = list(dict.fromkeys(P["code_bss"]))
    weeks = pd.DatetimeIndex(np.sort(P["week"].unique()))
    if len(P) != len(codes) * len(weeks):
        raise ValueError("the panel is not one row per well and week")
    split = P["split"].to_numpy().reshape(len(codes), len(weeks))
    if not (split == split[:1]).all():
        raise ValueError("twin v2 needs the same split for every well")

    ec, _ = RT.load_edges("C", policy)
    ed, meta = RT.load_edges("D", policy)
    ec = _filter_edges(ec, codes)
    ed = _filter_edges(ed, codes)

    pw = RT.pumping_table(1)
    record_start = pd.Timestamp(pw["week"].min())
    vol = RT.facility_volumes(weeks, reconstruction=1)
    vol_decl = RT.facility_volumes(weeks, reconstruction=1, declared_only=True)
    imp_fy = imputed_facility_years(weeks, facilities=list(vol.columns))
    ph_mask = placeholder_mask(codes, weeks)

    river_c_wells = H.constrained_wells("river", policy=policy, edges_d=ed)
    canal_c_wells = H.constrained_wells("canal", policy=policy, edges_d=ed)

    export_dir = H._export_dir(policy)
    graphs, well_graph_idx = {}, {}
    for arm, edges in (("C", ec), ("D", ed)):
        gd, idx = build_heterodata(export_dir, arm, tables={"edges": edges, "static_edges": ed}, policy=policy)
        graphs[arm] = gd
        well_graph_idx[arm] = np.array([idx["well"][c] for c in codes], dtype=np.int64)

    # Pre-route arms C and D once for the reconstructed dataset volumes (reused across all worlds).
    routed_base = {
        "C": H.routed_v5_inputs(edges=ec, codes=codes, weeks=weeks, river_rule=RIVER_RULE),
        "D": H.routed_v5_inputs(edges=ed, codes=codes, weeks=weeks, river_rule=RIVER_RULE),
    }

    return {
        "P": P,
        "codes": codes,
        "weeks": weeks,
        "split": split,
        "train": split[0] == "train",
        "ec": ec,
        "ed": ed,
        "vol": vol,
        "vol_decl": vol_decl,
        "record_start": record_start,
        "imputed_fy": imp_fy,
        "placeholder_mask": ph_mask,
        "river_c_wells": river_c_wells,
        "canal_c_wells": canal_c_wells,
        "export_dir": export_dir,
        "graphs": graphs,
        "well_graph_idx": well_graph_idx,
        "routed_base": routed_base,
        "K": int(kernel_weeks),
        "export": meta["release"],
        "policy": policy,
        "river_rule": RIVER_RULE,
        "inputs_sha256": inputs_sha256_v2(P, vol, vol_decl, imp_fy, ph_mask, weeks, RIVER_RULE),
    }


# ---------------------------------------------------------------------------
# Routing helpers
# ---------------------------------------------------------------------------

def _override_pumping(routed, edges, codes, weeks, volumes, declared_volumes, record_start):
    """Return a copy of ``routed`` with pumping arrays recomputed from supplied weekly volumes.

    Uses the exact matrix-multiplication and pre-record NaN rules of ``hybrid_gnn.routed_v5_inputs``.
    """
    out = dict(routed)
    N, T = len(codes), len(weeks)
    pe = edges[edges["relation"].isin(("pumping", "pumping_unattributed"))]
    fac = sorted(pe["src"].unique())
    if fac:
        v = volumes.reindex(index=weeks, columns=fac).fillna(0.0).to_numpy(dtype=float).T
        if record_start is not None:
            v[:, np.asarray(weeks < pd.Timestamp(record_start))] = np.nan
        if declared_volumes is not None:
            vd = declared_volumes.reindex(index=weeks, columns=fac).fillna(0.0).to_numpy(dtype=float).T
        else:
            vd = np.zeros_like(v)
    else:
        v = vd = np.zeros((0, T), dtype=float)
    for name, rel in (("pump_gw", "pumping"), ("pump_un", "pumping_unattributed")):
        Wp = RT._matrix(edges, rel, codes, fac) if fac else np.zeros((N, 0), dtype=float)
        out[name] = Wp @ v if fac else np.zeros((N, T), dtype=float)
        out[f"{name}_decl"] = Wp @ vd if fac else np.zeros((N, T), dtype=float)
        out[f"has_{rel}"] = Wp.sum(axis=1) > 0 if fac else np.zeros(N, dtype=bool)
    return out


def _route_v5(base, edges, *, volumes=None, declared_volumes=None, cached=None):
    """Route v5 stresses through ``hybrid_gnn.routed_v5_inputs(edges=...)`` (or fixture hook)."""
    codes, weeks = base["codes"], base["weeks"]
    if cached is not None:
        routed = cached
    elif "route_fn" in base:
        routed = base["route_fn"](edges, codes, weeks)
    else:
        routed = H.routed_v5_inputs(
            edges=edges, codes=codes, weeks=weeks, river_rule=base["river_rule"]
        )
    if volumes is not None:
        routed = _override_pumping(
            routed, edges, codes, weeks, volumes, declared_volumes, base.get("record_start")
        )
    return routed


# ---------------------------------------------------------------------------
# Truth graph, hidden variation, and truth contributions
# ---------------------------------------------------------------------------

def _truth_pumping_edges(pairs, cols):
    """Build a well-formed pumping edge table from ``twin.pumping_graphs`` pairs."""
    n = len(pairs)
    t = pd.DataFrame({
        "relation": ["pumping"] * n,
        "src_type": ["facility"] * n,
        "src": pairs["src"].to_numpy(),
        "dst": pairs["dst"].to_numpy(),
        "weight": pairs["weight"].to_numpy(dtype=float),
        "distance_m": pairs["distance_m"].to_numpy(dtype=float),
        "n_paths": np.ones(n, dtype=int),
        "sign": ["NegativeResponse"] * n,
        "eligible": np.ones(n, dtype=bool),
        "constrained": np.ones(n, dtype=bool),
    })
    return t.reindex(columns=cols)


def truth_graph_v2(base, eps, u, seed, variant=None):
    """Build the truth edge table for twin v2 and the per-well pumping-draw record.

    Reuses ``twin.pumping_graphs`` so ``eps`` and ``u`` preserve v1's exact meaning and nesting.
    Non-pumping edges come from arm D's v5 export (all three recharge channels, river, basin
    canals, and structural edges ``well_link``, ``monitors``, ``overlies``), with no fallback to
    arm C for wells lacking a recharge channel. In slice G, non-pumping edges come from arm C.
    """
    ec, ed = base["ec"], base["ed"]
    truth_p, rec = TWIN.pumping_graphs(base, eps, u, seed)
    pumping_rels = ("pumping", "pumping_unattributed")
    if variant == "G":
        other = ec[~ec["relation"].isin(pumping_rels)]
    else:
        other = ed[~ed["relation"].isin(pumping_rels)]
    edges = pd.concat([other, _truth_pumping_edges(truth_p, ed.columns)], ignore_index=True)
    return edges, rec


def hidden_variation_facility_years(vol, imputed_fy, train, rng):
    """Multiply imputed (facility, year) volumes by a log-normal factor of mean 1.

    Unlike v1's whole-year perturbation, this perturbs ONLY the (facility, year) entries flagged
    ``imputed`` in the v5 pumping table; declared facility-years are left bit-for-bit untouched.
    Each facility's CV is estimated from its declared training years (falling back to the median
    positive CV across facilities when a facility has fewer than 2 declared training years).
    """
    out = vol.copy()
    years = vol.index.year
    all_years = sorted(int(y) for y in np.unique(years))
    train_years = sorted(int(y) for y in np.unique(years[train]))
    cols = list(vol.columns)
    imp = imputed_fy.reindex(index=all_years, columns=cols, fill_value=False).astype(bool)

    annual = vol.groupby(years).sum().reindex(index=all_years, columns=cols, fill_value=0.0)
    annual_tr = annual.loc[train_years]
    imp_tr = imp.loc[train_years]
    dec_tr = annual_tr.where(~imp_tr)
    dec_mean = dec_tr.mean(axis=0)
    dec_std = dec_tr.std(axis=0)
    raw_cv = (dec_std / dec_mean.where(dec_mean > 0)).clip(upper=1.0)
    valid_pos = raw_cv.dropna()
    valid_pos = valid_pos[valid_pos > 0]
    fallback_cv = float(valid_pos.median()) if len(valid_pos) else 0.0
    cv = raw_cv.fillna(fallback_cv).to_numpy(dtype=float)

    n_perturbed = 0
    for y in all_years:
        z = rng.normal(0.0, 1.0, len(cols))
        mask_y = imp.loc[y].to_numpy(dtype=bool)
        if not mask_y.any():
            continue
        factors = np.exp(z[mask_y] * cv[mask_y] - 0.5 * cv[mask_y] ** 2)
        imp_cols = [c for c, m in zip(cols, mask_y) if m]
        row_sel = years == y
        out.loc[row_sel, imp_cols] = out.loc[row_sel, imp_cols].to_numpy(dtype=float) * factors[None, :]
        n_perturbed += int(mask_y.sum())
    return out, n_perturbed


def _declared_from_calendar(vol_cal, imputed_fy, record_start):
    """Declared part of calendar-spread volumes: zero on imputed facility-years and pre-record."""
    out = vol_cal.copy()
    years = vol_cal.index.year
    cols = list(vol_cal.columns)
    imp = imputed_fy.reindex(index=sorted(int(y) for y in np.unique(years)), columns=cols, fill_value=False)
    for y in imp.index:
        mask_y = imp.loc[y].to_numpy(dtype=bool)
        if mask_y.any():
            imp_cols = [c for c, m in zip(cols, mask_y) if m]
            out.loc[years == y, imp_cols] = 0.0
    if record_start is not None:
        out.loc[vol_cal.index < pd.Timestamp(record_start)] = 0.0
    return out


def draw_parameters_v2(group_of, n_groups, seed):
    """Draw physical truth parameters for one world using v1's dedicated ``params`` stream.

    - Per (well, recharge channel): bucket (``s_max``, ``kappa``, ``beta``) and fast+slow Gamma
      mixture (``mean_fast``, ``n_fast``, ``mean_slow``, ``n_slow``, ``w_slow``), §7.1 point 2.
    - Per well for pumping, river, canal: single Gamma kernel (``lag``, ``n``), drawn by aquifer
      group with log-normal well deviation as in twin v1.
    """
    rng = TWIN._gen(seed, "params")
    N = len(group_of)
    C = len(RECHARGE_CHANNELS)

    s_max = np.exp(rng.uniform(np.log(BUCKET_S_MAX[0]), np.log(BUCKET_S_MAX[1]), (N, C)))
    kappa = np.exp(rng.uniform(np.log(BUCKET_KAPPA[0]), np.log(BUCKET_KAPPA[1]), (N, C)))
    beta = rng.uniform(BUCKET_BETA[0], BUCKET_BETA[1], (N, C))

    mean_fast = np.exp(rng.uniform(np.log(RCH_FAST_LAG[0]), np.log(RCH_FAST_LAG[1]), (N, C)))
    n_fast = rng.uniform(SHAPE[0], SHAPE[1], (N, C))
    mean_slow = np.exp(rng.uniform(np.log(RCH_SLOW_LAG[0]), np.log(RCH_SLOW_LAG[1]), (N, C)))
    n_slow = rng.uniform(SHAPE[0], SHAPE[1], (N, C))
    w_slow = rng.uniform(RCH_W_SLOW[0], RCH_W_SLOW[1], (N, C))

    M = len(NON_RECHARGE_TRUTH)
    lag_other = np.zeros((N, M), dtype=np.float64)
    n_other = np.zeros((N, M), dtype=np.float64)
    lag_lo_safe = KN.MEAN_FAST_MIN * 1.01
    lag_hi_safe = KN.MEAN_SLOW_MAX * 0.99
    for r, name in enumerate(NON_RECHARGE_TRUTH):
        lo, hi = LAG_WEEKS[name]
        grp_lag = np.exp(rng.uniform(np.log(lo), np.log(hi), n_groups))[group_of]
        lag_other[:, r] = np.clip(grp_lag * np.exp(rng.normal(0.0, WELL_SD, N)), lag_lo_safe, lag_hi_safe)
        grp_n = rng.uniform(SHAPE[0], SHAPE[1], n_groups)[group_of]
        n_other[:, r] = np.clip(grp_n * np.exp(rng.normal(0.0, 0.1, N)), SHAPE[0], SHAPE[1])

    return {
        "s_max": s_max,
        "kappa": kappa,
        "beta": beta,
        "mean_fast": mean_fast,
        "n_fast": n_fast,
        "mean_slow": mean_slow,
        "n_slow": n_slow,
        "w_slow": w_slow,
        "lag_other": lag_other,
        "n_other": n_other,
    }


def truth_contributions_v2(X, has_truth, params, K, gain=None):
    """Unit-gain (or ``gain``-scaled) contributions ``(N, 6, T)`` in float64.

    Channel order matches ``TRUTH_CHANNELS``:
    ``(recharge_local, recharge_regional, recharge_leakage, pumping, river, canal)``.
    Inactive channels are strictly zeroed (preventing initial bucket storage from leaking into
    wells that have no recharge channel in the truth).
    """
    dtype = torch.float64
    P = torch.stack([torch.as_tensor(X[f"rain_{ch}"], dtype=dtype) for ch in RECHARGE_CHANNELS], dim=1)
    ETP = torch.stack([torch.as_tensor(X[f"ETP_{ch}"], dtype=dtype) for ch in RECHARGE_CHANNELS], dim=1)
    s_max = torch.as_tensor(params["s_max"], dtype=dtype)
    kappa = torch.as_tensor(params["kappa"], dtype=dtype)
    beta = torch.as_tensor(params["beta"], dtype=dtype)
    rch_mask = torch.as_tensor(has_truth[:, :len(RECHARGE_CHANNELS)], dtype=dtype)

    R_mm, _ = BK.bucket(P, ETP, s_max, kappa, beta, smooth=0.0)
    S_rch = (R_mm / H.RECHARGE_SCALE) * rch_mask[:, :, None]
    k_rch = KN.mixture_weights(
        torch.as_tensor(params["mean_fast"], dtype=dtype),
        torch.as_tensor(params["n_fast"], dtype=dtype),
        torch.as_tensor(params["mean_slow"], dtype=dtype),
        torch.as_tensor(params["n_slow"], dtype=dtype),
        torch.as_tensor(params["w_slow"], dtype=dtype),
        K=K,
    )
    c_rch = KN.causal_conv(S_rch, k_rch, method="fft") * rch_mask[:, :, None]

    other_mask = torch.as_tensor(has_truth[:, len(RECHARGE_CHANNELS):], dtype=dtype)
    S_other = torch.stack([
        torch.as_tensor(X["pump_gw"], dtype=dtype),
        torch.as_tensor(X["river"], dtype=dtype),
        torch.as_tensor(X["canal"], dtype=dtype),
    ], dim=1) * other_mask[:, :, None]
    k_other = KN.gamma_weights(
        torch.as_tensor(params["lag_other"], dtype=dtype),
        torch.as_tensor(params["n_other"], dtype=dtype),
        K=K,
    )
    c_other = KN.causal_conv(S_other, k_other, method="fft") * other_mask[:, :, None]

    c = torch.cat([c_rch, c_other], dim=1).numpy().astype(np.float64)
    return c if gain is None else c * gain[:, :, None]


def make_world_v2(base, seed, eps=0.1, u=0.3, pi=0.3, nu=0.25, timing="reconstructed", variant=None):
    """Generate one twin v2 world for a given world seed and dial cell (§7.1)."""
    if timing not in ("reconstructed", "independent"):
        raise ValueError(f"timing must be 'reconstructed' or 'independent', got {timing!r}")
    if variant not in (None, "G"):
        raise ValueError(f"variant must be None or 'G', got {variant!r}")

    codes, weeks, K, train = base["codes"], base["weeks"], base["K"], base["train"]
    N = len(codes)
    truth_edges, rec = truth_graph_v2(base, eps, u, seed, variant)

    if timing == "reconstructed":
        vol = base["vol"]
        vol_decl = base["vol_decl"]
    else:
        vol = TWIN.calendar_volumes(base["vol"], train)
        vol_decl = _declared_from_calendar(vol, base["imputed_fy"], base.get("record_start"))

    # Hidden year-to-year variation on imputed facility-years is always active in twin v2 (§7.1).
    vol_truth, n_imp_perturbed = hidden_variation_facility_years(
        vol, base["imputed_fy"], train, TWIN._gen(seed, "hidden")
    )

    # Route arms C, D, and T with the dataset's volumes (learner), and truth with vol_truth.
    cached_c = base.get("routed_base", {}).get("C")
    cached_d = base.get("routed_base", {}).get("D")
    if timing == "reconstructed" and cached_c is not None and cached_d is not None:
        routed_c, routed_d = cached_c, cached_d
    else:
        routed_c = _route_v5(base, base["ec"], volumes=vol, declared_volumes=vol_decl, cached=cached_c)
        routed_d = _route_v5(base, base["ed"], volumes=vol, declared_volumes=vol_decl, cached=cached_d)

    # Route arm T through hybrid_gnn.routed_v5_inputs(edges=truth_edges) once, then apply vol_truth
    # for the truth generator without re-reading disk.
    routed_t_raw = _route_v5(base, truth_edges)
    if timing == "reconstructed":
        routed_t = routed_t_raw
    else:
        routed_t = _override_pumping(
            routed_t_raw, truth_edges, codes, weeks, vol, vol_decl, base.get("record_start")
        )
    routed_truth = _override_pumping(
        routed_t_raw, truth_edges, codes, weeks, vol_truth, None, base.get("record_start")
    )

    routed = {"truth": routed_truth, "C": routed_c, "D": routed_d, "T": routed_t}
    edges = {"truth": truth_edges, "C": base["ec"], "D": base["ed"], "T": truth_edges}

    # Build padded truth stresses using hybrid_arrays (unsplit river/canal slots for the truth).
    data = H.hybrid_arrays(base["P"], routed_truth, kernel_weeks=K, river_c_wells=(), canal_c_wells=())
    if list(data["codes"]) != list(codes):
        raise ValueError("panel and draws in different well orders")
    group_of, groups = data["group_of"], data["groups"]
    params = draw_parameters_v2(group_of, len(groups), seed)

    has_truth = np.column_stack([
        routed_truth[f"has_{ch}"] for ch in RECHARGE_CHANNELS
    ] + [
        routed_truth["has_pumping"],
        routed_truth["has_river"],
        routed_truth["has_canal"],
    ]).astype(bool)

    unit = truth_contributions_v2(data["X"], has_truth, params, K)    # (N, 6, T)
    sd_real = np.maximum(data["sd"][:, 0], H.SD_FLOOR)
    sd_unit = unit[:, :, train].std(axis=-1)                          # (N, 6)

    n_rch_slots = len(RECHARGE_CHANNELS)
    share = np.zeros((N, len(TRUTH_CHANNELS)), dtype=np.float64)
    # Non-recharge variance shares: pumping pi, river 0.1, canal 0.1.
    for offset, val in ((0, pi), (1, SHARE_RIVER), (2, SHARE_CANAL)):
        r = n_rch_slots + offset
        share[:, r] = np.where(has_truth[:, r] & (sd_unit[:, r] > 0), val, 0.0)

    # Recharge variance share: remainder (>= MIN_RECHARGE_SHARE) shared equally across active channels,
    # scaled so the summed recharge contribution has training variance = total_rch_share * sd_real^2
    # while every active recharge channel carries identical marginal training variance.
    active_rch = has_truth[:, :n_rch_slots] & (sd_unit[:, :n_rch_slots] > 0)
    n_active_rch = active_rch.sum(axis=1)
    total_rch_share = np.where(
        n_active_rch > 0,
        np.maximum(1.0 - share[:, n_rch_slots:].sum(axis=1), MIN_RECHARGE_SHARE),
        0.0,
    )

    gain = np.zeros((N, len(TRUTH_CHANNELS)), dtype=np.float64)
    for i in range(N):
        if n_active_rch[i] > 0:
            act_idx = np.flatnonzero(active_rch[i])
            z_sum = sum(unit[i, c] / sd_unit[i, c] for c in act_idx)
            s_sum = float(z_sum[train].std())
            if s_sum > 0:
                scale = np.sqrt(total_rch_share[i]) * sd_real[i] / s_sum
                for c in act_idx:
                    gain[i, c] = scale / sd_unit[i, c]
                    share[i, c] = total_rch_share[i] / len(act_idx)

    for offset, name in enumerate(NON_RECHARGE_TRUTH):
        r = n_rch_slots + offset
        pos = sd_unit[:, r] > 0
        gain[:, r] = np.where(
            pos,
            TRUTH_SIGN[name] * np.sqrt(share[:, r]) * sd_real / np.where(pos, sd_unit[:, r], 1.0),
            0.0,
        )

    contrib_all = unit * gain[:, :, None]                              # (N, 6, T), metres
    contrib_rch_total = contrib_all[:, :n_rch_slots].sum(axis=1)       # (N, T)
    clean_signal = contrib_all.sum(axis=1)                             # (N, T)

    # AR(1) noise with variance nu * var(clean_signal) on training weeks, phi in (0.8, 0.97).
    g_noise = TWIN._gen(seed, "noise")
    phi = g_noise.uniform(*AR_RANGE, N)
    e = g_noise.normal(0.0, 1.0, clean_signal.shape)
    noise = np.zeros_like(clean_signal)
    noise[:, 0] = e[:, 0] / np.sqrt(1.0 - phi ** 2)
    for t in range(1, clean_signal.shape[1]):
        noise[:, t] = phi * noise[:, t - 1] + e[:, t]
    sig_sd = clean_signal[:, train].std(axis=1)
    noise_sd = noise[:, train].std(axis=1)
    noise *= np.where(noise_sd > 0, np.sqrt(nu) * sig_sd / np.where(noise_sd > 0, noise_sd, 1.0), 0.0)[:, None]

    level = data["mu"][:, :1] - clean_signal[:, train].mean(axis=1, keepdims=True)
    obs_pattern = np.isfinite(data["head"]) & (~base["placeholder_mask"])
    head = np.where(obs_pattern, level + clean_signal + noise, np.nan)

    core = data["core"][:, 0]
    pump_idx = TRUTH_CHANNELS.index("pumping")
    river_idx = TRUTH_CHANNELS.index("river")
    canal_idx = TRUTH_CHANNELS.index("canal")
    var_pump = contrib_all[:, pump_idx][:, train].var(axis=1)
    var_sig = clean_signal[:, train].var(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        pi_real = np.where((share[:, pump_idx] > 0) & (var_sig > 0), var_pump / var_sig, np.nan)

    rec = rec.copy()
    rec["core"] = core
    rec["true_pumping"] = share[:, pump_idx] > 0
    attributed = rec["v_attributed_true"] > 0
    realised = {
        "u_median_core": TWIN._nanmed(rec.loc[rec["core"] & attributed, "u_realised"]),
        "u_median_core_without_attributed": TWIN._nanmed(rec.loc[rec["core"] & ~attributed, "u_realised"]),
        "eps": float(rec["false_attributed"].sum() / max(rec["attributed"].sum(), 1)),
        "pi_explained_median_core": TWIN._nanmed(pi_real[core]),
        "core_with_true_pumping": int((core & (share[:, pump_idx] > 0)).sum()),
        "core_with_attributed_pumping": int((core & (rec["attributed"].to_numpy() > 0)).sum()),
        "core_with_recharge": int((core & (n_active_rch > 0)).sum()),
        "core_with_river": int((core & (share[:, river_idx] > 0)).sum()),
        "core_with_canal": int((core & (share[:, canal_idx] > 0)).sum()),
        "imputed_facility_years_perturbed": int(n_imp_perturbed),
    }

    contrib = {
        "recharge": contrib_rch_total,
        "pumping": contrib_all[:, pump_idx],
        "river": contrib_all[:, river_idx],
        "canal": contrib_all[:, canal_idx],
        **{ch: contrib_all[:, c] for c, ch in enumerate(RECHARGE_CHANNELS)},
    }
    params_out = params | {
        "gain": gain,
        "share": share,
        "total_rch_share": total_rch_share,
        "has_truth": has_truth,
        "phi": phi,
    }
    dials = {"eps": eps, "u": u, "pi": pi, "nu": nu, "timing": timing, "variant": variant}
    return {
        "seed": int(seed),
        "dials": dials,
        "codes": codes,
        "weeks": weeks,
        "split": data["split"],
        "core": core,
        "group_of": group_of,
        "groups": groups,
        "head": head,
        "clean": level + clean_signal,
        "contrib": contrib,
        "noise": noise,
        "level": level[:, 0],
        "params": params_out,
        "routed": routed,
        "edges": edges,
        "vol": vol,
        "vol_decl": vol_decl,
        "vol_truth": vol_truth,
        "draws": rec,
        "realised": realised,
        "river_rule": base["river_rule"],
    }


# ---------------------------------------------------------------------------
# Learner interface (strictly synthetic heads; no real head values enter)
# ---------------------------------------------------------------------------

def synthetic_panel(base, world):
    """Build a panel with synthetic heads and their own training mean/sd (matching ``build_panel``).

    Reads ONLY non-head metadata columns (``code_bss``, ``week``, ``split``, ``core``, ``group``)
    from ``base['P']`` so no real head value, mean, sd, z-score, or climatology can reach the
    learner. ``mu`` and ``sd`` use ``groupby('code_bss')['head'].agg(['mean', 'std'])`` over
    ``split == 'train'``, identical to ``src/models/features.py:build_panel``.
    """
    P = base["P"][["code_bss", "week", "split", "core", "group"]].copy()
    P["head"] = world["head"].reshape(-1)
    tr = P[P["split"] == "train"].groupby("code_bss")["head"].agg(["mean", "std"])
    P = P.merge(tr.rename(columns={"mean": "mu", "std": "sd"}), on="code_bss", how="left")
    return P


def learner_data(base, world, arm, *, routed=None):
    """Build Hybrid-GNN v2's input arrays for one arm on a synthetic world."""
    P = synthetic_panel(base, world)
    r = world["routed"][arm] if routed is None else routed
    return H.hybrid_arrays(
        P,
        r,
        kernel_weeks=base["K"],
        river_c_wells=base["river_c_wells"],
        canal_c_wells=base["canal_c_wells"],
    )


def arm_graph(base, world, arm):
    """Return ``(HeteroData, well_graph_idx)`` for arm C, D, or T."""
    if arm in base.get("graphs", {}):
        return base["graphs"][arm], base["well_graph_idx"][arm]
    if "graph_fn" in base:
        gd, idx = base["graph_fn"](arm, world["edges"][arm])
    else:
        gd, idx = build_heterodata(
            base["export_dir"],
            arm,
            tables={"edges": world["edges"][arm], "static_edges": base["ed"]},
            policy=base["policy"],
        )
    w_idx = np.array([idx["well"][c] for c in world["codes"]], dtype=np.int64)
    return gd, w_idx


def _default_arm_settings(kernel_weeks=None):
    defaults = H._parser_defaults()
    out = {k: defaults[k] for k in SETTING_KEYS}
    out["stage"] = "B"
    out["signs"] = "gate3"
    out["sign_ref"] = "gate3"
    if kernel_weeks is not None:
        out["kernel_weeks"] = int(kernel_weeks)
    return out


def _extract_setting_dict(obj, base_defaults):
    """Extract a validated setting dict from a tune_hgnn best.json or plain overrides dict."""
    if isinstance(obj, (str, Path)):
        obj = json.loads(Path(obj).read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError(f"Expected settings dict or path, got {type(obj).__name__}")
    if isinstance(obj.get("config"), dict) and "imputed_pumping" not in obj["config"]:
        # A tune_hgnn result from before the amendment of plan v3 §3.6 (2026-11-28): tuned with the
        # imputed pumping hidden from the gradients, whose fits diverged in about half of the trials.
        raise ValueError("these tuned settings predate the imputed-pumping amendment of 2026-11-28 "
                         "(no imputed_pumping in their config): re-tune with src.models.tune_hgnn")
    out = dict(base_defaults)
    # tune_hgnn best.json carries both 'config' and 'params'; read config first, then params,
    # then top-level keys so explicit overrides always win.
    sources = []
    if isinstance(obj.get("config"), dict):
        sources.append(obj["config"])
    if isinstance(obj.get("params"), dict):
        sources.append(obj["params"])
    sources.append(obj)
    for src in sources:
        if "r" in src and "lam_gain" not in src and ("lam_shape" in src or "lam_shape" in out):
            ls = float(src.get("lam_shape", out["lam_shape"]))
            out["lam_gain"] = float(src["r"]) * ls
        for k in SETTING_KEYS:
            if k in src:
                out[k] = src[k]
    # A tuned config keeps the CLI's unresolved values (sign_ref null): resolve them as the model's own
    # preparation does (hybrid_gnn._canonicalize_args), which is what the tuner's fits used. Found on
    # 2026-12-03: the first twin push with tuned settings failed in every world on sign_ref None.
    if "sign_ref" in SETTING_KEYS and not out.get("sign_ref"):
        out["sign_ref"] = "structure" if out.get("signs") == "structure" else "gate3"
    return out


def load_settings(settings_path=None, *, kernel_weeks=None):
    """Load per-arm Hybrid-GNN v2 settings and whether the run is a pilot.

    Without ``settings_path``, returns code defaults from ``hybrid_gnn.build_parser`` for arms
    C, D, and T with ``pilot=True``.

    With ``settings_path``:
    - a directory is scanned for ``hgnn_<arm>_tuning/best.json`` or ``<arm>.json``;
    - a JSON file maps arm names (``C``, ``D``, optionally ``T``) to either setting dicts or
      paths to per-arm ``best.json`` files.
    When arm ``T`` is not listed separately, it inherits arm ``D``'s settings (same tuning as D,
    differing only in the truth's edges).
    """
    defaults = _default_arm_settings(kernel_weeks=kernel_weeks)
    if settings_path is None:
        return {arm: dict(defaults) for arm in ARMS}, True

    path = Path(settings_path)
    if not path.exists():
        raise FileNotFoundError(f"Settings path not found: {path}")

    raw_by_arm = {}
    if path.is_dir():
        for arm in ARMS:
            candidates = (
                path / f"hgnn_{arm}_tuning" / "best.json",
                path / f"{arm}.json",
            )
            for cand in candidates:
                if cand.is_file():
                    raw_by_arm[arm] = json.loads(cand.read_text(encoding="utf-8"))
                    break
    else:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"Settings file {path} must contain a JSON object")
        for arm in ARMS:
            if arm in payload:
                val = payload[arm]
                if isinstance(val, str):
                    p = Path(val)
                    if not p.is_absolute():
                        p = (path.parent / p).resolve()
                    val = p
                raw_by_arm[arm] = val

    missing = [a for a in ("C", "D") if a not in raw_by_arm]
    if missing:
        raise ValueError(f"Settings at {path} missing required arm(s): {missing}")

    resolved = {arm: _extract_setting_dict(raw_by_arm[arm], defaults) for arm in ("C", "D")}
    resolved["T"] = (
        _extract_setting_dict(raw_by_arm["T"], defaults)
        if "T" in raw_by_arm
        else dict(resolved["D"])
    )
    if kernel_weeks is not None:
        for arm in ARMS:
            resolved[arm]["kernel_weeks"] = int(kernel_weeks)
    else:
        ks = {int(resolved[arm]["kernel_weeks"]) for arm in ARMS}
        if len(ks) > 1:
            raise ValueError(f"All arms must share one kernel_weeks, got { {a: resolved[a]['kernel_weeks'] for a in ARMS} }")
    return resolved, False


def _grouped_contributions(c_arr):
    """Aggregate Hybrid-GNN v2 contributions ``(..., R, T)`` into the 4 truth driver groups."""
    idx = {ch: k for k, ch in enumerate(H.CHANNELS)}
    return {
        "recharge": sum(c_arr[..., idx[ch], :] for ch in RECHARGE_CHANNELS),
        "pumping": c_arr[..., idx["pumping"], :] + c_arr[..., idx["pumping_unattributed"], :],
        "river": c_arr[..., idx["river_c"], :] + c_arr[..., idx["river"], :],
        "canal": c_arr[..., idx["canal_c"], :] + c_arr[..., idx["canal"], :],
    }


def fit_arm(base, world, arm, settings, seeds=SEEDS, verbose=False):
    """Fit Hybrid-GNN v2 (regime R1, stage B, main signs) on one arm of a synthetic world."""
    data = learner_data(base, world, arm)
    graph_data, well_graph_idx = arm_graph(base, world, arm)
    X_t = {k: torch.from_numpy(np.asarray(v, dtype=np.float32)) for k, v in data["X"].items()}
    sd_safe = np.maximum(data["sd"], H.SD_FLOOR)

    nets, preds, contribs, gains, vals, epochs_list, states = [], [], [], [], [], [], []
    t0 = time.time()
    for s in seeds:
        state = {}
        net, val_nse, n_ep, _ = H.train_seed(
            seed=int(s),
            data=data,
            graph_data=graph_data,
            well_graph_idx=well_graph_idx,
            epochs=int(settings["epochs"]),
            epochs_b=int(settings["epochs_b"]),
            lr=float(settings["lr"]),
            weight_decay=float(settings["weight_decay"]),
            lam_shape=float(settings["lam_shape"]),
            lam_gain=float(settings["lam_gain"]),
            lam_delta=float(settings["lam_delta"]),
            lam_res=settings["lam_res"],
            stage=settings["stage"],
            signs=settings["signs"],
            sign_ref=settings["sign_ref"],
            soft=settings["soft"],
            soft_stresses=settings["soft_stresses"],
            residual=settings["residual"],
            kernel_weeks=int(settings["kernel_weeks"]),
            hidden=int(settings["hidden"]),
            heads=int(settings["heads"]),
            dropout=float(settings["dropout"]),
            n_layers=int(settings["n_layers"]),
            bucket_smooth=float(settings["bucket_smooth"]),
            imputed_pumping=settings["imputed_pumping"],
            device="cpu",
            state_out=state,
            verbose=verbose,
        )
        pz, _, _ = H.seed_outputs(net, data, graph_data)
        with torch.no_grad():
            c_raw = net.contributions(X_t, graph_data).cpu().numpy().astype(np.float64)
            g = net.parameters_physical(graph_data).gain.cpu().numpy().astype(np.float64)
        pred_m = data["mu"] + pz.astype(np.float64) * sd_safe
        nets.append(net)
        preds.append(pred_m)
        contribs.append(c_raw)
        gains.append(g)
        vals.append(float(val_nse))
        epochs_list.append(int(n_ep))
        states.append(state)

    return {
        "arm": arm,
        "nets": nets,
        "graph_data": graph_data,
        "names": H.CHANNELS,
        "pred": np.mean(preds, axis=0),
        "contrib_starts": np.stack(contribs, axis=0),      # (n_seeds, N, R, T), metres
        "gains": np.stack(gains, axis=0),                  # (n_seeds, N, R)
        "expected": nets[0].expected.cpu().numpy().astype(np.float64),
        "channel_mask": data["channel_mask"].copy(),
        "mu": data["mu"].copy(),
        "val": float(np.mean(vals)),
        "epochs": epochs_list,
        "seconds": round(time.time() - t0, 2),
        "states": states,
    }


def predict_arm(base, world, fitted, routed):
    """Mean predicted head (metres) of a fitted arm under counterfactual routed inputs.

    Uses ``net.forward(X)`` so the stored ``centres`` buffer stays fixed (plan v3 §3.1).
    """
    data = learner_data(base, world, fitted["arm"], routed=routed)
    X_t = {k: torch.from_numpy(np.asarray(v, dtype=np.float32)) for k, v in data["X"].items()}
    gd = fitted["graph_data"]
    with torch.no_grad():
        anom = np.mean([net(X_t, gd).cpu().numpy().astype(np.float64) for net in fitted["nets"]], axis=0)
    return fitted["mu"] + anom


def per_well_cut_v2(world, arm, cut=CUT):
    """Per-well −20 % drought cut on each well's own true pumping facilities (v1's score 5).

    Each well's pumping stress moves ONLY through (facility, well) pairs that the arm shares
    with the truth, during drought weeks only. Non-drought weeks (including training weeks and
    pre-record NaNs) are unchanged.
    """
    tr = world["edges"]["truth"]
    tp = tr[tr["relation"] == "pumping"]
    true_pairs = set(zip(tp["src"], tp["dst"]))
    e = world["edges"][arm]
    pe = e[e["relation"].isin(("pumping", "pumping_unattributed"))]
    shared = pe[[(s, d) in true_pairs for s, d in zip(pe["src"], pe["dst"])]]
    routed = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in world["routed"][arm].items()}
    fac = sorted(shared["src"].unique())
    if fac:
        dr = TWIN.drought(world["weeks"]).astype(float)
        vol_fac = world["vol"].reindex(index=world["weeks"], columns=fac).fillna(0.0).to_numpy(dtype=float).T
        dvol = -cut * vol_fac * dr[None, :]
        for name, rel in (("pump_gw", "pumping"), ("pump_un", "pumping_unattributed")):
            W = RT._matrix(shared, rel, world["codes"], fac)
            routed[name] = routed[name] + W @ dvol
    return routed


# ---------------------------------------------------------------------------
# Scoring (§7.1 point 5)
# ---------------------------------------------------------------------------

def score_v2(base, world, fits):
    """Compute twin v2 summary and per-well scores for one world (plan v3 §7.1 point 5)."""
    weeks, train = world["weeks"], base["train"]
    dr, core = TWIN.drought(weeks), world["core"]
    obs = world["head"][:, dr]
    ok = core & (np.isfinite(obs).sum(axis=1) >= MIN_WEEKS)
    sd_clean = world["clean"][:, train].std(axis=1)
    safe_sd = np.where(sd_clean > 0, sd_clean, np.nan)

    true_c = {g: TWIN._centred(world["contrib"][g], train)[:, dr] for g in TRUTH_GROUPS}
    pump_idx = TRUTH_CHANNELS.index("pumping")
    has_true_pump = world["params"]["share"][:, pump_idx] > 0
    ok_pump = ok & has_true_pump & (sd_clean > 0)

    out = {
        "wells": int(ok.sum()),
        "true_pumping_wells": int(ok_pump.sum()),
    }
    per_well = {
        "code_bss": [c for c, k in zip(world["codes"], ok) if k],
        "has_true_pumping": [bool(p) for p, k in zip(has_true_pump, ok) if k],
    }

    rmse = {}
    for arm, f in fits.items():
        err = f["pred"][:, dr] - obs
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            rmse[arm] = np.sqrt(np.nanmean(err ** 2, axis=1))
            nse = 1.0 - np.nanmean(err ** 2, axis=1) / np.nanvar(obs, axis=1)
        out[f"nse_drought_{arm}"] = TWIN._nanmed(nse[ok])
        per_well[f"nse_drought_{arm}"] = nse[ok]
        out[f"val_{arm}"] = f["val"]
        out[f"epochs_{arm}"] = f["epochs"]
        out[f"seconds_{arm}"] = f["seconds"]

        # Primary score: pumping-contribution error (mean of seeds, centred on training weeks,
        # RMSE over drought weeks / sd of clean training head, median over core wells with true pumping).
        mean_grouped = _grouped_contributions(f["contrib_starts"].mean(axis=0))
        for grp in TRUTH_GROUPS:
            e_grp = np.sqrt(
                np.mean((TWIN._centred(mean_grouped[grp], train)[:, dr] - true_c[grp]) ** 2, axis=1)
            ) / safe_sd
            out[f"recovery_{grp}_{arm}"] = TWIN._nanmed(e_grp[ok])
            per_well[f"recovery_{grp}_{arm}"] = e_grp[ok]

        pump_err_well = np.sqrt(
            np.mean((TWIN._centred(mean_grouped["pumping"], train)[:, dr] - true_c["pumping"]) ** 2, axis=1)
        ) / safe_sd
        out[f"pumping_error_{arm}"] = TWIN._nanmed(pump_err_well[ok_pump])
        per_well[f"pumping_error_{arm}"] = np.where(has_true_pump[ok], pump_err_well[ok], np.nan)

        # Seed spread (§7.1 point 5): per well, sd over seeds of that seed's pumping-contribution error,
        # then median over core wells with true pumping.
        per_seed_errs = []
        per_seed_contribs = []
        for c_s in f["contrib_starts"]:
            fp_s = TWIN._centred(_grouped_contributions(c_s)["pumping"], train)[:, dr]
            per_seed_contribs.append(fp_s)
            per_seed_errs.append(np.sqrt(np.mean((fp_s - true_c["pumping"]) ** 2, axis=1)) / safe_sd)
        if len(per_seed_errs) > 1:
            spread = np.std(np.stack(per_seed_errs, axis=0), axis=0, ddof=1)
            out[f"seed_spread_{arm}"] = TWIN._nanmed(spread[ok_pump])
            per_well[f"seed_spread_{arm}"] = np.where(has_true_pump[ok], spread[ok], np.nan)
            pairs = [
                np.sqrt(np.mean((p - q) ** 2, axis=1)) / safe_sd
                for i_s, p in enumerate(per_seed_contribs)
                for q in per_seed_contribs[i_s + 1:]
            ]
            dis = np.mean(pairs, axis=0)
            out[f"seed_disagreement_pumping_{arm}"] = TWIN._nanmed(dis[ok_pump])
        else:
            out[f"seed_spread_{arm}"] = None
            per_well[f"seed_spread_{arm}"] = np.full(int(ok.sum()), np.nan)
            out[f"seed_disagreement_pumping_{arm}"] = None

        # Sign-violation rate (0 by construction under hard signs; non-zero flags a bug).
        expected = f["expected"]                       # (R,)
        signed_active = f["channel_mask"] & (expected[None, :] != 0.0)
        wrong = (expected[None, None, :] * f["gains"] < 0.0).mean(axis=0)   # (N, R)
        sel = signed_active[ok]
        out[f"violation_rate_{arm}"] = float(wrong[ok][sel].mean()) if sel.any() else 0.0

    # Drought log RMSE ratios D/C, T/C, D/T.
    for arm in fits:
        if arm != "C" and "C" in fits:
            with np.errstate(divide="ignore", invalid="ignore"):
                lr = np.log(rmse[arm] / rmse["C"])
            out[f"log_rmse_{arm}_over_C"] = TWIN._nanmed(lr[ok])
            per_well[f"log_rmse_{arm}_over_C"] = lr[ok]
    if "D" in fits and "T" in fits:
        with np.errstate(divide="ignore", invalid="ignore"):
            lr_dt = np.log(rmse["D"] / rmse["T"])
        out["log_rmse_D_over_T"] = TWIN._nanmed(lr_dt[ok])
        per_well["log_rmse_D_over_T"] = lr_dt[ok]

    # Convenience indicator for the Gate R3 criterion: D's primary pumping error < C's.
    if "D" in fits and "C" in fits:
        ed_v, ec_v = out.get("pumping_error_D"), out.get("pumping_error_C")
        if ed_v is not None and ec_v is not None and np.isfinite(ed_v) and np.isfinite(ec_v):
            out["pumping_error_D_lt_C"] = None if ed_v == ec_v else float(ed_v < ec_v)
        else:
            out["pumping_error_D_lt_C"] = None

    # Intervention score (−20 % on true pumping facilities in the drought, per-well cut).
    tr = world["edges"]["truth"]
    true_fac = sorted(set(tr.loc[tr["relation"] == "pumping", "src"]))
    cut_truth = world["vol_truth"].copy()
    cut_cols = [c for c in true_fac if c in cut_truth.columns]
    if cut_cols:
        cut_truth.loc[dr, cut_cols] *= 1.0 - CUT
    rt_cut = _override_pumping(
        world["routed"]["truth"], tr, world["codes"], weeks, cut_truth, None, base.get("record_start")
    )
    data_cut = H.hybrid_arrays(base["P"], rt_cut, kernel_weeks=base["K"], river_c_wells=(), canal_c_wells=())
    p = world["params"]
    new_contrib = truth_contributions_v2(data_cut["X"], p["has_truth"], p, base["K"], gain=p["gain"])
    d_true = (new_contrib[:, pump_idx] - world["contrib"]["pumping"])[:, dr].mean(axis=1)
    has_int = ok & (np.abs(d_true) > 1e-6)
    out["intervention_wells"] = int(has_int.sum())
    per_well["intervention_d_true"] = d_true[ok]

    for arm, f in fits.items():
        pred_cut = predict_arm(base, world, f, routed=per_well_cut_v2(world, arm))
        d_fit = (pred_cut - f["pred"])[:, dr].mean(axis=1)
        per_well[f"intervention_d_fit_{arm}"] = d_fit[ok]
        with np.errstate(divide="ignore", invalid="ignore"):
            rel_err = np.where(np.abs(d_true) > 1e-6, np.abs(d_fit - d_true) / np.abs(d_true), np.nan)
        per_well[f"intervention_well_rel_error_{arm}"] = rel_err[ok]
        if has_int.any():
            out[f"intervention_well_rel_error_{arm}"] = TWIN._nanmed(rel_err[has_int])
            out[f"intervention_well_sign_{arm}"] = float(
                np.mean(np.sign(d_fit[has_int]) == np.sign(d_true[has_int]))
            )
        else:
            out[f"intervention_well_rel_error_{arm}"] = None
            out[f"intervention_well_sign_{arm}"] = None

    return out, {k: TWIN._jsonable(v) for k, v in per_well.items()}


# ---------------------------------------------------------------------------
# Identity checks & resumable runner
# ---------------------------------------------------------------------------

def identity(config):
    """Canonical comparable subset of a twin v2 cell config."""
    return {k: json.loads(json.dumps(config.get(k), default=float)) for k in IDENTITY}


def identity_diff(config_a, config_b):
    """Identity keys on which two twin v2 world configs disagree."""
    a, b = identity(config_a), identity(config_b)
    return [k for k in IDENTITY if a[k] != b[k]]


def check_identity(path, config):
    """Stop if an existing world file in the cell was produced with different settings."""
    old = json.loads(Path(path).read_text(encoding="utf-8")).get("config", {})
    diff = identity_diff(old, config)
    if diff:
        a, b = identity(old), identity(config)
        raise SystemExit(
            f"{path} was made with other settings ({', '.join(diff)}: saved "
            f"{ {k: a[k] for k in diff} }, now { {k: b[k] for k in diff} }); use another --run"
        )


def run_cell(
    base,
    dials,
    worlds,
    run,
    *,
    arm_settings=None,
    pilot=True,
    seeds=SEEDS,
    arms=ARMS,
    results_dir=None,
    save_nets=True,
    verbose=False,
):
    """Run (or resume) a list of worlds in one cell, skipping completed worlds after identity check."""
    if arm_settings is None:
        arm_settings, pilot = load_settings(None, kernel_weeks=base["K"])
    root = RESULTS if results_dir is None else Path(results_dir)
    out = root / run / TWIN.cell_tag(dials)
    out.mkdir(parents=True, exist_ok=True)

    config = {
        "twin_version": TWIN_VERSION,
        "dataset": DATASET,
        "dials": dials,
        "arms": list(arms),
        "seeds": [int(s) for s in seeds],
        "arm_settings": {arm: arm_settings[arm] for arm in arms},
        "pilot": bool(pilot),
        "export_release": base["export"],
        "policy": base["policy"],
        "kernel_weeks": int(base["K"]),
        "river_rule": base["river_rule"],
        "inputs_sha256": base["inputs_sha256"],
        "design": "docs/analysis_plan_v3.md §7.1",
    }

    existing = sorted(out.glob("world_*.json"))
    for f in existing:
        check_identity(f, config)
    done = [int(f.stem.split("_")[1]) for f in existing]

    for w in worlds:
        path = out / f"world_{w}.json"
        if path.exists():
            check_identity(path, config)
            continue
        world = make_world_v2(base, w, **dials)
        fitted = {
            arm: fit_arm(base, world, arm, arm_settings[arm], seeds=seeds, verbose=verbose)
            for arm in arms
        }
        scores, per_well = score_v2(base, world, fitted)
        rec = {
            "twin_version": TWIN_VERSION,
            "scores_version": SCORES_VERSION,
            "world": int(w),
            "pilot": bool(pilot),
            "dials": dials,
            "realised": world["realised"],
            "scores": scores,
            "per_well": per_well,
            "config": config,
            "src_sha256": code_version()["src_sha256"],
        }
        if save_nets:
            nets = out / f"world_{w}_nets.pt"
            tmp_nets = out / f"world_{w}_nets.pt.tmp"
            torch.save(
                {"world": int(w), "seeds": list(seeds), "states": {a: f["states"] for a, f in fitted.items()}},
                tmp_nets,
            )
            tmp_nets.replace(nets)
        # Write world JSON last: it marks the world completed for resume.
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, indent=1, default=float), encoding="utf-8")
        tmp.replace(path)
        done.append(int(w))
        write_manifest(out, config, sorted(set(done)))

        tag = " [PILOT]" if pilot else ""
        num = lambda x, fmt=".3f": "—" if x is None else format(x, fmt)  # noqa: E731
        err_str = " ".join(f"{a} {num(scores.get(f'pumping_error_{a}'))}" for a in arms)
        print(
            f"  {TWIN.cell_tag(dials)} world {w}{tag}: pumping err {err_str}; "
            f"log RMSE D/C {num(scores.get('log_rmse_D_over_C'), '+.3f')}, "
            f"T/C {num(scores.get('log_rmse_T_over_C'), '+.3f')}",
            flush=True,
        )


def cells(args):
    """Return the list of dial dicts requested by the CLI arguments.

    ``--slice NAME`` runs one descriptive slice, so a runner can give each (slice, world) its own process
    instead of fitting a world's four slices one after the other.
    """
    if getattr(args, "slice", None) is not None:
        return [dict(BASE, **SLICES[SLICE_NAMES.index(args.slice)])]
    if args.slices:
        return [dict(BASE, **s) for s in SLICES]
    return [{
        "eps": args.eps,
        "u": args.u,
        "pi": args.pi,
        "nu": args.nu,
        "timing": args.timing,
        "variant": args.variant,
    }]


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", required=True, help="results sub-folder name (e.g. twin_v2)")
    ap.add_argument("--worlds", nargs="+", default=["0"], help="world seeds or ranges (e.g. 0-29)")
    ap.add_argument("--slices", action="store_true",
                    help="run the four descriptive slices (pi 0.1, pi 0.5, independent, G)")
    ap.add_argument("--slice", choices=SLICE_NAMES, default=None,
                    help="run one descriptive slice only (same cells and folders as --slices)")
    ap.add_argument("--eps", type=float, default=BASE["eps"])
    ap.add_argument("--u", type=float, default=BASE["u"])
    ap.add_argument("--pi", type=float, default=BASE["pi"])
    ap.add_argument("--nu", type=float, default=BASE["nu"])
    ap.add_argument("--timing", choices=["reconstructed", "independent"], default=BASE["timing"])
    ap.add_argument("--variant", choices=["G"], default=None)
    ap.add_argument("--arms", nargs="+", choices=ARMS, default=list(ARMS))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--policy", default="main")
    ap.add_argument("--settings", default=None,
                    help="path to tuned arm settings JSON or tuning directory (omit for pilot defaults)")
    ap.add_argument("--no-save-nets", action="store_true", help="skip writing world_<k>_nets.pt")
    ap.add_argument("--pool", type=int, default=1,
                    help="run the (cell, world) jobs in this many forked processes that share the loaded inputs "
                         "(one world per process, then a fresh fork); 1 = one after the other in this process")
    ap.add_argument("--add-slices", metavar="RUN", default=None,
                    help="after the requested cell's worlds, also run the four slices' --slice-worlds under RUN "
                         "(one pool: the base cell's worlds first)")
    ap.add_argument("--slice-worlds", nargs="+", default=[f"0-{SLICE_WORLDS - 1}"],
                    help="world seeds or ranges of --add-slices (default 0-9)")
    return ap


# The forked pool's state: set in the parent before the forks, inherited (copy-on-write) by every child.
_POOL = {}


def _pool_child(job):
    """One (run, cell, world) in a forked child that shares the parent's loaded inputs."""
    run, dials, w = job
    p = _POOL
    run_cell(p["base"], dials, [w], run, arm_settings=p["arm_settings"], pilot=p["pilot"], seeds=p["seeds"],
             arms=p["arms"], save_nets=p["save_nets"])


def job_list(args):
    """Every (run, cell dials, world) the CLI asks for: the requested cells' worlds (worlds outside, cells inside),
    then, with --add-slices, the four slices' worlds under that run (worlds outside, slices inside)."""
    jobs = [(args.run, d, w) for w in TWIN.parse_worlds(args.worlds) for d in cells(args)]
    if args.add_slices is not None:
        jobs += [(args.add_slices, dict(BASE, **sl), w)
                 for w in TWIN.parse_worlds(args.slice_worlds) for sl in SLICES]
    return jobs


def run_pool(jobs, base, arm_settings, pilot, *, seeds, arms, save_nets, processes, target=None):
    """Run ``jobs`` as forked children, at most ``processes`` at once, one job per child, in order.

    The children share the parent's loaded inputs (copy-on-write): 24 separate processes that each loaded them
    needed ~2 GB apiece before any fit and ran a 47 GB runtime out of memory (2026-12-03). One fork per job returns
    each world's memory to the system when it ends. A child that fails (an exception, or killed by the system) is
    reported by its exit code and the others go on; returns the failed jobs. ``target`` replaces the job function
    (tests only).
    """
    from multiprocessing.connection import wait

    _POOL.update(base=base, arm_settings=arm_settings, pilot=pilot, seeds=tuple(seeds), arms=tuple(arms),
                 save_nets=save_nets)
    ctx = mp.get_context("fork")
    queue, running, failed, finished = list(jobs), {}, [], 0
    while queue or running:
        while queue and len(running) < processes:
            job = queue.pop(0)
            proc = ctx.Process(target=target or _pool_child, args=(job,))
            proc.start()
            running[proc.sentinel] = (proc, job)
        for sentinel in wait(list(running)):
            proc, job = running.pop(sentinel)
            proc.join()
            finished += 1
            run, dials, w = job
            status = "done" if proc.exitcode == 0 else f"FAILED (exit code {proc.exitcode})"
            if proc.exitcode != 0:
                failed.append(job)
            print(f"  pool: {run}/{TWIN.cell_tag(dials)} world {w} {status} ({finished} of {len(jobs)})",
                  flush=True)
    return failed


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.slice is not None and args.slices:
        ap.error("--slice and --slices exclude each other")
    if args.pool < 1:
        ap.error("--pool must be >= 1")
    H._require_train_guard()
    torch.set_num_threads(int(os.environ.get("PFE_THREADS", 4)))
    arm_settings, pilot = load_settings(args.settings)
    kernel_weeks = int(arm_settings[args.arms[0]]["kernel_weeks"])
    base = load_base(policy=args.policy, kernel_weeks=kernel_weeks)
    jobs = job_list(args)
    if args.pool > 1:
        failed = run_pool(jobs, base, arm_settings, pilot, seeds=args.seeds, arms=args.arms,
                          save_nets=not args.no_save_nets, processes=args.pool)
        if failed:
            raise SystemExit(f"{len(failed)} of {len(jobs)} twin jobs failed: "
                             + ", ".join(f"{r}/{TWIN.cell_tag(d)} world {w}" for r, d, w in failed))
        return
    # Worlds outside, cells inside: an interrupted session leaves every slice with matching seeds.
    for run, d, w in jobs:
        run_cell(
            base,
            d,
            [w],
            run,
            arm_settings=arm_settings,
            pilot=pilot,
            seeds=tuple(args.seeds),
            arms=tuple(args.arms),
            save_nets=not args.no_save_nets,
        )


if __name__ == "__main__":
    main()
