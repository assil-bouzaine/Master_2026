"""Gate R5 explanation benchmark runner, Markdown report, and figures (plan v3 §9 item 11).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.r5_xai \\
        hybrid --window both --allow-test-period
    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.r5_xai report

Why this module exists (docs/analysis_plan_v3.md §9 item 11; docs/v5_plan.md R5.3)
----------------------------------------------------------------------------------
Gate R5 evaluates whether the model's explanations are faithful to its own computation and
whether they respond to learned parameters rather than just input structure. The benchmark
design was fixed before any test-window number was computed (``docs/analysis_plan_v3.md`` §9
item 11) and covers three quantitative checks on the 33 core wells over two pre-registered
summer windows (primary: summer 2023 ``2023-06-01`` to ``2023-09-30``; secondary: summer 2024
``2024-06-01`` to ``2024-09-30``) against average-year forcing:

1. **Fidelity+/−** (Azzolin et al. 2024, arXiv:2406.15156): measures how much the simulated
   head moves when a well's largest attributed driver group is removed (necessity, ``fidelity+``)
   or kept alone (sufficiency, ``fidelity-``), alongside the exact superposition error.
2. **Deletion curves**: removes the five intervenable report groups (``configs/explain_groups.csv``;
   the fixed seasonal residual is never intervened on) in order of ``|stated attribution|``,
   compares the area under the normalised curve against 20 seeded random orders, and checks
   whether ``AUC - median(random AUC) > 0`` at more than half of the non-excluded wells.
3. **Randomisation sanity check** (Adebayo et al. 2018, arXiv:1810.03292): compares per-
   ``(well, group)`` attributions via Spearman correlation of ``|attribution|``, sign agreement,
   and mean absolute change (m) across:
   (i) each trained seed against the same seed with its parameter encoder shuffled (``n`` rows);
   (ii) the main run's seed-mean attributions against each of the five degree-preserving rewired
   arm-E draws (5 rows, descriptive);
   (iii) every pair of distinct trained seeds of the main run (``n*(n-1)/2`` rows), measuring
   training-seed variability without randomisation.
   By item 11's rule, the check **passes** if ``median(shuffled) < median(between_seed)``.

This module implements the **hybrid half** (replay only: no model fitting) and generates
Gate R5's benchmark report (``docs/xai_benchmark_v5.md``) and two figures
(``reports/figures/r5_randomisation_v5.png``, ``reports/figures/r5_deletion_v5.png``) strictly
from saved parquet and JSON files, leaving clearly marked pending slots for the black-box
``Hetero-STGNN`` half until its final fits are available.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd

from src.analysis.baseline_report import GRID, INK, INK2, SERIES, SURF
from src.config import DATASET, FIGURES, RESULTS_DIR, ROOT
from src.explain import case_studies as CS_MOD
from src.explain import contributions as C
from src.explain import faithfulness as FF
from src.explain import xai_bench as XB
from src.models.manifest import code_version as repo_code_version

MAIN_RUN = "p5_M2_D_r1"
REWIRED_RUNS: tuple[str, ...] = (
    "p5_M3_Edeg0_r1",
    "p5_M3_Edeg1_r1",
    "p5_M3_Edeg2_r1",
    "p5_M3_Edeg3_r1",
    "p5_M3_Edeg4_r1",
)
WINDOWS: dict[str, tuple[str, str]] = {
    "primary": ("2023-06-01", "2023-09-30"),
    "secondary": ("2024-06-01", "2024-09-30"),
}
WINDOW_ORDER: tuple[str, ...] = ("primary", "secondary")
WINDOW_LABELS: dict[str, str] = {
    "primary": "Primary (summer 2023)",
    "secondary": "Secondary (summer 2024)",
}
REFERENCE = "average_forcing"
N_RANDOM = 20
RAND_SEED = 0
VALIDATION_END = pd.Timestamp("2022-04-30")
EXPLORATORY_LABEL = "exploratory: v5 was designed after seeing v4's test scores (plan v3 §0 point 2)"
BLACKBOX_PENDING_TEXT = "pending (final fits not yet available)"

RANDOMISATION_PAIR_COLUMNS: tuple[str, ...] = (
    "kind",
    "model",
    "window",
    "seed_a",
    "seed_b",
    "draw",
    "spearman_abs",
    "sign_agreement",
    "mean_abs_change_m",
    "n_pairs",
    "spearman_reason",
)

DPI = 150
FIGSIZE_RANDOMISATION = (9.2, 6.4)
FIGSIZE_DELETION = (9.2, 4.3)


# ---------------------------------------------------------------------------
# Path, core-well, and window-guard helpers
# ---------------------------------------------------------------------------

def default_out_dir(dataset: str = DATASET) -> Path:
    if dataset == DATASET:
        return RESULTS_DIR / "r5_xai"
    return ROOT / "results" / dataset / "r5_xai"


def default_md_path(dataset: str = DATASET) -> Path:
    return ROOT / "docs" / f"xai_benchmark_{dataset}.md"


def default_fig_paths(fig_dir: str | Path = FIGURES, dataset: str = DATASET) -> dict[str, Path]:
    base = Path(fig_dir)
    return {
        "randomisation": base / f"r5_randomisation_{dataset}.png",
        "deletion": base / f"r5_deletion_{dataset}.png",
    }


def load_core_wells(
    run_codes: Iterable[str],
    *,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
) -> list[str]:
    """Return the sorted core wells present in ``run_codes``, matching ``case_studies.py``."""
    ds_dir = C._dataset_dir(dataset, dataset_dir)
    wells_path = ds_dir / "wells.parquet"
    if not wells_path.is_file():
        raise FileNotFoundError(f"Missing wells table: {wells_path}")
    wells_tbl = pd.read_parquet(wells_path)
    if "core" not in wells_tbl.columns or "code_bss" not in wells_tbl.columns:
        raise ValueError(f"{wells_path} must contain 'code_bss' and 'core' columns")
    is_core = CS_MOD._to_bool_series(wells_tbl["core"])
    run_set = {str(c) for c in run_codes}
    selected = sorted(
        wells_tbl.loc[is_core & wells_tbl["code_bss"].astype(str).isin(run_set), "code_bss"]
        .astype(str)
        .unique()
    )
    if not selected:
        raise ValueError(f"No core wells found in {wells_path} intersecting the run's wells")
    return selected


def check_windows_allowed(
    window_map: Mapping[str, tuple[str, str]],
    *,
    allow_test_period: bool = False,
    validation_end: pd.Timestamp = VALIDATION_END,
) -> dict[str, tuple[str, str]]:
    """Validate windows and refuse test-period windows unless ``allow_test_period=True``."""
    parsed: dict[str, tuple[str, str]] = {}
    for name, raw_win in window_map.items():
        t_start, t_end = C._parse_window(raw_win)
        if not allow_test_period and (t_start > validation_end or t_end > validation_end):
            raise ValueError(
                f"Refusing to run R5 explanation benchmark on test-period window {name!r} "
                f"({t_start.date()}..{t_end.date()}) without allow_test_period=True / --allow-test-period: "
                "the pre-registered windows lie in the 2023-2024 test period and may only be opened "
                "after Gate R4 passes (docs/analysis_plan_v3.md §9 item 11)."
            )
        parsed[name] = (str(t_start.date()), str(t_end.date()))
    return parsed


def _resolve_window_selection(
    window: str,
    windows_override: Mapping[str, tuple[str, str]] | None = None,
) -> dict[str, tuple[str, str]]:
    base = dict(WINDOWS)
    if windows_override is not None:
        base.update(windows_override)
    if window == "both":
        return {k: base[k] for k in WINDOW_ORDER if k in base}
    if window in base:
        return {window: base[window]}
    raise ValueError(f"window must be 'primary', 'secondary', or 'both', got {window!r}")


# ---------------------------------------------------------------------------
# Hybrid computations (replay only; no fitting)
# ---------------------------------------------------------------------------

def build_deletion_tables(
    curves: Mapping[str, Mapping[str, Any]],
    *,
    model: str,
    window: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Convert ``hybrid_deletion_curves`` output into summary, step-curve, and random-curve DataFrames."""
    summary_rows: list[dict[str, Any]] = []
    curve_rows: list[dict[str, Any]] = []
    rand_rows: list[dict[str, Any]] = []

    for code in sorted(curves):
        cv = curves[code]
        reason = str(cv.get("reason", ""))
        excluded = bool(reason)
        auc = float(cv["auc"])
        rand_aucs = np.asarray(cv["random_aucs"], dtype=np.float64)
        finite_ra = rand_aucs[np.isfinite(rand_aucs)]
        if len(finite_ra) and not excluded:
            ra_med = float(np.median(finite_ra))
            ra_q25 = float(np.percentile(finite_ra, 25))
            ra_q75 = float(np.percentile(finite_ra, 75))
            auc_diff = auc - ra_med
        else:
            ra_med = float("nan")
            ra_q25 = float("nan")
            ra_q75 = float("nan")
            auc_diff = float("nan")

        summary_rows.append(
            {
                "model": model,
                "window": window,
                "code_bss": code,
                "ranking": ",".join(str(u) for u in cv["ranking"]),
                "h_orig_m": float(cv["h_orig_m"]),
                "h_all_m": float(cv["h_all_m"]),
                "total_anomaly_m": float(cv["total_anomaly_m"]),
                "auc": auc,
                "random_auc_median": ra_med,
                "random_auc_q25": ra_q25,
                "random_auc_q75": ra_q75,
                "random_auc_mean": float(cv["random_auc_mean"]),
                "random_auc_sd": float(cv["random_auc_sd"]),
                "auc_minus_random_median": auc_diff,
                "n_random": int(cv["n_random"]),
                "excluded": excluded,
                "reason": reason,
            }
        )

        x_arr = np.asarray(cv["x"], dtype=np.float64)
        frac_arr = np.asarray(cv["frac_removed"], dtype=np.float64)
        heads_arr = np.asarray(cv["heads_m"], dtype=np.float64)
        rand_frac = np.asarray(cv["random_frac_removed"], dtype=np.float64)

        for step in range(len(x_arr)):
            col_vals = rand_frac[:, step] if rand_frac.size else np.array([], dtype=np.float64)
            fin_col = col_vals[np.isfinite(col_vals)]
            if len(fin_col) and not excluded:
                rf_med = float(np.median(fin_col))
                rf_q25 = float(np.percentile(fin_col, 25))
                rf_q75 = float(np.percentile(fin_col, 75))
            else:
                rf_med = float("nan")
                rf_q25 = float("nan")
                rf_q75 = float("nan")
            curve_rows.append(
                {
                    "model": model,
                    "window": window,
                    "code_bss": code,
                    "step": int(step),
                    "x": float(x_arr[step]),
                    "frac_removed": float(frac_arr[step]),
                    "heads_m": float(heads_arr[step]),
                    "random_frac_median": rf_med,
                    "random_frac_q25": rf_q25,
                    "random_frac_q75": rf_q75,
                    "excluded": excluded,
                    "reason": reason,
                }
            )

        for r_idx in range(rand_frac.shape[0]):
            r_auc = float(rand_aucs[r_idx]) if r_idx < len(rand_aucs) else float("nan")
            for step in range(len(x_arr)):
                rand_rows.append(
                    {
                        "model": model,
                        "window": window,
                        "code_bss": code,
                        "random_idx": int(r_idx),
                        "step": int(step),
                        "x": float(x_arr[step]),
                        "frac_removed": float(rand_frac[r_idx, step]),
                        "auc": r_auc,
                        "excluded": excluded,
                        "reason": reason,
                    }
                )

    return pd.DataFrame(summary_rows), pd.DataFrame(curve_rows), pd.DataFrame(rand_rows)


def compute_hybrid_randomisation(
    main_loaded: Mapping[str, Any],
    rewired_loaded_list: Sequence[tuple[int, str, Mapping[str, Any]]],
    *,
    target: tuple[str, str],
    wells: list[str],
    window_name: str,
    rand_seed: int = RAND_SEED,
    target_modules: Iterable[str] | None = ("encoder",),
    train_window: tuple[str, str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Compute all three Adebayo randomisation comparisons for Hybrid-GNN v2 on one window.

    Returns ``(pairs_df, trained_per_seed_df, shuffled_per_seed_df, rewired_mean_df)``.
    """
    groups_df = C.load_groups()
    data = main_loaded["data"]
    graph_data = main_loaded["graph_data"]
    is_v5 = bool(main_loaded["is_v5"])
    tr_win = C._parse_window(train_window) if train_window is not None else main_loaded["train_window"]
    k_weeks = int(main_loaded["prep"]["model_kwargs"]["kernel_weeks"])
    X_ref = C.reference_inputs(data["X"], data["weeks"], k_weeks, tr_win)

    seeds = sorted(int(s) for s in main_loaded["seeds"])
    trained_by_seed: dict[int, pd.DataFrame] = {}
    shuffled_by_seed: dict[int, pd.DataFrame] = {}
    trained_parts: list[pd.DataFrame] = []
    shuffled_parts: list[pd.DataFrame] = []

    pair_rows: list[dict[str, Any]] = []

    # (i) Shuffled: per seed s, trained seed s vs encoder-shuffled seed s.
    for s in seeds:
        net_s = main_loaded["seed_models"][s]
        tr_df = XB._hybrid_average_forcing_group_attrs(
            {s: net_s}, data, graph_data, X_ref, target, wells, is_v5=is_v5, groups_df=groups_df
        )
        trained_by_seed[s] = tr_df
        trained_parts.append(tr_df.assign(seed=int(s)))

        shuf_net = XB.randomise(
            net_s, mode="shuffle", seed=int(rand_seed) + int(s), module_names=target_modules
        )
        sh_df = XB._hybrid_average_forcing_group_attrs(
            {s: shuf_net}, data, graph_data, X_ref, target, wells, is_v5=is_v5, groups_df=groups_df
        )
        shuffled_by_seed[s] = sh_df
        shuffled_parts.append(sh_df.assign(seed=int(s)))

        sim = XB.compare_attributions(tr_df, sh_df, value_col="attr_m", exclude_residual=True)
        pair_rows.append(
            {
                "kind": "shuffled",
                "model": "hybrid",
                "window": window_name,
                "seed_a": int(s),
                "seed_b": int(s),
                "draw": pd.NA,
                "spearman_abs": float(sim["spearman_abs"]),
                "sign_agreement": float(sim["sign_agreement"]),
                "mean_abs_change_m": float(sim["mean_abs_change_m"]),
                "n_pairs": int(sim["n_pairs"]),
                "spearman_reason": str(sim["spearman_reason"]),
            }
        )

    trained_per_seed_df = pd.concat(trained_parts, ignore_index=True)[
        ["seed", "code_bss", "report_group", "attr_m"]
    ]
    shuffled_per_seed_df = pd.concat(shuffled_parts, ignore_index=True)[
        ["seed", "code_bss", "report_group", "attr_m"]
    ]

    # Seed-mean attributions of the main run (exact mean of per-seed trained attributions).
    main_mean_df = (
        trained_per_seed_df.groupby(["code_bss", "report_group"], sort=True)["attr_m"]
        .mean()
        .reset_index()
    )

    # (ii) Rewired: main seed-mean vs each arm-E draw's seed-mean (using each draw's own inputs/K).
    rewired_parts: list[pd.DataFrame] = []
    for draw_idx, run_name, rew_loaded in rewired_loaded_list:
        rew_tr = C._parse_window(train_window) if train_window is not None else rew_loaded["train_window"]
        rew_k = int(rew_loaded["prep"]["model_kwargs"]["kernel_weeks"])
        rew_X_ref = C.reference_inputs(
            rew_loaded["data"]["X"], rew_loaded["data"]["weeks"], rew_k, rew_tr
        )
        rew_df = XB._hybrid_average_forcing_group_attrs(
            rew_loaded["seed_models"],
            rew_loaded["data"],
            rew_loaded["graph_data"],
            rew_X_ref,
            target,
            wells,
            is_v5=bool(rew_loaded["is_v5"]),
            groups_df=groups_df,
        )
        rewired_parts.append(rew_df.assign(draw=int(draw_idx), run=str(run_name)))

        sim = XB.compare_attributions(main_mean_df, rew_df, value_col="attr_m", exclude_residual=True)
        pair_rows.append(
            {
                "kind": "rewired",
                "model": "hybrid",
                "window": window_name,
                "seed_a": pd.NA,
                "seed_b": pd.NA,
                "draw": int(draw_idx),
                "spearman_abs": float(sim["spearman_abs"]),
                "sign_agreement": float(sim["sign_agreement"]),
                "mean_abs_change_m": float(sim["mean_abs_change_m"]),
                "n_pairs": int(sim["n_pairs"]),
                "spearman_reason": str(sim["spearman_reason"]),
            }
        )

    rewired_mean_df = (
        pd.concat(rewired_parts, ignore_index=True)[["draw", "run", "code_bss", "report_group", "attr_m"]]
        if rewired_parts
        else pd.DataFrame(columns=["draw", "run", "code_bss", "report_group", "attr_m"])
    )

    # (iii) Between-seed: every pair (s, t) with s < t of the main run's trained seeds.
    for i, s in enumerate(seeds):
        for t in seeds[i + 1 :]:
            sim = XB.compare_attributions(
                trained_by_seed[s], trained_by_seed[t], value_col="attr_m", exclude_residual=True
            )
            pair_rows.append(
                {
                    "kind": "between_seed",
                    "model": "hybrid",
                    "window": window_name,
                    "seed_a": int(s),
                    "seed_b": int(t),
                    "draw": pd.NA,
                    "spearman_abs": float(sim["spearman_abs"]),
                    "sign_agreement": float(sim["sign_agreement"]),
                    "mean_abs_change_m": float(sim["mean_abs_change_m"]),
                    "n_pairs": int(sim["n_pairs"]),
                    "spearman_reason": str(sim["spearman_reason"]),
                }
            )

    pairs_df = pd.DataFrame(pair_rows, columns=list(RANDOMISATION_PAIR_COLUMNS))
    for col in ("seed_a", "seed_b", "draw"):
        pairs_df[col] = pairs_df[col].astype("Int64")
    return pairs_df, trained_per_seed_df, shuffled_per_seed_df, rewired_mean_df


def run_hybrid(
    *,
    window: str = "both",
    allow_test_period: bool = False,
    out_dir: str | Path | None = None,
    dataset: str = DATASET,
    seeds: Iterable[int] | str | None = "all",
    n_random: int = N_RANDOM,
    rand_seed: int = RAND_SEED,
    # Test-only overrides (not exposed on the CLI):
    main_run: str | Path = MAIN_RUN,
    rewired_runs: Sequence[str | Path] = REWIRED_RUNS,
    windows: Mapping[str, tuple[str, str]] | None = None,
    wells: Iterable[str] | None = None,
    dataset_dir: str | Path | None = None,
    train_window: tuple[str, str] | None = None,
    main_prep: dict[str, Any] | None = None,
    rewired_preps: Sequence[dict[str, Any] | None] | None = None,
) -> dict[str, dict[str, Any]]:
    """Run the hybrid half of Gate R5's explanation benchmark and save parquet/JSON outputs."""
    selected_windows = _resolve_window_selection(window, windows_override=windows)
    checked_windows = check_windows_allowed(selected_windows, allow_test_period=allow_test_period)

    out_root = Path(out_dir) if out_dir is not None else default_out_dir(dataset)
    out_root.mkdir(parents=True, exist_ok=True)

    t_load0 = time.perf_counter()
    main_loaded = XB._load_hybrid_seeds(
        main_run, seeds=seeds, dataset=dataset, dataset_dir=dataset_dir, prep=main_prep
    )
    t_load_main = time.perf_counter() - t_load0

    if wells is None:
        selected_wells = load_core_wells(
            main_loaded["data"]["codes"], dataset=dataset, dataset_dir=dataset_dir
        )
    else:
        selected_wells = C._filter_wells(main_loaded["data"]["codes"], wells)

    rew_list: list[tuple[int, str, dict[str, Any]]] = []
    t_load_rew0 = time.perf_counter()
    for idx, rew_run in enumerate(rewired_runs):
        r_prep = rewired_preps[idx] if rewired_preps is not None else None
        r_loaded = XB._load_hybrid_seeds(
            rew_run, seeds="all", dataset=dataset, dataset_dir=dataset_dir, prep=r_prep
        )
        rew_list.append((idx, r_loaded["run_dir"].name, r_loaded))
    t_load_rewired = time.perf_counter() - t_load_rew0

    tr_win = C._parse_window(train_window) if train_window is not None else main_loaded["train_window"]
    tr_arg = (str(tr_win[0].date()), str(tr_win[1].date()))
    groups_df = C.load_groups()
    interv_groups = FF.active_report_groups(main_loaded["net_names"], groups_df=groups_df)
    target_modules = (
        ("encoder",)
        if getattr(next(iter(main_loaded["seed_models"].values())), "encoder", None) is not None
        else None
    )
    code_ver = repo_code_version()

    manifests: dict[str, dict[str, Any]] = {}
    for win_name, target in checked_windows.items():
        win_t0 = time.perf_counter()
        win_dir = out_root / f"hybrid_{win_name}"
        win_dir.mkdir(parents=True, exist_ok=True)
        print(
            f"[r5_xai hybrid] window={win_name} ({target[0]}..{target[1]}), "
            f"wells={len(selected_wells)}, main seeds={len(main_loaded['seeds'])}, "
            f"rewired draws={len(rew_list)}",
            flush=True,
        )

        # 1. Fidelity+/− and superposition
        t0 = time.perf_counter()
        fid_res = FF.fidelity(
            main_loaded["run_dir"],
            target=target,
            wells=selected_wells,
            seeds=main_loaded["seeds"],
            reference=REFERENCE,
            dataset=dataset,
            dataset_dir=dataset_dir,
            train_window=tr_arg,
            prep=main_loaded["prep"],
        )
        t_fid = time.perf_counter() - t0
        fid_res["by_well"].to_parquet(win_dir / "fidelity_by_well.parquet", index=False)
        fid_res["by_report_group"].to_parquet(win_dir / "fidelity_by_report_group.parquet", index=False)
        fid_res["per_seed"]["by_report_group"].to_parquet(
            win_dir / "fidelity_per_seed_by_report_group.parquet", index=False
        )
        fid_res["per_seed"]["superposition"].to_parquet(
            win_dir / "fidelity_per_seed_superposition.parquet", index=False
        )
        print(
            f"  1/3 fidelity done ({t_fid:.1f}s): "
            f"fid+ med={fid_res['by_well']['fidelity_plus_m'].median():.4f} m, "
            f"fid- med={fid_res['by_well']['fidelity_minus_m'].median():.4f} m, "
            f"max sup err={fid_res['superposition']['max_abs_err_m']:.2e} m",
            flush=True,
        )

        # 2. Deletion curves (20 seeded random orders)
        t0 = time.perf_counter()
        del_curves = XB.hybrid_deletion_curves(
            main_loaded["run_dir"],
            target=target,
            wells=selected_wells,
            seeds=main_loaded["seeds"],
            dataset=dataset,
            dataset_dir=dataset_dir,
            train_window=tr_arg,
            n_random=n_random,
            seed=rand_seed,
            loaded=main_loaded,
        )
        del_summary_df, del_curves_df, del_rand_df = build_deletion_tables(
            del_curves, model="hybrid", window=win_name
        )
        t_del = time.perf_counter() - t0
        del_summary_df.to_parquet(win_dir / "deletion_summary.parquet", index=False)
        del_curves_df.to_parquet(win_dir / "deletion_curves.parquet", index=False)
        del_rand_df.to_parquet(win_dir / "deletion_random_curves.parquet", index=False)
        del_stats = deletion_summary_stats(del_summary_df)
        print(
            f"  2/3 deletion curves done ({t_del:.1f}s): "
            f"med(AUC - rand)={del_stats['diff_med']:+.4f}, "
            f">0={del_stats['n_gt_zero']}/{del_stats['n_valid']} "
            f"(excluded={del_stats['n_excluded']}; {del_stats['reading']})",
            flush=True,
        )

        # 3. Randomisation sanity check (shuffled, rewired, between-seed)
        t0 = time.perf_counter()
        pairs_df, tr_ps_df, sh_ps_df, rew_mean_df = compute_hybrid_randomisation(
            main_loaded,
            rew_list,
            target=target,
            wells=selected_wells,
            window_name=win_name,
            rand_seed=rand_seed,
            target_modules=target_modules,
            train_window=tr_arg,
        )
        t_rand = time.perf_counter() - t0
        pairs_df.to_parquet(win_dir / "randomisation_pairs.parquet", index=False)
        tr_ps_df.to_parquet(win_dir / "attributions_trained.parquet", index=False)
        sh_ps_df.to_parquet(win_dir / "attributions_shuffled.parquet", index=False)
        rew_mean_df.to_parquet(win_dir / "attributions_rewired.parquet", index=False)
        rand_stats = randomisation_summary_stats(pairs_df)
        print(
            f"  3/3 randomisation done ({t_rand:.1f}s): "
            f"shuffled={rand_stats['by_kind']['shuffled']['spearman_med']:.4f}, "
            f"between_seed={rand_stats['by_kind']['between_seed']['spearman_med']:.4f}, "
            f"rewired={rand_stats['by_kind']['rewired']['spearman_med']:.4f} -> {rand_stats['verdict']}",
            flush=True,
        )

        # 4. Window manifest
        t_win_total = time.perf_counter() - win_t0
        manifest = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "dataset": dataset,
            "model": "hybrid",
            "window_name": win_name,
            "window": list(target),
            "reference": REFERENCE,
            "train_window": list(tr_arg),
            "rand_seed": int(rand_seed),
            "n_random": int(n_random),
            "target_modules": list(target_modules) if target_modules is not None else None,
            "runs": {
                "main": main_loaded["run_dir"].name,
                "rewired": [name for _, name, _ in rew_list],
            },
            "seeds": {
                "main": [int(s) for s in main_loaded["seeds"]],
                "rewired": {name: [int(s) for s in rl["seeds"]] for _, name, rl in rew_list},
            },
            "n_wells": len(selected_wells),
            "wells": list(selected_wells),
            "groups": list(interv_groups),
            "superposition": {
                "max_abs_err_m": float(fid_res["superposition"]["max_abs_err_m"]),
                "tol_m": float(fid_res["superposition"]["tol_m"]),
                "passed": bool(fid_res["superposition"]["passed"]),
            },
            "code_version": code_ver,
            "timings_s": {
                "load_main": round(t_load_main, 3),
                "load_rewired": round(t_load_rewired, 3),
                "fidelity": round(t_fid, 3),
                "deletion_curves": round(t_del, 3),
                "randomisation": round(t_rand, 3),
                "window_compute": round(t_win_total, 3),
            },
            "files": [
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
                "manifest.json",
            ],
        }
        (win_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        manifests[win_name] = manifest

    return manifests


# ---------------------------------------------------------------------------
# Pure summary and verdict rules (plan v3 §9 item 11)
# ---------------------------------------------------------------------------

def _med_iqr(values: np.ndarray) -> tuple[float, float, float]:
    arr = np.asarray(values, dtype=np.float64)
    fin = arr[np.isfinite(arr)]
    if len(fin) == 0:
        return float("nan"), float("nan"), float("nan")
    return (
        float(np.median(fin)),
        float(np.percentile(fin, 25)),
        float(np.percentile(fin, 75)),
    )


def fidelity_summary_stats(by_well_df: pd.DataFrame, max_sup_err_m: float | None = None) -> dict[str, Any]:
    fp_med, fp_q25, fp_q75 = _med_iqr(by_well_df["fidelity_plus_m"].to_numpy(dtype=np.float64))
    fm_med, fm_q25, fm_q75 = _med_iqr(by_well_df["fidelity_minus_m"].to_numpy(dtype=np.float64))
    if max_sup_err_m is None:
        sup_vals = by_well_df["superposition_max_err_m"].to_numpy(dtype=np.float64)
        sup_fin = sup_vals[np.isfinite(sup_vals)]
        max_sup_err_m = float(np.max(sup_fin)) if len(sup_fin) else float("nan")
    return {
        "n_wells": int(len(by_well_df)),
        "fid_plus_med": fp_med,
        "fid_plus_q25": fp_q25,
        "fid_plus_q75": fp_q75,
        "fid_minus_med": fm_med,
        "fid_minus_q25": fm_q25,
        "fid_minus_q75": fm_q75,
        "superposition_max_err_m": float(max_sup_err_m),
    }


def deletion_summary_stats(del_summary_df: pd.DataFrame) -> dict[str, Any]:
    """Summarise per-well deletion AUC differences by item 11's reading rule."""
    n_wells = int(len(del_summary_df))
    excl = del_summary_df["excluded"].astype(bool) if "excluded" in del_summary_df.columns else (
        del_summary_df["reason"].fillna("").astype(str).str.len() > 0
    )
    valid_df = del_summary_df[~excl].copy()
    diffs = valid_df["auc_minus_random_median"].to_numpy(dtype=np.float64)
    diffs = diffs[np.isfinite(diffs)]
    n_valid = int(len(diffs))
    n_excluded = n_wells - n_valid
    if n_valid == 0:
        return {
            "n_wells": n_wells,
            "n_valid": 0,
            "n_excluded": n_excluded,
            "diff_med": float("nan"),
            "diff_q25": float("nan"),
            "diff_q75": float("nan"),
            "n_gt_zero": 0,
            "share_gt_zero": float("nan"),
            "reading": "n/a (all excluded)",
        }
    d_med, d_q25, d_q75 = _med_iqr(diffs)
    n_gt = int(np.sum(diffs > 0.0))
    share_gt = float(n_gt / n_valid)
    reading = "better than chance" if share_gt > 0.5 else "not better than chance"
    return {
        "n_wells": n_wells,
        "n_valid": n_valid,
        "n_excluded": n_excluded,
        "diff_med": d_med,
        "diff_q25": d_q25,
        "diff_q75": d_q75,
        "n_gt_zero": n_gt,
        "share_gt_zero": share_gt,
        "reading": reading,
    }


def randomisation_summary_stats(pairs_df: pd.DataFrame) -> dict[str, Any]:
    """Summarise randomisation pairs per kind and apply item 11's pass/fail rule.

    Rule (plan v3 §9 item 11): ``passes`` if ``median(shuffled) < median(between_seed)``,
    else ``fails``.
    """
    by_kind: dict[str, dict[str, Any]] = {}
    for kind in ("shuffled", "between_seed", "rewired"):
        sub = pairs_df[pairs_df["kind"] == kind]
        sp = sub["spearman_abs"].to_numpy(dtype=np.float64)
        sp_fin = sp[np.isfinite(sp)]
        sa = sub["sign_agreement"].to_numpy(dtype=np.float64)
        sa_fin = sa[np.isfinite(sa)]
        mc = sub["mean_abs_change_m"].to_numpy(dtype=np.float64)
        mc_fin = mc[np.isfinite(mc)]
        by_kind[kind] = {
            "n": int(len(sub)),
            "n_finite_spearman": int(len(sp_fin)),
            "spearman_med": float(np.median(sp_fin)) if len(sp_fin) else float("nan"),
            "spearman_min": float(np.min(sp_fin)) if len(sp_fin) else float("nan"),
            "spearman_max": float(np.max(sp_fin)) if len(sp_fin) else float("nan"),
            "sign_agreement_med": float(np.median(sa_fin)) if len(sa_fin) else float("nan"),
            "mean_abs_change_med_m": float(np.median(mc_fin)) if len(mc_fin) else float("nan"),
        }

    sh_med = by_kind["shuffled"]["spearman_med"]
    bs_med = by_kind["between_seed"]["spearman_med"]
    verdict = "passes" if (np.isfinite(sh_med) and np.isfinite(bs_med) and sh_med < bs_med) else "fails"
    return {
        "by_kind": by_kind,
        "verdict": verdict,
    }


# ---------------------------------------------------------------------------
# Report & figures (strictly from saved files; never recomputes models)
# ---------------------------------------------------------------------------

def _load_saved_window(win_dir: Path) -> dict[str, Any]:
    manifest = json.loads((win_dir / "manifest.json").read_text(encoding="utf-8"))
    fid_by_well = pd.read_parquet(win_dir / "fidelity_by_well.parquet")
    del_summary = pd.read_parquet(win_dir / "deletion_summary.parquet")
    del_curves = pd.read_parquet(win_dir / "deletion_curves.parquet")
    del_rand = pd.read_parquet(win_dir / "deletion_random_curves.parquet")
    rand_pairs = pd.read_parquet(win_dir / "randomisation_pairs.parquet")
    return {
        "dir": win_dir,
        "manifest": manifest,
        "fidelity_by_well": fid_by_well,
        "deletion_summary": del_summary,
        "deletion_curves": del_curves,
        "deletion_random_curves": del_rand,
        "randomisation_pairs": rand_pairs,
        "fidelity_stats": fidelity_summary_stats(
            fid_by_well, manifest.get("superposition", {}).get("max_abs_err_m")
        ),
        "deletion_stats": deletion_summary_stats(del_summary),
        "randomisation_stats": randomisation_summary_stats(rand_pairs),
    }


def _style_ax(ax, *, grid_axis: str = "y") -> None:
    ax.set_facecolor(SURF)
    ax.tick_params(labelsize=9, colors=INK2)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.6)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("bottom", "left"):
        ax.spines[side].set_color(GRID)
    ax.set_axisbelow(True)


def _save_fig(fig, output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=DPI, facecolor=SURF)
    plt.close(fig)
    return output


def plot_randomisation(
    saved_windows: Mapping[str, Mapping[str, Any]],
    output: Path,
    *,
    dataset: str = DATASET,
) -> Path:
    """Draw ``r5_randomisation_<dataset>.png`` (Hybrid top row, Black-box pending bottom row)."""
    win_names = list(WINDOW_ORDER)
    with plt.rc_context({"font.size": 9, "text.color": INK, "axes.labelcolor": INK2}):
        fig, axes = plt.subplots(
            2,
            len(win_names),
            figsize=FIGSIZE_RANDOMISATION,
            facecolor=SURF,
            squeeze=False,
        )
        fig.subplots_adjust(left=0.09, right=0.97, top=0.86, bottom=0.09, wspace=0.22, hspace=0.42)

        kinds = ("shuffled", "between_seed", "rewired")
        kind_labels = ("Shuffled\n(encoder)", "Between-seed\n(trained pairs)", "Rewired\n(arm E draws)")
        kind_colors = (SERIES[1], SERIES[0], SERIES[2])
        rng = np.random.default_rng(0)

        for col, win_name in enumerate(win_names):
            ax_h = axes[0, col]
            _style_ax(ax_h, grid_axis="y")
            wlabel = WINDOW_LABELS.get(win_name, win_name)
            if win_name in saved_windows:
                wdata = saved_windows[win_name]
                pairs_df = wdata["randomisation_pairs"]
                rstats = wdata["randomisation_stats"]
                vals_list = []
                for pos, (kind, color) in enumerate(zip(kinds, kind_colors), start=1):
                    sub = pairs_df[pairs_df["kind"] == kind]["spearman_abs"].to_numpy(dtype=np.float64)
                    fin = sub[np.isfinite(sub)]
                    vals_list.append(fin)
                    if len(fin):
                        ax_h.boxplot(
                            [fin],
                            positions=[pos],
                            widths=0.42,
                            patch_artist=True,
                            showfliers=False,
                            medianprops={"color": INK, "linewidth": 1.6},
                            boxprops={"facecolor": color, "alpha": 0.22, "edgecolor": color, "linewidth": 1.1},
                            whiskerprops={"color": color, "linewidth": 1.1},
                            capprops={"color": color, "linewidth": 1.1},
                            zorder=2,
                        )
                        jitter = rng.uniform(-0.12, 0.12, size=len(fin))
                        ax_h.scatter(
                            pos + jitter,
                            fin,
                            color=color,
                            edgecolor=SURF,
                            linewidth=0.4,
                            s=28,
                            alpha=0.9,
                            zorder=3,
                        )
                all_fin = (
                    np.concatenate([v for v in vals_list if len(v)])
                    if any(len(v) for v in vals_list)
                    else np.array([0.0, 1.0])
                )
                d_min, d_max = float(np.min(all_fin)), float(np.max(all_fin))
                span = max(d_max - d_min, 0.05)
                if d_min >= 0.70:
                    y_lo = max(0.0, float(np.floor((d_min - 0.25 * span) * 20.0) / 20.0))
                    y_hi = min(1.03, max(1.015, d_max + 0.22 * span))
                else:
                    y_lo = min(-0.05, d_min - 0.12)
                    y_hi = max(1.05, d_max + 0.08)

                bs_med = rstats["by_kind"]["between_seed"]["spearman_med"]
                if np.isfinite(bs_med):
                    ax_h.axhline(bs_med, color=INK2, linestyle="--", linewidth=1.0, zorder=1)
                    ax_h.text(
                        0.52,
                        bs_med + 0.025 * (y_hi - y_lo),
                        f"between-seed med. = {bs_med:.3f}",
                        fontsize=7.8,
                        color=INK2,
                        ha="left",
                        va="bottom",
                        bbox={"facecolor": SURF, "edgecolor": "none", "alpha": 0.85, "pad": 1.0},
                    )
                ax_h.set_ylim(y_lo, y_hi)
                ax_h.set_xlim(0.45, 3.55)
                ax_h.set_xticks([1, 2, 3], kind_labels, fontsize=8.5)
                ax_h.set_title(
                    f"Hybrid-GNN v2 — {wlabel}\nitem 11 verdict: {rstats['verdict']}",
                    fontsize=9.5,
                    color=INK,
                    pad=6,
                )
            else:
                ax_h.text(
                    0.5, 0.5, "Hybrid window not run", transform=ax_h.transAxes,
                    ha="center", va="center", fontsize=9.5, color=INK2,
                )
                ax_h.set_xticks([])
                ax_h.set_title(f"Hybrid-GNN v2 — {wlabel}", fontsize=9.5, color=INK, pad=6)
            if col == 0:
                ax_h.set_ylabel("Spearman corr. of |attribution|", fontsize=9, color=INK2)

            # Bottom row: reserved panel for Black-box Hetero-STGNN (pending final fits).
            ax_b = axes[1, col]
            _style_ax(ax_b, grid_axis="y")
            ax_b.set_xlim(0.45, 3.55)
            ax_b.set_ylim(-0.05, 1.05)
            ax_b.set_xticks([1, 2, 3], ("Shuffled\n(all layers)", "Between-seed\n(trained pairs)", "Arm D vs C\n(graph)"), fontsize=8.5)
            ax_b.text(
                0.5,
                0.5,
                "Black box (Hetero-STGNN): pending\n(final fits not yet available)",
                transform=ax_b.transAxes,
                ha="center",
                va="center",
                fontsize=9.5,
                color=INK2,
                style="italic",
            )
            ax_b.set_title(f"Black-box Hetero-STGNN — {wlabel}\n(pending)", fontsize=9.5, color=INK2, pad=6)
            if col == 0:
                ax_b.set_ylabel("Spearman corr. of |attribution|", fontsize=9, color=INK2)

        fig.suptitle(
            f"Gate R5 randomisation sanity check ({dataset}; exploratory: informed by v4 test scores)",
            fontsize=10.5,
            color=INK,
            y=0.97,
        )
        return _save_fig(fig, output)


def plot_deletion(
    saved_windows: Mapping[str, Mapping[str, Any]],
    output: Path,
    *,
    dataset: str = DATASET,
) -> Path:
    """Draw ``r5_deletion_<dataset>.png`` (exact median curve vs random median & IQR band)."""
    win_names = list(WINDOW_ORDER)
    with plt.rc_context({"font.size": 9, "text.color": INK, "axes.labelcolor": INK2}):
        fig, axes = plt.subplots(
            1,
            len(win_names),
            figsize=FIGSIZE_DELETION,
            facecolor=SURF,
            squeeze=False,
        )
        fig.subplots_adjust(left=0.09, right=0.97, top=0.79, bottom=0.16, wspace=0.22)

        for col, win_name in enumerate(win_names):
            ax = axes[0, col]
            _style_ax(ax, grid_axis="y")
            ax.grid(axis="x", color=GRID, linewidth=0.4)
            wlabel = WINDOW_LABELS.get(win_name, win_name)

            if win_name not in saved_windows:
                ax.text(
                    0.5, 0.5, "Hybrid window not run", transform=ax.transAxes,
                    ha="center", va="center", fontsize=9.5, color=INK2,
                )
                ax.set_title(f"{wlabel}", fontsize=9.5, color=INK)
                continue

            wdata = saved_windows[win_name]
            c_df = wdata["deletion_curves"]
            r_df = wdata["deletion_random_curves"]
            dstats = wdata["deletion_stats"]

            valid_c = c_df[~c_df["excluded"].astype(bool)]
            valid_r = r_df[~r_df["excluded"].astype(bool)]
            steps = sorted(int(s) for s in valid_c["step"].unique())

            exact_med = []
            rand_med = []
            rand_q25 = []
            rand_q75 = []
            for st in steps:
                ev = valid_c.loc[valid_c["step"] == st, "frac_removed"].to_numpy(dtype=np.float64)
                ev = ev[np.isfinite(ev)]
                exact_med.append(float(np.median(ev)) if len(ev) else float("nan"))

                rv = valid_r.loc[valid_r["step"] == st, "frac_removed"].to_numpy(dtype=np.float64)
                rv = rv[np.isfinite(rv)]
                if len(rv):
                    rand_med.append(float(np.median(rv)))
                    rand_q25.append(float(np.percentile(rv, 25)))
                    rand_q75.append(float(np.percentile(rv, 75)))
                else:
                    rand_med.append(float("nan"))
                    rand_q25.append(float("nan"))
                    rand_q75.append(float("nan"))

            st_arr = np.asarray(steps, dtype=np.float64)
            ax.fill_between(
                st_arr,
                rand_q25,
                rand_q75,
                color=SERIES[1],
                alpha=0.20,
                label="Random orders (IQR)",
                zorder=1,
            )
            ax.plot(
                st_arr,
                rand_med,
                color=SERIES[1],
                linestyle="--",
                marker="s",
                markersize=4.5,
                linewidth=1.5,
                label="Random orders (median)",
                zorder=2,
            )
            ax.plot(
                st_arr,
                exact_med,
                color=SERIES[0],
                linestyle="-",
                marker="o",
                markersize=5.0,
                linewidth=2.0,
                label="Hybrid exact ranking (median)",
                zorder=3,
            )

            ax.xaxis.set_major_locator(MaxNLocator(integer=True))
            ax.set_xticks(steps)
            ax.set_xlabel("Number of driver groups removed", fontsize=9, color=INK2)
            if col == 0:
                ax.set_ylabel("Fraction of total head anomaly removed", fontsize=9, color=INK2)
            ax.set_title(
                f"Hybrid-GNN v2 — {wlabel}\n"
                f"median ΔAUC = {dstats['diff_med']:+.3f} | > 0: {dstats['n_gt_zero']}/{dstats['n_valid']} "
                f"({dstats['reading']})",
                fontsize=9.0,
                color=INK,
                pad=6,
            )
            ax.legend(loc="lower right", fontsize=8.0, frameon=True, facecolor=SURF, edgecolor="none", framealpha=0.88)

        fig.suptitle(
            f"Gate R5 deletion curves ({dataset}; exploratory — black-box curves pending final fits)",
            fontsize=10.5,
            color=INK,
            y=0.96,
        )
        return _save_fig(fig, output)


def _fmt_med_iqr(med: float, q25: float, q75: float, digits: int = 3) -> str:
    if not (np.isfinite(med) and np.isfinite(q25) and np.isfinite(q75)):
        return "n/a"
    return f"{med:.{digits}f} [{q25:.{digits}f}, {q75:.{digits}f}]"


def _fmt_med_range(med: float, lo: float, hi: float, digits: int = 3) -> str:
    if not (np.isfinite(med) and np.isfinite(lo) and np.isfinite(hi)):
        return "n/a"
    return f"{med:.{digits}f} [{lo:.{digits}f}, {hi:.{digits}f}]"


def render_markdown(
    saved_windows: Mapping[str, Mapping[str, Any]],
    *,
    dataset: str = DATASET,
    fig_rand_rel: str = "../reports/figures/r5_randomisation_v5.png",
    fig_del_rel: str = "../reports/figures/r5_deletion_v5.png",
) -> str:
    """Render ``docs/xai_benchmark_<dataset>.md`` strictly from saved window payloads."""
    first_manifest = next(iter(saved_windows.values()))["manifest"]
    main_run = first_manifest["runs"]["main"]
    main_seeds = first_manifest["seeds"]["main"]
    rew_runs = first_manifest["runs"]["rewired"]
    rew_seeds = first_manifest["seeds"]["rewired"]
    n_wells = first_manifest["n_wells"]
    ref_name = first_manifest["reference"]
    groups = ", ".join(f"`{g}`" for g in first_manifest["groups"])
    rew_seed_counts = sorted({len(v) for v in rew_seeds.values()})
    rew_seed_desc = (
        f"{rew_seed_counts[0]} seeds per draw"
        if len(rew_seed_counts) == 1
        else f"seeds per draw: {rew_seed_counts}"
    )

    win_desc_parts = []
    for wn in WINDOW_ORDER:
        if wn in saved_windows:
            w0, w1 = saved_windows[wn]["manifest"]["window"]
            win_desc_parts.append(f"{WINDOW_LABELS[wn]}: `{w0}` to `{w1}`")
        else:
            w0, w1 = WINDOWS[wn]
            win_desc_parts.append(f"{WINDOW_LABELS[wn]}: `{w0}` to `{w1}` (not yet run)")

    lines: list[str] = [
        f"# Gate R5 explanation benchmark (`{dataset}`)",
        "",
        f"> **Status:** {EXPLORATORY_LABEL}.",
        "",
        "Gate R5 explanation benchmark (`docs/analysis_plan_v3.md` §9 item 11). "
        "This report covers the **hybrid half** (`Hybrid-GNN v2`, replay only; no fitting); "
        "black-box (`Hetero-STGNN`) rows are marked pending until final fits exist.",
        "",
        "- **Main hybrid run:** "
        f"`{main_run}` ({len(main_seeds)} seeds: `{main_seeds[0]}..{main_seeds[-1]}`)"
        if main_seeds
        else f"- **Main hybrid run:** `{main_run}`",
        f"- **Rewired arm-E runs:** {', '.join(f'`{r}`' for r in rew_runs)} ({len(rew_runs)} draws, {rew_seed_desc})"
        if rew_runs
        else "- **Rewired arm-E runs:** none",
        f"- **Wells:** {n_wells} core wells",
        f"- **Windows:** {'; '.join(win_desc_parts)}",
        f"- **Reference:** `{ref_name}` (average-year forcing over the training window)",
        f"- **Intervenable report groups:** {groups} (residual never intervened on)",
        f"- **Random seed (randomisation & deletion baselines):** `{first_manifest['rand_seed']}` "
        f"(`n_random = {first_manifest['n_random']}`)",
        "- **Generation commands:**",
        f"  - `PYTHONIOENCODING=utf-8 PFE_DATASET={dataset} .venv/bin/python -m src.explain.r5_xai hybrid --window both --allow-test-period`",
        f"  - `PYTHONIOENCODING=utf-8 PFE_DATASET={dataset} .venv/bin/python -m src.explain.r5_xai report`",
        "",
        "## How to read this",
        "",
        "Each table tests a different property of a model's explanations in input space, replacing a driver group's "
        "inputs with their average-year seasonal forcing over the full causal memory window:",
        "",
        "- **Fidelity+/− (Table 1)** checks necessity and sufficiency of the largest attributed driver group for each "
        "well (Azzolin et al., arXiv:2406.15156). *Fidelity+* is the absolute shift in simulated head (m) when that top "
        "group is removed (set to its seasonal reference); *fidelity−* is the absolute shift when every other group is "
        "removed and only the top group is kept. The *largest superposition error* is the worst discrepancy between "
        "summing single-group removals and removing all groups together (exact up to float precision on the additive hybrid).",
        "- **Deletion curves (Table 2)** rank each well's five intervenable driver groups by the magnitude of their "
        "attributed contribution, remove them one by one, and measure the fraction of the total head anomaly removed at "
        "each step. The area under that normalised curve (AUC) is compared against the median AUC of 20 seeded random "
        "removal orders; wells whose total head anomaly is near zero are excluded by the NaN guard. By plan v3 §9 item 11, "
        "a ranking reads *better than chance* when `AUC − median(random AUC) > 0` at more than half of the non-excluded wells.",
        "- **Randomisation sanity check (Table 3)** tests whether attributions depend on learned weights rather than only "
        "on the input forcing anomalies (Adebayo et al. 2018, arXiv:1810.03292). Per-`(well, group)` attributions are "
        "compared using the Spearman rank correlation of `|attribution|`, sign agreement, and mean absolute change (m) "
        "for: (i) each trained seed against the same seed with its parameter encoder shuffled (`shuffled`), (ii) pairs of "
        "distinct trained seeds (`between_seed`, measuring normal seed-to-seed spread without randomisation), and (iii) "
        "the main run's seed-mean attributions against each refitted degree-preserving rewired arm-E draw (`rewired`, "
        "descriptive). By plan v3 §9 item 11, the check **passes** if `median(shuffled) < median(between_seed)`, else **fails**.",
        "",
        "## Table 1 — Fidelity+/−",
        "",
        "| Model | Window | Wells | Fidelity+ median [IQR] (m) | Fidelity− median [IQR] (m) | Largest superposition error (m) |",
        "|---|---|---:|---:|---:|---:|",
    ]

    for wn in WINDOW_ORDER:
        wlbl = WINDOW_LABELS[wn]
        if wn in saved_windows:
            fs = saved_windows[wn]["fidelity_stats"]
            lines.append(
                f"| Hybrid-GNN v2 | {wlbl} | {fs['n_wells']} | "
                f"{_fmt_med_iqr(fs['fid_plus_med'], fs['fid_plus_q25'], fs['fid_plus_q75'])} | "
                f"{_fmt_med_iqr(fs['fid_minus_med'], fs['fid_minus_q25'], fs['fid_minus_q75'])} | "
                f"{fs['superposition_max_err_m']:.2e} |"
            )
        else:
            lines.append(f"| Hybrid-GNN v2 | {wlbl} | — | pending (not yet run) | — | — |")
    for wn in WINDOW_ORDER:
        wlbl = WINDOW_LABELS[wn]
        lines.append(f"| Black-box Hetero-STGNN | {wlbl} | — | {BLACKBOX_PENDING_TEXT} | — | — |")

    lines.extend(
        [
            "",
            "## Table 2 — Deletion curves",
            "",
            "| Model | Window | Median (AUC − random median AUC) | Share of wells > 0 | Excluded by guard | Item-11 reading |",
            "|---|---|---:|---:|---:|---|",
        ]
    )

    for wn in WINDOW_ORDER:
        wlbl = WINDOW_LABELS[wn]
        if wn in saved_windows:
            ds = saved_windows[wn]["deletion_stats"]
            diff_s = f"{ds['diff_med']:+.4f}" if np.isfinite(ds["diff_med"]) else "n/a"
            share_s = (
                f"{ds['n_gt_zero']}/{ds['n_valid']} ({100.0 * ds['share_gt_zero']:.1f} %)"
                if np.isfinite(ds["share_gt_zero"])
                else "n/a"
            )
            lines.append(
                f"| Hybrid-GNN v2 | {wlbl} | {diff_s} | {share_s} | "
                f"{ds['n_excluded']}/{ds['n_wells']} | {ds['reading']} |"
            )
        else:
            lines.append(f"| Hybrid-GNN v2 | {wlbl} | pending (not yet run) | — | — | — |")
    for wn in WINDOW_ORDER:
        wlbl = WINDOW_LABELS[wn]
        lines.append(f"| Black-box Hetero-STGNN | {wlbl} | {BLACKBOX_PENDING_TEXT} | — | — | — |")

    lines.extend(
        [
            "",
            "## Table 3 — Randomisation sanity check",
            "",
            "| Model | Window | Comparison | n | Spearman \\|attr\\| median [min, max] | Sign agreement (median) | Mean \\|Δ\\| median (m) | Verdict (item 11) |",
            "|---|---|---|---:|---:|---:|---:|---|",
        ]
    )

    kind_display = (
        ("shuffled", "shuffled (encoder)"),
        ("between_seed", "between-seed (trained pairs)"),
        ("rewired", "rewired (arm E draws)"),
    )
    for wn in WINDOW_ORDER:
        wlbl = WINDOW_LABELS[wn]
        if wn in saved_windows:
            rs = saved_windows[wn]["randomisation_stats"]
            verdict = rs["verdict"]
            for kind, k_label in kind_display:
                ks = rs["by_kind"][kind]
                sp_s = _fmt_med_range(ks["spearman_med"], ks["spearman_min"], ks["spearman_max"])
                sa_s = f"{ks['sign_agreement_med']:.3f}" if np.isfinite(ks["sign_agreement_med"]) else "n/a"
                mc_s = f"{ks['mean_abs_change_med_m']:.4f}" if np.isfinite(ks["mean_abs_change_med_m"]) else "n/a"
                v_cell = (
                    f"**{verdict}** (`shuffled < between_seed`)"
                    if kind == "shuffled"
                    else ("reference" if kind == "between_seed" else "descriptive")
                )
                lines.append(
                    f"| Hybrid-GNN v2 | {wlbl} | {k_label} | {ks['n']} | {sp_s} | {sa_s} | {mc_s} | {v_cell} |"
                )
        else:
            lines.append(f"| Hybrid-GNN v2 | {wlbl} | — | — | pending (not yet run) | — | — | — |")
    for wn in WINDOW_ORDER:
        wlbl = WINDOW_LABELS[wn]
        lines.append(f"| Black-box Hetero-STGNN | {wlbl} | — | — | {BLACKBOX_PENDING_TEXT} | — | — | — |")

    lines.extend(
        [
            "",
            "## Figures",
            "",
            f"![Gate R5 randomisation sanity check]({fig_rand_rel})",
            "",
            "*Figure 1.* Per-window Spearman rank correlation of `|attribution|` for encoder-shuffled seeds, "
            "between-seed pairs, and arm-E rewired draws (points over boxes; dashed line at the between-seed median; "
            "hybrid y-axis zoomed to the data range to show separation clearly). "
            "Exploratory v5 results; black-box panels are reserved for the final `Hetero-STGNN` fits.",
            "",
            f"![Gate R5 deletion curves]({fig_del_rel})",
            "",
            "*Figure 2.* Per-window median normalised deletion curve of the hybrid exact-contribution ranking across "
            "non-excluded core wells against the median and interquartile band of 20 seeded random removal orders "
            "across non-excluded wells. Exploratory v5 results; black-box curves are pending final fits.",
            "",
        ]
    )
    return "\n".join(lines)


def generate_report(
    *,
    in_dir: str | Path | None = None,
    md_path: str | Path | None = None,
    fig_dir: str | Path | None = None,
    dataset: str = DATASET,
) -> dict[str, Any]:
    """Build ``docs/xai_benchmark_<dataset>.md`` and the two PNG figures strictly from saved files."""
    base_dir = Path(in_dir) if in_dir is not None else default_out_dir(dataset)
    saved_windows: dict[str, dict[str, Any]] = {}
    for wn in WINDOW_ORDER:
        wdir = base_dir / f"hybrid_{wn}"
        if (wdir / "manifest.json").is_file():
            saved_windows[wn] = _load_saved_window(wdir)
    if not saved_windows:
        raise FileNotFoundError(
            f"No saved hybrid benchmark windows found under {base_dir} "
            "(expected hybrid_primary/manifest.json and/or hybrid_secondary/manifest.json)"
        )

    out_md = Path(md_path) if md_path is not None else default_md_path(dataset)
    figs = default_fig_paths(FIGURES if fig_dir is None else fig_dir, dataset=dataset)

    fig_rand = plot_randomisation(saved_windows, figs["randomisation"], dataset=dataset)
    fig_del = plot_deletion(saved_windows, figs["deletion"], dataset=dataset)

    try:
        fig_rand_rel = str(fig_rand.resolve().relative_to(out_md.resolve().parent))
    except ValueError:
        fig_rand_rel = f"../reports/figures/{fig_rand.name}"
    try:
        fig_del_rel = str(fig_del.resolve().relative_to(out_md.resolve().parent))
    except ValueError:
        fig_del_rel = f"../reports/figures/{fig_del.name}"

    md_text = render_markdown(
        saved_windows,
        dataset=dataset,
        fig_rand_rel=fig_rand_rel,
        fig_del_rel=fig_del_rel,
    )
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(md_text, encoding="utf-8")

    return {
        "markdown": out_md,
        "figure_randomisation": fig_rand,
        "figure_deletion": fig_del,
        "windows": saved_windows,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Gate R5 explanation benchmark runner and report builder (plan v3 §9 item 11)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_hyb = sub.add_parser("hybrid", help="Run the hybrid half (replay only; saves parquet + manifest).")
    p_hyb.add_argument(
        "--window",
        choices=("primary", "secondary", "both"),
        default="both",
        help="Pre-registered window(s) to evaluate (default: both).",
    )
    p_hyb.add_argument(
        "--allow-test-period",
        action="store_true",
        default=False,
        help="Required flag to open the 2023-2024 test-period windows (Gate R4 passed 2026-12-14).",
    )
    p_hyb.add_argument(
        "--out",
        default=None,
        help="Output root directory (default: results/<dataset>/r5_xai).",
    )
    p_hyb.add_argument(
        "--seeds",
        default="all",
        help="Main-run seeds to evaluate: 'all' or comma-separated list like '0' or '0,1' (default: all).",
    )
    p_hyb.add_argument(
        "--dataset",
        default=DATASET,
        help=f"Dataset version (default: {DATASET}).",
    )

    p_rep = sub.add_parser("report", help="Build Markdown report and figures from saved files only.")
    p_rep.add_argument(
        "--out",
        default=None,
        help="Saved results root directory to read from (default: results/<dataset>/r5_xai).",
    )
    p_rep.add_argument(
        "--md",
        default=None,
        help="Output Markdown path (default: docs/xai_benchmark_<dataset>.md).",
    )
    p_rep.add_argument(
        "--fig-dir",
        default=None,
        help="Output directory for PNG figures (default: reports/figures).",
    )
    p_rep.add_argument(
        "--dataset",
        default=DATASET,
        help=f"Dataset version (default: {DATASET}).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "hybrid":
            manifests = run_hybrid(
                window=args.window,
                allow_test_period=args.allow_test_period,
                out_dir=args.out,
                dataset=args.dataset,
                seeds=args.seeds,
            )
            for wn, mf in manifests.items():
                print(
                    f"[r5_xai hybrid] wrote {wn}: {mf['n_wells']} wells, "
                    f"window_compute={mf['timings_s']['window_compute']:.1f}s"
                )
        elif args.command == "report":
            res = generate_report(
                in_dir=args.out,
                md_path=args.md,
                fig_dir=args.fig_dir,
                dataset=args.dataset,
            )
            print(f"[r5_xai report] wrote {res['markdown']}")
            print(f"[r5_xai report] wrote {res['figure_randomisation']}")
            print(f"[r5_xai report] wrote {res['figure_deletion']}")
    except (ValueError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
