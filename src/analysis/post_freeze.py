"""Score the final model and the frozen v5 and v4 checkpoints on genuinely unseen weeks (plan v3 §9 items 13 and 17).

    python -m src.analysis.post_freeze score --pull-date 2026-12-20 --confirmed

Why this module exists
----------------------
R7.1 (``docs/analysis_plan_v3.md`` §9 item 13) is the only test on genuinely unseen observations:
the final model on dataset v5c (``p5_H_D_cover_r1``) with its arm C (``p5_I_C_cover_r1``), and the frozen
checkpoints of v5 (``p5_M2_D_r1``, ``p5_M2_C_r1``) and v4 (``p4_B2_D_r1``), are replayed without refitting on
post-freeze datasets built by ``src.dataset.post_freeze``. Heads, climatology and SGI references come from v5c, the
dataset of record; they differ from v5's at one well only (10912X0024/F, whose old series mixed two reference heights).

Safety guards
-------------
1. Refuses to run without ``--confirmed`` and without the git tag ``final-model-frozen`` (Gate 2 of
   docs/final_plan.md: the weeks are opened only after the final model is frozen; item 17).
2. Refuses if fewer than ``MIN_WINDOW_WEEKS`` (4) complete-forcing post-freeze weeks exist after
   dataset v5's frozen last week (2026-11-22). ``--after DAY`` scores only the weeks after DAY (item 17: the weeks after the
   final model's own freeze), with the same minimum, into its own folder and report.
3. Runs each model's replay in a clean subprocess with ``PFE_DATASET=<base>`` (v5 for v5c),
   ``PFE_DATASET_DIR=<post-freeze folder>`` and ``PFE_RESULTS=<scratch>`` so caches never touch
   ``results/v4/`` or ``results/v5/``.
4. Checks every seed's replayed predictions against its saved predictions up to the base
   dataset's last week (2026-11-22 for v5, 2026-10-04 for v4) against item 9's cross-CPU
   tolerance (1e-4 m). Any seed above the tolerance stops scoring with a clear message.

Outputs
-------
- ``results/v5c/post_freeze_<DAY>/``: ``predictions.parquet``, ``metrics_per_well.csv``,
  ``metrics_summary.csv``, ``comparisons.csv``, ``integrity.csv``, ``manifest.json``.
- ``docs/results_post_freeze.md``: descriptive report of the window, wells, integrity check, scores
  and comparisons (v5 confirmed over v4 if the 95% cluster-bootstrap interval lies below 0).
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import numpy as np
import pandas as pd

from src.analysis import arms_report as AR
from src.analysis import hydro_errors as HE
from src.analysis import stats
from src.config import PROCESSED, ROOT
from src.dataset.build import BAD_QUALITY, TRAIN_END
from src.dataset.post_freeze import CODE_VERSION_OF, post_freeze_dir, validate_pull_date
from src.models.evaluate import nse as compute_nse, support_hash
from src.models.manifest import code_version
from src.models.naive import climatology as naive_climatology

MIN_WINDOW_WEEKS = 4
FREEZE_TAG = "final-model-frozen"
REFERENCE = "v5c"      # heads, wells, climatology and SGI references: the dataset of record
DEFAULT_TOL_M = 1e-4
WEEK_KEYS = ["code_bss", "week"]


@dataclass(frozen=True)
class ModelSpec:
    """One frozen checkpoint ensemble scored in R7.1 (plan v3 §9 item 13)."""

    key: str
    run: str
    base: str
    label: str


ITEM13_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(key="v5_D", run="p5_M2_D_r1", base="v5", label="v5 D (p5_M2_D_r1)"),
    ModelSpec(key="v5_C", run="p5_M2_C_r1", base="v5", label="v5 C (p5_M2_C_r1)"),
    ModelSpec(key="v4_D", run="p4_B2_D_r1", base="v4", label="v4 D (p4_B2_D_r1)"),
)

# Item 17: the final model and its arm C, scored beside item 13's models
FINAL_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(key="final_D", run="p5_H_D_cover_r1", base="v5c", label="final D (p5_H_D_cover_r1)"),
    ModelSpec(key="final_C", run="p5_I_C_cover_r1", base="v5c", label="final C (p5_I_C_cover_r1)"),
)
MODELS = FINAL_MODELS + ITEM13_MODELS

ITEM13_CONTRASTS: tuple[tuple[str, str, str], ...] = (
    ("v5 D vs v4 D", "v5_D", "v4_D"),
    ("v5 D vs v5 C", "v5_D", "v5_C"),
)
CONTRASTS = (("final D vs v4 D", "final_D", "v4_D"), ("final D vs v5 D", "final_D", "v5_D"),
             ("final D vs final C", "final_D", "final_C"), *ITEM13_CONTRASTS)


def freeze_tag_exists(tag: str = FREEZE_TAG) -> bool:
    return subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"], cwd=ROOT, capture_output=True).returncode == 0


def _is_hybrid_gnn_config(cfg: dict) -> bool:
    return cfg.get("model") == "hybrid_gnn_v2" or ("stage" in cfg and "lam_shape" in cfg)


def training_climatology(
    base_heads: pd.DataFrame,
    train_start: str | pd.Timestamp | None = None,
    train_end: str | pd.Timestamp = TRAIN_END,
) -> pd.DataFrame:
    """Project training-period ISO-week climatology via ``src.models.naive.climatology``.

    Uses observed training weeks ``[train_start, train_end]`` only (excluding pre-2005
    warm-up weeks), folds ISO week 53 into week 52, interpolates missing ISO weeks, and
    applies the 5-week circular rolling mean of ``src.models.naive.climatology`` — the
    benchmark used by every other skill score in the project.
    """
    h = base_heads.dropna(subset=["head"]).copy()
    h["week"] = pd.to_datetime(h["week"])
    if train_start is not None:
        h = h[h["week"] >= pd.Timestamp(train_start)]
    end_ts = pd.Timestamp(train_end)
    if (h["week"] <= end_ts).sum() == 0:
        raise ValueError(f"No observed training heads found in [{train_start}, {train_end}]")
    return naive_climatology(h, end_ts)


def lookup_climatology(clim: pd.DataFrame, code_bss: pd.Series, weeks: pd.Series) -> np.ndarray:
    """Evaluate the ISO-week climatology table at each ``(code_bss, week)`` row."""
    woys = pd.to_datetime(weeks).dt.isocalendar().week.clip(upper=52).astype(int).to_numpy()
    vals = np.full(len(woys), np.nan, dtype=np.float64)
    for i, (code, woy) in enumerate(zip(code_bss, woys)):
        if code in clim.index and woy in clim.columns:
            vals[i] = float(clim.at[code, woy])
    return vals


def post_freeze_window(
    v5_base_last_week: str | pd.Timestamp,
    *new_last_weeks: str | pd.Timestamp,
    min_weeks: int = MIN_WINDOW_WEEKS,
) -> pd.DatetimeIndex:
    """Weekly Sundays strictly after v5's frozen last week up to the last complete-forcing week of every base.

    Refuses with ``ValueError`` if fewer than ``min_weeks`` (default 4) exist (item 13).
    """
    start_after = pd.Timestamp(v5_base_last_week)
    end = min(pd.Timestamp(w) for w in new_last_weeks)
    first = start_after + pd.Timedelta(days=7)
    weeks = pd.date_range(first, end, freq="W-SUN") if end >= first else pd.DatetimeIndex([])
    if len(weeks) < min_weeks:
        raise ValueError(
            f"Post-freeze window has only {len(weeks)} complete-forcing week(s) after "
            f"{start_after.date()} (up to {end.date()}); item 13 requires at least {min_weeks} weeks."
        )
    return weeks


def sunday_on_or_after(day: str) -> pd.Timestamp:
    """The last week label (a Sunday, the end of its 7 days) before the first week that starts after ``day``."""
    t = pd.Timestamp(validate_pull_date(day))
    return t + pd.Timedelta(days=(6 - t.dayofweek) % 7)


def select_window_observations(
    heads: pd.DataFrame,
    wells: pd.DataFrame,
    window_weeks: pd.DatetimeIndex,
    placeholder_mask: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Filter window heads to qualifying core wells with >= half of window weeks observed.

    Excludes placeholder weeks and any rows qualified as bad quality if a ``qualification``
    column is present (already filtered by ``src.dataset.build`` for v4/v5).
    """
    n_win = len(window_weeks)
    if n_win == 0:
        raise ValueError("window_weeks must be non-empty")
    core_codes = set(wells.loc[wells["core"].astype(bool), "code_bss"])

    obs = heads.copy()
    obs["week"] = pd.to_datetime(obs["week"])
    obs = obs[obs["code_bss"].isin(core_codes) & obs["week"].isin(window_weeks)].copy()
    if "qualification" in obs.columns:
        obs = obs[~obs["qualification"].isin(BAD_QUALITY)]
    obs = obs.dropna(subset=["head"])

    if placeholder_mask is not None and len(placeholder_mask):
        pm = placeholder_mask[["code_bss", "week"]].copy()
        pm["week"] = pd.to_datetime(pm["week"])
        flagged = pd.MultiIndex.from_frame(obs[WEEK_KEYS]).isin(pd.MultiIndex.from_frame(pm[WEEK_KEYS]))
        obs = obs[~flagged].copy()

    if obs.duplicated(WEEK_KEYS).any():
        raise ValueError("Duplicate (code_bss, week) rows in post-freeze observations")

    counts = obs.groupby("code_bss")["week"].nunique()
    # At least half of the window's weeks observed (2 * count >= n_win avoids float rounding).
    qualifying = sorted(counts.index[(2 * counts) >= n_win])
    obs = obs[obs["code_bss"].isin(qualifying)].sort_values(WEEK_KEYS).reset_index(drop=True)
    return obs, qualifying


def score_model_window(
    model_key: str,
    pred_df: pd.DataFrame,
    obs_df: pd.DataFrame,
    wells: pd.DataFrame,
    clim: pd.DataFrame,
    sgi_refs: dict,
) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """Score one model's seed-mean predictions on qualifying core wells over the window.

    Returns ``(per_well_df, sgi_pooled_dict, paired_df)``.
    """
    p = pred_df.copy()
    p["week"] = pd.to_datetime(p["week"])
    if p.duplicated(WEEK_KEYS).any():
        raise ValueError(f"{model_key}: duplicate (code_bss, week) rows in predictions")

    cols = ["code_bss", "week", "pred"] + (["pred_seed_sd"] if "pred_seed_sd" in p.columns else [])
    merged = obs_df.merge(p[cols], on=WEEK_KEYS, how="inner").dropna(subset=["head", "pred"])
    merged["clim"] = lookup_climatology(clim, merged["code_bss"], merged["week"])

    # SGI class agreement using the frozen training-period observed references.
    sgi_per_well: dict[str, tuple[int, float, float]] = {}
    sgi_pooled: dict[str, float | int] = {
        "wells": 0, "well_months": 0, "exact": math.nan, "within_one": math.nan,
        "balanced_acc": math.nan, "qwk": math.nan, "pod_low": math.nan,
        "far_low": math.nan, "csi_low": math.nan, "share_low_obs": math.nan,
    }
    if len(merged) and sgi_refs:
        mc = HE.monthly_classes(merged[["code_bss", "week", "head", "pred"]].assign(period="post_freeze"), sgi_refs)
        if len(mc):
            sgi_pooled = HE.class_scores(mc)
            for code, g in mc.groupby("code_bss"):
                a = g["c_obs"].to_numpy()
                b = g["c_sim"].to_numpy()
                sgi_per_well[code] = (
                    int(len(g)),
                    float((a == b).mean()),
                    float((np.abs(a - b) <= 1).mean()),
                )

    well_meta = wells.set_index("code_bss")
    rows = []
    for code, g in merged.groupby("code_bss", sort=True):
        o = g["head"].to_numpy(dtype=np.float64)
        s = g["pred"].to_numpy(dtype=np.float64)
        c = g["clim"].to_numpy(dtype=np.float64)
        rmse = float(np.sqrt(np.mean((s - o) ** 2)))
        bias = float(np.mean(s - o))
        denom_nse = float(np.sum((o - o.mean()) ** 2))
        nse_val = float(compute_nse(o, s)) if denom_nse > 0 else math.nan

        finite_c = np.isfinite(c)
        skill_val = math.nan
        if finite_c.all():
            denom_clim = float(np.sum((c - o) ** 2))
            if denom_clim > 0:
                skill_val = float(1.0 - np.sum((s - o) ** 2) / denom_clim)

        if "share_not_validated" in g.columns and g["share_not_validated"].notna().any():
            snv = g["share_not_validated"].to_numpy(dtype=np.float64)
            validated_share = float(1.0 - np.nanmean(snv))
            strict_validated_share = float(np.mean(snv == 0.0))
        else:
            validated_share = math.nan
            strict_validated_share = math.nan

        sgi_months, sgi_exact, sgi_within1 = sgi_per_well.get(code, (0, math.nan, math.nan))
        meta_row = well_meta.loc[code] if code in well_meta.index else None
        rows.append({
            "model": model_key,
            "code_bss": code,
            "libelle_pe": meta_row["libelle_pe"] if meta_row is not None and "libelle_pe" in well_meta.columns else "",
            "group": meta_row["group"] if meta_row is not None and "group" in well_meta.columns else "",
            "core": True,
            "n_weeks": int(g["week"].nunique()),
            "support": support_hash(g["week"]),
            "validated_share": validated_share,
            "strict_validated_share": strict_validated_share,
            "RMSE": rmse,
            "bias": bias,
            "skill": skill_val,
            "NSE": nse_val,
            "sgi_months": sgi_months,
            "sgi_exact": sgi_exact,
            "sgi_within_one": sgi_within1,
        })

    per_well = pd.DataFrame(rows)
    return per_well, sgi_pooled, merged.assign(model=model_key)


def compare_models(
    per_well_a: pd.DataFrame,
    per_well_b: pd.DataFrame,
    wells: pd.DataFrame,
    *,
    name: str,
    model_a: str,
    model_b: str,
) -> dict:
    """Compute per-well log(RMSE a / RMSE b) median and cluster-bootstrap CI via ``arms_report``."""
    # Adapt to the schema expected by arms_report._descriptive_contrast -> ladder.per_well.
    ma = per_well_a.assign(task="simulation", split="test_drought", variant="all", core=True)
    mb = per_well_b.assign(task="simulation", split="test_drought", variant="all", core=True)

    res = AR._descriptive_contrast(ma, mb, wells)
    lo, hi = res["interval"]
    effect = res[AR.EFFECT]

    paired = pd.concat(
        [per_well_a.set_index("code_bss")["RMSE"].rename("a"),
         per_well_b.set_index("code_bss")["RMSE"].rename("b")],
        axis=1,
    ).dropna()
    n_wells = int(len(paired))
    if n_wells > 0:
        diff = np.log(paired["a"] / paired["b"])
        groups, _ = stats._groups(diff, wells)
        n_clusters = int(len(groups))
    else:
        n_clusters = 0

    if name == "v5 D vs v4 D":
        if np.isfinite(hi) and hi < 0:
            reading = "v5 confirmed over v4 (95% interval lies below 0)"
        elif np.isfinite(lo) and lo > 0:
            reading = "v4 better than v5 (95% interval lies above 0)"
        elif np.isfinite(lo) and np.isfinite(hi):
            reading = "not confirmed (95% interval includes 0)"
        else:
            reading = "unavailable (fewer than 5 paired wells)"
    else:
        if np.isfinite(hi) and hi < 0:
            reading = f"{model_a} better than {model_b} (95% interval lies below 0)"
        elif np.isfinite(lo) and lo > 0:
            reading = f"{model_b} better than {model_a} (95% interval lies above 0)"
        elif np.isfinite(lo) and np.isfinite(hi):
            reading = "interval includes 0"
        else:
            reading = "unavailable (fewer than 5 paired wells)"

    return {
        "contrast": name,
        "model_a": model_a,
        "model_b": model_b,
        "n_wells": n_wells,
        "n_clusters": n_clusters,
        "median_log_rmse_ratio": float(effect) if np.isfinite(effect) else math.nan,
        "ci_lo": float(lo) if np.isfinite(lo) else math.nan,
        "ci_hi": float(hi) if np.isfinite(hi) else math.nan,
        "share_a_better": float(res["share of wells a better"]) if np.isfinite(res["share of wells a better"]) else math.nan,
        "support_mismatch": int(res["support mismatch"]),
        "reading": reading,
    }


def _seed_max_diff_m(
    rebuilt_df: pd.DataFrame,
    saved_df: pd.DataFrame,
    sd_by_code: dict[str, float],
    sd_floor: float,
    base_last_week: pd.Timestamp,
) -> tuple[float, int, str, str]:
    """Max |replayed - saved| in metres over weeks <= ``base_last_week``."""
    reb = rebuilt_df.copy()
    sav = saved_df.copy()
    reb["week"] = pd.to_datetime(reb["week"])
    sav["week"] = pd.to_datetime(sav["week"])
    reb = reb[reb["week"] <= base_last_week]
    sav = sav[sav["week"] <= base_last_week]

    actual = reb.set_index(WEEK_KEYS, verify_integrity=True)
    expected = sav.set_index(WEEK_KEYS, verify_integrity=True)
    order = expected.index.get_indexer(actual.index)
    if len(actual) != len(expected) or (order < 0).any():
        raise ValueError(
            f"Replayed keys ({len(actual)}) do not match saved keys ({len(expected)}) "
            f"through {base_last_week.date()}"
        )
    expected = expected.take(order)

    got = actual["z"].to_numpy(dtype=np.float64)
    want = expected["z"].to_numpy(dtype=np.float64)
    if not (np.isfinite(got).all() and np.isfinite(want).all()):
        raise ValueError("Non-finite predictions during integrity check")

    codes = actual.index.get_level_values("code_bss")
    scale = np.array([max(sd_by_code[c], sd_floor) for c in codes], dtype=np.float64)
    delta = np.abs(got - want) * scale
    if not len(delta):
        return 0.0, 0, "", ""
    idx = int(np.argmax(delta))
    worst_code, worst_week = actual.index[idx]
    return float(delta[idx]), int(actual.index.get_level_values("week").nunique()), str(worst_code), str(pd.Timestamp(worst_week).date())


def replay_model_in_process(
    run_dir: Path,
    base_last_week: str | pd.Timestamp,
    window_start: str | pd.Timestamp | None = None,
    window_end: str | pd.Timestamp | None = None,
    *,
    tol: float = DEFAULT_TOL_M,
    seeds: list[int] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Replay every seed of ``run_dir`` against the active ``PFE_DATASET`` / ``PFE_DATASET_DIR``.

    Checks every seed on ``week <= base_last_week`` against ``tol`` (raises ``RuntimeError`` on
    any violation) and returns ``(window_pred_df, integrity_df, stats_dict)``.
    """
    import torch

    from src.config import DATASET
    from src.models import hybrid_gnn as H
    from src.models import response as R

    torch.set_num_threads(1)
    started = time.perf_counter()

    cfg_path = run_dir / "config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Missing config.json in {run_dir}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if cfg.get("dataset") is not None and cfg["dataset"] != DATASET:
        raise ValueError(
            f"{run_dir}: saved for dataset {cfg['dataset']!r}, active PFE_DATASET is {DATASET!r}"
        )

    seed_list = sorted(int(s) for s in (cfg.get("seeds") if seeds is None else seeds))
    if not seed_list:
        raise ValueError(f"{run_dir}: no seeds to replay")

    is_hgnn = _is_hybrid_gnn_config(cfg)
    if is_hgnn:
        prep = H.prepare(H.args_from_config(cfg), verbose=False)
        sd_floor = H.SD_FLOOR
    else:
        prep = R.prepare(R.args_from_config(cfg), verbose=False)
        sd_floor = R.SD_FLOOR

    data = prep["data"]
    codes = list(data["codes"])
    weeks = pd.DatetimeIndex(pd.to_datetime(data["weeks"]))
    mu_arr = np.asarray(data["mu"], dtype=np.float64)
    sd_arr = np.asarray(data["sd"], dtype=np.float64)
    sd_safe = np.maximum(sd_arr, sd_floor)
    sd_by_code = {c: float(sd_arr[i, 0]) for i, c in enumerate(codes)}
    cutoff = pd.Timestamp(base_last_week)

    integrity_rows = []
    seed_z_arrays = []

    for s in seed_list:
        ckpt_path = run_dir / f"seed_{s}.pt"
        saved_path = run_dir / f"seed_{s}.parquet"
        if not ckpt_path.is_file():
            raise FileNotFoundError(f"{run_dir}: missing checkpoint {ckpt_path.name}")
        if not saved_path.is_file():
            raise FileNotFoundError(f"{run_dir}: missing saved predictions {saved_path.name}")

        if is_hgnn:
            net, d, graph_data = H.replay(run_dir, s, prep=prep)
            pz, contrib_df, _ = H.seed_outputs(net, d, graph_data)
        else:
            net, d = R.replay(run_dir, s, prep=prep)
            pz, contrib_df, _ = R.seed_outputs(net, d)

        rebuilt_pred = contrib_df[WEEK_KEYS].assign(z=pz.reshape(-1))
        saved_pred = pd.read_parquet(saved_path)
        max_diff, n_wks, worst_code, worst_week = _seed_max_diff_m(
            rebuilt_pred, saved_pred, sd_by_code, sd_floor, cutoff
        )
        ok = max_diff <= tol
        integrity_rows.append({
            "run": run_dir.name,
            "seed": int(s),
            "max_abs_head_m": max_diff,
            "n_weeks_checked": n_wks,
            "base_last_week": str(cutoff.date()),
            "worst_well": worst_code,
            "worst_week": worst_week,
            "tol_m": float(tol),
            "status": "ok" if ok else "fail",
        })
        if not ok:
            raise RuntimeError(
                f"Integrity check FAILED for {run_dir.name} seed {s}: "
                f"max |replayed - saved| = {max_diff:.3e} m > {tol:.1e} m "
                f"(through {cutoff.date()}; worst at {worst_code} on {worst_week}). "
                "Scoring stopped (plan v3 §9 item 13)."
            )
        seed_z_arrays.append(np.asarray(pz, dtype=np.float64))

    stacked_z = np.stack(seed_z_arrays, axis=0)  # (S, N, T)
    mean_z = stacked_z.mean(axis=0)
    sd_z = stacked_z.std(axis=0, ddof=1) if len(seed_list) > 1 else np.zeros_like(mean_z)
    pred_m = mu_arr + sd_safe * mean_z
    pred_sd_m = sd_safe * sd_z

    # Also check the seed-mean prediction against saved predictions.parquet when all seeds were replayed.
    mean_max_diff = math.nan
    saved_mean_path = run_dir / "predictions.parquet"
    if seeds is None and saved_mean_path.is_file():
        saved_mean = pd.read_parquet(saved_mean_path)
        if "task" in saved_mean.columns:
            saved_mean = saved_mean[saved_mean["task"] == "simulation"]
        saved_mean["week"] = pd.to_datetime(saved_mean["week"])
        saved_mean = saved_mean[saved_mean["week"] <= cutoff]
        reb_all = pd.DataFrame(pred_m, index=codes, columns=weeks).stack().rename("pred_reb").reset_index()
        reb_all.columns = ["code_bss", "week", "pred_reb"]
        reb_all = reb_all[reb_all["week"] <= cutoff]
        joined = reb_all.merge(saved_mean[["code_bss", "week", "pred"]], on=WEEK_KEYS, how="inner")
        if len(joined):
            mean_max_diff = float(np.abs(joined["pred_reb"] - joined["pred"]).max())
            if mean_max_diff > tol:
                raise RuntimeError(
                    f"Integrity check FAILED for {run_dir.name} seed-mean predictions: "
                    f"max |replayed - saved| = {mean_max_diff:.3e} m > {tol:.1e} m "
                    f"(through {cutoff.date()}). Scoring stopped."
                )

    w_mask = np.ones(len(weeks), dtype=bool)
    if window_start is not None:
        w_mask &= weeks >= pd.Timestamp(window_start)
    if window_end is not None:
        w_mask &= weeks <= pd.Timestamp(window_end)
    sel_weeks = weeks[w_mask]
    sel_pred = pred_m[:, w_mask]
    sel_sd = pred_sd_m[:, w_mask]

    idx = pd.MultiIndex.from_product([codes, sel_weeks], names=WEEK_KEYS)
    win_df = pd.DataFrame(
        {"pred": sel_pred.reshape(-1), "pred_seed_sd": sel_sd.reshape(-1)},
        index=idx,
    ).reset_index()

    integrity_df = pd.DataFrame(integrity_rows)
    elapsed = time.perf_counter() - started
    summary = {
        "run": run_dir.name,
        "dataset": DATASET,
        "n_seeds": len(seed_list),
        "seeds": seed_list,
        "base_last_week": str(cutoff.date()),
        "max_abs_head_m": float(integrity_df["max_abs_head_m"].max()),
        "mean_pred_max_abs_m": None if math.isnan(mean_max_diff) else mean_max_diff,
        "tol_m": float(tol),
        "elapsed_s": round(elapsed, 2),
    }
    return win_df, integrity_df, summary


def _replay_model_subprocess(
    spec: ModelSpec,
    *,
    run_dir: Path,
    dataset_dir: Path,
    base_last_week: str,
    window_start: str,
    window_end: str,
    tol: float,
    scratch_root: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Run ``replay_model_in_process`` in an isolated subprocess with clean PFE_* env vars."""
    model_scratch = scratch_root / spec.key
    results_scratch = model_scratch / "results_cache"
    out_scratch = model_scratch / "out"
    results_scratch.mkdir(parents=True, exist_ok=True)
    out_scratch.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["PFE_DATASET"] = CODE_VERSION_OF.get(spec.base, spec.base)
    env["PFE_DATASET_DIR"] = str(dataset_dir)
    env["PFE_RESULTS"] = str(results_scratch)
    env["PYTHONIOENCODING"] = "utf-8"

    cmd = [
        sys.executable, "-m", "src.analysis.post_freeze", "_replay",
        "--run-dir", str(run_dir),
        "--base-last-week", base_last_week,
        "--window-start", window_start,
        "--window-end", window_end,
        "--tol", str(tol),
        "--out-dir", str(out_scratch),
    ]
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"Replay subprocess failed for {spec.run} ({spec.base}):\n{detail}")

    pred_df = pd.read_parquet(out_scratch / "window_predictions.parquet")
    integrity_df = pd.read_csv(out_scratch / "integrity.csv")
    integrity_df.insert(0, "model", spec.key)
    summary = json.loads((out_scratch / "summary.json").read_text(encoding="utf-8"))
    summary["model"] = spec.key
    summary["dataset"] = spec.base                    # the replay only knows the code version (v5 for v5c)
    summary["label"] = spec.label
    return pred_df, integrity_df, summary


def _fmt(val, fmt=".4g") -> str:
    if val is None or (isinstance(val, float) and not np.isfinite(val)):
        return "—"
    return format(val, fmt)


def _fmt_pct(val) -> str:
    if val is None or (isinstance(val, float) and not np.isfinite(val)):
        return "—"
    return f"{100.0 * val:.1f}%"


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    def line(vals):
        return "| " + " | ".join(str(v) for v in vals) + " |"
    return "\n".join([line(headers), line(["---"] * len(headers)), *(line(r) for r in rows)])


def render_report(
    *,
    pull_date: str,
    window_weeks: pd.DatetimeIndex,
    base_last_weeks: dict[str, str],
    qualifying_wells: list[str],
    total_core_wells: int,
    validated_share: float,
    strict_validated_share: float,
    integrity_summaries: list[dict],
    summary_df: pd.DataFrame,
    comparisons_df: pd.DataFrame,
    per_well_df: pd.DataFrame,
    out_dir_rel: str,
) -> str:
    """Render ``docs/results_post_freeze.md`` following ``docs/analysis_plan_v3.md`` §9 items 13 and 17."""
    w_start = str(window_weeks[0].date())
    w_end = str(window_weeks[-1].date())

    lines = [
        f"# Post-freeze evaluation (R7.1, pull {pull_date})",
        "",
        "<!-- Generated by src.analysis.post_freeze; do not edit by hand. -->",
        "",
        "**Status: descriptive (no Holm family; `docs/analysis_plan_v3.md` §9 item 13).** "
        "This report scores the final model (item 17) and the frozen v5 and v4 checkpoints without refitting on weeks "
        "that no model, rule or choice had seen.",
        "",
        "## Window and observations",
        "",
        f"- **Pull date:** `{pull_date}`",
        "- **Frozen base last weeks:** " + ", ".join(f"{b} `{w}`" for b, w in base_last_weeks.items()),
        f"- **Scored window:** `{w_start}` to `{w_end}` (**{len(window_weeks)} weeks**, "
        "complete SAFRAN forcing in every cell)",
        f"- **Core wells scored:** **{len(qualifying_wells)} of {total_core_wells}** "
        "(requiring at least half of the window's weeks observed, excluding `\"Incorrecte\"` values "
        "and suspect placeholders)",
        f"- **Validated share of observed well-weeks:** {_fmt_pct(validated_share)} "
        f"(strictly 100% validated weeks: {_fmt_pct(strict_validated_share)}; validation lags by months)",
        "- **Climatology reference:** each well's training-period (2005–2019) ISO-week mean "
        "observed head (week 53 merged into 52), circularly smoothed over 5 weeks via "
        "`src.models.naive.climatology` on the frozen v5c heads (the benchmark of every other "
        "skill score in the project).",
        f"- **Saved tables and manifest:** `{out_dir_rel}/`",
        "",
        "## Replay integrity check",
        "",
        "Every saved seed checkpoint was replayed on the post-freeze dataset with its frozen training "
        "statistics, centres and graph export. Replayed predictions through each base dataset's last "
        "week must match the saved predictions within item 9's cross-CPU tolerance.",
        "",
    ]

    int_rows = [
        [
            rec["label"],
            rec["dataset"],
            str(rec["n_seeds"]),
            rec["base_last_week"],
            f"{rec['max_abs_head_m']:.3e}",
            f"{rec['tol_m']:.1e}",
            "PASS" if rec["max_abs_head_m"] <= rec["tol_m"] else "FAIL",
            f"{rec['elapsed_s']:.1f} s",
        ]
        for rec in integrity_summaries
    ]
    lines.append(
        _md_table(
            ["Model", "Base", "Seeds", "Checked through", "Max |replayed − saved| (m)",
             "Tolerance (m)", "Status", "Replay time"],
            int_rows,
        )
    )

    lines += [
        "",
        "## Comparisons (descriptive)",
        "",
        "Effect = median over paired qualifying core wells of `log(RMSE a / RMSE b)` "
        "(negative values favour model `a`), with 95% cluster-bootstrap intervals computed by "
        "`src.analysis.arms_report._descriptive_contrast` (10 km Lambert-93 grid, 4,000 draws). "
        "**Item-13 reading rule:** v5 confirmed over v4 if the interval lies below 0.",
        "",
    ]
    comp_rows = [
        [
            row["contrast"],
            f"{int(row['n_wells'])} ({int(row['n_clusters'])} clusters)",
            _fmt(row["median_log_rmse_ratio"]),
            f"[{_fmt(row['ci_lo'])}, {_fmt(row['ci_hi'])}]",
            _fmt_pct(row["share_a_better"]),
            str(int(row["support_mismatch"])),
            row["reading"],
        ]
        for _, row in comparisons_df.iterrows()
    ]
    lines.append(
        _md_table(
            ["Comparison", "Paired wells", "Median log(RMSE a / RMSE b)",
             "95% cluster-bootstrap interval", "Share a better", "Support mismatches", "Reading"],
            comp_rows,
        )
    )

    lines += [
        "",
        "## Per-model summary (medians over qualifying core wells)",
        "",
        "NSE over a short post-freeze window is reported for completeness and **not read** "
        "(analysis plan v3 §9 item 13). SGI class agreement uses each well's frozen training-period "
        "observed SGI reference.",
        "",
    ]
    sum_rows = [
        [
            row["label"],
            str(int(row["n_wells"])),
            _fmt(row["median_RMSE"]),
            _fmt(row["median_bias"]),
            _fmt(row["median_skill"]),
            _fmt(row["median_NSE"]),
            f"{_fmt_pct(row['sgi_exact'])} / {_fmt_pct(row['sgi_within_one'])} "
            f"({int(row['sgi_well_months'])} well-months)",
        ]
        for _, row in summary_df.iterrows()
    ]
    lines.append(
        _md_table(
            ["Model", "Wells", "Median RMSE (m)", "Median bias (m)", "Median skill",
             "Median NSE (not read)", "SGI exact / ±1 class"],
            sum_rows,
        )
    )

    if len(per_well_df) and "group" in per_well_df.columns:
        lines += [
            "",
            "## Median RMSE (m) by aquifer group",
            "",
        ]
        piv = (
            per_well_df.groupby(["group", "model"])["RMSE"]
            .median()
            .unstack("model")
        )
        well_counts = per_well_df.groupby("group")["code_bss"].nunique()
        model_keys = [m.key for m in MODELS if m.key in piv.columns]
        grp_rows = [
            [grp, str(int(well_counts.loc[grp])), *(_fmt(piv.loc[grp, k]) for k in model_keys)]
            for grp in sorted(piv.index)
        ]
        lines.append(_md_table(["Aquifer group", "Wells", *model_keys], grp_rows))

    lines += [
        "",
        f"Full per-well scores (RMSE, bias, skill, NSE, SGI agreement and validated share) are in "
        f"`{out_dir_rel}/metrics_per_well.csv`.",
        "",
    ]
    return "\n".join(lines)


def score_post_freeze(
    pull_date: str,
    *,
    confirmed: bool,
    tol: float = DEFAULT_TOL_M,
    processed_root: Path = PROCESSED,
    results_root: Path = ROOT / "results",
    docs_path: Path = ROOT / "docs" / "results_post_freeze.md",
    models: tuple[ModelSpec, ...] = MODELS,
    after: str | None = None,
) -> dict:
    """Run the full R7.1 post-freeze replay and scoring workflow."""
    if not confirmed:
        raise PermissionError(
            "Refusing to score post-freeze weeks without --confirmed. "
            "Pass --confirmed only after the final model is frozen (docs/analysis_plan_v3.md §9 item 17)."
        )
    validate_pull_date(pull_date)
    started = time.perf_counter()

    bases = sorted({m.base for m in models} | {REFERENCE}, reverse=True)
    base_dirs = {b: processed_root / f"dataset_{b}" for b in bases}
    pf_dirs = {b: post_freeze_dir(b, pull_date, processed_root) for b in bases}
    for label, folder in [(f"base {b}", d) for b, d in base_dirs.items()] + [
        (f"post-freeze {b}", d) for b, d in pf_dirs.items()
    ]:
        if not folder.is_dir():
            raise FileNotFoundError(f"Missing {label} dataset folder: {folder}")

    base_last_weeks = {b: json.loads((d / "meta.json").read_text(encoding="utf-8"))["last_week"] for b, d in base_dirs.items()}
    pf_meta = {b: json.loads((d / "meta.json").read_text(encoding="utf-8")).get("post_freeze") for b, d in pf_dirs.items()}
    if any(m is None for m in pf_meta.values()):
        raise ValueError("Post-freeze meta.json is missing its 'post_freeze' record")

    start_after = pd.Timestamp(base_last_weeks[REFERENCE])
    if after is not None:
        start_after = max(start_after, sunday_on_or_after(after))
    window_weeks = post_freeze_window(start_after, *(m["new_last_week"] for m in pf_meta.values()))
    w_start = str(window_weeks[0].date())
    w_end = str(window_weeks[-1].date())

    # Frozen base references (heads, splits, wells) and post-freeze window observations.
    ref_splits = json.loads((base_dirs[REFERENCE] / "splits.json").read_text(encoding="utf-8"))
    ref_heads = pd.read_parquet(base_dirs[REFERENCE] / "heads_weekly.parquet")
    ref_wells = pd.read_parquet(base_dirs[REFERENCE] / "wells.parquet")
    window_heads = pd.read_parquet(pf_dirs[REFERENCE] / "heads_weekly.parquet")
    pm_path = pf_dirs[REFERENCE] / "placeholder_weeks.parquet"
    placeholder_mask = pd.read_parquet(pm_path) if pm_path.is_file() else None

    obs_df, qualifying_wells = select_window_observations(
        window_heads, ref_wells, window_weeks, placeholder_mask
    )
    if not qualifying_wells:
        raise ValueError(
            f"No core well has at least half of the {len(window_weeks)} window weeks observed "
            f"({w_start} .. {w_end})."
        )
    clim = training_climatology(ref_heads, ref_splits["train"][0], ref_splits["train"][1])
    sgi_refs = HE.references(ref_heads)

    # Replay every model in a clean subprocess with scratch PFE_RESULTS so results/v4 and results/v5
    # are never modified during replay.
    model_preds: dict[str, pd.DataFrame] = {}
    integrity_frames: list[pd.DataFrame] = []
    integrity_summaries: list[dict] = []

    with tempfile.TemporaryDirectory(prefix=f"pfe_post_freeze_{pull_date}_") as tmp:
        scratch_root = Path(tmp)
        for spec in models:
            run_dir = results_root / spec.base / spec.run
            pred_df, int_df, int_summary = _replay_model_subprocess(
                spec,
                run_dir=run_dir,
                dataset_dir=pf_dirs[spec.base],
                base_last_week=base_last_weeks[spec.base],
                window_start=w_start,
                window_end=w_end,
                tol=tol,
                scratch_root=scratch_root,
            )
            model_preds[spec.key] = pred_df
            integrity_frames.append(int_df)
            integrity_summaries.append(int_summary)

    # Score every model and compute the item-13 comparisons.
    per_well_by_model: dict[str, pd.DataFrame] = {}
    summary_rows: list[dict] = []
    paired_frames: list[pd.DataFrame] = []

    for spec in models:
        pw, sgi_pooled, paired = score_model_window(
            spec.key, model_preds[spec.key], obs_df, ref_wells, clim, sgi_refs
        )
        per_well_by_model[spec.key] = pw
        paired_frames.append(paired)
        summary_rows.append({
            "model": spec.key,
            "run": spec.run,
            "base": spec.base,
            "label": spec.label,
            "n_wells": int(len(pw)),
            "median_RMSE": float(pw["RMSE"].median()) if len(pw) else math.nan,
            "median_bias": float(pw["bias"].median()) if len(pw) else math.nan,
            "median_skill": float(pw["skill"].median()) if len(pw) else math.nan,
            "median_NSE": float(pw["NSE"].median()) if len(pw) else math.nan,
            "sgi_wells": int(sgi_pooled["wells"]),
            "sgi_well_months": int(sgi_pooled["well_months"]),
            "sgi_exact": float(sgi_pooled["exact"]),
            "sgi_within_one": float(sgi_pooled["within_one"]),
            "sgi_balanced_acc": float(sgi_pooled["balanced_acc"]),
            "sgi_qwk": float(sgi_pooled["qwk"]),
            "sgi_pod_low": float(sgi_pooled["pod_low"]),
            "sgi_far_low": float(sgi_pooled["far_low"]),
            "sgi_csi_low": float(sgi_pooled["csi_low"]),
        })

    per_well_df = pd.concat(per_well_by_model.values(), ignore_index=True)
    summary_df = pd.DataFrame(summary_rows)
    integrity_df = pd.concat(integrity_frames, ignore_index=True)
    predictions_df = pd.concat(paired_frames, ignore_index=True)

    comp_rows = [
        compare_models(
            per_well_by_model[a_key],
            per_well_by_model[b_key],
            ref_wells,
            name=name,
            model_a=a_key,
            model_b=b_key,
        )
        for name, a_key, b_key in CONTRASTS
        if a_key in per_well_by_model and b_key in per_well_by_model
    ]
    comparisons_df = pd.DataFrame(comp_rows)

    snv = obs_df["share_not_validated"].to_numpy(dtype=np.float64)
    validated_share = float(1.0 - np.nanmean(snv))
    strict_validated_share = float(np.mean(snv == 0.0))

    suffix = "" if after is None else f"_after_{after}"
    out_dir = results_root / REFERENCE / f"post_freeze_{pull_date}{suffix}"
    docs_path = docs_path.with_stem(docs_path.stem + suffix)
    out_dir.mkdir(parents=True, exist_ok=True)
    predictions_df.to_parquet(out_dir / "predictions.parquet", index=False)
    per_well_df.to_csv(out_dir / "metrics_per_well.csv", index=False)
    summary_df.to_csv(out_dir / "metrics_summary.csv", index=False)
    comparisons_df.to_csv(out_dir / "comparisons.csv", index=False)
    integrity_df.to_csv(out_dir / "integrity.csv", index=False)

    manifest = {
        "pull_date": pull_date,
        "confirmed": True,
        "tol_m": float(tol),
        "window": {
            "start": w_start,
            "end": w_end,
            "n_weeks": int(len(window_weeks)),
            "weeks": [str(w.date()) for w in window_weeks],
        },
        "base_last_weeks": base_last_weeks,
        "qualifying_core_wells": {
            "count": len(qualifying_wells),
            "total_core_wells": int(ref_wells["core"].sum()),
            "codes": qualifying_wells,
            "validated_share": validated_share,
            "strict_validated_share": strict_validated_share,
        },
        "integrity": integrity_summaries,
        "comparisons": comp_rows,
        "total_elapsed_s": round(time.perf_counter() - started, 2),
        "code_version": code_version(),
        "scored_after": str(start_after.date()),
        "datasets": pf_meta,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8"
    )

    try:
        out_dir_rel = out_dir.relative_to(ROOT).as_posix()
    except ValueError:
        out_dir_rel = str(out_dir)

    report_md = render_report(
        pull_date=pull_date,
        window_weeks=window_weeks,
        base_last_weeks=base_last_weeks,
        qualifying_wells=qualifying_wells,
        total_core_wells=int(ref_wells["core"].sum()),
        validated_share=validated_share,
        strict_validated_share=strict_validated_share,
        integrity_summaries=integrity_summaries,
        summary_df=summary_df,
        comparisons_df=comparisons_df,
        per_well_df=per_well_df,
        out_dir_rel=out_dir_rel,
    )
    docs_path.parent.mkdir(parents=True, exist_ok=True)
    docs_path.write_text(report_md, encoding="utf-8")
    print(f"-> {out_dir}")
    print(f"-> {docs_path}")
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Post-freeze R7.1 replay and scoring (docs/analysis_plan_v3.md §9 item 13)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_score = sub.add_parser("score", help="Replay the frozen checkpoints and score post-freeze weeks.")
    p_score.add_argument("--pull-date", required=True, metavar="DAY", help="Snapshot pull date (YYYY-MM-DD).")
    p_score.add_argument("--confirmed", action="store_true",
                         help="Required: the final model is frozen and the weeks may be opened.")
    p_score.add_argument("--after", metavar="DAY", default=None,
                         help="Score only the weeks that start after DAY (item 17: the final model's freeze date).")
    p_score.add_argument("--tol", type=float, default=DEFAULT_TOL_M,
                         help=f"Integrity check tolerance in metres (default {DEFAULT_TOL_M:g}).")

    # Internal subprocess entrypoint used by `score` so every model replays in a clean PFE_* env.
    p_rep = sub.add_parser("_replay", help=argparse.SUPPRESS)
    p_rep.add_argument("--run-dir", type=Path, required=True)
    p_rep.add_argument("--base-last-week", required=True)
    p_rep.add_argument("--window-start", required=True)
    p_rep.add_argument("--window-end", required=True)
    p_rep.add_argument("--tol", type=float, default=DEFAULT_TOL_M)
    p_rep.add_argument("--out-dir", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "score":
        try:
            if args.confirmed and not freeze_tag_exists():
                raise PermissionError(f"the git tag {FREEZE_TAG} does not exist: freeze the final model first (Gate 2)")
            score_post_freeze(args.pull_date, confirmed=args.confirmed, tol=args.tol, after=args.after)
        except (PermissionError, ValueError, FileNotFoundError, RuntimeError) as exc:
            print(f"post_freeze score: {exc}", file=sys.stderr, flush=True)
            return 1
        return 0
    if args.command == "_replay":
        try:
            pred_df, int_df, summary = replay_model_in_process(
                args.run_dir,
                args.base_last_week,
                args.window_start,
                args.window_end,
                tol=args.tol,
            )
            args.out_dir.mkdir(parents=True, exist_ok=True)
            pred_df.to_parquet(args.out_dir / "window_predictions.parquet", index=False)
            int_df.to_csv(args.out_dir / "integrity.csv", index=False)
            (args.out_dir / "summary.json").write_text(
                json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8"
            )
        except Exception as exc:
            print(str(exc), file=sys.stderr, flush=True)
            return 1
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
