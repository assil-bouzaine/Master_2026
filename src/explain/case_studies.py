"""Pre-registered R5 case studies and what-if mitigations in one script (v5 plan R5.2; plan v3 §9 item 7).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.case_studies \\
        --allow-test-period [--run p5_M2_D_r1] [--out-dir docs/case_studies_v5]

Why this module exists (docs/v5_plan.md step 5.2; docs/analysis_plan_v3.md §9 item 7)
-------------------------------------------------------------------------------------
To keep reporting honest, the set of case studies explained in R5 was pre-registered before any
R4 result existed (``docs/analysis_plan_v3.md`` §9 item 7). Nothing may be added, dropped, or
re-chosen after results are seen, so this module computes the exact pre-registered list in one
reproducible pass from the saved main model run and its two pumping-reconstruction siblings:

1. **Flagship (a) — NYLS-1 summer 2024** (``10964X0119/NYLS-1``, ``2024-06-01:2024-09-30``):
   explained against average-year forcing and against summer 2023 (``2023-06-01:2023-09-30``).
2. **Flagship (b) — The 2023 drop**: every core well of ``Pliocene multilayer`` and
   ``Corbières karst`` for summer 2023 against average-year forcing, plus a short table of the
   group medians of each driver group's contribution.
3. **Flagship (c) — MILLAS C2-1 canal drop** (``10906X0039/C2-1``, summer 2023 against summer
   2022 ``2022-06-01:2022-09-30``).
4. **Rule-selected sample** (ordinary cases and failures): from ``metrics_per_well.csv``
   (``split == "test_drought"``, ``variant == "all"``, core wells), per aquifer group the core
   well whose drought NSE is closest to the group's median (ties broken by smaller well code)
   and the core well with the lowest drought NSE (one well when both coincide), each explained
   for summer 2023 against average-year forcing.
5. **Three what-if mitigations** using the pre-registered scenario files in ``configs/scenarios/``:
   (i) ``pliocene_dw_cut15_2024`` (summer 2024); (ii) ``tet_canal_2022_level_2023`` (2023 canal
   diversions at 2022 level, read at C2-1 and every connected well in summer 2023); (iii)
   ``millas_orchard_to_vine_20ha_2023`` (CQ16 crop substitution in summer 2023).

Guards and outputs
------------------
- Refuses to run without ``--allow-test-period`` (test windows open only after Gate R4 passes).
- Refuses if the primary run or either sibling (``_r1`` -> ``_r2``, ``_r3``) lacks a finished
  ``predictions.parquet``.
- Writes English and French Markdown reports for every case, validated CQ10 RDF Turtle for every
  flagship explanation (exiting with status 1 naming the case on any SHACL violation), output-space
  reference sensitivities (``reference="training_seasonal"``) in both languages for every
  ``average_forcing`` case (flagship (a)'s first report, every well of flagship (b), and every
  rule-selected sample well — never reference-window cases or mitigations), bilingual index pages
  (``README.md`` and ``README_fr.md``), and a provenance ``manifest.json`` recording the largest
  absolute driver-group contribution difference (m) between the two references for each sensitivity
  case.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any

import numpy as np
import pandas as pd
import pyoxigraph as ox

from src.config import DATASET, ROOT
from src.explain import chains as CH
from src.explain import contributions as C
from src.explain import cropscenario as CS
from src.explain import report as RP
from src.explain import result_graph as RG
from src.explain import whatif as W
from src.models import hybrid_gnn as H
from src.models.manifest import code_version as repo_code_version
from src.models.manifest import sha256_file

DEFAULT_RUN = "p5_M2_D_r1"
DEFAULT_OUT_DIR = ROOT / "docs" / "case_studies_v5"

NYLS_WELL = "10964X0119/NYLS-1"
C2_WELL = "10906X0039/C2-1"
DROP_2023_GROUPS = ("Pliocene multilayer", "Corbières karst")

DEFAULT_WINDOWS: dict[str, tuple[str, str]] = {
    "summer_2022": ("2022-06-01", "2022-09-30"),
    "summer_2023": ("2023-06-01", "2023-09-30"),
    "summer_2024": ("2024-06-01", "2024-09-30"),
}

SCENARIO_IDS: dict[str, str] = {
    "mitigation_1": "pliocene_dw_cut15_2024",
    "mitigation_2": "tet_canal_2022_level_2023",
    "mitigation_3": "millas_orchard_to_vine_20ha_2023",
}

VALID_LANGS = ("en", "fr")
_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")


class CQ10ValidationError(RuntimeError):
    """Raised when pySHACL reports a violation on a flagship CQ10 result graph."""

    def __init__(self, case_id: str, n_violations: int, results: Mapping[str, int]):
        self.case_id = case_id
        self.n_violations = int(n_violations)
        self.results = dict(results)
        super().__init__(
            f"CQ10 SHACL validation failed for flagship case {case_id!r} "
            f"({self.n_violations} violation(s)): {self.results}"
        )


def _well_slug(code_bss: str) -> str:
    return _SLUG_RE.sub("_", str(code_bss).strip()).strip("_") or "well"


def _fmt_win(win: tuple[str, str]) -> str:
    return f"{win[0]}:{win[1]}"


def _to_bool_series(series: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)
    return series.astype(str).str.strip().str.lower().isin({"true", "1", "yes"})


# ---------------------------------------------------------------------------
# Run & sibling checks, canal factor, and pre-registered sample selection
# ---------------------------------------------------------------------------

def sibling_run_names(run_name: str) -> tuple[str, str]:
    """Derive the ``_r2`` and ``_r3`` sibling run names from an ``_r1`` run name."""
    name = str(run_name)
    if name.endswith("_r1"):
        base = name[:-3]
        return f"{base}_r2", f"{base}_r3"
    idx = name.rfind("_r1")
    if idx != -1:
        return (
            f"{name[:idx]}_r2{name[idx + 3:]}",
            f"{name[:idx]}_r3{name[idx + 3:]}",
        )
    raise ValueError(
        f"Run name {run_name!r} does not contain '_r1'; cannot derive _r2 and _r3 sibling runs."
    )


def resolve_run_and_siblings(
    run: str | Path,
    *,
    dataset: str = DATASET,
) -> tuple[Path, Path, Path]:
    """Resolve primary run and ``_r2``/``_r3`` siblings and verify finished ``predictions.parquet``."""
    run_dir = C._run_dir(run, dataset=dataset)
    sib_r2_name, sib_r3_name = sibling_run_names(run_dir.name)
    sib_r2_dir = run_dir.parent / sib_r2_name
    sib_r3_dir = run_dir.parent / sib_r3_name

    missing_pred: list[str] = []
    for label, folder in (("primary", run_dir), ("sibling _r2", sib_r2_dir), ("sibling _r3", sib_r3_dir)):
        pred_path = folder / "predictions.parquet"
        if not pred_path.is_file() or pred_path.stat().st_size == 0:
            missing_pred.append(f"{label} ({folder.name}: missing {pred_path})")
    if missing_pred:
        raise FileNotFoundError(
            "Cannot run case studies without finished predictions.parquet for the run and both "
            "pumping-reconstruction siblings: " + "; ".join(missing_pred)
        )

    for label, folder in (("primary", run_dir), ("sibling _r2", sib_r2_dir), ("sibling _r3", sib_r3_dir)):
        cfg_path = folder / "config.json"
        if not cfg_path.is_file():
            raise FileNotFoundError(f"Missing config.json for {label} run: {cfg_path}")

    metrics_path = run_dir / "metrics_per_well.csv"
    if not metrics_path.is_file():
        raise FileNotFoundError(f"Missing metrics_per_well.csv for primary run: {metrics_path}")

    return run_dir, sib_r2_dir, sib_r3_dir


def canal_basin_factor(
    canal_basins_weekly: pd.DataFrame | str | Path,
    *,
    basin: str = "Tet",
    num_year: int = 2022,
    den_year: int = 2023,
) -> dict[str, Any]:
    """Compute ``total(num_year) / total(den_year)`` for one basin in ``canal_basins_weekly``."""
    df = (
        canal_basins_weekly.copy()
        if isinstance(canal_basins_weekly, pd.DataFrame)
        else pd.read_parquet(canal_basins_weekly)
    )
    required = {"week", "basin", "volume_m3"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"canal_basins_weekly is missing required column(s): {missing}")

    sub = df[df["basin"].astype(str) == str(basin)].copy()
    if sub.empty:
        raise ValueError(f"Basin {basin!r} not found in canal_basins_weekly")
    sub["week"] = pd.to_datetime(sub["week"])
    years = sub["week"].dt.year
    num_m3 = float(sub.loc[years == int(num_year), "volume_m3"].sum())
    den_m3 = float(sub.loc[years == int(den_year), "volume_m3"].sum())
    if not np.isfinite(num_m3) or num_m3 <= 0.0:
        raise ValueError(f"Non-positive {num_year} volume for basin {basin!r}: {num_m3}")
    if not np.isfinite(den_m3) or den_m3 <= 0.0:
        raise ValueError(f"Non-positive {den_year} volume for basin {basin!r}: {den_m3}")

    return {
        "basin": str(basin),
        "num_year": int(num_year),
        "den_year": int(den_year),
        "num_total_m3": num_m3,
        "den_total_m3": den_m3,
        "num_total_mm3": num_m3 / 1e6,
        "den_total_mm3": den_m3 / 1e6,
        "factor": num_m3 / den_m3,
    }


def select_sample_wells(
    metrics_df: pd.DataFrame,
    *,
    split: str = "test_drought",
    variant: str = "all",
) -> pd.DataFrame:
    """Apply the pre-registered sample selection rule (plan v3 §9 item 7).

    From ``metrics_per_well.csv`` rows with ``split == "test_drought"``, ``variant == "all"``,
    and ``core == True``: for each aquifer group, pick (1) the well whose drought NSE is closest
    to the group's median (ties broken by smaller ``code_bss``) and (2) the well with the lowest
    drought NSE (ties broken by smaller ``code_bss``). If both pick the same well (including any
    one-well group), the group contributes one well.
    """
    required = {"code_bss", "split", "variant", "NSE", "group", "core"}
    missing = sorted(required - set(metrics_df.columns))
    if missing:
        raise ValueError(f"metrics_per_well.csv is missing required column(s): {missing}")

    sub = metrics_df.copy()
    sub["_core"] = _to_bool_series(sub["core"])
    sub["NSE"] = pd.to_numeric(sub["NSE"], errors="coerce")
    sub = sub[
        (sub["split"].astype(str) == str(split))
        & (sub["variant"].astype(str) == str(variant))
        & sub["_core"]
        & sub["NSE"].notna()
        & np.isfinite(sub["NSE"].to_numpy(dtype=np.float64))
    ].copy()
    if sub.empty:
        raise ValueError(
            f"No core wells with finite NSE found for split={split!r}, variant={variant!r}"
        )

    sub["code_bss"] = sub["code_bss"].astype(str)
    sub["group"] = sub["group"].astype(str)
    if sub["code_bss"].duplicated().any():
        dups = sorted(sub.loc[sub["code_bss"].duplicated(), "code_bss"].unique())
        raise ValueError(
            f"Duplicated core well(s) in metrics_per_well for split={split!r}, variant={variant!r}: {dups}"
        )

    rows: list[dict[str, Any]] = []
    for grp_name, grp in sub.groupby("group", sort=True):
        nse_vals = grp["NSE"].to_numpy(dtype=np.float64)
        grp_med = float(np.median(nse_vals))
        n_core = int(len(grp))

        g_work = grp[["code_bss", "NSE"]].copy()
        g_work["abs_diff"] = (g_work["NSE"] - grp_med).abs()

        med_row = g_work.sort_values(
            by=["abs_diff", "code_bss"], ascending=[True, True], kind="mergesort"
        ).iloc[0]
        worst_row = g_work.sort_values(
            by=["NSE", "code_bss"], ascending=[True, True], kind="mergesort"
        ).iloc[0]

        med_code = str(med_row["code_bss"])
        worst_code = str(worst_row["code_bss"])

        if med_code == worst_code:
            rows.append(
                {
                    "group": str(grp_name),
                    "code_bss": med_code,
                    "drought_nse": float(med_row["NSE"]),
                    "group_median_nse": grp_med,
                    "n_group_core": n_core,
                    "roles": "median,worst",
                    "is_median": True,
                    "is_worst": True,
                }
            )
        else:
            rows.append(
                {
                    "group": str(grp_name),
                    "code_bss": med_code,
                    "drought_nse": float(med_row["NSE"]),
                    "group_median_nse": grp_med,
                    "n_group_core": n_core,
                    "roles": "median",
                    "is_median": True,
                    "is_worst": False,
                }
            )
            rows.append(
                {
                    "group": str(grp_name),
                    "code_bss": worst_code,
                    "drought_nse": float(worst_row["NSE"]),
                    "group_median_nse": grp_med,
                    "n_group_core": n_core,
                    "roles": "worst",
                    "is_median": False,
                    "is_worst": True,
                }
            )

    return pd.DataFrame(rows)


def compute_group_medians(
    decomp: Mapping[str, Any],
    group_wells: Mapping[str, list[str]],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute per-aquifer-group medians of driver-group and report-group contributions (m)."""
    groups_df = C.load_groups()
    dg_df: pd.DataFrame = decomp["by_driver_group"]
    rg_df: pd.DataFrame = decomp["by_report_group"]
    tot_df: pd.DataFrame = decomp["total"]

    present_dg = set(dg_df["driver_group"].unique()) if not dg_df.empty else set()
    ordered_dg = [
        g for g in dict.fromkeys(groups_df["driver_group"]) if g and g in present_dg
    ]
    ordered_dg.extend(sorted(present_dg - set(ordered_dg)))

    present_rg = set(rg_df["report_group"].unique()) if not rg_df.empty else set()
    ordered_rg = RP._ordered_report_groups(present_rg, groups_df=groups_df)

    driver_rows: list[dict[str, Any]] = []
    report_rows: list[dict[str, Any]] = []

    for grp_name, well_list in group_wells.items():
        wset = set(well_list)
        sub_tot = tot_df[tot_df["code_bss"].isin(wset)]
        tot_med = float(sub_tot["mean_m"].median()) if not sub_tot.empty else float("nan")

        d_row: dict[str, Any] = {"group": str(grp_name), "n_wells": len(well_list)}
        sub_dg = dg_df[dg_df["code_bss"].isin(wset)]
        for dg in ordered_dg:
            vals = sub_dg.loc[sub_dg["driver_group"] == dg, "mean_m"].to_numpy(dtype=np.float64)
            d_row[dg] = float(np.median(vals)) if len(vals) else float("nan")
        d_row["total_m"] = tot_med
        driver_rows.append(d_row)

        r_row: dict[str, Any] = {"group": str(grp_name), "n_wells": len(well_list)}
        sub_rg = rg_df[rg_df["code_bss"].isin(wset)]
        for rg in ordered_rg:
            vals = sub_rg.loc[sub_rg["report_group"] == rg, "mean_m"].to_numpy(dtype=np.float64)
            r_row[rg] = float(np.median(vals)) if len(vals) else float("nan")
        r_row["total_m"] = tot_med
        report_rows.append(r_row)

    return pd.DataFrame(driver_rows), pd.DataFrame(report_rows)


def max_driver_group_abs_diff(
    decomp_avg: Mapping[str, Any],
    decomp_sens: Mapping[str, Any],
    well: str,
) -> float:
    """Largest absolute difference (m) between two references' ontology driver-group contributions.

    Compares ``by_driver_group["mean_m"]`` for ``well`` across all ontology driver groups
    (e.g. ``lulcw:RechargeProxies``, ``lulcw:SummerDemand``, ``lulcw:RiverDischargeGroup``).
    This is the sole sensitivity gap statistic reported alongside ``average_forcing``
    (``docs/analysis_plan_v3.md`` §9 item 7; ``docs/notes/step15_explanations.md``).
    """
    dg_a: pd.DataFrame = decomp_avg["by_driver_group"]
    dg_b: pd.DataFrame = decomp_sens["by_driver_group"]
    sa = dg_a[dg_a["code_bss"] == well].set_index("driver_group")["mean_m"]
    sb = dg_b[dg_b["code_bss"] == well].set_index("driver_group")["mean_m"]
    if sa.empty or sb.empty:
        raise ValueError(f"Missing driver-group contributions for well {well!r}")
    if set(sa.index) != set(sb.index):
        raise ValueError(
            f"Driver-group mismatch for well {well!r}: {sorted(sa.index)} vs {sorted(sb.index)}"
        )
    groups = sorted(sa.index)
    vals_a = sa.reindex(groups).to_numpy(dtype=np.float64)
    vals_b = sb.reindex(groups).to_numpy(dtype=np.float64)
    max_abs = float(np.max(np.abs(vals_a - vals_b)))
    if not np.isfinite(max_abs):
        raise ValueError(f"Non-finite driver-group difference for well {well!r}")
    return max_abs


# ---------------------------------------------------------------------------
# Internal helpers: batched explanation rendering, CQ10, medians, index pages
# ---------------------------------------------------------------------------

def _recharge_rel_for_run(run_dir: Path, meta: Mapping[str, Any]) -> str:
    cfg_path = run_dir / "config.json"
    if cfg_path.is_file():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        if meta.get("model") == "hybrid_gnn_v2":
            return "recharge" if cfg.get("recharge_channels") == "local" else "all"
        return str(cfg.get("recharge_relation") or "recharge")
    return "recharge"


def _decompose_with_siblings(
    run_dir: Path,
    sib_r2_dir: Path,
    sib_r3_dir: Path,
    *,
    wells: list[str],
    target: tuple[str, str],
    reference: str | tuple[str, str],
    dataset: str,
    dataset_dir: Path | None,
    prep_by_run: Mapping[Path, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[int, dict[str, Any]]]:
    """Run ``contributions.decompose`` once per run (primary + _r2 + _r3) for all ``wells``."""
    prep_map = prep_by_run or {}
    primary = C.decompose(
        run_dir,
        target=target,
        reference=reference,
        wells=wells,
        dataset=dataset,
        dataset_dir=dataset_dir,
        prep=prep_map.get(run_dir),
    )
    primary_recon = int(primary["metadata"]["pumping_reconstruction"])
    sib_map: dict[int, dict[str, Any]] = {}
    for sib_dir in (sib_r2_dir, sib_r3_dir):
        sd = C.decompose(
            sib_dir,
            target=target,
            reference=reference,
            wells=wells,
            dataset=dataset,
            dataset_dir=dataset_dir,
            prep=prep_map.get(sib_dir),
        )
        recon_num = int(sd["metadata"]["pumping_reconstruction"])
        if recon_num == primary_recon or recon_num in sib_map:
            raise ValueError(
                f"Sibling run {sib_dir.name} has duplicate pumping reconstruction {recon_num} "
                f"(primary={primary_recon}, seen={sorted(sib_map)})"
            )
        sib_map[recon_num] = sd
    return primary, sib_map


def _explain_well_from_decomp(
    case_id: str,
    run_dir: Path,
    well: str,
    decomp: Mapping[str, Any],
    sib_map: Mapping[int, dict[str, Any]],
    *,
    en_out: Path,
    fr_out: Path,
    cq10_out: Path | None,
    dataset: str,
    dataset_dir: Path | None,
    store: ox.Store,
    run_period: tuple[str, str],
    run_code_ver: str,
    onto: Any = None,
    edges: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Assemble report data, write EN/FR Markdown via ``report.py``, and optionally write/validate CQ10."""
    meta = decomp["metadata"]
    eff_arm = meta.get("arm")
    eff_policy = meta.get("export_policy") or "main"
    primary_recon = int(meta.get("pumping_reconstruction", 1))

    w_info, unit_labels = RP._well_info(well, dataset=dataset, dataset_dir=dataset_dir, store=store)
    vol_year = RP._window_volume_year(decomp["target"])
    recharge_rel = _recharge_rel_for_run(run_dir, meta)

    chain_df: pd.DataFrame | None = None
    edge_weights: dict[str, float] = {}
    routed_win: dict[str, float] = {}
    if eff_arm in CH.VALID_ARMS:
        chain_df = CH.chains(
            well,
            policy=eff_policy,
            arm=eff_arm,
            year=vol_year,
            recharge=recharge_rel if eff_arm == "D" else "recharge",
            dataset=dataset,
            store=store,
            edges=edges,
        )
        edge_weights, routed_win = RP._routed_pumping_by_facility(
            well,
            decomp["target"],
            eff_arm,
            eff_policy,
            primary_recon,
            dataset=dataset,
            dataset_dir=dataset_dir,
        )

    head_summary = RP._simulated_and_observed(
        run_dir,
        well,
        decomp["target"],
        dataset=dataset,
        dataset_dir=dataset_dir,
    )
    report_data = RP.build_report_from_decomposition(
        dict(decomp),
        well,
        siblings=sib_map,
        chain_df=chain_df,
        well_info=w_info,
        unit_labels=unit_labels,
        head_summary=head_summary,
        policy=eff_policy,
        arm=eff_arm,
        volume_year=vol_year,
        edge_weights=edge_weights,
        routed_window_m3=routed_win,
    )

    text_en = RP.render_report(report_data, lang="en")
    text_fr = RP.render_report(report_data, lang="fr")
    en_out.parent.mkdir(parents=True, exist_ok=True)
    fr_out.parent.mkdir(parents=True, exist_ok=True)
    en_out.write_text(text_en, encoding="utf-8")
    fr_out.write_text(text_fr, encoding="utf-8")

    cq10_meta: dict[str, Any] | None = None
    if cq10_out is not None:
        well_u, policy_u, release_u = RG._resolve_store_iris(store, well, eff_policy, dataset)
        graph, _refs = RG.build_result_graph_from_report(
            report_data,
            well_iri=well_u,
            policy_iri=policy_u,
            release_iri=release_u,
            run_period=run_period,
            code_version=run_code_ver,
            chain_df=chain_df,
        )
        conforms, _, sh_res = RG.validate_result_graph(graph, store=store, onto=onto)
        n_viol = RG._violations_count(sh_res)
        if not conforms or n_viol > 0:
            raise CQ10ValidationError(case_id, n_viol, sh_res)
        cq10_out.parent.mkdir(parents=True, exist_ok=True)
        cq10_out.write_text(RG.serialize_turtle(graph), encoding="utf-8")
        cq10_meta = {
            "triples": len(graph),
            "conforms": True,
            "violations": 0,
        }

    return {
        "text_en": text_en,
        "text_fr": text_fr,
        "report_data": report_data,
        "cq10": cq10_meta,
    }


def _medians_table_lines(
    df: pd.DataFrame,
    *,
    lang: str,
    is_driver: bool,
) -> list[str]:
    en = lang == "en"
    val_cols = [c for c in df.columns if c not in ("group", "n_wells", "total_m")]
    if en:
        headers = ["Aquifer group", "Wells", *[f"`{c}` (m)" for c in val_cols], "Total (m)"]
    else:
        headers = ["Groupe aquifère", "Piézomètres", *[f"`{c}` (m)" for c in val_cols], "Total (m)"]
    align = ["---", "---:", *(["---:"] * len(val_cols)), "---:"]
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(align) + "|",
    ]
    for row in df.to_dict(orient="records"):
        grp_lbl = RP._translate_aquifer_group(row["group"], lang)
        cells = [grp_lbl, str(int(row["n_wells"]))]
        for c in val_cols:
            cells.append(RP._fmt_num(row[c], 3, lang, signed=True))
        cells.append(RP._fmt_num(row["total_m"], 3, lang, signed=True))
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def _write_group_medians_markdown(
    out_path: Path,
    *,
    lang: str,
    run_name: str,
    target: tuple[str, str],
    driver_medians: pd.DataFrame,
    report_medians: pd.DataFrame,
    well_rows: list[dict[str, Any]],
) -> Path:
    en = lang == "en"
    t0, t1 = target
    lines: list[str] = [
        (
            "# Flagship (b) — 2023 drop: group medians of driver-group contributions"
            if en
            else "# Cas phare (b) — Baisse de 2023 : médianes par groupe des contributions"
        ),
        "",
        (
            f"- **Run:** `{run_name}`"
            if en
            else f"- **Exécution :** `{run_name}`"
        ),
        (
            f"- **Window:** `{t0}` to `{t1}` (reference: average-year forcing)"
            if en
            else f"- **Période :** `{t0}` au `{t1}` (référence : forçage d'année moyenne)"
        ),
        "",
        "## Driver-group medians (m)" if en else "## Médianes par groupe de forçages ontologique (m)",
        "",
        *_medians_table_lines(driver_medians, lang=lang, is_driver=True),
        "",
        "## Report-group medians (m)" if en else "## Médianes par groupe de rapport (m)",
        "",
        *_medians_table_lines(report_medians, lang=lang, is_driver=False),
        "",
        "## Per-well reports" if en else "## Rapports par piézomètre",
        "",
    ]
    for item in well_rows:
        rel_from_flagships = Path(item[f"file_{lang}"]).name
        grp_lbl = RP._translate_aquifer_group(item["group"], lang)
        lines.append(f"- `{item['well']}` ({grp_lbl}): [{rel_from_flagships}]({rel_from_flagships})")
    lines.extend(["", f"> {RP.CAVEAT_LINE[lang]}"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def _write_mitigation_markdown(
    out_path: Path,
    *,
    title: str,
    report_text: str,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    content = f"# {title}\n\n```text\n{report_text.rstrip()}\n```\n"
    out_path.write_text(content, encoding="utf-8")
    return out_path


def _render_index(
    *,
    lang: str,
    run_name: str,
    siblings: tuple[str, str],
    dataset: str,
    flagship_cases: list[dict[str, Any]],
    driver_medians: pd.DataFrame,
    sample_cases: list[dict[str, Any]],
    mitigation_cases: list[dict[str, Any]],
    sensitivity_cases: list[dict[str, Any]],
) -> str:
    en = lang == "en"
    sib_str = ", ".join(f"`{s}`" for s in siblings)
    lines: list[str] = [
        (
            f"# R5 Case studies — `{run_name}` (`{dataset}`)"
            if en
            else f"# Études de cas R5 — `{run_name}` (`{dataset}`)"
        ),
        "",
        (
            f"Pre-registered list (`docs/analysis_plan_v3.md` §9 item 7). "
            f"Primary run: `{run_name}`; pumping-reconstruction siblings: {sib_str}. "
            "Exploratory v5 results (design informed by v4's test scores, §0 point 2)."
            if en
            else f"Liste pré-enregistrée (`docs/analysis_plan_v3.md` §9 point 7). "
            f"Exécution principale : `{run_name}` ; reconstructions sœurs : {sib_str}. "
            "Résultats v5 exploratoires (conception informée par les scores test v4, §0 point 2)."
        ),
        "",
        "## 1. Flagships" if en else "## 1. Cas phares",
        "",
    ]

    if en:
        lines.append("| Case | Well(s) | Window | Reference | Report | CQ10 RDF |")
        lines.append("|---|---|---|---|---|---|")
    else:
        lines.append("| Cas | Piézomètre(s) | Période | Référence | Rapport | RDF CQ10 |")
        lines.append("|---|---|---|---|---|---|")

    for c in flagship_cases:
        f_rel = c[f"file_{lang}"]
        cq_rel = c.get("cq10_ttl")
        cq_cell = f"[{Path(cq_rel).name}]({cq_rel})" if cq_rel else "—"
        w_lbl = c.get(f"wells_label_{lang}", c["wells_label"])
        lines.append(
            f"| `{c['case_id']}` | {w_lbl} | `{c['window']}` | "
            f"`{c['reference']}` | [{Path(f_rel).name}]({f_rel}) | {cq_cell} |"
        )

    lines.extend(
        [
            "",
            (
                "### Flagship (b) — 2023 drop group medians (driver groups, m)"
                if en
                else "### Cas phare (b) — Médianes par groupe pour la baisse de 2023 (groupes de forçages, m)"
            ),
            "",
            *_medians_table_lines(driver_medians, lang=lang, is_driver=True),
            "",
            "## 2. Rule-selected sample" if en else "## 2. Échantillon sélectionné par règle",
            "",
        ]
    )

    if en:
        lines.append("| Aquifer group | Role | Well | Drought NSE | Window | Reference | Report |")
        lines.append("|---|---|---|---:|---|---|---|")
    else:
        lines.append("| Groupe aquifère | Rôle | Piézomètre | NSE sécheresse | Période | Référence | Rapport |")
        lines.append("|---|---|---|---:|---|---|---|")

    for c in sample_cases:
        f_rel = c[f"file_{lang}"]
        grp_lbl = RP._translate_aquifer_group(c["group"], lang)
        nse_s = RP._fmt_num(c["drought_nse"], 3, lang)
        lines.append(
            f"| {grp_lbl} | `{c['roles']}` | `{c['well']}` | {nse_s} | "
            f"`{c['window']}` | `{c['reference']}` | [{Path(f_rel).name}]({f_rel}) |"
        )

    lines.extend(
        [
            "",
            "## 3. What-if mitigations" if en else "## 3. Scénarios de mesure (what-if)",
            "",
        ]
    )

    if en:
        lines.append("| Case | Scenario | Well(s) | Window | Reference | Report |")
        lines.append("|---|---|---|---|---|---|")
    else:
        lines.append("| Cas | Scénario | Piézomètre(s) | Période | Référence | Rapport |")
        lines.append("|---|---|---|---|---|---|")

    for c in mitigation_cases:
        f_rel = c[f"file_{lang}"]
        w_lbl = c.get(f"wells_label_{lang}", c["wells_label"])
        ref_lbl = c.get(f"reference_{lang}", c["reference"])
        lines.append(
            f"| `{c['case_id']}` | `{c['scenario_id']}` | {w_lbl} | "
            f"`{c['window']}` | {ref_lbl} | [{Path(f_rel).name}]({f_rel}) |"
        )

    lines.extend(
        [
            "",
            (
                "## 4. Sensitivity: output-space reference"
                if en
                else "## 4. Sensibilité : référence dans l'espace des sorties"
            ),
            "",
            (
                "Same wells and windows as the `average_forcing` cases above, recomputed against "
                "the run's own training-period seasonal output mean (`reference=\"training_seasonal\"`; "
                "`docs/analysis_plan_v3.md` §9 item 7; `docs/notes/step15_explanations.md`). "
                "Reference-window cases and what-if mitigations have no sensitivity."
                if en
                else "Mêmes piézomètres et périodes que les cas `average_forcing` ci-dessus, "
                "recalculés par rapport à la moyenne saisonnière de sortie de la période "
                "d'apprentissage (`reference=\"training_seasonal\"` ; `docs/analysis_plan_v3.md` "
                "§9 point 7 ; `docs/notes/step15_explanations.md`). Les cas à fenêtre de "
                "référence et les scénarios de mesure n'ont pas de sensibilité."
            ),
            "",
        ]
    )

    if en:
        lines.append(
            "| Base case | Well | Window | Reference | Max abs. driver-group diff (m) | Report |"
        )
        lines.append("|---|---|---|---|---:|---|")
    else:
        lines.append(
            "| Cas de base | Piézomètre | Période | Référence | Écart abs. max. groupe (m) | Rapport |"
        )
        lines.append("|---|---|---|---|---:|---|")

    for c in sensitivity_cases:
        f_rel = c[f"file_{lang}"]
        w_lbl = c.get(f"wells_label_{lang}", c["wells_label"])
        diff_s = RP._fmt_num(c["max_abs_driver_group_diff_m"], 3, lang)
        lines.append(
            f"| `{c['base_case_id']}` | {w_lbl} | `{c['window']}` | "
            f"`{c['reference']}` | {diff_s} | [{Path(f_rel).name}]({f_rel}) |"
        )

    lines.extend(["", f"> {RP.CAVEAT_LINE[lang]}"])
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

def run_case_studies(
    run: str | Path = DEFAULT_RUN,
    *,
    out_dir: str | Path = DEFAULT_OUT_DIR,
    allow_test_period: bool = False,
    dataset: str = DATASET,
    # Test-only overrides (never exposed on the CLI):
    windows: Mapping[str, tuple[str, str]] | None = None,
    dataset_dir: str | Path | None = None,
    store: ox.Store | None = None,
    onto: Any = None,
    tables: Mapping[str, pd.DataFrame] | None = None,
    classes: pd.DataFrame | None = None,
    baseline_prep: dict[str, Any] | None = None,
    prep_by_run: Mapping[Path, dict[str, Any]] | None = None,
    scenario_paths: Mapping[str, str | Path] | None = None,
    edges: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Compute all pre-registered R5 case studies and write reports, CQ10 RDF, indexes, and manifest."""
    if not allow_test_period:
        raise ValueError(
            "Refusing to run R5 case studies without allow_test_period=True / --allow-test-period: "
            "the pre-registered windows lie in the 2022-2024 test period and may only be opened "
            "after Gate R4 passes (docs/analysis_plan_v3.md §9 item 7)."
        )

    run_dir, sib_r2_dir, sib_r3_dir = resolve_run_and_siblings(run, dataset=dataset)
    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    win_map = dict(DEFAULT_WINDOWS)
    if windows is not None:
        for key in ("summer_2022", "summer_2023", "summer_2024"):
            if key in windows:
                s, e = C._parse_window(windows[key])
                win_map[key] = (str(s.date()), str(e.date()))

    summer_2022 = win_map["summer_2022"]
    summer_2023 = win_map["summer_2023"]
    summer_2024 = win_map["summer_2024"]

    ds_dir = C._dataset_dir(dataset, dataset_dir)
    ds_dir_arg = Path(dataset_dir) if dataset_dir is not None else None
    kg = CH.cached_store(dataset) if store is None else store

    primary_cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    sib_r2_cfg = json.loads((sib_r2_dir / "config.json").read_text(encoding="utf-8"))
    sib_r3_cfg = json.loads((sib_r3_dir / "config.json").read_text(encoding="utf-8"))

    fingerprints = {
        run_dir.name: primary_cfg.get("fingerprint"),
        sib_r2_dir.name: sib_r2_cfg.get("fingerprint"),
        sib_r3_dir.name: sib_r3_cfg.get("fingerprint"),
    }

    run_period = RG._run_covered_period(run_dir)
    run_code_ver = RG._run_code_version(run_dir)

    # 1. Sample selection from metrics_per_well.csv (split == test_drought, variant == all, core).
    metrics_df = pd.read_csv(run_dir / "metrics_per_well.csv")
    sample_df = select_sample_wells(metrics_df, split="test_drought", variant="all")

    # 2. Core wells of Pliocene multilayer and Corbières karst from wells.parquet.
    wells_tbl = (
        tables["wells"].copy()
        if tables is not None and "wells" in tables
        else pd.read_parquet(ds_dir / "wells.parquet")
    )
    wells_tbl["_core"] = _to_bool_series(wells_tbl["core"])
    wells_tbl["code_bss"] = wells_tbl["code_bss"].astype(str)
    wells_tbl["group"] = wells_tbl["group"].astype(str)

    # Filter to wells present in the run's predictions.parquet.
    run_pred_wells = set(
        pd.read_parquet(run_dir / "predictions.parquet", columns=["code_bss"])["code_bss"].astype(str).unique()
    )
    for req_well in (NYLS_WELL, C2_WELL):
        if req_well not in run_pred_wells:
            raise ValueError(f"Pre-registered flagship well {req_well!r} absent from {run_dir.name}")

    drop_group_wells: dict[str, list[str]] = {}
    for grp_name in DROP_2023_GROUPS:
        wlist = sorted(
            wells_tbl.loc[
                wells_tbl["_core"]
                & (wells_tbl["group"] == grp_name)
                & wells_tbl["code_bss"].isin(run_pred_wells),
                "code_bss",
            ].unique()
        )
        if not wlist:
            raise ValueError(f"No core wells found for flagship (b) group {grp_name!r} in {run_dir.name}")
        drop_group_wells[grp_name] = wlist

    drop_wells_ordered: list[tuple[str, str]] = [
        (grp_name, w) for grp_name in DROP_2023_GROUPS for w in drop_group_wells[grp_name]
    ]
    all_summer23_wells = sorted(
        {w for _, w in drop_wells_ordered} | set(sample_df["code_bss"].astype(str))
    )

    # 3. Batched decompositions (primary + _r2 + _r3) per distinct (target, reference).
    decomp_a1, sib_a1 = _decompose_with_siblings(
        run_dir,
        sib_r2_dir,
        sib_r3_dir,
        wells=[NYLS_WELL],
        target=summer_2024,
        reference="average_forcing",
        dataset=dataset,
        dataset_dir=ds_dir_arg,
        prep_by_run=prep_by_run,
    )
    decomp_a2, sib_a2 = _decompose_with_siblings(
        run_dir,
        sib_r2_dir,
        sib_r3_dir,
        wells=[NYLS_WELL],
        target=summer_2024,
        reference=summer_2023,
        dataset=dataset,
        dataset_dir=ds_dir_arg,
        prep_by_run=prep_by_run,
    )
    decomp_s23, sib_s23 = _decompose_with_siblings(
        run_dir,
        sib_r2_dir,
        sib_r3_dir,
        wells=all_summer23_wells,
        target=summer_2023,
        reference="average_forcing",
        dataset=dataset,
        dataset_dir=ds_dir_arg,
        prep_by_run=prep_by_run,
    )
    decomp_c, sib_c = _decompose_with_siblings(
        run_dir,
        sib_r2_dir,
        sib_r3_dir,
        wells=[C2_WELL],
        target=summer_2023,
        reference=summer_2022,
        dataset=dataset,
        dataset_dir=ds_dir_arg,
        prep_by_run=prep_by_run,
    )
    # Output-space sensitivity (reference="training_seasonal") for the average_forcing windows.
    decomp_a1_sens, sib_a1_sens = _decompose_with_siblings(
        run_dir,
        sib_r2_dir,
        sib_r3_dir,
        wells=[NYLS_WELL],
        target=summer_2024,
        reference="training_seasonal",
        dataset=dataset,
        dataset_dir=ds_dir_arg,
        prep_by_run=prep_by_run,
    )
    decomp_s23_sens, sib_s23_sens = _decompose_with_siblings(
        run_dir,
        sib_r2_dir,
        sib_r3_dir,
        wells=all_summer23_wells,
        target=summer_2023,
        reference="training_seasonal",
        dataset=dataset,
        dataset_dir=ds_dir_arg,
        prep_by_run=prep_by_run,
    )

    flagship_cases: list[dict[str, Any]] = []
    sensitivity_cases: list[dict[str, Any]] = []
    # Cache rendered EN/FR texts for summer 2023 wells shared by flagship (b) and sample.
    rendered_s23_cache: dict[str, tuple[str, str]] = {}
    rendered_s23_sens_cache: dict[str, tuple[str, str]] = {}
    diff_s23_cache: dict[str, float] = {}

    # 4a. Flagship (a): NYLS-1 summer 2024 vs average year and vs summer 2023.
    for cid, ref_label, dec, sibs in (
        ("flagship_a_nyls1_2024_vs_avg", "average_forcing", decomp_a1, sib_a1),
        ("flagship_a_nyls1_2024_vs_2023", _fmt_win(summer_2023), decomp_a2, sib_a2),
    ):
        rel_en = f"flagships/{cid}_en.md"
        rel_fr = f"flagships/{cid}_fr.md"
        rel_ttl = f"cq10/{cid}.ttl"
        res = _explain_well_from_decomp(
            cid,
            run_dir,
            NYLS_WELL,
            dec,
            sibs,
            en_out=out_root / rel_en,
            fr_out=out_root / rel_fr,
            cq10_out=out_root / rel_ttl,
            dataset=dataset,
            dataset_dir=ds_dir_arg,
            store=kg,
            run_period=run_period,
            run_code_ver=run_code_ver,
            onto=onto,
            edges=edges,
        )
        flagship_cases.append(
            {
                "case_id": cid,
                "section": "flagship_a",
                "wells": [NYLS_WELL],
                "wells_label": f"`{NYLS_WELL}`",
                "window": _fmt_win(summer_2024),
                "reference": ref_label,
                "file_en": rel_en,
                "file_fr": rel_fr,
                "cq10_ttl": rel_ttl,
                "cq10": res["cq10"],
            }
        )
        if ref_label == "average_forcing":
            sens_cid = f"{cid}_sensitivity"
            sens_rel_en = f"flagships/{sens_cid}_en.md"
            sens_rel_fr = f"flagships/{sens_cid}_fr.md"
            _explain_well_from_decomp(
                sens_cid,
                run_dir,
                NYLS_WELL,
                decomp_a1_sens,
                sib_a1_sens,
                en_out=out_root / sens_rel_en,
                fr_out=out_root / sens_rel_fr,
                cq10_out=None,
                dataset=dataset,
                dataset_dir=ds_dir_arg,
                store=kg,
                run_period=run_period,
                run_code_ver=run_code_ver,
                onto=onto,
                edges=edges,
            )
            sensitivity_cases.append(
                {
                    "case_id": sens_cid,
                    "base_case_id": cid,
                    "section": "flagship_a",
                    "well": NYLS_WELL,
                    "wells": [NYLS_WELL],
                    "wells_label": f"`{NYLS_WELL}`",
                    "window": _fmt_win(summer_2024),
                    "reference": "training_seasonal",
                    "file_en": sens_rel_en,
                    "file_fr": sens_rel_fr,
                    "max_abs_driver_group_diff_m": max_driver_group_abs_diff(
                        decomp_a1, decomp_a1_sens, NYLS_WELL
                    ),
                }
            )

    # 4b. Flagship (b): 2023 drop (Pliocene multilayer & Corbières karst core wells + group medians).
    driver_medians, report_medians = compute_group_medians(decomp_s23, drop_group_wells)
    drop_well_entries: list[dict[str, Any]] = []
    for grp_name, well in drop_wells_ordered:
        slug = _well_slug(well)
        cid = f"flagship_b_{slug}_2023_vs_avg"
        rel_en = f"flagships/{cid}_en.md"
        rel_fr = f"flagships/{cid}_fr.md"
        rel_ttl = f"cq10/{cid}.ttl"
        res = _explain_well_from_decomp(
            cid,
            run_dir,
            well,
            decomp_s23,
            sib_s23,
            en_out=out_root / rel_en,
            fr_out=out_root / rel_fr,
            cq10_out=out_root / rel_ttl,
            dataset=dataset,
            dataset_dir=ds_dir_arg,
            store=kg,
            run_period=run_period,
            run_code_ver=run_code_ver,
            onto=onto,
            edges=edges,
        )
        rendered_s23_cache[well] = (res["text_en"], res["text_fr"])
        entry = {
            "case_id": cid,
            "section": "flagship_b",
            "group": grp_name,
            "well": well,
            "wells": [well],
            "wells_label": f"`{well}` ({grp_name})",
            "window": _fmt_win(summer_2023),
            "reference": "average_forcing",
            "file_en": rel_en,
            "file_fr": rel_fr,
            "cq10_ttl": rel_ttl,
            "cq10": res["cq10"],
        }
        drop_well_entries.append(entry)

        sens_cid = f"{cid}_sensitivity"
        sens_rel_en = f"flagships/{sens_cid}_en.md"
        sens_rel_fr = f"flagships/{sens_cid}_fr.md"
        res_sens = _explain_well_from_decomp(
            sens_cid,
            run_dir,
            well,
            decomp_s23_sens,
            sib_s23_sens,
            en_out=out_root / sens_rel_en,
            fr_out=out_root / sens_rel_fr,
            cq10_out=None,
            dataset=dataset,
            dataset_dir=ds_dir_arg,
            store=kg,
            run_period=run_period,
            run_code_ver=run_code_ver,
            onto=onto,
            edges=edges,
        )
        rendered_s23_sens_cache[well] = (res_sens["text_en"], res_sens["text_fr"])
        diff_m = max_driver_group_abs_diff(decomp_s23, decomp_s23_sens, well)
        diff_s23_cache[well] = diff_m
        sensitivity_cases.append(
            {
                "case_id": sens_cid,
                "base_case_id": cid,
                "section": "flagship_b",
                "group": grp_name,
                "well": well,
                "wells": [well],
                "wells_label": f"`{well}` ({grp_name})",
                "wells_label_fr": f"`{well}` ({RP._translate_aquifer_group(grp_name, 'fr')})",
                "window": _fmt_win(summer_2023),
                "reference": "training_seasonal",
                "file_en": sens_rel_en,
                "file_fr": sens_rel_fr,
                "max_abs_driver_group_diff_m": diff_m,
            }
        )

    med_rel_en = "flagships/flagship_b_2023_drop_medians_en.md"
    med_rel_fr = "flagships/flagship_b_2023_drop_medians_fr.md"
    _write_group_medians_markdown(
        out_root / med_rel_en,
        lang="en",
        run_name=run_dir.name,
        target=summer_2023,
        driver_medians=driver_medians,
        report_medians=report_medians,
        well_rows=drop_well_entries,
    )
    _write_group_medians_markdown(
        out_root / med_rel_fr,
        lang="fr",
        run_name=run_dir.name,
        target=summer_2023,
        driver_medians=driver_medians,
        report_medians=report_medians,
        well_rows=drop_well_entries,
    )
    drop_grp_desc_en = ", ".join(f"{g}: {len(drop_group_wells[g])}" for g in DROP_2023_GROUPS)
    drop_grp_desc_fr = ", ".join(
        f"{RP._translate_aquifer_group(g, 'fr')}: {len(drop_group_wells[g])}" for g in DROP_2023_GROUPS
    )
    flagship_cases.append(
        {
            "case_id": "flagship_b_2023_drop_medians",
            "section": "flagship_b_summary",
            "wells": [w for _, w in drop_wells_ordered],
            "wells_label": f"{len(drop_wells_ordered)} core wells ({drop_grp_desc_en})",
            "wells_label_fr": f"{len(drop_wells_ordered)} piézomètres principaux ({drop_grp_desc_fr})",
            "window": _fmt_win(summer_2023),
            "reference": "average_forcing",
            "file_en": med_rel_en,
            "file_fr": med_rel_fr,
            "cq10_ttl": None,
            "cq10": None,
        }
    )
    flagship_cases.extend(drop_well_entries)

    # 4c. Flagship (c): MILLAS C2-1 summer 2023 vs summer 2022.
    cid_c = "flagship_c_c2_1_2023_vs_2022"
    rel_c_en = f"flagships/{cid_c}_en.md"
    rel_c_fr = f"flagships/{cid_c}_fr.md"
    rel_c_ttl = f"cq10/{cid_c}.ttl"
    res_c = _explain_well_from_decomp(
        cid_c,
        run_dir,
        C2_WELL,
        decomp_c,
        sib_c,
        en_out=out_root / rel_c_en,
        fr_out=out_root / rel_c_fr,
        cq10_out=out_root / rel_c_ttl,
        dataset=dataset,
        dataset_dir=ds_dir,
        store=kg,
        run_period=run_period,
        run_code_ver=run_code_ver,
        onto=onto,
        edges=edges,
    )
    flagship_cases.append(
        {
            "case_id": cid_c,
            "section": "flagship_c",
            "wells": [C2_WELL],
            "wells_label": f"`{C2_WELL}`",
            "window": _fmt_win(summer_2023),
            "reference": _fmt_win(summer_2022),
            "file_en": rel_c_en,
            "file_fr": rel_c_fr,
            "cq10_ttl": rel_c_ttl,
            "cq10": res_c["cq10"],
        }
    )

    # 5. Rule-selected sample (summer 2023 vs average_forcing, EN + FR).
    sample_cases: list[dict[str, Any]] = []
    for srow in sample_df.itertuples(index=False):
        well = str(srow.code_bss)
        slug = _well_slug(well)
        cid = f"sample_{slug}_2023_vs_avg"
        rel_en = f"sample/{cid}_en.md"
        rel_fr = f"sample/{cid}_fr.md"
        if well in rendered_s23_cache:
            txt_en, txt_fr = rendered_s23_cache[well]
            (out_root / rel_en).parent.mkdir(parents=True, exist_ok=True)
            (out_root / rel_en).write_text(txt_en, encoding="utf-8")
            (out_root / rel_fr).write_text(txt_fr, encoding="utf-8")
        else:
            res_s = _explain_well_from_decomp(
                cid,
                run_dir,
                well,
                decomp_s23,
                sib_s23,
                en_out=out_root / rel_en,
                fr_out=out_root / rel_fr,
                cq10_out=None,
                dataset=dataset,
                dataset_dir=ds_dir,
                store=kg,
                run_period=run_period,
                run_code_ver=run_code_ver,
                onto=onto,
                edges=edges,
            )
            rendered_s23_cache[well] = (res_s["text_en"], res_s["text_fr"])

        sample_cases.append(
            {
                "case_id": cid,
                "section": "sample",
                "group": str(srow.group),
                "roles": str(srow.roles),
                "well": well,
                "wells": [well],
                "drought_nse": float(srow.drought_nse),
                "group_median_nse": float(srow.group_median_nse),
                "n_group_core": int(srow.n_group_core),
                "window": _fmt_win(summer_2023),
                "reference": "average_forcing",
                "file_en": rel_en,
                "file_fr": rel_fr,
            }
        )

        sens_cid = f"{cid}_sensitivity"
        sens_rel_en = f"sample/{sens_cid}_en.md"
        sens_rel_fr = f"sample/{sens_cid}_fr.md"
        if well in rendered_s23_sens_cache:
            s_en, s_fr = rendered_s23_sens_cache[well]
            (out_root / sens_rel_en).parent.mkdir(parents=True, exist_ok=True)
            (out_root / sens_rel_en).write_text(s_en, encoding="utf-8")
            (out_root / sens_rel_fr).write_text(s_fr, encoding="utf-8")
        else:
            res_ss = _explain_well_from_decomp(
                sens_cid,
                run_dir,
                well,
                decomp_s23_sens,
                sib_s23_sens,
                en_out=out_root / sens_rel_en,
                fr_out=out_root / sens_rel_fr,
                cq10_out=None,
                dataset=dataset,
                dataset_dir=ds_dir_arg,
                store=kg,
                run_period=run_period,
                run_code_ver=run_code_ver,
                onto=onto,
                edges=edges,
            )
            rendered_s23_sens_cache[well] = (res_ss["text_en"], res_ss["text_fr"])
        if well not in diff_s23_cache:
            diff_s23_cache[well] = max_driver_group_abs_diff(decomp_s23, decomp_s23_sens, well)
        grp_s = str(srow.group)
        sensitivity_cases.append(
            {
                "case_id": sens_cid,
                "base_case_id": cid,
                "section": "sample",
                "group": grp_s,
                "roles": str(srow.roles),
                "well": well,
                "wells": [well],
                "wells_label": f"`{well}` ({grp_s})",
                "wells_label_fr": f"`{well}` ({RP._translate_aquifer_group(grp_s, 'fr')})",
                "window": _fmt_win(summer_2023),
                "reference": "training_seasonal",
                "file_en": sens_rel_en,
                "file_fr": sens_rel_fr,
                "max_abs_driver_group_diff_m": diff_s23_cache[well],
            }
        )

    # 6. Three pre-registered what-if mitigations.
    scen_file_map: dict[str, Path] = {}
    for key, default_id in SCENARIO_IDS.items():
        if scenario_paths is not None and key in scenario_paths:
            scen_file_map[key] = Path(scenario_paths[key])
        else:
            scen_file_map[key] = W.SCENARIOS_DIR / f"{default_id}.json"
        if not scen_file_map[key].is_file():
            raise FileNotFoundError(f"Missing scenario file for {key}: {scen_file_map[key]}")

    scenario_sha256: dict[str, dict[str, str]] = {}
    for key, spath in scen_file_map.items():
        raw_s = json.loads(spath.read_text(encoding="utf-8"))
        sid = str(raw_s.get("id", spath.stem))
        scenario_sha256[sid] = {
            "path": str(spath.relative_to(ROOT)) if spath.is_relative_to(ROOT) else str(spath),
            "sha256": sha256_file(spath),
        }

    base_prep = (
        baseline_prep
        if baseline_prep is not None
        else (prep_by_run.get(run_dir) if prep_by_run is not None else None)
    )
    if base_prep is None:
        base_prep = H.prepare(H.args_from_config(primary_cfg), verbose=False)

    mit_dir = out_root / "mitigations"
    mit_dir.mkdir(parents=True, exist_ok=True)
    mitigation_cases: list[dict[str, Any]] = []

    # (i) Pliocene drinking-water cut by 15% in summer 2024.
    m1_res = W.run_scenario(
        run_dir,
        scen_file_map["mitigation_1"],
        target=summer_2024,
        wells=None,
        dataset=dataset,
        dataset_dir=ds_dir_arg,
        allow_test_period=True,
        baseline_prep=base_prep,
        tables=tables,
    )
    m1_pq, m1_js = W.write_outputs(m1_res, out_dir=mit_dir)
    m1_id = m1_res["scenario"]["id"]
    m1_en = f"mitigations/mitigation_1_{m1_id}_en.md"
    m1_fr = f"mitigations/mitigation_1_{m1_id}_fr.md"
    _write_mitigation_markdown(
        out_root / m1_en, title=m1_res["scenario"]["title_en"], report_text=W.format_report(m1_res, lang="en")
    )
    _write_mitigation_markdown(
        out_root / m1_fr, title=m1_res["scenario"]["title_fr"], report_text=W.format_report(m1_res, lang="fr")
    )
    m1_conn = m1_res["by_well"].loc[m1_res["by_well"]["connected"], "code_bss"].astype(str).tolist()
    mitigation_cases.append(
        {
            "case_id": "mitigation_1_pliocene_dw_cut15_2024",
            "scenario_id": m1_id,
            "wells": m1_conn,
            "wells_label": f"`{NYLS_WELL}` + {len(m1_conn)} connected well(s)",
            "wells_label_fr": f"`{NYLS_WELL}` + {len(m1_conn)} piézomètre(s) relié(s)",
            "window": _fmt_win(summer_2024),
            "reference": f"baseline `{run_dir.name}`",
            "reference_fr": f"référence `{run_dir.name}`",
            "file_en": m1_en,
            "file_fr": m1_fr,
            "artifacts": {
                "parquet": f"mitigations/{m1_pq.name}",
                "json": f"mitigations/{m1_js.name}",
            },
        }
    )

    # (ii) Têt basin 2023 canal diversions raised to 2022 level, read at C2-1 and every connected well in summer 2023.
    m2_res = W.run_scenario(
        run_dir,
        scen_file_map["mitigation_2"],
        target=summer_2023,
        wells=None,
        dataset=dataset,
        dataset_dir=ds_dir_arg,
        allow_test_period=True,
        baseline_prep=base_prep,
        tables=tables,
    )
    m2_pq, m2_js = W.write_outputs(m2_res, out_dir=mit_dir)
    m2_id = m2_res["scenario"]["id"]
    m2_en = f"mitigations/mitigation_2_{m2_id}_en.md"
    m2_fr = f"mitigations/mitigation_2_{m2_id}_fr.md"
    _write_mitigation_markdown(
        out_root / m2_en, title=m2_res["scenario"]["title_en"], report_text=W.format_report(m2_res, lang="en")
    )
    _write_mitigation_markdown(
        out_root / m2_fr, title=m2_res["scenario"]["title_fr"], report_text=W.format_report(m2_res, lang="fr")
    )
    m2_conn = m2_res["by_well"].loc[m2_res["by_well"]["connected"], "code_bss"].astype(str).tolist()
    mitigation_cases.append(
        {
            "case_id": "mitigation_2_tet_canal_2022_level_2023",
            "scenario_id": m2_id,
            "wells": m2_conn,
            "wells_label": f"`{C2_WELL}` and all {len(m2_conn)} connected well(s)",
            "wells_label_fr": f"`{C2_WELL}` et l'ensemble des {len(m2_conn)} piézomètre(s) relié(s)",
            "window": _fmt_win(summer_2023),
            "reference": f"baseline `{run_dir.name}`",
            "reference_fr": f"référence `{run_dir.name}`",
            "file_en": m2_en,
            "file_fr": m2_fr,
            "artifacts": {
                "parquet": f"mitigations/{m2_pq.name}",
                "json": f"mitigations/{m2_js.name}",
            },
        }
    )

    # (iii) Millas 20 ha orchard -> vine in summer 2023 (CQ16).
    m3_res = CS.run_crop_scenario(
        run_dir,
        scen_file_map["mitigation_3"],
        target=summer_2023,
        wells=None,
        classes=classes,
        dataset=dataset,
        dataset_dir=ds_dir_arg,
        allow_test_period=True,
        baseline_prep=base_prep,
        tables=tables,
    )
    m3_pq, m3_js, m3_ttl, m3_val = CS.write_outputs(
        m3_res,
        out_dir=mit_dir,
        store=kg,
        validate=True,
    )
    m3_id = m3_res["scenario"]["id"]
    m3_en = f"mitigations/mitigation_3_{m3_id}_en.md"
    m3_fr = f"mitigations/mitigation_3_{m3_id}_fr.md"
    _write_mitigation_markdown(
        out_root / m3_en, title=m3_res["scenario"]["title_en"], report_text=CS.format_report(m3_res, lang="en")
    )
    _write_mitigation_markdown(
        out_root / m3_fr, title=m3_res["scenario"]["title_fr"], report_text=CS.format_report(m3_res, lang="fr")
    )
    m3_bw = m3_res["by_well"]
    m3_conn = (
        sorted(m3_bw.loc[m3_bw["connected"], "code_bss"].astype(str).unique().tolist())
        if not m3_bw.empty
        else []
    )
    mitigation_cases.append(
        {
            "case_id": "mitigation_3_millas_orchard_to_vine_20ha_2023",
            "scenario_id": m3_id,
            "wells": m3_conn,
            "wells_label": f"`{C2_WELL}` zone ({len(m3_conn)} connected well(s))",
            "wells_label_fr": f"zone `{C2_WELL}` ({len(m3_conn)} piézomètre(s) relié(s))",
            "window": _fmt_win(summer_2023),
            "reference": f"baseline `{run_dir.name}`",
            "reference_fr": f"référence `{run_dir.name}`",
            "file_en": m3_en,
            "file_fr": m3_fr,
            "cq16_ttl": f"mitigations/{m3_ttl.name}",
            "cq16_validation": {
                "conforms": m3_val["conforms"],
                "violations": m3_val["violations"],
                "warnings": m3_val["warnings"],
                "triples": m3_val["triples"],
            },
            "artifacts": {
                "parquet": f"mitigations/{m3_pq.name}",
                "json": f"mitigations/{m3_js.name}",
                "ttl": f"mitigations/{m3_ttl.name}",
            },
        }
    )

    # 7. Write index pages README.md (EN) and README_fr.md (FR).
    siblings_pair = (sib_r2_dir.name, sib_r3_dir.name)
    readme_en = _render_index(
        lang="en",
        run_name=run_dir.name,
        siblings=siblings_pair,
        dataset=dataset,
        flagship_cases=flagship_cases,
        driver_medians=driver_medians,
        sample_cases=sample_cases,
        mitigation_cases=mitigation_cases,
        sensitivity_cases=sensitivity_cases,
    )
    readme_fr = _render_index(
        lang="fr",
        run_name=run_dir.name,
        siblings=siblings_pair,
        dataset=dataset,
        flagship_cases=flagship_cases,
        driver_medians=driver_medians,
        sample_cases=sample_cases,
        mitigation_cases=mitigation_cases,
        sensitivity_cases=sensitivity_cases,
    )
    (out_root / "README.md").write_text(readme_en, encoding="utf-8")
    (out_root / "README_fr.md").write_text(readme_fr, encoding="utf-8")

    # 8. Write manifest.json.
    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": dataset,
        "run": run_dir.name,
        "siblings": list(siblings_pair),
        "fingerprints": fingerprints,
        "code_version": repo_code_version(),
        "scenario_sha256": scenario_sha256,
        "windows": {k: list(v) for k, v in win_map.items()},
        "sample_selection": sample_df.to_dict(orient="records"),
        "group_medians_2023": {
            "by_driver_group": driver_medians.to_dict(orient="records"),
            "by_report_group": report_medians.to_dict(orient="records"),
        },
        "cases": {
            "flagships": flagship_cases,
            "sample": sample_cases,
            "mitigations": mitigation_cases,
            "sensitivity": sensitivity_cases,
        },
    }
    manifest_path = out_root / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Compute all pre-registered R5 case studies and what-if mitigations "
            "(docs/analysis_plan_v3.md §9 item 7)."
        )
    )
    parser.add_argument(
        "--allow-test-period",
        action="store_true",
        default=False,
        help="Required flag to open the 2022-2024 test-period windows (only after Gate R4 passes).",
    )
    parser.add_argument(
        "--run",
        default=DEFAULT_RUN,
        help=f"Primary R1 run name or path (default: {DEFAULT_RUN}; siblings _r2/_r3 derived automatically).",
    )
    parser.add_argument(
        "--out-dir",
        default=str(DEFAULT_OUT_DIR),
        help=f"Output directory for Markdown reports, CQ10 RDF, indexes, and manifest (default: {DEFAULT_OUT_DIR}).",
    )
    parser.add_argument(
        "--dataset",
        default=DATASET,
        help=f"Dataset version (default: {DATASET}).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        manifest = run_case_studies(
            args.run,
            out_dir=args.out_dir,
            allow_test_period=args.allow_test_period,
            dataset=args.dataset,
        )
    except (ValueError, FileNotFoundError, CQ10ValidationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    n_flag = len(manifest["cases"]["flagships"])
    n_samp = len(manifest["cases"]["sample"])
    n_mit = len(manifest["cases"]["mitigations"])
    n_sens = len(manifest["cases"]["sensitivity"])
    print(
        f"Wrote R5 case studies to {args.out_dir} "
        f"(run={manifest['run']}, flagships={n_flag}, sample={n_samp}, "
        f"mitigations={n_mit}, sensitivity={n_sens})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
