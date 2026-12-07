"""Verify that every saved v5 checkpoint replays its predictions within 1e-5 m.

    PFE_DATASET=v5 python -m scripts.replay_check_v5 [RUN ...] [--workers N]

Why this script exists
----------------------
Gate R4 criterion 3 (``docs/gate_r4_checklist.md``; analysis plan v3 §0 point 3d)
requires that every saved Hybrid-GNN v2 seed of the R4 runs (``results/v5/p5_*`` and
the ``fold_<f>`` folders of ``p5_*_lwo``) can be rebuilt from its ``config.json`` and
``seed_<k>.pt`` and reproduces its saved predictions within ``1e-5`` m. Passing this
check shows that the saved models can be trusted for Phase R5 explanations and for
scoring future weeks observed after the freeze.

How it works
------------
- Discovers every ``p5_*`` run folder with a ``config.json`` and every ``fold_<f>``
  folder under ``p5_*_lwo`` (or checks only the ``RUN`` names / paths passed on the
  command line).
- Rebuilds each folder's inputs once with ``prepare(args_from_config(cfg))`` and
  replays every seed that has a ``seed_<k>.pt`` checkpoint, comparing the rebuilt
  predictions against ``seed_<k>.parquet`` in metres (undoing the per-well ``sd``
  scaling with ``SD_FLOOR``).
- Also compares rebuilt contributions against ``contrib_seed_<k>.parquet`` in metres
  when that file is present (interim pulls may omit contribution tables).
- Reports any seed lacking its ``seed_<k>.pt`` checkpoint as ``missing`` (a Gate R4
  failure, never a crash), never writes into any run folder, writes a CSV table to
  ``results/logs/replay_check_v5.csv``, prints a summary, and exits 1 on any failure.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import sys
import time

import numpy as np
import pandas as pd
import torch

from src.config import DATASET, RESULTS_DIR, ROOT
from src.models import hybrid_gnn as H
from src.models import response as R

HEAD_TOL_M = 1e-5
CONTRIB_TOL_M = 1e-5
WEEK_KEYS = ["code_bss", "week"]
CSV_COLUMNS = ["run", "fold", "seed", "max_abs_head_m", "max_abs_contrib_m", "status"]
DEFAULT_OUT = ROOT / "results" / "logs" / "replay_check_v5.csv"

_FOLD_RE = re.compile(r"fold_(\d+)")
_SEED_PT_RE = re.compile(r"seed_(\d+)\.pt")
_SEED_PQ_RE = re.compile(r"seed_(\d+)\.parquet")
_CONTRIB_PQ_RE = re.compile(r"contrib_seed_(\d+)\.parquet")


@dataclass(frozen=True)
class RunTarget:
    """One run folder (or leave-wells-out fold folder) to verify."""

    run: str
    fold: str
    folder: Path

    @property
    def label(self) -> str:
        return f"{self.run}/{self.fold}" if self.fold else self.run


@dataclass(frozen=True)
class SeedResult:
    """Replay outcome for one seed in one folder."""

    run: str
    fold: str
    seed: int | str
    max_abs_head_m: float
    max_abs_contrib_m: float
    status: str
    detail: str = ""

    def to_row(self) -> dict:
        return {
            "run": self.run,
            "fold": self.fold,
            "seed": self.seed,
            "max_abs_head_m": self.max_abs_head_m,
            "max_abs_contrib_m": self.max_abs_contrib_m,
            "status": self.status,
        }


def resolve_results_dir(results_dir: Path | str | None = None) -> Path:
    """Resolve the active results folder, honouring ``--results-dir`` and ``PFE_RESULTS``."""
    if results_dir is not None:
        return Path(results_dir)
    override = os.environ.get("PFE_RESULTS")
    if override:
        path = Path(override)
        return path if path.is_absolute() else ROOT / path
    return RESULTS_DIR


def _sorted_fold_dirs(parent: Path) -> list[Path]:
    folds = [
        child for child in parent.iterdir()
        if child.is_dir() and _FOLD_RE.fullmatch(child.name)
    ]
    return sorted(folds, key=lambda p: int(p.name.split("_", 1)[1]))


def _has_seed_files(folder: Path) -> bool:
    return any(
        p.is_file() and (
            _SEED_PT_RE.fullmatch(p.name)
            or _SEED_PQ_RE.fullmatch(p.name)
            or _CONTRIB_PQ_RE.fullmatch(p.name)
        )
        for p in folder.iterdir()
    )


def _run_label(folder: Path, results_dir: Path) -> str:
    try:
        return folder.resolve().relative_to(results_dir.resolve()).as_posix()
    except ValueError:
        return folder.name


def discover_targets(runs: list[str], results_dir: Path) -> list[RunTarget]:
    """Find the run and fold folders to check.

    With no explicit ``runs``, scans ``results_dir`` for every ``p5_*`` directory that
    holds a ``config.json`` and every ``fold_<f>`` directory inside ``p5_*_lwo``.
    """
    targets: list[RunTarget] = []
    if not runs:
        if not results_dir.is_dir():
            return targets
        for entry in sorted(results_dir.iterdir(), key=lambda p: p.name):
            if not entry.is_dir() or not entry.name.startswith("p5_"):
                continue
            if entry.name.endswith("_lwo"):
                for fold_dir in _sorted_fold_dirs(entry):
                    if (fold_dir / "config.json").is_file() or _has_seed_files(fold_dir):
                        targets.append(RunTarget(run=entry.name, fold=fold_dir.name, folder=fold_dir))
            elif (entry / "config.json").is_file():
                targets.append(RunTarget(run=entry.name, fold="", folder=entry))
        return targets

    for spec in runs:
        raw = Path(spec)
        folder = raw if raw.is_dir() else results_dir / raw
        if not folder.is_dir():
            raise FileNotFoundError(f"Run folder not found: {spec}")
        fold_dirs = _sorted_fold_dirs(folder)
        if folder.name.endswith("_lwo") or (not (folder / "config.json").is_file() and fold_dirs):
            if not fold_dirs:
                raise FileNotFoundError(f"No fold_<f> folders found in {folder}")
            run_name = _run_label(folder, results_dir)
            for fold_dir in fold_dirs:
                targets.append(RunTarget(run=run_name, fold=fold_dir.name, folder=fold_dir))
        elif (folder / "config.json").is_file():
            if _FOLD_RE.fullmatch(folder.name) and folder.parent.name.endswith("_lwo"):
                targets.append(
                    RunTarget(run=_run_label(folder.parent, results_dir), fold=folder.name, folder=folder)
                )
            else:
                targets.append(RunTarget(run=_run_label(folder, results_dir), fold="", folder=folder))
        else:
            raise FileNotFoundError(f"Missing config.json in {folder}")
    return targets


def align_tables(rebuilt: pd.DataFrame, saved: pd.DataFrame, keys: list[str], source: str):
    """Check columns and reorder ``saved`` rows to match ``rebuilt``'s key order."""
    if set(rebuilt.columns) != set(saved.columns):
        missing = sorted(set(rebuilt.columns) - set(saved.columns))
        extra = sorted(set(saved.columns) - set(rebuilt.columns))
        raise ValueError(f"{source}: saved columns differ (missing {missing}, extra {extra})")

    actual = rebuilt.set_index(keys, verify_integrity=True)
    expected = saved.set_index(keys, verify_integrity=True)
    order = expected.index.get_indexer(actual.index)
    if len(actual) != len(expected) or (order < 0).any():
        raise ValueError(f"{source}: saved keys {keys} differ from the replay")
    return actual, expected.take(order)


def max_head_diff_m(
    rebuilt_pred: pd.DataFrame,
    saved_pred: pd.DataFrame,
    sd: np.ndarray,
    sd_floor: float,
    source: str,
) -> float:
    """Maximum absolute prediction difference in metres across every well and week."""
    actual, expected = align_tables(rebuilt_pred, saved_pred, WEEK_KEYS, source)
    got = actual["z"].to_numpy(dtype=np.float64)
    want = expected["z"].to_numpy(dtype=np.float64)
    if not (np.isfinite(got).all() and np.isfinite(want).all()):
        raise ValueError(f"{source}: non-finite values in z")

    scale = np.maximum(np.asarray(sd, dtype=np.float64), sd_floor).reshape(-1)
    if scale.shape[0] != got.shape[0]:
        raise ValueError(f"{source}: sd length {scale.shape[0]} does not match {got.shape[0]} rows")
    delta_head = np.abs(got - want) * scale
    if not np.isfinite(delta_head).all():
        raise ValueError(f"{source}: non-finite head differences")
    return float(delta_head.max(initial=0.0))


def max_contrib_diff_m(rebuilt_contrib: pd.DataFrame, saved_contrib: pd.DataFrame, source: str) -> float:
    """Maximum absolute contribution difference in metres across every column, well, and week."""
    actual, expected = align_tables(rebuilt_contrib, saved_contrib, WEEK_KEYS, source)
    largest = 0.0
    for column in actual.columns:
        got = actual[column].to_numpy(dtype=np.float64)
        want = expected[column].to_numpy(dtype=np.float64)
        if not (np.isfinite(got).all() and np.isfinite(want).all()):
            raise ValueError(f"{source}: non-finite values in {column}")
        delta = np.abs(got - want)
        largest = max(largest, float(delta.max(initial=0.0)))
    return largest


def _discover_seeds(folder: Path, cfg: dict) -> tuple[list[int], set[int], set[int]]:
    """Return ``(all_seeds, pt_seeds, parquet_seeds)`` for one run or fold folder."""
    pt_seeds: set[int] = set()
    parquet_seeds: set[int] = set()
    contrib_seeds: set[int] = set()
    for path in folder.iterdir():
        if not path.is_file():
            continue
        if m := _SEED_PT_RE.fullmatch(path.name):
            pt_seeds.add(int(m.group(1)))
        elif m := _SEED_PQ_RE.fullmatch(path.name):
            parquet_seeds.add(int(m.group(1)))
        elif m := _CONTRIB_PQ_RE.fullmatch(path.name):
            contrib_seeds.add(int(m.group(1)))
    cfg_seeds = {int(s) for s in (cfg.get("seeds") or [])}
    all_seeds = sorted(pt_seeds | parquet_seeds | contrib_seeds | cfg_seeds)
    return all_seeds, pt_seeds, parquet_seeds


def _is_response_config(cfg: dict) -> bool:
    """True for v4-style response-model runs (ablation ladder rung 1: ``p5_L1_r1``)."""
    return cfg.get("model") != "hybrid_gnn_v2" and "mode" in cfg


def check_folder(target: RunTarget, tol: float = HEAD_TOL_M) -> tuple[RunTarget, list[SeedResult], float]:
    """Replay and verify every seed in one run or fold folder without writing into it."""
    torch.set_num_threads(1)
    started = time.perf_counter()
    folder = target.folder
    cfg_path = folder / "config.json"
    if not cfg_path.is_file():
        res = SeedResult(
            run=target.run,
            fold=target.fold,
            seed="",
            max_abs_head_m=math.nan,
            max_abs_contrib_m=math.nan,
            status="error",
            detail=f"missing {cfg_path.name}",
        )
        return target, [res], time.perf_counter() - started

    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        res = SeedResult(
            run=target.run,
            fold=target.fold,
            seed="",
            max_abs_head_m=math.nan,
            max_abs_contrib_m=math.nan,
            status="error",
            detail=f"could not read config.json: {exc}",
        )
        return target, [res], time.perf_counter() - started

    all_seeds, pt_seeds, parquet_seeds = _discover_seeds(folder, cfg)
    if not all_seeds:
        res = SeedResult(
            run=target.run,
            fold=target.fold,
            seed="",
            max_abs_head_m=math.nan,
            max_abs_contrib_m=math.nan,
            status="missing",
            detail="no seeds declared or saved in folder",
        )
        return target, [res], time.perf_counter() - started

    if cfg.get("dataset") is not None and cfg["dataset"] != DATASET:
        msg = f"saved for dataset {cfg['dataset']!r}, active PFE_DATASET is {DATASET!r}"
        results = [
            SeedResult(
                run=target.run,
                fold=target.fold,
                seed=seed,
                max_abs_head_m=math.nan,
                max_abs_contrib_m=math.nan,
                status="error",
                detail=msg,
            )
            for seed in all_seeds
        ]
        return target, results, time.perf_counter() - started

    # If no checkpoint exists at all, report every seed as missing without paying for prepare().
    if not pt_seeds:
        results = [
            SeedResult(
                run=target.run,
                fold=target.fold,
                seed=seed,
                max_abs_head_m=math.nan,
                max_abs_contrib_m=math.nan,
                status="missing",
                detail=f"missing checkpoint seed_{seed}.pt",
            )
            for seed in all_seeds
        ]
        return target, results, time.perf_counter() - started

    is_response = _is_response_config(cfg)
    try:
        if is_response:
            prep = R.prepare(R.args_from_config(cfg), verbose=False)
        else:
            prep = H.prepare(H.args_from_config(cfg), verbose=False)
    except Exception as exc:
        results = [
            SeedResult(
                run=target.run,
                fold=target.fold,
                seed=seed,
                max_abs_head_m=math.nan,
                max_abs_contrib_m=math.nan,
                status="error",
                detail=f"prepare failed: {exc}",
            )
            for seed in all_seeds
        ]
        return target, results, time.perf_counter() - started

    results: list[SeedResult] = []
    for seed in all_seeds:
        if seed not in pt_seeds:
            results.append(
                SeedResult(
                    run=target.run,
                    fold=target.fold,
                    seed=seed,
                    max_abs_head_m=math.nan,
                    max_abs_contrib_m=math.nan,
                    status="missing",
                    detail=f"missing checkpoint seed_{seed}.pt",
                )
            )
            continue
        if seed not in parquet_seeds:
            results.append(
                SeedResult(
                    run=target.run,
                    fold=target.fold,
                    seed=seed,
                    max_abs_head_m=math.nan,
                    max_abs_contrib_m=math.nan,
                    status="missing_predictions",
                    detail=f"missing predictions seed_{seed}.parquet",
                )
            )
            continue

        try:
            if is_response:
                net, data = R.replay(folder, seed, prep=prep)
                pz, contrib_df, _ = R.seed_outputs(net, data)
                sd_floor = R.SD_FLOOR
            else:
                net, data, graph_data = H.replay(folder, seed, prep=prep)
                pz, contrib_df, _ = H.seed_outputs(net, data, graph_data)
                sd_floor = H.SD_FLOOR

            pred_path = folder / f"seed_{seed}.parquet"
            rebuilt_pred = contrib_df[WEEK_KEYS].assign(z=pz.reshape(-1))
            sd = np.broadcast_to(np.asarray(data["sd"], dtype=np.float64), pz.shape)
            max_head = max_head_diff_m(rebuilt_pred, pd.read_parquet(pred_path), sd, sd_floor, pred_path.name)

            contrib_path = folder / f"contrib_seed_{seed}.parquet"
            if contrib_path.is_file():
                max_contrib = max_contrib_diff_m(contrib_df, pd.read_parquet(contrib_path), contrib_path.name)
            else:
                max_contrib = math.nan

            head_ok = max_head <= tol
            contrib_ok = math.isnan(max_contrib) or max_contrib <= tol
            if head_ok and contrib_ok:
                status = "ok"
                detail = ""
            else:
                status = "fail"
                parts = []
                if not head_ok:
                    parts.append(f"max_abs_head_m={max_head:.3e} m > {tol:.1e} m")
                if not contrib_ok:
                    parts.append(f"max_abs_contrib_m={max_contrib:.3e} m > {tol:.1e} m")
                detail = "; ".join(parts)

            results.append(
                SeedResult(
                    run=target.run,
                    fold=target.fold,
                    seed=seed,
                    max_abs_head_m=max_head,
                    max_abs_contrib_m=max_contrib,
                    status=status,
                    detail=detail,
                )
            )
        except Exception as exc:
            results.append(
                SeedResult(
                    run=target.run,
                    fold=target.fold,
                    seed=seed,
                    max_abs_head_m=math.nan,
                    max_abs_contrib_m=math.nan,
                    status="error",
                    detail=str(exc),
                )
            )

    return target, results, time.perf_counter() - started


def _worker_call(args: tuple[RunTarget, float]) -> tuple[RunTarget, list[SeedResult], float]:
    target, tol = args
    return check_folder(target, tol=tol)


def _fmt_metric(value: float) -> str:
    return "n/a" if math.isnan(value) else f"{value:.3e} m"


def _folder_summary_line(target: RunTarget, results: list[SeedResult], elapsed: float) -> str:
    n_ok = sum(r.status == "ok" for r in results)
    n_fail = sum(r.status == "fail" for r in results)
    n_missing = sum(r.status in ("missing", "missing_predictions") for r in results)
    n_err = sum(r.status == "error" for r in results)
    heads = [r.max_abs_head_m for r in results if not math.isnan(r.max_abs_head_m)]
    contribs = [r.max_abs_contrib_m for r in results if not math.isnan(r.max_abs_contrib_m)]
    worst_head = max(heads) if heads else math.nan
    worst_contrib = max(contribs) if contribs else math.nan
    return (
        f"{target.label}: seeds={len(results)} ok={n_ok} fail={n_fail} "
        f"missing={n_missing} error={n_err} "
        f"max |Δhead|={_fmt_metric(worst_head)} "
        f"max |Δcontrib|={_fmt_metric(worst_contrib)} ({elapsed:.1f}s)"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Replay saved v5 checkpoints and check predictions and contributions within 1e-5 m."
    )
    parser.add_argument(
        "runs",
        metavar="RUN",
        nargs="*",
        help="Run names (under results/v5/) or folder paths; default: all p5_* folders and p5_*_lwo folds.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of worker processes to run folders in parallel (default: 1).",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=None,
        help="Override the results directory (default: PFE_RESULTS or results/<PFE_DATASET>).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"Output CSV path (default: {DEFAULT_OUT.relative_to(ROOT)}).",
    )
    parser.add_argument(
        "--tol",
        type=float,
        default=HEAD_TOL_M,
        help=f"Maximum allowed absolute difference in metres (default: {HEAD_TOL_M:g}).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("--workers must be >= 1")
    if args.tol < 0:
        parser.error("--tol must be >= 0")

    results_dir = resolve_results_dir(args.results_dir)
    try:
        targets = discover_targets(args.runs, results_dir)
    except FileNotFoundError as exc:
        print(f"replay_check_v5: {exc}", file=sys.stderr, flush=True)
        return 1

    if not targets:
        print(f"No p5_* run folders found in {results_dir}; nothing to check (no CSV written).", flush=True)
        return 0

    started = time.perf_counter()
    work_items = [(target, args.tol) for target in targets]
    outcomes: list[tuple[RunTarget, list[SeedResult], float] | None] = [None] * len(work_items)

    def _report_folder(target: RunTarget, folder_results: list[SeedResult], elapsed: float) -> None:
        print(_folder_summary_line(target, folder_results, elapsed), flush=True)
        for item in folder_results:
            if item.status != "ok":
                seed_text = f"seed {item.seed}" if item.seed != "" else "folder"
                print(
                    f"  FAIL {target.label} {seed_text}: {item.status} ({item.detail})",
                    file=sys.stderr,
                    flush=True,
                )

    if args.workers == 1 or len(work_items) == 1:
        for idx, item in enumerate(work_items):
            outcome = _worker_call(item)
            outcomes[idx] = outcome
            _report_folder(*outcome)
    else:
        torch.set_num_threads(1)
        max_workers = min(args.workers, len(work_items))
        with ProcessPoolExecutor(max_workers=max_workers) as pool:
            future_to_idx = {
                pool.submit(_worker_call, item): idx for idx, item in enumerate(work_items)
            }
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                outcome = future.result()
                outcomes[idx] = outcome
                _report_folder(*outcome)

    all_results: list[SeedResult] = []
    for outcome in outcomes:
        assert outcome is not None
        all_results.extend(outcome[1])

    df = pd.DataFrame([r.to_row() for r in all_results], columns=CSV_COLUMNS)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)

    n_total = len(all_results)
    n_ok = sum(r.status == "ok" for r in all_results)
    n_fail = sum(r.status == "fail" for r in all_results)
    n_missing = sum(r.status in ("missing", "missing_predictions") for r in all_results)
    n_err = sum(r.status == "error" for r in all_results)
    heads = [r.max_abs_head_m for r in all_results if not math.isnan(r.max_abs_head_m)]
    contribs = [r.max_abs_contrib_m for r in all_results if not math.isnan(r.max_abs_contrib_m)]
    worst_head = max(heads) if heads else math.nan
    worst_contrib = max(contribs) if contribs else math.nan
    passed = n_total > 0 and n_ok == n_total
    verdict = "PASS" if passed else "FAIL"

    print(
        f"Summary ({verdict}): folders={len(targets)} seeds={n_total} "
        f"ok={n_ok} fail={n_fail} missing={n_missing} error={n_err} "
        f"max |Δhead|={_fmt_metric(worst_head)} max |Δcontrib|={_fmt_metric(worst_contrib)} "
        f"(limit {args.tol:.1e} m, {time.perf_counter() - started:.1f}s) -> {args.out}",
        flush=True,
    )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
