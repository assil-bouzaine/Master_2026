"""Build a post-freeze extension of dataset v5c, v5 or v4 (docs/analysis_plan_v3.md §9 items 13 and 17).

    python -m src.dataset.post_freeze build --base v5c --pull-date 2026-12-20 [--dry-run]
    python -m src.dataset.post_freeze build --base v5 --pull-date 2026-12-20 [--dry-run]
    python -m src.dataset.post_freeze build --base v4 --pull-date 2026-12-20 [--dry-run]

Why this module exists
----------------------
R7.1 (analysis plan v3 §9 item 13) scores the frozen v5 and v4 checkpoints on weeks observed
after dataset v5's freeze (2026-11-22), without refitting any model and without letting later
revisions of historical source records alter past inputs.

How it works
------------
1. **Candidate build:** runs ``src.dataset.build.build_dataset`` with the base version's exact
   ``VERSIONS`` entry (v5c: v5's entry with the corrections of ``src.dataset.corrected``) and version-name branches, replacing only the three raw-data snapshot keys
   (``piezo_snapshot``, ``hydro_snapshot``, ``safran_snapshot`` = ``DAY``), into
   ``data/processed/dataset_<base>_post_<DAY>/candidate/``. Static CQ15 outputs are skipped so
   the candidate never overwrites ``data/interim/irrigation_s2_parcels_<base>.parquet``.
2. **Post-freeze dataset** (``data/processed/dataset_<base>_post_<DAY>/``): copies every file
   of the frozen base folder unchanged, then extends each weekly table by keeping every frozen
   base row a frozen prediction depends on (up to the base's last week; for ``forcing_weekly`` and
   ``pumping_weekly``, read by calendar-year sums, up to their own last week, e.g. v4's 2026-10-11,
   never past ``SCORED_AFTER`` = 2026-11-22, item 13's window boundary) and appending candidate
   rows strictly after that cutoff up to ``new_last_week`` (the last week with complete forcing in
   every cell). Frozen rows past a cutoff (v5's 2-day 2026-11-29 river means, v4's 1-day river
   means of 2026-10-11/18) are replaced by the pull's and recorded in ``frozen_rows_replaced``.
   Static tables (wells, pumping points, gauges, CQ15 shares, folds, ``splits.json``) stay the
   frozen base's.
3. **Audit record:** ``meta.json`` gains a ``post_freeze`` record storing the pull date,
   snapshots, base last week, each weekly table's frozen last week (``frozen_last_weeks``, read
   by ``src.dataset.pumping.seasonal_drinking_water`` so appended weeks never shift frozen
   calendar-year denominators), new last week, rows appended per weekly table, the frozen rows
   replaced by the pull's (``frozen_rows_replaced``, with their difference), and the largest
   difference between candidate and frozen rows on the weeks they share (informational only:
   measures source revisions, never used in the data).
"""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import shutil
import sys

import numpy as np
import pandas as pd

from src.config import PROCESSED, RAW
from src.dataset import build as B
from src.dataset.corrected import CORRECTIONS

SUPPORTED_BASES = ("v4", "v5", "v5c")
CODE_VERSION_OF = {"v5c": "v5"}      # v5c is read and built by v5's code, with its corrections
SNAPSHOT_KEYS = ("piezo_snapshot", "hydro_snapshot", "safran_snapshot")

# (table_stem, primary_key_columns, optional (entity_set_key, column_name))
WEEKLY_TABLES: tuple[tuple[str, tuple[str, ...], tuple[str, str] | None], ...] = (
    ("heads_weekly", ("code_bss", "week"), ("wells", "code_bss")),
    ("forcing_weekly", ("cell_id", "week"), ("forcing_cells", "cell_id")),
    ("rivers_weekly", ("code_station", "week"), ("gauges", "code_station")),
    ("pumping_weekly", ("code_ouvrage", "usage", "week"), ("pumping_points", "code_ouvrage")),
    ("canal_basins_weekly", ("basin", "week"), ("canal_basins", "basin")),
    ("restrictions_weekly", ("zone", "week"), None),
    ("placeholder_weeks", ("code_bss", "week"), ("wells", "code_bss")),
)


def validate_pull_date(pull_date: str) -> str:
    """Validate an ISO YYYY-MM-DD pull-date string."""
    try:
        parsed = date.fromisoformat(pull_date)
    except ValueError as exc:
        raise ValueError(f"pull-date must be YYYY-MM-DD, got {pull_date!r}") from exc
    if parsed.isoformat() != pull_date:
        raise ValueError(f"pull-date must be canonical YYYY-MM-DD, got {pull_date!r}")
    return pull_date


def base_config(base: str) -> dict:
    """The build settings of a frozen base (v5c: v5's with the audit's three corrections)."""
    return dict(B.VERSIONS[CODE_VERSION_OF.get(base, base)]) | (CORRECTIONS if base == "v5c" else {})


def candidate_config(base: str, pull_date: str) -> dict:
    """Base version's VERSIONS entry with only the three snapshot keys set to ``pull_date``."""
    if base not in SUPPORTED_BASES:
        raise ValueError(f"base must be one of {SUPPORTED_BASES}, got {base!r}")
    validate_pull_date(pull_date)
    cfg = base_config(base)
    for key in SNAPSHOT_KEYS:
        cfg[key] = pull_date
    return cfg


def post_freeze_dir(base: str, pull_date: str, processed_root: Path = PROCESSED) -> Path:
    """Output folder for a post-freeze dataset: ``dataset_<base>_post_<DAY>``."""
    if base not in SUPPORTED_BASES:
        raise ValueError(f"base must be one of {SUPPORTED_BASES}, got {base!r}")
    validate_pull_date(pull_date)
    return processed_root / f"dataset_{base}_post_{pull_date}"


def snapshot_paths(pull_date: str, raw_root: Path = RAW) -> dict[str, Path]:
    """Expected raw snapshot folders for a pull date."""
    validate_pull_date(pull_date)
    return {
        "piezo_snapshot": raw_root / "hubeau" / "snapshots" / pull_date / "chroniques",
        "hydro_snapshot": raw_root / "hubeau_hydro" / "snapshots" / pull_date,
        "safran_snapshot": raw_root / "safran" / "snapshots" / pull_date,
    }


# Item 13's scored window starts after dataset v5's frozen last week, for both bases.
SCORED_AFTER = pd.Timestamp("2026-11-22")
# A frozen row stays only where a frozen prediction depends on it (T134 review, 2026-12-18). Every saved prediction
# ends at its dataset's last week, so the rows of later weeks are inputs of a frozen prediction only through a sum
# over a calendar year: src.dataset.pumping.seasonal_drinking_water sums each year's Apr-Oct deficit (forcing) and
# drinking-water volume (pumping) over every row present, so v4's forcing and pumping rows of 2026-10-11 (past its last
# week 2026-10-04) shape its frozen 2026 weeks and must stay. No other table enters such a sum (river_series reindexes
# to the panel's weeks and its climatology uses training weeks only), so its later rows come from the pull: v5's
# 2-day river mean of 2026-11-29 (the snapshot of 2026-11-25) would otherwise stand for the first scored week in v5's
# inputs while v4 got the full week, and v4's rivers of 2026-10-11 and 2026-10-18 hold 1-day means. The replay check
# guards the past either way: a frozen week that moved stops the scoring.
CALENDAR_YEAR_TABLES = ("forcing_weekly", "pumping_weekly")


def _table_frozen_last_week(stem: str, base_df: pd.DataFrame, base_last_week: pd.Timestamp) -> pd.Timestamp:
    """Frozen cutoff for one weekly table: the base's last week, or for a table read by calendar-year
    sums (``CALENDAR_YEAR_TABLES``) its own last week capped at ``SCORED_AFTER``.

    Every base row up to the cutoff stays; candidate rows after it are appended. A calendar-year table
    keeps rows past the base's last week (v4's 2026-10-11 forcing and pumping) because frozen weeks'
    inputs are computed from them; no cutoff reaches into the scored window; sparse tables
    (``placeholder_weeks``, ``restrictions_weekly``) never receive retroactive candidate rows inside
    the frozen period.
    """
    if stem not in CALENDAR_YEAR_TABLES or len(base_df) == 0:
        return base_last_week
    tbl_max = pd.Timestamp(pd.to_datetime(base_df["week"]).max())
    return max(base_last_week, min(tbl_max, SCORED_AFTER))


def complete_forcing_last_week(
    base_forcing: pd.DataFrame,
    cand_forcing: pd.DataFrame,
    base_last_week: pd.Timestamp,
) -> pd.Timestamp:
    """Last week with complete (non-null) forcing in every cell of the frozen base dataset."""
    base_cells = set(base_forcing["cell_id"].unique())
    if not base_cells:
        raise ValueError("base forcing_weekly has no cells")
    value_cols = [c for c in base_forcing.columns if c not in ("cell_id", "week")]

    bf = base_forcing[["cell_id", "week", *value_cols]].copy()
    cf = cand_forcing[["cell_id", "week", *value_cols]].copy()
    bf["week"] = pd.to_datetime(bf["week"])
    cf["week"] = pd.to_datetime(cf["week"])

    forcing_last_week = _table_frozen_last_week("forcing_weekly", bf, base_last_week)
    later = cf[(cf["week"] > forcing_last_week) & cf["cell_id"].isin(base_cells)]
    combined = pd.concat([bf[bf["week"] <= forcing_last_week], later], ignore_index=True)
    if value_cols:
        complete_rows = combined.dropna(subset=value_cols)
    else:
        complete_rows = combined
    counts = complete_rows.groupby("week")["cell_id"].nunique()
    full_weeks = counts[counts == len(base_cells)]
    if full_weeks.empty:
        return base_last_week
    return pd.Timestamp(full_weeks.index.max())


def shared_table_diff(
    base_df: pd.DataFrame,
    cand_df: pd.DataFrame,
    keys: tuple[str, ...],
    base_last_week: pd.Timestamp,
) -> dict:
    """Measure how much candidate rows differ from frozen rows on weeks <= ``base_last_week``.

    Informational only: quantifies retroactive source revisions without ever altering frozen rows.
    """
    key_list = list(keys)
    b = base_df[base_df["week"] <= base_last_week].copy()
    c = cand_df[cand_df["week"] <= base_last_week].copy()

    b_keys = b[key_list].drop_duplicates()
    c_keys = c[key_list].drop_duplicates()
    joined_keys = b_keys.merge(c_keys, on=key_list, how="outer", indicator=True)
    n_shared = int((joined_keys["_merge"] == "both").sum())
    only_base = int((joined_keys["_merge"] == "left_only").sum())
    only_cand = int((joined_keys["_merge"] == "right_only").sum())

    shared = b.merge(c, on=key_list, how="inner", suffixes=("_base", "_cand"))
    value_cols = [col for col in b.columns if col not in keys and col in c.columns]

    per_column: dict[str, float | int] = {}
    numeric_maxima: list[float] = []
    for col in value_cols:
        sb = shared[f"{col}_base"]
        sc = shared[f"{col}_cand"]
        if pd.api.types.is_bool_dtype(b[col]) or pd.api.types.is_bool_dtype(c[col]):
            per_column[col] = int((sb.astype(bool) != sc.astype(bool)).sum())
        elif pd.api.types.is_numeric_dtype(b[col]) and pd.api.types.is_numeric_dtype(c[col]):
            vb = sb.to_numpy(dtype=np.float64)
            vc = sc.to_numpy(dtype=np.float64)
            both_finite = np.isfinite(vb) & np.isfinite(vc)
            if both_finite.any():
                max_diff = float(np.max(np.abs(vc[both_finite] - vb[both_finite])))
            else:
                max_diff = 0.0
            per_column[col] = max_diff
            numeric_maxima.append(max_diff)
            nan_mismatch = int((np.isnan(vb) != np.isnan(vc)).sum())
            if nan_mismatch:
                per_column[f"{col}_nan_mismatch"] = nan_mismatch
        else:
            sb_str = sb.fillna("<NA>").astype(str)
            sc_str = sc.fillna("<NA>").astype(str)
            per_column[col] = int((sb_str != sc_str).sum())

    record: dict[str, object] = {
        "shared_rows": n_shared,
        "only_in_base": only_base,
        "only_in_candidate": only_cand,
        "max_abs": float(max(numeric_maxima)) if numeric_maxima else 0.0,
    }
    if per_column:
        record["per_column"] = per_column
    return record


def _load_base_entities(base_dir: Path, base_forcing: pd.DataFrame) -> dict[str, set]:
    """Static entity sets from the frozen base dataset so appended rows never add new entities."""
    entities: dict[str, set] = {
        "forcing_cells": set(base_forcing["cell_id"].unique()),
    }
    wells_path = base_dir / "wells.parquet"
    if wells_path.is_file():
        entities["wells"] = set(pd.read_parquet(wells_path, columns=["code_bss"])["code_bss"].unique())
    gauges_path = base_dir / "gauges.parquet"
    if gauges_path.is_file():
        entities["gauges"] = set(pd.read_parquet(gauges_path, columns=["code_station"])["code_station"].unique())
    pts_path = base_dir / "pumping_points.parquet"
    if pts_path.is_file():
        entities["pumping_points"] = set(
            pd.read_parquet(pts_path, columns=["code_ouvrage"])["code_ouvrage"].unique()
        )
    cb_path = base_dir / "canal_basins_weekly.parquet"
    if cb_path.is_file():
        entities["canal_basins"] = set(pd.read_parquet(cb_path, columns=["basin"])["basin"].unique())
    return entities


def _write_parquet_atomic(df: pd.DataFrame, path: Path) -> None:
    tmp = path.with_suffix(".parquet.part")
    df.to_parquet(tmp, index=False)
    tmp.replace(path)


def merge_post_freeze(
    base_dir: Path,
    candidate_dir: Path,
    out_dir: Path,
    *,
    base: str,
    pull_date: str,
) -> dict:
    """Create ``out_dir`` by copying frozen ``base_dir`` and appending candidate's later weeks.

    Every base row up to its table's frozen last week (``_table_frozen_last_week``) stays
    byte-for-byte unchanged in value; only candidate rows strictly after that week and up to
    ``new_last_week`` (and belonging to base entities) are appended. Frozen rows past their cutoff
    are replaced by the candidate's and recorded. Static files and ``splits.json`` stay the frozen
    base's.
    """
    if base not in SUPPORTED_BASES:
        raise ValueError(f"base must be one of {SUPPORTED_BASES}, got {base!r}")
    validate_pull_date(pull_date)
    if not base_dir.is_dir():
        raise FileNotFoundError(f"Frozen base dataset folder does not exist: {base_dir}")
    if not candidate_dir.is_dir():
        raise FileNotFoundError(f"Candidate dataset folder does not exist: {candidate_dir}")

    base_meta = json.loads((base_dir / "meta.json").read_text(encoding="utf-8"))
    base_last_week = pd.Timestamp(base_meta["last_week"])

    out_dir.mkdir(parents=True, exist_ok=True)
    # 1. Copy every static and weekly file from the frozen base folder unchanged.
    for src in sorted(base_dir.iterdir(), key=lambda p: p.name):
        if src.is_file():
            shutil.copy2(src, out_dir / src.name)

    base_forcing = pd.read_parquet(base_dir / "forcing_weekly.parquet")
    cand_forcing = pd.read_parquet(candidate_dir / "forcing_weekly.parquet")
    new_last_week = complete_forcing_last_week(base_forcing, cand_forcing, base_last_week)
    entities = _load_base_entities(base_dir, base_forcing)

    if base_last_week > SCORED_AFTER or (base in ("v5", "v5c") and base_last_week != SCORED_AFTER):
        raise ValueError(f"base {base} last week {base_last_week.date()} does not fit item 13's window, "
                         f"which starts after {SCORED_AFTER.date()}")

    frozen_last_weeks: dict[str, str] = {}
    rows_appended: dict[str, int] = {}
    shared_max_diff: dict[str, dict] = {}
    frozen_rows_replaced: dict[str, dict] = {}

    for stem, keys, entity_spec in WEEKLY_TABLES:
        base_file = base_dir / f"{stem}.parquet"
        cand_file = candidate_dir / f"{stem}.parquet"
        if not base_file.is_file():
            continue
        if not cand_file.is_file():
            raise FileNotFoundError(f"Candidate is missing weekly table {cand_file}")

        base_df = pd.read_parquet(base_file)
        cand_df = pd.read_parquet(cand_file)
        base_df["week"] = pd.to_datetime(base_df["week"])
        cand_df["week"] = pd.to_datetime(cand_df["week"])

        table_last_week = _table_frozen_last_week(stem, base_df, base_last_week)
        frozen_last_weeks[stem] = str(table_last_week.date())
        shared_max_diff[stem] = shared_table_diff(base_df, cand_df, keys, table_last_week)

        frozen = base_df[base_df["week"] <= table_last_week].copy()
        appended = cand_df[
            (cand_df["week"] > table_last_week) & (cand_df["week"] <= new_last_week)
        ].copy()
        if len(frozen) != len(base_df):
            # Frozen rows no frozen prediction depends on (see CALENDAR_YEAR_TABLES), replaced by the pull's: how
            # many, and how far the pull's values are from them (informational, like shared_max_diff).
            replaced = base_df[base_df["week"] > table_last_week]
            frozen_rows_replaced[stem] = {
                "rows": int(len(replaced)),
                "weeks": sorted(str(w.date()) for w in pd.DatetimeIndex(replaced["week"]).unique()),
                "diff": shared_table_diff(replaced, appended, keys, new_last_week),
            }
        if entity_spec is not None:
            ent_key, ent_col = entity_spec
            allowed = entities.get(ent_key)
            if allowed is not None and ent_col in appended.columns:
                appended = appended[appended[ent_col].isin(allowed)].copy()

        missing_cols = [c for c in frozen.columns if c not in appended.columns]
        if missing_cols:
            raise ValueError(f"{stem}: candidate is missing columns {missing_cols}")
        appended = appended[list(frozen.columns)].copy()

        if len(appended):
            for col in frozen.columns:
                if appended[col].dtype != frozen[col].dtype:
                    try:
                        appended[col] = appended[col].astype(frozen[col].dtype)
                    except (TypeError, ValueError):
                        pass
            merged = pd.concat([frozen, appended], ignore_index=True)
        else:
            merged = frozen

        key_list = list(keys)
        dups = merged.duplicated(key_list)
        if dups.any():
            raise ValueError(
                f"{stem}: {int(dups.sum())} duplicated key(s) on {keys} after merge"
            )

        rows_appended[stem] = int(len(appended))
        if len(appended) > 0 or len(frozen) != len(base_df):
            _write_parquet_atomic(merged, out_dir / f"{stem}.parquet")

    if new_last_week > base_last_week:
        n_appended_weeks = len(
            pd.date_range(base_last_week + pd.Timedelta(days=7), new_last_week, freq=B.WEEK)
        )
    else:
        n_appended_weeks = 0

    meta = json.loads(json.dumps(base_meta))
    meta["post_freeze"] = {
        "base": base,
        "pull_date": pull_date,
        "snapshots": {k: pull_date for k in SNAPSHOT_KEYS},
        "base_last_week": str(base_last_week.date()),
        "frozen_last_weeks": frozen_last_weeks,
        "new_last_week": str(new_last_week.date()),
        "appended_weeks": int(n_appended_weeks),
        "rows_appended": rows_appended,
        "shared_max_diff": shared_max_diff,
        "frozen_rows_replaced": frozen_rows_replaced,
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    return meta


def format_dry_run(base: str, pull_date: str, processed_root: Path = PROCESSED, raw_root: Path = RAW) -> str:
    """Human-readable preview of what ``build`` would read and write."""
    base_dir = processed_root / f"dataset_{base}"
    out_dir = post_freeze_dir(base, pull_date, processed_root)
    cand_dir = out_dir / "candidate"
    cand_cfg = candidate_config(base, pull_date)
    snaps = snapshot_paths(pull_date, raw_root)

    base_last = "missing"
    if (base_dir / "meta.json").is_file():
        base_last = json.loads((base_dir / "meta.json").read_text(encoding="utf-8")).get("last_week", "unknown")

    lines = [
        f"DRY RUN — post-freeze build (base={base}, pull_date={pull_date})",
        f"  frozen base folder:   {base_dir} (exists={base_dir.is_dir()}, last_week={base_last})",
        f"  candidate folder:     {cand_dir}",
        f"  post-freeze folder:   {out_dir}",
        "  raw snapshot inputs:",
    ]
    for key, path in snaps.items():
        lines.append(f"    {key}: {path} (exists={path.is_dir()})")
    lines.append("  candidate config snapshot overrides (all other base keys unchanged):")
    for key in SNAPSHOT_KEYS:
        lines.append(f"    {key}: {base_config(base).get(key)!r} -> {cand_cfg[key]!r}")
    weekly = [stem for stem, _, _ in WEEKLY_TABLES
              if (base_dir / f"{stem}.parquet").is_file() or not base_dir.is_dir()]
    lines.append(f"  weekly tables to extend: {', '.join(weekly)}")
    lines.append("  static files (wells, pumping_points, gauges, splits.json, CQ15): copied unchanged from base")
    return "\n".join(lines)


def build_post_freeze(
    base: str,
    pull_date: str,
    *,
    dry_run: bool = False,
    processed_root: Path = PROCESSED,
    raw_root: Path = RAW,
) -> dict | None:
    """Build candidate and merged post-freeze dataset for ``base`` at ``pull_date``."""
    cand_cfg = candidate_config(base, pull_date)
    if dry_run:
        print(format_dry_run(base, pull_date, processed_root=processed_root, raw_root=raw_root))
        return None

    base_dir = processed_root / f"dataset_{base}"
    if not base_dir.is_dir():
        raise FileNotFoundError(f"Frozen base dataset folder does not exist: {base_dir}")
    snaps = snapshot_paths(pull_date, raw_root)
    missing_snaps = [f"{k}={p}" for k, p in snaps.items() if not p.is_dir()]
    if missing_snaps:
        raise FileNotFoundError(
            "Missing raw snapshot folder(s) for post-freeze build: " + ", ".join(missing_snaps)
        )

    out_dir = post_freeze_dir(base, pull_date, processed_root)
    cand_dir = out_dir / "candidate"
    print(f"=== Post-freeze candidate build ({base} @ {pull_date}) -> {cand_dir}", flush=True)
    B.build_dataset(version=CODE_VERSION_OF.get(base, base), cfg=cand_cfg, out=cand_dir, run_cq15=False)

    print(f"\n=== Merging frozen {base_dir.name} + candidate -> {out_dir}", flush=True)
    meta = merge_post_freeze(base_dir, cand_dir, out_dir, base=base, pull_date=pull_date)
    pf = meta["post_freeze"]
    print(
        f"done: {base} extended from {pf['base_last_week']} to {pf['new_last_week']} "
        f"(+{pf['appended_weeks']} weeks); rows appended: {pf['rows_appended']}",
        flush=True,
    )
    return meta


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build a post-freeze extension of dataset v5c, v5 or v4 (plan v3 §9 items 13 and 17)."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p_build = sub.add_parser("build", help="Build candidate and merged post-freeze dataset.")
    p_build.add_argument("--base", choices=list(SUPPORTED_BASES), required=True,
                         help="Frozen base dataset version (v5c, v5 or v4).")
    p_build.add_argument("--pull-date", required=True, metavar="DAY",
                         help="Snapshot pull date (YYYY-MM-DD).")
    p_build.add_argument("--dry-run", action="store_true",
                         help="Print what would be built without writing any file.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "build":
        build_post_freeze(args.base, args.pull_date, dry_run=args.dry_run)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
