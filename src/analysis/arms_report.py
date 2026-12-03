"""Read the planned Phase 4 contrasts (analysis plan §6, §10 and §14 items 18, 20).

    PFE_DATASET=v4 python -m src.analysis.arms_report [--config configs/phase4_contrasts_dev.json]

Compare the drought log RMSE ratio on core wells. Negative values favour arm a.
Rebuild Phase 4 aggregates from the ten declared starts and use the same
starts for the bands. Apply Holm to the declared family in each regime ×
reconstruction cell. Leave the cell pending until every test has a p-value.
Detection requires p_holm < alpha, an interval excluding zero, and a median
outside both same-arm bands. A detected effect at or above the absolute
smallest effect is reported separately from a smaller detected effect. Otherwise
a whole interval strictly inside the smallest-effect bounds gives "no effect of
interest". All other results are undecided, with the compatible interval shown.

Use R1 validation to select each reconstruction's soft penalty. Carry that
setting into R2 as fixed-configuration transfer. Show the graph draws' range
and the same-arm band as separate sources of variation.

For v5, plan v3 §5 and §9 item 4 declare fewer seeds for graph controls,
reconstructions 2 and 3 only in R1, and one R1 soft-strength choice reused by
the lean matrix. The ladder (§4) reports bootstrap intervals without tests.
"""
import argparse
from collections import defaultdict
from functools import cached_property
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.analysis import ladder_report as ladder, stats
from src.config import DATASET, ROOT
from src.dataset.placeholders import load_mask
from src.models.evaluate import DS, MIN_WEEKS, PREDICTION_KEYS, RESULTS, score
from src.models.response import SD_FLOOR

CONFIG = ROOT / "configs" / ("phase5_contrasts.json" if DATASET == "v5" else "phase4_contrasts.json")
DEV_CONFIG = CONFIG.with_name("phase4_contrasts_dev.json")
REGIME_NAMES = {"": "R1", "_lwo": "R2", "_f25": "R3 25%", "_f50": "R3 50%", "_refit": "Refit"}
METRICS = ("NSE", "skill", "KGE", "RMSE")
EFFECT = "median log(RMSE a / RMSE b)"
DETECTED = "detected, at least the smallest effect"
SMALL = "detected, below the smallest effect"
NO_EFFECT = "no effect of interest"
UNDECIDED = "undecided"
PLAN_STARTS = 10
PLAN_SEEDS = tuple(range(PLAN_STARTS))
PLAN_SEED_FILES = {f"seed_{seed}.parquet" for seed in PLAN_SEEDS}


class SavedRuns:
    """Rebuild declared ensembles in memory (plan v3 §5 and §9 item 4 for v5)."""

    def __init__(self, results=RESULTS, planned_seeds=None, validation_only=False):
        self.results = results
        self.planned_seeds = planned_seeds or {}
        self.validation_only = validation_only
        self._metrics = {}
        self._bands = {}
        self._scaling = {}
        self.aggregate_seeds = {}
        self.pending = {}

    def declared_seeds(self, run):
        """Use the most specific matching prefix; older configs keep ten starts."""
        prefixes = [prefix for prefix in self.planned_seeds if run.startswith(prefix)]
        return tuple(sorted(self.planned_seeds[max(prefixes, key=len)])) if prefixes else PLAN_SEEDS

    @staticmethod
    def seed_key(run, regime, seeds=None):
        return (run, regime) if seeds is None else (run, regime, tuple(sorted(seeds)))

    @cached_property
    def wells(self):
        return pd.read_parquet(DS / "wells.parquet")

    @cached_property
    def splits(self):
        return json.loads((DS / "splits.json").read_text())

    @cached_property
    def observed(self):
        return ladder.drought_support()

    def scale(self, regime):
        window = regime.removeprefix("_") if regime in ("_f25", "_f50") else ""
        if window not in self._scaling:
            panel = self.results / "_cache" / (f"panel_{window}.parquet" if window else "panel.parquet")
            if panel.is_file():
                scale = pd.read_parquet(panel, columns=["code_bss", "mu", "sd"]).drop_duplicates("code_bss")
                scale = scale.set_index("code_bss")
            else:
                # Match the unscreened weekly heads and training window of features.build_panel.
                start, end = self.splits["train"]
                if window:
                    start = self.splits["r3_starts"][window]
                h = pd.read_parquet(DS / "heads_weekly.parquet", columns=["code_bss", "week", "head"])
                scale = (h.loc[h["week"].between(start, end)].groupby("code_bss")["head"]
                         .agg(mu="mean", sd="std"))
            self._scaling[window] = scale
        return self._scaling[window]

    def seed_frames(self, path, regime, files=None):
        if files is None:
            files = sorted(path.glob("seed_*.parquet"))
        if not files:
            return {}
        panel = self.results / "_cache" / "panel.parquet"
        if (regime not in ("_f25", "_f50") and self.results == ladder.RESULTS
                and panel.is_file()):
            keys = ["code_bss", "week"]
            scale = pd.read_parquet(panel, columns=[*keys, "mu", "sd"]).set_index(keys)
            how = "inner"
        else:
            keys, scale, how = ["code_bss"], self.scale(regime), "left"
        frames = {}
        for file in files:
            filters = None
            if self.validation_only:
                start, end = map(pd.Timestamp, self.splits["validation"])
                filters = [("week", ">=", start), ("week", "<=", end)]
            z = pd.read_parquet(file, filters=filters).join(scale, on=keys, how=how)
            frames[int(file.stem.split("_")[1])] = (z.assign(pred=z["mu"] + z["sd"].clip(lower=SD_FLOOR) * z["z"],
                                                              task="simulation", horizon=0)
                                                    [["code_bss", "week", "pred", "task", "horizon"]]
                                                    .dropna(subset=["pred"]))
        return frames

    def frames(self, run, regime, seeds=None):
        path = self.results / run
        split = self.splits["leave_wells_out"] if regime == "_lwo" else None
        paths = [path] if split is None else [path / f"fold_{k}" for k in range(split["n_folds"])]
        files = [sorted(f for f in folder.glob("seed_*.parquet") if f.is_file()) for folder in paths]
        expected = {f"seed_{seed}.parquet" for seed in self.declared_seeds(run)}
        if run.startswith(("p4_", "p5_")) and any({f.name for f in group} != expected for group in files):
            self.pending[run] = {folder.name: tuple(f.stem for f in group) for folder, group in zip(paths, files)}
            return {}
        if seeds is not None:
            selected = set(seeds)
            if not selected or any(not selected.issubset({int(f.stem.split("_")[1]) for f in group})
                                   for group in files):
                raise ValueError(f"{run}: contrast seeds must be a nonempty subset of the run's seeds")
            files = [[f for f in group if int(f.stem.split("_")[1]) in selected] for group in files]
        folds = [self.seed_frames(folder, regime, group) for folder, group in zip(paths, files)]
        if regime != "_lwo":
            return folds[0]
        fold_of = split["fold_of_well"]
        seeds = set(folds[0])
        if not seeds or any(set(fold) != seeds for fold in folds):
            return {}
        return {seed: pd.concat([fold[seed].loc[fold[seed]["code_bss"].map(fold_of).eq(k)]
                                 for k, fold in enumerate(folds)], ignore_index=True)
                for seed in sorted(seeds)}

    def _score_seeds(self, run, regime, seeds=None):
        frames = self.frames(run, regime) if seeds is None else self.frames(run, regime, seeds)
        if not frames:
            return None
        predictions = pd.concat(frames.values())
        if run.startswith(("p4_", "p5_")) or seeds is not None:
            for seed, frame in frames.items():
                if frame.duplicated(PREDICTION_KEYS).any():
                    raise ValueError(f"{run}: duplicate prediction keys in seed {seed}")
            grouped = predictions.loc[np.isfinite(predictions["pred"])].groupby(PREDICTION_KEYS, as_index=False)
            means = grouped.agg(pred=("pred", "mean"), count=("pred", "size"))
            # A well-week contributes only when every declared start predicted it.
            pred = means.loc[means["count"].eq(len(frames)), [*PREDICTION_KEYS, "pred"]]
        else:
            pred = predictions.groupby(PREDICTION_KEYS, as_index=False)["pred"].mean()
        table = score(pred)
        self.aggregate_seeds[self.seed_key(run, regime, seeds)] = tuple(sorted(frames))
        return table

    def metrics(self, run, regime, seeds=None):
        key = self.seed_key(run, regime, seeds)
        if key not in self._metrics:
            path = self.results / run
            saved, pred_file = path / "metrics_per_well.csv", path / "predictions.parquet"
            table = None
            if run.startswith(("p4_", "p5_")) or seeds is not None:
                table = self._score_seeds(run, regime, seeds)
            elif saved.is_file():
                table = pd.read_csv(saved)
            elif pred_file.is_file():
                table = score(pd.read_parquet(pred_file))
            elif regime == "_lwo":
                table = self._score_seeds(run, regime)
            self._metrics[key] = table
        return self._metrics[key]

    def band(self, run, regime, metrics, seeds=None):
        key = self.seed_key(run, regime, seeds)
        if key not in self._bands:
            frames = self.frames(run, regime) if seeds is None else self.frames(run, regime, seeds)
            bounds = None
            if len(frames) >= 4:
                codes = ladder.per_well(metrics, metric="RMSE").dropna().index
                obs = self.observed.loc[:, self.observed.columns.intersection(codes)]
                # Keep the same observed weeks in both halves, and avoid unscorable wells.
                for frame in frames.values():
                    available = frame.pivot(index="week", columns="code_bss", values="pred")
                    obs = obs.where(np.isfinite(available.reindex_like(obs)))
                obs = obs.loc[:, obs.notna().sum() >= MIN_WEEKS]
                if len(obs.columns):
                    lo, hi, _ = ladder.band(frames, obs, self.wells, np.random.default_rng(2026))
                    if np.isfinite([lo, hi]).all():
                        bounds = (lo, hi)
            self._bands[key] = bounds, tuple(sorted(frames))
        return self._bands[key]

    def validation_nse_half_width(self, run, metrics):
        """Compare two five-start means using the median core validation NSE."""
        frames = self.frames(run, "")
        if tuple(sorted(frames)) != PLAN_SEEDS:
            return None
        scores = ladder.per_well(metrics, split="validation")
        codes = scores[np.isfinite(scores)].index
        heads = pd.read_parquet(DS / "heads_weekly.parquet", columns=["code_bss", "week", "head"])
        start, end = self.splits["validation"]
        heads = heads.loc[heads["week"].between(start, end) & heads["code_bss"].isin(codes)]
        mask = load_mask()
        if mask is not None:
            keys = ["code_bss", "week"]
            heads = heads.loc[~pd.MultiIndex.from_frame(heads[keys]).isin(pd.MultiIndex.from_frame(mask[keys]))]
        observed = heads.pivot(index="week", columns="code_bss", values="head")
        wide = np.stack([frames[seed].pivot(index="week", columns="code_bss", values="pred")
                         .reindex_like(observed).to_numpy() for seed in PLAN_SEEDS])
        # The ensemble score requires a prediction from every start on a scored week.
        obs = observed.where(np.isfinite(wide).all(axis=0))
        scorable = (obs.notna().sum() >= MIN_WEEKS).to_numpy()
        obs, wide = obs.to_numpy()[:, scorable], wide[:, :, scorable]
        variance = np.nansum((obs - np.nanmean(obs, axis=0)) ** 2, axis=0)
        variable = np.isfinite(variance) & (variance > 0)
        if not variable.any():
            return None
        obs, wide, variance = obs[:, variable], wide[:, :, variable], variance[variable]
        rng = np.random.default_rng(2026)
        differences = []
        for _ in range(ladder.N_BAND):
            halves = rng.permutation(PLAN_STARTS).reshape(2, -1)
            pred = wide[halves].mean(axis=1)
            nse = 1 - np.nansum((pred - obs) ** 2, axis=1) / variance
            a, b = np.median(nse, axis=1)
            differences.append(a - b)
        lo, hi = np.percentile(differences, [2.5, 97.5])
        return (hi - lo) / 2 if np.isfinite([lo, hi]).all() else None

    def coverage(self, run, regime):
        path = self.results / run
        if regime != "_lwo":
            return _coverage(path)
        folds = [_coverage(path / f"fold_{k}") for k in range(self.splits["leave_wells_out"]["n_folds"])]
        if not any(folds):
            return _coverage(path)
        if all(value == folds[0] for value in folds):
            return "all folds: " + folds[0]
        return "<br>".join(f"fold {k}: {value or 'unavailable'}" for k, value in enumerate(folds))


def _coverage(path):
    schema = path / "schema.json"
    relations = json.loads(schema.read_text()).get("wells_with_relation", {}) if schema.is_file() else {}
    counts = []
    for name, value in sorted(relations.items()):
        if isinstance(value, dict):
            core = f" ({value['core_wells']} core)" if "core_wells" in value else ""
            value = f"{value['wells']}{core}"
        counts.append(f"{name} {value}")
    return ", ".join(counts)


def union_band(a, b):
    if a is None or b is None:
        return None
    first, second = sorted((a, b))
    if first[1] >= second[0]:
        return ((first[0], max(first[1], second[1])),)
    return first, second


def classify(median, interval, union, p_holm, smallest_effect=0.05, alpha=0.05):
    lo, hi = interval
    excludes_zero = np.isfinite(interval).all() and lo <= hi and (lo > 0 or hi < 0)
    outside = union is not None and np.isfinite(median) and all(
        median < start or median > end for start, end in union)
    if p_holm is not None and p_holm < alpha and excludes_zero and outside:
        return DETECTED if abs(median) >= smallest_effect else SMALL
    if -smallest_effect < lo <= hi < smallest_effect:
        return NO_EFFECT
    return UNDECIDED


def aggregate_draws(rows):
    effects = [row[EFFECT] for row in rows if np.isfinite(row[EFFECT])]
    if not effects:
        return {"n": 0, "median": np.nan, "range": (np.nan, np.nan), "width": np.nan, "ratio": np.nan}
    lo, hi = min(effects), max(effects)
    band = rows[0]["band_a"]
    width = band[1] - band[0] if band is not None else np.nan
    return {"n": len(effects), "median": np.median(effects), "range": (lo, hi), "width": width,
            "ratio": (hi - lo) / width if width > 0 else np.nan}


def reconstruction_agreement(rows, reconstructions):
    by_reconstruction = {row["reconstruction"]: row for row in rows}
    pending = [r for r in reconstructions
               if r not in by_reconstruction or by_reconstruction[r].get("pending")]
    if pending:
        return "Pending. Reconstructions awaiting a decision: " + ", ".join(map(str, pending))
    classes, keys = {}, {}
    for row in rows:
        reconstruction, classification = row["reconstruction"], row["classification"]
        label, key = classification, classification
        if classification in (DETECTED, SMALL):
            favours = "a" if row[EFFECT] < 0 else "b"
            label += f" (favours {favours})"
            key = ("detected", favours)
        classes[reconstruction], keys[reconstruction] = label, key
    detail = ", ".join(f"({r}) {classes[r]}" for r in reconstructions)
    return ("Yes. " if len({keys[r] for r in reconstructions}) == 1 else "Depends on reconstruction. ") + detail


def adjust_families(rows):
    cells = defaultdict(list)
    for row in rows:
        cells[row["family"], row["regime"], row["reconstruction"]].append(row)
    for cell in cells.values():
        values = [row.get("p_cluster") for row in cell]
        available = [p is not None and np.isfinite(p) for p in values]
        count = sum(available)
        adjusted = stats.holm([p if present else 1.0 for p, present in zip(values, available)])
        if count == len(cell):
            for row, p in zip(cell, adjusted):
                row["p_holm"] = p
        else:
            for row, p, present in zip(cell, adjusted, available):
                row["pending"] = f"pending: family incomplete, {count} of {len(cell)} tests"
                if present:
                    row["p_holm_interim"] = p


def _run_name(stem, regime, reconstruction):
    if reconstruction != 1:
        if not stem.endswith("_r1"):
            raise ValueError(f"missing reconstruction suffix in {stem}")
        stem = stem.removesuffix("_r1") + f"_r{reconstruction}"
    return stem + regime


def _cases(config, spec):
    for regime in spec.get("regimes", config["regimes"]):
        for reconstruction in spec.get("reconstructions", config["reconstructions"]):
            if ("reconstruction_regimes" not in config or reconstruction == 1
                    or regime in config["reconstruction_regimes"]):
                yield regime, reconstruction


def _contrast_row(runs, spec, a, b, regime, reconstruction, family, draw=None):
    row = {"name": spec["name"], "family": family, "a": a, "b": b, "regime": regime,
            "reconstruction": reconstruction, "draw": draw, "p_cluster": None, "p_holm": None,
            "p_holm_interim": None, "classification": None,
            "aggregate_seeds_a": runs.aggregate_seeds.get(runs.seed_key(a, regime, spec.get("seeds"))),
            "aggregate_seeds_b": runs.aggregate_seeds.get(runs.seed_key(b, regime, spec.get("seeds"))),
            "band_seeds_a": (), "band_seeds_b": (),
            "coverage_requested": bool(spec.get("coverage"))}
    if "seeds" in spec:
        row["seeds"] = spec["seeds"]
    return row


def _descriptive_contrast(ma, mb, wells):
    """Bootstrap the ladder's effect without running a hypothesis test (plan v3 §4)."""
    a, b = (ladder.per_well(table, metric="RMSE") for table in (ma, mb))
    paired = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
    diff = np.log(paired["a"] / paired["b"])
    supports = [ladder.per_well(table, metric="support").reindex(paired.index) for table in (ma, mb)]
    if len(diff) >= 5:
        groups, _ = stats._groups(diff, wells)
        interval = tuple(stats._boot_ci(groups, 2026))
        effect, share = float(diff.median()), float((diff < 0).mean())
    else:
        effect, share, interval = np.nan, np.nan, (np.nan, np.nan)
    return {EFFECT: effect, "interval": interval, "share of wells a better": share,
            "support mismatch": int((supports[0] != supports[1]).sum())}


def _compare(runs, spec, a, b, regime, reconstruction, missing, *, family=None, draw=None, descriptive=False):
    seeds = spec.get("seeds")
    ma, mb = (runs.metrics(run, regime) if seeds is None else runs.metrics(run, regime, seeds) for run in (a, b))
    row = _contrast_row(runs, spec, a, b, regime, reconstruction, family, draw)
    if descriptive:
        row["descriptive"] = True
        for key in ("p_cluster", "p_holm", "p_holm_interim"):
            row.pop(key)
    unavailable = [name for name, m in ((a, ma), (b, mb)) if m is None]
    if unavailable:
        missing.update(unavailable)
        return row if family is not None or descriptive else None
    if family is not None:
        try:
            stats.paired(ma, mb, runs.wells, metric="RMSE", strict=True)
        except ValueError as error:
            raise ValueError(f"{a} vs {b}: {error}") from error
    values = _descriptive_contrast(ma, mb, runs.wells) if descriptive else ladder.contrast(ma, mb, runs.wells)
    band_a, seeds_a = runs.band(a, regime, ma) if seeds is None else runs.band(a, regime, ma, seeds)
    band_b, seeds_b = runs.band(b, regime, mb) if seeds is None else runs.band(b, regime, mb, seeds)
    return row | values | {"band_a": band_a, "band_b": band_b, "band_seeds_a": seeds_a,
                           "band_seeds_b": seeds_b, "starts_a": len(seeds_a), "starts_b": len(seeds_b),
                           "union": union_band(band_a, band_b),
                           "scores_a": tuple(ladder.per_well(ma, metric=m).median() for m in METRICS),
                           "scores_b": tuple(ladder.per_well(mb, metric=m).median() for m in METRICS),
                           "coverage_a": runs.coverage(a, regime) if spec.get("coverage") else "",
                           "coverage_b": runs.coverage(b, regime) if spec.get("coverage") else ""}


def _select_soft(runs, stem, reconstruction, declared, missing):
    entries, tables = [], {}
    for setting in declared:
        run = _run_name(stem.format(best=setting), "", reconstruction)
        table = runs.metrics(run, "")
        tables[run] = table
        val = ladder.per_well(table, split="validation").median() if table is not None else np.nan
        if not np.isfinite(val):
            missing.add(run + (" (no core validation NSE)" if table is not None else ""))
        entries.append((setting, run, val))
    if not entries or any(not np.isfinite(v) for _, _, v in entries):
        return None, None, entries
    best, run, best_score = max(entries, key=lambda entry: (entry[2], entry[0]))
    stronger = [(setting, val) for setting, _, val in entries if setting > best]
    if stronger:
        half_width = runs.validation_nse_half_width(run, tables[run])
        if half_width is not None:
            within = [setting for setting, val in stronger if val >= best_score - half_width]
            if within:
                return max(within), "within the band of the best", entries
    return best, "best", entries


def compute(config, runs):
    """Evaluate declared cases in order, recording every run still needed."""
    if "planned_seeds" in config:
        planned = config["planned_seeds"]
        if planned != runs.planned_seeds:
            runs._metrics.clear()
            runs._bands.clear()
            runs.aggregate_seeds.clear()
            runs.pending.clear()
            runs.planned_seeds = planned
    missing, families, exploratory, controls, selections = set(), [], [], [], {}
    ladder_rows = []
    groups = [(name, spec) for name, specs in config["families"].items() for spec in specs]
    groups += [(None, spec) for spec in config.get("exploratory", [])]
    for family, spec in groups:
        for regime, reconstruction in _cases(config, spec):
            stem = spec["a"]
            b = _run_name(spec["b"], regime, reconstruction)
            if "{best}" in stem:
                # The lean v5 matrix runs the grid only for reconstruction 1, then reuses its choice.
                selection_reconstruction = 1 if stem.startswith("p5_") else reconstruction
                if selection_reconstruction not in selections:
                    selections[selection_reconstruction] = _select_soft(
                        runs, stem, selection_reconstruction, config["soft_candidates"], missing)
                selected, _, _ = selections[selection_reconstruction]
                if selected is None:
                    if runs.metrics(b, regime) is None:
                        missing.add(b)
                    candidates = [] if stem.startswith("p5_") else config["soft_candidates"]
                    for setting in candidates:
                        candidate = _run_name(stem.format(best=setting), regime, reconstruction)
                        if runs.metrics(candidate, regime) is None:
                            missing.add(candidate)
                    if family is not None:
                        families.append(_contrast_row(runs, spec, None, b, regime, reconstruction, family))
                    continue
                stem = stem.format(best=selected)
            a = _run_name(stem, regime, reconstruction)
            row = _compare(runs, spec, a, b, regime, reconstruction, missing, family=family)
            if row is not None:
                (families if family is not None else exploratory).append(row)

    for spec in config.get("controls", []):
        for regime, reconstruction in _cases(config, spec):
            b_stem = spec["b"]
            a = _run_name(spec["a"], regime, reconstruction)
            draws = spec.get("draws", [None])
            rows = []
            for draw in draws:
                b = _run_name(b_stem.format(d=draw), regime, reconstruction)
                row = _compare(runs, spec, a, b, regime, reconstruction, missing, draw=draw)
                if row is not None:
                    rows.append(row)
            controls.append({"name": spec["name"], "regime": regime, "reconstruction": reconstruction,
                             "expected": len(draws), "rows": rows, **aggregate_draws(rows)})

    for spec in config.get("ladder", []):
        for regime, reconstruction in _cases(config, spec):
            a, b = (_run_name(spec[arm], regime, reconstruction) for arm in ("a", "b"))
            ladder_rows.append(_compare(runs, spec, a, b, regime, reconstruction, missing, descriptive=True))

    adjust_families(families)
    for row in [*families, *exploratory, *(r for control in controls for r in control["rows"]), *ladder_rows]:
        if row.get("pending"):
            continue
        if EFFECT not in row and row.get("descriptive"):
            continue
        for arm in ("a", "b"):
            run = row[arm]
            expected = tuple(sorted(row["seeds"])) if row.get("seeds") is not None else runs.declared_seeds(run)
            if run.startswith(("p4_", "p5_")) and (
                    row[f"aggregate_seeds_{arm}"] != expected or row[f"band_seeds_{arm}"] != expected):
                raise AssertionError(f"{run}: aggregate and band must both use the declared seed IDs")
        if row.get("descriptive"):
            continue
        row["classification"] = classify(row[EFFECT], row["interval"], row["union"], row["p_holm"],
                                         config["smallest_effect"], config["alpha"])
    report = {"families": families, "exploratory": exploratory, "controls": controls,
              "missing": sorted(missing), "pending": runs.pending, "soft": selections}
    if "ladder" in config:
        report["ladder"] = ladder_rows
    return report


def _number(value):
    return f"{value:.4g}" if value is not None and np.isfinite(value) else "—"


def _interval(bounds):
    return f"[{_number(bounds[0])}, {_number(bounds[1])}]" if bounds is not None else "—"


def _table(headers, rows):
    def line(values):
        return "| " + " | ".join(str(v).replace("|", "&#124;") for v in values) + " |"
    return "\n".join([line(headers), line("---" for _ in headers), *(line(row) for row in rows)])


def _seed_ids(seeds):
    if seeds == PLAN_SEEDS:
        return f"{seeds[0]}–{seeds[-1]}"
    return ", ".join(map(str, seeds)) if seeds else "—"


def _band_text(row, arm):
    if row.get("seeds") is not None and len(row[f"band_seeds_{arm}"]) < 4:
        return "unavailable (needs at least 4 seeds)"
    return _interval(row.get(f"band_{arm}"))


def _ladder_table(rows):
    return _table(["Contrast", "Regime", "Recon.", "Runs a / b", "Median log RMSE ratio", "95% interval",
                   "Band a", "Band b", "Aggregate seeds a / b", "Band seeds a / b"],
                  [[row["name"], REGIME_NAMES[row["regime"]], row["reconstruction"], f"{row['a']}<br>{row['b']}",
                    _number(row.get(EFFECT)), _interval(row.get("interval")), _band_text(row, "a"),
                    _band_text(row, "b"),
                    f"{_seed_ids(row['aggregate_seeds_a'])}<br>{_seed_ids(row['aggregate_seeds_b'])}",
                    f"{_seed_ids(row['band_seeds_a'])}<br>{_seed_ids(row['band_seeds_b'])}"] for row in rows])


def _contrast_table(rows, development):
    header = ["Contrast", "Regime", "Recon.", "Reading", "Runs a / b", "Median log RMSE ratio",
              "95% interval", "Share a better", "Cluster p", "Holm p", "Band a", "Band b", "Union",
              "Starts a / b", "Aggregate seeds a / b", "Band seeds a / b", "Support mismatches",
              "NSE / skill / KGE″ / RMSE (a)",
              "NSE / skill / KGE″ / RMSE (b)", "Classification"]
    show_coverage = any(row["coverage_requested"] for row in rows)
    if show_coverage:
        header += ["Coverage a", "Coverage b"]
    display = []
    for row in rows:
        if development:
            reading = "development (exploratory)"
        elif row["family"] is None:
            reading = "exploratory"
        elif row["regime"] or row["reconstruction"] != 1:
            reading = "robustness"
        else:
            reading = "confirmatory"
        if not development and (row.get("a") or row["b"]).startswith("p5_"):
            reading = "exploratory (robustness)" if row["regime"] or row["reconstruction"] != 1 else "exploratory"
        classification = row.get("pending") or row["classification"]
        if classification == UNDECIDED and np.isfinite(row["interval"]).all():
            lo, hi = map(_number, row["interval"])
            classification += f"<br>compatible with effects from {lo} to {hi}"
        name = row["name"] + (f" (draw {row['draw']})" if row["draw"] is not None else "")
        union = " ∪ ".join(map(_interval, row["union"])) if row.get("union") is not None else "—"
        holm = _number(row["p_holm"])
        if row["p_holm_interim"] is not None:
            holm = _number(row["p_holm_interim"]) + "<br>interim (family incomplete)"
        values = [name, REGIME_NAMES[row["regime"]], row["reconstruction"], reading,
                  f"{row['a'] or 'pending soft selection'}<br>{row['b']}", _number(row.get(EFFECT)),
                  _interval(row.get("interval")), _number(row.get("share of wells a better")),
                  _number(row["p_cluster"]), holm, _band_text(row, "a"), _band_text(row, "b"), union,
                  f"{row.get('starts_a', '—')} / {row.get('starts_b', '—')}",
                  f"{_seed_ids(row['aggregate_seeds_a'])}<br>{_seed_ids(row['aggregate_seeds_b'])}",
                  f"{_seed_ids(row['band_seeds_a'])}<br>{_seed_ids(row['band_seeds_b'])}",
                  row.get("support mismatch", "—"), " / ".join(map(_number, row["scores_a"])) if "scores_a" in row else "—",
                  " / ".join(map(_number, row["scores_b"])) if "scores_b" in row else "—",
                  classification]
        if show_coverage:
            values += [row.get("coverage_a") or "—", row.get("coverage_b") or "—"]
        display.append(values)
    return _table(header, display) if display else "No contrasts available."


def render(config, report, development=False):
    smallest, alpha = config["smallest_effect"], config["alpha"]
    lines = ["# Phase 4 arm contrasts", "", "Generated by `python -m src.analysis.arms_report`.", "",
             "The effect is the median drought log(RMSE a / RMSE b) over paired core wells. "
             "Negative values favour a. Intervals use the cluster bootstrap.", "",
             f"Detection requires Holm p < {alpha:g}, an interval excluding zero and a median "
             "strictly outside the union of the two same-arm bands. Detected magnitudes at or "
             f"above {smallest:g} meet the smallest effect. Smaller detections have their own class. "
             f"A whole interval strictly inside (−{smallest:g}, +{smallest:g}) gives no effect of "
             "interest when the detection rule fails. Other results are undecided.", "",
             "Holm uses every declared test in each family and regime × reconstruction cell. "
             "An incomplete family stays pending. Interim Holm values count a missing p-value as 1. "
             "A dash marks unavailable quantities. Phase 4 aggregates and same-arm bands use "
             "starts 0–9. The band compares two disjoint halves of these starts."]
    if "planned_seeds" in config:
        lines[-1] = ("Holm uses every declared test in each family and regime × reconstruction cell. "
                     "An incomplete family stays pending. Interim Holm values count a missing p-value as 1. "
                     "A dash marks unavailable quantities. Aggregates and same-arm bands use each run's planned "
                     "seeds, restricted to the same seed subset when declared by a contrast. A band needs at least "
                     "4 seeds; with 5 seeds each draw compares two disjoint pairs and leaves one seed out.")
    if development:
        lines += ["", "**Development only.** These are saved ladder runs and illustrative control draws."]
    if report["soft"]:
        values = []
        for reconstruction, (selected, reason, entries) in sorted(report["soft"].items()):
            values.append([reconstruction, "pending complete grid" if selected is None else selected, reason or "—",
                           "<br>".join(f"{name}: {_number(val)}" for _, name, val in entries)])
        selection_text = ("Choose the strongest penalty within one same-arm band half-width of the best R1 median "
                          "core validation NSE for each reconstruction. R2 uses the selected R1 setting.")
        if "reconstruction_regimes" in config:
            selection_text = ("Choose the strongest penalty within one same-arm band half-width of the best R1 "
                              "median core validation NSE for reconstruction 1. Reuse this strength in R2 and "
                              "in R1 reconstructions 2 and 3 (the lean matrix).")
        lines += ["", "## Soft-penalty selection", "", selection_text, "",
                  _table(["Recon.", "Selected penalty", "Reason", "R1 validation NSE by run"], values)]
    for family in config["families"]:
        rows = [row for row in report["families"] if row["family"] == family]
        lines += ["", f"## {family}", "", _contrast_table(rows, development)]

    if not development and len(config["reconstructions"]) > 1:
        stability = []
        for family, specs in config["families"].items():
            for spec in specs:
                rows = [row for row in report["families"] if row["family"] == family
                        and row["name"] == spec["name"] and row["regime"] == ""]
                stability.append([family, spec["name"], reconstruction_agreement(rows, config["reconstructions"])])
        lines += ["", "## Holds under all reconstructions in R1", "",
                  _table(["Family", "Contrast", "Agreement"], stability)]

    names = dict.fromkeys(group["name"] for group in report["controls"])
    if names:
        lines += ["", "## Graph controls (exploratory)", "",
                  "The draw range uses each draw's median effect. The ratio divides its span by "
                  "arm a's same-arm band width (arm D for the Phase 4 controls). "
                  "One scored graph has zero span. Scored and declared counts show the available draws."]
    for name in names:
        groups = [group for group in report["controls"] if group["name"] == name]
        summaries = [[REGIME_NAMES[g["regime"]], g["reconstruction"], f"{g['n']} / {g['expected']}",
                      _number(g["median"]), _interval(g["range"]), _number(g["width"]), _number(g["ratio"])]
                     for g in groups]
        lines += ["", f"### {name}", "", _contrast_table([row for g in groups for row in g["rows"]], development),
                  "", _table(["Regime", "Recon.", "Scored / declared", "Median over draws", "Draw range",
                             "Band width a", "Draw span / band width"], summaries)]
    if config.get("exploratory"):
        lines += ["", "## Exploratory contrasts", "", _contrast_table(report["exploratory"], development)]
    if config.get("ladder"):
        lines += ["", "## Ablation ladder (descriptive)", "",
                  "Effects, cluster-bootstrap intervals and same-arm bands only (plan v3 §4). "
                  "No hypothesis tests or Holm adjustment.", "", _ladder_table(report["ladder"])]
    lines += ["", "## Pending runs or scores", ""]
    names = sorted(set(report["missing"]) | report["pending"].keys())
    for name in names:
        found = report["pending"].get(name)
        if found:
            detail = [f"{', '.join(seeds) or 'none'}" for seeds in found.values()]
            if len(found) > 1:
                detail = [f"{folder} ({seeds})" for folder, seeds in zip(found, detail)]
            lines.append(f"- `{name}` · seeds found: {'; '.join(detail)}")
        else:
            lines.append(f"- `{name}`")
    if not names:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", type=Path, default=CONFIG)
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text())
    development = args.config.name == DEV_CONFIG.name
    output = RESULTS / "_arms_dev.md" if development else ROOT / "docs" / f"results_arms_{DATASET}.md"
    output.write_text(render(config, compute(config, SavedRuns()), development), encoding="utf-8")
    print(f"-> {output}")


if __name__ == "__main__":
    main()
