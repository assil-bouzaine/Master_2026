"""Gate R5 explanation benchmark runner, Markdown report, and figures (plan v3 §9 item 11).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.r5_xai \\
        hybrid --window both --allow-test-period
    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.r5_xai \\
        blackbox --window both --allow-test-period --device cuda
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
   or kept alone (sufficiency, ``fidelity-``), alongside the superposition error.
2. **Deletion curves**: removes the five intervenable report groups (``configs/explain_groups.csv``;
   the fixed seasonal residual is never intervened on) — and, for the black box, also the 20
   largest driver nodes — in order of ``|stated attribution|``, compares the area under the
   normalised curve against 20 seeded random orders, and checks whether
   ``AUC - median(random AUC) > 0`` at more than half of the non-excluded wells.
3. **Randomisation sanity check** (Adebayo et al. 2018, arXiv:1810.03292): compares per-
   ``(well, group)`` attributions via Spearman correlation of ``|attribution|``, sign agreement,
   and mean absolute change (m) across:
   (i) each trained seed against the same seed with its parameter encoder shuffled (hybrid) or
   every layer shuffled (black box) (``n`` rows);
   (ii) the main run's seed-mean attributions against each of the five degree-preserving rewired
   arm-E draws for the hybrid (5 rows, descriptive) or against arm C for the black box (1 row,
   descriptive);
   (iii) every pair of distinct trained seeds of the main run (``n*(n-1)/2`` rows), measuring
   training-seed variability without randomisation.
   By item 11's rule, the check **passes** if ``median(shuffled) < median(between_seed)``.
4. **Black-box relations (descriptive):** edge-mask GNNExplainer (Ying et al. 2019,
   arXiv:1903.03894) and deterministic relation occlusion aggregated by canonical relation.

This module implements both the **hybrid half** (replay only: no model fitting) and the
**black-box half** (``Hetero-STGNN``, designed to run on the Colab L4 machine type that made the
fits) and generates Gate R5's benchmark report (``docs/xai_benchmark_v5.md``) and two figures
(``reports/figures/r5_randomisation_v5.png``, ``reports/figures/r5_deletion_v5.png``) strictly
from saved parquet and JSON files, keeping clearly marked pending slots for any black-box window
whose saved outputs are not yet present.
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
import torch

from src.analysis.baseline_report import GRID, INK, INK2, SERIES, SURF
from src.config import DATASET, FIGURES, RESULTS_DIR, ROOT
from src.explain import blackbox as BB
from src.explain import case_studies as CS_MOD
from src.explain import contributions as C
from src.explain import faithfulness as FF
from src.explain import xai_bench as XB
from src.models import hetero_stgnn as ST
from src.models.manifest import code_version as repo_code_version

MAIN_RUN = "p5_M2_D_r1"
REWIRED_RUNS: tuple[str, ...] = (
    "p5_M3_Edeg0_r1",
    "p5_M3_Edeg1_r1",
    "p5_M3_Edeg2_r1",
    "p5_M3_Edeg3_r1",
    "p5_M3_Edeg4_r1",
)
BLACKBOX_RUNS: dict[str, str] = {"D": "hstgnn_D", "C": "hstgnn_C"}
TOP_K_NODES = 20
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

def _format_ranking_unit(unit: Any) -> str:
    if isinstance(unit, tuple) and len(unit) == 2:
        return f"{unit[0]}:{unit[1]}"
    return str(unit)


def build_deletion_tables(
    curves: Mapping[str, Mapping[str, Any]],
    *,
    model: str,
    window: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Convert ``hybrid_deletion_curves`` or ``blackbox_deletion_curves`` output into DataFrames."""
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
                "ranking": ",".join(_format_ranking_unit(u) for u in cv["ranking"]),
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
# Black-box computations (Hetero-STGNN, designed for Colab L4 / CPU tests)
# ---------------------------------------------------------------------------

def _resolve_torch_device(device: str | torch.device) -> torch.device:
    dev = torch.device(device)
    if dev.type == "cuda" and not torch.cuda.is_available():
        raise ValueError("Requested --device cuda, but torch.cuda.is_available() is False")
    return dev


def _forward_preds_for_window_m(
    net: torch.nn.Module,
    data: Mapping[str, Any],
    graph_data: Any,
    t_idx: np.ndarray,
    *,
    device: torch.device,
    crop_weeks: bool | str = "window",
) -> np.ndarray:
    """Run plain fp32/model-dtype forward pass with autocast disabled; return ``(N_wells, len(t_idx))`` in metres."""
    start, stop = BB._resolve_crop_bounds(net, data, t_idx, crop_weeks)
    t_idx_rel = t_idx - start
    param = next(net.parameters(), None)
    dtype = param.dtype if param is not None and param.is_floating_point() else torch.float32

    net.eval()
    net = net.to(device)
    gd_dev = ST._graph_to_device(graph_data, device, dtype=dtype) if graph_data is not None else None
    x_dev = ST._to_device_dict(BB._slice_x_dyn(data["x_dyn"], start, stop), device, dtype=dtype)
    with torch.no_grad(), torch.autocast(device_type=device.type, enabled=False):
        y_hat = net(x_dev, gd_dev).detach().cpu().numpy().astype(np.float64)

    y_win = y_hat[:, t_idx_rel]
    n_wells = y_win.shape[0]
    preds_m = np.empty_like(y_win, dtype=np.float64)
    for wi in range(n_wells):
        mu_w, sd_safe_w = BB._well_stats_for(data, wi)
        preds_m[wi] = mu_w + sd_safe_w * y_win[wi]
    return preds_m


def check_blackbox_replay(
    loaded: Mapping[str, Any],
    checked_windows: Mapping[str, tuple[str, str]],
    wells: Sequence[str],
    *,
    device: torch.device,
    crop_weeks: bool | str = "window",
) -> dict[str, Any]:
    """Compare each loaded seed's plain forward pass against saved predictions over the evaluated windows.

    Computes the largest ``|forward_m - saved_m|`` (metres) over all weeks of ``checked_windows``
    for ``wells``. Never raises on missing prediction parquets or large differences: reports
    everything plainly so the manifest records whether the explained model is the scored model.
    """
    run_dir: Path = loaded["run_dir"]
    data = loaded["data"]
    gd = loaded["graph_data"]
    seeds = sorted(int(s) for s in loaded["seeds"])
    codes = list(data["codes"])
    code_to_idx = {c: i for i, c in enumerate(codes)}
    well_indices = [code_to_idx[c] for c in wells]
    weeks_idx = pd.DatetimeIndex(data["weeks"])

    win_t_idx: dict[str, np.ndarray] = {}
    win_week_ts: dict[str, set[pd.Timestamp]] = {}
    all_week_ts: set[pd.Timestamp] = set()
    for wn, target in checked_windows.items():
        t_idx, _ = BB._target_week_indices(weeks_idx, target)
        win_t_idx[wn] = t_idx
        ts_set = {pd.Timestamp(weeks_idx[i]) for i in t_idx}
        win_week_ts[wn] = ts_set
        all_week_ts.update(ts_set)

    # Precompute mu and sd_safe lookup for the selected wells.
    well_stats = {c: BB._well_stats_for(data, code_to_idx[c]) for c in wells}

    per_seed_overall: dict[str, float | None] = {}
    by_window_per_seed: dict[str, dict[str, float | None]] = {wn: {} for wn in checked_windows}
    missing_seeds: list[int] = []
    # Collect per-seed forward predictions per window for optional predictions.parquet cross-check.
    fwd_by_win_seed: dict[str, list[np.ndarray]] = {wn: [] for wn in checked_windows}

    for s in seeds:
        net = loaded["seed_models"][s]
        fwd_win_m: dict[str, np.ndarray] = {}
        for wn, t_idx in win_t_idx.items():
            full_m = _forward_preds_for_window_m(net, data, gd, t_idx, device=device, crop_weeks=crop_weeks)
            sub_m = full_m[well_indices, :]  # (len(wells), len(t_idx))
            fwd_win_m[wn] = sub_m
            fwd_by_win_seed[wn].append(sub_m)

        seed_pq = run_dir / f"seed_{s}.parquet"
        if not seed_pq.is_file():
            missing_seeds.append(int(s))
            per_seed_overall[str(s)] = None
            for wn in checked_windows:
                by_window_per_seed[wn][str(s)] = None
            continue

        saved_df = pd.read_parquet(seed_pq)
        saved_df["week"] = pd.to_datetime(saved_df["week"])
        saved_df = saved_df[
            saved_df["code_bss"].isin(wells) & saved_df["week"].isin(all_week_ts)
        ]
        saved_lookup: dict[tuple[str, pd.Timestamp], float] = {}
        for rec in saved_df.itertuples(index=False):
            z_val = float(rec.z)
            if np.isfinite(z_val):
                mu_w, sd_w = well_stats[str(rec.code_bss)]
                saved_lookup[(str(rec.code_bss), pd.Timestamp(rec.week))] = mu_w + sd_w * z_val

        seed_max: float | None = None
        for wn, t_idx in win_t_idx.items():
            w_max: float | None = None
            sub_m = fwd_win_m[wn]
            for row_i, code in enumerate(wells):
                for col_j, wk_i in enumerate(t_idx):
                    key = (code, pd.Timestamp(weeks_idx[wk_i]))
                    if key in saved_lookup:
                        diff = abs(float(sub_m[row_i, col_j]) - saved_lookup[key])
                        w_max = diff if w_max is None else max(w_max, diff)
            by_window_per_seed[wn][str(s)] = w_max
            if w_max is not None:
                seed_max = w_max if seed_max is None else max(seed_max, w_max)
        per_seed_overall[str(s)] = seed_max

    finite_seed_maxes = [v for v in per_seed_overall.values() if v is not None and np.isfinite(v)]
    overall_max = float(max(finite_seed_maxes)) if finite_seed_maxes else None

    # Optional cross-check of the loaded seeds' mean against predictions.parquet if present.
    pred_pq_max: float | None = None
    pred_pq = run_dir / "predictions.parquet"
    if pred_pq.is_file() and seeds:
        pdf = pd.read_parquet(pred_pq)
        pdf["week"] = pd.to_datetime(pdf["week"])
        pdf = pdf[pdf["code_bss"].isin(wells) & pdf["week"].isin(all_week_ts)]
        pred_lookup = {
            (str(rec.code_bss), pd.Timestamp(rec.week)): float(rec.pred)
            for rec in pdf.itertuples(index=False)
            if np.isfinite(float(rec.pred))
        }
        for wn, t_idx in win_t_idx.items():
            mean_m = np.mean(np.stack(fwd_by_win_seed[wn], axis=0), axis=0)
            for row_i, code in enumerate(wells):
                for col_j, wk_i in enumerate(t_idx):
                    key = (code, pd.Timestamp(weeks_idx[wk_i]))
                    if key in pred_lookup:
                        diff = abs(float(mean_m[row_i, col_j]) - pred_lookup[key])
                        pred_pq_max = diff if pred_pq_max is None else max(pred_pq_max, diff)

    return {
        "source": "seed_<k>.parquet",
        "crop_weeks": str(crop_weeks),
        "n_wells_checked": int(len(wells)),
        "n_weeks_checked": int(len(all_week_ts)),
        "by_window_n_weeks": {wn: int(len(t_idx)) for wn, t_idx in win_t_idx.items()},
        "per_seed_max_abs_diff_m": per_seed_overall,
        "by_window_per_seed_max_abs_diff_m": by_window_per_seed,
        "max_abs_diff_m": overall_max,
        "missing_prediction_seeds": missing_seeds,
        "seed_mean_vs_predictions_parquet_max_abs_diff_m": pred_pq_max,
    }


def compute_blackbox_randomisation(
    d_loaded: Mapping[str, Any],
    c_loaded: Mapping[str, Any],
    *,
    d_x_ref: Mapping[str, np.ndarray],
    c_x_ref: Mapping[str, np.ndarray],
    ig_d_by_seed: Mapping[int, dict[str, Any]],
    target: tuple[str, str],
    wells: list[str],
    groups: Sequence[str],
    window_name: str,
    rand_seed: int = RAND_SEED,
    n_steps: int = BB.DEFAULT_IG_STEPS,
    ig_method: str = BB.DEFAULT_IG_METHOD,
    device: torch.device | str | None = None,
    crop_weeks: bool | str = "window",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Compute all three Adebayo randomisation comparisons for black-box ``HeteroSTGNN`` on one window.

    Reuses ``ig_d_by_seed`` (from fidelity) for arm D's trained seeds. Returns
    ``(pairs_df, trained_per_seed_df, shuffled_per_seed_df, other_graph_per_seed_df)``.
    """
    keep_groups = set(str(g) for g in groups)
    d_seeds = sorted(int(s) for s in d_loaded["seeds"])
    c_seeds = sorted(int(s) for s in c_loaded["seeds"])
    d_data, d_gd = d_loaded["data"], d_loaded["graph_data"]
    c_data, c_gd = c_loaded["data"], c_loaded["graph_data"]
    c_run_name = c_loaded["run_dir"].name

    trained_by_seed: dict[int, pd.DataFrame] = {}
    trained_parts: list[pd.DataFrame] = []
    shuffled_parts: list[pd.DataFrame] = []
    pair_rows: list[dict[str, Any]] = []

    # (i) Shuffled: per seed s of D, trained seed s vs all-layer shuffled seed s.
    for s in d_seeds:
        tr_raw = ig_d_by_seed[s]["by_group"]
        tr_df = tr_raw[tr_raw["report_group"].isin(keep_groups)][
            ["code_bss", "report_group", "attr_m"]
        ].reset_index(drop=True)
        trained_by_seed[s] = tr_df
        trained_parts.append(tr_df.assign(seed=int(s)))

        shuf_net = XB.randomise(
            d_loaded["seed_models"][s],
            mode="shuffle",
            seed=int(rand_seed) + int(s),
            module_names=None,
        )
        sh_ig = BB.integrated_gradients(
            shuf_net,
            d_data,
            d_gd,
            target,
            wells=wells,
            x_ref=d_x_ref,
            n_steps=n_steps,
            method=ig_method,
            device=device,
            crop_weeks=crop_weeks,
        )
        sh_raw = sh_ig["by_group"]
        sh_df = sh_raw[sh_raw["report_group"].isin(keep_groups)][
            ["code_bss", "report_group", "attr_m"]
        ].reset_index(drop=True)
        shuffled_parts.append(sh_df.assign(seed=int(s)))

        sim = XB.compare_attributions(
            tr_df, sh_df, value_col="attr_m", exclude_residual=True, groups=groups
        )
        pair_rows.append(
            {
                "kind": "shuffled",
                "model": "blackbox",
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

    d_mean_df = (
        trained_per_seed_df.groupby(["code_bss", "report_group"], sort=True)["attr_m"]
        .mean()
        .reset_index()
    )

    # (ii) Other graph: arm D seed-mean vs arm C seed-mean (1 row; draw empty).
    c_parts: list[pd.DataFrame] = []
    for s in c_seeds:
        c_ig = BB.integrated_gradients(
            c_loaded["seed_models"][s],
            c_data,
            c_gd,
            target,
            wells=wells,
            x_ref=c_x_ref,
            n_steps=n_steps,
            method=ig_method,
            device=device,
            crop_weeks=crop_weeks,
        )
        c_raw = c_ig["by_group"]
        c_df = c_raw[c_raw["report_group"].isin(keep_groups)][
            ["code_bss", "report_group", "attr_m"]
        ].reset_index(drop=True)
        c_parts.append(c_df.assign(seed=int(s), run=str(c_run_name)))

    other_graph_per_seed_df = pd.concat(c_parts, ignore_index=True)[
        ["seed", "run", "code_bss", "report_group", "attr_m"]
    ]
    c_mean_df = (
        other_graph_per_seed_df.groupby(["code_bss", "report_group"], sort=True)["attr_m"]
        .mean()
        .reset_index()
    )
    sim_other = XB.compare_attributions(
        d_mean_df, c_mean_df, value_col="attr_m", exclude_residual=True, groups=groups
    )
    pair_rows.append(
        {
            "kind": "other_graph",
            "model": "blackbox",
            "window": window_name,
            "seed_a": pd.NA,
            "seed_b": pd.NA,
            "draw": pd.NA,
            "spearman_abs": float(sim_other["spearman_abs"]),
            "sign_agreement": float(sim_other["sign_agreement"]),
            "mean_abs_change_m": float(sim_other["mean_abs_change_m"]),
            "n_pairs": int(sim_other["n_pairs"]),
            "spearman_reason": str(sim_other["spearman_reason"]),
        }
    )

    # (iii) Between-seed: every pair (s, t) with s < t of arm D's trained seeds.
    for i, s in enumerate(d_seeds):
        for t in d_seeds[i + 1 :]:
            sim = XB.compare_attributions(
                trained_by_seed[s],
                trained_by_seed[t],
                value_col="attr_m",
                exclude_residual=True,
                groups=groups,
            )
            pair_rows.append(
                {
                    "kind": "between_seed",
                    "model": "blackbox",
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
    return pairs_df, trained_per_seed_df, shuffled_per_seed_df, other_graph_per_seed_df


def summarise_gnnexplainer_relations(
    per_well_df: pd.DataFrame,
    *,
    window_name: str,
) -> pd.DataFrame:
    """Aggregate GNNExplainer edge masks by canonical relation: per seed and seed-mean."""
    n_wells_total = int(per_well_df["code_bss"].nunique())
    relations = sorted(str(r) for r in per_well_df["relation"].unique())
    seeds = sorted(int(s) for s in per_well_df["seed"].unique())
    rows: list[dict[str, Any]] = []

    def _agg_slice(df_slice: pd.DataFrame, scope: str, seed_val: Any) -> None:
        for rel in relations:
            sub = df_slice[df_slice["relation"] == rel]
            has_e = sub[sub["n_edges_2hop"] > 0]
            mm = has_e["mean_mask"].to_numpy(dtype=np.float64)
            mm_fin = mm[np.isfinite(mm)]
            mx = has_e["max_mask"].to_numpy(dtype=np.float64)
            mx_fin = mx[np.isfinite(mx)]
            if len(mm_fin):
                med, q25, q75 = _med_iqr(mm_fin)
                mean_m = float(np.mean(mm_fin))
                max_m_mean = float(np.mean(mx_fin)) if len(mx_fin) else float("nan")
                mean_e = float(has_e["n_edges_2hop"].mean())
            else:
                med, q25, q75 = float("nan"), float("nan"), float("nan")
                mean_m = float("nan")
                max_m_mean = float("nan")
                mean_e = 0.0
            rows.append(
                {
                    "window": window_name,
                    "scope": scope,
                    "seed": seed_val,
                    "relation": rel,
                    "n_wells_with_edges": int(len(mm_fin)),
                    "n_wells_total": n_wells_total,
                    "mean_mask": mean_m,
                    "median_mask": med,
                    "q25_mask": q25,
                    "q75_mask": q75,
                    "max_mask_mean": max_m_mean,
                    "mean_edges_2hop": mean_e,
                }
            )

    for s in seeds:
        _agg_slice(per_well_df[per_well_df["seed"] == s], "per_seed", int(s))

    well_seed_mean = (
        per_well_df.groupby(["code_bss", "relation"], sort=True)
        .agg(
            mean_mask=("mean_mask", "mean"),
            max_mask=("max_mask", "mean"),
            n_edges_2hop=("n_edges_2hop", "first"),
        )
        .reset_index()
    )
    _agg_slice(well_seed_mean, "seed_mean", pd.NA)

    out = pd.DataFrame(rows)
    out["seed"] = out["seed"].astype("Int64")
    return out


def summarise_relation_occlusion(
    per_well_df: pd.DataFrame,
    *,
    window_name: str,
) -> pd.DataFrame:
    """Aggregate deterministic relation occlusion effects by canonical relation: per seed and seed-mean."""
    relations = sorted(str(r) for r in per_well_df["relation"].unique())
    seeds = sorted(int(s) for s in per_well_df["seed"].unique())
    rows: list[dict[str, Any]] = []

    def _agg_slice(df_slice: pd.DataFrame, scope: str, seed_val: Any) -> None:
        for rel in relations:
            sub = df_slice[df_slice["relation"] == rel]
            eff = sub["effect_m"].to_numpy(dtype=np.float64)
            eff_fin = eff[np.isfinite(eff)]
            abs_fin = np.abs(eff_fin)
            if len(eff_fin):
                abs_med, abs_q25, abs_q75 = _med_iqr(abs_fin)
                abs_mean = float(np.mean(abs_fin))
                signed_mean = float(np.mean(eff_fin))
                signed_med = float(np.median(eff_fin))
            else:
                abs_med = abs_q25 = abs_q75 = abs_mean = signed_mean = signed_med = float("nan")
            rows.append(
                {
                    "window": window_name,
                    "scope": scope,
                    "seed": seed_val,
                    "relation": rel,
                    "n_wells": int(len(sub)),
                    "n_forward_edges": int(sub["n_forward_edges"].iloc[0]) if len(sub) else 0,
                    "n_directed_edges": int(sub["n_directed_edges"].iloc[0]) if len(sub) else 0,
                    "mean_abs_effect_m": abs_mean,
                    "median_abs_effect_m": abs_med,
                    "q25_abs_effect_m": abs_q25,
                    "q75_abs_effect_m": abs_q75,
                    "mean_effect_m": signed_mean,
                    "median_effect_m": signed_med,
                }
            )

    for s in seeds:
        _agg_slice(per_well_df[per_well_df["seed"] == s], "per_seed", int(s))

    well_seed_mean = (
        per_well_df.groupby(["code_bss", "relation"], sort=True)
        .agg(
            effect_m=("effect_m", "mean"),
            n_forward_edges=("n_forward_edges", "first"),
            n_directed_edges=("n_directed_edges", "first"),
        )
        .reset_index()
    )
    _agg_slice(well_seed_mean, "seed_mean", pd.NA)

    out = pd.DataFrame(rows)
    out["seed"] = out["seed"].astype("Int64")
    return out


def run_blackbox(
    *,
    window: str = "both",
    allow_test_period: bool = False,
    device: str = "cpu",
    out_dir: str | Path | None = None,
    dataset: str = DATASET,
    seeds: Iterable[int] | str | None = "all",
    n_random: int = N_RANDOM,
    rand_seed: int = RAND_SEED,
    n_steps: int = BB.DEFAULT_IG_STEPS,
    ig_method: str = BB.DEFAULT_IG_METHOD,
    top_k_nodes: int = TOP_K_NODES,
    gnn_epochs: int = BB.DEFAULT_GNN_EPOCHS,
    gnn_lr: float = BB.DEFAULT_GNN_LR,
    # Test-only overrides (not exposed on the CLI):
    run_d: str | Path | None = None,
    run_c: str | Path | None = None,
    c_seeds: Iterable[int] | str | None = "all",
    windows: Mapping[str, tuple[str, str]] | None = None,
    wells: Iterable[str] | None = None,
    dataset_dir: str | Path | None = None,
    train_window: tuple[str, str] | None = None,
    prep_d: dict[str, Any] | None = None,
    prep_c: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Run the black-box half of Gate R5's explanation benchmark and save parquet/JSON outputs."""
    selected_windows = _resolve_window_selection(window, windows_override=windows)
    checked_windows = check_windows_allowed(selected_windows, allow_test_period=allow_test_period)
    dev = _resolve_torch_device(device)

    run_d_ref = BLACKBOX_RUNS["D"] if run_d is None else run_d
    run_c_ref = BLACKBOX_RUNS["C"] if run_c is None else run_c
    # Validate both black-box runs up front with clear errors before any loading or compute.
    BB.validate_blackbox_run(run_d_ref, dataset=dataset)
    BB.validate_blackbox_run(run_c_ref, dataset=dataset)

    out_root = Path(out_dir) if out_dir is not None else default_out_dir(dataset)
    out_root.mkdir(parents=True, exist_ok=True)

    # Load each run once and reuse across both windows.
    t0 = time.perf_counter()
    d_loaded = BB.load_blackbox_run(
        run_d_ref, seeds=seeds, dataset=dataset, dataset_dir=dataset_dir, prep=prep_d, device=dev
    )
    t_load_d = time.perf_counter() - t0

    t0 = time.perf_counter()
    c_loaded = BB.load_blackbox_run(
        run_c_ref, seeds=c_seeds, dataset=dataset, dataset_dir=dataset_dir, prep=prep_c, device=dev
    )
    t_load_c = time.perf_counter() - t0

    common_codes = [c for c in d_loaded["data"]["codes"] if c in set(c_loaded["data"]["codes"])]
    if wells is None:
        selected_wells = load_core_wells(common_codes, dataset=dataset, dataset_dir=dataset_dir)
    else:
        selected_wells = C._filter_wells(common_codes, wells)

    d_tr_win = C._parse_window(train_window) if train_window is not None else d_loaded["train_window"]
    c_tr_win = C._parse_window(train_window) if train_window is not None else c_loaded["train_window"]
    d_tr_arg = (str(d_tr_win[0].date()), str(d_tr_win[1].date()))
    d_x_ref = BB.reference_inputs(d_loaded["data"]["x_dyn"], d_loaded["data"]["weeks"], d_tr_win)
    c_x_ref = BB.reference_inputs(c_loaded["data"]["x_dyn"], c_loaded["data"]["weeks"], c_tr_win)

    d_cols_map = BB.infer_dynamic_cols(d_loaded["data"]["x_dyn"])
    # The five shared intervenable report groups of configs/explain_groups.csv (plan v3 §9 item 11).
    five_groups = BB.active_blackbox_groups(
        d_cols_map, include_residual=False, include_indirect=False
    )

    # Precision and replay check across all evaluated windows' weeks for the selected core wells.
    t0 = time.perf_counter()
    replay_d = check_blackbox_replay(
        d_loaded, checked_windows, selected_wells, device=dev, crop_weeks="window"
    )
    replay_c = check_blackbox_replay(
        c_loaded, checked_windows, selected_wells, device=dev, crop_weeks="window"
    )
    t_replay = time.perf_counter() - t0
    print(
        f"[r5_xai blackbox] loaded D ({len(d_loaded['seeds'])} seeds, {t_load_d:.1f}s) "
        f"& C ({len(c_loaded['seeds'])} seeds, {t_load_c:.1f}s) on {dev}; "
        f"replay max |diff| D={replay_d['max_abs_diff_m']} m, C={replay_c['max_abs_diff_m']} m "
        f"({t_replay:.1f}s)",
        flush=True,
    )

    first_param = next(iter(d_loaded["seed_models"].values())).parameters()
    p0 = next(first_param, None)
    expl_dtype = str(p0.dtype).replace("torch.", "") if p0 is not None else "float32"
    precision_info = {
        "explanation_dtype": "fp32" if expl_dtype == "float32" else expl_dtype,
        "autocast": False,
        "matches_saved_predictions_forward_pass": (expl_dtype == "float32"),
        "run_D_training_amp": str(d_loaded["config"].get("amp", "none")),
        "run_C_training_amp": str(c_loaded["config"].get("amp", "none")),
        "note": (
            "src.models.hetero_stgnn.predict_seed always runs with torch.autocast disabled in fp32 "
            "regardless of training AMP (e.g. bf16); explanations use the same fp32 forward pass."
        ),
    }
    gpu_name = torch.cuda.get_device_name(dev) if dev.type == "cuda" else None
    code_ver = repo_code_version()

    manifests: dict[str, dict[str, Any]] = {}
    for win_name, target in checked_windows.items():
        win_t0 = time.perf_counter()
        win_dir = out_root / f"blackbox_{win_name}"
        win_dir.mkdir(parents=True, exist_ok=True)
        print(
            f"[r5_xai blackbox] window={win_name} ({target[0]}..{target[1]}), "
            f"wells={len(selected_wells)}, D seeds={len(d_loaded['seeds'])}, "
            f"C seeds={len(c_loaded['seeds'])}, device={dev}",
            flush=True,
        )

        # 1. Fidelity+/− (also computes and caches per-seed IG for arm D)
        t0 = time.perf_counter()
        fid_res = BB.fidelity_blackbox_models(
            d_loaded["seed_models"],
            d_loaded["data"],
            d_loaded["graph_data"],
            target=target,
            wells=selected_wells,
            x_ref=d_x_ref,
            n_steps=n_steps,
            method=ig_method,
            device=dev,
            crop_weeks="window",
            groups=five_groups,
        )
        t_fid = time.perf_counter() - t0
        fid_res["by_well"].to_parquet(win_dir / "fidelity_by_well.parquet", index=False)
        fid_res["by_report_group"].to_parquet(
            win_dir / "fidelity_by_report_group.parquet", index=False
        )
        fid_res["per_seed"]["by_report_group"].to_parquet(
            win_dir / "fidelity_per_seed_by_report_group.parquet", index=False
        )
        fid_res["per_seed"]["superposition"].to_parquet(
            win_dir / "fidelity_per_seed_superposition.parquet", index=False
        )
        ig_sum_df = pd.concat(
            [fid_res["ig"][s]["summary"].assign(seed=int(s)) for s in d_loaded["seeds"]],
            ignore_index=True,
        )
        ig_sum_df.to_parquet(win_dir / "ig_summary.parquet", index=False)
        print(
            f"  1/5 fidelity+IG done ({t_fid:.1f}s): "
            f"fid+ med={fid_res['by_well']['fidelity_plus_m'].median():.4f} m, "
            f"fid- med={fid_res['by_well']['fidelity_minus_m'].median():.4f} m, "
            f"max sup err={fid_res['superposition']['max_abs_err_m']:.4f} m, "
            f"max IG rel err={ig_sum_df['rel_completeness_err'].max():.2e}",
            flush=True,
        )

        # 2a. Group deletion curves (the five intervenable report groups)
        t0 = time.perf_counter()
        del_grp_curves = XB.blackbox_deletion_curves(
            d_loaded["seed_models"],
            d_loaded["data"],
            d_loaded["graph_data"],
            target=target,
            wells=selected_wells,
            x_ref=d_x_ref,
            ig_by_seed=fid_res["ig"],
            level="group",
            device=dev,
            crop_weeks="window",
            n_random=n_random,
            seed=rand_seed,
            groups=five_groups,
        )
        del_sum_df, del_crv_df, del_rnd_df = build_deletion_tables(
            del_grp_curves, model="blackbox", window=win_name
        )
        t_del_grp = time.perf_counter() - t0
        del_sum_df.to_parquet(win_dir / "deletion_summary.parquet", index=False)
        del_crv_df.to_parquet(win_dir / "deletion_curves.parquet", index=False)
        del_rnd_df.to_parquet(win_dir / "deletion_random_curves.parquet", index=False)
        del_grp_stats = deletion_summary_stats(del_sum_df)
        print(
            f"  2/5 deletion (groups) done ({t_del_grp:.1f}s): "
            f"med(AUC - rand)={del_grp_stats['diff_med']:+.4f}, "
            f">0={del_grp_stats['n_gt_zero']}/{del_grp_stats['n_valid']} "
            f"({del_grp_stats['reading']})",
            flush=True,
        )

        # 2b. Node deletion curves (20 largest driver nodes)
        t0 = time.perf_counter()
        del_node_curves = XB.blackbox_deletion_curves(
            d_loaded["seed_models"],
            d_loaded["data"],
            d_loaded["graph_data"],
            target=target,
            wells=selected_wells,
            x_ref=d_x_ref,
            ig_by_seed=fid_res["ig"],
            level="node",
            top_k_nodes=top_k_nodes,
            device=dev,
            crop_weeks="window",
            n_random=n_random,
            seed=rand_seed,
        )
        del_nsum_df, del_ncrv_df, del_nrnd_df = build_deletion_tables(
            del_node_curves, model="blackbox", window=win_name
        )
        t_del_node = time.perf_counter() - t0
        del_nsum_df.to_parquet(win_dir / "deletion_nodes_summary.parquet", index=False)
        del_ncrv_df.to_parquet(win_dir / "deletion_nodes_curves.parquet", index=False)
        del_nrnd_df.to_parquet(win_dir / "deletion_nodes_random_curves.parquet", index=False)
        del_node_stats = deletion_summary_stats(del_nsum_df)
        print(
            f"  3/5 deletion (top-{top_k_nodes} nodes) done ({t_del_node:.1f}s): "
            f"med(AUC - rand)={del_node_stats['diff_med']:+.4f}, "
            f">0={del_node_stats['n_gt_zero']}/{del_node_stats['n_valid']} "
            f"({del_node_stats['reading']})",
            flush=True,
        )

        # 3. Randomisation sanity check (shuffled all layers, between-seed, other graph D vs C)
        t0 = time.perf_counter()
        pairs_df, tr_ps_df, sh_ps_df, og_ps_df = compute_blackbox_randomisation(
            d_loaded,
            c_loaded,
            d_x_ref=d_x_ref,
            c_x_ref=c_x_ref,
            ig_d_by_seed=fid_res["ig"],
            target=target,
            wells=selected_wells,
            groups=five_groups,
            window_name=win_name,
            rand_seed=rand_seed,
            n_steps=n_steps,
            ig_method=ig_method,
            device=dev,
            crop_weeks="window",
        )
        t_rand = time.perf_counter() - t0
        pairs_df.to_parquet(win_dir / "randomisation_pairs.parquet", index=False)
        tr_ps_df.to_parquet(win_dir / "attributions_trained.parquet", index=False)
        sh_ps_df.to_parquet(win_dir / "attributions_shuffled.parquet", index=False)
        og_ps_df.to_parquet(win_dir / "attributions_other_graph.parquet", index=False)
        rand_stats = randomisation_summary_stats(pairs_df)
        print(
            f"  4/5 randomisation done ({t_rand:.1f}s): "
            f"shuffled={rand_stats['by_kind']['shuffled']['spearman_med']:.4f}, "
            f"between_seed={rand_stats['by_kind']['between_seed']['spearman_med']:.4f}, "
            f"other_graph={rand_stats['by_kind']['other_graph']['spearman_med']:.4f} -> {rand_stats['verdict']}",
            flush=True,
        )

        # 4. GNNExplainer and deterministic relation occlusion (arm D, per seed + seed-mean)
        t0 = time.perf_counter()
        gnn_parts: list[pd.DataFrame] = []
        for s in d_loaded["seeds"]:
            gnn_res = BB.gnn_explainer(
                d_loaded["seed_models"][s],
                d_loaded["data"],
                d_loaded["graph_data"],
                target,
                wells=selected_wells,
                epochs=gnn_epochs,
                lr=gnn_lr,
                seed=int(rand_seed) + int(s),
                device=dev,
                crop_weeks="window",
            )
            gnn_parts.append(gnn_res["by_relation"].assign(seed=int(s)))
        gnn_pw_df = pd.concat(gnn_parts, ignore_index=True)
        gnn_rel_df = summarise_gnnexplainer_relations(gnn_pw_df, window_name=win_name)
        t_gnn = time.perf_counter() - t0
        gnn_rel_df.to_parquet(win_dir / "gnnexplainer_relations.parquet", index=False)
        gnn_pw_df.to_parquet(win_dir / "gnnexplainer_per_well.parquet", index=False)

        t0 = time.perf_counter()
        occ_parts: list[pd.DataFrame] = []
        for s in d_loaded["seeds"]:
            occ_df = BB.relation_occlusion(
                d_loaded["seed_models"][s],
                d_loaded["data"],
                d_loaded["graph_data"],
                target,
                wells=selected_wells,
                device=dev,
                crop_weeks="window",
            )
            occ_parts.append(occ_df.assign(seed=int(s)))
        occ_pw_df = pd.concat(occ_parts, ignore_index=True)
        occ_rel_df = summarise_relation_occlusion(occ_pw_df, window_name=win_name)
        t_occ = time.perf_counter() - t0
        occ_rel_df.to_parquet(win_dir / "relation_occlusion.parquet", index=False)
        occ_pw_df.to_parquet(win_dir / "relation_occlusion_per_well.parquet", index=False)
        print(
            f"  5/5 relations done (GNNExplainer {t_gnn:.1f}s, occlusion {t_occ:.1f}s): "
            f"{gnn_rel_df['relation'].nunique()} relations",
            flush=True,
        )

        # 5. Window manifest
        t_win_total = time.perf_counter() - win_t0
        manifest = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "dataset": dataset,
            "model": "blackbox",
            "window_name": win_name,
            "window": list(target),
            "reference": REFERENCE,
            "train_window": list(d_tr_arg),
            "rand_seed": int(rand_seed),
            "n_random": int(n_random),
            "target_modules": None,
            "top_k_nodes": int(top_k_nodes),
            "ig": {
                "n_steps": int(n_steps),
                "method": str(ig_method),
                "crop_weeks": "window",
                "max_rel_completeness_err": float(ig_sum_df["rel_completeness_err"].max()),
                "max_abs_completeness_err_m": float(ig_sum_df["completeness_err_m"].abs().max()),
            },
            "gnnexplainer": {
                "epochs": int(gnn_epochs),
                "lr": float(gnn_lr),
            },
            "device": str(dev),
            "gpu_name": gpu_name,
            "torch_version": torch.__version__,
            "precision": precision_info,
            "replay_check": {
                "D": replay_d,
                "C": replay_c,
            },
            "runs": {
                "main": d_loaded["run_dir"].name,
                "other_graph": c_loaded["run_dir"].name,
            },
            "seeds": {
                "main": [int(s) for s in d_loaded["seeds"]],
                "other_graph": [int(s) for s in c_loaded["seeds"]],
            },
            "n_wells": len(selected_wells),
            "wells": list(selected_wells),
            "groups": list(five_groups),
            "superposition": {
                "max_abs_err_m": float(fid_res["superposition"]["max_abs_err_m"]),
            },
            "code_version": code_ver,
            "timings_s": {
                "load_D": round(t_load_d, 3),
                "load_C": round(t_load_c, 3),
                "replay_check": round(t_replay, 3),
                "fidelity": round(t_fid, 3),
                "deletion_groups": round(t_del_grp, 3),
                "deletion_nodes": round(t_del_node, 3),
                "randomisation": round(t_rand, 3),
                "gnnexplainer": round(t_gnn, 3),
                "relation_occlusion": round(t_occ, 3),
                "window_compute": round(t_win_total, 3),
            },
            "files": [
                "fidelity_by_well.parquet",
                "fidelity_by_report_group.parquet",
                "fidelity_per_seed_by_report_group.parquet",
                "fidelity_per_seed_superposition.parquet",
                "ig_summary.parquet",
                "deletion_summary.parquet",
                "deletion_curves.parquet",
                "deletion_random_curves.parquet",
                "deletion_nodes_summary.parquet",
                "deletion_nodes_curves.parquet",
                "deletion_nodes_random_curves.parquet",
                "randomisation_pairs.parquet",
                "attributions_trained.parquet",
                "attributions_shuffled.parquet",
                "attributions_other_graph.parquet",
                "gnnexplainer_relations.parquet",
                "gnnexplainer_per_well.parquet",
                "relation_occlusion.parquet",
                "relation_occlusion_per_well.parquet",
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
    for kind in ("shuffled", "between_seed", "rewired", "other_graph"):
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
    payload: dict[str, Any] = {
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
    nsum_p = win_dir / "deletion_nodes_summary.parquet"
    ncrv_p = win_dir / "deletion_nodes_curves.parquet"
    nrnd_p = win_dir / "deletion_nodes_random_curves.parquet"
    if nsum_p.is_file() and ncrv_p.is_file() and nrnd_p.is_file():
        del_nsum = pd.read_parquet(nsum_p)
        payload["deletion_nodes_summary"] = del_nsum
        payload["deletion_nodes_curves"] = pd.read_parquet(ncrv_p)
        payload["deletion_nodes_random_curves"] = pd.read_parquet(nrnd_p)
        payload["deletion_nodes_stats"] = deletion_summary_stats(del_nsum)
    gnn_p = win_dir / "gnnexplainer_relations.parquet"
    if gnn_p.is_file():
        payload["gnnexplainer_relations"] = pd.read_parquet(gnn_p)
    occ_p = win_dir / "relation_occlusion.parquet"
    if occ_p.is_file():
        payload["relation_occlusion"] = pd.read_parquet(occ_p)
    return payload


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


def _plot_randomisation_panel(
    ax,
    wdata: Mapping[str, Any],
    *,
    model_label: str,
    win_label: str,
    kinds: Sequence[str],
    kind_labels: Sequence[str],
    kind_colors: Sequence[str],
    rng: np.random.Generator,
) -> None:
    pairs_df = wdata["randomisation_pairs"]
    rstats = wdata["randomisation_stats"]
    vals_list = []
    for pos, (kind, color) in enumerate(zip(kinds, kind_colors), start=1):
        sub = pairs_df[pairs_df["kind"] == kind]["spearman_abs"].to_numpy(dtype=np.float64)
        fin = sub[np.isfinite(sub)]
        vals_list.append(fin)
        if len(fin):
            ax.boxplot(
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
            jitter = rng.uniform(-0.12, 0.12, size=len(fin)) if len(fin) > 1 else np.zeros(1)
            ax.scatter(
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
        ax.axhline(bs_med, color=INK2, linestyle="--", linewidth=1.0, zorder=1)
        ax.text(
            0.52,
            bs_med + 0.025 * (y_hi - y_lo),
            f"between-seed med. = {bs_med:.3f}",
            fontsize=7.8,
            color=INK2,
            ha="left",
            va="bottom",
            bbox={"facecolor": SURF, "edgecolor": "none", "alpha": 0.85, "pad": 1.0},
        )
    ax.set_ylim(y_lo, y_hi)
    ax.set_xlim(0.45, 3.55)
    ax.set_xticks([1, 2, 3], kind_labels, fontsize=8.5)
    ax.set_title(
        f"{model_label} — {win_label}\nitem 11 verdict: {rstats['verdict']}",
        fontsize=9.5,
        color=INK,
        pad=6,
    )


def plot_randomisation(
    saved_windows: Mapping[str, Mapping[str, Any]],
    output: Path,
    *,
    blackbox_windows: Mapping[str, Mapping[str, Any]] | None = None,
    dataset: str = DATASET,
) -> Path:
    """Draw ``r5_randomisation_<dataset>.png`` (Hybrid top row, Black-box bottom row)."""
    win_names = list(WINDOW_ORDER)
    bb_windows = blackbox_windows or {}
    with plt.rc_context({"font.size": 9, "text.color": INK, "axes.labelcolor": INK2}):
        fig, axes = plt.subplots(
            2,
            len(win_names),
            figsize=FIGSIZE_RANDOMISATION,
            facecolor=SURF,
            squeeze=False,
        )
        fig.subplots_adjust(left=0.09, right=0.97, top=0.86, bottom=0.09, wspace=0.22, hspace=0.42)

        h_kinds = ("shuffled", "between_seed", "rewired")
        h_labels = ("Shuffled\n(encoder)", "Between-seed\n(trained pairs)", "Rewired\n(arm E draws)")
        bb_kinds = ("shuffled", "between_seed", "other_graph")
        bb_labels = ("Shuffled\n(all layers)", "Between-seed\n(trained pairs)", "Other graph\n(D vs C)")
        kind_colors = (SERIES[1], SERIES[0], SERIES[2])
        rng = np.random.default_rng(0)

        for col, win_name in enumerate(win_names):
            ax_h = axes[0, col]
            _style_ax(ax_h, grid_axis="y")
            wlabel = WINDOW_LABELS.get(win_name, win_name)
            if win_name in saved_windows:
                _plot_randomisation_panel(
                    ax_h,
                    saved_windows[win_name],
                    model_label="Hybrid-GNN v2",
                    win_label=wlabel,
                    kinds=h_kinds,
                    kind_labels=h_labels,
                    kind_colors=kind_colors,
                    rng=rng,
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

            ax_b = axes[1, col]
            _style_ax(ax_b, grid_axis="y")
            if win_name in bb_windows:
                _plot_randomisation_panel(
                    ax_b,
                    bb_windows[win_name],
                    model_label="Black-box Hetero-STGNN",
                    win_label=wlabel,
                    kinds=bb_kinds,
                    kind_labels=bb_labels,
                    kind_colors=kind_colors,
                    rng=rng,
                )
            else:
                ax_b.set_xlim(0.45, 3.55)
                ax_b.set_ylim(-0.05, 1.05)
                ax_b.set_xticks(
                    [1, 2, 3],
                    ("Shuffled\n(all layers)", "Between-seed\n(trained pairs)", "Arm D vs C\n(graph)"),
                    fontsize=8.5,
                )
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


def _plot_deletion_panel(
    ax,
    c_df: pd.DataFrame,
    r_df: pd.DataFrame,
    dstats: Mapping[str, Any],
    *,
    title_prefix: str,
    win_label: str,
    xlabel: str,
    curve_label: str,
    show_ylabel: bool,
) -> tuple[list, list[str]]:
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
    h_band = ax.fill_between(
        st_arr,
        rand_q25,
        rand_q75,
        color=SERIES[1],
        alpha=0.20,
        label="Random orders (IQR)",
        zorder=1,
    )
    (h_rand,) = ax.plot(
        st_arr,
        rand_med,
        color=SERIES[1],
        linestyle="--",
        marker="s",
        markersize=4.0 if len(steps) > 10 else 4.5,
        linewidth=1.5,
        label="Random orders (median)",
        zorder=2,
    )
    (h_attr,) = ax.plot(
        st_arr,
        exact_med,
        color=SERIES[0],
        linestyle="-",
        marker="o",
        markersize=4.0 if len(steps) > 10 else 5.0,
        linewidth=2.0,
        label=curve_label,
        zorder=3,
    )

    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    if len(steps) <= 8:
        ax.set_xticks(steps)
    ax.set_xlabel(xlabel, fontsize=9, color=INK2)
    if show_ylabel:
        ax.set_ylabel("Fraction of total head anomaly removed", fontsize=9, color=INK2)
    diff_str = f"{dstats['diff_med']:+.3f}" if np.isfinite(dstats["diff_med"]) else "n/a"
    ax.set_title(
        f"{title_prefix} — {win_label}\n"
        f"median ΔAUC = {diff_str} | > 0: {dstats['n_gt_zero']}/{dstats['n_valid']} "
        f"({dstats['reading']})",
        fontsize=9.0,
        color=INK,
        pad=6,
    )
    return [h_band, h_rand, h_attr], ["Random orders (IQR)", "Random orders (median)", curve_label]


def plot_deletion(
    saved_windows: Mapping[str, Mapping[str, Any]],
    output: Path,
    *,
    blackbox_windows: Mapping[str, Mapping[str, Any]] | None = None,
    dataset: str = DATASET,
) -> Path:
    """Draw ``r5_deletion_<dataset>.png`` with shared legend placed cleanly below the panels."""
    win_names = list(WINDOW_ORDER)
    bb_windows = blackbox_windows or {}
    has_bb = bool(bb_windows)
    has_bb_nodes = any("deletion_nodes_curves" in w for w in bb_windows.values())

    if not has_bb:
        n_rows = 1
        figsize = (9.2, 4.7)
        adj = {"left": 0.09, "right": 0.97, "top": 0.77, "bottom": 0.22, "wspace": 0.22}
        suptitle_y = 0.96
        legend_label = "Hybrid exact ranking (median)"
    elif not has_bb_nodes:
        n_rows = 2
        figsize = (9.2, 7.2)
        adj = {"left": 0.09, "right": 0.97, "top": 0.87, "bottom": 0.12, "wspace": 0.22, "hspace": 0.44}
        suptitle_y = 0.97
        legend_label = "Attribution ranking (median)"
    else:
        n_rows = 3
        figsize = (9.2, 9.9)
        adj = {"left": 0.09, "right": 0.97, "top": 0.90, "bottom": 0.08, "wspace": 0.22, "hspace": 0.48}
        suptitle_y = 0.98
        legend_label = "Attribution ranking (median)"

    with plt.rc_context({"font.size": 9, "text.color": INK, "axes.labelcolor": INK2}):
        fig, axes = plt.subplots(
            n_rows,
            len(win_names),
            figsize=figsize,
            facecolor=SURF,
            squeeze=False,
        )
        fig.subplots_adjust(**adj)

        legend_handles: list = []
        legend_labels: list[str] = []

        for col, win_name in enumerate(win_names):
            wlabel = WINDOW_LABELS.get(win_name, win_name)

            # Row 0: Hybrid-GNN v2 (5 driver groups)
            ax = axes[0, col]
            _style_ax(ax, grid_axis="y")
            ax.grid(axis="x", color=GRID, linewidth=0.4)
            if win_name in saved_windows:
                wdata = saved_windows[win_name]
                hs, ls = _plot_deletion_panel(
                    ax,
                    wdata["deletion_curves"],
                    wdata["deletion_random_curves"],
                    wdata["deletion_stats"],
                    title_prefix="Hybrid-GNN v2",
                    win_label=wlabel,
                    xlabel="Number of driver groups removed",
                    curve_label=legend_label,
                    show_ylabel=(col == 0),
                )
                if not legend_handles:
                    legend_handles, legend_labels = hs, ls
            else:
                ax.text(
                    0.5, 0.5, "Hybrid window not run", transform=ax.transAxes,
                    ha="center", va="center", fontsize=9.5, color=INK2,
                )
                ax.set_title(f"Hybrid-GNN v2 — {wlabel}", fontsize=9.5, color=INK)

            # Row 1: Black-box Hetero-STGNN (5 driver groups)
            if n_rows >= 2:
                ax_bg = axes[1, col]
                _style_ax(ax_bg, grid_axis="y")
                ax_bg.grid(axis="x", color=GRID, linewidth=0.4)
                if win_name in bb_windows:
                    bdata = bb_windows[win_name]
                    hs, ls = _plot_deletion_panel(
                        ax_bg,
                        bdata["deletion_curves"],
                        bdata["deletion_random_curves"],
                        bdata["deletion_stats"],
                        title_prefix="Black-box Hetero-STGNN (groups)",
                        win_label=wlabel,
                        xlabel="Number of driver groups removed",
                        curve_label=legend_label,
                        show_ylabel=(col == 0),
                    )
                    if not legend_handles:
                        legend_handles, legend_labels = hs, ls
                else:
                    ax_bg.text(
                        0.5, 0.5, "Black-box window pending", transform=ax_bg.transAxes,
                        ha="center", va="center", fontsize=9.5, color=INK2, style="italic",
                    )
                    ax_bg.set_title(f"Black-box Hetero-STGNN (groups) — {wlabel}\n(pending)", fontsize=9.0, color=INK2)

            # Row 2: Black-box Hetero-STGNN (top-20 driver nodes)
            if n_rows >= 3:
                ax_bn = axes[2, col]
                _style_ax(ax_bn, grid_axis="y")
                ax_bn.grid(axis="x", color=GRID, linewidth=0.4)
                if win_name in bb_windows and "deletion_nodes_curves" in bb_windows[win_name]:
                    bdata = bb_windows[win_name]
                    top_k = int(bdata["manifest"].get("top_k_nodes", TOP_K_NODES))
                    hs, ls = _plot_deletion_panel(
                        ax_bn,
                        bdata["deletion_nodes_curves"],
                        bdata["deletion_nodes_random_curves"],
                        bdata["deletion_nodes_stats"],
                        title_prefix=f"Black-box Hetero-STGNN (top-{top_k} nodes)",
                        win_label=wlabel,
                        xlabel="Number of driver nodes removed",
                        curve_label=legend_label,
                        show_ylabel=(col == 0),
                    )
                    if not legend_handles:
                        legend_handles, legend_labels = hs, ls
                else:
                    ax_bn.text(
                        0.5, 0.5, "Black-box node curves pending", transform=ax_bn.transAxes,
                        ha="center", va="center", fontsize=9.5, color=INK2, style="italic",
                    )
                    ax_bn.set_title(f"Black-box Hetero-STGNN (nodes) — {wlabel}\n(pending)", fontsize=9.0, color=INK2)

        if legend_handles:
            fig.legend(
                legend_handles,
                legend_labels,
                loc="lower center",
                ncol=3,
                frameon=False,
                fontsize=8.5,
                bbox_to_anchor=(0.5, 0.015),
            )

        all_bb_present = all(wn in bb_windows for wn in win_names)
        if not has_bb:
            title_txt = f"Gate R5 deletion curves ({dataset}; exploratory — black-box curves pending final fits)"
        elif all_bb_present:
            title_txt = f"Gate R5 deletion curves ({dataset}; exploratory: informed by v4 test scores)"
        else:
            title_txt = f"Gate R5 deletion curves ({dataset}; exploratory — some black-box windows pending)"
        fig.suptitle(title_txt, fontsize=10.5, color=INK, y=suptitle_y)
        return _save_fig(fig, output)


def _fmt_med_iqr(med: float, q25: float, q75: float, digits: int = 3) -> str:
    if not (np.isfinite(med) and np.isfinite(q25) and np.isfinite(q75)):
        return "n/a"
    return f"{med:.{digits}f} [{q25:.{digits}f}, {q75:.{digits}f}]"


def _fmt_med_range(med: float, lo: float, hi: float, digits: int = 3) -> str:
    if not (np.isfinite(med) and np.isfinite(lo) and np.isfinite(hi)):
        return "n/a"
    return f"{med:.{digits}f} [{lo:.{digits}f}, {hi:.{digits}f}]"


def _fmt_sup_err(val: float) -> str:
    if not np.isfinite(val):
        return "n/a"
    if val >= 1e-3:
        return f"{val:.4f}"
    return f"{val:.2e}"


def render_markdown(
    saved_windows: Mapping[str, Mapping[str, Any]],
    *,
    blackbox_windows: Mapping[str, Mapping[str, Any]] | None = None,
    dataset: str = DATASET,
    fig_rand_rel: str = "../reports/figures/r5_randomisation_v5.png",
    fig_del_rel: str = "../reports/figures/r5_deletion_v5.png",
) -> str:
    """Render ``docs/xai_benchmark_<dataset>.md`` strictly from saved window payloads."""
    bb_windows = blackbox_windows or {}
    has_bb = bool(bb_windows)
    all_bb_present = all(wn in bb_windows for wn in WINDOW_ORDER)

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

    if not has_bb:
        intro_line = (
            "Gate R5 explanation benchmark (`docs/analysis_plan_v3.md` §9 item 11). "
            "This report covers the **hybrid half** (`Hybrid-GNN v2`, replay only; no fitting); "
            "black-box (`Hetero-STGNN`) rows are marked pending until final fits exist."
        )
    elif all_bb_present:
        intro_line = (
            "Gate R5 explanation benchmark (`docs/analysis_plan_v3.md` §9 item 11). "
            "This report covers both the **hybrid half** (`Hybrid-GNN v2`, replay only) and the "
            "**black-box half** (`Hetero-STGNN`, Integrated Gradients, input-space interventions, "
            "edge-mask GNNExplainer, and deterministic relation occlusion)."
        )
    else:
        intro_line = (
            "Gate R5 explanation benchmark (`docs/analysis_plan_v3.md` §9 item 11). "
            "This report covers the **hybrid half** (`Hybrid-GNN v2`) and the available "
            "**black-box** (`Hetero-STGNN`) windows; missing windows remain marked pending."
        )

    lines: list[str] = [
        f"# Gate R5 explanation benchmark (`{dataset}`)",
        "",
        f"> **Status:** {EXPLORATORY_LABEL}.",
        "",
        intro_line,
        "",
        "- **Main hybrid run:** "
        f"`{main_run}` ({len(main_seeds)} seeds: `{main_seeds[0]}..{main_seeds[-1]}`)"
        if main_seeds
        else f"- **Main hybrid run:** `{main_run}`",
        f"- **Rewired arm-E runs:** {', '.join(f'`{r}`' for r in rew_runs)} ({len(rew_runs)} draws, {rew_seed_desc})"
        if rew_runs
        else "- **Rewired arm-E runs:** none",
    ]

    if has_bb:
        bb_mf = next(iter(bb_windows.values()))["manifest"]
        bb_d = bb_mf["runs"]["main"]
        bb_c = bb_mf["runs"]["other_graph"]
        bb_d_seeds = bb_mf["seeds"]["main"]
        bb_c_seeds = bb_mf["seeds"]["other_graph"]
        prec = bb_mf.get("precision", {})
        rep_d_max = bb_mf.get("replay_check", {}).get("D", {}).get("max_abs_diff_m")
        rep_c_max = bb_mf.get("replay_check", {}).get("C", {}).get("max_abs_diff_m")
        rep_d_s = f"{rep_d_max:.2e} m" if isinstance(rep_d_max, (int, float)) and np.isfinite(rep_d_max) else "n/a"
        rep_c_s = f"{rep_c_max:.2e} m" if isinstance(rep_c_max, (int, float)) and np.isfinite(rep_c_max) else "n/a"
        gpu_desc = f"{bb_mf.get('device', 'unknown')}" + (
            f" ({bb_mf['gpu_name']})" if bb_mf.get("gpu_name") else ""
        )
        lines.extend(
            [
                f"- **Black-box runs:** `{bb_d}` ({len(bb_d_seeds)} seeds) and `{bb_c}` ({len(bb_c_seeds)} seeds, graph comparison)",
                f"- **Black-box compute & precision:** `{gpu_desc}`, torch `{bb_mf.get('torch_version', 'unknown')}`, "
                f"`{prec.get('explanation_dtype', 'fp32')}` (autocast={prec.get('autocast', False)}; "
                f"max replay |Δ| over windows: D={rep_d_s}, C={rep_c_s})",
            ]
        )

    lines.extend(
        [
            f"- **Wells:** {n_wells} core wells",
            f"- **Windows:** {'; '.join(win_desc_parts)}",
            f"- **Reference:** `{ref_name}` (average-year forcing over the training window)",
            f"- **Intervenable report groups:** {groups} (residual never intervened on)",
            f"- **Random seed (randomisation & deletion baselines):** `{first_manifest['rand_seed']}` "
            f"(`n_random = {first_manifest['n_random']}`)",
            "- **Generation commands:**",
            f"  - `PYTHONIOENCODING=utf-8 PFE_DATASET={dataset} .venv/bin/python -m src.explain.r5_xai hybrid --window both --allow-test-period`",
        ]
    )
    if has_bb:
        lines.append(
            f"  - `PYTHONIOENCODING=utf-8 PFE_DATASET={dataset} .venv/bin/python -m src.explain.r5_xai blackbox --window both --allow-test-period --device cuda`"
        )
    lines.extend(
        [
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
        ]
    )
    if has_bb:
        lines.append(
            "- **Black-box relations (Table 4, descriptive)** summarises the black box's edge-mask GNNExplainer "
            "(Ying et al. 2019, arXiv:1903.03894; mean 2-hop edge mask) and deterministic relation occlusion "
            "(head shift when removing every edge of a canonical relation and its reverse twin) per window."
        )

    lines.extend(
        [
            "",
            "## Table 1 — Fidelity+/−",
            "",
            "| Model | Window | Wells | Fidelity+ median [IQR] (m) | Fidelity− median [IQR] (m) | Largest superposition error (m) |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )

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
        if wn in bb_windows:
            fs = bb_windows[wn]["fidelity_stats"]
            lines.append(
                f"| Black-box Hetero-STGNN | {wlbl} | {fs['n_wells']} | "
                f"{_fmt_med_iqr(fs['fid_plus_med'], fs['fid_plus_q25'], fs['fid_plus_q75'])} | "
                f"{_fmt_med_iqr(fs['fid_minus_med'], fs['fid_minus_q25'], fs['fid_minus_q75'])} | "
                f"{_fmt_sup_err(fs['superposition_max_err_m'])} |"
            )
        else:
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

    def _deletion_row(model_name: str, wlbl: str, ds: Mapping[str, Any]) -> str:
        diff_s = f"{ds['diff_med']:+.4f}" if np.isfinite(ds["diff_med"]) else "n/a"
        share_s = (
            f"{ds['n_gt_zero']}/{ds['n_valid']} ({100.0 * ds['share_gt_zero']:.1f} %)"
            if np.isfinite(ds["share_gt_zero"])
            else "n/a"
        )
        return (
            f"| {model_name} | {wlbl} | {diff_s} | {share_s} | "
            f"{ds['n_excluded']}/{ds['n_wells']} | {ds['reading']} |"
        )

    for wn in WINDOW_ORDER:
        wlbl = WINDOW_LABELS[wn]
        if wn in saved_windows:
            lines.append(_deletion_row("Hybrid-GNN v2", wlbl, saved_windows[wn]["deletion_stats"]))
        else:
            lines.append(f"| Hybrid-GNN v2 | {wlbl} | pending (not yet run) | — | — | — |")
    for wn in WINDOW_ORDER:
        wlbl = WINDOW_LABELS[wn]
        if wn in bb_windows:
            lines.append(
                _deletion_row("Black-box Hetero-STGNN (groups)", wlbl, bb_windows[wn]["deletion_stats"])
            )
            if "deletion_nodes_stats" in bb_windows[wn]:
                top_k = int(bb_windows[wn]["manifest"].get("top_k_nodes", TOP_K_NODES))
                lines.append(
                    _deletion_row(
                        f"Black-box Hetero-STGNN (top-{top_k} nodes)",
                        wlbl,
                        bb_windows[wn]["deletion_nodes_stats"],
                    )
                )
        else:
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
    bb_kind_display = (
        ("shuffled", "shuffled (all layers)"),
        ("between_seed", "between-seed (trained pairs)"),
        ("other_graph", "other graph (D vs C)"),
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
        if wn in bb_windows:
            rs = bb_windows[wn]["randomisation_stats"]
            verdict = rs["verdict"]
            for kind, k_label in bb_kind_display:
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
                    f"| Black-box Hetero-STGNN | {wlbl} | {k_label} | {ks['n']} | {sp_s} | {sa_s} | {mc_s} | {v_cell} |"
                )
        else:
            lines.append(f"| Black-box Hetero-STGNN | {wlbl} | — | — | {BLACKBOX_PENDING_TEXT} | — | — | — |")

    if has_bb:
        lines.extend(
            [
                "",
                "## Table 4 — The black box's relations",
                "",
                "Descriptive summary of edge-mask GNNExplainer (mean learned 2-hop edge mask across core wells "
                "with at least one 2-hop edge in that relation) and deterministic relation occlusion (median "
                "absolute and signed head shift across core wells when removing all edges of the relation and "
                "its `rev_` twin), seed-mean per window.",
                "",
                "| Window | Relation | Wells (2-hop) | GNNExplainer mean mask | Occlusion median \\|effect\\| [IQR] (m) | Occlusion median signed effect (m) |",
                "|---|---|---:|---:|---:|---:|",
            ]
        )
        for wn in WINDOW_ORDER:
            if wn not in bb_windows:
                continue
            wlbl = WINDOW_LABELS[wn]
            bdata = bb_windows[wn]
            gnn_df = bdata.get("gnnexplainer_relations")
            occ_df = bdata.get("relation_occlusion")
            if gnn_df is None and occ_df is None:
                continue
            gnn_sm = (
                gnn_df[gnn_df["scope"] == "seed_mean"].set_index("relation")
                if gnn_df is not None
                else pd.DataFrame()
            )
            occ_sm = (
                occ_df[occ_df["scope"] == "seed_mean"].set_index("relation")
                if occ_df is not None
                else pd.DataFrame()
            )
            rels = sorted(set(gnn_sm.index.tolist()) | set(occ_sm.index.tolist()))
            for rel in rels:
                if rel in gnn_sm.index:
                    gr = gnn_sm.loc[rel]
                    w_cell = f"{int(gr['n_wells_with_edges'])}/{int(gr['n_wells_total'])}"
                    gm = float(gr["mean_mask"])
                    g_cell = f"{gm:.3f}" if np.isfinite(gm) else "n/a"
                else:
                    w_cell = "—"
                    g_cell = "n/a"
                if rel in occ_sm.index:
                    orow = occ_sm.loc[rel]
                    occ_abs_s = _fmt_med_iqr(
                        float(orow["median_abs_effect_m"]),
                        float(orow["q25_abs_effect_m"]),
                        float(orow["q75_abs_effect_m"]),
                        digits=4,
                    )
                    om = float(orow["median_effect_m"])
                    occ_sgn_s = f"{om:+.4f}" if np.isfinite(om) else "n/a"
                else:
                    occ_abs_s = "n/a"
                    occ_sgn_s = "n/a"
                lines.append(
                    f"| {wlbl} | `{rel}` | {w_cell} | {g_cell} | {occ_abs_s} | {occ_sgn_s} |"
                )

    if not has_bb:
        fig1_cap = (
            "*Figure 1.* Per-window Spearman rank correlation of `|attribution|` for encoder-shuffled seeds, "
            "between-seed pairs, and arm-E rewired draws (points over boxes; dashed line at the between-seed median; "
            "hybrid y-axis zoomed to the data range to show separation clearly). "
            "Exploratory v5 results; black-box panels are reserved for the final `Hetero-STGNN` fits."
        )
        fig2_cap = (
            "*Figure 2.* Per-window median normalised deletion curve of the hybrid exact-contribution ranking across "
            "non-excluded core wells against the median and interquartile band of 20 seeded random removal orders "
            "across non-excluded wells. Exploratory v5 results; black-box curves are pending final fits."
        )
    elif all_bb_present:
        fig1_cap = (
            "*Figure 1.* Per-window Spearman rank correlation of `|attribution|` for weight-shuffled seeds, "
            "between-seed trained pairs, and graph comparisons (arm-E rewired draws for `Hybrid-GNN v2`; "
            "arm D vs arm C for `Hetero-STGNN`; points over boxes; dashed line at the between-seed median). "
            f"Exploratory `{dataset}` results."
        )
        fig2_cap = (
            "*Figure 2.* Per-window median normalised deletion curves across non-excluded core wells against the "
            "median and interquartile band of 20 seeded random removal orders (`Hybrid-GNN v2` by report group; "
            "`Hetero-STGNN` by report group and by top-20 driver nodes). "
            f"Exploratory `{dataset}` results."
        )
    else:
        fig1_cap = (
            "*Figure 1.* Per-window Spearman rank correlation of `|attribution|` for weight-shuffled seeds, "
            "between-seed trained pairs, and graph comparisons (points over boxes; dashed line at the between-seed "
            f"median). Exploratory `{dataset}` results; missing black-box windows remain marked pending."
        )
        fig2_cap = (
            "*Figure 2.* Per-window median normalised deletion curves across non-excluded core wells against the "
            "median and interquartile band of 20 seeded random removal orders. "
            f"Exploratory `{dataset}` results; missing black-box windows remain marked pending."
        )

    lines.extend(
        [
            "",
            "## Figures",
            "",
            f"![Gate R5 randomisation sanity check]({fig_rand_rel})",
            "",
            fig1_cap,
            "",
            f"![Gate R5 deletion curves]({fig_del_rel})",
            "",
            fig2_cap,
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
    blackbox_windows: dict[str, dict[str, Any]] = {}
    for wn in WINDOW_ORDER:
        wdir = base_dir / f"hybrid_{wn}"
        if (wdir / "manifest.json").is_file():
            saved_windows[wn] = _load_saved_window(wdir)
        bdir = base_dir / f"blackbox_{wn}"
        if (bdir / "manifest.json").is_file():
            blackbox_windows[wn] = _load_saved_window(bdir)
    if not saved_windows:
        raise FileNotFoundError(
            f"No saved hybrid benchmark windows found under {base_dir} "
            "(expected hybrid_primary/manifest.json and/or hybrid_secondary/manifest.json)"
        )

    out_md = Path(md_path) if md_path is not None else default_md_path(dataset)
    figs = default_fig_paths(FIGURES if fig_dir is None else fig_dir, dataset=dataset)

    fig_rand = plot_randomisation(
        saved_windows, figs["randomisation"], blackbox_windows=blackbox_windows, dataset=dataset
    )
    fig_del = plot_deletion(
        saved_windows, figs["deletion"], blackbox_windows=blackbox_windows, dataset=dataset
    )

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
        blackbox_windows=blackbox_windows,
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
        "blackbox_windows": blackbox_windows,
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

    p_bb = sub.add_parser("blackbox", help="Run the black-box half (Hetero-STGNN; saves parquet + manifest).")
    p_bb.add_argument(
        "--window",
        choices=("primary", "secondary", "both"),
        default="both",
        help="Pre-registered window(s) to evaluate (default: both).",
    )
    p_bb.add_argument(
        "--allow-test-period",
        action="store_true",
        default=False,
        help="Required flag to open the 2023-2024 test-period windows (Gate R4 passed 2026-12-14).",
    )
    p_bb.add_argument(
        "--device",
        choices=("cpu", "cuda"),
        default="cpu",
        help="Compute device for Hetero-STGNN explanations (default: cpu).",
    )
    p_bb.add_argument(
        "--seeds",
        default="all",
        help="Arm-D seeds to evaluate: 'all' or comma-separated list like '0' or '0,1' (default: all).",
    )
    p_bb.add_argument(
        "--out",
        default=None,
        help="Output root directory (default: results/<dataset>/r5_xai).",
    )
    p_bb.add_argument(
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
        elif args.command == "blackbox":
            manifests = run_blackbox(
                window=args.window,
                allow_test_period=args.allow_test_period,
                device=args.device,
                out_dir=args.out,
                dataset=args.dataset,
                seeds=args.seeds,
            )
            for wn, mf in manifests.items():
                print(
                    f"[r5_xai blackbox] wrote {wn}: {mf['n_wells']} wells, "
                    f"device={mf['device']}, window_compute={mf['timings_s']['window_compute']:.1f}s"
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
