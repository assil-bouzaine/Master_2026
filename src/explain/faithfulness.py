"""Input-space intervention faithfulness tests for the hybrid response model (Phase 5).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v4 .venv/bin/python -m src.explain.faithfulness \\
        resp_pooled_l001 --target 2024-06-01:2024-09-30 --well 10964X0119/NYLS-1 10906X0039/C2-1

Why this module exists (docs/analysis_plan.md §12; docs/notes/step15_explanations.md)
------------------------------------------------------------------------------------
Faithfulness asks whether a plausible intervention in **input space** agrees with the stated
explanation: replace the inputs of a driver group over the full kernel memory
``[target_start - kernel_weeks + 1, target_end]`` with their training-period seasonal level
(never zeroed inputs), run the saved model forward, and measure how much the mean simulated head
over the target window moves.

For this linear, time-invariant response model:
- **Superposition** is exact up to float precision (``<= 1e-6 m``): the sum of single-group
  removal effects equals the effect of replacing all input groups with their reference at once.
- **Under the default ``"average_forcing"`` reference** (input space, T50): every input is set
  to its training seasonal mean over the whole record, so ``stated_m - intervened_m == 0`` up to
  float precision (``<= 1e-6 m``) by construction. Testing it still guards against code bugs and
  gives the exact baseline against which the black-box faithfulness tests are compared.
- **Under the ``"training_seasonal"`` sensitivity** (output space, T46): output-space averaging
  averages lagged inputs over shifted windows ``[train_start - j, train_end - j]`` (picking up
  pre-training years 2000-2004, pre-2000 padding, and 53-week ISO years), creating a documented
  gap for long-memory stresses (e.g. NYLS-1 recharge). ``fidelity()`` reports this sensitivity as
  a second table alongside the default ``average_forcing`` check.
- **Fidelity+ and Fidelity-** adapt Azzolin et al. (arXiv:2406.15156) to regression with
  plausible interventions:
  - ``fidelity+`` = ``|Delta head when the largest-|stated| group is removed|`` (necessity);
  - ``fidelity-`` = ``|total anomaly - anomaly with only that group kept|``
    = ``|Delta head when every other group is set to its reference|`` (sufficiency).

Sign conventions
----------------
- ``intervene(..., mode="remove" | "keep_only")`` returns the **counterfactual head shift**
  ``mean(h_intervened) - mean(h_orig)`` over the target window (metres): e.g., restoring dry
  rainfall back to its seasonal reference raises the simulated head (positive shift).
- In ``fidelity()``, the **intervention effect** attributed to a group is ``-Delta_remove``
  = ``mean(h_orig) - mean(h_removed)`` (metres), which shares the exact sign convention of
  ``contributions.decompose()`` (e.g., drought lowers the head -> negative stated and negative
  effect). The comparison column is ``diff_m = stated_m - intervened_m``.
- The seasonal ``residual`` has no inputs and is never intervened on.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd
import torch

from src.config import DATASET
from src.explain.contributions import (
    GROUPS_PATH,
    _filter_wells,
    _padded_weeks,
    _parse_window,
    _run_dir,
    decompose,
    is_hybrid_gnn_config,
    load_groups,
    reference_inputs,
    training_window,
)
from src.models import response as R

SUPERPOSITION_TOL_M = 1e-6
FAITHFULNESS_TOL_M = 1e-6
_CKPT_RE = re.compile(r"^seed_(\d+)\.pt$")

_HGNN_STRESS_INPUTS: dict[str, tuple[str, ...]] = {
    "recharge_local": ("rain_recharge_local", "ETP_recharge_local"),
    "recharge_regional": ("rain_recharge_regional", "ETP_recharge_regional"),
    "recharge_leakage": ("rain_recharge_leakage", "ETP_recharge_leakage"),
    "pumping": ("pump_gw",),
    "pumping_unattributed": ("pump_un",),
    "river_c": ("river_c",),
    "river": ("river",),
    "canal_c": ("canal_c",),
    "canal": ("canal",),
}


def _logical_stress(model_stress: str) -> str:
    """Map internal model stress slots (``river_c``, ``canal_c``) to saved stress names."""
    if model_stress == "river_c":
        return "river"
    if model_stress == "canal_c":
        return "canal"
    return model_stress


def _is_hybrid_gnn(net) -> bool:
    """Return True when ``net`` is a Hybrid-GNN v2 module (as opposed to v4 ResponseModel)."""
    return not isinstance(net, R.ResponseModel) and hasattr(net, "centres") and hasattr(net, "recharge_model")


def resolve_group_stresses(
    group: str | Iterable[str],
    net_names: Iterable[str],
    groups_df: pd.DataFrame | None = None,
) -> tuple[str, ...]:
    """Resolve one or more report groups, driver groups, or stress names to active model stresses.

    Refuses ``"residual"`` because the fixed seasonal residual has no inputs and is never
    intervened on. Under ``--signs gate3``, ``"river"`` resolves to both ``"river_c"`` and
    ``"river"`` when present in ``net_names``.
    """
    if groups_df is None:
        groups_df = load_groups()
    active = tuple(net_names)
    items = [group] if isinstance(group, str) else list(group)
    if not items:
        raise ValueError("group must not be empty")

    # Map logical stress name -> list of active model stress slots (e.g. "river" -> ["river_c", "river"]).
    logical_to_active: dict[str, list[str]] = {}
    for s in active:
        logical_to_active.setdefault(_logical_stress(s), []).append(s)

    by_report = groups_df.groupby("report_group")["stress"].apply(list).to_dict()
    by_driver = (
        groups_df[groups_df["driver_group"].astype(str).str.len() > 0]
        .groupby("driver_group")["stress"]
        .apply(list)
        .to_dict()
    )
    known_stresses = set(groups_df["stress"])

    chosen: list[str] = []
    for name in items:
        if name == "residual":
            raise ValueError("residual has no inputs and cannot be intervened on")
        if name in by_report:
            logical = [s for s in by_report[name] if s != "residual"]
        elif name in by_driver:
            logical = [s for s in by_driver[name] if s != "residual"]
        elif name in known_stresses or name in logical_to_active:
            logical = [name]
        elif name in active:
            chosen.append(name)
            continue
        else:
            raise ValueError(
                f"Unknown group or stress {name!r}; expected a report_group, driver_group, "
                f"or active stress ({list(active)})"
            )
        for ls in logical:
            chosen.extend(logical_to_active.get(ls, []))

    # Preserve net_names ordering and deduplicate.
    chosen_set = set(chosen)
    return tuple(s for s in active if s in chosen_set)


def active_report_groups(
    net_names: Iterable[str],
    groups_df: pd.DataFrame | None = None,
) -> list[str]:
    """Return the intervenable report groups active in ``net_names`` in ``explain_groups.csv`` order."""
    if groups_df is None:
        groups_df = load_groups()
    active_logical = {_logical_stress(s) for s in net_names}
    stress_to_rg = dict(zip(groups_df["stress"], groups_df["report_group"]))
    unknown = sorted(active_logical - set(stress_to_rg))
    if unknown:
        raise ValueError(f"Active model stresses absent from explain_groups.csv: {unknown}")
    present = {stress_to_rg[s] for s in active_logical if s != "residual"}
    return [rg for rg in dict.fromkeys(groups_df["report_group"]) if rg in present and rg != "residual"]


def _inputs_for_stresses(
    stresses: Iterable[str],
    recharge: str | None = None,
    *,
    is_hgnn: bool = False,
) -> tuple[str, ...]:
    """Return the unique input-dict keys feeding ``stresses``."""
    cols: list[str] = []
    for s in stresses:
        if is_hgnn:
            if s not in _HGNN_STRESS_INPUTS:
                raise ValueError(f"Unknown Hybrid-GNN v2 stress channel: {s!r}")
            keys = _HGNN_STRESS_INPUTS[s]
        else:
            keys = R.stress_inputs(s, recharge=recharge)
        for col in keys:
            if col not in cols:
                cols.append(col)
    return tuple(cols)


def intervene_model(
    net,
    data: dict,
    stresses_to_replace: Iterable[str],
    target: str | tuple[str, str],
    *,
    X_ref: dict[str, np.ndarray] | None = None,
    train_window: tuple[str | pd.Timestamp, str | pd.Timestamp] | None = None,
    wells: Iterable[str] | None = None,
    base_mean: np.ndarray | None = None,
    graph_data=None,
) -> pd.Series:
    """Replace the inputs of ``stresses_to_replace`` by ``X_ref`` over the causal memory window
    and return the per-well shift in mean simulated head over ``target``
    (``mean(h_intervened) - mean(h_orig)``, metres).

    For v4 ``ResponseModel`` (pure convolution), replaces ``[target_start - K + 1, target_end]``.
    For v5 ``HybridGNN`` (which includes a stateful weekly soil bucket), replaces the full causal
    history ``[0, target_end]`` up to ``target_end`` so bucket storage matches ``X_ref`` exactly.
    """
    weeks = pd.DatetimeIndex(data["weeks"])
    t_start, t_end = _parse_window(target)
    t_idx = np.where((weeks >= t_start) & (weeks <= t_end))[0]
    if len(t_idx) == 0:
        raise ValueError(f"No model weeks fall in target window {t_start.date()}..{t_end.date()}")

    t0, t1 = int(t_idx[0]), int(t_idx[-1])
    K = int(net.K)
    is_hgnn = _is_hybrid_gnn(net)
    mem_slice = slice(0, t1 + K) if is_hgnn else slice(t0, t1 + K)

    X = data["X"]
    if X_ref is None:
        if train_window is None:
            raise ValueError("Provide either X_ref or train_window")
        X_ref = reference_inputs(X, weeks, K, train_window)

    replace_cols = _inputs_for_stresses(
        stresses_to_replace,
        recharge=None if is_hgnn else net.recharge,
        is_hgnn=is_hgnn,
    )
    X_mod = dict(X)
    for col in replace_cols:
        arr = X[col].copy()
        arr[:, mem_slice] = X_ref[col][:, mem_slice]
        X_mod[col] = arr

    net.eval()
    with torch.no_grad():
        if base_mean is None:
            if is_hgnn:
                h_orig = net({k: torch.from_numpy(v) for k, v in X.items()}, graph_data).cpu().numpy().astype(np.float64)
            else:
                h_orig = net({k: torch.from_numpy(v) for k, v in X.items()}).numpy().astype(np.float64)
            base_mean = h_orig[:, t_idx].mean(axis=1)
        if is_hgnn:
            h_mod = net({k: torch.from_numpy(v) for k, v in X_mod.items()}, graph_data).cpu().numpy().astype(np.float64)
        else:
            h_mod = net({k: torch.from_numpy(v) for k, v in X_mod.items()}).numpy().astype(np.float64)
        mod_mean = h_mod[:, t_idx].mean(axis=1)

    delta = pd.Series(mod_mean - base_mean, index=pd.Index(data["codes"], name="code_bss"), name="delta_head_m")
    if wells is not None:
        selected = _filter_wells(data["codes"], wells)
        delta = delta.loc[selected]
    return delta


def intervene(
    run: str | Path,
    seed: int,
    group: str | Iterable[str],
    target: str | tuple[str, str],
    mode: str = "remove",
    *,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    wells: Iterable[str] | None = None,
    prep: dict | None = None,
    net_data: tuple | None = None,
    X_ref: dict[str, np.ndarray] | None = None,
    groups_path: str | Path = GROUPS_PATH,
    train_window: tuple[str, str] | None = None,
    base_mean: np.ndarray | None = None,
) -> pd.Series:
    """Intervene on a saved response-model or Hybrid-GNN v2 start in input space and return the
    per-well change in mean simulated head over ``target`` (``mean(h_intervened) - mean(h_orig)``, m).

    - ``mode="remove"``: replace the inputs of ``group``'s stresses with their training seasonal
      reference over the causal memory window.
    - ``mode="keep_only"``: replace the inputs of every **other** stress with their training
      seasonal reference instead, keeping ``group``'s inputs untouched.
    - The fixed seasonal ``residual`` has no inputs and is never intervened on.
    """
    if mode not in ("remove", "keep_only"):
        raise ValueError(f"mode must be 'remove' or 'keep_only', got {mode!r}")

    run_dir = _run_dir(run, dataset=dataset)
    graph_data = None
    if net_data is None:
        cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
        if is_hybrid_gnn_config(cfg):
            from src.models import hybrid_gnn as H

            net, data, graph_data = H.replay(run_dir, seed, prep=prep)
        else:
            net, data = R.replay(run_dir, seed, prep=prep)
    elif len(net_data) == 3:
        net, data, graph_data = net_data
    else:
        net, data = net_data

    groups_df = load_groups(groups_path)
    group_stresses = resolve_group_stresses(group, net.names, groups_df=groups_df)
    if mode == "remove":
        stresses_to_replace = group_stresses
    else:
        keep_set = set(group_stresses)
        stresses_to_replace = tuple(s for s in net.names if s not in keep_set)

    if X_ref is None:
        if train_window is not None:
            tr_win = _parse_window(train_window)
        else:
            cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
            tr_win = training_window(cfg, dataset=dataset, dataset_dir=dataset_dir)
        X_ref = reference_inputs(data["X"], data["weeks"], net.K, tr_win)

    return intervene_model(
        net,
        data,
        stresses_to_replace,
        target,
        X_ref=X_ref,
        wells=wells,
        base_mean=base_mean,
        graph_data=graph_data,
    )


def _available_ckpt_seeds(run_dir: Path) -> list[int]:
    seeds = []
    for path in run_dir.iterdir():
        if path.is_file():
            m = _CKPT_RE.match(path.name)
            if m:
                seeds.append(int(m.group(1)))
    return sorted(seeds)


def _stated_report_group_stats(
    decomp: dict,
    selected_seeds: list[int],
    selected_wells: list[str],
) -> tuple[pd.DataFrame, pd.Series]:
    """Summarise per-seed stated report-group and total contributions over ``selected_seeds``."""
    ps_rg = decomp["per_seed"]["by_report_group"]
    ps_rg = ps_rg[ps_rg["seed"].isin(selected_seeds)]
    ps_tot = decomp["per_seed"]["total"]
    ps_tot = ps_tot[ps_tot["seed"].isin(selected_seeds)]
    stated_stats = (
        ps_rg.groupby(["code_bss", "report_group"], sort=True)["value_m"]
        .agg(
            stated_m="mean",
            stated_sd_m=lambda s: float(np.std(s.to_numpy(dtype=np.float64), ddof=1))
            if len(s) > 1
            else float("nan"),
        )
        .reset_index()
    )
    tot_stated = (
        ps_tot.groupby("code_bss", sort=True)["value_m"]
        .mean()
        .reindex(selected_wells)
    )
    return stated_stats, tot_stated


def _build_comparison_table(
    stated_stats: pd.DataFrame,
    tot_stated: pd.Series,
    interv_stats: pd.DataFrame,
    all_report_groups: list[str],
    n_seeds: int,
) -> pd.DataFrame:
    """Pair stated contributions with input-space intervention effects (``diff_m = stated_m - intervened_m``)."""
    by_rg = stated_stats.merge(interv_stats, on=["code_bss", "report_group"], how="left")
    by_rg["diff_m"] = by_rg["stated_m"] - by_rg["intervened_m"]
    by_rg["abs_diff_m"] = by_rg["diff_m"].abs()
    tot_abs = by_rg["code_bss"].map(tot_stated.abs())
    by_rg["rel_to_total"] = np.where(tot_abs > 0.0, by_rg["diff_m"] / tot_abs, np.nan)
    by_rg["abs_rel_to_total"] = by_rg["rel_to_total"].abs()
    by_rg["n_seeds"] = n_seeds

    rg_order = {rg: i for i, rg in enumerate(all_report_groups)}
    by_rg["_rg_ord"] = by_rg["report_group"].map(lambda g: rg_order.get(g, 999))
    return (
        by_rg.sort_values(["code_bss", "_rg_ord"], kind="mergesort")
        .drop(columns="_rg_ord")
        .reset_index(drop=True)[
            [
                "code_bss",
                "report_group",
                "stated_m",
                "intervened_m",
                "diff_m",
                "abs_diff_m",
                "rel_to_total",
                "abs_rel_to_total",
                "stated_sd_m",
                "intervened_sd_m",
                "n_seeds",
            ]
        ]
    )


def fidelity(
    run: str | Path,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    seeds: Iterable[int] | str | None = "all",
    *,
    reference: str = "average_forcing",
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    groups_path: str | Path = GROUPS_PATH,
    train_window: tuple[str, str] | None = None,
    prep: dict | None = None,
) -> dict:
    """Compare stated contributions against input-space interventions and compute fidelity+/−.

    Parameters
    ----------
    reference : ``"average_forcing"`` (default) or ``"training_seasonal"``
        Primary stated reference to compare with input-space interventions. For the default
        ``"average_forcing"`` reference, ``diff_m = stated_m - intervened_m`` is ``<= 1e-6 m``
        for every intervenable report group on this linear model, and the output-space
        ``"training_seasonal"`` comparison is returned alongside it as a second table under
        ``result["sensitivity_training_seasonal"]``.

    Returns a dict with:
    - ``by_report_group``: per ``(code_bss, report_group)`` table with ``stated_m``,
      ``intervened_m`` (``h_orig - h_removed``), ``diff_m`` (``stated_m - intervened_m``),
      ``abs_diff_m``, ``rel_to_total`` (``diff_m / |total_stated_m|``), ``abs_rel_to_total``,
      ``stated_sd_m``, ``intervened_sd_m``, ``n_seeds``;
    - ``sensitivity_training_seasonal``: when ``reference == "average_forcing"``, a dict with
      ``reference`` and ``by_report_group`` comparing output-space ``training_seasonal`` stated
      contributions against the same input-space interventions (``None`` when
      ``reference == "training_seasonal"``);
    - ``by_well``: per-well ``top_group`` (largest ``|stated_m|`` among intervenable report
      groups), ``top_stated_m``, ``top_intervened_m``, ``total_stated_m``,
      ``total_intervened_m``, ``total_diff_m`` (``total_stated_m - total_intervened_m``),
      ``fidelity_plus_m``, ``fidelity_minus_m``, and ``superposition_max_err_m``;
    - ``superposition``: ``{"max_abs_err_m", "tol_m", "passed"}``;
    - ``per_seed``: per-seed intervention and superposition tables;
    - run metadata (``run``, ``dataset``, ``target``, ``n_target_weeks``, ``reference``,
      ``seeds``, ``n_seeds``, ``groups``, ``metadata``).
    """
    if reference not in ("average_forcing", "training_seasonal"):
        raise ValueError(
            f"fidelity() reference must be 'average_forcing' or 'training_seasonal', got {reference!r}"
        )

    run_dir = _run_dir(run, dataset=dataset)
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    ckpt_seeds = _available_ckpt_seeds(run_dir)
    if not ckpt_seeds:
        raise FileNotFoundError(f"No seed_<k>.pt checkpoints found in {run_dir}")

    # Build inputs and seasonal reference once for the run (shared with decompose() when average_forcing).
    is_v5 = is_hybrid_gnn_config(cfg)
    if is_v5:
        from src.models import hybrid_gnn as H

        if prep is None:
            prep = H.prepare(H.args_from_config(cfg), verbose=False)
        net_names = prep.get("names", H.CHANNELS)
    else:
        if prep is None:
            prep = R.prepare(R.args_from_config(cfg), verbose=False)
        net_names = prep["names"]
    data = prep["data"]
    selected_wells = _filter_wells(data["codes"], wells)
    groups_df = load_groups(groups_path)
    tr_win = _parse_window(train_window) if train_window is not None else training_window(
        cfg, dataset=dataset, dataset_dir=dataset_dir
    )
    X_ref = reference_inputs(data["X"], data["weeks"], prep["model_kwargs"]["kernel_weeks"], tr_win)

    decomp = decompose(
        run_dir,
        target=target,
        reference=reference,
        wells=selected_wells,
        dataset=dataset,
        dataset_dir=dataset_dir,
        groups_path=groups_path,
        train_window=train_window,
        prep=prep,
    )
    contrib_seeds = decomp["seeds"]
    common_seeds = sorted(set(ckpt_seeds) & set(contrib_seeds))
    if seeds is None or seeds == "all":
        if set(ckpt_seeds) != set(contrib_seeds):
            raise ValueError(
                f"{run_dir.name}: checkpoint seeds {ckpt_seeds} != contrib seeds {contrib_seeds}"
            )
        selected_seeds = common_seeds
    else:
        selected_seeds = [int(s) for s in seeds]
        missing = sorted(set(selected_seeds) - set(common_seeds))
        if missing:
            raise ValueError(f"{run_dir.name}: requested seed(s) missing checkpoints/contribs: {missing}")

    weeks = pd.DatetimeIndex(data["weeks"])
    t_start, t_end = _parse_window(target)
    t_idx = np.where((weeks >= t_start) & (weeks <= t_end))[0]
    X_orig_t = {k: torch.from_numpy(v) for k, v in data["X"].items()}

    # Intervenable report groups in explain_groups.csv order (never includes residual).
    interv_groups = active_report_groups(net_names, groups_df=groups_df)
    all_report_groups = list(interv_groups)
    if "residual" in set(decomp["per_seed"]["by_report_group"]["report_group"]):
        all_report_groups.append("residual")

    # Compute per-seed stated summaries first to identify each well's top report group.
    stated_stats, tot_stated = _stated_report_group_stats(decomp, selected_seeds, selected_wells)

    stated_interv = stated_stats[stated_stats["report_group"].isin(interv_groups)].copy()
    top_group_of: dict[str, str] = {}
    for code in selected_wells:
        sub = stated_interv[stated_interv["code_bss"] == code]
        idx_top = sub["stated_m"].abs().idxmax()
        top_group_of[code] = str(sub.loc[idx_top, "report_group"])

    per_seed_rows: list[dict] = []
    sup_rows: list[dict] = []
    keep_only_by_seed: dict[int, dict[str, pd.Series]] = {}

    for seed in selected_seeds:
        if is_v5:
            net, _, graph_data = H.replay(run_dir, seed, prep=prep)
            with torch.no_grad():
                h_orig = net(X_orig_t, graph_data).cpu().numpy().astype(np.float64)
            net_bundle = (net, data, graph_data)
        else:
            net, _ = R.replay(run_dir, seed, prep=prep)
            with torch.no_grad():
                h_orig = net(X_orig_t).numpy().astype(np.float64)
            net_bundle = (net, data)
        base_mean = h_orig[:, t_idx].mean(axis=1)

        rem_deltas: dict[str, pd.Series] = {}
        keep_deltas: dict[str, pd.Series] = {}
        for rg in interv_groups:
            d_rem = intervene(
                run_dir,
                seed,
                rg,
                target,
                mode="remove",
                dataset=dataset,
                wells=selected_wells,
                net_data=net_bundle,
                X_ref=X_ref,
                groups_path=groups_path,
                base_mean=base_mean,
            )
            rem_deltas[rg] = d_rem
            for code in selected_wells:
                per_seed_rows.append(
                    {
                        "seed": seed,
                        "code_bss": code,
                        "report_group": rg,
                        "delta_remove_m": float(d_rem.loc[code]),
                        "intervened_m": float(-d_rem.loc[code]),
                    }
                )

        # Keep-only is needed for each well's top group (avoid redundant calls if wells share top group).
        needed_top_groups = sorted(set(top_group_of.values()))
        for rg in needed_top_groups:
            keep_deltas[rg] = intervene(
                run_dir,
                seed,
                rg,
                target,
                mode="keep_only",
                dataset=dataset,
                wells=selected_wells,
                net_data=net_bundle,
                X_ref=X_ref,
                groups_path=groups_path,
                base_mean=base_mean,
            )
        keep_only_by_seed[seed] = keep_deltas

        # Superposition: sum of single-group removal shifts vs removing all groups at once.
        d_all = intervene(
            run_dir,
            seed,
            interv_groups,
            target,
            mode="remove",
            dataset=dataset,
            wells=selected_wells,
            net_data=net_bundle,
            X_ref=X_ref,
            groups_path=groups_path,
            base_mean=base_mean,
        )
        d_sum = sum(rem_deltas.values())
        for code in selected_wells:
            s_val = float(d_sum.loc[code])
            a_val = float(d_all.loc[code])
            sup_rows.append(
                {
                    "seed": seed,
                    "code_bss": code,
                    "sum_remove_m": s_val,
                    "all_remove_m": a_val,
                    "total_intervened_m": -a_val,
                    "abs_err_m": abs(s_val - a_val),
                }
            )

    ps_interv = pd.DataFrame(per_seed_rows)
    ps_sup = pd.DataFrame(sup_rows)

    interv_stats = (
        ps_interv.groupby(["code_bss", "report_group"], sort=True)["intervened_m"]
        .agg(
            intervened_m="mean",
            intervened_sd_m=lambda s: float(np.std(s.to_numpy(dtype=np.float64), ddof=1))
            if len(s) > 1
            else float("nan"),
        )
        .reset_index()
    )

    by_rg = _build_comparison_table(
        stated_stats, tot_stated, interv_stats, all_report_groups, len(selected_seeds)
    )

    sensitivity_ts: dict | None = None
    if reference == "average_forcing":
        decomp_ts = decompose(
            run_dir,
            target=target,
            reference="training_seasonal",
            wells=selected_wells,
            dataset=dataset,
            dataset_dir=dataset_dir,
            groups_path=groups_path,
            train_window=train_window,
        )
        stated_ts, tot_ts = _stated_report_group_stats(decomp_ts, selected_seeds, selected_wells)
        by_rg_ts = _build_comparison_table(
            stated_ts, tot_ts, interv_stats, all_report_groups, len(selected_seeds)
        )
        sensitivity_ts = {
            "reference": decomp_ts["reference"],
            "by_report_group": by_rg_ts,
        }

    # Per-well fidelity+ and fidelity- (Azzolin et al., arXiv:2406.15156, adapted to regression).
    by_rg_idx = by_rg.set_index(["code_bss", "report_group"])
    tot_interv_mean = ps_sup.groupby("code_bss")["total_intervened_m"].mean()
    sup_max_by_well = ps_sup.groupby("code_bss")["abs_err_m"].max()

    well_rows: list[dict] = []
    for code in selected_wells:
        tg = top_group_of[code]
        top_row = by_rg_idx.loc[(code, tg)]
        # Ensemble head shift when top_group is removed (fidelity+) or kept alone (fidelity-).
        rem_vals = ps_interv[(ps_interv["code_bss"] == code) & (ps_interv["report_group"] == tg)][
            "delta_remove_m"
        ].to_numpy(dtype=np.float64)
        keep_vals = np.array(
            [float(keep_only_by_seed[s][tg].loc[code]) for s in selected_seeds], dtype=np.float64
        )
        fid_plus = float(abs(rem_vals.mean()))
        fid_minus = float(abs(keep_vals.mean()))
        ts = float(tot_stated.loc[code])
        ti = float(tot_interv_mean.loc[code])
        well_rows.append(
            {
                "code_bss": code,
                "top_group": tg,
                "top_stated_m": float(top_row["stated_m"]),
                "top_intervened_m": float(top_row["intervened_m"]),
                "total_stated_m": ts,
                "total_intervened_m": ti,
                "total_diff_m": ts - ti,
                "fidelity_plus_m": fid_plus,
                "fidelity_minus_m": fid_minus,
                "superposition_max_err_m": float(sup_max_by_well.loc[code]),
                "n_seeds": len(selected_seeds),
            }
        )
    by_well = pd.DataFrame(well_rows)
    max_sup_err = float(ps_sup["abs_err_m"].max()) if not ps_sup.empty else 0.0

    return {
        "run": run_dir.name,
        "dataset": dataset,
        "target": decomp["target"],
        "n_target_weeks": decomp["n_target_weeks"],
        "reference": decomp["reference"],
        "seeds": selected_seeds,
        "n_seeds": len(selected_seeds),
        "groups": all_report_groups,
        "intervenable_groups": interv_groups,
        "by_report_group": by_rg,
        "sensitivity_training_seasonal": sensitivity_ts,
        "by_well": by_well,
        "superposition": {
            "max_abs_err_m": max_sup_err,
            "tol_m": SUPERPOSITION_TOL_M,
            "passed": max_sup_err <= SUPERPOSITION_TOL_M,
        },
        "per_seed": {
            "by_report_group": ps_interv,
            "superposition": ps_sup,
        },
        "metadata": decomp["metadata"],
    }


def _format_comparison_table(df: pd.DataFrame) -> str:
    rg_view = df[
        ["code_bss", "report_group", "stated_m", "intervened_m", "diff_m", "rel_to_total"]
    ].copy()
    for col in ("stated_m", "intervened_m"):
        rg_view[col] = rg_view[col].map(lambda x: f"{x:+.4f}" if pd.notna(x) else "n/a")
    rg_view["diff_m"] = rg_view["diff_m"].map(
        lambda x: f"{x:+.2e}" if pd.notna(x) and abs(x) < 1e-4 else (f"{x:+.4f}" if pd.notna(x) else "n/a")
    )
    rg_view["rel_to_total"] = rg_view["rel_to_total"].map(
        lambda x: f"{100.0 * x:+.1f}%" if pd.notna(x) else "n/a"
    )
    return rg_view.to_string(index=False)


def format_report(result: dict) -> str:
    """Format a ``fidelity()`` result as plain-text tables for the CLI."""
    ref = result["reference"]
    sup = result["superposition"]
    ref_space = f", {ref['space']} space" if "space" in ref else ""
    lines = [
        f"Run: {result['run']} (dataset={result['dataset']}, seeds={result['n_seeds']})",
        (
            f"Target: {result['target'][0]} .. {result['target'][1]} "
            f"({result['n_target_weeks']} weeks) | "
            f"Reference: {ref['kind']} ({ref['window'][0]} .. {ref['window'][1]}{ref_space})"
        ),
        (
            f"Superposition check: max |sum(single) - all| = {sup['max_abs_err_m']:.2e} m "
            f"(tol {sup['tol_m']:.1e} m -> {'PASS' if sup['passed'] else 'FAIL'})"
        ),
        "",
        (
            f"Stated ({ref['kind']}{ref_space}) vs Intervened (input space) by report group "
            "(metres; diff = stated - intervened):"
        ),
        _format_comparison_table(result["by_report_group"]),
    ]

    sens = result.get("sensitivity_training_seasonal")
    if sens is not None:
        sref = sens["reference"]
        lines.extend(
            [
                "",
                (
                    f"Sensitivity — Stated ({sref['kind']}, output space) vs Intervened (input space) "
                    "by report group (metres; diff = stated - intervened):"
                ),
                _format_comparison_table(sens["by_report_group"]),
            ]
        )

    lines.append("")
    lines.append("Per-well fidelity summary (metres; Azzolin et al., arXiv:2406.15156):")
    w_view = result["by_well"][
        [
            "code_bss",
            "top_group",
            "total_stated_m",
            "total_intervened_m",
            "total_diff_m",
            "fidelity_plus_m",
            "fidelity_minus_m",
            "superposition_max_err_m",
        ]
    ].copy()
    for col in ("total_stated_m", "total_intervened_m"):
        w_view[col] = w_view[col].map(lambda x: f"{x:+.4f}")
    w_view["total_diff_m"] = w_view["total_diff_m"].map(
        lambda x: f"{x:+.2e}" if abs(x) < 1e-4 else f"{x:+.4f}"
    )
    for col in ("fidelity_plus_m", "fidelity_minus_m"):
        w_view[col] = w_view[col].map(lambda x: f"{x:.4f}")
    w_view["superposition_max_err_m"] = w_view["superposition_max_err_m"].map(lambda x: f"{x:.2e}")
    lines.append(w_view.to_string(index=False))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Input-space intervention faithfulness checks for a saved response-model run."
    )
    parser.add_argument("run", help="Run name under results/<dataset>/ or path to a run folder.")
    parser.add_argument(
        "--target",
        required=True,
        help="Inclusive target window 'YYYY-MM-DD:YYYY-MM-DD'.",
    )
    parser.add_argument(
        "--reference",
        choices=("average_forcing", "training_seasonal"),
        default="average_forcing",
        help="Primary stated reference (default: average_forcing).",
    )
    parser.add_argument(
        "--well",
        nargs="+",
        action="extend",
        default=None,
        help="One or more well codes (code_bss) to evaluate.",
    )
    parser.add_argument(
        "--seeds",
        type=int,
        nargs="+",
        default=None,
        help="Optional subset of seed indices (default: all seeds in the run).",
    )
    parser.add_argument(
        "--dataset",
        default=DATASET,
        help=f"Dataset version (default: {DATASET}).",
    )
    args = parser.parse_args(argv)
    result = fidelity(
        args.run,
        target=args.target,
        wells=args.well,
        seeds="all" if args.seeds is None else args.seeds,
        reference=args.reference,
        dataset=args.dataset,
    )
    print(format_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
