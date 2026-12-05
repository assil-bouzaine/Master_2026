"""What-if scenario engine for pumping and canal interventions (v5 plan R5.2; CQ16).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.whatif \\
        _smoke/hgnn_D pliocene_dw_cut15 --target 2020-06-01:2020-09-30 --lang en

Why this module exists (docs/v5_plan.md R5.2 & R6; docs/competency_questions.md CQ16)
-------------------------------------------------------------------------------------
Water managers and the dashboard's what-if tab need to inspect how a saved Hybrid-GNN v2
model responds to explicit hypothetical changes in groundwater pumping or river-basin canal
diversions (for example, cutting drinking-water abstraction from the Pliocene within 5 km of
``10964X0119/NYLS-1`` by 15 %, or raising Têt basin canal diversions by 20 % for one summer).

Key design guarantees:
1. **Source-table perturbations, never model internals:** ``apply_scenario`` wraps the source
   routing functions (``routing.facility_volumes`` for both total and ``declared_only`` calls,
   plus ``hybrid_gnn._canal_basin_wide`` and ``hybrid_gnn._plain_canal_series``) so the
   unchanged ``hybrid_gnn.prepare()`` builds scenario inputs through the exact same routing
   and scaling code path as the baseline. Every wrapper is restored on exit, including on
   error, and no panel cache file under ``results/<dataset>/_cache/`` is ever written or altered.
2. **Fixed parameters and fixed centres:** each checkpoint seed is replayed via
   ``hybrid_gnn.replay(..., prep=...)`` and ``hybrid_gnn.seed_outputs(...)``. Because the
   static ``HeteroData`` graph and the checkpoint's saved training-period ``centres`` buffer
   never change, per-channel contribution differences add up to the head change exactly
   (within float32 precision, ``<= 1e-6 m``), and monotone pumping/canal signs hold at every
   seed and week.
3. **Honest graph-connectivity and pathway reporting:** each well's routed input changes
   (``pump_gw``, ``pump_un``, ``canal``, in thousand m³/week) are reported alongside its
   per-channel head changes. Any well whose routed inputs do not change up to the target end
   is reported as ``"not connected to the changed drivers in this graph"`` (change = 0 by
   construction), never as ``"no effect"``. Ranking is computed only among connected wells.
4. **Pre-Gate-R3 window guard:** until Gate R3 passes, both the Python API and the CLI
   refuse any target window or change period ending after ``2022-04-30`` (validation end)
   unless ``allow_test_period=True`` / ``--allow-test-period`` is explicitly supplied.
5. **Caveat (CQ16):** these numbers describe the model's response to stated input changes
   under its assumptions; they are not a measured or validated real-world intervention effect.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping
from contextlib import contextmanager
import json
import math
from pathlib import Path
import re
import time
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd

from src.config import CRS_L93, CRS_WGS84, DATASET, INTERIM, ROOT
from src.dataset import canal_basins as CB
from src.explain.contributions import (
    _dataset_dir,
    _filter_wells,
    _parse_window,
    _run_dir,
    is_hybrid_gnn_config,
)
from src.explain.faithfulness import _available_ckpt_seeds
from src.kg.build_kg import git_version
from src.models import hybrid_gnn as H
from src.models import routing as RT

SCENARIOS_DIR = ROOT / "configs" / "scenarios"
VALIDATION_END = pd.Timestamp("2022-04-30")
CHANNEL_SUM_TOL_M = 1e-6
NO_CHANGE_TOL_M = 1e-9
RANKING_METRIC = "delta_head_median_m_desc"
VALID_RANKINGS = ("signed_desc", "abs_desc")
RANKING_METRIC_NAME: dict[str, str] = {
    "signed_desc": "delta_head_median_m_desc",
    "abs_desc": "abs_delta_head_median_m_desc",
}

VALID_STRESSES = ("pumping", "canal")
VALID_LANGS = ("en", "fr")
VALID_CONFIDENCES = frozenset({"confident", "probable", "possible"})
PUMPING_SELECTOR_KEYS = frozenset(
    {"facilities", "use", "unit", "unit_group", "confidence", "within_km_of_well"}
)
CANAL_SELECTOR_KEYS = frozenset({"basin"})
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")

CAVEAT: dict[str, str] = {
    "en": (
        "These numbers describe the model's response to stated input changes under its "
        "assumptions; they are not a measured or validated effect."
    ),
    "fr": (
        "Ces chiffres décrivent la réponse du modèle à des variations d'entrées explicites "
        "sous ses hypothèses ; ils ne constituent pas un effet mesuré ni validé."
    ),
}

NOT_CONNECTED_NOTE: dict[str, str] = {
    "en": "not connected to the changed drivers in this graph",
    "fr": "non relié aux forçages modifiés dans ce graphe",
}


# ---------------------------------------------------------------------------
# Scenario loading, validation, and window guard
# ---------------------------------------------------------------------------

def _as_str_list(value: Any, field: str) -> list[str]:
    """Normalize a non-empty string or list of non-empty strings to a deduplicated list."""
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        raise ValueError(f"{field} must be a string or list of strings, got {type(value).__name__}")
    if not items:
        raise ValueError(f"{field} must not be empty")
    out: list[str] = []
    for item in items:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{field} entries must be non-empty strings, got {item!r}")
        if item not in out:
            out.append(item)
    return out


def _normalize_period(period: Any, context: str = "period") -> dict[str, str]:
    """Validate and normalize a period to ``{'start': 'YYYY-MM-DD', 'end': 'YYYY-MM-DD'}``."""
    if isinstance(period, Mapping):
        if set(period.keys()) != {"start", "end"}:
            raise ValueError(f"{context} must have exactly keys 'start' and 'end', got {sorted(period)}")
        start, end = _parse_window((period["start"], period["end"]))
    else:
        start, end = _parse_window(period)
    return {"start": str(start.date()), "end": str(end.date())}


def _normalize_deltas_m3(raw: Any, context: str = "deltas_m3") -> dict[str, dict[str, float]]:
    """Validate and normalize additive per-facility, per-week pumping deltas (m³/week).

    Accepts either a ``pd.DataFrame`` (index = weeks, columns = facility codes, values = m³/week)
    or a nested mapping ``{code_ouvrage: {week_iso: delta_m3}}``. Returns a clean JSON-safe
    ``{code_ouvrage: {'YYYY-MM-DD': float}}`` mapping sorted by facility and week.
    """
    out: dict[str, dict[str, float]] = {}
    if isinstance(raw, pd.DataFrame):
        if raw.empty:
            return {}
        wks = pd.to_datetime(raw.index)
        for col in sorted(raw.columns, key=str):
            if not isinstance(col, str) or not col.strip():
                raise ValueError(f"{context} facility column must be a non-empty string, got {col!r}")
            fac_map: dict[str, float] = {}
            for wk, val in zip(wks, raw[col].to_numpy()):
                if pd.isna(val):
                    continue
                v = float(val)
                if not math.isfinite(v):
                    raise ValueError(f"{context}[{col!r}][{str(wk.date())!r}] must be finite, got {val!r}")
                fac_map[str(wk.date())] = v
            if fac_map:
                out[col] = dict(sorted(fac_map.items()))
        return out

    if not isinstance(raw, Mapping):
        raise ValueError(
            f"{context} must be a mapping {{facility: {{week: delta_m3}}}} or DataFrame, "
            f"got {type(raw).__name__}"
        )
    for fac in sorted(raw.keys(), key=str):
        if not isinstance(fac, str) or not fac.strip():
            raise ValueError(f"{context} facility key must be a non-empty string, got {fac!r}")
        wk_map = raw[fac]
        if not isinstance(wk_map, Mapping):
            raise ValueError(
                f"{context}[{fac!r}] must be a mapping {{week: delta_m3}}, got {type(wk_map).__name__}"
            )
        norm_wks: dict[str, float] = {}
        for wk_raw, val in wk_map.items():
            if isinstance(val, bool) or not isinstance(val, (int, float, np.number)):
                raise ValueError(f"{context}[{fac!r}][{wk_raw!r}] must be numeric, got {val!r}")
            v = float(val)
            if not math.isfinite(v):
                raise ValueError(f"{context}[{fac!r}][{wk_raw!r}] must be finite, got {val!r}")
            wk_iso = str(pd.Timestamp(wk_raw).date())
            norm_wks[wk_iso] = v
        out[fac] = dict(sorted(norm_wks.items()))
    return out


def validate_scenario(scenario: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a scenario mapping against the documented schema and return a clean copy."""
    if not isinstance(scenario, Mapping):
        raise ValueError(f"Scenario must be a mapping, got {type(scenario).__name__}")

    required_top = ("id", "title_en", "title_fr", "assumptions", "changes")
    missing = [k for k in required_top if k not in scenario]
    if missing:
        raise ValueError(f"Scenario is missing required field(s): {missing}")

    scen_id = scenario["id"]
    if not isinstance(scen_id, str) or not _ID_RE.match(scen_id):
        raise ValueError(
            f"Scenario 'id' must match {_ID_RE.pattern!r}, got {scen_id!r}"
        )
    title_en = scenario["title_en"]
    title_fr = scenario["title_fr"]
    if not isinstance(title_en, str) or not title_en.strip():
        raise ValueError("Scenario 'title_en' must be a non-empty string")
    if not isinstance(title_fr, str) or not title_fr.strip():
        raise ValueError("Scenario 'title_fr' must be a non-empty string")

    assumptions_raw = scenario["assumptions"]
    if not isinstance(assumptions_raw, Mapping) or not {"en", "fr"}.issubset(assumptions_raw.keys()):
        raise ValueError("Scenario 'assumptions' must be a mapping with 'en' and 'fr' lists")
    assumptions = {
        "en": _as_str_list(assumptions_raw["en"], "assumptions.en"),
        "fr": _as_str_list(assumptions_raw["fr"], "assumptions.fr"),
    }

    changes_raw = scenario["changes"]
    if not isinstance(changes_raw, (list, tuple)) or not changes_raw:
        raise ValueError("Scenario 'changes' must be a non-empty list")

    changes: list[dict[str, Any]] = []
    for idx, ch in enumerate(changes_raw):
        if not isinstance(ch, Mapping):
            raise ValueError(f"changes[{idx}] must be a mapping")
        for req in ("stress", "period"):
            if req not in ch:
                raise ValueError(f"changes[{idx}] is missing required field {req!r}")
        stress = ch["stress"]
        if stress not in VALID_STRESSES:
            raise ValueError(f"changes[{idx}].stress must be one of {VALID_STRESSES}, got {stress!r}")

        period = _normalize_period(ch["period"], context=f"changes[{idx}].period")

        has_factor = "factor" in ch
        has_deltas = "deltas_m3" in ch
        if has_factor and has_deltas:
            raise ValueError(
                f"changes[{idx}] must specify either 'factor' or 'deltas_m3', not both"
            )
        if not has_factor and not has_deltas:
            raise ValueError(
                f"changes[{idx}] is missing required field 'factor' (or 'deltas_m3' for additive pumping)"
            )

        if has_deltas:
            if stress != "pumping":
                raise ValueError(
                    f"changes[{idx}].deltas_m3 is only supported for stress='pumping', got {stress!r}"
                )
            deltas_norm = _normalize_deltas_m3(ch["deltas_m3"], context=f"changes[{idx}].deltas_m3")
            sel_raw = ch.get("selector")
            if sel_raw is not None:
                if not isinstance(sel_raw, Mapping):
                    raise ValueError(f"changes[{idx}].selector must be a mapping")
                unknown_keys = sorted(set(sel_raw.keys()) - PUMPING_SELECTOR_KEYS)
                if unknown_keys:
                    raise ValueError(
                        f"changes[{idx}].selector has unknown pumping key(s): {unknown_keys}; "
                        f"allowed: {sorted(PUMPING_SELECTOR_KEYS)}"
                    )
                sel_norm = dict(sel_raw)
            else:
                sel_norm = {"facilities": sorted(deltas_norm.keys())} if deltas_norm else {}
            changes.append(
                {
                    "stress": "pumping",
                    "mode": "additive",
                    "selector": sel_norm,
                    "deltas_m3": deltas_norm,
                    "period": period,
                }
            )
            continue

        if "selector" not in ch:
            raise ValueError(f"changes[{idx}] is missing required field 'selector'")
        factor = ch["factor"]
        if isinstance(factor, bool) or not isinstance(factor, (int, float)):
            raise ValueError(f"changes[{idx}].factor must be a number, got {factor!r}")
        factor_f = float(factor)
        if not math.isfinite(factor_f) or factor_f < 0.0:
            raise ValueError(f"changes[{idx}].factor must be finite and >= 0, got {factor_f!r}")

        sel_raw = ch["selector"]
        if not isinstance(sel_raw, Mapping) or not sel_raw:
            raise ValueError(f"changes[{idx}].selector must be a non-empty mapping")

        sel_norm = {}
        if stress == "pumping":
            unknown_keys = sorted(set(sel_raw.keys()) - PUMPING_SELECTOR_KEYS)
            if unknown_keys:
                raise ValueError(
                    f"changes[{idx}].selector has unknown pumping key(s): {unknown_keys}; "
                    f"allowed: {sorted(PUMPING_SELECTOR_KEYS)}"
                )
            for list_key in ("facilities", "use", "unit", "unit_group", "confidence"):
                if list_key in sel_raw:
                    vals = _as_str_list(sel_raw[list_key], f"changes[{idx}].selector.{list_key}")
                    if list_key == "confidence":
                        bad_conf = sorted(set(vals) - VALID_CONFIDENCES)
                        if bad_conf:
                            raise ValueError(
                                f"changes[{idx}].selector.confidence has unknown value(s) {bad_conf}; "
                                f"allowed: {sorted(VALID_CONFIDENCES)}"
                            )
                    sel_norm[list_key] = vals
            if "within_km_of_well" in sel_raw:
                wk = sel_raw["within_km_of_well"]
                if not isinstance(wk, Mapping) or set(wk.keys()) != {"well", "radius_km"}:
                    raise ValueError(
                        f"changes[{idx}].selector.within_km_of_well must have keys 'well' and 'radius_km'"
                    )
                well_code = wk["well"]
                radius_km = wk["radius_km"]
                if not isinstance(well_code, str) or not well_code.strip():
                    raise ValueError(f"changes[{idx}].selector.within_km_of_well.well must be a string")
                if isinstance(radius_km, bool) or not isinstance(radius_km, (int, float)):
                    raise ValueError(f"changes[{idx}].selector.within_km_of_well.radius_km must be numeric")
                radius_f = float(radius_km)
                if not math.isfinite(radius_f) or radius_f <= 0.0:
                    raise ValueError(f"changes[{idx}].selector.within_km_of_well.radius_km must be > 0")
                sel_norm["within_km_of_well"] = {"well": well_code, "radius_km": radius_f}
        else:
            unknown_keys = sorted(set(sel_raw.keys()) - CANAL_SELECTOR_KEYS)
            if unknown_keys:
                raise ValueError(
                    f"changes[{idx}].selector has unknown canal key(s): {unknown_keys}; "
                    f"allowed: {sorted(CANAL_SELECTOR_KEYS)}"
                )
            basins = _as_str_list(sel_raw["basin"], f"changes[{idx}].selector.basin")
            for b in basins:
                if not b.startswith("canal:") or not b.split(":", 1)[1].strip():
                    raise ValueError(
                        f"changes[{idx}].selector.basin entry {b!r} must use export format 'canal:<basin>'"
                    )
            sel_norm["basin"] = basins

        changes.append(
            {
                "stress": stress,
                "mode": "multiplicative",
                "selector": sel_norm,
                "factor": factor_f,
                "period": period,
            }
        )

    return {
        "id": scen_id,
        "title_en": title_en.strip(),
        "title_fr": title_fr.strip(),
        "assumptions": assumptions,
        "changes": changes,
    }


def load_scenario(scenario: str | Path | Mapping[str, Any]) -> dict[str, Any]:
    """Load and validate a scenario from a dict, JSON path, or ``configs/scenarios/<id>.json``."""
    if isinstance(scenario, Mapping):
        return validate_scenario(scenario)
    raw_path = Path(scenario)
    candidates = [raw_path]
    if not raw_path.is_absolute():
        candidates.append(SCENARIOS_DIR / raw_path)
        if raw_path.suffix != ".json":
            candidates.append(SCENARIOS_DIR / f"{scenario}.json")
    for path in candidates:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            return validate_scenario(data)
    raise FileNotFoundError(
        f"Scenario {scenario!r} not found (checked {[str(p) for p in candidates]})"
    )


def list_scenarios(directory: Path = SCENARIOS_DIR) -> list[dict[str, Any]]:
    """Discover and validate all pumping/canal ``*.json`` scenario files under ``directory``."""
    if not directory.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(directory.glob("*.json")):
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, Mapping) and raw.get("kind") == "crop_change":
            continue
        out.append(validate_scenario(raw))
    return out


def check_window_allowed(
    target: str | tuple[str, str] | list[str],
    scenario: Mapping[str, Any] | None = None,
    *,
    allow_test_period: bool = False,
    validation_end: pd.Timestamp = VALIDATION_END,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Parse ``target`` and enforce the pre-Gate-R3 validation-period cutoff (``2022-04-30``)."""
    t_start, t_end = _parse_window(target)
    if not allow_test_period:
        if t_end > validation_end or t_start > validation_end:
            raise ValueError(
                f"Target window {t_start.date()}..{t_end.date()} extends past validation end "
                f"{validation_end.date()}; pass allow_test_period=True / --allow-test-period "
                "after Gate R3."
            )
        if scenario is not None:
            for idx, ch in enumerate(scenario.get("changes", [])):
                p_start, p_end = _parse_window((ch["period"]["start"], ch["period"]["end"]))
                if p_end > validation_end or p_start > validation_end:
                    raise ValueError(
                        f"Scenario change[{idx}] period {p_start.date()}..{p_end.date()} extends "
                        f"past validation end {validation_end.date()}; pass "
                        "allow_test_period=True / --allow-test-period after Gate R3."
                    )
    return t_start, t_end


# ---------------------------------------------------------------------------
# Selector resolution on source tables
# ---------------------------------------------------------------------------

def _get_table(
    name: str,
    tables: Mapping[str, pd.DataFrame] | None,
    *,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    reconstruction: int = 1,
) -> pd.DataFrame:
    """Return an injected test table or read the canonical dataset/interim parquet."""
    if tables is not None and name in tables:
        return tables[name]
    ds_dir = _dataset_dir(dataset=dataset, dataset_dir=dataset_dir)
    if name == "pumping_points":
        return pd.read_parquet(ds_dir / "pumping_points.parquet")
    if name == "pumping_weekly":
        if dataset_dir is not None and reconstruction != 3:
            return pd.read_parquet(ds_dir / "pumping_weekly.parquet")
        return RT.pumping_table(reconstruction)
    if name == "pump_unit_attribution":
        path = INTERIM / "pump_unit_attribution.parquet"
        if not path.is_file():
            raise FileNotFoundError(f"Missing attribution table: {path}")
        return pd.read_parquet(path)
    if name == "wells":
        return pd.read_parquet(ds_dir / "wells.parquet")
    if name == "canal_basins_weekly":
        return pd.read_parquet(ds_dir / "canal_basins_weekly.parquet")
    raise KeyError(f"Unknown source table name: {name!r}")


def select_facilities(
    selector: Mapping[str, Any],
    *,
    period: Mapping[str, str] | tuple[str, str] | None = None,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    reconstruction: int = 1,
    tables: Mapping[str, pd.DataFrame] | None = None,
) -> list[str]:
    """Resolve a pumping selector (AND of all present criteria) to sorted facility codes.

    Columns and source tables used:
    - Groundwater facilities & coordinates: ``pumping_points.parquet`` (``code_ouvrage``,
      ``source == 'groundwater'``, ``longitude``, ``latitude``).
    - Facility use: ``pumping_weekly.parquet`` (``code_ouvrage``, ``usage``, ``week``),
      filtered to ``period`` when provided so dated uses match CQ12 and later replacement
      BNPE identifiers with no records in ``period`` are excluded.
    - Unit / unit group / confidence: ``data/interim/pump_unit_attribution.parquet``
      (``code_ouvrage``, ``unit``, ``unit_group``, ``confidence``, ``rank == 1``), because
      ``export_v5_main/nodes.parquet`` leaves ``unit`` and ``group`` null on facility nodes.
    - Distance to well: Euclidean distance in Lambert-93 (``EPSG:2154``) between ``wells.parquet``
      (``code_bss``, ``x``, ``y``) and ``pumping_points.parquet`` (``longitude``, ``latitude``).
    """
    pts = _get_table(
        "pumping_points", tables, dataset=dataset, dataset_dir=dataset_dir, reconstruction=reconstruction
    )
    gw = pts[pts["source"] == "groundwater"].drop_duplicates("code_ouvrage").copy()
    all_gw = set(gw["code_ouvrage"].astype(str))
    candidates = set(all_gw)

    # 1. Explicit facility codes.
    if "facilities" in selector:
        requested = set(_as_str_list(selector["facilities"], "selector.facilities"))
        missing = sorted(requested - all_gw)
        if missing:
            raise ValueError(f"Unknown groundwater facility code(s) in selector.facilities: {missing}")
        candidates &= requested

    # 2. Water use (from pumping_weekly.parquet, dated to period when provided).
    if "use" in selector:
        uses = set(_as_str_list(selector["use"], "selector.use"))
        pw = _get_table(
            "pumping_weekly", tables, dataset=dataset, dataset_dir=dataset_dir, reconstruction=reconstruction
        )
        pw_gw = pw[pw["code_ouvrage"].isin(all_gw)]
        known_uses = set(pw_gw["usage"].dropna().astype(str).unique())
        bad_uses = sorted(uses - known_uses)
        if bad_uses:
            raise ValueError(
                f"Unknown groundwater use value(s) {bad_uses}; available in pumping_weekly: {sorted(known_uses)}"
            )
        sub = pw_gw[pw_gw["code_ouvrage"].isin(candidates)]
        if period is not None:
            p_norm = _normalize_period(period)
            p_start, p_end = pd.Timestamp(p_norm["start"]), pd.Timestamp(p_norm["end"])
            wks = pd.to_datetime(sub["week"])
            sub = sub[(wks >= p_start) & (wks <= p_end)]
        matched = set(sub.loc[sub["usage"].isin(uses), "code_ouvrage"].astype(str).unique())
        candidates &= matched

    # 3. Attributed unit, unit_group, and optional confidence (primary candidate rank == 1).
    if any(k in selector for k in ("unit", "unit_group", "confidence")):
        attr = _get_table(
            "pump_unit_attribution",
            tables,
            dataset=dataset,
            dataset_dir=dataset_dir,
            reconstruction=reconstruction,
        )
        primary = attr[attr["rank"] == 1].copy() if "rank" in attr.columns else attr.copy()
        mask = pd.Series(True, index=primary.index)
        if "confidence" in selector:
            confs = set(_as_str_list(selector["confidence"], "selector.confidence"))
            mask &= primary["confidence"].isin(confs)
        if "unit" in selector:
            units = set(_as_str_list(selector["unit"], "selector.unit"))
            known_units = set(primary["unit"].dropna().astype(str).unique())
            bad_units = sorted(units - known_units)
            if bad_units:
                raise ValueError(f"Unknown BD LISA unit code(s) in selector.unit: {bad_units}")
            mask &= primary["unit"].isin(units)
        if "unit_group" in selector:
            groups = set(_as_str_list(selector["unit_group"], "selector.unit_group"))
            known_groups = set(primary["unit_group"].dropna().astype(str).unique())
            bad_groups = sorted(groups - known_groups)
            if bad_groups:
                raise ValueError(
                    f"Unknown unit_group value(s) {bad_groups}; available: {sorted(known_groups)}"
                )
            mask &= primary["unit_group"].isin(groups)
        matched = set(primary.loc[mask, "code_ouvrage"].astype(str).unique())
        candidates &= matched

    # 4. Within R km of well W (Lambert-93 Euclidean distance, inclusive).
    if "within_km_of_well" in selector:
        wk = selector["within_km_of_well"]
        well_code = wk["well"]
        radius_m = float(wk["radius_km"]) * 1000.0
        wells = _get_table(
            "wells", tables, dataset=dataset, dataset_dir=dataset_dir, reconstruction=reconstruction
        )
        w_row = wells[wells["code_bss"] == well_code]
        if w_row.empty:
            raise ValueError(f"Unknown well {well_code!r} in selector.within_km_of_well")
        wx, wy = float(w_row.iloc[0]["x"]), float(w_row.iloc[0]["y"])
        w_pt = gpd.GeoSeries(gpd.points_from_xy([wx], [wy]), crs=CRS_WGS84).to_crs(CRS_L93).iloc[0]
        sub_gw = gw[gw["code_ouvrage"].isin(candidates)].copy()
        if sub_gw.empty:
            candidates = set()
        else:
            f_pts = gpd.GeoSeries(
                gpd.points_from_xy(sub_gw["longitude"], sub_gw["latitude"]), crs=CRS_WGS84
            ).to_crs(CRS_L93)
            dists = np.hypot(f_pts.x.to_numpy() - w_pt.x, f_pts.y.to_numpy() - w_pt.y)
            candidates &= set(sub_gw.loc[dists <= radius_m, "code_ouvrage"].astype(str))

    return sorted(candidates)


def select_basins(
    selector: Mapping[str, Any],
    *,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    tables: Mapping[str, pd.DataFrame] | None = None,
) -> list[str]:
    """Resolve a canal selector (``canal:<basin>``) to sorted basin names."""
    raw_basins = _as_str_list(selector["basin"], "selector.basin")
    cb = _get_table("canal_basins_weekly", tables, dataset=dataset, dataset_dir=dataset_dir)
    known = set(cb["basin"].dropna().astype(str).unique()) | set(CB.BASINS)
    out: list[str] = []
    for item in raw_basins:
        if not item.startswith("canal:"):
            raise ValueError(f"Canal selector entry {item!r} must have format 'canal:<basin>'")
        basin = item.split(":", 1)[1]
        if basin not in known:
            raise ValueError(f"Unknown canal basin {item!r}; available basins: {sorted(known)}")
        if basin not in out:
            out.append(basin)
    return sorted(out)


def resolve_scenario(
    scenario: str | Path | Mapping[str, Any],
    *,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    reconstruction: int = 1,
    tables: Mapping[str, pd.DataFrame] | None = None,
) -> list[dict[str, Any]]:
    """Resolve every change in ``scenario`` to concrete facilities or basins and volume summaries."""
    scen = load_scenario(scenario)
    resolved: list[dict[str, Any]] = []
    for idx, ch in enumerate(scen["changes"]):
        p_start = pd.Timestamp(ch["period"]["start"])
        p_end = pd.Timestamp(ch["period"]["end"])
        years = sorted(set(range(p_start.year, p_end.year + 1)))
        if ch["stress"] == "pumping":
            mode = ch.get("mode", "additive" if "deltas_m3" in ch else "multiplicative")
            pw = _get_table(
                "pumping_weekly", tables, dataset=dataset, dataset_dir=dataset_dir, reconstruction=reconstruction
            )
            if mode == "additive":
                deltas = ch["deltas_m3"]
                facs = sorted(deltas.keys())
                if facs:
                    pts = _get_table(
                        "pumping_points",
                        tables,
                        dataset=dataset,
                        dataset_dir=dataset_dir,
                        reconstruction=reconstruction,
                    )
                    all_gw = set(pts.loc[pts["source"] == "groundwater", "code_ouvrage"].astype(str))
                    missing_gw = sorted(set(facs) - all_gw)
                    if missing_gw:
                        raise ValueError(
                            f"Unknown groundwater facility code(s) in changes[{idx}].deltas_m3: {missing_gw}"
                        )
                req_sum_m3 = 0.0
                for f_code in facs:
                    for wk_iso, val in deltas[f_code].items():
                        wk_ts = pd.Timestamp(wk_iso)
                        if p_start <= wk_ts <= p_end:
                            req_sum_m3 += float(val)
                sub = pw[pw["code_ouvrage"].isin(facs)] if facs else pw.iloc[0:0]
                wks = pd.to_datetime(sub["week"])
                in_period = sub[(wks >= p_start) & (wks <= p_end)]
                in_years = sub[wks.dt.year.isin(years)]
                decl_period = float(in_period.loc[~in_period["imputed"].astype(bool), "volume_m3"].sum())
                tot_period = float(in_period["volume_m3"].sum())
                decl_years = float(in_years.loc[~in_years["imputed"].astype(bool), "volume_m3"].sum())
                tot_years = float(in_years["volume_m3"].sum())
                resolved.append(
                    {
                        "index": idx,
                        "stress": "pumping",
                        "mode": "additive",
                        "period": dict(ch["period"]),
                        "years": years,
                        "n_selected_facilities": len(facs),
                        "selected_facilities": facs,
                        "deltas_m3": deltas,
                        "sum_requested_delta_m3": float(req_sum_m3),
                        "sum_applied_delta_m3": float(req_sum_m3),
                        "clipped_m3": 0.0,
                        "n_clipped_cells": 0,
                        "clipped_by_facility": {},
                        "sum_declared_volume_period_m3": decl_period,
                        "sum_total_volume_period_m3": tot_period,
                        "sum_declared_volume_years_m3": decl_years,
                        "sum_total_volume_years_m3": tot_years,
                    }
                )
            else:
                facs = select_facilities(
                    ch["selector"],
                    period=ch["period"],
                    dataset=dataset,
                    dataset_dir=dataset_dir,
                    reconstruction=reconstruction,
                    tables=tables,
                )
                sub = pw[pw["code_ouvrage"].isin(facs)]
                wks = pd.to_datetime(sub["week"])
                in_period = sub[(wks >= p_start) & (wks <= p_end)]
                in_years = sub[wks.dt.year.isin(years)]
                decl_period = float(in_period.loc[~in_period["imputed"].astype(bool), "volume_m3"].sum())
                tot_period = float(in_period["volume_m3"].sum())
                decl_years = float(in_years.loc[~in_years["imputed"].astype(bool), "volume_m3"].sum())
                tot_years = float(in_years["volume_m3"].sum())
                resolved.append(
                    {
                        "index": idx,
                        "stress": "pumping",
                        "mode": "multiplicative",
                        "factor": float(ch["factor"]),
                        "period": dict(ch["period"]),
                        "years": years,
                        "n_selected_facilities": len(facs),
                        "selected_facilities": facs,
                        "sum_declared_volume_period_m3": decl_period,
                        "sum_total_volume_period_m3": tot_period,
                        "sum_declared_volume_years_m3": decl_years,
                        "sum_total_volume_years_m3": tot_years,
                    }
                )
        else:
            basins = select_basins(
                ch["selector"], dataset=dataset, dataset_dir=dataset_dir, tables=tables
            )
            cb = _get_table("canal_basins_weekly", tables, dataset=dataset, dataset_dir=dataset_dir)
            wks = pd.to_datetime(cb["week"])
            in_period = cb[cb["basin"].isin(basins) & (wks >= p_start) & (wks <= p_end)]
            in_years = cb[cb["basin"].isin(basins) & wks.dt.year.isin(years)]
            resolved.append(
                {
                    "index": idx,
                    "stress": "canal",
                    "mode": "multiplicative",
                    "factor": float(ch["factor"]),
                    "period": dict(ch["period"]),
                    "years": years,
                    "selected_basins": basins,
                    "selected_basin_nodes": [f"canal:{b}" for b in basins],
                    "sum_volume_period_m3": float(in_period["volume_m3"].sum()),
                    "sum_volume_years_m3": float(in_years["volume_m3"].sum()),
                }
            )
    return resolved


# ---------------------------------------------------------------------------
# Context manager applying scenario perturbations to source routing hooks
# ---------------------------------------------------------------------------

@contextmanager
def apply_scenario(
    scenario: str | Path | Mapping[str, Any],
    *,
    resolved: list[dict[str, Any]] | None = None,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    reconstruction: int = 1,
    tables: Mapping[str, pd.DataFrame] | None = None,
):
    """Temporarily wrap routing source tables so ``hybrid_gnn.prepare()`` builds scenario inputs.

    Wraps:
    - ``src.models.routing.facility_volumes`` (both total and ``declared_only=True`` calls
      receive either the multiplicative factor or the additive per-facility, per-week deltas
      clipped at 0 m³, with clipped volumes recorded on each resolved additive item);
    - ``src.models.hybrid_gnn._canal_basin_wide`` (scales matching ``(week, basin)`` entries);
    - ``src.models.hybrid_gnn._plain_canal_series`` (adds the exact basin-level delta to the
      plain-wide series so arms A/B or ``--canal-series plain`` also respond consistently).

    Never touches model internals, static ``HeteroData`` features, or ``results/<dataset>/_cache/``.
    Restores every wrapped function unconditionally on exit (including when an exception occurs).
    """
    scen = load_scenario(scenario)
    res_list = (
        resolved
        if resolved is not None
        else resolve_scenario(
            scen,
            dataset=dataset,
            dataset_dir=dataset_dir,
            reconstruction=reconstruction,
            tables=tables,
        )
    )

    pumping_ops: list[dict[str, Any]] = []
    for item in res_list:
        if item["stress"] != "pumping":
            continue
        mode = item.get("mode", "additive" if "deltas_m3" in item else "multiplicative")
        p_start = pd.Timestamp(item["period"]["start"])
        p_end = pd.Timestamp(item["period"]["end"])
        if mode == "additive":
            pumping_ops.append(
                {
                    "mode": "additive",
                    "deltas_m3": item["deltas_m3"],
                    "p_start": p_start,
                    "p_end": p_end,
                    "item": item,
                }
            )
        else:
            pumping_ops.append(
                {
                    "mode": "multiplicative",
                    "fac_set": set(item["selected_facilities"]),
                    "factor": float(item["factor"]),
                    "p_start": p_start,
                    "p_end": p_end,
                    "item": item,
                }
            )

    canal_ops = [
        (
            set(item["selected_basins"]),
            float(item["factor"]),
            pd.Timestamp(item["period"]["start"]),
            pd.Timestamp(item["period"]["end"]),
        )
        for item in res_list
        if item["stress"] == "canal"
    ]

    orig_facility_volumes = RT.facility_volumes
    orig_canal_basin_wide = H._canal_basin_wide
    orig_plain_canal_series = H._plain_canal_series

    def wrapped_facility_volumes(weeks, facilities=None, reconstruction=1, declared_only=False):
        df = orig_facility_volumes(
            weeks, facilities=facilities, reconstruction=reconstruction, declared_only=declared_only
        )
        if not pumping_ops or df.empty:
            return df
        out = df.copy()
        idx_dt = pd.DatetimeIndex(out.index)
        idx_pos = {str(ts.date()): pos for pos, ts in enumerate(idx_dt)}
        for op in pumping_ops:
            p_start, p_end = op["p_start"], op["p_end"]
            if op["mode"] == "multiplicative":
                factor = op["factor"]
                fac_set = op["fac_set"]
                if factor == 1.0 or not fac_set:
                    continue
                cols = [c for c in out.columns if c in fac_set]
                if not cols:
                    continue
                wk_mask = (idx_dt >= p_start) & (idx_dt <= p_end)
                if wk_mask.any():
                    out.loc[wk_mask, cols] = out.loc[wk_mask, cols] * factor
            else:
                deltas_m3 = op["deltas_m3"]
                item = op["item"]
                cols = [c for c in out.columns if c in deltas_m3]
                if not cols:
                    if not declared_only:
                        item["sum_applied_delta_m3"] = 0.0
                        item["clipped_m3"] = 0.0
                        item["n_clipped_cells"] = 0
                        item["clipped_by_facility"] = {}
                    continue
                delta_k = np.zeros((len(out), len(cols)), dtype=np.float64)
                for c_idx, fac in enumerate(cols):
                    for wk_iso, val_m3 in deltas_m3[fac].items():
                        wk_ts = pd.Timestamp(wk_iso)
                        if wk_ts < p_start or wk_ts > p_end:
                            continue
                        r_pos = idx_pos.get(wk_iso)
                        if r_pos is not None:
                            delta_k[r_pos, c_idx] += float(val_m3) / 1e3
                before = out[cols].to_numpy(dtype=np.float64)
                raw = before + delta_k
                clipped = np.maximum(raw, 0.0)
                out.loc[:, cols] = clipped
                if not declared_only:
                    clip_arr_m3 = (clipped - raw) * 1e3
                    applied_m3 = float(((clipped - before) * 1e3).sum())
                    clipped_total_m3 = float(clip_arr_m3.sum())
                    n_clipped = int((clip_arr_m3 > 0.0).sum())
                    by_fac: dict[str, float] = {}
                    for c_idx, fac in enumerate(cols):
                        f_clip = float(clip_arr_m3[:, c_idx].sum())
                        if f_clip > 0.0:
                            by_fac[fac] = f_clip
                    item["sum_applied_delta_m3"] = applied_m3
                    item["clipped_m3"] = clipped_total_m3
                    item["n_clipped_cells"] = n_clipped
                    item["clipped_by_facility"] = by_fac
        return out

    def wrapped_canal_basin_wide(
        weeks, reconstruction, canal_basins_weekly=None, canal_intakes_basin=None
    ):
        wide, mode = orig_canal_basin_wide(
            weeks,
            reconstruction,
            canal_basins_weekly=canal_basins_weekly,
            canal_intakes_basin=canal_intakes_basin,
        )
        if wide is None or not canal_ops or wide.empty:
            return wide, mode
        out = wide.copy()
        idx_dt = pd.DatetimeIndex(out.index)
        for basin_set, factor, p_start, p_end in canal_ops:
            if factor == 1.0 or not basin_set:
                continue
            cols = [c for c in out.columns if c in basin_set]
            if not cols:
                continue
            wk_mask = (idx_dt >= p_start) & (idx_dt <= p_end)
            if wk_mask.any():
                out.loc[wk_mask, cols] = out.loc[wk_mask, cols] * factor
        return out, mode

    def wrapped_plain_canal_series(pw=None, pts=None):
        base_s = orig_plain_canal_series(pw, pts)
        active_canal = [op for op in canal_ops if op[1] != 1.0 and op[0]]
        if not active_canal or base_s.empty:
            return base_s
        cb_override = tables.get("canal_basins_weekly") if tables is not None else None
        wide_base, _ = orig_canal_basin_wide(
            pd.DatetimeIndex(base_s.index), reconstruction, canal_basins_weekly=cb_override
        )
        if wide_base is None:
            return base_s
        wide_mod = wide_base.copy()
        idx_dt = pd.DatetimeIndex(wide_mod.index)
        for basin_set, factor, p_start, p_end in active_canal:
            cols = [c for c in wide_mod.columns if c in basin_set]
            if not cols:
                continue
            wk_mask = (idx_dt >= p_start) & (idx_dt <= p_end)
            if wk_mask.any():
                wide_mod.loc[wk_mask, cols] = wide_mod.loc[wk_mask, cols] * factor
        delta_m3 = ((wide_mod - wide_base).sum(axis=1) * 1e6).reindex(base_s.index).fillna(0.0)
        return (base_s + delta_m3).clip(lower=0.0)

    RT.facility_volumes = wrapped_facility_volumes
    H._canal_basin_wide = wrapped_canal_basin_wide
    H._plain_canal_series = wrapped_plain_canal_series
    try:
        yield res_list
    finally:
        RT.facility_volumes = orig_facility_volumes
        H._canal_basin_wide = orig_canal_basin_wide
        H._plain_canal_series = orig_plain_canal_series


# ---------------------------------------------------------------------------
# Engine: replay baseline and scenario, decompose by channel & pathway
# ---------------------------------------------------------------------------

def _routed_in_thousand_m3_wk(prep: dict[str, Any]) -> dict[str, np.ndarray]:
    """Extract per-well ``pump_gw``, ``pump_un``, and ``canal`` arrays in thousand m³/week."""
    data = prep["data"]
    codes = list(data["codes"])
    K = int(prep["model_kwargs"]["kernel_weeks"])
    routed = prep.get("routed")
    if routed is not None and all(k in routed for k in ("pump_gw", "pump_un", "canal")):
        row = {c: i for i, c in enumerate(routed["codes"])}
        idx = [row[c] for c in codes]
        return {
            "pump_gw": np.asarray(routed["pump_gw"], dtype=np.float64)[idx],
            "pump_un": np.asarray(routed["pump_un"], dtype=np.float64)[idx],
            # routed["canal"] is in Mm3/week -> multiply by 1000 for thousand m3/week.
            "canal": np.asarray(routed["canal"], dtype=np.float64)[idx] * 1000.0,
        }
    X = data["X"]
    return {
        "pump_gw": np.asarray(X["pump_gw"][:, K - 1 :], dtype=np.float64) * H.STRESS_SCALE["pump_gw"],
        "pump_un": np.asarray(X["pump_un"][:, K - 1 :], dtype=np.float64) * H.STRESS_SCALE["pump_un"],
        "canal": (
            (np.asarray(X["canal_c"][:, K - 1 :], dtype=np.float64)
             + np.asarray(X["canal"][:, K - 1 :], dtype=np.float64))
            * H.STRESS_SCALE["canal"]
            * 1000.0
        ),
    }


def _contrib_to_array(c_df: pd.DataFrame, codes: list[str], weeks: pd.DatetimeIndex, channels: list[str]) -> np.ndarray:
    """Convert ``seed_outputs`` contribution DataFrame into ``(N, T, C)`` float64 array."""
    N, T = len(codes), len(weeks)
    if len(c_df) == N * T:
        # Fast path: seed_outputs writes rows in exact product(codes, weeks) order.
        expected_codes = np.repeat(codes, T)
        if np.array_equal(c_df["code_bss"].to_numpy(), expected_codes):
            arr = c_df[channels].to_numpy(dtype=np.float64).reshape(N, T, len(channels))
            return arr
    # Safe fallback via pivot if row ordering differs.
    out = np.zeros((N, T, len(channels)), dtype=np.float64)
    for ci, ch in enumerate(channels):
        piv = c_df.pivot(index="code_bss", columns="week", values=ch).reindex(index=codes, columns=weeks)
        out[:, :, ci] = piv.to_numpy(dtype=np.float64)
    return out


def _select_seeds(run_dir: Path, seeds: Iterable[int] | str | None) -> list[int]:
    avail = _available_ckpt_seeds(run_dir)
    if not avail:
        raise FileNotFoundError(f"No seed_<k>.pt checkpoints found in {run_dir}")
    if seeds is None or seeds == "all":
        return avail
    if isinstance(seeds, str):
        if seeds == "all":
            return avail
        req = [int(seeds)]
    else:
        req = [int(s) for s in seeds]
    if not req:
        raise ValueError("seeds must not be empty")
    missing = sorted(set(req) - set(avail))
    if missing:
        raise ValueError(f"{run_dir.name}: requested seed(s) missing checkpoints: {missing}")
    return req


def run_scenario(
    run: str | Path,
    scenario: str | Path | Mapping[str, Any],
    target: str | tuple[str, str] | list[str],
    wells: Iterable[str] | None = None,
    seeds: Iterable[int] | str | None = "all",
    *,
    ranking: str = "signed_desc",
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    allow_test_period: bool = False,
    baseline_prep: dict[str, Any] | None = None,
    scenario_prep: dict[str, Any] | None = None,
    tables: Mapping[str, pd.DataFrame] | None = None,
) -> dict[str, Any]:
    """Replay a saved Hybrid-GNN v2 run under baseline and scenario inputs and compare per well.

    ``ranking`` controls how connected wells are ordered:
    - ``"signed_desc"`` (default): ``delta_head_median_m`` descending (largest simulated rise first);
    - ``"abs_desc"``: ``|delta_head_median_m|`` descending (largest simulated magnitude first).

    Returns a dictionary containing:
    - ``by_well``: per-well summary DataFrame (connected wells ranked first according to
      ``ranking``, followed by unconnected wells with ``rank = <NA>``);
    - ``per_seed``: per-(seed, well) DataFrame with exact per-channel changes adding up to
      ``delta_head_m``;
    - ``weekly``: dict with ``codes``, ``weeks``, ``seeds``, and ``delta_head_m`` array of
      shape ``(n_seeds, n_wells, n_weeks)`` in metres;
    - ``channel_check``: ``{"max_abs_err_m", "mean_max_abs_err_m", "tol_m", "passed"}``;
    - ``scenario``, ``resolved_changes``, ``assumptions``, ``caveat``, ``run``, ``run_dir``,
      ``config``, ``target``, ``n_target_weeks``, ``seeds``, ``n_seeds``, ``channels``,
      ``ranking``, ``ranking_metric``, ``runtime_s``, ``code_version``.
    """
    if ranking not in VALID_RANKINGS:
        raise ValueError(f"ranking must be one of {VALID_RANKINGS}, got {ranking!r}")
    t_total0 = time.perf_counter()
    scen = load_scenario(scenario)
    t_start, t_end = check_window_allowed(
        target, scen, allow_test_period=allow_test_period
    )

    run_dir = _run_dir(run, dataset=dataset)
    cfg_path = run_dir / "config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Missing config.json in {run_dir}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not is_hybrid_gnn_config(cfg):
        raise ValueError(f"{run_dir}: what-if engine requires a Hybrid-GNN v2 run")
    if cfg.get("dataset") is not None and cfg["dataset"] != dataset:
        raise ValueError(
            f"{run_dir}: run was saved for dataset {cfg['dataset']!r}, requested {dataset!r}"
        )

    selected_seeds = _select_seeds(run_dir, seeds)
    reconstruction = int(cfg.get("pumping_reconstruction", 1))
    resolved = resolve_scenario(
        scen,
        dataset=dataset,
        dataset_dir=dataset_dir,
        reconstruction=reconstruction,
        tables=tables,
    )

    t_prep0 = time.perf_counter()
    args = H.args_from_config(cfg)
    prep_base = baseline_prep if baseline_prep is not None else H.prepare(args, verbose=False)
    if scenario_prep is not None:
        prep_scen = scenario_prep
    else:
        with apply_scenario(
            scen,
            resolved=resolved,
            dataset=dataset,
            dataset_dir=dataset_dir,
            reconstruction=reconstruction,
            tables=tables,
        ):
            prep_scen = H.prepare(args, verbose=False)
    prep_elapsed = time.perf_counter() - t_prep0

    data_base = prep_base["data"]
    data_scen = prep_scen["data"]
    codes = list(data_base["codes"])
    if list(data_scen["codes"]) != codes:
        raise RuntimeError("Baseline and scenario preparations returned different well orders")
    weeks = pd.DatetimeIndex(data_base["weeks"])
    if not np.array_equal(pd.DatetimeIndex(data_scen["weeks"]).to_numpy(), weeks.to_numpy()):
        raise RuntimeError("Baseline and scenario preparations returned different week grids")

    t_idx = np.where((weeks >= t_start) & (weeks <= t_end))[0]
    if len(t_idx) == 0:
        raise ValueError(f"No model weeks fall in target window {t_start.date()}..{t_end.date()}")
    t1 = int(t_idx[-1])
    K = int(prep_base["model_kwargs"]["kernel_weeks"])
    causal_slice = slice(0, t1 + K)

    selected_wells = _filter_wells(codes, wells)
    well_idx_map = {c: i for i, c in enumerate(codes)}
    sel_indices = [well_idx_map[c] for c in selected_wells]

    # Connectedness & moved pathways over the causal history up to target_end.
    X_base = data_base["X"]
    X_scen = data_scen["X"]
    all_x_keys = sorted(set(X_base.keys()) & set(X_scen.keys()))

    connected_all = np.zeros(len(codes), dtype=bool)
    for key in all_x_keys:
        diff = np.asarray(X_scen[key][:, causal_slice]) != np.asarray(X_base[key][:, causal_slice])
        connected_all |= diff.any(axis=1)

    pathway_flags: dict[str, np.ndarray] = {
        "pump_gw": (np.asarray(X_scen["pump_gw"][:, causal_slice]) != np.asarray(X_base["pump_gw"][:, causal_slice])).any(axis=1),
        "pump_un": (np.asarray(X_scen["pump_un"][:, causal_slice]) != np.asarray(X_base["pump_un"][:, causal_slice])).any(axis=1),
        "canal": (
            (np.asarray(X_scen["canal_c"][:, causal_slice]) != np.asarray(X_base["canal_c"][:, causal_slice])).any(axis=1)
            | (np.asarray(X_scen["canal"][:, causal_slice]) != np.asarray(X_base["canal"][:, causal_slice])).any(axis=1)
        ),
    }

    # Routed input differences in thousand m3/week (over target window and over active change periods <= target_end).
    r_base = _routed_in_thousand_m3_wk(prep_base)
    r_scen = _routed_in_thousand_m3_wk(prep_scen)
    dr_pump_gw = np.nan_to_num(r_scen["pump_gw"] - r_base["pump_gw"], nan=0.0)
    dr_pump_un = np.nan_to_num(r_scen["pump_un"] - r_base["pump_un"], nan=0.0)
    dr_canal = np.nan_to_num(r_scen["canal"] - r_base["canal"], nan=0.0)

    active_period_mask = np.zeros(len(weeks), dtype=bool)
    for ch in scen["changes"]:
        ps, pe = pd.Timestamp(ch["period"]["start"]), pd.Timestamp(ch["period"]["end"])
        active_period_mask |= (weeks >= ps) & (weeks <= pe) & (weeks <= t_end)
    p_idx = np.where(active_period_mask)[0]

    # Replay every requested seed on baseline and scenario inputs.
    sd_safe = np.maximum(np.asarray(data_base["sd"], dtype=np.float64), H.SD_FLOOR)
    mu_arr = np.asarray(data_base["mu"], dtype=np.float64)

    channels: list[str] | None = None
    per_seed_rows: list[dict[str, Any]] = []
    weekly_dh = np.zeros((len(selected_seeds), len(selected_wells), len(weeks)), dtype=np.float64)
    seed_times: list[float] = []

    for s_pos, seed in enumerate(selected_seeds):
        t_s0 = time.perf_counter()
        net_b, d_b, gd_b = H.replay(run_dir, seed, prep=prep_base)
        pz_b, c_b, _ = H.seed_outputs(net_b, d_b, gd_b)
        net_s, d_s, gd_s = H.replay(run_dir, seed, prep=prep_scen)
        pz_s, c_s, _ = H.seed_outputs(net_s, d_s, gd_s)
        seed_times.append(time.perf_counter() - t_s0)

        if channels is None:
            channels = [col for col in c_b.columns if col not in ("code_bss", "week")]

        h_b = mu_arr + sd_safe * np.asarray(pz_b, dtype=np.float64)
        h_s = mu_arr + sd_safe * np.asarray(pz_s, dtype=np.float64)
        dh_all = h_s - h_b

        c_b_arr = _contrib_to_array(c_b, codes, weeks, channels)
        c_s_arr = _contrib_to_array(c_s, codes, weeks, channels)
        dc_all = c_s_arr - c_b_arr  # (N, T, C)

        for out_pos, wi in enumerate(sel_indices):
            code = codes[wi]
            weekly_dh[s_pos, out_pos, :] = dh_all[wi, :]
            base_mean = float(h_b[wi, t_idx].mean())
            scen_mean = float(h_s[wi, t_idx].mean())
            delta_head = float(dh_all[wi, t_idx].mean())
            ch_deltas = {
                ch: float(dc_all[wi, t_idx, ci].mean()) for ci, ch in enumerate(channels)
            }
            ch_sum = float(math.fsum(ch_deltas.values()))
            row: dict[str, Any] = {
                "seed": int(seed),
                "code_bss": code,
                "connected": bool(connected_all[wi]),
                "base_head_mean_m": base_mean,
                "scen_head_mean_m": scen_mean,
                "delta_head_m": delta_head,
                "channel_sum_m": ch_sum,
                "channel_sum_err_m": abs(delta_head - ch_sum),
            }
            for ch in channels:
                row[f"delta_ch_{ch}_m"] = ch_deltas[ch]
            per_seed_rows.append(row)

    assert channels is not None
    per_seed_df = pd.DataFrame(per_seed_rows)

    # Per-well aggregation across seeds.
    well_rows: list[dict[str, Any]] = []
    for wi in sel_indices:
        code = codes[wi]
        sub = per_seed_df[per_seed_df["code_bss"] == code]
        dh_vals = sub["delta_head_m"].to_numpy(dtype=np.float64)
        is_conn = bool(connected_all[wi])
        moved = [p for p in ("pump_gw", "pump_un", "canal") if bool(pathway_flags[p][wi])]

        w_row: dict[str, Any] = {
            "code_bss": code,
            "connected": is_conn,
            "status": "connected" if is_conn else "not_connected",
            "moved_pathways": ",".join(moved) if moved else "none",
            "base_head_mean_m": float(np.median(sub["base_head_mean_m"].to_numpy(dtype=np.float64))),
            "scen_head_mean_m": float(np.median(sub["scen_head_mean_m"].to_numpy(dtype=np.float64))),
            "delta_head_median_m": float(np.median(dh_vals)),
            "delta_head_mean_m": float(np.mean(dh_vals)),
            "delta_head_min_m": float(np.min(dh_vals)),
            "delta_head_max_m": float(np.max(dh_vals)),
            "delta_pump_gw_thousand_m3_wk": float(dr_pump_gw[wi, t_idx].mean()),
            "delta_pump_un_thousand_m3_wk": float(dr_pump_un[wi, t_idx].mean()),
            "delta_canal_thousand_m3_wk": float(dr_canal[wi, t_idx].mean()),
            "delta_pump_gw_period_thousand_m3_wk": float(dr_pump_gw[wi, p_idx].mean()) if len(p_idx) else 0.0,
            "delta_pump_un_period_thousand_m3_wk": float(dr_pump_un[wi, p_idx].mean()) if len(p_idx) else 0.0,
            "delta_canal_period_thousand_m3_wk": float(dr_canal[wi, p_idx].mean()) if len(p_idx) else 0.0,
            "channel_sum_max_err_m": float(sub["channel_sum_err_m"].max()),
            "n_seeds": len(selected_seeds),
            "status_note_en": "" if is_conn else NOT_CONNECTED_NOTE["en"],
            "status_note_fr": "" if is_conn else NOT_CONNECTED_NOTE["fr"],
        }
        for ch in channels:
            vals = sub[f"delta_ch_{ch}_m"].to_numpy(dtype=np.float64)
            w_row[f"delta_ch_{ch}_mean_m"] = float(np.mean(vals))
            w_row[f"delta_ch_{ch}_median_m"] = float(np.median(vals))
        well_rows.append(w_row)

    by_well = pd.DataFrame(well_rows)

    # Rank connected wells only (tie-broken by code_bss ascending).
    conn_df = by_well[by_well["connected"]].copy()
    if ranking == "signed_desc":
        conn_df = conn_df.sort_values(
            by=["delta_head_median_m", "code_bss"], ascending=[False, True], kind="mergesort"
        )
    else:
        conn_df["_abs_dh"] = conn_df["delta_head_median_m"].abs()
        conn_df = conn_df.sort_values(
            by=["_abs_dh", "code_bss"], ascending=[False, True], kind="mergesort"
        ).drop(columns=["_abs_dh"])
    conn_df["rank"] = pd.array(range(1, len(conn_df) + 1), dtype="Int64")

    unconn_df = by_well[~by_well["connected"]].sort_values(
        by="code_bss", ascending=True, kind="mergesort"
    ).copy()
    unconn_df["rank"] = pd.array([pd.NA] * len(unconn_df), dtype="Int64")

    by_well = pd.concat([conn_df, unconn_df], ignore_index=True)

    # Put key columns first in a predictable order.
    lead_cols = [
        "rank",
        "code_bss",
        "connected",
        "status",
        "moved_pathways",
        "base_head_mean_m",
        "scen_head_mean_m",
        "delta_head_median_m",
        "delta_head_mean_m",
        "delta_head_min_m",
        "delta_head_max_m",
        "delta_pump_gw_thousand_m3_wk",
        "delta_pump_un_thousand_m3_wk",
        "delta_canal_thousand_m3_wk",
        "delta_pump_gw_period_thousand_m3_wk",
        "delta_pump_un_period_thousand_m3_wk",
        "delta_canal_period_thousand_m3_wk",
    ]
    ch_cols = [f"delta_ch_{ch}_mean_m" for ch in channels] + [f"delta_ch_{ch}_median_m" for ch in channels]
    tail_cols = ["channel_sum_max_err_m", "n_seeds", "status_note_en", "status_note_fr"]
    by_well = by_well[lead_cols + ch_cols + tail_cols]

    # Exact channel-sum check across every seed and well, and across seed means.
    max_seed_err = float(per_seed_df["channel_sum_err_m"].max()) if not per_seed_df.empty else 0.0
    mean_ch_sum = by_well[[f"delta_ch_{ch}_mean_m" for ch in channels]].sum(axis=1)
    max_mean_err = (
        float((by_well["delta_head_mean_m"] - mean_ch_sum).abs().max()) if not by_well.empty else 0.0
    )
    channel_check = {
        "max_abs_err_m": max_seed_err,
        "mean_max_abs_err_m": max_mean_err,
        "tol_m": CHANNEL_SUM_TOL_M,
        "passed": bool(max_seed_err <= CHANNEL_SUM_TOL_M and max_mean_err <= CHANNEL_SUM_TOL_M),
    }

    total_elapsed = time.perf_counter() - t_total0
    mean_seed_time = float(np.mean(seed_times)) if seed_times else 0.0

    return {
        "scenario": scen,
        "resolved_changes": resolved,
        "assumptions": scen["assumptions"],
        "caveat": dict(CAVEAT),
        "run": cfg.get("run", run_dir.name),
        "run_dir": str(run_dir),
        "dataset": dataset,
        "arm": cfg.get("arm"),
        "policy": cfg.get("policy"),
        "regime": cfg.get("regime"),
        "pumping_reconstruction": reconstruction,
        "target": [str(t_start.date()), str(t_end.date())],
        "n_target_weeks": int(len(t_idx)),
        "seeds": selected_seeds,
        "n_seeds": len(selected_seeds),
        "channels": channels,
        "ranking": ranking,
        "ranking_metric": RANKING_METRIC_NAME[ranking],
        "n_wells_total": int(len(by_well)),
        "n_wells_connected": int(by_well["connected"].sum()),
        "n_wells_not_connected": int((~by_well["connected"]).sum()),
        "channel_check": channel_check,
        "by_well": by_well,
        "per_seed": per_seed_df,
        "weekly": {
            "codes": list(selected_wells),
            "weeks": weeks,
            "seeds": list(selected_seeds),
            "delta_head_m": weekly_dh,
        },
        "runtime_s": {
            "total": round(total_elapsed, 4),
            "prepare": round(prep_elapsed, 4),
            "replay_per_seed_mean": round(mean_seed_time, 4),
            "replay_per_seed": [round(t, 4) for t in seed_times],
        },
        "code_version": git_version(),
    }


# ---------------------------------------------------------------------------
# Output persistence and plain-text report
# ---------------------------------------------------------------------------

def output_paths(
    result: Mapping[str, Any],
    out_dir: str | Path | None = None,
) -> tuple[Path, Path]:
    """Return ``(parquet_path, json_path)`` for a ``run_scenario`` result."""
    folder = Path(out_dir) if out_dir is not None else Path(result["run_dir"])
    scen_id = result["scenario"]["id"]
    start, end = result["target"]
    stem = f"whatif_{scen_id}_{start}_{end}"
    return folder / f"{stem}.parquet", folder / f"{stem}.json"


def write_outputs(
    result: Mapping[str, Any],
    out_dir: str | Path | None = None,
) -> tuple[Path, Path]:
    """Write ``whatif_<scenario>_<start>_<end>.parquet`` and ``.json``."""
    pq_path, json_path = output_paths(result, out_dir=out_dir)
    pq_path.parent.mkdir(parents=True, exist_ok=True)
    result["by_well"].to_parquet(pq_path, index=False)

    meta = {
        "scenario": result["scenario"],
        "resolved_changes": result["resolved_changes"],
        "assumptions": result["assumptions"],
        "run": {
            "name": result["run"],
            "dir": result["run_dir"],
            "dataset": result["dataset"],
            "arm": result["arm"],
            "policy": result["policy"],
            "regime": result["regime"],
            "pumping_reconstruction": result["pumping_reconstruction"],
        },
        "target": result["target"],
        "n_target_weeks": result["n_target_weeks"],
        "seeds": result["seeds"],
        "n_seeds": result["n_seeds"],
        "channels": result["channels"],
        "ranking": result.get("ranking", "signed_desc"),
        "ranking_metric": result["ranking_metric"],
        "n_wells_total": result["n_wells_total"],
        "n_wells_connected": result["n_wells_connected"],
        "n_wells_not_connected": result["n_wells_not_connected"],
        "channel_check": result["channel_check"],
        "runtime_s": result["runtime_s"],
        "code_version": result["code_version"],
        "caveat": result["caveat"],
        "parquet_file": pq_path.name,
    }
    json_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return pq_path, json_path


def format_report(result: Mapping[str, Any], lang: str = "en") -> str:
    """Format a ``run_scenario`` result as a readable plain-text table in English or French."""
    if lang not in VALID_LANGS:
        raise ValueError(f"lang must be one of {VALID_LANGS}, got {lang!r}")

    scen = result["scenario"]
    title = scen["title_en"] if lang == "en" else scen["title_fr"]
    chk = result["channel_check"]
    rt = result["runtime_s"]
    t0, t1 = result["target"]

    ranking_mode = result.get("ranking", "signed_desc")
    rank_desc_en = (
        "by |median head change| descending"
        if ranking_mode == "abs_desc"
        else "by median head change descending"
    )
    rank_desc_fr = (
        "par |variation médiane| décroissante"
        if ranking_mode == "abs_desc"
        else "par variation médiane décroissante"
    )

    if lang == "en":
        lines = [
            f"What-if scenario: {title} ({scen['id']})",
            (
                f"Run: {result['run']} (dataset={result['dataset']}, arm={result['arm']}, "
                f"policy={result['policy']}, seeds={result['n_seeds']})"
            ),
            f"Target window: {t0} .. {t1} ({result['n_target_weeks']} weeks)",
            (
                f"Channel sum check: max |sum(channels) - delta_head| = {chk['max_abs_err_m']:.2e} m "
                f"(tol {chk['tol_m']:.1e} m -> {'PASS' if chk['passed'] else 'FAIL'})"
            ),
            (
                f"Wells: {result['n_wells_connected']} connected, "
                f"{result['n_wells_not_connected']} not connected "
                f"(ranking: connected wells only, {rank_desc_en})"
            ),
        ]
    else:
        lines = [
            f"Scénario hypothétique : {title} ({scen['id']})",
            (
                f"Simulation : {result['run']} (jeu={result['dataset']}, bras={result['arm']}, "
                f"politique={result['policy']}, départs={result['n_seeds']})"
            ),
            f"Période cible : {t0} .. {t1} ({result['n_target_weeks']} semaines)",
            (
                f"Vérification de somme par canal : max |somme(canaux) - delta_niveau| = "
                f"{chk['max_abs_err_m']:.2e} m (tol {chk['tol_m']:.1e} m -> "
                f"{'OK' if chk['passed'] else 'ÉCHEC'})"
            ),
            (
                f"Piézomètres : {result['n_wells_connected']} reliés, "
                f"{result['n_wells_not_connected']} non reliés "
                f"(classement : piézomètres reliés uniquement, {rank_desc_fr})"
            ),
        ]

    # Resolved changes summary.
    lines.append("")
    lines.append("Applied changes:" if lang == "en" else "Modifications appliquées :")
    for item in result["resolved_changes"]:
        ps, pe = item["period"]["start"], item["period"]["end"]
        mode = item.get("mode", "additive" if "deltas_m3" in item else "multiplicative")
        if item["stress"] == "pumping" and mode == "additive":
            req_m3 = float(item.get("sum_requested_delta_m3", 0.0))
            app_m3 = float(item.get("sum_applied_delta_m3", req_m3))
            clip_m3 = float(item.get("clipped_m3", 0.0))
            n_clip = int(item.get("n_clipped_cells", 0))
            if lang == "en":
                clip_note = (
                    f"; clipped at 0: {clip_m3:,.1f} m3 across {n_clip} facility-weeks"
                    if clip_m3 > 0.0
                    else "; no clipping at 0"
                )
                lines.append(
                    f"  - pumping additive deltas over {ps}..{pe}: "
                    f"{item['n_selected_facilities']} facilities "
                    f"(requested: {req_m3:+,.1f} m3; applied: {app_m3:+,.1f} m3{clip_note})"
                )
            else:
                clip_note = (
                    f" ; écrêté à 0 : {clip_m3:,.1f} m3 sur {n_clip} ouvrage-semaines"
                    if clip_m3 > 0.0
                    else " ; aucun écrêtage à 0"
                )
                lines.append(
                    f"  - prélèvements (deltas additifs) sur {ps}..{pe} : "
                    f"{item['n_selected_facilities']} ouvrages "
                    f"(demandé : {req_m3:+,.1f} m3 ; appliqué : {app_m3:+,.1f} m3{clip_note})"
                )
        elif item["stress"] == "pumping":
            pct = (item["factor"] - 1.0) * 100.0
            if lang == "en":
                lines.append(
                    f"  - pumping x{item['factor']:.3g} ({pct:+.1f}%) over {ps}..{pe}: "
                    f"{item['n_selected_facilities']} facilities "
                    f"(declared volume in period: {item['sum_declared_volume_period_m3']:,.0f} m3; "
                    f"in year(s) {item['years']}: {item['sum_declared_volume_years_m3']:,.0f} m3)"
                )
            else:
                lines.append(
                    f"  - prélèvements x{item['factor']:.3g} ({pct:+.1f} %) sur {ps}..{pe} : "
                    f"{item['n_selected_facilities']} ouvrages "
                    f"(volume déclaré sur la période : {item['sum_declared_volume_period_m3']:,.0f} m3 ; "
                    f"sur l'année {item['years']} : {item['sum_declared_volume_years_m3']:,.0f} m3)"
                )
        else:
            pct = (item["factor"] - 1.0) * 100.0
            nodes = ", ".join(item["selected_basin_nodes"])
            if lang == "en":
                lines.append(
                    f"  - canal x{item['factor']:.3g} ({pct:+.1f}%) over {ps}..{pe}: "
                    f"{nodes} (volume in period: {item['sum_volume_period_m3'] / 1e6:.3f} Mm3)"
                )
            else:
                lines.append(
                    f"  - canaux x{item['factor']:.3g} ({pct:+.1f} %) sur {ps}..{pe} : "
                    f"{nodes} (volume sur la période : {item['sum_volume_period_m3'] / 1e6:.3f} Mm3)"
                )

    # Assumptions.
    lines.append("")
    lines.append("Assumptions:" if lang == "en" else "Hypothèses :")
    for stmt in result["assumptions"][lang]:
        lines.append(f"  - {stmt}")

    # Connected wells table.
    by_well = result["by_well"]
    conn = by_well[by_well["connected"]].copy()
    unconn = by_well[~by_well["connected"]].copy()

    lines.append("")
    if conn.empty:
        lines.append(
            "Connected wells: none (no well's routed inputs changed)."
            if lang == "en"
            else "Piézomètres reliés : aucun (aucune entrée acheminée n'a changé)."
        )
    else:
        lines.append(
            "Connected wells (head change = scenario - baseline in m; routed input changes in thousand m3/wk):"
            if lang == "en"
            else "Piézomètres reliés (variation = scénario - référence en m ; entrées acheminées en milliers de m3/sem) :"
        )
        # Include channels that actually moved on at least one connected well.
        active_chs = [
            ch
            for ch in result["channels"]
            if conn[f"delta_ch_{ch}_mean_m"].abs().max() > 0.0
        ]
        view = pd.DataFrame(
            {
                "rank": conn["rank"].astype(int),
                "code_bss": conn["code_bss"],
                "dHead_med_m": conn["delta_head_median_m"].map(lambda x: f"{x:+.4f}"),
                "min..max_m": [
                    f"{lo:+.4f}..{hi:+.4f}"
                    for lo, hi in zip(conn["delta_head_min_m"], conn["delta_head_max_m"])
                ],
                "pathways": conn["moved_pathways"],
                "d_pump_gw": conn["delta_pump_gw_thousand_m3_wk"].map(lambda x: f"{x:+.2f}"),
                "d_pump_un": conn["delta_pump_un_thousand_m3_wk"].map(lambda x: f"{x:+.2f}"),
                "d_canal": conn["delta_canal_thousand_m3_wk"].map(lambda x: f"{x:+.2f}"),
            }
        )
        for ch in active_chs:
            view[f"ch_{ch}_m"] = conn[f"delta_ch_{ch}_mean_m"].map(lambda x: f"{x:+.4f}")
        lines.append(view.to_string(index=False))

    # Unconnected wells reporting.
    if not unconn.empty:
        lines.append("")
        note = NOT_CONNECTED_NOTE[lang]
        if len(unconn) <= 10:
            header = (
                f"Unconnected wells ({len(unconn)} — {note}; change = 0 by construction):"
                if lang == "en"
                else f"Piézomètres non reliés ({len(unconn)} — {note} ; variation = 0 par construction) :"
            )
            lines.append(header)
            for code in unconn["code_bss"]:
                lines.append(f"  - {code}: 0.0000 m ({note})")
        else:
            if lang == "en":
                lines.append(
                    f"Unconnected wells: {len(unconn)} wells are {note} "
                    "(head change is 0.0000 m by construction; never reported as 'no effect')."
                )
            else:
                lines.append(
                    f"Piézomètres non reliés : {len(unconn)} piézomètres sont non reliés aux "
                    "forçages modifiés dans ce graphe "
                    "(variation de 0,0000 m par construction ; jamais qualifiés d'« aucun effet »)."
                )

    lines.append("")
    if lang == "en":
        lines.append(
            f"Timing: total {rt['total']:.2f} s (prepare {rt['prepare']:.2f} s, "
            f"replay {rt['replay_per_seed_mean']:.2f} s/seed)"
        )
        lines.append(f"Caveat: {result['caveat']['en']}")
    else:
        lines.append(
            f"Durée : total {rt['total']:.2f} s (préparation {rt['prepare']:.2f} s, "
            f"rejeu {rt['replay_per_seed_mean']:.2f} s/départ)"
        )
        lines.append(f"Avertissement : {result['caveat']['fr']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Run a what-if pumping/canal scenario on a saved Hybrid-GNN v2 run."
    )
    ap.add_argument("run", help="Run name under results/<dataset>/ or path to run folder")
    ap.add_argument("scenario", help="Scenario ID (in configs/scenarios/) or path to JSON file")
    ap.add_argument("--target", required=True, help="Inclusive target window START:END (YYYY-MM-DD:YYYY-MM-DD)")
    ap.add_argument("--well", nargs="+", default=None, help="Optional well code(s) to report")
    ap.add_argument(
        "--seeds",
        nargs="+",
        default=["all"],
        help="Seeds to replay: 'all' (default) or space-separated integers",
    )
    ap.add_argument(
        "--ranking",
        choices=list(VALID_RANKINGS),
        default="signed_desc",
        help="Well ranking mode: 'signed_desc' (default) or 'abs_desc'",
    )
    ap.add_argument("--lang", choices=list(VALID_LANGS), default="en", help="Report language (en|fr)")
    ap.add_argument(
        "--allow-test-period",
        action="store_true",
        default=False,
        help="Allow target or scenario windows past 2022-04-30 (set only after Gate R3)",
    )
    ap.add_argument("--dataset", default=DATASET, help=f"Dataset name (default: {DATASET})")
    ap.add_argument(
        "--out-dir",
        default=None,
        help="Optional output directory override (default: results/<dataset>/<run>/)",
    )
    return ap


def _parse_seeds_arg(seeds_arg: list[str] | str) -> str | list[int]:
    if isinstance(seeds_arg, str):
        return "all" if seeds_arg == "all" else [int(seeds_arg)]
    if len(seeds_arg) == 1 and seeds_arg[0] == "all":
        return "all"
    return [int(s) for s in seeds_arg]


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    seeds = _parse_seeds_arg(args.seeds)
    result = run_scenario(
        args.run,
        args.scenario,
        target=args.target,
        wells=args.well,
        seeds=seeds,
        ranking=args.ranking,
        dataset=args.dataset,
        allow_test_period=args.allow_test_period,
    )
    pq_path, json_path = write_outputs(result, out_dir=args.out_dir)
    print(format_report(result, lang=args.lang))
    print(f"\nWrote {pq_path} and {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
