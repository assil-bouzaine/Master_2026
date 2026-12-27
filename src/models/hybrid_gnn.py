"""Hybrid-GNN v2 groundwater response model (analysis plan v3 §3).

    PFE_DATASET=v5 PFE_ALLOW_TRAIN=1 python -m src.models.hybrid_gnn \\
        --arm D --stage B --run hgnn_D_stageB

Why this module exists
----------------------
Hybrid-GNN v2 assembles the v5 upgrades planned in ``docs/analysis_plan_v3.md`` §3 into one
PyTorch module, keeping the exact additive decomposition and sign guarantees of
``src/models/response.py``:

    y_hat_i(t) = sum_r [ c_ir(t) - m_ir ] + rho_i(t),     c_ir = G_ir * (k_ir (*) s_ir)

1. **Per-well routed stresses (§2, §3):** from a v5 knowledge-graph export:
   - three recharge channels: ``recharge_local`` (export relation ``recharge``),
     ``recharge_regional`` (``recharge_unitwide``), and ``recharge_leakage``
     (``recharge_leakage``), each giving weighted weekly rain and ETP (mm/week);
   - ``pumping`` and ``pumping_unattributed`` (weighted sums of facility volumes);
   - ``river`` split into ``river_c`` (constrained in arm D's export, sign >= 0) and
     ``river`` (free), merged back into ``river`` in saved outputs;
   - ``canal`` using the series of the river basin the export's canal node names
     (``canal:<basin>``: the basin of the well's nearest main river, ``src.kg.export``) from
     ``canal_basins_weekly.parquet``, or the plain-wide series for the baseline edges of arms A
     and B; split into ``canal_c`` (constrained in arm D's export, sign >= 0) and ``canal`` (free).
   A well without an edge for a channel gets zero stress and zero contribution there.
2. **Nonlinear monotone recharge (§3.3):** each recharge channel passes its weighted rain
   and ETP (mm/week) through ``src.models.bucket.bucket`` with per-(well, channel)
   parameters ``(S_max, kappa, beta)`` via ``bucket.raw_to_params``. The resulting recharge
   ``R >= 0`` (scaled from mm to cm/week so gains match ``response.py``) is the stress of
   that channel. Inactive recharge channels are masked to zero so initial soil storage never
   leaks into a well that has no edge for that channel.
3. **Two-component kernels (§3.4):** every channel convolves its stress with
   ``src.models.kernels.mixture_weights`` (fast + slow Gamma kernels, **slow shape
   ``n_slow >= 1``** to limit 416-week tail truncation) via ``kernels.causal_conv(..., "fft")``
   with ``K = 416`` weeks.
4. **Hard signs and sd-unit gains (§3.2):** ``G_ir = sigma_r * softplus(g_ir) * sd_i`` for
   signed channels (recharge +, pumping -, ``river_c`` +, ``canal_c`` +) and ``g_ir * sd_i``
   for free channels (``river``, ``canal``, or all channels under ``--signs none``). Supports
   RQ2's ``--signs none`` and ``--soft L`` using the same variance-share penalty as
   ``response.py``.
5. **Centring held fixed (§3.1):** ``m_ir`` is the mean of ``c_ir`` over well ``i``'s
   observed training weeks under the **observed** forcing, stored as a persistent buffer
   ``centres`` (never a free intercept). Two distinct paths are maintained:
   - **Training path** (``training_forward`` / ``centres_from_current``): recomputes ``m_ir``
     at every epoch from the observed-forcing contributions with autograd gradients flowing
     through the model parameters, and updates the ``centres`` buffer with detached values.
   - **Inference / counterfactual path** (``forward(X)`` / ``estimate_centres``): uses the
     fixed stored ``centres`` buffer without recomputing it from ``X``. Counterfactual
     perturbations therefore never shift ``m_ir`` and preserve exact monotonicity at every
     week. A held-out leave-wells-out well gets its ``m_ir`` from its own observed training
     weeks (no head value enters beyond the training mask that defines ``mu_i``).
6. **Arms A and B** (plan v3 §5, RQ1 "facts"): the baseline inputs (``routing.baseline_edges``: each
   well's own weather cell, the facilities within 3 km, the plain's canal) and a HeteroData holding
   only the wells (``hetero_graph.build_well_graph``), with fact set A or B: the encoder has no edge
   to pass messages along, so each well's parameters come from its own facts only.
   **Graph parameter encoder and two stages (§3.5):** raw parameters
   ``theta_i = theta_group(i) + HeteroEncoder(data)_i + delta_i``. ``HeteroEncoder`` reads
   only the static ``HeteroData`` (never a stress). ``stage="A"`` omits ``delta`` (not a
   parameter). ``stage="B"`` refines stage A: ``train_seed`` first runs the stage-A epochs with
   ``delta`` held at 0, then ``--epochs-b`` epochs in which only ``delta`` trains, with ridge
   penalty ``lam_delta`` (fixed 2026-11-26, ``docs/v5_bugs_to_fix.md`` item 4). ``delta_i`` stays
   0 on held-out wells, whose predictions are therefore exactly stage A's. Split regularisation penalises the
   spread ``enc + delta`` around the group mean with ``lam_shape`` on kernel and bucket raw
   parameters and ``lam_gain`` (< ``lam_shape``) on gain raw parameters.
7. **Pumping reliability (§3.6):** pumping before ``RELIABLE_PUMPING_FROM`` (``"2012-01-01"``,
   the first BNPE year) is imputed, and so are the facility-years the dataset flags ``imputed``
   after it (BNPE's 2018 reporting break back-fills ≈ 15 % of the 2012-2017 groundwater volume;
   Assil's decision of 2026-11-26). Each pumping stress is routed twice, total and declared part
   (``pump_gw_decl``, ``pump_un_decl``). In training the imputed part's response uses detached
   gains and kernels, and a well's pumping anomaly stays fixed in the loss until its first declared
   week, so imputed pumping trains no pumping parameter by any path: not on its own weeks, not
   through the training-mean centres, and not through the eight-year kernel's memory at later weeks
   (fixed 2026-11-26, ``docs/v5_bugs_to_fix.md`` item 1: the first version detached only the
   pre-2012 weeks). Values are unchanged, and weather and the other drivers still learn from
   2005–2011.
   Weeks before the pumping record (2003 in v5, whose weather starts in 1990) are unknown, not
   zero: ``routed_v5_inputs`` leaves them NaN and ``hybrid_arrays`` fills them with the well's
   training mean, as it does for the canal series and the kernel's warm-up.
8. **Optional bounded residual (§3.8):** ``residual="bounded"`` adds
   ``rho_i(t) = 0.2 * sd_i * tanh(MLP(day-of-year features, static facts))``, never seeing a
   stress; off by default.
9. **R4 ablation-ladder and sensitivity options (plan v3 §4–5):** all off / main-model by
   default, leaving parameters, losses, predictions, saved outputs and run fingerprints
   bit-for-bit identical when untouched:
   - ``--encoder {gnn,none}`` (default ``gnn``): ``none`` drops ``HeteroEncoder`` and trains
     ``theta_i = theta_group(i) + delta_i`` with ``delta`` from epoch 0 for ``epochs + epochs_b``
     epochs (v4's pooled idea; held-out wells keep ``delta = 0``).
   - ``--recharge-channels {three,local}`` (default ``three``): ``local`` masks off regional
     and leakage channels for every well (zero stress, zero contribution, no parameters trained).
   - ``--canal-series {basin,plain}`` (default ``basin``): ``plain`` feeds every canal edge the
     plain-wide summed canal series (``CANAL_PLAIN``).
   - ``--recharge-model {bucket,linear}`` (default ``bucket``): ``linear`` replaces the soil
     bucket with ``rain - f * ETP`` (``f = F_MAX * sigmoid(raw)``, one ``f`` per well and
     recharge channel, scaled by ``1 / RECHARGE_SCALE`` like ``response.py``).
   - ``--kernels {mixture,single}`` (default ``mixture``): ``single`` uses one Gamma kernel per
     channel with ``response.py``'s bounds (``a in (0.5, 52)`` log-sigmoid, ``n in (0.5, 3)``),
     over ``kernel_weeks`` via causal FFT convolution.
   - ``--imputed-pumping {flat,hidden,asis}`` (default ``flat``): ``asis`` trains imputed
     facility-years with their dataset values and ordinary gradients (no reliability rule).
   - ``--irrigated-share`` (default off): appends the CQ15 training-window irrigated share
     (``irrigation_s2_wells.parquet``) to set B well facts (never arm A).
   - ``--canal-sign {export,free}`` (default ``export``): ``free`` places every canal edge in
     the unconstrained ``canal`` slot (Gate 3's rule).
10. **Training guard:** the CLI refuses to train unless ``PFE_ALLOW_TRAIN=1`` is set, so
   training runs only on Colab and never accidentally on the laptop. ``PFE_NO_SCORE=1`` stops it
   after the seeds are saved, before any score (smoke and timing runs: nothing of v5 is scored
   before the ``analysis-plan-v3`` tag).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import time
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F

from src.config import DATASET, DATASET_DIR, PROCESSED, R3_STARTS
from src.dataset import canal_basins as CB
from src.dataset.pumping import canal_series
from src.models import bucket as BK
from src.models import kernels as KN
from src.models import response as R
from src.models import routing as RT
from src.models.evaluate import RESULTS, evaluate_run
from src.models.features import build_panel, river_series
from src.models.hetero_graph import HeteroEncoder, build_heterodata, build_well_graph
from src.models.lstm import (
    cached_seed,
    median_nse,
    regime_masks,
    run_fingerprint as _lstm_run_fingerprint,
    save_seed,
    save_seed_model,
    seed_mean_predictions,
    write_config as _lstm_write_config,
)
from src.models.manifest import load_checkpoint, write_manifest, write_schema

_plain_canal_series = canal_series

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

RECHARGE_CHANNELS = ("recharge_local", "recharge_regional", "recharge_leakage")
RECHARGE_RELATIONS = {
    "recharge_local": "recharge",
    "recharge_regional": "recharge_unitwide",
    "recharge_leakage": "recharge_leakage",
}
PUMPING_CHANNELS = ("pumping", "pumping_unattributed")
NON_RECHARGE_CHANNELS = ("pumping", "pumping_unattributed", "river_c", "river", "canal_c", "canal")
CHANNELS = RECHARGE_CHANNELS + NON_RECHARGE_CHANNELS
N_RECHARGE = len(RECHARGE_CHANNELS)
N_CHANNELS = len(CHANNELS)
PUMPING_INDICES = tuple(CHANNELS.index(ch) for ch in PUMPING_CHANNELS)

# The declared part of each pumping stress (plan v3 §3.6): only it may train a pumping parameter.
DECLARED_INPUT = {"pumping": "pump_gw_decl", "pumping_unattributed": "pump_un_decl"}

NON_RECHARGE_INPUT = {
    "pumping": "pump_gw",
    "pumping_unattributed": "pump_un",
    "river_c": "river_c",
    "river": "river",
    "canal_c": "canal_c",
    "canal": "canal",
}

# Input scaling matching response.py: bucket runs in mm/week and its output R is divided by
# RECHARGE_SCALE (10 mm -> cm/week); pumping in 1e5 m3/week; river in log(1+q); canal in 10 Mm3/week.
RECHARGE_SCALE = 10.0
STRESS_SCALE = {
    "pump_gw": 100.0,
    "pump_un": 100.0,
    "river": 1.0,
    "river_c": 1.0,
    "canal": 10.0,
    "canal_c": 10.0,
}

KERNEL_WEEKS = KN.KERNEL_WEEKS       # 416 weeks (8 years)
N_FAST_MIN, N_FAST_MAX = KN.N_MIN, KN.N_MAX
# Plan v3 §3.4: slow component shape bounded below at n >= 1 to limit 416-week tail truncation
# (the bound lives in src.models.kernels, which decodes the kernel parameters).
N_SLOW_MIN, N_SLOW_MAX = KN.N_SLOW_MIN, KN.N_MAX

RELIABLE_PUMPING_FROM = "2012-01-01"
# How imputed facility-years enter training (plan v3 §3.6, amended 2026-11-28 by Assil): "flat" (each imputed
# facility-year flat over its weeks, ordinary gradients; flat_imputed_pumping), "hidden" (values unchanged,
# the imputed part detached: the design of 2026-11-26, kept to reproduce the tuning of 2026-11-28 and tests),
# or "asis" (values unchanged, ordinary gradients: no reliability rule, for ablation ladder rungs 2-4).
IMPUTED_PUMPING_MODES = ("flat", "hidden", "asis")
ENCODER_MODES = ("gnn", "none")
RECHARGE_CHANNEL_MODES = ("three", "local")
CANAL_SERIES_MODES = ("basin", "plain")
RECHARGE_MODEL_MODES = ("bucket", "linear")
KERNEL_MODES = ("mixture", "single")
CANAL_SIGN_MODES = ("export", "free")
# R4 options omitted from config.json and run_fingerprint whenever they sit at their main-model default,
# so existing main-model fingerprints stay unchanged (the way lstm.run_fingerprint omits an unset land_use).
R4_OPTION_DEFAULTS = {
    "encoder": "gnn",
    "recharge_channels": "three",
    "canal_series": "basin",
    "recharge_model": "bucket",
    "kernels": "mixture",
    "irrigated_share": False,
    "canal_sign": "export",
    "land_cover": "none",
}
# Plan v3 §9 item 18: the soil bucket receives (1 - F) x rain and K(t) x ETP, from the land cover of the outcrop behind each
# recharge channel (src.kg.export): the well's own cover, or, as a control, another surface's (draw = seed).
LAND_COVER_MODES = ("none", "own", "shuffled")
# recharge channel (own) or another surface (shuffled control, arm D only). Arm C's surface is the land part of its weather cell.
LAND_COVER_FILES = {"D": ("land_cover_D.parquet", "land_cover_shares.parquet", "land_cover_kc.parquet"),
                    "C": ("land_cover_C.parquet", "land_cover_C_shares.parquet", "land_cover_C_kc.parquet")}
SD_FLOOR = R.SD_FLOOR
RESIDUAL_BOUND_SD = 0.20             # Plan v3 §3.8: |rho_i(t)| <= 0.20 * sd_i
RESIDUAL_HARMONICS = 2
RESIDUAL_HIDDEN = 16

SIGN_STRUCTURAL = {
    "recharge_local": 1.0,
    "recharge_regional": 1.0,
    "recharge_leakage": 1.0,
    "pumping": -1.0,
    "pumping_unattributed": -1.0,
    "river_c": 1.0,
    "river": 1.0,
    "canal_c": 1.0,
    "canal": 1.0,
}
SIGN_SETS = {
    "gate3": {ch: (0.0 if ch in ("river", "canal") else s) for ch, s in SIGN_STRUCTURAL.items()},
    "structure": dict(SIGN_STRUCTURAL),
    "none": {ch: 0.0 for ch in CHANNELS},
}

# Hydrologically sensible starting point for group means (raw space).
INIT_GAIN = 0.1
INIT_S_MAX = 100.0
INIT_KAPPA = 0.2
INIT_BETA = 0.1

REGIMES = ("R1", "R2", "R3_f25", "R3_f50", "refit")
# Arms A and B (analysis plan v3 §5, RQ1 "facts"): the baseline inputs (routing.baseline_edges, v4's panel rules)
# and no message passing, the encoder reading each well's own facts only: set A, or set B (the knowledge-graph
# facts every graph arm's wells carry). Arms C, D and the controls read set B through their graph.
FACT_ARMS = ("A", "B")
CANAL_PLAIN = "canal-intakes:plain"   # src.kg.export.CANAL: the plain-wide canal node of the baseline edges
ALLOW_TRAIN_ENV = "PFE_ALLOW_TRAIN"
# PFE_NO_SCORE=1 stops main() before the seed-mean predictions and their scores: a timing or smoke run
# never scores the test period (plan v3 §0: no v5 result is scored before the analysis-plan-v3 tag).
# An environment variable, not an option, so it never enters a run's configuration or fingerprint.
NO_SCORE_ENV = "PFE_NO_SCORE"

# Raw parameter layout per well (default mixture + bucket):
#   [0 : R]                 -> gain raw (R)
#   [R : R + 5*R]           -> kernel raw (R, 5): (mean_fast, n_fast, mean_slow, n_slow, w_slow)
#                              or (R, 2): (a, n) under kernels="single"
#   [R + k*R : ...]         -> recharge raw (C, 3): (s_max, kappa, beta) under recharge_model="bucket"
#                              or (C, 1): (f,) under recharge_model="linear"
N_KERNEL_PARAMS = 5
N_SINGLE_KERNEL_PARAMS = 2
N_BUCKET_PARAMS = 3
N_LINEAR_RECHARGE_PARAMS = 1
N_RAW_PARAMS = N_CHANNELS + N_CHANNELS * N_KERNEL_PARAMS + N_RECHARGE * N_BUCKET_PARAMS


def _raw_layout(kernels="mixture", recharge_model="bucket"):
    """Return ``(n_kernel_params, n_recharge_params, n_raw_params)`` for the chosen modes."""
    n_k = N_KERNEL_PARAMS if kernels == "mixture" else N_SINGLE_KERNEL_PARAMS
    n_r = N_BUCKET_PARAMS if recharge_model == "bucket" else N_LINEAR_RECHARGE_PARAMS
    return n_k, n_r, N_CHANNELS + N_CHANNELS * n_k + N_RECHARGE * n_r


class PhysicalParams(NamedTuple):
    """Decoded physical parameters of ``HybridGNN`` (default: mixture kernels + soil bucket)."""

    gain: torch.Tensor        # (N, R) signed metres per unit scaled stress
    mean_fast: torch.Tensor   # (N, R) weeks
    n_fast: torch.Tensor      # (N, R) in (N_FAST_MIN, N_FAST_MAX)
    mean_slow: torch.Tensor   # (N, R) weeks
    n_slow: torch.Tensor      # (N, R) in (N_SLOW_MIN, N_SLOW_MAX), n_slow >= 1
    w_slow: torch.Tensor      # (N, R) in (0, 1)
    s_max: torch.Tensor       # (N, C) mm
    kappa: torch.Tensor       # (N, C) in (KAPPA_MIN, KAPPA_MAX)
    beta: torch.Tensor        # (N, C) in (BETA_MIN, BETA_MAX)


class MixtureLinearParams(NamedTuple):
    """Decoded physical parameters for ``kernels='mixture'`` + ``recharge_model='linear'``."""

    gain: torch.Tensor        # (N, R) signed metres per unit scaled stress
    mean_fast: torch.Tensor   # (N, R) weeks
    n_fast: torch.Tensor      # (N, R) in (N_FAST_MIN, N_FAST_MAX)
    mean_slow: torch.Tensor   # (N, R) weeks
    n_slow: torch.Tensor      # (N, R) in (N_SLOW_MIN, N_SLOW_MAX), n_slow >= 1
    w_slow: torch.Tensor      # (N, R) in (0, 1)
    f: torch.Tensor           # (N, C) linear evaporation factor in (0, F_MAX)


class SingleBucketParams(NamedTuple):
    """Decoded physical parameters for ``kernels='single'`` + ``recharge_model='bucket'``."""

    gain: torch.Tensor        # (N, R) signed metres per unit scaled stress
    a: torch.Tensor           # (N, R) Gamma scale in (A_MIN, A_MAX) weeks
    n: torch.Tensor           # (N, R) Gamma shape in (N_MIN, N_MAX)
    s_max: torch.Tensor       # (N, C) mm
    kappa: torch.Tensor       # (N, C) in (KAPPA_MIN, KAPPA_MAX)
    beta: torch.Tensor        # (N, C) in (BETA_MIN, BETA_MAX)


class SingleLinearParams(NamedTuple):
    """Decoded physical parameters for ``kernels='single'`` + ``recharge_model='linear'``."""

    gain: torch.Tensor        # (N, R) signed metres per unit scaled stress
    a: torch.Tensor           # (N, R) Gamma scale in (A_MIN, A_MAX) weeks
    n: torch.Tensor           # (N, R) Gamma shape in (N_MIN, N_MAX)
    f: torch.Tensor           # (N, C) linear evaporation factor in (0, F_MAX)


def _logit(p):
    return math.log(p / (1.0 - p))


def _inv_softplus(y):
    return math.log(math.expm1(y))


def _sign_map_for(signs, canal_sign="export"):
    """Channel sign map for ``signs`` with optional ``canal_sign='free'`` override (Gate 3 rule)."""
    sign_map = dict(SIGN_SETS[signs])
    if canal_sign == "free":
        sign_map["canal_c"] = 0.0
        sign_map["canal"] = 0.0
    return sign_map


def _initial_raw_base(signs, *, kernels="mixture", recharge_model="bucket", canal_sign="export"):
    """Default initial group-mean raw vector matching ``_raw_layout(kernels, recharge_model)``."""
    sign_map = _sign_map_for(signs, canal_sign=canal_sign)
    g0 = torch.tensor(
        [_inv_softplus(INIT_GAIN) if sign_map[ch] != 0.0 else 0.0 for ch in CHANNELS],
        dtype=torch.float32,
    )
    if kernels == "mixture":
        # 0.0 maps kernel means to geometric midpoints, shapes to linear midpoints, w_slow to 0.5.
        k0 = torch.zeros(N_CHANNELS * N_KERNEL_PARAMS, dtype=torch.float32)
    else:
        log_span = math.log(R.A_MAX) - math.log(R.A_MIN)
        n_raw0 = _logit((R.INIT["n"] - R.N_MIN) / (R.N_MAX - R.N_MIN))
        k_vals = []
        for ch in CHANNELS:
            a_init = R.INIT["a"]["recharge"] if ch in RECHARGE_CHANNELS else R.INIT["a_other"]
            a_raw0 = _logit((math.log(a_init) - math.log(R.A_MIN)) / log_span)
            k_vals.extend((a_raw0, n_raw0))
        k0 = torch.tensor(k_vals, dtype=torch.float32)

    if recharge_model == "bucket":
        s_p = (math.log(INIT_S_MAX) - math.log(BK.S_MAX_MIN)) / (
            math.log(BK.S_MAX_MAX) - math.log(BK.S_MAX_MIN)
        )
        k_p = (INIT_KAPPA - BK.KAPPA_MIN) / (BK.KAPPA_MAX - BK.KAPPA_MIN)
        b_p = (INIT_BETA - BK.BETA_MIN) / (BK.BETA_MAX - BK.BETA_MIN)
        one_bucket = torch.tensor([_logit(s_p), _logit(k_p), _logit(b_p)], dtype=torch.float32)
        r0 = one_bucket.repeat(N_RECHARGE)
    else:
        f_raw0 = _logit(R.INIT["f"] / R.F_MAX)
        r0 = torch.full((N_RECHARGE,), f_raw0, dtype=torch.float32)
    return torch.cat([g0, k0, r0])


def _config_namespace(args):
    """Drop R4 options sitting at their default so config.json and run_fingerprint stay unchanged."""
    return argparse.Namespace(**{
        k: v for k, v in vars(args).items()
        if not (k in R4_OPTION_DEFAULTS and v == R4_OPTION_DEFAULTS[k])
    })


def run_fingerprint(args, inputs, extra=None):
    """Hash of the settings that change a seed's result, omitting default R4 options."""
    return _lstm_run_fingerprint(_config_namespace(args), inputs, extra)


def write_config(out, args, inputs, extra=None):
    """Write ``config.json`` and return its fingerprint, omitting default R4 options."""
    return _lstm_write_config(out, _config_namespace(args), inputs, extra)


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class HybridGNN(nn.Module):
    """Hybrid-GNN v2: static heterogeneous GNN parameter encoder + monotone soil buckets +
    two-component Gamma kernels + fixed-centre additive head anomaly.

    See module docstring and ``docs/analysis_plan_v3.md`` §3.
    """

    def __init__(
        self,
        graph_data,
        group_of,
        n_groups,
        *,
        well_graph_idx=None,
        gain_scale=None,
        channel_mask=None,
        stage="B",
        signs="gate3",
        sign_ref="gate3",
        soft_stresses=None,
        kernel_weeks=KERNEL_WEEKS,
        hidden=32,
        heads=2,
        dropout=0.1,
        n_layers=2,
        bucket_smooth=0.0,
        residual="none",
        residual_basis=None,
        residual_bound=None,
        train_well_mask=None,
        init_sd=0.0,
        generator=None,
        encoder="gnn",
        recharge_channels="three",
        recharge_model="bucket",
        kernels="mixture",
        canal_sign="export",
    ):
        super().__init__()
        if stage not in ("A", "B"):
            raise ValueError(f"stage must be 'A' or 'B', got {stage!r}")
        if signs not in SIGN_SETS:
            raise ValueError(f"signs must be one of {list(SIGN_SETS)}, got {signs!r}")
        if sign_ref not in SIGN_SETS:
            raise ValueError(f"sign_ref must be one of {list(SIGN_SETS)}, got {sign_ref!r}")
        if residual not in ("none", "bounded"):
            raise ValueError(f"residual must be 'none' or 'bounded', got {residual!r}")
        if encoder not in ENCODER_MODES:
            raise ValueError(f"encoder must be one of {ENCODER_MODES}, got {encoder!r}")
        if recharge_channels not in RECHARGE_CHANNEL_MODES:
            raise ValueError(
                f"recharge_channels must be one of {RECHARGE_CHANNEL_MODES}, got {recharge_channels!r}"
            )
        if recharge_model not in RECHARGE_MODEL_MODES:
            raise ValueError(
                f"recharge_model must be one of {RECHARGE_MODEL_MODES}, got {recharge_model!r}"
            )
        if kernels not in KERNEL_MODES:
            raise ValueError(f"kernels must be one of {KERNEL_MODES}, got {kernels!r}")
        if canal_sign not in CANAL_SIGN_MODES:
            raise ValueError(f"canal_sign must be one of {CANAL_SIGN_MODES}, got {canal_sign!r}")

        group_t = torch.as_tensor(group_of, dtype=torch.long)
        if group_t.ndim != 1:
            raise ValueError(f"group_of must be 1D, got shape {tuple(group_t.shape)}")
        N = int(group_t.shape[0])
        R = N_CHANNELS
        C = N_RECHARGE

        if graph_data is None:
            if encoder != "none" or residual != "none":
                raise ValueError("graph_data is required when encoder='gnn' or residual='bounded'")
            if well_graph_idx is None:
                w_idx = torch.arange(N, dtype=torch.long)
            else:
                w_idx = torch.as_tensor(well_graph_idx, dtype=torch.long)
                if w_idx.shape != (N,):
                    raise ValueError(f"well_graph_idx must have shape ({N},), got {tuple(w_idx.shape)}")
        else:
            n_graph_wells = int(graph_data["well"].x.shape[0])
            if well_graph_idx is None:
                if N != n_graph_wells:
                    raise ValueError(
                        f"well_graph_idx required when model has {N} wells and graph has {n_graph_wells}"
                    )
                w_idx = torch.arange(N, dtype=torch.long)
            else:
                w_idx = torch.as_tensor(well_graph_idx, dtype=torch.long)
                if w_idx.shape != (N,):
                    raise ValueError(f"well_graph_idx must have shape ({N},), got {tuple(w_idx.shape)}")
                if int(w_idx.min()) < 0 or int(w_idx.max()) >= n_graph_wells:
                    raise ValueError("well_graph_idx out of bounds for graph_data['well'].x")

        self.graph_data = graph_data
        self.stage = stage
        self.signs = signs
        self.sign_ref = sign_ref
        self.K = int(kernel_weeks)
        self.bucket_smooth = float(bucket_smooth)
        self.residual_kind = residual
        self.encoder_kind = encoder
        self.recharge_channels = recharge_channels
        self.recharge_model = recharge_model
        self.kernels_kind = kernels
        self.canal_sign = canal_sign
        self.n_kernel_params, self.n_recharge_params, self.n_raw_params = _raw_layout(
            kernels, recharge_model
        )
        self.names = CHANNELS
        self.recharge_names = RECHARGE_CHANNELS
        self.pumping_indices = PUMPING_INDICES

        self.register_buffer("group_of", group_t)
        self.register_buffer("well_graph_idx", w_idx)
        sign_map = _sign_map_for(signs, canal_sign=canal_sign)
        self.register_buffer(
            "sign", torch.tensor([sign_map[ch] for ch in CHANNELS], dtype=torch.float32)
        )
        ref = _sign_map_for(sign_ref, canal_sign=canal_sign) if sign_ref == "gate3" else SIGN_SETS[sign_ref]
        expected = [
            (SIGN_STRUCTURAL[ch] if ch in soft_stresses else 0.0) if soft_stresses is not None else ref[ch]
            for ch in CHANNELS
        ]
        self.register_buffer("expected", torch.tensor(expected, dtype=torch.float32), persistent=False)

        g_scale = (
            torch.ones(N, dtype=torch.float32)
            if gain_scale is None
            else torch.as_tensor(np.asarray(gain_scale), dtype=torch.float32)
        )
        if g_scale.shape != (N,):
            raise ValueError(f"gain_scale must have shape ({N},), got {tuple(g_scale.shape)}")
        self.register_buffer("gain_scale", g_scale)

        if channel_mask is None:
            ch_mask = torch.ones((N, R), dtype=torch.float32)
        else:
            ch_mask = torch.as_tensor(np.asarray(channel_mask), dtype=torch.float32).clone()
            if ch_mask.shape != (N, R):
                raise ValueError(f"channel_mask must have shape ({N}, {R}), got {tuple(ch_mask.shape)}")
        if recharge_channels == "local":
            ch_mask[:, CHANNELS.index("recharge_regional")] = 0.0
            ch_mask[:, CHANNELS.index("recharge_leakage")] = 0.0
        self.register_buffer("channel_mask", ch_mask)

        # Non-persistent active-parameter mask for recharge_channels="local": keeps masked-off
        # regional and leakage parameters out of regularisation penalties (zero grad, no dilution).
        inactive_rch = {1, 2} if recharge_channels == "local" else set()
        active_gain = [ch not in inactive_rch for ch in range(R)]
        active_kern = [ch not in inactive_rch for ch in range(R) for _ in range(self.n_kernel_params)]
        active_rch = [c not in inactive_rch for c in range(C) for _ in range(self.n_recharge_params)]
        self.register_buffer(
            "active_param_mask",
            torch.tensor(active_gain + active_kern + active_rch, dtype=torch.bool),
            persistent=False,
        )

        if train_well_mask is None:
            tw_mask = torch.ones(N, dtype=torch.bool)
        else:
            tw_mask = torch.as_tensor(np.asarray(train_well_mask), dtype=torch.bool)
            if tw_mask.shape != (N,):
                raise ValueError(f"train_well_mask must have shape ({N},), got {tuple(tw_mask.shape)}")
        self.register_buffer("train_well_mask", tw_mask)

        # Fixed per-(well, channel) centres m_ir (metres), estimated from observed forcing over
        # each well's observed training weeks. Saved in state_dict for exact replay.
        self.register_buffer("centres", torch.zeros((N, R), dtype=torch.float32))

        base = _initial_raw_base(
            signs, kernels=kernels, recharge_model=recharge_model, canal_sign=canal_sign
        )
        if init_sd > 0.0:
            noise = init_sd * torch.randn((int(n_groups), self.n_raw_params), generator=generator)
        else:
            noise = torch.zeros((int(n_groups), self.n_raw_params), dtype=torch.float32)
        self.theta_group = nn.Parameter(base.unsqueeze(0).repeat(int(n_groups), 1) + noise)

        # Static-only heterogeneous graph encoder (head initialised to exact zero), or absent when
        # encoder="none" (rungs 2-5: pooled per-well deviations delta only).
        if encoder == "gnn":
            self.encoder = HeteroEncoder.from_heterodata(
                graph_data,
                n_out=self.n_raw_params,
                hidden=hidden,
                heads=heads,
                dropout=dropout,
                n_layers=n_layers,
            )
        else:
            self.encoder = None

        # Stage A has no delta parameter at all; Stage B (and encoder="none") adds per-well delta
        # (always 0 for held-out LWO wells).
        if stage == "B" or encoder == "none":
            self.delta = nn.Parameter(torch.zeros((N, self.n_raw_params), dtype=torch.float32))
        else:
            self.delta = None

        # Optional bounded residual row: 0.2 * sd_i * tanh(MLP(day-of-year, static facts)).
        self.residual_mlp = None
        if residual == "bounded":
            if residual_basis is None or residual_bound is None:
                raise ValueError("residual='bounded' requires residual_basis and residual_bound")
            basis = torch.as_tensor(np.asarray(residual_basis), dtype=torch.float32)
            if basis.ndim != 2 or basis.shape[1] != 2 * RESIDUAL_HARMONICS:
                raise ValueError(
                    f"residual_basis must be (T, {2 * RESIDUAL_HARMONICS}), got {tuple(basis.shape)}"
                )
            bound = torch.as_tensor(np.asarray(residual_bound), dtype=torch.float32)
            if bound.shape != (N,) or (bound <= 0).any():
                raise ValueError(f"residual_bound must be positive ({N},), got {tuple(bound.shape)}")
            self.register_buffer("res_basis", basis)
            self.register_buffer("res_bound", bound)
            well_dim = int(graph_data["well"].x.shape[1])
            in_dim = int(basis.shape[1]) + well_dim
            first = nn.Linear(in_dim, RESIDUAL_HIDDEN)
            if generator is not None:
                with torch.no_grad():
                    scale = in_dim ** -0.5
                    first.weight.uniform_(-scale, scale, generator=generator)
                    first.bias.uniform_(-scale, scale, generator=generator)
            last = nn.Linear(RESIDUAL_HIDDEN, 1)
            nn.init.zeros_(last.weight)
            nn.init.zeros_(last.bias)
            self.residual_mlp = nn.Sequential(first, nn.Tanh(), last)

    def to(self, *args, **kwargs):
        """Move parameters, buffers, and the attached static ``HeteroData`` to the same device."""
        res = super().to(*args, **kwargs)
        if res.graph_data is not None:
            res.graph_data = res.graph_data.to(res.centres.device)
        return res

    def _resolve_graph(self, graph_data=None):
        gd = self.graph_data if graph_data is None else graph_data
        if gd is None:
            raise ValueError("graph_data must be provided either at init or to the call")
        return gd

    def encode(self, graph_data=None):
        """Run the static-only ``HeteroEncoder`` and select model wells in model order.

        Returns exact zeros of shape ``(N, n_raw_params)`` when ``encoder="none"``.
        """
        if self.encoder is None:
            return self.theta_group.new_zeros((int(self.group_of.shape[0]), self.n_raw_params))
        gd = self._resolve_graph(graph_data)
        return self.encoder(gd)[self.well_graph_idx]

    def effective_delta(self):
        """Per-well deviation ``delta`` masked to 0 on held-out wells (or ``None`` in stage A)."""
        if self.delta is None:
            return None
        return self.delta * self.train_well_mask[:, None].to(self.delta.dtype)

    def raw_components(self, graph_data=None):
        """Return ``(theta, dev, eff_delta)`` where ``theta = theta_group[group_of] + dev``."""
        eff_delta = self.effective_delta()
        if self.encoder is None:
            dev = eff_delta
        else:
            enc = self.encode(graph_data)
            dev = enc if eff_delta is None else enc + eff_delta
        theta = self.theta_group[self.group_of] + dev
        return theta, dev, eff_delta

    def raw(self, graph_data=None):
        """Per-well raw parameters ``theta`` of shape ``(N, n_raw_params)``."""
        return self.raw_components(graph_data)[0]

    def parameters_physical(self, graph_data=None, *, theta=None):
        """Decode raw parameters to physical gains, kernels, and recharge parameters."""
        p = self.raw(graph_data) if theta is None else theta
        N = p.shape[0]
        R_ch = N_CHANNELS
        C = N_RECHARGE

        g_raw = p[:, :R_ch]
        k_end = R_ch + R_ch * self.n_kernel_params
        k_raw = p[:, R_ch:k_end].reshape(N, R_ch, self.n_kernel_params)
        r_raw = p[:, k_end:].reshape(N, C, self.n_recharge_params)

        sign = self.sign.to(dtype=p.dtype, device=p.device)
        g_scale = self.gain_scale.to(dtype=p.dtype, device=p.device)
        gain = torch.where(sign != 0.0, sign * F.softplus(g_raw), g_raw) * g_scale[:, None]

        if self.kernels_kind == "mixture":
            mean_fast, n_fast, mean_slow, n_slow, w_slow = KN.raw_to_kernel_params(k_raw)
        else:
            a_raw, n_raw = k_raw.unbind(-1)
            a = torch.exp(
                math.log(R.A_MIN) + torch.sigmoid(a_raw) * (math.log(R.A_MAX) - math.log(R.A_MIN))
            )
            n = R.N_MIN + torch.sigmoid(n_raw) * (R.N_MAX - R.N_MIN)

        if self.recharge_model == "bucket":
            s_max, kappa, beta = BK.raw_to_params(r_raw)
            if self.kernels_kind == "mixture":
                return PhysicalParams(gain, mean_fast, n_fast, mean_slow, n_slow, w_slow, s_max, kappa, beta)
            return SingleBucketParams(gain, a, n, s_max, kappa, beta)

        f = R.F_MAX * torch.sigmoid(r_raw.squeeze(-1))
        if self.kernels_kind == "mixture":
            return MixtureLinearParams(gain, mean_fast, n_fast, mean_slow, n_slow, w_slow, f)
        return SingleLinearParams(gain, a, n, f)

    def kernels(self, params):
        """Kernel weights ``(N, R, K)`` summing to 1 along ``K`` (mixture or single Gamma)."""
        if self.kernels_kind == "mixture":
            return KN.mixture_weights(
                params.mean_fast,
                params.n_fast,
                params.mean_slow,
                params.n_slow,
                params.w_slow,
                K=self.K,
            )
        lag = torch.arange(self.K, dtype=params.a.dtype, device=params.a.device) + 0.5
        logk = (params.n[..., None] - 1.0) * torch.log(lag) - lag / params.a[..., None]
        return torch.softmax(logk, dim=-1)

    def stresses(self, X, params):
        """Compute per-(well, channel) weekly stresses ``(N, R, T + K - 1)``.

        Under ``recharge_model="bucket"``, recharge channels pass ``(rain, ETP)`` (mm/week) through
        ``bucket.bucket``; under ``recharge_model="linear"``, they compute ``rain - f * ETP``.
        Both are divided by ``RECHARGE_SCALE`` (10 mm -> cm/week, matching ``response.py``) and
        inactive channels are masked to zero so initial bucket storage never leaks.
        """
        mask = self.channel_mask.to(dtype=params.gain.dtype, device=params.gain.device)
        P = torch.stack([X[f"rain_{ch}"] for ch in RECHARGE_CHANNELS], dim=1)
        ETP = torch.stack([X[f"ETP_{ch}"] for ch in RECHARGE_CHANNELS], dim=1)
        if self.recharge_model == "bucket":
            R_mm, _ = BK.bucket(P, ETP, params.s_max, params.kappa, params.beta, smooth=self.bucket_smooth)
        else:
            R_mm = P - params.f[..., None] * ETP
        R_scaled = (R_mm / RECHARGE_SCALE) * mask[:, :N_RECHARGE, None]
        other = torch.stack([X[NON_RECHARGE_INPUT[ch]] for ch in NON_RECHARGE_CHANNELS], dim=1)
        S = torch.cat([R_scaled, other], dim=1)
        return S * mask[:, :, None]

    def contributions(self, X, graph_data=None, *, theta=None, declared=None):
        """Uncentred per-(well, channel) contributions ``c_ir(t)`` of shape ``(N, R, T)`` (m).

        ``declared`` (training only, plan v3 §3.6): the declared part ``(N, 2, T + K - 1)`` of the two
        pumping stresses, from ``declared_pumping``. See ``_declared_pumping_contributions``: the
        values are unchanged, only the gradient paths from imputed pumping to the pumping parameters
        are cut.
        """
        params = self.parameters_physical(graph_data, theta=theta)
        S = self.stresses(X, params)
        k = self.kernels(params)
        gain = params.gain
        if declared is None:
            c = gain[..., None] * KN.causal_conv(S, k, method="fft")
        else:
            c = self._declared_pumping_contributions(S, k, gain, declared)
        mask = self.channel_mask.to(dtype=c.dtype, device=c.device)
        return c * mask[:, :, None]

    def declared_pumping(self, X, reliable_week_mask=None):
        """Declared part ``(N, 2, T + K - 1)`` of the pumping stresses, or ``None`` (all declared).

        Real data carry it as ``X["pump_gw_decl"]`` and ``X["pump_un_decl"]``: the volumes of the
        facility-years the dataset does not flag ``imputed`` (``routed_v5_inputs``), zero in the
        kernel's warm-up. ``reliable_week_mask`` (``(T,)``, True from ``RELIABLE_PUMPING_FROM``) also
        zeroes every week before the cut; without declared arrays (synthetic tests) it alone defines
        the declared part, from the total stresses.
        """
        idx = list(self.pumping_indices)
        mask = self.channel_mask[:, idx].to(dtype=X["pump_gw"].dtype, device=X["pump_gw"].device)
        if all(DECLARED_INPUT[ch] in X for ch in PUMPING_CHANNELS):
            declared = torch.stack([X[DECLARED_INPUT[ch]] for ch in PUMPING_CHANNELS], dim=1)
        elif reliable_week_mask is not None:
            declared = torch.stack([X[NON_RECHARGE_INPUT[ch]] for ch in PUMPING_CHANNELS], dim=1)
        else:
            return None
        if reliable_week_mask is not None:
            rel = torch.as_tensor(reliable_week_mask, dtype=torch.bool, device=declared.device)
            warm_up = torch.zeros(self.K - 1, dtype=torch.bool, device=rel.device)
            declared = declared * torch.cat([warm_up, rel]).to(declared.dtype)
        return declared * mask[:, :, None]

    def declared_seen(self, declared):
        """``(N, 2, T)``: True from the first output week whose kernel window holds declared pumping.

        Before it the declared convolution is exactly zero, so the pumping term of that well and
        channel is made of imputed pumping only."""
        seen = torch.cumsum((declared != 0).to(torch.int64), dim=-1) > 0
        return seen[..., self.K - 1:]

    def _declared_pumping_contributions(self, S, k, gain, declared):
        """Contributions in which imputed pumping never trains a pumping parameter (plan v3 §3.6).

        Each pumping channel's stress is split into its declared part (``declared``) and its imputed
        part (the rest, including the kernel's warm-up padding). The declared part is convolved with
        the trainable kernel and scaled by the trainable gain; the imputed part is convolved with a
        detached kernel and scaled by a detached gain. The convolution is linear, so the sum equals the
        plain contribution (up to FFT round-off), but no gradient reaches a pumping gain or kernel from
        imputed pumping by any path: not on its own weeks, not through the training-mean centres, and
        not through the kernel's memory of it at later weeks (with an eight-year kernel the 2012-2014
        contributions still carry 2005-2011 pumping). The other channels are untouched, so weather and
        rivers still learn from every training week.
        """
        idx = torch.tensor(self.pumping_indices, dtype=torch.long, device=S.device)
        if declared.shape != (S.shape[0], len(self.pumping_indices), S.shape[-1]):
            raise ValueError(f"declared must have shape {(S.shape[0], len(self.pumping_indices), S.shape[-1])}, "
                             f"got {tuple(declared.shape)}")
        declared = declared.to(dtype=S.dtype)
        # Declared stress in the main batch (the pumping channels keep only their declared part), the
        # imputed pumping stress as extra channels with detached kernels: one batched FFT.
        S_main = S.index_copy(1, idx, declared)
        S_all = torch.cat([S_main, S[:, idx] - declared], dim=1)
        k_all = torch.cat([k, k[:, idx].detach()], dim=1)
        conv = KN.causal_conv(S_all, k_all, method="fft")
        R = S.shape[1]
        conv_main, conv_imputed = conv[:, :R], conv[:, R:]
        # Before a well's first declared week the declared convolution is exactly zero; zero it
        # explicitly so FFT round-off cannot carry a gradient from those weeks either.
        seen = self.declared_seen(declared).to(conv.dtype)                              # (N, 2, T)
        conv_main = conv_main.index_copy(1, idx, conv_main[:, idx] * seen)
        c = gain[..., None] * conv_main
        return c.index_add(1, idx, gain[:, idx].detach()[..., None] * conv_imputed)

    def residual(self, graph_data=None):
        """Bounded residual ``rho_i(t)`` of shape ``(N, T)`` in metres, or ``None`` if off."""
        if self.residual_mlp is None:
            return None
        gd = self._resolve_graph(graph_data)
        well_x = gd["well"].x[self.well_graph_idx]                # (N, F_well)
        N = well_x.shape[0]
        T = self.res_basis.shape[0]
        doy = self.res_basis.unsqueeze(0).expand(N, T, -1)        # (N, T, 4)
        stat = well_x.unsqueeze(1).expand(N, T, -1)               # (N, T, F_well)
        raw_res = self.residual_mlp(torch.cat([doy, stat], dim=-1)).squeeze(-1)  # (N, T)
        return self.res_bound[:, None] * torch.tanh(raw_res)

    @staticmethod
    def _compute_centres(c, obs_mask):
        """Mean of ``c`` ``(N, R, T)`` over boolean ``obs_mask`` ``(N, T)`` -> ``(N, R)``.

        Accumulates in float64 to avoid float32 summation drift across hundreds of training weeks.
        """
        c64 = c.to(torch.float64)
        m_w = obs_mask.to(dtype=torch.float64, device=c.device)
        denom = m_w.sum(dim=-1, keepdim=True)                     # (N, 1)
        has_obs = (denom > 0).to(torch.float64)
        centres = (c64 * m_w[:, None, :]).sum(dim=-1) / denom.clamp(min=1.0)
        return (centres * has_obs).to(c.dtype)

    @torch.no_grad()
    def estimate_centres(self, X, obs_mask, graph_data=None):
        """Compute ``m_ir`` from observed forcing ``X`` over ``obs_mask`` and store in buffer.

        Call this once (typically in ``eval()`` mode) before running counterfactual or
        evaluation passes via ``forward(X)``.
        """
        c = self.contributions(X, graph_data)
        centres = self._compute_centres(c, obs_mask)
        self.centres.copy_(centres)
        return self.centres.clone()

    def centres_from_current(self, c, obs_mask):
        """Differentiable per-epoch centre computation for training.

        Computes ``m_ir`` from the current forward pass's observed-forcing contributions ``c``
        so gradients flow through the parameters, while also refreshing the ``centres`` buffer
        with detached values.
        """
        centres = self._compute_centres(c, obs_mask)
        with torch.no_grad():
            self.centres.copy_(centres.detach())
        return centres

    def forward(self, X, graph_data=None):
        """Inference and counterfactual forward pass using the **fixed** stored ``centres`` buffer.

        ``y_hat_i(t) = sum_r (c_ir(t) - m_ir) (+ rho_i(t))`` in metres above ``mu_i``.
        Never recomputes ``centres`` from ``X``, so counterfactual input perturbations preserve
        exact sign monotonicity at every week (plan v3 §3.1).
        """
        c = self.contributions(X, graph_data)
        out = (c - self.centres[:, :, None]).sum(dim=1)
        if self.residual_mlp is not None:
            out = out + self.residual(graph_data)
        return out

    def training_forward(self, X, obs_train_mask, reliable_week_mask=None, graph_data=None):
        """Training forward pass with differentiable centring and declared-only pumping gradients.

        Runs ``HeteroEncoder``, ``bucket``, and ``causal_conv`` once per epoch. The declared part of
        the pumping stresses (``declared_pumping``: facility-years not flagged ``imputed``, and nothing
        before ``reliable_week_mask``'s cut) decides what may train a pumping parameter, plan v3 §3.6:
        (1) until a well's first declared week, its pumping anomaly (contribution minus centre) enters
        the loss as a fixed value, so those heads train no pumping parameter, not even through the
        centre; (2) afterwards the pumping contributions come from ``_declared_pumping_contributions``,
        so imputed pumping reaches no pumping gain or kernel through the training-mean centre or
        through the kernel's memory. Values are unchanged. Without declared arrays and without a mask,
        all pumping counts as declared (a synthetic world whose pumping is known).

        Returns ``(pred, c, dev, eff_delta)``.
        """
        theta, dev, eff_delta = self.raw_components(graph_data)
        declared = self.declared_pumping(X, reliable_week_mask)
        c = self.contributions(X, graph_data, theta=theta, declared=declared)
        m = self.centres_from_current(c, obs_train_mask)
        anomaly = c - m[:, :, None]
        if declared is not None:
            idx = torch.tensor(self.pumping_indices, dtype=torch.long, device=anomaly.device)
            frozen = torch.zeros(anomaly.shape, dtype=torch.bool, device=anomaly.device)
            frozen = frozen.index_copy(1, idx, ~self.declared_seen(declared))
            anomaly = torch.where(frozen, anomaly.detach(), anomaly)
        pred = anomaly.sum(dim=1)
        res = self.residual(graph_data)
        if res is not None:
            pred = pred + res
        return pred, c, dev, eff_delta

    def shape_penalty(self, graph_data=None, *, dev=None):
        """Mean squared spread of kernel and recharge raw parameters around the group mean."""
        d = self.raw_components(graph_data)[1] if dev is None else dev
        if self.recharge_channels == "local":
            return (d[:, N_CHANNELS:][:, self.active_param_mask[N_CHANNELS:]] ** 2).mean()
        return (d[:, N_CHANNELS:] ** 2).mean()

    def gain_penalty(self, graph_data=None, *, dev=None):
        """Mean squared spread of gain raw parameters around the group mean."""
        d = self.raw_components(graph_data)[1] if dev is None else dev
        if self.recharge_channels == "local":
            return (d[:, :N_CHANNELS][:, self.active_param_mask[:N_CHANNELS]] ** 2).mean()
        return (d[:, :N_CHANNELS] ** 2).mean()

    def delta_penalty(self, *, eff_delta=None):
        """Ridge penalty on ``delta`` over trained wells (0 in stage A)."""
        ed = self.effective_delta() if eff_delta is None else eff_delta
        if ed is None:
            return self.centres.new_zeros(())
        if not bool(self.train_well_mask.any()):
            return ed.new_zeros(())
        if self.recharge_channels == "local":
            return (ed[self.train_well_mask][:, self.active_param_mask] ** 2).mean()
        return (ed[self.train_well_mask] ** 2).mean()

    def residual_penalty(self):
        """Mean squared weights of the bounded residual MLP (0 when off)."""
        if self.residual_mlp is None:
            return self.centres.new_zeros(())
        weights = [p.reshape(-1) for name, p in self.residual_mlp.named_parameters() if name.endswith("weight")]
        return torch.cat(weights).pow(2).mean()

    def soft_penalty(self, c, mask, sd, graph_data=None, *, theta=None):
        """RQ2 soft sign penalty: mean over wells of the training-variance share carried by
        contributions whose gain has the wrong sign (identical definition to ``response.py``)."""
        gain = self.parameters_physical(graph_data, theta=theta).gain
        expected = self.expected.to(dtype=gain.dtype, device=gain.device)
        wrong = (expected * gain < 0).to(c.dtype)
        m = mask[:, None, :].to(dtype=c.dtype, device=c.device)
        n = m.sum(-1).clamp(min=1.0)
        mean = (c * m).sum(-1) / n
        var = ((c - mean[..., None]) ** 2 * m).sum(-1) / n
        sd_t = sd.to(dtype=c.dtype, device=c.device)
        return ((wrong * var).sum(1) / sd_t ** 2).mean()


# ---------------------------------------------------------------------------
# Routing & data preparation for v5 exports
# ---------------------------------------------------------------------------

def constrained_wells(relation, policy="main", dataset=DATASET, edges_d=None):
    """Set of well codes whose edges of ``relation`` in arm D's export are all ``constrained``.

    Always read from arm D so every arm shares the same sign slots (analysis plan §10).
    """
    if edges_d is None:
        edges_d, _ = RT.load_edges("D", policy, dataset)
    sub = edges_d[edges_d["relation"] == relation]
    if sub.empty:
        return set()
    ok = sub.groupby("dst")["constrained"].all()
    return set(ok.index[ok.astype(bool)])


def _canal_basin_wide(weeks, reconstruction, canal_basins_weekly=None, canal_intakes_basin=None):
    """Return ``(wide_df, mode)`` where ``wide_df`` is weekly Mm3/week per basin, or ``None``."""
    if canal_basins_weekly is not None:
        cb = canal_basins_weekly
        wide = cb.pivot(index="week", columns="basin", values="volume_m3") / 1e6
        return wide, "basin"

    cb_path = DATASET_DIR / "canal_basins_weekly.parquet"
    intakes_path = DATASET_DIR / "canal_intakes_basin.parquet"
    if reconstruction == 3 and (canal_intakes_basin is not None or intakes_path.is_file()):
        intakes = (
            canal_intakes_basin
            if canal_intakes_basin is not None
            else pd.read_parquet(intakes_path)
        )
        pw = RT.pumping_table(3)
        pts = pd.read_parquet(DATASET_DIR / "pumping_points.parquet")
        wide = CB.canal_series_by_basin(intakes, pw=pw, pts=pts) / 1e6
        return wide, "basin_cropcal"
    if cb_path.is_file():
        cb = pd.read_parquet(cb_path)
        wide = cb.pivot(index="week", columns="basin", values="volume_m3") / 1e6
        return wide, "basin"
    return None, "plain"


def routed_v5_inputs(
    arm=None,
    policy="main",
    edges=None,
    codes=None,
    weeks=None,
    reconstruction=1,
    river_rule="declared",
    dataset=DATASET,
    canal_basins_weekly=None,
    canal_intakes_basin=None,
    reaches=None,
    canal_series="basin",
):
    """Route v5 stresses per well from an export's edges (plan v3 §2 and §3).

    Produces:
    - ``rain_<ch>``, ``ETP_<ch>``, ``has_<ch>`` for each recharge channel in ``RECHARGE_CHANNELS``;
    - ``pump_gw``, ``pump_un``, ``has_pumping``, ``has_pumping_unattributed``, and their declared parts
      ``pump_gw_decl``, ``pump_un_decl`` (facility-years not flagged ``imputed``; plan v3 §3.6);
    - ``river``, ``has_river``;
    - ``canal``, ``has_canal``: under ``canal_series="basin"`` (default), the series of the basins a
      well's canal edges name (``canal:<basin>``, the weighted mean when a control links several), or
      the plain-wide ``canal_series`` for an edge from the plain node (arms A and B); under
      ``canal_series="plain"``, every canal edge receives the plain's summed series (``CANAL_PLAIN``,
      for ablation ladder rung 2); ``canal_mode`` says which.
    ``reaches`` is unused since the exports name the basins (kept for callers' signatures).
    """
    if canal_series not in CANAL_SERIES_MODES:
        raise ValueError(f"canal_series must be one of {CANAL_SERIES_MODES}, got {canal_series!r}")
    splits = json.loads((DATASET_DIR / "splits.json").read_text())
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    forcing = pd.read_parquet(DATASET_DIR / "forcing_weekly.parquet")
    heads = pd.read_parquet(DATASET_DIR / "heads_weekly.parquet", columns=["week"])
    if weeks is None:
        weeks = pd.date_range(forcing["week"].min(), heads["week"].max(), freq=splits["week_rule"])
    weeks = pd.DatetimeIndex(weeks)
    codes = list(wells["code_bss"]) if codes is None else list(codes)

    meta = None
    if edges is None:
        edges, meta = RT.load_arm(arm, policy, dataset)

    N, T = len(codes), len(weeks)
    out = {
        "codes": codes,
        "weeks": weeks,
        "arm": arm,
        "reconstruction": int(reconstruction),
        "export": meta and {
            k: meta[k]
            for k in ("release", "policy", "code_version", "control", "export_sha256")
            if k in meta
        },
    }

    # 1. Three recharge channels (local, regional, leakage): weighted mean of rain and ETP (mm/week).
    all_rch_cells = sorted(
        edges.loc[edges["relation"].isin(RECHARGE_RELATIONS.values()), "src"].unique()
    )
    f_sub = forcing[forcing["cell_id"].isin(all_rch_cells)]
    rain_piv = (
        f_sub.pivot(index="week", columns="cell_id", values="rain").reindex(index=weeks, columns=all_rch_cells)
        if all_rch_cells
        else pd.DataFrame(index=weeks)
    )
    etp_piv = (
        f_sub.pivot(index="week", columns="cell_id", values="ETP").reindex(index=weeks, columns=all_rch_cells)
        if all_rch_cells
        else pd.DataFrame(index=weeks)
    )

    for ch, rel in RECHARGE_RELATIONS.items():
        e_rel = edges[edges["relation"] == rel]
        cells = sorted(e_rel["src"].unique())
        if cells:
            W = RT._matrix(edges, rel, codes, cells)
            tot = W.sum(axis=1, keepdims=True)
            has = tot[:, 0] > 0
            Wn = np.divide(W, tot, out=np.zeros_like(W), where=tot > 0)
            out[f"rain_{ch}"] = Wn @ rain_piv[cells].to_numpy(dtype=float).T
            out[f"ETP_{ch}"] = Wn @ etp_piv[cells].to_numpy(dtype=float).T
        else:
            has = np.zeros(N, dtype=bool)
            out[f"rain_{ch}"] = np.zeros((N, T), dtype=float)
            out[f"ETP_{ch}"] = np.zeros((N, T), dtype=float)
        out[f"has_{ch}"] = has

    # 2. Pumping and unattributed pumping (thousand m3/week). Inside the pumping record a missing
    # facility-week is 0, as in every arm; weeks before the record starts (1990-2002 in v5, whose
    # weather starts in 1990) are unknown, not zero: NaN here, so hybrid_arrays fills them with the
    # well's training mean instead of a step from 0 in 2003 that the eight-year kernels would carry
    # into the training years.
    pw = RT.pumping_table(reconstruction)
    record_start = pd.Timestamp(pw["week"].min())
    out["pumping_record_start"] = str(record_start.date())
    pts = pd.read_parquet(DATASET_DIR / "pumping_points.parquet")
    pe = edges[edges["relation"].isin(("pumping", "pumping_unattributed"))]
    fac = sorted(pe["src"].unique())
    # The declared part of each volume (facility-years not flagged `imputed`) is routed the same way:
    # only it may calibrate a pumping response (plan v3 §3.6); before the record it is 0, not unknown.
    if fac:
        table = RT.facility_volumes(weeks, fac, reconstruction)
        vol = table.reindex(index=weeks, columns=fac).fillna(0.0).to_numpy(dtype=float).T
        vol[:, np.asarray(weeks < record_start)] = np.nan
        declared = RT.facility_volumes(weeks, fac, reconstruction, declared_only=True)
        vol_decl = declared.reindex(index=weeks, columns=fac).fillna(0.0).to_numpy(dtype=float).T
    else:
        vol = vol_decl = np.zeros((0, T), dtype=float)
    for name, rel in (("pump_gw", "pumping"), ("pump_un", "pumping_unattributed")):
        Wp = RT._matrix(edges, rel, codes, fac) if fac else np.zeros((N, 0), dtype=float)
        out[name] = Wp @ vol if fac else np.zeros((N, T), dtype=float)
        out[f"{name}_decl"] = Wp @ vol_decl if fac else np.zeros((N, T), dtype=float)
        out[f"has_{rel}"] = Wp.sum(axis=1) > 0 if fac else np.zeros(N, dtype=bool)

    # 3. River exchange (weighted mean of log(1 + discharge)).
    riv = river_series(weeks, splits["train"][1], rule=river_rule)
    gauges = sorted(edges.loc[edges["relation"] == "river", "src"].unique())
    if gauges:
        Wr = RT._matrix(edges, "river", codes, gauges)
        tot = Wr.sum(axis=1, keepdims=True)
        out["has_river"] = tot[:, 0] > 0
        out["river"] = np.divide(Wr, tot, out=np.zeros_like(Wr), where=tot > 0) @ riv[gauges].to_numpy(dtype=float).T
    else:
        out["has_river"] = np.zeros(N, dtype=bool)
        out["river"] = np.zeros((N, T), dtype=float)

    # 4. Canal volume (Mm3/week) for wells with a canal edge. A canal edge names either a river basin's canal
    # node ("canal:<basin>", every v5 export and its controls) or the plain-wide node (the baseline inputs of
    # arms A and B, routing.baseline_edges): the first get their basins' series (the weighted mean when a control
    # links several), the second the plain's whole series, as v4's baseline inputs did. Gaps inside the canal
    # record are 0.0; weeks before the record stay NaN so hybrid_arrays fills them with the well's training mean
    # instead of a step from 0.
    canal_edges = edges[edges["relation"] == "canal"]
    canal_well_set = set(canal_edges["dst"].unique())
    has_canal = np.array([c in canal_well_set for c in codes], dtype=bool)
    out["has_canal"] = has_canal
    canal_arr = np.zeros((N, T), dtype=float)
    well_basins = {}
    if canal_series == "plain":
        plain_wells = set(canal_edges["dst"].unique())
        basin_edges = canal_edges.iloc[0:0]
    else:
        plain_src = canal_edges["src"].astype(str) == CANAL_PLAIN
        plain_wells = set(canal_edges.loc[plain_src, "dst"])
        basin_edges = canal_edges[~plain_src]
        if plain_wells & set(basin_edges["dst"]):
            raise ValueError("a well has both plain-wide and basin canal edges")

    modes = []
    if len(basin_edges) and has_canal.any():
        wide_basin, canal_mode = _canal_basin_wide(
            weeks, reconstruction, canal_basins_weekly=canal_basins_weekly, canal_intakes_basin=canal_intakes_basin
        )
        if wide_basin is None:
            raise FileNotFoundError("basin canal edges need canal_basins_weekly.parquet (dataset v5)")
        modes.append(canal_mode)
        basin_cols = set(wide_basin.columns)
        basins_of = {}
        for src_val, dst_val, wgt in zip(basin_edges["src"], basin_edges["dst"], basin_edges["weight"]):
            name = str(src_val)
            suffix = name.split(":", 1)[-1]
            basin = name if name in basin_cols else (suffix if suffix in basin_cols else None)
            if basin is None:
                raise KeyError(f"canal source {name!r} of well {dst_val!r} names no basin of {sorted(basin_cols)}")
            linked = basins_of.setdefault(dst_val, {})
            linked[basin] = linked.get(basin, 0.0) + float(wgt)
        in_record = weeks >= wide_basin.index.min()
        for i, code in enumerate(codes):
            linked = basins_of.get(code)
            if not linked:
                continue
            total = sum(linked.values())
            if not total > 0:
                raise ValueError(f"canal edges of well {code!r} have no positive weight: {linked!r}")
            well_basins[code] = "+".join(sorted(linked))
            parts = []
            for basin, wgt in sorted(linked.items()):
                series = wide_basin[basin].reindex(weeks).to_numpy(dtype=float)
                parts.append(wgt / total * np.where(in_record & ~np.isfinite(series), 0.0, series))
            canal_arr[i] = np.sum(parts, axis=0)
    if plain_wells:
        modes.append("plain")
        plain_series = _plain_canal_series(pw, pts)
        plain = (plain_series / 1e6).reindex(weeks).to_numpy(dtype=float)
        in_record = weeks >= pd.Timestamp(plain_series.index.min())
        plain = np.where(in_record & ~np.isfinite(plain), 0.0, plain)
        for i, code in enumerate(codes):
            if code in plain_wells:
                canal_arr[i] = plain
                well_basins[code] = "plain"
    out["canal_mode"] = "+".join(modes) if modes else "none"

    out["canal"] = canal_arr
    out["well_canal_basin"] = well_basins
    return out


def with_land_cover(routed, policy="main", dataset=DATASET, draw=None, arm="D"):
    """A copy of the routed inputs whose recharge channels get (1 - F) x rain and K(t) x ETP; ``draw`` = the shuffled
    control's permutation (None: the wells' own land cover). ``land_cover`` lists the surface each channel took its cover from.
    """
    folder = _export_dir(policy, dataset)
    surfaces_file, _, kc_file = LAND_COVER_FILES[arm]
    table = pd.read_parquet(folder / surfaces_file)                # imports of geopandas stay local: only the control needs them
    kc = pd.read_parquet(folder / kc_file).reindex(pd.DatetimeIndex(routed["weeks"]))
    if kc.isna().any().any():
        raise ValueError(f"{kc_file} does not cover the panel's weeks: rerun src.kg.export")
    sealed = table.drop_duplicates("surface").set_index("surface")["sealed_share"]
    table["cover_of"] = table["surface"]
    if draw is not None:
        import geopandas as gpd

        from src.config import CRS_L93, CRS_WGS84
        from src.dataset import land_cover as LC
        wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
        pts = gpd.GeoSeries(gpd.points_from_xy(wells["x"], wells["y"]), crs=CRS_WGS84).to_crs(CRS_L93)
        given = LC.donors(table, dict(zip(wells["code_bss"], zip(pts.x, pts.y))), draw)
        table["cover_of"] = table.merge(given, how="left", on=["relation", "surface"])["donor"].to_numpy()
    out = dict(routed)
    for ch, rel in RECHARGE_RELATIONS.items():
        t = table[table["relation"] == rel].set_index("dst")["cover_of"].reindex(routed["codes"])
        has = np.asarray(routed[f"has_{ch}"], dtype=bool)
        if t[has].isna().any():
            raise ValueError(f"{ch}: wells without land cover: {sorted(t.index[has & t.isna().to_numpy()])}")
        rain, etp = np.array(routed[f"rain_{ch}"], dtype=float), np.array(routed[f"ETP_{ch}"], dtype=float)
        rain[has] *= 1.0 - sealed.loc[t[has]].to_numpy()[:, None]
        etp[has] *= kc[t[has]].to_numpy().T
        out[f"rain_{ch}"], out[f"ETP_{ch}"] = rain, etp
    out["land_cover"] = table[["dst", "relation", "surface", "cover_of"]].reset_index(drop=True)
    return out


def hybrid_arrays(
    P,
    routed,
    *,
    kernel_weeks=KERNEL_WEEKS,
    river_c_wells=(),
    canal_c_wells=(),
    recharge_channels="three",
):
    """Build padded ``HybridGNN`` input tensors, targets, splits, and ``channel_mask``."""
    if recharge_channels not in RECHARGE_CHANNEL_MODES:
        raise ValueError(
            f"recharge_channels must be one of {RECHARGE_CHANNEL_MODES}, got {recharge_channels!r}"
        )
    P = P.sort_values(["code_bss", "week"])
    codes = list(dict.fromkeys(P["code_bss"]))
    weeks = np.sort(P["week"].unique())
    N, T = len(codes), len(weeks)
    piv = lambda col: P[col].to_numpy().reshape(N, T)  # noqa: E731
    split = piv("split")
    train = split == "train"

    if not np.array_equal(pd.DatetimeIndex(routed["weeks"]).to_numpy(), pd.DatetimeIndex(weeks).to_numpy()):
        raise ValueError("routed inputs are on different weeks than the panel")
    row = {c: i for i, c in enumerate(routed["codes"])}
    idx = [row[c] for c in codes]

    river_c_set = set(river_c_wells)
    canal_c_set = set(canal_c_wells)
    river_c_mask = np.array([c in river_c_set for c in codes], dtype=bool)
    canal_c_mask = np.array([c in canal_c_set for c in codes], dtype=bool)

    has = {}
    for ch in RECHARGE_CHANNELS:
        has[ch] = np.asarray(routed[f"has_{ch}"], dtype=bool)[idx]
    if recharge_channels == "local":
        has["recharge_regional"] = np.zeros(N, dtype=bool)
        has["recharge_leakage"] = np.zeros(N, dtype=bool)
    has["pumping"] = np.asarray(routed["has_pumping"], dtype=bool)[idx]
    has["pumping_unattributed"] = np.asarray(routed["has_pumping_unattributed"], dtype=bool)[idx]
    has_river = np.asarray(routed["has_river"], dtype=bool)[idx]
    has_canal = np.asarray(routed["has_canal"], dtype=bool)[idx]
    has["river_c"] = has_river & river_c_mask
    has["river"] = has_river & ~river_c_mask
    has["canal_c"] = has_canal & canal_c_mask
    has["canal"] = has_canal & ~canal_c_mask

    channel_mask = np.column_stack([has[ch] for ch in CHANNELS]).astype(bool)

    def _pad(arr, active, *, non_negative=False):
        arr = np.asarray(arr, dtype=np.float64).copy()
        mean = np.nanmean(np.where(train, arr, np.nan), axis=1, keepdims=True)
        mean = np.where(np.isfinite(mean), mean, 0.0)
        arr = np.where(np.isfinite(arr), arr, mean)
        padded = np.concatenate([np.repeat(mean, kernel_weeks - 1, axis=1), arr], axis=1)
        if non_negative:
            padded = np.clip(padded, 0.0, None)
        padded = np.where(active[:, None], padded, 0.0)
        return padded.astype(np.float32)

    X = {}
    for ch in RECHARGE_CHANNELS:
        # Keep rain and ETP in mm/week for bucket.bucket.
        X[f"rain_{ch}"] = _pad(np.asarray(routed[f"rain_{ch}"])[idx], has[ch], non_negative=True)
        X[f"ETP_{ch}"] = _pad(np.asarray(routed[f"ETP_{ch}"])[idx], has[ch], non_negative=True)

    X["pump_gw"] = _pad(np.asarray(routed["pump_gw"])[idx] / STRESS_SCALE["pump_gw"], has["pumping"], non_negative=True)
    X["pump_un"] = _pad(
        np.asarray(routed["pump_un"])[idx] / STRESS_SCALE["pump_un"],
        has["pumping_unattributed"],
        non_negative=True,
    )

    def _pad_declared(arr, active, total):
        """Declared part of a pumping stress: zero in the warm-up (nothing declared there), never above
        the padded total (the same facilities' volumes minus the imputed ones)."""
        arr = np.clip(np.nan_to_num(np.asarray(arr, dtype=np.float64), nan=0.0), 0.0, None)
        padded = np.concatenate([np.zeros((arr.shape[0], kernel_weeks - 1)), arr], axis=1)
        padded = np.where(active[:, None], padded, 0.0).astype(np.float32)
        return np.minimum(padded, total)

    X["pump_gw_decl"] = _pad_declared(
        np.asarray(routed["pump_gw_decl"])[idx] / STRESS_SCALE["pump_gw"], has["pumping"], X["pump_gw"]
    )
    X["pump_un_decl"] = _pad_declared(
        np.asarray(routed["pump_un_decl"])[idx] / STRESS_SCALE["pump_un"], has["pumping_unattributed"], X["pump_un"]
    )

    riv_raw = np.asarray(routed["river"])[idx] / STRESS_SCALE["river"]
    X["river_c"] = _pad(riv_raw, has["river_c"])
    X["river"] = _pad(riv_raw, has["river"])

    can_raw = np.asarray(routed["canal"])[idx] / STRESS_SCALE["canal"]
    X["canal_c"] = _pad(can_raw, has["canal_c"], non_negative=True)
    X["canal"] = _pad(can_raw, has["canal"], non_negative=True)

    head = piv("head").astype(np.float64)
    mu = piv("mu").astype(np.float64)
    sd = piv("sd").astype(np.float64)
    groups = sorted(P["group"].unique())
    group_of = np.array([groups.index(g) for g in P.drop_duplicates("code_bss")["group"]], dtype=np.int64)

    return {
        "codes": codes,
        "weeks": weeks,
        "X": X,
        "head": head,
        "mu": mu,
        "sd": sd,
        "split": split,
        "core": piv("core").astype(bool),
        "groups": groups,
        "group_of": group_of,
        "channel_mask": channel_mask,
        "river_c_mask": river_c_mask,
        "canal_c_mask": canal_c_mask,
    }


# ---------------------------------------------------------------------------
# Training, outputs, and replay
# ---------------------------------------------------------------------------

def flat_imputed_pumping(X, weeks, reliable_from=RELIABLE_PUMPING_FROM):
    """Training inputs in which every imputed facility-year is flat (plan v3 §3.6, amended 2026-11-28).

    For each pumping stress, the imputed part (the total minus its declared array, ``DECLARED_INPUT``) is
    replaced in every calendar year by its mean over that year's weeks in the array, the kernel's warm-up
    included. The routing weights are constant in time, so this equals spreading each imputed facility-year
    flat over its weeks before routing: an invented volume keeps its annual level (the imputation rules'
    back-fill means, constant from year to year over the training period) but loses its within-year shape,
    so it carries no timing and no year-to-year signal that could calibrate a pumping response. Declared
    volumes and every other input are unchanged, and so is each year's total. Without declared arrays (a
    synthetic world), the weeks before ``reliable_from`` count as imputed, as in ``declared_pumping``; with
    neither, every week counts as declared and nothing changes.

    Returns a new dict without the declared arrays: training then uses ordinary gradients
    (``training_forward`` treats every pumping volume as given). Why (the tuning of 2026-11-28): in the
    "hidden" mode the declared and imputed parts of a stress convolved with a long kernel are
    complementary ramps after 2012, and the gradient, which sees the declared ramp only, chased unbounded
    pumping gains (docs/notes/step16_v5.md, 2026-11-28).
    """
    weeks = pd.DatetimeIndex(weeks)
    out = {k: v for k, v in X.items() if k not in DECLARED_INPUT.values()}
    for ch, decl_key in DECLARED_INPUT.items():
        name = NON_RECHARGE_INPUT[ch]
        if name not in X:
            continue
        total = np.asarray(X[name], dtype=np.float64)
        n_hist = total.shape[-1] - len(weeks)
        if n_hist < 0:
            raise ValueError(f"{name} has fewer weeks ({total.shape[-1]}) than the model window ({len(weeks)})")
        history = weeks[0] - pd.to_timedelta(7 * np.arange(n_hist, 0, -1), unit="D")
        all_weeks = history.append(weeks)
        if decl_key in X:
            declared = np.asarray(X[decl_key], dtype=np.float64)
        elif reliable_from is not None:
            declared = total * np.asarray(all_weeks >= pd.Timestamp(reliable_from), dtype=np.float64)[None, :]
        else:
            continue
        imputed = total - declared
        years = all_weeks.year.to_numpy()
        flat = np.empty_like(imputed)
        for year in np.unique(years):
            cols = years == year
            flat[..., cols] = imputed[..., cols].mean(axis=-1, keepdims=True)
        out[name] = (declared + flat).astype(np.asarray(X[name]).dtype, copy=False)
    return out


def _optimiser_groups(net, weight_decay):
    """Apply AdamW weight decay only to encoder/residual linear weights; never to theta_group or delta."""
    decay_params = []
    no_decay_params = []
    for name, param in net.named_parameters():
        if not param.requires_grad:
            continue
        if name in ("theta_group", "delta") or name.endswith(".bias"):
            no_decay_params.append(param)
        else:
            decay_params.append(param)
    groups = []
    if decay_params:
        groups.append({"params": decay_params, "weight_decay": float(weight_decay)})
    if no_decay_params:
        groups.append({"params": no_decay_params, "weight_decay": 0.0})
    return groups


def train_seed(
    seed,
    data,
    graph_data,
    well_graph_idx=None,
    *,
    epochs=500,
    epochs_b=200,
    lr=1e-2,
    weight_decay=1e-4,
    lam_shape=0.1,
    lam_gain=0.01,
    lam_delta=0.1,
    lam_res=None,
    stage="B",
    signs="gate3",
    sign_ref="gate3",
    soft=None,
    soft_stresses=None,
    residual="none",
    kernel_weeks=KERNEL_WEEKS,
    hidden=32,
    heads=2,
    dropout=0.1,
    n_layers=2,
    bucket_smooth=0.0,
    init_sd=0.2,
    train_mask=None,
    keep_wells=None,
    reliable_from=RELIABLE_PUMPING_FROM,
    imputed_pumping="flat",
    encoder="gnn",
    recharge_channels="three",
    recharge_model="bucket",
    kernels="mixture",
    canal_sign="export",
    device=None,
    state_out=None,
    verbose=True,
    monitor=None,
):
    """Train one seed of ``HybridGNN`` for a fixed number of epochs (no early stopping).

    ``imputed_pumping`` (plan v3 §3.6, amended 2026-11-28): "flat" trains on ``flat_imputed_pumping``'s
    inputs with ordinary gradients; "hidden" keeps the values and detaches their imputed part (the
    design of 2026-11-26); "asis" keeps the dataset's values with ordinary gradients (no reliability
    rule, for ablation ladder rungs 2-4). Either way, the centres refreshed after training, the
    validation score and every saved output use the dataset's inputs (``data["X"]``) unchanged.
    ``monitor`` (diagnostics only, ``src.models.hgnn_diag``) is called after every optimiser step as
    ``monitor(phase, step, loss, net)``; it must not change the network or draw random numbers.

    With ``encoder="gnn"`` (default):
    Stage A: ``epochs`` epochs of every parameter except the per-well ``delta`` (absent), so the
    differences between wells must come from the static facts and the graph (plan v3 §3.5).
    Stage B is a refinement of stage A, as the review designed it (fixed 2026-11-26,
    ``docs/v5_bugs_to_fix.md`` item 4: the first version trained ``delta`` jointly from epoch 0,
    which lets per-well ``delta`` absorb the well differences and starve the encoder, the v4
    leave-wells-out failure): the same ``epochs`` epochs of stage A first, ``delta`` held at
    exactly 0 and kept out of the optimiser, then ``epochs_b`` epochs in which only ``delta``
    trains (group means, encoder and residual frozen, dropout off), with its ridge penalty. A
    held-out well's ``delta`` stays 0, so its parameters, contributions and predictions are
    exactly stage A's.

    With ``encoder="none"`` (ablation ladder rungs 2-5, plan v3 §4 and §9 item 3): no ``HeteroEncoder``;
    ``theta_i = theta_group(i) + delta_i`` trains jointly from epoch 0 for ``epochs + epochs_b``
    epochs with ridge ``lam_delta`` on ``delta`` (held-out wells keep ``delta = 0``).

    Returns ``(net, val_median_nse, epochs, loss_history)`` with ``net`` in ``eval()`` mode
    and ``net.centres`` refreshed on CPU from the observed forcing over every well's observed
    training weeks (including held-out wells in LWO); ``epochs`` counts both phases.
    """
    torch.manual_seed(seed)
    torch.set_num_threads(int(os.environ.get("PFE_THREADS", 4)))
    gen = torch.Generator().manual_seed(seed)

    dev = torch.device(device) if device is not None else torch.device("cuda" if torch.cuda.is_available() else "cpu")

    head, mu, sd, split, core = (data[k] for k in ("head", "mu", "sd", "split", "core"))
    sd_safe = np.maximum(sd, SD_FLOOR)
    N, T = head.shape

    if train_mask is None:
        train_mask = split == "train"
    if keep_wells is None:
        keep_wells = np.ones(N, dtype=bool)
    else:
        keep_wells = np.asarray(keep_wells, dtype=bool)

    # Loss mask: observed training weeks of training wells only (held-out wells never enter loss).
    obs_loss = np.isfinite(head) & train_mask & keep_wells[:, None]
    # Centring mask: observed training weeks of EVERY well (including held-out LWO wells, using
    # the same training period weeks that define mu_i, never reading any held-out head value).
    # Note: for R3 or refit, train_mask already encodes the time window on kept wells; reconstruct
    # the pure time mask across all wells from train_mask on any kept well (or split == "train").
    if keep_wells.any():
        time_mask = train_mask[np.argmax(keep_wells)]
        obs_centres = np.isfinite(head) & time_mask[None, :]
    else:
        obs_centres = np.isfinite(head) & (split == "train")

    y_np = np.nan_to_num(head - mu).astype(np.float32)
    wgt_np = obs_loss / np.maximum(obs_loss.sum(1, keepdims=True), 1) / sd_safe ** 2
    wgt_np = (wgt_np / max((obs_loss.sum(1) > 0).sum(), 1)).astype(np.float32)

    res_basis = R.seasonal_basis(data["weeks"], harmonics=RESIDUAL_HARMONICS) if residual == "bounded" else None
    res_bound = RESIDUAL_BOUND_SD * sd_safe[:, 0] if residual == "bounded" else None

    net = HybridGNN(
        graph_data=graph_data,
        group_of=data["group_of"],
        n_groups=len(data["groups"]),
        well_graph_idx=well_graph_idx,
        gain_scale=sd_safe[:, 0],
        channel_mask=data.get("channel_mask"),
        stage=stage,
        signs=signs,
        sign_ref=sign_ref,
        soft_stresses=soft_stresses,
        kernel_weeks=kernel_weeks,
        hidden=hidden,
        heads=heads,
        dropout=dropout,
        n_layers=n_layers,
        bucket_smooth=bucket_smooth,
        residual=residual,
        residual_basis=res_basis,
        residual_bound=res_bound,
        train_well_mask=keep_wells,
        init_sd=init_sd,
        generator=gen,
        encoder=encoder,
        recharge_channels=recharge_channels,
        recharge_model=recharge_model,
        kernels=kernels,
        canal_sign=canal_sign,
    ).to(dev)

    if imputed_pumping not in IMPUTED_PUMPING_MODES:
        raise ValueError(f"imputed_pumping must be one of {IMPUTED_PUMPING_MODES}, got {imputed_pumping!r}")
    X_t = {k: torch.from_numpy(np.asarray(v, dtype=np.float32)).to(dev) for k, v in data["X"].items()}
    if imputed_pumping == "flat":
        X_fit = {k: torch.from_numpy(np.asarray(v, dtype=np.float32)).to(dev)
                 for k, v in flat_imputed_pumping(data["X"], data["weeks"], reliable_from).items()}
    elif imputed_pumping == "asis":
        X_fit = {k: v for k, v in X_t.items() if k not in DECLARED_INPUT.values()}
    else:
        X_fit = X_t
    y_t = torch.from_numpy(y_np).to(dev)
    wgt_t = torch.from_numpy(wgt_np).to(dev)
    obs_centres_t = torch.from_numpy(obs_centres).to(dev)
    loss_mask_t = torch.from_numpy(train_mask & keep_wells[:, None]).to(dev)
    sd_t = torch.from_numpy(sd_safe[:, 0].astype(np.float32)).to(dev)

    if reliable_from is not None and imputed_pumping == "hidden":
        wk = pd.DatetimeIndex(data["weeks"])
        rel_np = np.asarray(wk >= pd.Timestamp(reliable_from), dtype=bool)
        reliable_t = torch.from_numpy(rel_np).to(dev)
    else:
        reliable_t = None   # "flat": X_fit has no declared arrays, so every pumping volume trains as given

    eff_lam_res = float(lam_shape) if lam_res is None else float(lam_res)

    def objective():
        pred, c, dev_raw, eff_delta = net.training_forward(X_fit, obs_centres_t, reliable_t)
        loss = (wgt_t * (pred - y_t) ** 2).sum()
        if lam_shape > 0:
            loss = loss + float(lam_shape) * net.shape_penalty(dev=dev_raw)
        if lam_gain > 0:
            loss = loss + float(lam_gain) * net.gain_penalty(dev=dev_raw)
        if net.delta is not None and lam_delta > 0:
            loss = loss + float(lam_delta) * net.delta_penalty(eff_delta=eff_delta)
        if soft:
            theta_cur = net.theta_group[net.group_of] + dev_raw
            loss = loss + float(soft) * net.soft_penalty(c, loss_mask_t, sd_t, theta=theta_cur)
        if residual == "bounded" and eff_lam_res > 0:
            loss = loss + eff_lam_res * net.residual_penalty()
        return loss

    def run_phase(n_epochs, trainable, phase):
        """AdamW with a cosine-annealed rate over ``n_epochs`` on the named parameters only."""
        for name, param in net.named_parameters():
            param.requires_grad_(trainable(name))
        opt = torch.optim.AdamW(_optimiser_groups(net, weight_decay), lr=float(lr))
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            opt, T_max=max(int(n_epochs), 1), eta_min=float(lr) * 1e-2
        )
        for _ in range(int(n_epochs)):
            loss = objective()
            opt.zero_grad()
            loss.backward()
            opt.step()
            scheduler.step()
            loss_history.append(float(loss.detach().cpu().item()))
            if monitor is not None:
                monitor(phase, len(loss_history), loss_history[-1], net)

    loss_history = []
    t0 = time.time()
    if encoder == "none":
        # No graph encoder: train group means and per-well delta jointly from epoch 0 for the full
        # budget (epochs + epochs_b), so every rung costs the same epochs as the main model.
        total_epochs = int(epochs) + int(epochs_b)
        net.train()
        run_phase(total_epochs, lambda name: True, "B")
        n_epochs = total_epochs
    else:
        # Stage A (alone, or as the first phase of stage B): delta, if present, stays exactly 0.
        net.train()
        run_phase(epochs, lambda name: name != "delta", "A")
        n_epochs = int(epochs)
        if stage == "B":
            # Stage B refinement: only delta trains; eval mode so the frozen encoder has no dropout noise.
            net.eval()
            run_phase(epochs_b, lambda name: name == "delta", "B")
            n_epochs += int(epochs_b)
    for param in net.parameters():
        param.requires_grad_(True)

    # Refresh centres in eval mode under observed forcing (no dropout) before saving/scoring.
    net.eval()
    net.estimate_centres(X_t, obs_centres_t)

    with torch.no_grad():
        pred_eval = net(X_t).detach().cpu().numpy()
    pz = (pred_eval / sd_safe).astype(np.float32)
    es_core = core & keep_wells[:, None]
    val_score = median_nse(pz, head, split, es_core, mu, sd_safe, head)

    net = net.to("cpu")
    if state_out is not None:
        state_out.update({k: v.detach().cpu().clone() for k, v in net.state_dict().items()})

    if verbose:
        last_loss = loss_history[-1] if loss_history else float("nan")
        print(
            f"    seed {seed}: epochs {n_epochs}, loss {last_loss:.4f}, "
            f"val median NSE {val_score:.3f} ({time.time() - t0:.0f}s)",
            flush=True,
        )
    return net, val_score, n_epochs, loss_history


def _merge_constrained_slot(c_df, p_df, constrained_name, free_name, mask, flag_col, *, kernels="mixture"):
    """Merge a ``<name>_c`` / ``<name>`` slot pair into one logical column in saved outputs."""
    mask = np.asarray(mask, dtype=bool)
    c_df = c_df.assign(**{free_name: c_df[free_name] + c_df[constrained_name]}).drop(
        columns=constrained_name
    )
    if kernels == "mixture":
        templates = (
            "gain_{}",
            "mean_fast_{}_wk",
            "n_fast_{}",
            "mean_slow_{}_wk",
            "n_slow_{}",
            "w_slow_{}",
            "impl_mean_lag_{}_wk",
            "impl_peak_lag_{}_wk",
            "centre_{}_m",
        )
    else:
        templates = (
            "gain_{}",
            "a_{}_wk",
            "n_{}",
            "mean_lag_{}_wk",
            "impl_mean_lag_{}_wk",
            "impl_peak_lag_{}_wk",
            "centre_{}_m",
        )
    for tmpl in templates:
        p_df[tmpl.format(free_name)] = np.where(
            mask, p_df[tmpl.format(constrained_name)], p_df[tmpl.format(free_name)]
        )
    p_df = p_df.drop(columns=[tmpl.format(constrained_name) for tmpl in templates])
    p_df[flag_col] = mask
    return c_df, p_df


def seed_outputs(net, data, graph_data=None):
    """Predictions in z, centred contributions (m), and per-well physical parameters.

    Each saved contribution column is ``c_ir(t) - m_ir`` (metres), so summing the saved
    contribution columns (plus ``residual`` when enabled) equals the predicted head anomaly
    ``y_hat_i(t)`` with no free intercept. Uncentred channel means ``m_ir`` are saved in
    ``params_seed_<k>.csv`` as ``centre_<channel>_m``.
    """
    net.eval()
    device = net.centres.device
    X_t = {k: torch.from_numpy(np.asarray(v, dtype=np.float32)).to(device) for k, v in data["X"].items()}
    with torch.no_grad():
        params = net.parameters_physical(graph_data)
        k_weights = net.kernels(params).cpu().numpy()                         # (N, R, K)
        c_raw = net.contributions(X_t, graph_data).cpu().numpy()              # (N, R, T)
        centres = net.centres.cpu().numpy()                                   # (N, R)
        c_centred = c_raw - centres[:, :, None]
        res = None if net.residual_mlp is None else net.residual(graph_data).cpu().numpy()
        out = c_centred.sum(axis=1)
        if res is not None:
            out = out + res

    pz = (out / np.maximum(data["sd"], SD_FLOOR)).astype(np.float32)
    idx = pd.MultiIndex.from_product(
        [data["codes"], pd.DatetimeIndex(data["weeks"])], names=["code_bss", "week"]
    )
    c_cols = {ch: c_centred[:, r].reshape(-1).astype(np.float32) for r, ch in enumerate(net.names)}
    if res is not None:
        c_cols["residual"] = res.reshape(-1).astype(np.float32)
    c_df = pd.DataFrame(c_cols, index=idx).reset_index()

    lags = np.arange(net.K, dtype=np.float64)
    impl_mean = (k_weights * lags).sum(axis=-1)
    impl_peak = k_weights.argmax(axis=-1)

    p_df = pd.DataFrame({
        "code_bss": data["codes"],
        "group": [data["groups"][g] for g in data["group_of"]],
    })
    gain = params.gain.cpu().numpy()
    if net.kernels_kind == "mixture":
        mean_fast = params.mean_fast.cpu().numpy()
        n_fast = params.n_fast.cpu().numpy()
        mean_slow = params.mean_slow.cpu().numpy()
        n_slow = params.n_slow.cpu().numpy()
        w_slow = params.w_slow.cpu().numpy()
        for r, ch in enumerate(net.names):
            p_df[f"gain_{ch}"] = gain[:, r]
            p_df[f"mean_fast_{ch}_wk"] = mean_fast[:, r]
            p_df[f"n_fast_{ch}"] = n_fast[:, r]
            p_df[f"mean_slow_{ch}_wk"] = mean_slow[:, r]
            p_df[f"n_slow_{ch}"] = n_slow[:, r]
            p_df[f"w_slow_{ch}"] = w_slow[:, r]
            p_df[f"impl_mean_lag_{ch}_wk"] = impl_mean[:, r]
            p_df[f"impl_peak_lag_{ch}_wk"] = impl_peak[:, r]
            p_df[f"centre_{ch}_m"] = centres[:, r]
    else:
        a_val = params.a.cpu().numpy()
        n_val = params.n.cpu().numpy()
        for r, ch in enumerate(net.names):
            p_df[f"gain_{ch}"] = gain[:, r]
            p_df[f"a_{ch}_wk"] = a_val[:, r]
            p_df[f"n_{ch}"] = n_val[:, r]
            p_df[f"mean_lag_{ch}_wk"] = a_val[:, r] * n_val[:, r]
            p_df[f"impl_mean_lag_{ch}_wk"] = impl_mean[:, r]
            p_df[f"impl_peak_lag_{ch}_wk"] = impl_peak[:, r]
            p_df[f"centre_{ch}_m"] = centres[:, r]

    if net.recharge_model == "bucket":
        s_max = params.s_max.cpu().numpy()
        kappa = params.kappa.cpu().numpy()
        beta = params.beta.cpu().numpy()
        for c_idx, rch in enumerate(RECHARGE_CHANNELS):
            p_df[f"s_max_{rch}_mm"] = s_max[:, c_idx]
            p_df[f"kappa_{rch}"] = kappa[:, c_idx]
            p_df[f"beta_{rch}"] = beta[:, c_idx]
    else:
        f_val = params.f.cpu().numpy()
        for c_idx, rch in enumerate(RECHARGE_CHANNELS):
            p_df[f"f_{rch}"] = f_val[:, c_idx]

    if res is not None:
        p_df["residual_bound_m"] = net.res_bound.cpu().numpy()

    river_mask = data.get("river_c_mask")
    if river_mask is None:
        river_mask = np.abs(np.asarray(data["X"]["river_c"])).sum(axis=1) > 0
    c_df, p_df = _merge_constrained_slot(
        c_df, p_df, "river_c", "river", river_mask, "river_constrained", kernels=net.kernels_kind
    )

    canal_mask = data.get("canal_c_mask")
    if canal_mask is None:
        canal_mask = np.abs(np.asarray(data["X"]["canal_c"])).sum(axis=1) > 0
    c_df, p_df = _merge_constrained_slot(
        c_df, p_df, "canal_c", "canal", canal_mask, "canal_constrained", kernels=net.kernels_kind
    )

    return pz, c_df, p_df


# ---------------------------------------------------------------------------
# CLI, preparation, and replay
# ---------------------------------------------------------------------------

def _arm_name(s):
    if s in FACT_ARMS:
        return s
    try:
        RT.parse_arm(s)
    except ValueError as err:
        raise argparse.ArgumentTypeError(f"{err} (or A, B: facts, no graph)") from err
    return s


def build_parser():
    """CLI argument parser mirroring ``src/models/response.py``."""
    ap = argparse.ArgumentParser(description="Hybrid-GNN v2 groundwater model (plan v3 §3)")
    ap.add_argument("--arm", type=_arm_name, default="D", help="graph arm: C, D, or control")
    ap.add_argument("--policy", default="main", help="KG export policy (default: main)")
    ap.add_argument("--regime", choices=list(REGIMES), default="R1", help="evaluation regime")
    ap.add_argument("--fold", type=int, default=None, help="leave-wells-out fold (0-4; regime R2)")
    ap.add_argument("--train-start", default=None, help="explicit R3 training start override")
    ap.add_argument("--run", default=None, help="results sub-folder name")
    ap.add_argument("--seeds", type=int, nargs="*", default=list(range(10)))
    ap.add_argument("--epochs", type=int, default=500,
                    help="fixed stage-A epochs (no early stopping); stage B runs them first")
    ap.add_argument("--epochs-b", type=int, default=200,
                    help="stage B: epochs of the delta-only refinement after the stage-A epochs (ignored in stage A)")
    ap.add_argument("--lr", type=float, default=1e-2)
    ap.add_argument("--weight-decay", type=float, default=1e-4)
    ap.add_argument("--lam-shape", type=float, default=0.1, help="penalty on kernel/bucket spread")
    ap.add_argument("--lam-gain", type=float, default=0.01, help="penalty on gain spread (< lam-shape)")
    ap.add_argument("--lam-delta", type=float, default=0.1, help="stage-B ridge on per-well delta")
    ap.add_argument("--lam-res", type=float, default=None, help="ridge on residual MLP (default: lam-shape)")
    ap.add_argument("--stage", choices=["A", "B"], default="B", help="A: delta=0; B: delta with ridge")
    ap.add_argument("--signs", choices=list(SIGN_SETS), default="gate3")
    ap.add_argument("--sign-ref", choices=["gate3", "structure"], default=None)
    ap.add_argument("--soft", type=float, default=None, help="RQ2 soft sign penalty weight")
    ap.add_argument("--soft-stresses", nargs="+", default=None, help="penalise only these free stresses")
    ap.add_argument("--residual", choices=["none", "bounded"], default="none")
    ap.add_argument("--pumping-reconstruction", type=int, choices=[1, 2, 3], default=1)
    ap.add_argument("--kernel-weeks", type=int, default=KERNEL_WEEKS)
    ap.add_argument("--hidden", type=int, default=32)
    ap.add_argument("--heads", type=int, default=2)
    ap.add_argument("--dropout", type=float, default=0.1)
    ap.add_argument("--n-layers", type=int, default=2)
    ap.add_argument("--bucket-smooth", type=float, default=0.0)
    ap.add_argument("--wells", nargs="*", default=None, help="subset of wells (code_bss)")
    ap.add_argument("--imputed-pumping", choices=list(IMPUTED_PUMPING_MODES), default="flat",
                    help="how imputed facility-years train (plan v3 §3.6, amended 2026-11-28): flat over each "
                         "year with ordinary gradients, hidden (values kept, gradients detached; pre-amendment), "
                         "or asis (dataset values with ordinary gradients, no reliability rule; rungs 2-4)")
    ap.add_argument("--encoder", choices=list(ENCODER_MODES), default="gnn",
                    help="parameter encoder (plan v3 §4): gnn (HeteroEncoder, default) or none (pooled delta "
                         "trained from epoch 0 for epochs + epochs_b, rungs 2-5)")
    ap.add_argument("--recharge-channels", choices=list(RECHARGE_CHANNEL_MODES), default="three",
                    help="active recharge channels (plan v3 §4): three (local/regional/leakage, default) or "
                         "local (regional and leakage masked off, rung 2)")
    ap.add_argument("--canal-series", choices=list(CANAL_SERIES_MODES), default="basin",
                    help="canal stress series (plan v3 §4): basin (per river basin, default) or plain (summed "
                         "plain-wide series for every canal edge, rung 2)")
    ap.add_argument("--recharge-model", choices=list(RECHARGE_MODEL_MODES), default="bucket",
                    help="recharge stress model (plan v3 §4): bucket (monotone soil bucket, default) or linear "
                         "(rain - f * ETP like response.py, rungs 2-3)")
    ap.add_argument("--kernels", choices=list(KERNEL_MODES), default="mixture",
                    help="response kernel family (plan v3 §4): mixture (fast + slow Gamma, default) or single "
                         "(one Gamma kernel with response.py bounds, rungs 2-3)")
    ap.add_argument("--irrigated-share", action="store_true", default=False,
                    help="append the CQ15 training-window per-well irrigated share to set B well facts "
                         "(plan v3 §1 & §5; off by default, never added to arm A)")
    ap.add_argument("--canal-sign", choices=list(CANAL_SIGN_MODES), default="export",
                    help="canal sign policy (plan v3 §2 & §5): export (constrain eligible canal edges >= 0, "
                         "default) or free (Gate 3 rule: every canal edge in the free slot)")
    ap.add_argument("--land-cover", choices=list(LAND_COVER_MODES), default="none",
                    help="land cover inside the recharge of arm D (plan v3 §9 item 18): none (default), own (the outcrop's "
                         "own cover) or shuffled (another surface's cover, permutation number = seed)")
    return ap


def _parser_defaults():
    ap = build_parser()
    return {
        a.dest: (list(a.default) if isinstance(a.default, list) else a.default)
        for a in ap._actions
        if a.dest != "help"
    }


def args_from_config(cfg):
    """Rebuild an ``argparse.Namespace`` from a saved ``config.json``."""
    defaults = _parser_defaults()
    # A config written before the amendment of 2026-11-28 has no imputed_pumping: it trained "hidden".
    defaults["imputed_pumping"] = "hidden"
    values = {k: (cfg[k] if k in cfg else v) for k, v in defaults.items()}
    return argparse.Namespace(**values)


def _canonicalize_args(args, error=None):
    """Validate CLI options and resolve regime, sign, and penalty settings."""
    def fail(msg):
        if error is not None:
            error(msg)
        raise ValueError(msg)

    if args.epochs < 1:
        fail("--epochs must be >= 1")
    if args.epochs_b < 0:
        fail("--epochs-b must be >= 0")
    for flag, val in (
        ("--lam-shape", args.lam_shape),
        ("--lam-gain", args.lam_gain),
        ("--lam-delta", args.lam_delta),
    ):
        if val < 0:
            fail(f"{flag} must be >= 0")

    regime = args.regime
    fold = args.fold
    train_start = args.train_start
    if fold is not None and regime == "R1":
        regime = "R2"
    if regime == "R2" and fold is None:
        fail("--regime R2 requires --fold 0..4")
    if regime != "R2" and fold is not None:
        fail(f"--fold cannot be combined with --regime {regime}")
    if regime == "R3_f25":
        train_start = train_start or R3_STARTS["f25"]
    elif regime == "R3_f50":
        train_start = train_start or R3_STARTS["f50"]
    refit = regime == "refit"

    if args.encoder not in ENCODER_MODES:
        fail(f"--encoder must be one of {ENCODER_MODES}, got {args.encoder!r}")
    if args.encoder == "none" and args.stage == "A":
        fail("--encoder none has no stage A (use default --stage B)")
    if args.recharge_channels not in RECHARGE_CHANNEL_MODES:
        fail(f"--recharge-channels must be one of {RECHARGE_CHANNEL_MODES}, got {args.recharge_channels!r}")
    if args.canal_series not in CANAL_SERIES_MODES:
        fail(f"--canal-series must be one of {CANAL_SERIES_MODES}, got {args.canal_series!r}")
    if args.recharge_model not in RECHARGE_MODEL_MODES:
        fail(f"--recharge-model must be one of {RECHARGE_MODEL_MODES}, got {args.recharge_model!r}")
    if args.kernels not in KERNEL_MODES:
        fail(f"--kernels must be one of {KERNEL_MODES}, got {args.kernels!r}")
    if args.canal_sign not in CANAL_SIGN_MODES:
        fail(f"--canal-sign must be one of {CANAL_SIGN_MODES}, got {args.canal_sign!r}")
    if args.land_cover not in LAND_COVER_MODES:
        fail(f"--land-cover must be one of {LAND_COVER_MODES}, got {args.land_cover!r}")
    if args.land_cover != "none" and (args.arm not in LAND_COVER_FILES or args.recharge_model != "bucket"):
        fail("--land-cover needs arm C or D and the soil bucket")
    if args.land_cover == "shuffled" and args.arm != "D":
        fail("--land-cover shuffled is a control of arm D")

    sign_ref = args.sign_ref or ("structure" if args.signs == "structure" else "gate3")
    soft_stresses = args.soft_stresses
    sign_map = _sign_map_for(args.signs, canal_sign=args.canal_sign)
    if soft_stresses is not None:
        if args.soft is None:
            fail("--soft-stresses needs --soft")
        unknown = sorted(set(soft_stresses) - set(CHANNELS))
        if unknown:
            fail(f"--soft-stresses: unknown channels {unknown}")
        built_in = [s for s in soft_stresses if sign_map[s] != 0.0]
        if built_in:
            fail(f"--soft-stresses {built_in} already have a built-in sign under --signs {args.signs}")
    elif args.soft is not None and args.signs != "none":
        fail("--soft needs --signs none (or --soft-stresses naming free channels)")

    run = args.run or f"hgnn_{args.arm}_stage{args.stage}"
    return {
        "run": run,
        "arm": args.arm,
        "policy": args.policy,
        "regime": regime,
        "fold": fold,
        "train_start": train_start,
        "refit": refit,
        "stage": args.stage,
        "signs": args.signs,
        "sign_ref": sign_ref,
        "soft": args.soft,
        "soft_stresses": soft_stresses,
        "residual": args.residual,
        "reconstruction": args.pumping_reconstruction,
        "only": args.wells,
        "encoder": args.encoder,
        "recharge_channels": args.recharge_channels,
        "canal_series": args.canal_series,
        "recharge_model": args.recharge_model,
        "kernels": args.kernels,
        "irrigated_share": bool(args.irrigated_share),
        "canal_sign": args.canal_sign,
        "land_cover": args.land_cover,
    }


def _export_dir(policy="main", dataset=DATASET):
    return PROCESSED / "kg" / f"export_{dataset}_{policy}"


def _build_graph_for_arm(arm, policy="main", train_start=None, dataset=DATASET, irrigated_share=False):
    """Build the static ``HeteroData`` for ``arm`` (including control arms from ``load_arm``)."""
    exp_dir = _export_dir(policy, dataset)
    if arm in FACT_ARMS:
        return build_well_graph(
            exp_dir,
            features=arm,
            train_start=train_start,
            policy=policy,
            irrigated_share=bool(irrigated_share and arm == "B"),
        )
    kind, draw = RT.parse_arm(arm)
    if draw is None and kind in ("C", "D"):
        return build_heterodata(
            exp_dir, arm, train_start=train_start, policy=policy, irrigated_share=irrigated_share
        )
    edges, _ = RT.load_arm(arm, policy, dataset)
    return build_heterodata(
        exp_dir,
        arm,
        tables={"edges": edges},
        train_start=train_start,
        policy=policy,
        irrigated_share=irrigated_share,
    )


def prepare(args, *, error=None, verbose=True):
    """Build inputs, static ``HeteroData``, masks, fingerprint, schema, and model kwargs."""
    def fail(msg):
        if error is not None:
            error(msg)
        raise ValueError(msg)

    full_args = args_from_config(vars(args))
    opt = _canonicalize_args(full_args, error=error)
    if opt["stage"] == "A":
        full_args.epochs_b = 0      # no refinement phase: keep stage-A configs independent of it
    config_args = _config_namespace(full_args)
    arm, policy = opt["arm"], opt["policy"]
    train_start = opt["train_start"]

    P = build_panel(train_start=train_start)
    P = P[P["mu"].notna()]
    if opt["only"] is not None:
        missing = sorted(set(opt["only"]) - set(P["code_bss"]))
        if missing:
            fail(f"unknown wells: {missing}")
        P = P[P["code_bss"].isin(opt["only"])]

    routed = routed_v5_inputs(
        "baseline" if arm in FACT_ARMS else arm,
        policy,
        reconstruction=opt["reconstruction"],
        canal_series=opt["canal_series"],
    )
    river_c = constrained_wells("river", policy=policy)
    canal_c = set() if opt["canal_sign"] == "free" else constrained_wells("canal", policy=policy)
    def arrays(inputs):
        return hybrid_arrays(
            P,
            inputs,
            kernel_weeks=full_args.kernel_weeks,
            river_c_wells=river_c,
            canal_c_wells=canal_c,
            recharge_channels=opt["recharge_channels"],
        )

    data_for = None
    if opt["land_cover"] == "own":
        routed = with_land_cover(routed, policy, arm=arm)
    data = arrays(routed)
    if opt["land_cover"] == "shuffled":
        # every seed has its own inputs: seed_data() builds them, and the shared copy holds none that could be used by mistake
        data["X"] = None

        def data_for(seed):
            shuffled = with_land_cover(routed, policy, draw=int(seed))
            return arrays(shuffled) | {"land_cover": shuffled["land_cover"]}

    graph_data, graph_index = _build_graph_for_arm(
        arm, policy=policy, train_start=train_start, irrigated_share=opt["irrigated_share"]
    )
    well_map = graph_index["well"]
    missing_graph = [c for c in data["codes"] if c not in well_map]
    if missing_graph:
        fail(f"wells missing from HeteroData graph: {missing_graph}")
    well_graph_idx = np.array([well_map[c] for c in data["codes"]], dtype=np.int64)

    train_mask, keep_wells = regime_masks(
        data["split"], data["weeks"], data["codes"], opt["fold"], train_start, refit=opt["refit"]
    )
    sd_safe = np.maximum(data["sd"], SD_FLOOR)
    res_basis = (
        R.seasonal_basis(data["weeks"], harmonics=RESIDUAL_HARMONICS)
        if opt["residual"] == "bounded"
        else None
    )
    res_bound = RESIDUAL_BOUND_SD * sd_safe[:, 0] if opt["residual"] == "bounded" else None

    inputs = (
        [f"rain_{ch}/1" for ch in RECHARGE_CHANNELS]
        + [f"ETP_{ch}/1" for ch in RECHARGE_CHANNELS]
        + [f"{k}/{STRESS_SCALE[k]:g}" for k in ("pump_gw", "pump_un", "river_c", "river", "canal_c", "canal")]
        + [f"{k}_decl/{STRESS_SCALE[k]:g}" for k in ("pump_gw", "pump_un")]
    )
    fp_extra = {
        "model": "hybrid_gnn_v2",
        "reliable_pumping_from": RELIABLE_PUMPING_FROM,
        "pumping_record_start": routed["pumping_record_start"],
        "pumping_declared": "facility-years not flagged imputed, from reliable_pumping_from",
        "well_facts": arm if arm in FACT_ARMS else "B",
        "message_passing": arm not in FACT_ARMS,
        "canal_mode": routed["canal_mode"],
        "river_constrained_wells": sorted(set(data["codes"]) & river_c),
        "canal_constrained_wells": sorted(set(data["codes"]) & canal_c),
    }
    if opt["land_cover"] != "none":
        inputs = [f"(1-F)*{x}" if x.startswith("rain_") else f"K*{x}" if x.startswith("ETP_") else x for x in inputs]
        fp_extra["land_cover_sha256_16"] = {
            f: hashlib.sha256((_export_dir(policy) / f).read_bytes()).hexdigest()[:16] for f in LAND_COVER_FILES[arm]}
        if opt["land_cover"] == "shuffled":
            from src.dataset import land_cover as LC
            fp_extra["land_cover_shuffle"] = [LC.SHUFFLE_SEED, LC.DONOR_KM]
    if routed.get("export"):
        fp_extra["export_release"] = routed["export"].get("release")
        if "export_sha256" in routed["export"]:
            fp_extra["export_sha256"] = routed["export"]["export_sha256"]
    graph_hash = hashlib.sha256(
        np.ascontiguousarray(graph_data["well"].x.numpy(), dtype=np.float32).tobytes()
    ).hexdigest()[:16]
    fp_extra["graph_well_x_sha256_16"] = graph_hash

    fingerprint = run_fingerprint(config_args, inputs, fp_extra)
    eff_signs = _sign_map_for(opt["signs"], canal_sign=opt["canal_sign"])
    eff_sign_ref = (
        _sign_map_for(opt["sign_ref"], canal_sign=opt["canal_sign"])
        if opt["sign_ref"] == "gate3"
        else SIGN_SETS[opt["sign_ref"]]
    )
    schema = {
        "model": "hybrid_gnn_v2",
        "nodes": data["codes"],
        "weeks": [str(data["weeks"][0])[:10], str(data["weeks"][-1])[:10]],
        "inputs": inputs,
        "channels": list(CHANNELS),
        "signs": {ch: eff_signs[ch] for ch in CHANNELS},
        "sign_ref": {ch: eff_sign_ref[ch] for ch in CHANNELS},
        "arm": arm,
        "policy": policy,
        "stage": opt["stage"],
        "regime": opt["regime"],
        "reliable_pumping_from": RELIABLE_PUMPING_FROM,
        "pumping_record_start": routed["pumping_record_start"],
        "epochs_b": full_args.epochs_b,
        "canal_mode": routed["canal_mode"],
        "well_canal_basin": routed["well_canal_basin"],
        "groups": data["groups"],
        "group_of": data["group_of"].tolist(),
        "kernel_weeks": full_args.kernel_weeks,
        "n_slow_min": N_SLOW_MIN,
        "residual": opt["residual"],
        "export": routed.get("export"),
    }
    for key, default in R4_OPTION_DEFAULTS.items():
        if opt[key] != default:
            schema[key] = opt[key]

    model_kwargs = {
        "group_of": data["group_of"],
        "n_groups": len(data["groups"]),
        "well_graph_idx": well_graph_idx,
        "gain_scale": sd_safe[:, 0],
        "channel_mask": data["channel_mask"],
        "stage": opt["stage"],
        "signs": opt["signs"],
        "sign_ref": opt["sign_ref"],
        "soft_stresses": opt["soft_stresses"],
        "kernel_weeks": full_args.kernel_weeks,
        "hidden": full_args.hidden,
        "heads": full_args.heads,
        "dropout": full_args.dropout,
        "n_layers": full_args.n_layers,
        "bucket_smooth": full_args.bucket_smooth,
        "residual": opt["residual"],
        "residual_basis": res_basis,
        "residual_bound": res_bound,
        "train_well_mask": keep_wells,
        "encoder": opt["encoder"],
        "recharge_channels": opt["recharge_channels"],
        "recharge_model": opt["recharge_model"],
        "kernels": opt["kernels"],
        "canal_sign": opt["canal_sign"],
    }

    if verbose:
        cov = {ch: int(data["channel_mask"][:, i].sum()) for i, ch in enumerate(CHANNELS)}
        print(
            f"HybridGNN arm {arm} ({policy}), stage {opt['stage']}, regime {opt['regime']}: "
            f"{len(data['codes'])} wells x {len(data['weeks'])} weeks; channel coverage {cov}",
            flush=True,
        )

    return opt | {
        "P": P,
        "routed": routed,
        "data": data,
        "data_for": data_for,
        "graph_data": graph_data,
        "graph_index": graph_index,
        "well_graph_idx": well_graph_idx,
        "train_mask": train_mask,
        "keep_wells": keep_wells,
        "inputs": inputs,
        "fp_extra": fp_extra,
        "fingerprint": fingerprint,
        "schema": schema,
        "config_args": config_args,
        "model_kwargs": model_kwargs,
    }


def seed_data(prep, seed):
    """The model inputs of one seed: the shared ones, or the seed's own under the shuffled land-cover control."""
    return prep["data"] if prep.get("data_for") is None else prep["data_for"](seed)


def _resolve_run_dir(run_dir):
    path = Path(run_dir)
    if (path / "config.json").is_file() or path.is_absolute():
        return path
    return RESULTS / run_dir


def replay(run_dir, seed, *, prep=None):
    """Rebuild a saved ``HybridGNN`` seed from ``config.json`` and ``seed_<seed>.pt``.

    Restores both model weights and the fixed ``centres`` buffer in ``eval()`` mode, and
    returns ``(net, data, graph_data)``.
    """
    folder = _resolve_run_dir(run_dir)
    cfg_path = folder / "config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Missing config.json in {folder}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if cfg.get("dataset") is not None and cfg["dataset"] != DATASET:
        raise ValueError(
            f"{folder}: saved for dataset {cfg['dataset']!r}, active PFE_DATASET is {DATASET!r}"
        )
    if prep is None:
        prep = prepare(args_from_config(cfg), verbose=False)

    net = HybridGNN(graph_data=prep["graph_data"], **prep["model_kwargs"])
    ckpt_path = folder / f"seed_{seed}.pt"
    if not ckpt_path.is_file():
        raise FileNotFoundError(f"Missing checkpoint {ckpt_path}")
    ckpt = load_checkpoint(ckpt_path)
    net.load_state_dict(ckpt["state_dict"], strict=True)
    net.eval()
    return net, seed_data(prep, seed), prep["graph_data"]


def _require_train_guard():
    if os.environ.get(ALLOW_TRAIN_ENV) != "1":
        raise SystemExit(
            f"Refusing to train HybridGNN without {ALLOW_TRAIN_ENV}=1 "
            "(training runs on Colab, not the laptop)."
        )


def main():
    ap = build_parser()
    args = ap.parse_args()
    _canonicalize_args(args, error=ap.error)
    _require_train_guard()

    prep = prepare(args, error=ap.error, verbose=True)
    P, graph_data = prep["P"], prep["graph_data"]
    run = prep["run"]
    fold = prep["fold"]
    out = RESULTS / run / (f"fold_{fold}" if fold is not None else "")
    out.mkdir(parents=True, exist_ok=True)

    fp = write_config(out, prep["config_args"], prep["inputs"], prep["fp_extra"])
    write_schema(out, prep["schema"])

    for s in args.seeds:
        path = out / f"seed_{s}.parquet"
        if cached_seed(path, fp):
            continue
        state = {}
        data = seed_data(prep, s)
        if "land_cover" in data:
            data["land_cover"].to_csv(out / f"land_cover_seed_{s}.csv", index=False)
        net, val_score, best_ep, _ = train_seed(
            s,
            data,
            graph_data,
            prep["well_graph_idx"],
            epochs=args.epochs,
            epochs_b=prep["config_args"].epochs_b,
            lr=args.lr,
            weight_decay=args.weight_decay,
            lam_shape=args.lam_shape,
            lam_gain=args.lam_gain,
            lam_delta=args.lam_delta,
            lam_res=args.lam_res,
            stage=prep["stage"],
            signs=prep["signs"],
            sign_ref=prep["sign_ref"],
            soft=prep["soft"],
            soft_stresses=prep["soft_stresses"],
            residual=prep["residual"],
            kernel_weeks=args.kernel_weeks,
            hidden=args.hidden,
            heads=args.heads,
            dropout=args.dropout,
            n_layers=args.n_layers,
            bucket_smooth=args.bucket_smooth,
            train_mask=prep["train_mask"],
            keep_wells=prep["keep_wells"],
            imputed_pumping=prep["config_args"].imputed_pumping,
            encoder=prep["encoder"],
            recharge_channels=prep["recharge_channels"],
            recharge_model=prep["recharge_model"],
            kernels=prep["kernels"],
            canal_sign=prep["canal_sign"],
            state_out=state,
            verbose=True,
        )
        pz, contrib, params = seed_outputs(net, data, graph_data)
        contrib.to_parquet(out / f"contrib_seed_{s}.parquet", index=False)
        params.to_csv(out / f"params_seed_{s}.csv", index=False)
        save_seed_model(out, s, state, val_score, best_ep, fp)
        save_seed(path, pz, data["codes"], data["weeks"], val_score, best_ep, fp)
        write_manifest(out, vars(prep["config_args"]) | {"fingerprint": fp}, [s])

    if fold is not None or os.environ.get(NO_SCORE_ENV) == "1":
        return

    pred, n = seed_mean_predictions(out, P.assign(sd=P["sd"].clip(lower=SD_FLOOR)), args.seeds)
    pred.to_parquet(out / "predictions.parquet", index=False)
    summary = evaluate_run(run)
    core_s = summary[(summary["group"] == "all core") & (summary["variant"] == "all")]
    print(f"== {run} ({n} seeds)")
    print(core_s[["split", "n_wells", "NSE", "skill", "KGE", "RMSE"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
