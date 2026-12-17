"""Model-agnostic XAI benchmark comparing Hybrid-GNN v2 and black-box Hetero-STGNN (plan v3 §6, R5.3).

    PFE_DATASET=v5 .venv/bin/python -m src.explain.xai_bench \\
        --hybrid hgnn_D --blackbox hstgnn_D --target 2020-06-01:2020-09-30 \\
        --well 10964X0119/NYLS-1 10906X0039/C2-1 --seeds all

Why this module exists (docs/analysis_plan_v3.md §6; docs/v5_plan.md R5.3)
---------------------------------------------------------------------------
To compare the explanations of the structured Hybrid-GNN v2 against its black-box competitor
(``HeteroSTGNN``) on equal footing, this module implements three quantitative checks:
1. **Deletion curves** (``deletion_curve``): model-agnostic curve that removes explanation units
   (report groups; for the black box also the top-20 driver nodes by ``|IG|``) in ranking order,
   records the fraction of total anomaly removed ``(h_orig - h_k) / (h_orig - h_all)`` (with a
   NaN guard when ``|h_orig - h_all|`` is near zero), and compares the trapezoidal area under the
   curve against 20 seeded random orders.
2. **Randomisation sanity check** (``randomise``, ``compare_attributions``; Adebayo et al. 2018,
   arXiv:1810.03292): explanations must respond to learned model weights. Compares trained
   attributions against (a) weight-shuffled copies (``mode="shuffle"``), (b) re-initialised
   copies (``mode="reinit"``), and optionally (c) a second run trained on a rewired graph (arm E),
   reporting Spearman rank correlation of ``|attribution|`` across ``(well, group)`` pairs, sign
   agreement, and mean absolute change in metres.
   - **Hybrid-GNN v2 parameter-encoder choice:** in ``src/models/hybrid_gnn.py``, ``HybridGNN``
     computes raw per-well parameters as ``theta = theta_group[group_of] + encoder(graph) + delta``.
     The parameter encoder is ``net.encoder`` (``HeteroEncoder``: ``in_proj``, ``convs`` = 2-layer
     ``HeteroConv(GATv2Conv)``, and ``head``). Shuffling or re-initialising ``net.encoder``
     destroys what the graph network learned from the knowledge graph while keeping the physical
     response layer and sign constraints intact. (Under ``average_forcing``, the fixed ``centres``
     buffer cancels algebraically in ``c(X) - c(X_ref)``.)
   - **1-element parameter note:** in ``HeteroSTGNN``, the final linear bias ``decoder.3.bias``
     has shape ``(1,)``. Pure entry permutation (``mode="shuffle"``) cannot change a 1-element
     tensor (there is only one permutation of length 1), and an additive scalar bias does not
     affect ``f(x) - f(ref)`` or IG gradients. Every multi-element non-constant tensor changes
     under ``shuffle``, and ``reinit`` calls each module's own ``reset_parameters()`` initialiser.
3. **Unified comparison table and CLI** (``benchmark``): combines fidelity+/− (Azzolin et al.
   2024, arXiv:2406.15156), deletion AUC vs random baseline, and randomisation similarities for
   both models into one DataFrame, writing CSV and plain-text tables under
   ``results/<dataset>/xai_bench_<start>_<end>/``.
   - **Shared groups vs ``pumping_indirect``:** the black box splits facility pumping per target
     well into ``pumping_attributed``, ``pumping_unattributed``, and ``pumping_indirect``
     (``blackbox.facility_groups_for_well``). Because the hybrid's pumping channels are direct
     only, ``pumping_indirect`` has no hybrid counterpart. The benchmark compares both models
     strictly on the report groups they share (``recharge``, ``pumping_attributed``,
     ``pumping_unattributed``, ``canal``, ``river``) across fidelity+/−, group-level deletion
     curves, and randomisation checks, and lists ``pumping_indirect`` (stated IG and intervened
     shift in metres) separately.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Mapping, Sequence
import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import torch
import torch.nn as nn

from src.config import DATASET, RESULTS_DIR, ROOT
from src.explain import blackbox as BB
from src.explain import contributions as C
from src.explain import faithfulness as FF
from src.models import response as R

DEFAULT_N_RANDOM = 20
DENOM_TOL_M = 1e-9

BENCHMARK_COLUMNS: tuple[str, ...] = (
    "model",
    "run",
    "code_bss",
    "top_group",
    "fidelity_plus_m",
    "fidelity_minus_m",
    "superposition_max_err_m",
    "deletion_auc",
    "deletion_auc_reason",
    "deletion_random_auc_mean",
    "deletion_random_auc_sd",
    "node_deletion_auc",
    "node_deletion_random_auc_mean",
    "node_deletion_random_auc_sd",
    "shuffle_spearman_abs",
    "shuffle_sign_agreement",
    "shuffle_mean_abs_change_m",
    "reinit_spearman_abs",
    "reinit_sign_agreement",
    "reinit_mean_abs_change_m",
    "rewired_spearman_abs",
    "rewired_sign_agreement",
    "rewired_mean_abs_change_m",
    "pumping_indirect_stated_m",
    "pumping_indirect_intervened_m",
)


# ---------------------------------------------------------------------------
# B1. Model-agnostic deletion curves + hybrid and black-box adapters
# ---------------------------------------------------------------------------

def _curve_for_order(
    order: Sequence,
    eval_subset: Callable[[frozenset], float],
    h_orig: float,
    denom: float,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Evaluate step heads, fraction removed, and trapezoidal AUC for one unit ordering."""
    m = len(order)
    x = np.linspace(0.0, 1.0, m + 1, dtype=np.float64)
    heads = np.empty(m + 1, dtype=np.float64)
    heads[0] = h_orig
    removed: set = set()
    for k, unit in enumerate(order, start=1):
        removed.add(unit)
        heads[k] = eval_subset(frozenset(removed))
    frac = (h_orig - heads) / denom
    auc = float(np.trapezoid(frac, x))
    return heads, frac, auc


def deletion_curve(
    ranking: Sequence,
    intervene: Callable[[Sequence], float],
    *,
    n_random: int = DEFAULT_N_RANDOM,
    seed: int = 0,
    denom_tol: float = DENOM_TOL_M,
) -> dict:
    """Compute a model-agnostic deletion curve and its seeded random-order AUC baseline.

    Parameters
    ----------
    ranking : sequence of hashable units
        Units ordered from most important to least important (e.g. report groups or
        ``(node_type, node_idx)`` pairs).
    intervene : callable(units_removed) -> float
        Returns the mean simulated head over the target window (metres) when every unit in
        ``units_removed`` is replaced by its reference value.
    n_random : int, default 20
        Number of random unit orderings evaluated for the baseline AUC.
    seed : int, default 0
        Seed for ``np.random.default_rng(seed)`` controlling the random orderings.
    denom_tol : float, default 1e-9
        Minimum ``|h_orig - h_all|`` required to normalise the curve; below this threshold
        the curve and AUCs are recorded as ``NaN`` with ``reason="near_zero_total_anomaly"``.
    """
    units = list(ranking)
    m = len(units)
    if m == 0:
        return {
            "ranking": [],
            "x": np.array([0.0], dtype=np.float64),
            "heads_m": np.array([float("nan")], dtype=np.float64),
            "frac_removed": np.array([float("nan")], dtype=np.float64),
            "h_orig_m": float("nan"),
            "h_all_m": float("nan"),
            "total_anomaly_m": float("nan"),
            "auc": float("nan"),
            "reason": "empty_ranking",
            "n_random": int(n_random),
            "random_aucs": [float("nan")] * int(n_random),
            "random_auc_mean": float("nan"),
            "random_auc_sd": float("nan"),
            "random_frac_removed": np.full((int(n_random), 1), np.nan, dtype=np.float64),
        }

    # Cache by frozenset of removed units so repeated subsets across random orders run once.
    cache: dict[frozenset, float] = {}

    def eval_subset(key: frozenset) -> float:
        if key not in cache:
            # Pass units in a deterministic order matching `units`.
            ordered = [u for u in units if u in key]
            cache[key] = float(intervene(ordered))
        return cache[key]

    h_orig = eval_subset(frozenset())
    h_all = eval_subset(frozenset(units))
    denom = h_orig - h_all
    x = np.linspace(0.0, 1.0, m + 1, dtype=np.float64)

    if not np.isfinite(denom) or abs(denom) <= float(denom_tol):
        heads = np.empty(m + 1, dtype=np.float64)
        heads[0] = h_orig
        rem: set = set()
        for k, u in enumerate(units, start=1):
            rem.add(u)
            heads[k] = eval_subset(frozenset(rem))
        return {
            "ranking": units,
            "x": x,
            "heads_m": heads,
            "frac_removed": np.full(m + 1, np.nan, dtype=np.float64),
            "h_orig_m": float(h_orig),
            "h_all_m": float(h_all),
            "total_anomaly_m": float(denom),
            "auc": float("nan"),
            "reason": "near_zero_total_anomaly",
            "n_random": int(n_random),
            "random_aucs": [float("nan")] * int(n_random),
            "random_auc_mean": float("nan"),
            "random_auc_sd": float("nan"),
            "random_frac_removed": np.full((int(n_random), m + 1), np.nan, dtype=np.float64),
        }

    heads, frac, auc = _curve_for_order(units, eval_subset, h_orig, denom)

    rng = np.random.default_rng(int(seed))
    rand_aucs: list[float] = []
    rand_fracs: list[np.ndarray] = []
    for _ in range(int(n_random)):
        perm_idx = rng.permutation(m)
        perm_order = [units[i] for i in perm_idx]
        _, r_frac, r_auc = _curve_for_order(perm_order, eval_subset, h_orig, denom)
        rand_aucs.append(r_auc)
        rand_fracs.append(r_frac)

    rand_arr = np.asarray(rand_aucs, dtype=np.float64)
    rand_mean = float(np.mean(rand_arr)) if len(rand_arr) else float("nan")
    rand_sd = float(np.std(rand_arr, ddof=1)) if len(rand_arr) > 1 else float("nan")
    rand_frac_arr = np.vstack(rand_fracs) if rand_fracs else np.empty((0, m + 1), dtype=np.float64)

    return {
        "ranking": units,
        "x": x,
        "heads_m": heads,
        "frac_removed": frac,
        "h_orig_m": float(h_orig),
        "h_all_m": float(h_all),
        "total_anomaly_m": float(denom),
        "auc": float(auc),
        "reason": "",
        "n_random": int(n_random),
        "random_aucs": rand_aucs,
        "random_auc_mean": rand_mean,
        "random_auc_sd": rand_sd,
        "random_frac_removed": rand_frac_arr,
    }


def _load_hybrid_seeds(
    run: str | Path,
    seeds: Iterable[int] | str | None = "all",
    *,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    prep: dict | None = None,
) -> dict:
    """Validate and replay a saved hybrid (Hybrid-GNN v2 or v4 ResponseModel) run's seeds."""
    run_dir = C._run_dir(run, dataset=dataset)
    if not run_dir.is_dir():
        raise FileNotFoundError(f"Hybrid run directory not found: {run_dir}")
    cfg_path = run_dir / "config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Missing config.json in {run_dir}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if BB.is_blackbox_config(cfg):
        raise ValueError(f"{run_dir}: expected a hybrid run, found black-box model='hetero_stgnn'")

    avail = FF._available_ckpt_seeds(run_dir)
    selected_seeds = BB.parse_seeds_arg(seeds, avail)
    is_v5 = C.is_hybrid_gnn_config(cfg)

    if is_v5:
        from src.models import hybrid_gnn as H

        if prep is None:
            prep = H.prepare(H.args_from_config(cfg), verbose=False)
        net_names = tuple(prep.get("names", H.CHANNELS))
        seed_models = {}
        graph_data = None
        for s in selected_seeds:
            net, _, gd = H.replay(run_dir, s, prep=prep)
            seed_models[s] = net
            graph_data = gd
    else:
        if prep is None:
            prep = R.prepare(R.args_from_config(cfg), verbose=False)
        net_names = tuple(prep["names"])
        seed_models = {}
        graph_data = None
        for s in selected_seeds:
            net, _ = R.replay(run_dir, s, prep=prep)
            seed_models[s] = net

    tr_win = C.training_window(cfg, dataset=dataset, dataset_dir=dataset_dir)
    return {
        "run_dir": run_dir,
        "config": cfg,
        "is_v5": is_v5,
        "prep": prep,
        "data": prep["data"],
        "graph_data": graph_data,
        "net_names": net_names,
        "seeds": selected_seeds,
        "seed_models": seed_models,
        "train_window": tr_win,
    }


def hybrid_deletion_curves(
    run: str | Path,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    *,
    seeds: Iterable[int] | str | None = "all",
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    train_window: tuple[str, str] | None = None,
    prep: dict | None = None,
    n_random: int = DEFAULT_N_RANDOM,
    seed: int = 0,
    loaded: dict | None = None,
    decomp: dict | None = None,
    groups: Iterable[str] | None = None,
) -> dict[str, dict]:
    """Deletion curves per well for a hybrid run (ranking = exact contributions; intervene = faithfulness)."""
    if loaded is None:
        loaded = _load_hybrid_seeds(run, seeds=seeds, dataset=dataset, dataset_dir=dataset_dir, prep=prep)
    run_dir = loaded["run_dir"]
    data = loaded["data"]
    graph_data = loaded["graph_data"]
    seed_models = loaded["seed_models"]
    selected_seeds = loaded["seeds"]
    is_v5 = loaded["is_v5"]
    tr_win = C._parse_window(train_window) if train_window is not None else loaded["train_window"]
    selected_wells = C._filter_wells(data["codes"], wells)

    if decomp is None:
        decomp = C.decompose(
            run_dir,
            target=target,
            reference="average_forcing",
            wells=selected_wells,
            dataset=dataset,
            dataset_dir=dataset_dir,
            train_window=(str(tr_win[0].date()), str(tr_win[1].date())),
            prep=loaded["prep"],
        )

    groups_df = C.load_groups()
    all_interv = FF.active_report_groups(loaded["net_names"], groups_df=groups_df)
    if groups is None:
        interv_groups = all_interv
    else:
        req = list(dict.fromkeys(str(g) for g in groups))
        bad = [g for g in req if g not in all_interv]
        if bad:
            raise ValueError(f"Unknown or inactive hybrid report group(s): {bad} (allowed: {all_interv})")
        interv_groups = req
    k_weeks = int(loaded["prep"]["model_kwargs"]["kernel_weeks"])
    X_ref = C.reference_inputs(data["X"], data["weeks"], k_weeks, tr_win)

    weeks = pd.DatetimeIndex(data["weeks"])
    t_start, t_end = C._parse_window(target)
    t_idx = np.where((weeks >= t_start) & (weeks <= t_end))[0]
    X_t = {k: torch.from_numpy(v) for k, v in data["X"].items()}

    # Precompute per-seed unperturbed window means (metres above mu -> add mu for absolute m NGF).
    mu_vec = np.asarray(data["mu"], dtype=np.float64)[:, 0] if np.asarray(data["mu"]).ndim == 2 else np.asarray(data["mu"], dtype=np.float64)
    code_to_idx = {c: i for i, c in enumerate(data["codes"])}
    base_means_by_seed: dict[int, np.ndarray] = {}
    for s in selected_seeds:
        net = seed_models[s]
        net.eval()
        with torch.no_grad():
            h_anom = (
                net(X_t, graph_data).cpu().numpy().astype(np.float64)
                if is_v5
                else net(X_t).numpy().astype(np.float64)
            )
        base_means_by_seed[s] = h_anom[:, t_idx].mean(axis=1)

    ps_rg = decomp["per_seed"]["by_report_group"]
    ps_rg = ps_rg[ps_rg["seed"].isin(selected_seeds) & ps_rg["report_group"].isin(interv_groups)]
    stated_mean = ps_rg.groupby(["code_bss", "report_group"])["value_m"].mean()

    # Cache each group subset's mean head shift over all selected wells at once:
    # intervene_model evaluates all wells in one forward pass, so sharing subsets across wells
    # avoids redundant passes while staying bit-for-bit identical per well.
    subset_deltas: dict[frozenset[str], pd.Series] = {}

    def _subset_mean_delta(units_removed: Sequence[str]) -> pd.Series:
        key = frozenset(units_removed)
        if key not in subset_deltas:
            stresses = FF.resolve_group_stresses(units_removed, loaded["net_names"], groups_df=groups_df)
            per_seed = [
                FF.intervene_model(
                    seed_models[s],
                    data,
                    stresses,
                    target,
                    X_ref=X_ref,
                    wells=selected_wells,
                    base_mean=base_means_by_seed[s],
                    graph_data=graph_data,
                ).to_numpy(dtype=np.float64)
                for s in selected_seeds
            ]
            mean_vec = np.mean(np.vstack(per_seed), axis=0)
            subset_deltas[key] = pd.Series(mean_vec, index=pd.Index(selected_wells, name="code_bss"))
        return subset_deltas[key]

    curves: dict[str, dict] = {}
    for w_i, code in enumerate(selected_wells):
        wi = code_to_idx[code]
        mu_w = float(mu_vec[wi])
        ranking = sorted(
            interv_groups,
            key=lambda g: (-abs(float(stated_mean.get((code, g), 0.0))), g),
        )
        base_head_w = mu_w + float(np.mean([base_means_by_seed[s][wi] for s in selected_seeds]))

        def make_intervene(well_code: str, base_h: float):
            def _intervene(units_removed: Sequence[str]) -> float:
                if not units_removed:
                    return base_h
                return base_h + float(_subset_mean_delta(units_removed).loc[well_code])

            return _intervene

        curves[code] = deletion_curve(
            ranking,
            make_intervene(code, base_head_w),
            n_random=n_random,
            seed=int(seed) + w_i,
        )
    return curves


def blackbox_deletion_curves(
    seed_models: Mapping[int, nn.Module],
    data: Mapping,
    graph_data,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    *,
    x_ref: Mapping[str, np.ndarray] | None = None,
    train_window: tuple[str | pd.Timestamp, str | pd.Timestamp] | None = None,
    dyn_cols: Mapping[str, Iterable[str]] | None = None,
    ig_by_seed: Mapping[int, dict] | None = None,
    level: str = "group",
    top_k_nodes: int = 20,
    n_steps: int = BB.DEFAULT_IG_STEPS,
    method: str = BB.DEFAULT_IG_METHOD,
    device: str | torch.device | None = None,
    crop_weeks: bool | str = "window",
    n_random: int = DEFAULT_N_RANDOM,
    seed: int = 0,
    group_map: Mapping[tuple[str, str], str] = BB.BLACKBOX_DRIVER_GROUPS,
    groups: Iterable[str] | None = None,
) -> dict[str, dict]:
    """Deletion curves per well for a black-box model (``level='group'`` or ``level='node'``)."""
    if level not in ("group", "node"):
        raise ValueError(f"level must be 'group' or 'node', got {level!r}")
    x_dyn = data["x_dyn"]
    cols_map = BB.infer_dynamic_cols(x_dyn, dyn_cols)
    all_interv = BB.active_blackbox_groups(cols_map, include_residual=False, group_map=group_map)
    if groups is None:
        interv_groups = all_interv
    else:
        req = list(dict.fromkeys(str(g) for g in groups))
        bad = [g for g in req if g not in all_interv]
        if bad:
            raise ValueError(f"Unknown or non-intervenable black-box group(s): {bad} (allowed: {all_interv})")
        interv_groups = req

    if x_ref is None:
        if train_window is None:
            raise ValueError("Provide either x_ref or train_window")
        x_ref = BB.reference_inputs(x_dyn, data["weeks"], train_window)

    t_idx, _ = BB._target_week_indices(data["weeks"], target)
    selected_wells = C._filter_wells(data["codes"], wells)
    selected_seeds = sorted(int(s) for s in seed_models)
    code_to_idx = {c: i for i, c in enumerate(data["codes"])}

    if ig_by_seed is None:
        ig_by_seed = {
            s: BB.integrated_gradients(
                seed_models[s],
                data,
                graph_data,
                target,
                wells=selected_wells,
                x_ref=x_ref,
                dyn_cols=cols_map,
                n_steps=n_steps,
                method=method,
                device=device,
                crop_weeks=crop_weeks,
                group_map=group_map,
            )
            for s in selected_seeds
        }

    # For HeteroSTGNN, precompute temporal encodings once per seed so repeated deletion subsets
    # run only the 2 spatial layers on target weeks (bit-for-bit identical, ~19x faster).
    can_spatial_cache = (
        graph_data is not None
        and all(isinstance(seed_models[s], BB.S.HeteroSTGNN) for s in selected_seeds)
    )
    spatial_caches: dict[int, BB.SpatialNodeInterventionCache] | None = None
    if can_spatial_cache:
        spatial_caches = {
            s: BB.SpatialNodeInterventionCache(
                seed_models[s],
                data,
                graph_data,
                t_idx,
                x_ref,
                device=device,
                crop_weeks=crop_weeks,
            )
            for s in selected_seeds
        }
        base_means_by_seed = {s: spatial_caches[s].base_means_m for s in selected_seeds}
    else:
        base_means_by_seed = {
            s: BB._predict_window_means_m(
                seed_models[s], x_dyn, data, graph_data, t_idx, device=device, crop_weeks=crop_weeks
            )
            for s in selected_seeds
        }

    curves: dict[str, dict] = {}
    if level == "group":
        g_df = pd.concat([ig_by_seed[s]["by_group"] for s in selected_seeds], ignore_index=True)
        g_mean = g_df.groupby(["code_bss", "report_group"])["attr_m"].mean()

        # Check whether every intervenable group covers full dynamic columns of its node type(s)
        # so the cached spatial node evaluator applies directly to group subsets too.
        use_group_cache = False
        uses_pump_split = any(
            group_map.get((str(nt), str(col))) == BB.PUMPING_MARKER
            for nt, cols in cols_map.items()
            for col in cols
        )
        non_pump_group_nodes: dict[str, list[tuple[str, int]]] = {}
        if spatial_caches is not None:
            all_full = True
            for g in interv_groups:
                pairs = BB.columns_for_group(g, cols_map, group_map=group_map)
                by_nt_cols: dict[str, set[int]] = {}
                for nt, j in pairs:
                    by_nt_cols.setdefault(nt, set()).add(j)
                if not by_nt_cols or not all(len(js) == len(cols_map[nt]) for nt, js in by_nt_cols.items()):
                    all_full = False
                    break
                if not (uses_pump_split and g in BB.PUMPING_REPORT_GROUPS):
                    non_pump_group_nodes[g] = [
                        (nt, i) for nt in by_nt_cols for i in range(int(x_dyn[nt].shape[0]))
                    ]
            use_group_cache = all_full

        first_net = seed_models[selected_seeds[0]]
        for w_i, code in enumerate(selected_wells):
            wi = code_to_idx[code]
            base_h = float(np.mean([base_means_by_seed[s][wi] for s in selected_seeds]))
            ranking = sorted(
                interv_groups,
                key=lambda g: (-abs(float(g_mean.get((code, g), 0.0))), g),
            )

            if use_group_cache and spatial_caches is not None:
                g_w_idx = BB._well_graph_index(first_net, graph_data, data, wi)
                fac_by_grp = BB.facility_indices_by_group(graph_data, g_w_idx) if uses_pump_split else {}
                well_grp_nodes: dict[str, list[tuple[str, int]]] = {}
                for g in interv_groups:
                    if uses_pump_split and g in BB.PUMPING_REPORT_GROUPS:
                        well_grp_nodes[g] = [("facility", i) for i in fac_by_grp[g]]
                    else:
                        well_grp_nodes[g] = non_pump_group_nodes[g]

                def make_grp_intervene_fast(well_i: int, bh: float, grp_nodes: dict[str, list[tuple[str, int]]]):
                    def _intervene(units_removed: Sequence[str]) -> float:
                        if not units_removed:
                            return bh
                        nodes = [n for g in units_removed for n in grp_nodes[g]]
                        if not nodes:
                            return bh
                        means = [float(spatial_caches[s].predict_means_m(nodes)[well_i]) for s in selected_seeds]
                        return float(np.mean(means))

                    return _intervene

                curves[code] = deletion_curve(
                    ranking,
                    make_grp_intervene_fast(wi, base_h, well_grp_nodes),
                    n_random=n_random,
                    seed=int(seed) + w_i,
                )
            else:
                def make_grp_intervene(well_code: str, bh: float):
                    def _intervene(units_removed: Sequence[str]) -> float:
                        if not units_removed:
                            return bh
                        deltas = [
                            float(
                                BB.intervene_blackbox(
                                    seed_models[s],
                                    data,
                                    graph_data,
                                    units_removed,
                                    target,
                                    x_ref=x_ref,
                                    wells=[well_code],
                                    dyn_cols=cols_map,
                                    base_mean=base_means_by_seed[s],
                                    device=device,
                                    crop_weeks=crop_weeks,
                                    group_map=group_map,
                                ).loc[well_code]
                            )
                            for s in selected_seeds
                        ]
                        return bh + float(np.mean(deltas))

                    return _intervene

                curves[code] = deletion_curve(
                    ranking,
                    make_grp_intervene(code, base_h),
                    n_random=n_random,
                    seed=int(seed) + w_i,
                )
    else:
        n_df = pd.concat([ig_by_seed[s]["by_node"] for s in selected_seeds], ignore_index=True)
        # Keep non-residual driver nodes only (exclude well calendar nodes).
        n_df = n_df[n_df["report_group"] != "residual"]
        n_mean = (
            n_df.groupby(["code_bss", "node_type", "node_idx"], sort=False)["attr_m"]
            .mean()
            .reset_index()
        )
        for w_i, code in enumerate(selected_wells):
            wi = code_to_idx[code]
            base_h = float(np.mean([base_means_by_seed[s][wi] for s in selected_seeds]))
            sub = n_mean[n_mean["code_bss"] == code].copy()
            sub["abs_attr"] = sub["attr_m"].abs()
            sub = sub.sort_values(
                ["abs_attr", "node_type", "node_idx"], ascending=[False, True, True], kind="mergesort"
            ).head(int(top_k_nodes))
            ranking = [(str(r.node_type), int(r.node_idx)) for r in sub.itertuples(index=False)]

            if spatial_caches is not None:
                def make_node_intervene_fast(well_i: int, bh: float):
                    def _intervene(units_removed: Sequence[tuple[str, int]]) -> float:
                        if not units_removed:
                            return bh
                        means = [
                            float(spatial_caches[s].predict_means_m(units_removed)[well_i])
                            for s in selected_seeds
                        ]
                        return float(np.mean(means))

                    return _intervene

                curves[code] = deletion_curve(
                    ranking,
                    make_node_intervene_fast(wi, base_h),
                    n_random=n_random,
                    seed=int(seed) + w_i,
                )
            else:
                def make_node_intervene(well_code: str, bh: float):
                    def _intervene(units_removed: Sequence[tuple[str, int]]) -> float:
                        if not units_removed:
                            return bh
                        deltas = [
                            float(
                                BB.intervene_blackbox_nodes(
                                    seed_models[s],
                                    data,
                                    graph_data,
                                    units_removed,
                                    target,
                                    x_ref=x_ref,
                                    wells=[well_code],
                                    base_mean=base_means_by_seed[s],
                                    device=device,
                                    crop_weeks=crop_weeks,
                                ).loc[well_code]
                            )
                            for s in selected_seeds
                        ]
                        return bh + float(np.mean(deltas))

                    return _intervene

                curves[code] = deletion_curve(
                    ranking,
                    make_node_intervene(code, base_h),
                    n_random=n_random,
                    seed=int(seed) + w_i,
                )

    return curves


# ---------------------------------------------------------------------------
# B2. Randomisation sanity check (Adebayo et al. 2018, arXiv:1810.03292)
# ---------------------------------------------------------------------------

def _resolve_target_params_and_modules(
    net: nn.Module,
    module_names: Iterable[str] | None,
) -> tuple[list[tuple[str, nn.Parameter]], list[nn.Module]]:
    """Select parameter tensors and submodules covered by ``module_names`` (or all if ``None``)."""
    if module_names is None:
        return list(net.named_parameters()), list(net.modules())

    names_list = [str(m) for m in module_names]
    all_mods = dict(net.named_modules())
    all_params = dict(net.named_parameters())

    selected_mods: list[nn.Module] = []
    selected_params: list[tuple[str, nn.Parameter]] = []
    seen_p: set[int] = set()

    for name in names_list:
        if name in all_mods:
            mod = all_mods[name]
            if mod is None:
                raise ValueError(f"Target module {name!r} is None on {type(net).__name__}")
            selected_mods.extend(mod.modules())
            for pname, p in mod.named_parameters():
                full = f"{name}.{pname}" if pname else name
                if id(p) not in seen_p:
                    seen_p.add(id(p))
                    selected_params.append((full, p))
        elif name in all_params:
            p = all_params[name]
            if id(p) not in seen_p:
                seen_p.add(id(p))
                selected_params.append((name, p))
        else:
            raise ValueError(f"Module or parameter {name!r} not found on {type(net).__name__}")
    return selected_params, selected_mods


def randomise(
    net: nn.Module,
    mode: str = "shuffle",
    seed: int = 0,
    *,
    module_names: Iterable[str] | None = None,
) -> nn.Module:
    """Return a deep copy of ``net`` with parameter tensors permuted (``shuffle``) or re-initialised (``reinit``).

    The original ``net`` is never modified. When ``module_names`` is provided (e.g.
    ``("encoder",)`` for ``HybridGNN``), only parameters inside those modules are randomised.
    """
    if mode not in ("shuffle", "reinit"):
        raise ValueError(f"mode must be 'shuffle' or 'reinit', got {mode!r}")

    out = copy.deepcopy(net)
    target_params, target_mods = _resolve_target_params_and_modules(out, module_names)

    with torch.no_grad():
        if mode == "shuffle":
            gen = torch.Generator(device="cpu").manual_seed(int(seed))
            for _, p in target_params:
                flat = p.data.reshape(-1)
                n = flat.numel()
                if n <= 1:
                    continue
                is_const = bool(torch.all(flat == flat[0]).item())
                perm = torch.randperm(n, generator=gen)
                shuffled = flat[perm.to(flat.device)]
                if not is_const and torch.equal(shuffled, flat):
                    # Avoid the low-probability identity permutation on small non-constant tensors.
                    diff_idx = torch.nonzero(flat != flat[0], as_tuple=False).reshape(-1)
                    j = int(diff_idx[0].item())
                    shuffled = flat.clone()
                    shuffled[0], shuffled[j] = flat[j].clone(), flat[0].clone()
                p.data.copy_(shuffled.reshape(p.shape))
        else:
            # Re-initialise every module via its own initialiser under a forked seeded RNG.
            devices = list({p.device.index for _, p in target_params if p.is_cuda})
            reset_param_ids: set[int] = set()
            with torch.random.fork_rng(devices=devices):
                torch.manual_seed(int(seed))
                if torch.cuda.is_available():
                    torch.cuda.manual_seed_all(int(seed))
                # Leaf-first order ensures child layers (Linear, Conv1d, GraphConv, GATv2Conv)
                # reset via their own initialisers before any parent container overrides them.
                for mod in reversed(target_mods):
                    fn = getattr(mod, "reset_parameters", None)
                    if callable(fn):
                        fn()
                        for p in mod.parameters(recurse=False):
                            reset_param_ids.add(id(p))
                # Re-initialise any standalone nn.Parameter directly attached to a module without reset_parameters.
                for _, p in target_params:
                    if id(p) not in reset_param_ids:
                        std = float(p.data.std().item()) if p.numel() > 1 else 0.1
                        scale = std if (np.isfinite(std) and std > 1e-3) else 0.1
                        p.data.normal_(0.0, scale)
    return out


def compare_attributions(
    attr_a: pd.DataFrame,
    attr_b: pd.DataFrame,
    *,
    value_col: str = "attr_m",
    exclude_residual: bool = True,
    groups: Iterable[str] | None = None,
) -> dict:
    """Compare two ``(code_bss, report_group)`` attribution tables (Adebayo et al. 2018).

    Returns ``spearman_abs`` (Spearman rank correlation of ``|attribution|`` across ``(well, group)``
    pairs), ``sign_agreement`` (share of pairs with identical ``np.sign``), ``mean_abs_change_m``
    (mean ``|a - b|`` in metres), ``n_pairs``, and ``spearman_reason``.
    """
    a_df = attr_a[["code_bss", "report_group", value_col]].copy()
    b_df = attr_b[["code_bss", "report_group", value_col]].copy()
    if exclude_residual:
        a_df = a_df[a_df["report_group"] != "residual"]
        b_df = b_df[b_df["report_group"] != "residual"]
    if groups is not None:
        keep = set(str(g) for g in groups)
        a_df = a_df[a_df["report_group"].isin(keep)]
        b_df = b_df[b_df["report_group"].isin(keep)]

    merged = a_df.merge(
        b_df,
        on=["code_bss", "report_group"],
        how="outer",
        suffixes=("_a", "_b"),
        indicator=True,
    )
    if (merged["_merge"] != "both").any():
        counts = merged["_merge"].value_counts().to_dict()
        raise ValueError(f"Mismatched (code_bss, report_group) pairs between attribution tables: {counts}")

    a = merged[f"{value_col}_a"].to_numpy(dtype=np.float64)
    b = merged[f"{value_col}_b"].to_numpy(dtype=np.float64)
    n = len(a)
    if n == 0:
        return {
            "spearman_abs": float("nan"),
            "sign_agreement": float("nan"),
            "mean_abs_change_m": float("nan"),
            "n_pairs": 0,
            "spearman_reason": "no_pairs",
        }

    abs_a, abs_b = np.abs(a), np.abs(b)
    if n < 2:
        rho, reason = float("nan"), "fewer_than_two_pairs"
    elif np.all(abs_a == abs_a[0]) or np.all(abs_b == abs_b[0]):
        rho, reason = float("nan"), "constant_input"
    else:
        res = spearmanr(abs_a, abs_b)
        rho = float(res.statistic)
        reason = "" if np.isfinite(rho) else "undefined"

    return {
        "spearman_abs": rho,
        "sign_agreement": float(np.mean(np.sign(a) == np.sign(b))),
        "mean_abs_change_m": float(np.mean(np.abs(a - b))),
        "n_pairs": int(n),
        "spearman_reason": reason,
    }


def _hybrid_average_forcing_group_attrs(
    seed_models: Mapping[int, nn.Module],
    data: Mapping,
    graph_data,
    X_ref: Mapping[str, np.ndarray],
    target: str | tuple[str, str],
    wells: list[str],
    *,
    is_v5: bool,
    groups_df: pd.DataFrame,
) -> pd.DataFrame:
    """Compute seed-mean ``average_forcing`` report-group contributions (m) directly from models.

    Because ``centres`` cancels algebraically in ``(c_orig - m) - (c_ref - m) = c_orig - c_ref``,
    this works identically for both trained and weight-randomised hybrid networks.
    """
    weeks = pd.DatetimeIndex(data["weeks"])
    t_start, t_end = C._parse_window(target)
    t_idx = np.where((weeks >= t_start) & (weeks <= t_end))[0]
    code_to_idx = {c: i for i, c in enumerate(data["codes"])}
    stress_to_rg = dict(zip(groups_df["stress"], groups_df["report_group"]))

    X_t = {k: torch.from_numpy(v) for k, v in data["X"].items()}
    X_ref_t = {k: torch.from_numpy(v) for k, v in X_ref.items()}

    rows: list[dict] = []
    for s, net in sorted(seed_models.items()):
        net.eval()
        with torch.no_grad():
            if is_v5:
                c_orig = net.contributions(X_t, graph_data).cpu().numpy().astype(np.float64)
                c_ref = net.contributions(X_ref_t, graph_data).cpu().numpy().astype(np.float64)
            else:
                c_orig = net.contributions(X_t).numpy().astype(np.float64)
                c_ref = net.contributions(X_ref_t).numpy().astype(np.float64)
        diff = (c_orig - c_ref)[:, :, t_idx].mean(axis=2)  # (N, R)
        for code in wells:
            wi = code_to_idx[code]
            rg_sum: dict[str, float] = {}
            for r_i, sname in enumerate(net.names):
                logical = FF._logical_stress(sname)
                rg = stress_to_rg[logical]
                rg_sum[rg] = rg_sum.get(rg, 0.0) + float(diff[wi, r_i])
            for rg, val in rg_sum.items():
                rows.append({"seed": int(s), "code_bss": code, "report_group": rg, "attr_m": val})

    df = pd.DataFrame(rows)
    return df.groupby(["code_bss", "report_group"], sort=True)["attr_m"].mean().reset_index()


def hybrid_randomisation_check(
    run: str | Path,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    *,
    seeds: Iterable[int] | str | None = "all",
    mode: str = "shuffle",
    rand_seed: int = 0,
    target_modules: Iterable[str] | None = ("encoder",),
    rewired_run: str | Path | None = None,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    train_window: tuple[str, str] | None = None,
    prep: dict | None = None,
    rewired_prep: dict | None = None,
    loaded: dict | None = None,
    groups: Iterable[str] | None = None,
) -> dict:
    """Adebayo randomisation sanity check for Hybrid-GNN v2 (shuffling/reiniting ``net.encoder``).

    Optionally also compares ``run`` (arm D) against ``rewired_run`` (arm E) on the same wells
    and window.
    """
    if loaded is None:
        loaded = _load_hybrid_seeds(run, seeds=seeds, dataset=dataset, dataset_dir=dataset_dir, prep=prep)
    data = loaded["data"]
    graph_data = loaded["graph_data"]
    seed_models = loaded["seed_models"]
    is_v5 = loaded["is_v5"]
    tr_win = C._parse_window(train_window) if train_window is not None else loaded["train_window"]
    selected_wells = C._filter_wells(data["codes"], wells)
    groups_df = C.load_groups()
    k_weeks = int(loaded["prep"]["model_kwargs"]["kernel_weeks"])
    X_ref = C.reference_inputs(data["X"], data["weeks"], k_weeks, tr_win)

    trained_df = _hybrid_average_forcing_group_attrs(
        seed_models, data, graph_data, X_ref, target, selected_wells, is_v5=is_v5, groups_df=groups_df
    )
    rand_models = {
        s: randomise(net, mode=mode, seed=int(rand_seed) + int(s), module_names=target_modules)
        for s, net in seed_models.items()
    }
    rand_df = _hybrid_average_forcing_group_attrs(
        rand_models, data, graph_data, X_ref, target, selected_wells, is_v5=is_v5, groups_df=groups_df
    )
    sim_rand = compare_attributions(
        trained_df, rand_df, value_col="attr_m", exclude_residual=True, groups=groups
    )

    sim_rewired = None
    if rewired_run is not None:
        rew_loaded = _load_hybrid_seeds(
            rewired_run, seeds=seeds, dataset=dataset, dataset_dir=dataset_dir, prep=rewired_prep
        )
        rew_k = int(rew_loaded["prep"]["model_kwargs"]["kernel_weeks"])
        rew_tr = C._parse_window(train_window) if train_window is not None else rew_loaded["train_window"]
        rew_X_ref = C.reference_inputs(rew_loaded["data"]["X"], rew_loaded["data"]["weeks"], rew_k, rew_tr)
        rew_df = _hybrid_average_forcing_group_attrs(
            rew_loaded["seed_models"],
            rew_loaded["data"],
            rew_loaded["graph_data"],
            rew_X_ref,
            target,
            selected_wells,
            is_v5=rew_loaded["is_v5"],
            groups_df=groups_df,
        )
        sim_rewired = compare_attributions(
            trained_df, rew_df, value_col="attr_m", exclude_residual=True, groups=groups
        )

    return {
        "mode": mode,
        "target_modules": tuple(target_modules) if target_modules is not None else None,
        "groups": tuple(groups) if groups is not None else None,
        "trained": trained_df,
        "randomised": rand_df,
        "trained_vs_randomised": sim_rand,
        "trained_vs_rewired": sim_rewired,
    }


def blackbox_randomisation_check(
    seed_models: Mapping[int, nn.Module],
    data: Mapping,
    graph_data,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    *,
    x_ref: Mapping[str, np.ndarray] | None = None,
    train_window: tuple[str | pd.Timestamp, str | pd.Timestamp] | None = None,
    dyn_cols: Mapping[str, Iterable[str]] | None = None,
    mode: str = "shuffle",
    rand_seed: int = 0,
    ig_trained_by_seed: Mapping[int, dict] | None = None,
    rewired_run: str | Path | None = None,
    rewired_prep: dict | None = None,
    rewired_seeds: Iterable[int] | str | None = "all",
    n_steps: int = BB.DEFAULT_IG_STEPS,
    method: str = BB.DEFAULT_IG_METHOD,
    device: str | torch.device | None = None,
    crop_weeks: bool | str = "window",
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    group_map: Mapping[tuple[str, str], str] = BB.BLACKBOX_DRIVER_GROUPS,
    groups: Iterable[str] | None = None,
) -> dict:
    """Adebayo randomisation sanity check for the black-box ``HeteroSTGNN`` (full parameter randomisation)."""
    x_dyn = data["x_dyn"]
    cols_map = BB.infer_dynamic_cols(x_dyn, dyn_cols)
    if x_ref is None:
        if train_window is None:
            raise ValueError("Provide either x_ref or train_window")
        x_ref = BB.reference_inputs(x_dyn, data["weeks"], train_window)

    selected_wells = C._filter_wells(data["codes"], wells)
    selected_seeds = sorted(int(s) for s in seed_models)

    def _mean_ig(models: Mapping[int, nn.Module], cached: Mapping[int, dict] | None = None) -> pd.DataFrame:
        parts = []
        for s in sorted(models):
            if cached is not None and s in cached:
                res = cached[s]
            else:
                res = BB.integrated_gradients(
                    models[s],
                    data,
                    graph_data,
                    target,
                    wells=selected_wells,
                    x_ref=x_ref,
                    dyn_cols=cols_map,
                    n_steps=n_steps,
                    method=method,
                    device=device,
                    crop_weeks=crop_weeks,
                    group_map=group_map,
                )
            parts.append(res["by_group"])
        return pd.concat(parts, ignore_index=True).groupby(["code_bss", "report_group"], sort=True)["attr_m"].mean().reset_index()

    trained_df = _mean_ig(seed_models, cached=ig_trained_by_seed)
    rand_models = {
        s: randomise(seed_models[s], mode=mode, seed=int(rand_seed) + int(s))
        for s in selected_seeds
    }
    rand_df = _mean_ig(rand_models)
    sim_rand = compare_attributions(
        trained_df, rand_df, value_col="attr_m", exclude_residual=True, groups=groups
    )

    sim_rewired = None
    if rewired_run is not None:
        rew_loaded = BB.load_blackbox_run(
            rewired_run,
            seeds=rewired_seeds,
            dataset=dataset,
            dataset_dir=dataset_dir,
            prep=rewired_prep,
            device=device,
        )
        rew_tr = C._parse_window(train_window) if train_window is not None else rew_loaded["train_window"]
        rew_ref = BB.reference_inputs(rew_loaded["data"]["x_dyn"], rew_loaded["data"]["weeks"], rew_tr)
        rew_parts = []
        for s, net in sorted(rew_loaded["seed_models"].items()):
            res = BB.integrated_gradients(
                net,
                rew_loaded["data"],
                rew_loaded["graph_data"],
                target,
                wells=selected_wells,
                x_ref=rew_ref,
                n_steps=n_steps,
                method=method,
                device=device,
                crop_weeks=crop_weeks,
                group_map=group_map,
            )
            rew_parts.append(res["by_group"])
        rew_df = (
            pd.concat(rew_parts, ignore_index=True)
            .groupby(["code_bss", "report_group"], sort=True)["attr_m"]
            .mean()
            .reset_index()
        )
        sim_rewired = compare_attributions(
            trained_df, rew_df, value_col="attr_m", exclude_residual=True, groups=groups
        )

    return {
        "mode": mode,
        "groups": tuple(groups) if groups is not None else None,
        "trained": trained_df,
        "randomised": rand_df,
        "trained_vs_randomised": sim_rand,
        "trained_vs_rewired": sim_rewired,
    }


# ---------------------------------------------------------------------------
# B3. Unified benchmark table and CLI
# ---------------------------------------------------------------------------

def benchmark(
    hybrid_run: str | Path,
    blackbox_run: str | Path,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    seeds: Iterable[int] | str | None = "all",
    *,
    rewired_hybrid_run: str | Path | None = None,
    rewired_blackbox_run: str | Path | None = None,
    n_steps: int = BB.DEFAULT_IG_STEPS,
    method: str = BB.DEFAULT_IG_METHOD,
    top_k_nodes: int = 20,
    n_random: int = DEFAULT_N_RANDOM,
    seed: int = 0,
    device: str | torch.device | None = None,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    train_window: tuple[str, str] | None = None,
    hybrid_prep: dict | None = None,
    blackbox_prep: dict | None = None,
    rewired_hybrid_prep: dict | None = None,
    rewired_blackbox_prep: dict | None = None,
    crop_weeks: bool | str = "window",
) -> pd.DataFrame:
    """Compare Hybrid-GNN v2 and black-box Hetero-STGNN explanations into one benchmark DataFrame.

    Refuses with a clear ``FileNotFoundError`` / ``ValueError`` if either run folder is missing
    (for example before the black-box runs exist in R4) or has the wrong model type.
    """
    # Validate both run folders up front with clear messages before any compute.
    h_dir = C._run_dir(hybrid_run, dataset=dataset)
    if not h_dir.is_dir() or not (h_dir / "config.json").is_file():
        raise FileNotFoundError(
            f"Hybrid run folder missing or incomplete: {h_dir} (pass an existing Hybrid-GNN v2 / response run)"
        )
    bb_dir = C._run_dir(blackbox_run, dataset=dataset)
    if not bb_dir.is_dir() or not (bb_dir / "config.json").is_file():
        raise FileNotFoundError(
            f"Black-box run folder missing or incomplete: {bb_dir} "
            "(fit Hetero-STGNN in R4 before running the XAI benchmark)"
        )
    BB.validate_blackbox_run(bb_dir, dataset=dataset)

    h_loaded = _load_hybrid_seeds(h_dir, seeds=seeds, dataset=dataset, dataset_dir=dataset_dir, prep=hybrid_prep)
    bb_loaded = BB.load_blackbox_run(
        bb_dir, seeds=seeds, dataset=dataset, dataset_dir=dataset_dir, prep=blackbox_prep, device=device
    )

    h_wells = C._filter_wells(h_loaded["data"]["codes"], wells)
    bb_wells = C._filter_wells(bb_loaded["data"]["codes"], wells)
    selected_wells = [w for w in h_wells if w in set(bb_wells)]
    if not selected_wells:
        raise ValueError("No common wells between the hybrid and black-box runs")

    h_tr = C._parse_window(train_window) if train_window is not None else h_loaded["train_window"]
    bb_tr = C._parse_window(train_window) if train_window is not None else bb_loaded["train_window"]
    tr_arg_h = (str(h_tr[0].date()), str(h_tr[1].date()))
    tr_arg_bb = (str(bb_tr[0].date()), str(bb_tr[1].date()))

    # Compare the two models strictly on the intervenable report groups they share
    # (pumping_indirect has no hybrid counterpart and is reported separately).
    groups_df = C.load_groups()
    h_interv_groups = FF.active_report_groups(h_loaded["net_names"], groups_df=groups_df)
    bb_cols_map = BB.infer_dynamic_cols(bb_loaded["data"]["x_dyn"])
    bb_all_interv = BB.active_blackbox_groups(bb_cols_map, include_residual=False)
    shared_groups = [g for g in h_interv_groups if g in set(bb_all_interv)]
    if not shared_groups:
        raise ValueError(
            f"No shared intervenable report groups between hybrid ({h_interv_groups}) "
            f"and black box ({bb_all_interv})"
        )

    # --- Hybrid metrics (on shared groups) ---
    h_fid = FF.fidelity(
        h_dir,
        target=target,
        wells=selected_wells,
        seeds=h_loaded["seeds"],
        reference="average_forcing",
        dataset=dataset,
        dataset_dir=dataset_dir,
        train_window=tr_arg_h,
        prep=h_loaded["prep"],
    )
    h_del = hybrid_deletion_curves(
        h_dir,
        target=target,
        wells=selected_wells,
        seeds=h_loaded["seeds"],
        dataset=dataset,
        dataset_dir=dataset_dir,
        train_window=tr_arg_h,
        n_random=n_random,
        seed=seed,
        loaded=h_loaded,
        groups=shared_groups,
    )
    h_target_mods = ("encoder",) if getattr(next(iter(h_loaded["seed_models"].values())), "encoder", None) is not None else None
    h_shuf = hybrid_randomisation_check(
        h_dir,
        target=target,
        wells=selected_wells,
        seeds=h_loaded["seeds"],
        mode="shuffle",
        rand_seed=seed,
        target_modules=h_target_mods,
        rewired_run=rewired_hybrid_run,
        dataset=dataset,
        dataset_dir=dataset_dir,
        train_window=tr_arg_h,
        rewired_prep=rewired_hybrid_prep,
        loaded=h_loaded,
        groups=shared_groups,
    )
    h_reinit = hybrid_randomisation_check(
        h_dir,
        target=target,
        wells=selected_wells,
        seeds=h_loaded["seeds"],
        mode="reinit",
        rand_seed=seed,
        target_modules=h_target_mods,
        dataset=dataset,
        dataset_dir=dataset_dir,
        train_window=tr_arg_h,
        loaded=h_loaded,
        groups=shared_groups,
    )

    # --- Black-box metrics (shared groups + separate pumping_indirect) ---
    bb_x_ref = BB.reference_inputs(bb_loaded["data"]["x_dyn"], bb_loaded["data"]["weeks"], bb_tr)
    bb_fid = BB.fidelity_blackbox_models(
        bb_loaded["seed_models"],
        bb_loaded["data"],
        bb_loaded["graph_data"],
        target=target,
        wells=selected_wells,
        x_ref=bb_x_ref,
        n_steps=n_steps,
        method=method,
        device=device,
        crop_weeks=crop_weeks,
        groups=shared_groups,
    )
    # Report black-box-only pumping_indirect separately (IG stated_m and node-subset intervention).
    ind_stated_by_well: dict[str, float] = {c: float("nan") for c in selected_wells}
    ind_interv_by_well: dict[str, float] = {c: float("nan") for c in selected_wells}
    if "pumping_indirect" in bb_all_interv:
        brg = bb_fid["by_report_group"]
        ind_sub = brg[brg["report_group"] == "pumping_indirect"].set_index("code_bss")
        for code in selected_wells:
            if code in ind_sub.index:
                ind_stated_by_well[code] = float(ind_sub.loc[code, "stated_m"])
        ind_per_seed = []
        for s in bb_loaded["seeds"]:
            d_ind = BB.intervene_blackbox(
                bb_loaded["seed_models"][s],
                bb_loaded["data"],
                bb_loaded["graph_data"],
                "pumping_indirect",
                target,
                x_ref=bb_x_ref,
                wells=selected_wells,
                dyn_cols=bb_cols_map,
                device=device,
                crop_weeks=crop_weeks,
            )
            ind_per_seed.append(-d_ind)
        ind_mean = pd.concat(ind_per_seed, axis=1).mean(axis=1)
        for code in selected_wells:
            ind_interv_by_well[code] = float(ind_mean.loc[code])

    bb_del_grp = blackbox_deletion_curves(
        bb_loaded["seed_models"],
        bb_loaded["data"],
        bb_loaded["graph_data"],
        target=target,
        wells=selected_wells,
        x_ref=bb_x_ref,
        ig_by_seed=bb_fid["ig"],
        level="group",
        device=device,
        crop_weeks=crop_weeks,
        n_random=n_random,
        seed=seed,
        groups=shared_groups,
    )
    bb_del_node = blackbox_deletion_curves(
        bb_loaded["seed_models"],
        bb_loaded["data"],
        bb_loaded["graph_data"],
        target=target,
        wells=selected_wells,
        x_ref=bb_x_ref,
        ig_by_seed=bb_fid["ig"],
        level="node",
        top_k_nodes=top_k_nodes,
        device=device,
        crop_weeks=crop_weeks,
        n_random=n_random,
        seed=seed,
    )
    bb_shuf = blackbox_randomisation_check(
        bb_loaded["seed_models"],
        bb_loaded["data"],
        bb_loaded["graph_data"],
        target=target,
        wells=selected_wells,
        x_ref=bb_x_ref,
        mode="shuffle",
        rand_seed=seed,
        ig_trained_by_seed=bb_fid["ig"],
        rewired_run=rewired_blackbox_run,
        rewired_prep=rewired_blackbox_prep,
        rewired_seeds=seeds,
        n_steps=n_steps,
        method=method,
        device=device,
        crop_weeks=crop_weeks,
        dataset=dataset,
        dataset_dir=dataset_dir,
        train_window=tr_arg_bb,
        groups=shared_groups,
    )
    bb_reinit = blackbox_randomisation_check(
        bb_loaded["seed_models"],
        bb_loaded["data"],
        bb_loaded["graph_data"],
        target=target,
        wells=selected_wells,
        x_ref=bb_x_ref,
        mode="reinit",
        rand_seed=seed,
        ig_trained_by_seed=bb_fid["ig"],
        n_steps=n_steps,
        method=method,
        device=device,
        crop_weeks=crop_weeks,
        dataset=dataset,
        dataset_dir=dataset_dir,
        train_window=tr_arg_bb,
        groups=shared_groups,
    )

    def _sim_fields(sim: dict | None, prefix: str) -> dict:
        if sim is None:
            return {
                f"{prefix}_spearman_abs": float("nan"),
                f"{prefix}_sign_agreement": float("nan"),
                f"{prefix}_mean_abs_change_m": float("nan"),
            }
        return {
            f"{prefix}_spearman_abs": float(sim["spearman_abs"]),
            f"{prefix}_sign_agreement": float(sim["sign_agreement"]),
            f"{prefix}_mean_abs_change_m": float(sim["mean_abs_change_m"]),
        }

    rows: list[dict] = []
    h_bw = h_fid["by_well"].set_index("code_bss")
    for code in selected_wells:
        r = h_bw.loc[code]
        d = h_del[code]
        rows.append(
            {
                "model": "hybrid",
                "run": h_dir.name,
                "code_bss": code,
                "top_group": str(r["top_group"]),
                "fidelity_plus_m": float(r["fidelity_plus_m"]),
                "fidelity_minus_m": float(r["fidelity_minus_m"]),
                "superposition_max_err_m": float(r["superposition_max_err_m"]),
                "deletion_auc": float(d["auc"]),
                "deletion_auc_reason": str(d["reason"]),
                "deletion_random_auc_mean": float(d["random_auc_mean"]),
                "deletion_random_auc_sd": float(d["random_auc_sd"]),
                "node_deletion_auc": float("nan"),
                "node_deletion_random_auc_mean": float("nan"),
                "node_deletion_random_auc_sd": float("nan"),
                **_sim_fields(h_shuf["trained_vs_randomised"], "shuffle"),
                **_sim_fields(h_reinit["trained_vs_randomised"], "reinit"),
                **_sim_fields(h_shuf["trained_vs_rewired"], "rewired"),
                "pumping_indirect_stated_m": float("nan"),
                "pumping_indirect_intervened_m": float("nan"),
            }
        )

    bb_bw = bb_fid["by_well"].set_index("code_bss")
    for code in selected_wells:
        r = bb_bw.loc[code]
        dg = bb_del_grp[code]
        dn = bb_del_node[code]
        rows.append(
            {
                "model": "blackbox",
                "run": bb_dir.name,
                "code_bss": code,
                "top_group": str(r["top_group"]),
                "fidelity_plus_m": float(r["fidelity_plus_m"]),
                "fidelity_minus_m": float(r["fidelity_minus_m"]),
                "superposition_max_err_m": float(r["superposition_max_err_m"]),
                "deletion_auc": float(dg["auc"]),
                "deletion_auc_reason": str(dg["reason"]),
                "deletion_random_auc_mean": float(dg["random_auc_mean"]),
                "deletion_random_auc_sd": float(dg["random_auc_sd"]),
                "node_deletion_auc": float(dn["auc"]),
                "node_deletion_random_auc_mean": float(dn["random_auc_mean"]),
                "node_deletion_random_auc_sd": float(dn["random_auc_sd"]),
                **_sim_fields(bb_shuf["trained_vs_randomised"], "shuffle"),
                **_sim_fields(bb_reinit["trained_vs_randomised"], "reinit"),
                **_sim_fields(bb_shuf["trained_vs_rewired"], "rewired"),
                "pumping_indirect_stated_m": ind_stated_by_well[code],
                "pumping_indirect_intervened_m": ind_interv_by_well[code],
            }
        )

    out = pd.DataFrame(rows, columns=list(BENCHMARK_COLUMNS))
    out.attrs["shared_groups"] = tuple(shared_groups)
    return out


def format_benchmark(df: pd.DataFrame) -> str:
    """Format the comparison DataFrame as a readable plain-text table (shared groups + pumping_indirect)."""
    shared = df.attrs.get("shared_groups")
    header = (
        f"Shared-group comparison ({', '.join(shared)}):"
        if shared
        else "Shared-group comparison (report groups shared by hybrid and black box):"
    )
    view = df[
        [
            "model",
            "code_bss",
            "top_group",
            "fidelity_plus_m",
            "fidelity_minus_m",
            "superposition_max_err_m",
            "deletion_auc",
            "deletion_random_auc_mean",
            "node_deletion_auc",
            "shuffle_spearman_abs",
            "shuffle_sign_agreement",
            "shuffle_mean_abs_change_m",
        ]
    ].copy()
    lines = [header, view.to_string(index=False, float_format=lambda x: f"{x:.4f}")]

    if {"pumping_indirect_stated_m", "pumping_indirect_intervened_m"}.issubset(df.columns):
        bb_ind = df[df["model"] == "blackbox"][
            ["run", "code_bss", "pumping_indirect_stated_m", "pumping_indirect_intervened_m"]
        ].copy()
        if not bb_ind.empty:
            bb_ind["pumping_indirect_diff_m"] = (
                bb_ind["pumping_indirect_stated_m"] - bb_ind["pumping_indirect_intervened_m"]
            )
            lines.extend(
                [
                    "",
                    (
                        "Black-box-only group — pumping_indirect "
                        f"({BB.PUMPING_INDIRECT_LABELS['label_en']}; no hybrid counterpart):"
                    ),
                    bb_ind.to_string(index=False, float_format=lambda x: f"{x:.4f}"),
                ]
            )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="XAI benchmark comparing Hybrid-GNN v2 against black-box Hetero-STGNN (plan v3 §6)."
    )
    ap.add_argument("--hybrid", required=True, help="Hybrid-GNN v2 run name or path.")
    ap.add_argument("--blackbox", required=True, help="Black-box Hetero-STGNN run name or path.")
    ap.add_argument("--target", required=True, help="Inclusive target window 'YYYY-MM-DD:YYYY-MM-DD'.")
    ap.add_argument("--well", nargs="+", action="extend", default=None, help="Well codes (code_bss) to evaluate.")
    ap.add_argument("--seeds", default="all", help="Seeds: 'all' or comma-separated list like '0,1'.")
    ap.add_argument("--rewired-hybrid", default=None, help="Optional rewired-graph (arm E) hybrid run.")
    ap.add_argument("--rewired-blackbox", default=None, help="Optional rewired-graph (arm E) black-box run.")
    ap.add_argument("--steps", type=int, default=BB.DEFAULT_IG_STEPS, help=f"IG steps (default: {BB.DEFAULT_IG_STEPS}).")
    ap.add_argument("--top-k-nodes", type=int, default=20, help="Top-k driver nodes for black-box deletion curves.")
    ap.add_argument("--n-random", type=int, default=DEFAULT_N_RANDOM, help=f"Random orders for deletion baseline (default: {DEFAULT_N_RANDOM}).")
    ap.add_argument("--seed", type=int, default=0, help="Random seed for deletion baselines and randomisation.")
    ap.add_argument("--device", default="cpu", choices=["cpu", "cuda"], help="Device for black-box evaluation.")
    ap.add_argument("--dataset", default=DATASET, help=f"Dataset version (default: {DATASET}).")
    ap.add_argument("--out", default=None, help="Output directory (default: results/<dataset>/xai_bench_<start>_<end>/).")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    t_start, t_end = C._parse_window(args.target)
    try:
        df = benchmark(
            args.hybrid,
            args.blackbox,
            target=args.target,
            wells=args.well,
            seeds=args.seeds,
            rewired_hybrid_run=args.rewired_hybrid,
            rewired_blackbox_run=args.rewired_blackbox,
            n_steps=args.steps,
            top_k_nodes=args.top_k_nodes,
            n_random=args.n_random,
            seed=args.seed,
            device=args.device,
            dataset=args.dataset,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc

    if args.out is not None:
        out_dir = Path(args.out)
    elif args.dataset == DATASET:
        out_dir = RESULTS_DIR / f"xai_bench_{t_start.date()}_{t_end.date()}"
    else:
        out_dir = ROOT / "results" / args.dataset / f"xai_bench_{t_start.date()}_{t_end.date()}"
    out_dir.mkdir(parents=True, exist_ok=True)

    csv_path = out_dir / "benchmark.csv"
    txt_path = out_dir / "benchmark.txt"
    df.to_csv(csv_path, index=False)
    text = format_benchmark(df)
    txt_path.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nWrote {csv_path} and {txt_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
