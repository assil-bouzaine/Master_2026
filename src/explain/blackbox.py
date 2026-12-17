"""Post-hoc explanations and faithfulness checks for the black-box Hetero-STGNN (plan v3 §6, R5.3).

    PFE_DATASET=v5 .venv/bin/python -m src.explain.blackbox RUN \\
        --target 2020-06-01:2020-09-30 --well 10964X0119/NYLS-1 --seeds all --steps 32

Why this module exists (docs/analysis_plan_v3.md §6; docs/notes/step15_explanations.md)
--------------------------------------------------------------------------------------
Hybrid-GNN v2 is additive by construction, so its per-driver contributions are exact. Its
black-box competitor (`src/models/hetero_stgnn.py`, ``HeteroSTGNN``) is a nonlinear
spatio-temporal GNN on the same ``HeteroData`` graph, so explaining a prediction requires
post-hoc attribution methods and checking whether those attributions agree with actual
input-space interventions.

This module implements:
1. **Driver-group mapping** (``BLACKBOX_DRIVER_GROUPS``): maps every ``(node_type, dynamic_col)``
   pair of ``HeteroSTGNN`` to a report group in ``configs/explain_groups.csv`` — except the
   ``facility`` columns (``volume``, ``imputed``), which map to the neutral marker ``"pumping"``
   (split per target well by ``facility_groups_for_well``).
   - **Static node features are not a driver group:** they are fixed properties (depth, aquifer
     class, climatological means) that do not vary over time, so they stay fixed in both
     Integrated Gradients and input-space interventions.
   - **How pumping is split per target well:** ``HeteroSTGNN`` has a single ``facility`` node
     type with dynamic columns ``("volume", "imputed")``; attribution is a property of the edge
     to each target well, not of the facility node alone. For a given target well,
     ``facility_groups_for_well(graph_data, target_well_index)`` assigns every facility node to
     exactly one of three report groups:
     - ``pumping_attributed``: direct ``("facility", "pumping", "well")`` edge to the target well;
     - ``pumping_unattributed``: direct ``("facility", "pumping_unattributed", "well")`` edge to
       the target well;
     - ``pumping_indirect``: no direct pumping edge to the target well (can only act indirectly
       through other nodes within the 2-hop computation graph; facilities with no path contribute
       exact zero). This third group has no counterpart in the hybrid (whose pumping channels are
       direct only) and carries its own plain English and French labels in
       ``PUMPING_INDIRECT_LABELS``.
     A facility having both direct edge types to the same well is refused with ``ValueError``.
2. **Average-forcing reference** (``reference_inputs``): for every dynamic node, column, and ISO
   week of the year (week 53 merged into week 52), the training-window mean in the black box's
   standardised units, matching ``src.explain.contributions.reference_inputs``.
3. **Integrated Gradients** (``integrated_gradients``; Sundararajan et al. 2017,
   arXiv:1703.01365; Captum, Kokhlikyan et al. 2020, arXiv:2009.07896): attributes the mean
   simulated head of a well over the target window (in metres, ``mu + sd_safe * y_hat``) from
   the average-forcing reference to the real dynamic inputs, aggregated by report group and by
   individual node, reporting Captum's convergence delta and completeness error. Default
   quadrature is Captum's ``"gausslegendre"`` with ``n_steps=32`` (``"riemann_trapezoid"`` is
   also supported).
4. **Relation occlusion** (``relation_occlusion``): deterministically removes all edges of each
   canonical relation (forward edge type together with its ``rev_`` twin) and measures the
   resulting shift in mean simulated head over the target window (metres).
5. **GNNExplainer** (``gnn_explainer``; Ying et al. 2019, arXiv:1903.03894): edge-mask-only
   regression explanation for the same target, aggregated as the mean learned mask over each
   canonical relation's edges inside the target well's 2-hop computation graph.
   - **Why the objective is implemented via edge-weight scaling instead of PyG's hook:**
     ``TemporalGraphConv.forward`` (`src/models/hetero_stgnn.py`) takes a 3D ``torch.sparse.mm``
     fast path for ``(nodes, weeks, d)`` tensors and bypasses ``MessagePassing.propagate()``, so
     PyG's ``set_hetero_masks`` hooks (``module._edge_mask``) never reach the layer (``mask.grad``
     is ``None``). In addition, PyG 2.8.1's ``GNNExplainer._add_mask_regularization`` calls
     ``ent.mean()`` without guarding empty ``hard_mask`` tensors, producing ``NaN`` for relations
     absent from a well's 2-hop subgraph (e.g. ``canal`` for 60 of 65 v5 wells). Multiplying
     each edge's export weight by ``sigmoid(mask)`` inside the weighted ``GraphConv`` is
     mathematically identical (each message is ``weight * x_j``), uses PyG's exact default loss
     coefficients (``edge_size=0.005``, ``edge_reduction='sum'``, ``edge_ent=1.0``, ``EPS=1e-15``)
     and default ``lr=0.01`` / ``epochs=100``, and keeps every relation cleanly finite.
6. **Input-space interventions and fidelity+/−** (``intervene_blackbox``, ``fidelity_blackbox``;
   Azzolin et al. 2024, arXiv:2406.15156): uses the exact definitions of
   ``src/explain/faithfulness.py``, comparing stated IG attributions against input-space
   interventions and reporting the nonlinear superposition error.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping
import json
import math
from pathlib import Path
import re
import time

from captum.attr import IntegratedGradients
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F

from src.config import DATASET
from src.explain.contributions import (
    GROUPS_PATH,
    _filter_wells,
    _iso_week_of_year,
    _parse_window,
    _run_dir,
    load_groups,
    training_window,
)
from src.models import hetero_stgnn as S

# ---------------------------------------------------------------------------
# Driver-group mapping and constants
# ---------------------------------------------------------------------------

# Neutral column-level marker for facility pumping columns: split per target well into
# PUMPING_REPORT_GROUPS by facility_groups_for_well().
PUMPING_MARKER = "pumping"
PUMPING_REPORT_GROUPS: tuple[str, str, str] = (
    "pumping_attributed",
    "pumping_unattributed",
    "pumping_indirect",
)

# Plain English and French labels for the black-box-only indirect pumping group (the hybrid's
# pumping channels are direct only, so this group is kept here rather than in
# configs/explain_groups.csv).
PUMPING_INDIRECT_LABELS: dict[str, str] = {
    "report_group": "pumping_indirect",
    "driver_group": "lulcw:SummerDemand",
    "label_en": (
        "groundwater pumping at facilities with no direct pumping link to the well "
        "(indirect graph pathways only)"
    ),
    "label_fr": (
        "prélèvements d'eau souterraine sur des ouvrages sans lien direct vers le piézomètre "
        "(voies indirectes du graphe uniquement)"
    ),
    "to_en": (
        "to groundwater pumping at facilities with no direct pumping link to the well "
        "(indirect graph pathways only)"
    ),
    "to_fr": (
        "aux prélèvements d'eau souterraine sur des ouvrages sans lien direct vers le piézomètre "
        "(voies indirectes du graphe uniquement)"
    ),
}

# Maps every (node_type, dynamic_column) of HeteroSTGNN to one report_group of
# configs/explain_groups.csv, except the `facility` columns which map to the neutral marker
# `"pumping"` ("split per target well" into pumping_attributed, pumping_unattributed, and
# pumping_indirect via facility_groups_for_well()). Static node features do not vary over time
# and are not a driver group.
BLACKBOX_DRIVER_GROUPS: dict[tuple[str, str], str] = {
    ("weather_cell", "rain"): "recharge",
    ("weather_cell", "ETP"): "recharge",
    ("weather_cell", "PE"): "recharge",
    ("facility", "volume"): PUMPING_MARKER,   # split per target well
    ("facility", "imputed"): PUMPING_MARKER,  # split per target well
    ("gauge", "log1p_q"): "river",
    ("gauge", "missing"): "river",
    ("canal", "volume"): "canal",
    ("well", "season_sin"): "residual",
    ("well", "season_cos"): "residual",
}

DEFAULT_IG_STEPS = 32
DEFAULT_IG_METHOD = "gausslegendre"
DEFAULT_GNN_EPOCHS = 100
DEFAULT_GNN_LR = 0.01
# Exact default loss coefficients of torch_geometric.explain.GNNExplainer (PyG 2.8.1).
PYG_GNNEXPLAINER_COEFFS: dict[str, float | str] = {
    "edge_size": 0.005,
    "edge_reduction": "sum",
    "edge_ent": 1.0,
    "EPS": 1e-15,
}
_CKPT_RE = re.compile(r"^seed_(\d+)\.pt$")


# ---------------------------------------------------------------------------
# Config validation & driver-group helpers
# ---------------------------------------------------------------------------

def is_blackbox_config(config: Mapping) -> bool:
    """Return True when ``config.json`` belongs to a black-box ``HeteroSTGNN`` run."""
    return str(config.get("model", "")) == "hetero_stgnn"


def validate_blackbox_run(run: str | Path, *, dataset: str = DATASET) -> tuple[Path, dict]:
    """Resolve ``run`` and refuse any folder that is not a saved ``HeteroSTGNN`` run."""
    run_dir = _run_dir(run, dataset=dataset)
    if not run_dir.is_dir():
        raise FileNotFoundError(f"Black-box run directory not found: {run_dir}")
    cfg_path = run_dir / "config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Missing config.json in {run_dir}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not is_blackbox_config(cfg):
        found = cfg.get("model", "unknown")
        raise ValueError(
            f"{run_dir}: expected a black-box HeteroSTGNN run (model='hetero_stgnn'), "
            f"found model={found!r}"
        )
    return run_dir, cfg


def available_ckpt_seeds(run_dir: Path) -> list[int]:
    """Sorted seed integers whose ``seed_<k>.pt`` checkpoint exists in ``run_dir``."""
    seeds = []
    for path in run_dir.iterdir():
        if path.is_file():
            m = _CKPT_RE.match(path.name)
            if m:
                seeds.append(int(m.group(1)))
    return sorted(seeds)


def parse_seeds_arg(seeds: Iterable[int] | str | None, available: list[int]) -> list[int]:
    """Parse ``'all'``, ``'0,1'``, or an iterable of ints against ``available`` checkpoint seeds."""
    if not available:
        raise FileNotFoundError("No seed_<k>.pt checkpoints found in run directory")
    if seeds is None or seeds == "all":
        return list(available)
    if isinstance(seeds, str):
        parts = [p.strip() for p in seeds.split(",") if p.strip()]
        if not parts:
            raise ValueError("Empty --seeds specification")
        want = [int(p) for p in parts]
    else:
        want = [int(s) for s in seeds]
    missing = sorted(set(want) - set(available))
    if missing:
        raise ValueError(f"Requested seed(s) missing checkpoints: {missing} (available: {available})")
    return list(dict.fromkeys(want))


def infer_dynamic_cols(
    x_dyn: Mapping[str, np.ndarray | torch.Tensor],
    dyn_cols: Mapping[str, Iterable[str]] | None = None,
) -> dict[str, tuple[str, ...]]:
    """Return ``node_type -> tuple[col_name, ...]`` matching ``x_dyn``, defaulting to ``DYNAMIC_CHANNELS``."""
    if dyn_cols is not None:
        out = {nt: tuple(dyn_cols[nt]) for nt in x_dyn}
    else:
        out = {}
        for nt, arr in x_dyn.items():
            if nt not in S.DYNAMIC_CHANNELS:
                raise ValueError(f"Unknown dynamic node type {nt!r}; pass dyn_cols explicitly")
            cols = tuple(S.DYNAMIC_CHANNELS[nt])
            if int(arr.shape[-1]) != len(cols):
                raise ValueError(
                    f"Node type {nt!r} has {arr.shape[-1]} dynamic columns, expected {len(cols)} ({cols})"
                )
            out[nt] = cols
    return out


def validate_driver_group_mapping(
    dyn_cols: Mapping[str, Iterable[str]],
    *,
    group_map: Mapping[tuple[str, str], str] = BLACKBOX_DRIVER_GROUPS,
    groups_path: str | Path = GROUPS_PATH,
) -> dict[tuple[str, str], str]:
    """Verify every ``(node_type, col)`` in ``dyn_cols`` maps once to a valid report group or ``'pumping'``."""
    groups_df = load_groups(groups_path)
    valid_groups = set(groups_df["report_group"])
    valid_markers = valid_groups | {PUMPING_MARKER}
    resolved: dict[tuple[str, str], str] = {}
    for nt, cols in dyn_cols.items():
        seen_cols: set[str] = set()
        for col in cols:
            if col in seen_cols:
                raise ValueError(f"Duplicate dynamic column {col!r} for node type {nt!r}")
            seen_cols.add(col)
            key = (str(nt), str(col))
            if key not in group_map:
                raise ValueError(f"Dynamic input {key!r} is missing from BLACKBOX_DRIVER_GROUPS")
            rg = str(group_map[key])
            if rg not in valid_markers:
                raise ValueError(
                    f"BLACKBOX_DRIVER_GROUPS[{key!r}] = {rg!r} is not a report_group in "
                    f"{groups_path} or the neutral marker {PUMPING_MARKER!r}"
                )
            if rg == PUMPING_MARKER and str(nt) != "facility":
                raise ValueError(
                    f"Neutral marker {PUMPING_MARKER!r} is only valid for 'facility' columns, got {key!r}"
                )
            resolved[key] = rg
    return resolved


def active_blackbox_groups(
    dyn_cols: Mapping[str, Iterable[str]],
    *,
    include_residual: bool = False,
    include_indirect: bool = True,
    group_map: Mapping[tuple[str, str], str] = BLACKBOX_DRIVER_GROUPS,
    groups_path: str | Path = GROUPS_PATH,
) -> list[str]:
    """Active report groups in ``configs/explain_groups.csv`` order (expanding ``'pumping'`` per well)."""
    resolved = validate_driver_group_mapping(dyn_cols, group_map=group_map, groups_path=groups_path)
    present = set(resolved.values())
    if PUMPING_MARKER in present:
        present.discard(PUMPING_MARKER)
        present.add("pumping_attributed")
        present.add("pumping_unattributed")
        if include_indirect:
            present.add("pumping_indirect")
    if not include_residual:
        present.discard("residual")
    groups_df = load_groups(groups_path)
    ordered: list[str] = []
    for rg in dict.fromkeys(groups_df["report_group"]):
        if rg in present:
            ordered.append(rg)
        if rg == "pumping_unattributed" and include_indirect and "pumping_indirect" in present:
            ordered.append("pumping_indirect")
    if include_indirect and "pumping_indirect" in present and "pumping_indirect" not in ordered:
        ordered.append("pumping_indirect")
    return ordered


def facility_groups_for_well(
    graph_data,
    target_well_index: int,
    *,
    facility_type: str = "facility",
    well_type: str = "well",
) -> dict[int, str]:
    """Assign every facility node, for one target well, to its exact pumping report group.

    For ``target_well_index`` (index in ``graph_data[well_type]``), every facility node
    ``0 .. N_facility - 1`` is mapped to exactly one of:
    - ``"pumping_attributed"``: has a direct ``(facility_type, "pumping", well_type)`` edge to
      the target well;
    - ``"pumping_unattributed"``: has a direct ``(facility_type, "pumping_unattributed", well_type)``
      edge to the target well;
    - ``"pumping_indirect"``: has no direct pumping edge to the target well (can only act
      indirectly through other nodes in the computation graph, or not at all).

    Refuses with ``ValueError`` if any facility has both direct edge types to the same well.
    """
    if graph_data is None:
        raise ValueError("graph_data is required to split facility pumping per target well")
    if well_type not in graph_data.node_types:
        raise ValueError(f"Node type {well_type!r} not found in graph_data")
    well_store = graph_data[well_type]
    n_wells = (
        int(well_store.x.shape[0])
        if hasattr(well_store, "x") and well_store.x is not None
        else int(well_store.num_nodes)
    )
    well_i = int(target_well_index)
    if well_i < 0 or well_i >= n_wells:
        raise ValueError(f"target_well_index {well_i} out of range for {n_wells} graph wells")

    if facility_type not in graph_data.node_types:
        return {}
    fac_store = graph_data[facility_type]
    n_fac = (
        int(fac_store.x.shape[0])
        if hasattr(fac_store, "x") and fac_store.x is not None
        else int(fac_store.num_nodes)
    )

    et_attr = (facility_type, "pumping", well_type)
    et_unattr = (facility_type, "pumping_unattributed", well_type)

    attr_facs: set[int] = set()
    if et_attr in graph_data.edge_types:
        ei = graph_data[et_attr].edge_index.detach().cpu().numpy()
        if ei.shape[1] > 0:
            hit = ei[1] == well_i
            attr_facs.update(int(u) for u in ei[0, hit])

    unattr_facs: set[int] = set()
    if et_unattr in graph_data.edge_types:
        ei = graph_data[et_unattr].edge_index.detach().cpu().numpy()
        if ei.shape[1] > 0:
            hit = ei[1] == well_i
            unattr_facs.update(int(u) for u in ei[0, hit])

    bad_idx = sorted(i for i in (attr_facs | unattr_facs) if i < 0 or i >= n_fac)
    if bad_idx:
        raise ValueError(f"Facility edge index out of range [0, {n_fac}): {bad_idx[:10]}")

    overlap = sorted(attr_facs & unattr_facs)
    if overlap:
        well_codes = getattr(well_store, "node_codes", None)
        well_label = str(well_codes[well_i]) if well_codes is not None and well_i < len(well_codes) else str(well_i)
        fac_codes = getattr(fac_store, "node_codes", None)
        fac_labels = [
            str(fac_codes[i]) if fac_codes is not None and i < len(fac_codes) else str(i)
            for i in overlap[:10]
        ]
        suffix = f" (+{len(overlap) - 10} more)" if len(overlap) > 10 else ""
        raise ValueError(
            f"Facility node(s) have both direct 'pumping' and 'pumping_unattributed' edges to "
            f"well {well_label!r} (index {well_i}): {fac_labels}{suffix}"
        )

    out: dict[int, str] = {}
    for i in range(n_fac):
        if i in attr_facs:
            out[i] = "pumping_attributed"
        elif i in unattr_facs:
            out[i] = "pumping_unattributed"
        else:
            out[i] = "pumping_indirect"
    return out


def facility_indices_by_group(
    graph_data,
    target_well_index: int,
    *,
    facility_type: str = "facility",
    well_type: str = "well",
) -> dict[str, list[int]]:
    """Invert ``facility_groups_for_well`` into ``group -> sorted list of facility node indices``."""
    fac_map = facility_groups_for_well(
        graph_data, target_well_index, facility_type=facility_type, well_type=well_type
    )
    by_grp: dict[str, list[int]] = {g: [] for g in PUMPING_REPORT_GROUPS}
    for fac_i, grp in fac_map.items():
        by_grp[grp].append(int(fac_i))
    return by_grp


def _well_graph_index(net: nn.Module | None, graph_data, data: Mapping, well_idx: int) -> int:
    """Map model well index ``well_idx`` (in ``data['codes']``) to ``graph_data['well']`` index."""
    wgi = getattr(net, "well_graph_idx", None) if net is not None else None
    if wgi is not None:
        return int(wgi[well_idx].item()) if isinstance(wgi, torch.Tensor) else int(wgi[well_idx])
    well_type = str(getattr(net, "well_type", "well")) if net is not None else "well"
    if graph_data is not None and well_type in graph_data.node_types:
        codes = getattr(graph_data[well_type], "node_codes", None)
        if codes is not None and "codes" in data:
            target_code = str(data["codes"][well_idx])
            codes_str = [str(c) for c in codes]
            if target_code not in codes_str:
                raise ValueError(f"Well {target_code!r} not found in graph_data[{well_type!r}].node_codes")
            return codes_str.index(target_code)
    return int(well_idx)


def columns_for_group(
    group: str,
    dyn_cols: Mapping[str, Iterable[str]],
    *,
    group_map: Mapping[tuple[str, str], str] = BLACKBOX_DRIVER_GROUPS,
) -> list[tuple[str, int]]:
    """Return ``(node_type, col_idx)`` pairs mapped to ``group`` (or ``'pumping'`` for pumping groups).

    For any pumping report group in ``PUMPING_REPORT_GROUPS``, these are the facility columns
    whose nodes are split per target well by ``facility_groups_for_well()``.
    """
    pairs: list[tuple[str, int]] = []
    for nt, cols in dyn_cols.items():
        for j, col in enumerate(cols):
            mapped = group_map.get((str(nt), str(col)))
            if mapped == group or (group in PUMPING_REPORT_GROUPS and mapped == PUMPING_MARKER):
                pairs.append((str(nt), j))
    return pairs


def canonical_relation_map(edge_types: Iterable[tuple[str, str, str]]) -> dict[str, list[tuple[str, str, str]]]:
    """Group each forward edge type with its ``rev_`` twin under the canonical relation name."""
    rels: dict[str, list[tuple[str, str, str]]] = {}
    for et in edge_types:
        et_t = (str(et[0]), str(et[1]), str(et[2]))
        rel = et_t[1]
        base = rel[4:] if rel.startswith("rev_") else rel
        rels.setdefault(base, []).append(et_t)
    # Sort edge types within each relation so forward precedes rev_.
    return {
        base: sorted(ets, key=lambda e: (e[1].startswith("rev_"), e))
        for base, ets in sorted(rels.items())
    }


def _target_week_indices(weeks: pd.DatetimeIndex | np.ndarray, target: str | tuple[str, str]) -> tuple[np.ndarray, tuple[str, str]]:
    wks = pd.DatetimeIndex(weeks)
    t_start, t_end = _parse_window(target)
    t_idx = np.where((wks >= t_start) & (wks <= t_end))[0]
    if len(t_idx) == 0:
        raise ValueError(f"No model weeks fall in target window {t_start.date()}..{t_end.date()}")
    return t_idx, (str(t_start.date()), str(t_end.date()))


def _well_stats_for(data: Mapping, well_idx: int) -> tuple[float, float]:
    """Return ``(mu_w, sd_safe_w)`` in metres for model well index ``well_idx``."""
    mu_arr = np.asarray(data["mu"], dtype=np.float64)
    sd_arr = np.asarray(data["sd"], dtype=np.float64)
    mu_w = float(mu_arr[well_idx, 0]) if mu_arr.ndim == 2 else float(mu_arr[well_idx])
    sd_raw = float(sd_arr[well_idx, 0]) if sd_arr.ndim == 2 else float(sd_arr[well_idx])
    return mu_w, max(sd_raw, float(S.SD_FLOOR))


def _resolve_crop_bounds(
    net: nn.Module,
    data: Mapping,
    t_idx: np.ndarray,
    crop_weeks: bool | str,
) -> tuple[int, int]:
    """Return ``(start, stop)`` week slice bounds for exact causal evaluation.

    - ``False`` or ``"none"``: full timeline ``(0, T)``.
    - ``True`` or ``"first_needed"``: matches ``hetero_stgnn.replay`` using ``first_needed_week``.
    - ``"window"``: tight exact causal window ``[max(0, t0 - rf + 1), t1 + 1]`` for ``t_idx``.
    """
    n_weeks = len(data["weeks"])
    rf = int(getattr(net, "receptive_field", 1))
    if crop_weeks is False or crop_weeks == "none":
        return 0, n_weeks
    if crop_weeks is True or crop_weeks == "first_needed":
        start = S.first_needed_week(data, rf)[0] if "head" in data and "split" in data else 0
        if start > int(t_idx[0]):
            start = max(0, int(t_idx[0]) - (rf - 1))
        return int(start), n_weeks
    if crop_weeks == "window":
        start = max(0, int(t_idx[0]) - (rf - 1))
        stop = min(n_weeks, int(t_idx[-1]) + 1)
        return int(start), int(stop)
    raise ValueError(f"crop_weeks must be False, True, 'none', 'first_needed', or 'window'; got {crop_weeks!r}")


def _slice_x_dyn(x_dyn: Mapping[str, np.ndarray | torch.Tensor], start: int, stop: int) -> dict[str, np.ndarray | torch.Tensor]:
    out = {}
    for nt, arr in x_dyn.items():
        if isinstance(arr, torch.Tensor):
            out[nt] = arr[:, start:stop, :].contiguous()
        else:
            out[nt] = np.ascontiguousarray(arr[:, start:stop, :])
    return out


def _dynamic_node_types(net: nn.Module, x_dyn: Mapping) -> tuple[str, ...]:
    if hasattr(net, "node_types") and hasattr(net, "dynamic_dims"):
        return tuple(nt for nt in net.node_types if net.dynamic_dims.get(nt, 0) > 0 and nt in x_dyn)
    return tuple(sorted(x_dyn.keys()))


def _node_codes_for(graph_data, nt: str, n_nodes: int) -> list[str]:
    if graph_data is not None and nt in graph_data.node_types:
        codes = getattr(graph_data[nt], "node_codes", None)
        if codes is not None and len(codes) == n_nodes:
            return [str(c) for c in codes]
    return [f"{nt}:{i}" for i in range(n_nodes)]


# ---------------------------------------------------------------------------
# A2. Average-forcing reference input
# ---------------------------------------------------------------------------

def reference_inputs(
    x_dyn: Mapping[str, np.ndarray | torch.Tensor],
    weeks: pd.DatetimeIndex | np.ndarray,
    train_window: tuple[str | pd.Timestamp, str | pd.Timestamp],
) -> dict[str, np.ndarray]:
    """Compute per-node, per-column training-window ISO-week means in standardised units.

    Matches ``src.explain.contributions.reference_inputs``: uses the same training window and
    merges ISO week 53 into ISO week 52. Any input that is strictly identical at every
    occurrence of each ISO week of the year equals its own reference and therefore receives
    zero Integrated Gradients attribution.
    """
    wks = pd.DatetimeIndex(weeks)
    tr_start, tr_end = pd.Timestamp(train_window[0]), pd.Timestamp(train_window[1])
    train_mask = np.asarray((wks >= tr_start) & (wks <= tr_end), dtype=bool)
    if not train_mask.any():
        raise ValueError(f"No weeks fall inside training window {tr_start.date()}..{tr_end.date()}")

    woy = _iso_week_of_year(wks)  # 1..52, length T
    woy_train = woy[train_mask]
    needed_woys = set(int(w) for w in np.unique(woy))
    present_woys = set(int(w) for w in np.unique(woy_train))
    missing_woys = sorted(needed_woys - present_woys)
    if missing_woys:
        raise ValueError(
            f"Training window {tr_start.date()}..{tr_end.date()} lacks ISO week(s) {missing_woys}"
        )

    woy_masks = {w: (woy_train == w) for w in present_woys}
    woy_idx = woy - 1  # 0..51

    x_ref: dict[str, np.ndarray] = {}
    for nt, raw in x_dyn.items():
        arr = raw.detach().cpu().numpy() if isinstance(raw, torch.Tensor) else np.asarray(raw)
        if arr.ndim != 3:
            raise ValueError(f"x_dyn[{nt!r}] must have shape (N, T, F), got {tuple(arr.shape)}")
        n_nodes, n_weeks, n_feat = arr.shape
        if n_weeks != len(wks):
            raise ValueError(f"x_dyn[{nt!r}] has {n_weeks} weeks, expected {len(wks)}")
        means = np.zeros((n_nodes, 52, n_feat), dtype=np.float64)
        tr_vals = arr[:, train_mask, :].astype(np.float64, copy=False)
        for w, mask in woy_masks.items():
            means[:, w - 1, :] = tr_vals[:, mask, :].mean(axis=1)
        x_ref[nt] = means[:, woy_idx, :].astype(arr.dtype, copy=False)
    return x_ref


# ---------------------------------------------------------------------------
# A3. Integrated Gradients (Captum)
# ---------------------------------------------------------------------------

class _WellWindowTargetWrapper(nn.Module):
    """Captum wrapper exposing ``forward(*batched_x_dyn) -> (B,)`` mean head in metres."""

    def __init__(
        self,
        net: nn.Module,
        graph_data,
        nt_order: tuple[str, ...],
        well_idx: int,
        t_idx_rel: torch.Tensor,
        mu_w: float,
        sd_safe_w: float,
    ):
        super().__init__()
        self.net = net
        self.graph_data = graph_data
        self.nt_order = nt_order
        self.well_idx = int(well_idx)
        self.register_buffer("t_idx_rel", t_idx_rel)
        self.mu_w = float(mu_w)
        self.sd_safe_w = float(sd_safe_w)

    def forward(self, *inputs: torch.Tensor) -> torch.Tensor:
        batch_size = int(inputs[0].shape[0])
        outs = []
        for b in range(batch_size):
            x_dict = {nt: inputs[k][b] for k, nt in enumerate(self.nt_order)}
            y_hat = self.net(x_dict, self.graph_data)  # (N_wells, T_slice)
            mean_m = self.mu_w + self.sd_safe_w * y_hat[self.well_idx, self.t_idx_rel].mean()
            outs.append(mean_m)
        return torch.stack(outs, dim=0)


def integrated_gradients(
    net: nn.Module,
    data: Mapping,
    graph_data,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    *,
    x_ref: Mapping[str, np.ndarray] | None = None,
    train_window: tuple[str | pd.Timestamp, str | pd.Timestamp] | None = None,
    dyn_cols: Mapping[str, Iterable[str]] | None = None,
    n_steps: int = DEFAULT_IG_STEPS,
    method: str = DEFAULT_IG_METHOD,
    internal_batch_size: int = 1,
    device: str | torch.device | None = None,
    crop_weeks: bool | str = False,
    group_map: Mapping[tuple[str, str], str] = BLACKBOX_DRIVER_GROUPS,
    groups_path: str | Path = GROUPS_PATH,
    return_raw: bool = False,
) -> dict:
    """Compute Captum Integrated Gradients for each well's mean simulated head over ``target`` (m).

    Uses ``method="gausslegendre"`` (Captum's default) with ``n_steps=32`` by default.
    Returns a dict with:
    - ``by_group``: DataFrame ``(code_bss, report_group, attr_m)``;
    - ``by_node``: DataFrame ``(code_bss, node_type, node_idx, node_code, report_group, attr_m)``;
    - ``summary``: per-well DataFrame with ``f_input_m``, ``f_reference_m``, ``total_anomaly_m``,
      ``attr_sum_m``, ``completeness_err_m``, ``rel_completeness_err``, ``convergence_delta_m``,
      ``post_window_max_abs``, ``elapsed_s``;
    - ``raw_attributions`` (only when ``return_raw=True``): per-well dict ``nt -> (N, T_slice, F)``.
    """
    if int(n_steps) < 1:
        raise ValueError(f"n_steps must be >= 1, got {n_steps}")

    x_dyn = data["x_dyn"]
    cols_map = infer_dynamic_cols(x_dyn, dyn_cols)
    resolved_map = validate_driver_group_mapping(cols_map, group_map=group_map, groups_path=groups_path)
    all_groups = active_blackbox_groups(cols_map, include_residual=True, group_map=group_map, groups_path=groups_path)

    if x_ref is None:
        if train_window is None:
            raise ValueError("Provide either x_ref or train_window")
        x_ref = reference_inputs(x_dyn, data["weeks"], train_window)

    t_idx, target_str = _target_week_indices(data["weeks"], target)
    start, stop = _resolve_crop_bounds(net, data, t_idx, crop_weeks)
    t_idx_rel = t_idx - start
    t_end_rel = int(t_idx_rel[-1])

    codes = list(data["codes"])
    selected_wells = _filter_wells(codes, wells)
    code_to_idx = {c: i for i, c in enumerate(codes)}

    param = next(net.parameters(), None)
    dev = torch.device(device) if device is not None else (param.device if param is not None else torch.device("cpu"))
    dtype = param.dtype if param is not None and param.is_floating_point() else torch.float32

    net.eval()
    net = net.to(dev)
    gd_dev = S._graph_to_device(graph_data, dev, dtype=dtype) if graph_data is not None else None
    nt_order = _dynamic_node_types(net, x_dyn)

    x_in_dev = S._to_device_dict(_slice_x_dyn(x_dyn, start, stop), dev, dtype=dtype)
    x_ref_dev = S._to_device_dict(_slice_x_dyn(x_ref, start, stop), dev, dtype=dtype)
    in_tuple = tuple(x_in_dev[nt].unsqueeze(0) for nt in nt_order)
    base_tuple = tuple(x_ref_dev[nt].unsqueeze(0) for nt in nt_order)

    t_idx_t = torch.as_tensor(t_idx_rel, dtype=torch.long, device=dev)
    node_codes_by_nt = {
        nt: _node_codes_for(graph_data, nt, int(x_in_dev[nt].shape[0]))
        for nt in nt_order
    }

    needs_facility_split = PUMPING_MARKER in resolved_map.values()
    if needs_facility_split and graph_data is None:
        raise ValueError("graph_data is required to split facility pumping per target well")

    group_rows: list[dict] = []
    node_rows: list[dict] = []
    summary_rows: list[dict] = []
    raw_out: dict[str, dict[str, np.ndarray]] = {}

    for code in selected_wells:
        w_idx = code_to_idx[code]
        g_w_idx = _well_graph_index(net, graph_data, data, w_idx)
        fac_groups = facility_groups_for_well(graph_data, g_w_idx) if needs_facility_split else None
        mu_w, sd_safe_w = _well_stats_for(data, w_idx)
        wrapper = _WellWindowTargetWrapper(
            net, gd_dev, nt_order, w_idx, t_idx_t, mu_w, sd_safe_w
        ).to(dev)
        wrapper.eval()

        t0 = time.perf_counter()
        with torch.no_grad():
            f_in = float(wrapper(*in_tuple).item())
            f_base = float(wrapper(*base_tuple).item())

        ig = IntegratedGradients(wrapper)
        attrs, delta = ig.attribute(
            in_tuple,
            baselines=base_tuple,
            n_steps=int(n_steps),
            method=str(method),
            internal_batch_size=int(internal_batch_size) if internal_batch_size is not None else None,
            return_convergence_delta=True,
        )
        elapsed_s = time.perf_counter() - t0
        conv_delta = float(delta.detach().cpu().reshape(-1)[0].item())

        group_totals = {g: 0.0 for g in all_groups}
        post_max = 0.0
        has_post_weeks = (t_end_rel + 1) < (stop - start)
        well_raw: dict[str, np.ndarray] = {}

        for nt, attr_t in zip(nt_order, attrs):
            arr = attr_t.squeeze(0).detach().cpu().numpy().astype(np.float64)  # (N_nt, T_slice, F)
            if return_raw:
                well_raw[nt] = arr
            if has_post_weeks and arr.size > 0:
                post_max = max(post_max, float(np.abs(arr[:, t_end_rel + 1 :, :]).max()))

            # Group columns of this node type by report group or neutral pumping marker.
            cols = cols_map[nt]
            by_marker_cols: dict[str, list[int]] = {}
            for j, col in enumerate(cols):
                marker = resolved_map[(nt, col)]
                by_marker_cols.setdefault(marker, []).append(j)

            ncodes = node_codes_by_nt[nt]
            for marker, col_idxs in by_marker_cols.items():
                per_node = arr[:, :, col_idxs].sum(axis=(1, 2))  # (N_nt,)
                if marker == PUMPING_MARKER:
                    assert fac_groups is not None
                    if len(fac_groups) != len(per_node):
                        raise ValueError(
                            f"Facility count mismatch: x_dyn['{nt}'] has {len(per_node)} nodes, "
                            f"graph_data has {len(fac_groups)}"
                        )
                    for n_i, val in enumerate(per_node):
                        rg = fac_groups[n_i]
                        fval = float(val)
                        group_totals[rg] += fval
                        node_rows.append(
                            {
                                "code_bss": code,
                                "node_type": nt,
                                "node_idx": int(n_i),
                                "node_code": ncodes[n_i],
                                "report_group": rg,
                                "attr_m": fval,
                            }
                        )
                else:
                    for n_i, val in enumerate(per_node):
                        fval = float(val)
                        group_totals[marker] += fval
                        node_rows.append(
                            {
                                "code_bss": code,
                                "node_type": nt,
                                "node_idx": int(n_i),
                                "node_code": ncodes[n_i],
                                "report_group": marker,
                                "attr_m": fval,
                            }
                        )

        for rg in all_groups:
            group_rows.append({"code_bss": code, "report_group": rg, "attr_m": float(group_totals[rg])})

        total_anom = f_in - f_base
        attr_sum = float(sum(group_totals.values()))
        comp_err = attr_sum - total_anom
        rel_err = abs(comp_err) / max(abs(total_anom), 1e-12)
        summary_rows.append(
            {
                "code_bss": code,
                "f_input_m": f_in,
                "f_reference_m": f_base,
                "total_anomaly_m": total_anom,
                "attr_sum_m": attr_sum,
                "completeness_err_m": comp_err,
                "rel_completeness_err": rel_err,
                "convergence_delta_m": conv_delta,
                "post_window_max_abs": float(post_max) if has_post_weeks else float("nan"),
                "n_steps": int(n_steps),
                "method": str(method),
                "elapsed_s": float(elapsed_s),
            }
        )
        if return_raw:
            raw_out[code] = well_raw

    result = {
        "target": target_str,
        "n_target_weeks": int(len(t_idx)),
        "crop_bounds": (int(start), int(stop)),
        "n_steps": int(n_steps),
        "method": str(method),
        "groups": all_groups,
        "by_group": pd.DataFrame(group_rows),
        "by_node": pd.DataFrame(node_rows),
        "summary": pd.DataFrame(summary_rows),
    }
    if return_raw:
        result["raw_attributions"] = raw_out
    return result


# ---------------------------------------------------------------------------
# A4. Relation occlusion (deterministic)
# ---------------------------------------------------------------------------

def _occlude_graph_relation(graph_data, edge_types_to_remove: Iterable[tuple[str, str, str]]):
    """Return a clone of ``graph_data`` whose edges in ``edge_types_to_remove`` are emptied.

    Emptying ``edge_index`` (rather than deleting the edge type from ``HeteroData``) keeps every
    ``TemporalGraphConv`` layer's self-root transform and bias intact while zeroing all incoming
    messages of the removed relation, matching ``edge_weight * sigmoid(-inf) == 0`` exactly.
    """
    gd = graph_data.clone()
    for et in edge_types_to_remove:
        if et in gd.edge_types:
            ei = gd[et].edge_index
            gd[et].edge_index = ei.new_empty((2, 0))
            if hasattr(gd[et], "edge_attr") and gd[et].edge_attr is not None:
                gd[et].edge_attr = gd[et].edge_attr[:0]
    return gd


def relation_occlusion(
    net: nn.Module,
    data: Mapping,
    graph_data,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    *,
    device: str | torch.device | None = None,
    crop_weeks: bool | str = "window",
) -> pd.DataFrame:
    """Deterministically remove each canonical relation (forward + ``rev_``) and record head shifts.

    Returns a DataFrame with columns ``code_bss, relation, base_head_m, occluded_head_m,
    delta_remove_m, effect_m, n_forward_edges, n_directed_edges`` where:
    - ``delta_remove_m = occluded_head_m - base_head_m`` (counterfactual shift on removal);
    - ``effect_m = base_head_m - occluded_head_m = -delta_remove_m`` (effect attributed to the
      relation's presence, matching the sign convention of ``faithfulness.fidelity``).
    """
    t_idx, _ = _target_week_indices(data["weeks"], target)
    start, stop = _resolve_crop_bounds(net, data, t_idx, crop_weeks)
    t_idx_rel = t_idx - start

    codes = list(data["codes"])
    selected_wells = _filter_wells(codes, wells)
    code_to_idx = {c: i for i, c in enumerate(codes)}

    param = next(net.parameters(), None)
    dev = torch.device(device) if device is not None else (param.device if param is not None else torch.device("cpu"))
    dtype = param.dtype if param is not None and param.is_floating_point() else torch.float32

    net.eval()
    net = net.to(dev)
    gd_dev = S._graph_to_device(graph_data, dev, dtype=dtype)
    x_in_dev = S._to_device_dict(_slice_x_dyn(data["x_dyn"], start, stop), dev, dtype=dtype)

    with torch.no_grad():
        y_base = net(x_in_dev, gd_dev).detach().cpu().numpy().astype(np.float64)

    rel_map = canonical_relation_map(graph_data.edge_types)
    rows: list[dict] = []
    for rel_name, ets in rel_map.items():
        n_fwd = sum(int(graph_data[et].edge_index.shape[1]) for et in ets if not et[1].startswith("rev_"))
        n_dir = sum(int(graph_data[et].edge_index.shape[1]) for et in ets)
        gd_occ = _occlude_graph_relation(gd_dev, ets)
        with torch.no_grad():
            y_occ = net(x_in_dev, gd_occ).detach().cpu().numpy().astype(np.float64)
        for code in selected_wells:
            w_idx = code_to_idx[code]
            mu_w, sd_safe_w = _well_stats_for(data, w_idx)
            h_base = mu_w + sd_safe_w * float(y_base[w_idx, t_idx_rel].mean())
            h_occ = mu_w + sd_safe_w * float(y_occ[w_idx, t_idx_rel].mean())
            delta = h_occ - h_base
            rows.append(
                {
                    "code_bss": code,
                    "relation": rel_name,
                    "base_head_m": h_base,
                    "occluded_head_m": h_occ,
                    "delta_remove_m": delta,
                    "effect_m": -delta,
                    "n_forward_edges": int(n_fwd),
                    "n_directed_edges": int(n_dir),
                }
            )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# A5. GNNExplainer (edge masks via edge-weight scaling, PyG default objective)
# ---------------------------------------------------------------------------

def computation_graph_edge_masks(
    graph_data,
    well_graph_idx: int,
    *,
    n_hops: int = S.N_SPATIAL_LAYERS,
    well_type: str = "well",
) -> dict[tuple[str, str, str], np.ndarray]:
    """Boolean edge masks identifying edges in the target well's ``n_hops``-layer computation graph.

    Traces backward from ``(well_type, well_graph_idx)`` through ``n_hops`` layers of message
    passing (preserving active nodes across layers because every ``HeteroConv`` block has a
    residual skip and ``lin_root`` self-connection).
    """
    active: dict[str, set[int]] = {nt: set() for nt in graph_data.node_types}
    active[well_type].add(int(well_graph_idx))
    used: dict[tuple[str, str, str], np.ndarray] = {
        et: np.zeros(int(graph_data[et].edge_index.shape[1]), dtype=bool)
        for et in graph_data.edge_types
    }
    for _ in range(int(n_hops)):
        next_active = {nt: set(nodes) for nt, nodes in active.items()}
        for et in graph_data.edge_types:
            st, _, dt = et
            dst_set = active.get(dt)
            if not dst_set:
                continue
            ei = graph_data[et].edge_index.detach().cpu().numpy()
            if ei.shape[1] == 0:
                continue
            hit = np.isin(ei[1], list(dst_set))
            if hit.any():
                used[et] |= hit
                next_active[st].update(int(u) for u in np.unique(ei[0, hit]))
        active = next_active
    return used


def _encode_temporal_for_window(
    net: S.HeteroSTGNN,
    x_dyn_dev: Mapping[str, torch.Tensor],
    gd_dev,
    t_idx_rel: np.ndarray,
) -> dict[str, torch.Tensor]:
    """Run the fixed temporal encoders / static projections once and slice to ``t_idx_rel``.

    Because ``HeteroConv`` / ``TemporalGraphConv`` and the decoder operate independently at each
    week with zero temporal mixing, slicing to ``t_idx_rel`` after the temporal encoder gives
    identical outputs and edge-mask gradients at a fraction of the compute.
    """
    t_t = torch.as_tensor(t_idx_rel, dtype=torch.long, device=gd_dev[net.well_type].x.device)
    n_t = int(t_t.numel())
    h0: dict[str, torch.Tensor] = {}
    with torch.no_grad():
        for nt in net.node_types:
            x_stat = gd_dev[nt].x
            if net.dynamic_dims[nt] > 0:
                h_full = net.temporal[nt](x_dyn_dev[nt], x_stat)
                h0[nt] = h_full[:, t_t, :].contiguous()
            else:
                h0[nt] = net.static_proj[nt](x_stat).unsqueeze(1).expand(-1, n_t, -1).contiguous()
    return h0


class HeteroSTGNNEdgeMaskWrapper(nn.Module):
    """Thin wrapper applying sigmoid edge masks to ``HeteroSTGNN``'s spatial ``GraphConv`` weights.

    Why this wrapper multiplies ``edge_weight`` by ``sigmoid(mask)`` directly:
    ``TemporalGraphConv.forward`` uses a 3D sparse-mm path that bypasses PyG's
    ``MessagePassing.propagate()``, so PyG's ``set_hetero_masks`` hooks never reach it. Because
    ``GraphConv`` scales each message by ``edge_weight * x_j``, multiplying ``edge_weight`` by
    ``sigmoid(mask)`` is mathematically identical to PyG's edge masking: all masks at ``+inf``
    (sigmoid 1) reproduce the unmasked output exactly, and setting one relation's masks to
    ``-inf`` (sigmoid 0) reproduces relation occlusion exactly.
    """

    def __init__(
        self,
        net: S.HeteroSTGNN,
        h_init: Mapping[str, torch.Tensor],
        gd_dev,
        well_idx: int,
        mu_w: float,
        sd_safe_w: float,
    ):
        super().__init__()
        self.net = net
        self.h_init = {nt: t.detach() for nt, t in h_init.items()}
        self.gd_dev = gd_dev
        self.well_idx = int(well_idx)
        self.mu_w = float(mu_w)
        self.sd_safe_w = float(sd_safe_w)
        self.edge_index_dict = {et: gd_dev[et].edge_index for et in net.edge_types}
        self.base_edge_weight_dict = {et: S.extract_edge_weight(gd_dev, et).detach() for et in net.edge_types}

    def forward(
        self,
        edge_mask_logits: Mapping[tuple[str, str, str], torch.Tensor] | None = None,
        *,
        apply_sigmoid: bool = True,
    ) -> torch.Tensor:
        """Return scalar mean simulated head (m) for the target well over the cached target weeks."""
        h = self.h_init
        if edge_mask_logits is None:
            ew_dict = self.base_edge_weight_dict
        else:
            ew_dict = {}
            for et in self.net.edge_types:
                base_w = self.base_edge_weight_dict[et]
                m = edge_mask_logits.get(et)
                if m is None:
                    ew_dict[et] = base_w
                else:
                    scale = torch.sigmoid(m) if apply_sigmoid else m
                    ew_dict[et] = base_w * scale.to(dtype=base_w.dtype)

        for layer_idx, conv in enumerate(self.net.convs):
            out = conv(h, self.edge_index_dict, edge_weight_dict=ew_dict) if self.net.edge_types else {}
            norms = self.net.spatial_norms[layer_idx]
            next_h = {}
            for nt in self.net.node_types:
                base = h[nt] + out[nt] if nt in out else h[nt]
                next_h[nt] = self.net.drop(F.relu(norms[nt](base)))
            h = next_h

        well_h = h[self.net.well_type]
        well_stat = self.gd_dev[self.net.well_type].x
        if self.net.well_graph_idx is not None:
            well_h = well_h[self.net.well_graph_idx]
            well_stat = well_stat[self.net.well_graph_idx]
        w_h = well_h[self.well_idx]  # (T_tgt, hidden)
        w_s = well_stat[self.well_idx].unsqueeze(0).expand(w_h.shape[0], -1)
        y_hat = self.net.decoder(torch.cat([w_h, w_s], dim=-1)).squeeze(-1)  # (T_tgt,)
        return self.mu_w + self.sd_safe_w * y_hat.mean()


def gnn_explainer(
    net: S.HeteroSTGNN,
    data: Mapping,
    graph_data,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    *,
    epochs: int = DEFAULT_GNN_EPOCHS,
    lr: float = DEFAULT_GNN_LR,
    seed: int = 0,
    coeffs: Mapping[str, float | str] | None = None,
    device: str | torch.device | None = None,
    crop_weeks: bool | str = "window",
) -> dict:
    """Learn edge-only GNNExplainer masks (Ying et al. 2019) and aggregate by canonical relation.

    Uses PyG's exact default loss coefficients (``PYG_GNNEXPLAINER_COEFFS``), MSE regression
    loss on the target well's mean simulated head (m), and Adam(``lr=0.01``). Aggregates each
    canonical relation (forward + ``rev_`` twin) over the edges that lie in the target well's
    2-hop computation graph.
    """
    if int(epochs) < 1:
        raise ValueError(f"epochs must be >= 1, got {epochs}")
    cfg_coeffs = dict(PYG_GNNEXPLAINER_COEFFS)
    if coeffs is not None:
        cfg_coeffs.update(coeffs)
    edge_size = float(cfg_coeffs["edge_size"])
    edge_ent = float(cfg_coeffs["edge_ent"])
    edge_reduction = str(cfg_coeffs["edge_reduction"])
    eps = float(cfg_coeffs["EPS"])
    reduce_fn = getattr(torch, edge_reduction)

    t_idx, target_str = _target_week_indices(data["weeks"], target)
    start, stop = _resolve_crop_bounds(net, data, t_idx, crop_weeks)
    t_idx_rel = t_idx - start

    codes = list(data["codes"])
    selected_wells = _filter_wells(codes, wells)
    code_to_idx = {c: i for i, c in enumerate(codes)}

    param = next(net.parameters(), None)
    dev = torch.device(device) if device is not None else (param.device if param is not None else torch.device("cpu"))
    dtype = param.dtype if param is not None and param.is_floating_point() else torch.float32

    net.eval()
    net = net.to(dev)
    gd_dev = S._graph_to_device(graph_data, dev, dtype=dtype)
    x_in_dev = S._to_device_dict(_slice_x_dyn(data["x_dyn"], start, stop), dev, dtype=dtype)
    h_init = _encode_temporal_for_window(net, x_in_dev, gd_dev, t_idx_rel)

    rel_map = canonical_relation_map(net.edge_types)
    max_nodes = max(int(gd_dev[nt].x.shape[0]) for nt in net.node_types)
    init_std = nn.init.calculate_gain("relu") * math.sqrt(2.0 / (2 * max(max_nodes, 1)))

    # Freeze model weights while optimising masks so model parameters never accumulate gradients.
    orig_req_grad = [p.requires_grad for p in net.parameters()]
    for p in net.parameters():
        p.requires_grad_(False)

    by_rel_rows: list[dict] = []
    summary_rows: list[dict] = []
    edge_masks_out: dict[str, dict[tuple[str, str, str], np.ndarray]] = {}

    try:
        for w_pos, code in enumerate(selected_wells):
            w_idx = code_to_idx[code]
            g_w_idx = int(net.well_graph_idx[w_idx].item()) if net.well_graph_idx is not None else int(w_idx)
            mu_w, sd_safe_w = _well_stats_for(data, w_idx)

            wrapper = HeteroSTGNNEdgeMaskWrapper(net, h_init, gd_dev, w_idx, mu_w, sd_safe_w)
            with torch.no_grad():
                y_target = wrapper(None).detach()

            comp_masks_np = computation_graph_edge_masks(
                graph_data, g_w_idx, n_hops=net.n_spatial_layers, well_type=net.well_type
            )
            comp_masks_t = {
                et: torch.as_tensor(m, dtype=torch.bool, device=dev)
                for et, m in comp_masks_np.items()
            }

            gen = torch.Generator(device="cpu").manual_seed(int(seed) + w_pos)
            raw_masks: dict[tuple[str, str, str], nn.Parameter] = {}
            opt_params: list[nn.Parameter] = []
            for et in net.edge_types:
                n_e = int(gd_dev[et].edge_index.shape[1])
                init_vals = torch.randn(n_e, generator=gen, dtype=dtype) * init_std
                p_mask = nn.Parameter(init_vals.to(dev))
                raw_masks[et] = p_mask
                if comp_masks_t[et].any():
                    opt_params.append(p_mask)

            t0 = time.perf_counter()
            last_loss = float("nan")
            last_pred = float(y_target.item())
            if opt_params:
                opt = torch.optim.Adam(opt_params, lr=float(lr))
                for _ in range(int(epochs)):
                    opt.zero_grad()
                    y_hat = wrapper(raw_masks, apply_sigmoid=True)
                    loss = F.mse_loss(y_hat, y_target)
                    for et, mask_p in raw_masks.items():
                        hm = comp_masks_t[et]
                        if not hm.any():
                            continue
                        m = mask_p[hm].sigmoid()
                        loss = loss + edge_size * reduce_fn(m)
                        ent = -m * torch.log(m + eps) - (1.0 - m) * torch.log(1.0 - m + eps)
                        loss = loss + edge_ent * ent.mean()
                    loss.backward()
                    opt.step()
                    last_loss = float(loss.detach().cpu().item())
                    last_pred = float(y_hat.detach().cpu().item())
            elapsed_s = time.perf_counter() - t0

            well_edge_masks: dict[tuple[str, str, str], np.ndarray] = {}
            with torch.no_grad():
                for et, mask_p in raw_masks.items():
                    sig = mask_p.sigmoid().detach().cpu().numpy().astype(np.float64)
                    sig = np.where(comp_masks_np[et], sig, 0.0)
                    well_edge_masks[et] = sig
            edge_masks_out[code] = well_edge_masks

            for rel_name, ets in rel_map.items():
                vals_list = []
                n_fwd_2hop = 0
                n_rev_2hop = 0
                for et in ets:
                    hm = comp_masks_np[et]
                    cnt = int(hm.sum())
                    if et[1].startswith("rev_"):
                        n_rev_2hop += cnt
                    else:
                        n_fwd_2hop += cnt
                    if cnt > 0:
                        vals_list.append(well_edge_masks[et][hm])
                n_2hop = n_fwd_2hop + n_rev_2hop
                if vals_list:
                    cat = np.concatenate(vals_list)
                    mean_m = float(cat.mean())
                    max_m = float(cat.max())
                else:
                    mean_m = float("nan")
                    max_m = float("nan")
                by_rel_rows.append(
                    {
                        "code_bss": code,
                        "relation": rel_name,
                        "mean_mask": mean_m,
                        "max_mask": max_m,
                        "n_edges_2hop": int(n_2hop),
                        "n_forward_edges_2hop": int(n_fwd_2hop),
                        "n_rev_edges_2hop": int(n_rev_2hop),
                    }
                )

            summary_rows.append(
                {
                    "code_bss": code,
                    "target_head_m": float(y_target.item()),
                    "final_masked_head_m": last_pred,
                    "final_loss": last_loss,
                    "epochs": int(epochs),
                    "lr": float(lr),
                    "elapsed_s": float(elapsed_s),
                }
            )
    finally:
        for p, req in zip(net.parameters(), orig_req_grad):
            p.requires_grad_(req)

    return {
        "target": target_str,
        "n_target_weeks": int(len(t_idx)),
        "epochs": int(epochs),
        "lr": float(lr),
        "seed": int(seed),
        "coeffs": cfg_coeffs,
        "by_relation": pd.DataFrame(by_rel_rows),
        "summary": pd.DataFrame(summary_rows),
        "edge_masks": edge_masks_out,
    }


# ---------------------------------------------------------------------------
# A6. Input-space interventions & Fidelity+/−
# ---------------------------------------------------------------------------

def _predict_window_means_m(
    net: nn.Module,
    x_dyn: Mapping[str, np.ndarray | torch.Tensor],
    data: Mapping,
    graph_data,
    t_idx: np.ndarray,
    *,
    device: str | torch.device | None = None,
    crop_weeks: bool | str = "window",
) -> np.ndarray:
    """Return ``(N_wells,)`` mean simulated head (m) over ``t_idx`` in ``eval()`` mode."""
    start, stop = _resolve_crop_bounds(net, data, t_idx, crop_weeks)
    t_idx_rel = t_idx - start
    param = next(net.parameters(), None)
    dev = torch.device(device) if device is not None else (param.device if param is not None else torch.device("cpu"))
    dtype = param.dtype if param is not None and param.is_floating_point() else torch.float32

    net.eval()
    net = net.to(dev)
    gd_dev = S._graph_to_device(graph_data, dev, dtype=dtype) if graph_data is not None else None
    x_dev = S._to_device_dict(_slice_x_dyn(x_dyn, start, stop), dev, dtype=dtype)
    with torch.no_grad():
        y_hat = net(x_dev, gd_dev).detach().cpu().numpy().astype(np.float64)
    n_wells = y_hat.shape[0]
    means = np.empty(n_wells, dtype=np.float64)
    for wi in range(n_wells):
        mu_w, sd_safe_w = _well_stats_for(data, wi)
        means[wi] = mu_w + sd_safe_w * float(y_hat[wi, t_idx_rel].mean())
    return means


def intervene_blackbox(
    net: nn.Module,
    data: Mapping,
    graph_data,
    groups_to_replace: str | Iterable[str],
    target: str | tuple[str, str],
    *,
    x_ref: Mapping[str, np.ndarray] | None = None,
    train_window: tuple[str | pd.Timestamp, str | pd.Timestamp] | None = None,
    wells: Iterable[str] | None = None,
    dyn_cols: Mapping[str, Iterable[str]] | None = None,
    base_mean: np.ndarray | None = None,
    device: str | torch.device | None = None,
    crop_weeks: bool | str = "window",
    group_map: Mapping[tuple[str, str], str] = BLACKBOX_DRIVER_GROUPS,
) -> pd.Series:
    """Set ``groups_to_replace`` dynamic inputs to ``x_ref`` over ``[0, target_end]`` and return
    the per-well head shift ``mean(h_intervened) - mean(h_orig)`` (metres).

    Matches ``src.explain.faithfulness.intervene_model``'s sign convention, refuses ``"residual"``
    (calendar terms are not a physical forcing intervention) and ``"pumping"`` (neutral marker),
    and splits pumping groups (``pumping_attributed``, ``pumping_unattributed``,
    ``pumping_indirect``) per target well via ``facility_groups_for_well()`` and
    ``intervene_blackbox_nodes()``.
    """
    items = [groups_to_replace] if isinstance(groups_to_replace, str) else list(groups_to_replace)
    if "residual" in items:
        raise ValueError("residual (calendar terms) cannot be intervened on as a driver group")
    if PUMPING_MARKER in items:
        raise ValueError(
            f"{PUMPING_MARKER!r} is a column-level marker split per target well; "
            f"use one or more of {PUMPING_REPORT_GROUPS}"
        )

    x_dyn = data["x_dyn"]
    cols_map = infer_dynamic_cols(x_dyn, dyn_cols)
    t_idx, _ = _target_week_indices(data["weeks"], target)
    t_end = int(t_idx[-1])
    codes = list(data["codes"])
    selected_wells = _filter_wells(codes, wells)
    code_to_idx = {c: i for i, c in enumerate(codes)}

    if not items:
        return pd.Series(0.0, index=pd.Index(selected_wells, name="code_bss"), name="delta_head_m")

    if x_ref is None:
        if train_window is None:
            raise ValueError("Provide either x_ref or train_window")
        x_ref = reference_inputs(x_dyn, data["weeks"], train_window)

    uses_split = any(
        group_map.get((str(nt), str(col))) == PUMPING_MARKER
        for nt, cols in cols_map.items()
        for col in cols
    )
    pump_groups: set[str] = set()
    non_pump_pairs: list[tuple[str, int]] = []
    for g in items:
        pairs = columns_for_group(g, cols_map, group_map=group_map)
        if not pairs:
            raise ValueError(f"Unknown or inactive black-box report group: {g!r}")
        if uses_split and g in PUMPING_REPORT_GROUPS:
            pump_groups.add(g)
        else:
            non_pump_pairs.extend(pairs)

    non_pump_by_nt: dict[str, set[int]] = {}
    for nt, j in non_pump_pairs:
        non_pump_by_nt.setdefault(nt, set()).add(j)
    all_full_nt = all(len(j_set) == len(cols_map[nt]) for nt, j_set in non_pump_by_nt.items())

    if not pump_groups:
        if all_full_nt:
            nodes = [
                (nt, i)
                for nt in non_pump_by_nt
                for i in range(int(x_dyn[nt].shape[0]))
            ]
            return intervene_blackbox_nodes(
                net,
                data,
                graph_data,
                nodes,
                target,
                x_ref=x_ref,
                wells=selected_wells,
                base_mean=base_mean,
                device=device,
                crop_weeks=crop_weeks,
            )
        x_mod = dict(x_dyn)
        copied: set[str] = set()
        for nt, j in non_pump_pairs:
            if nt not in copied:
                arr = x_dyn[nt]
                x_mod[nt] = (
                    arr.detach().cpu().numpy().copy()
                    if isinstance(arr, torch.Tensor)
                    else np.array(arr, copy=True)
                )
                copied.add(nt)
            x_mod[nt][:, : t_end + 1, j] = x_ref[nt][:, : t_end + 1, j]
        if base_mean is None:
            base_mean = _predict_window_means_m(
                net, x_dyn, data, graph_data, t_idx, device=device, crop_weeks=crop_weeks
            )
        mod_mean = _predict_window_means_m(
            net, x_mod, data, graph_data, t_idx, device=device, crop_weeks=crop_weeks
        )
        delta = pd.Series(mod_mean - base_mean, index=pd.Index(codes, name="code_bss"), name="delta_head_m")
        return delta.loc[selected_wells]

    # Pumping groups depend on each target well's direct edges in graph_data.
    if graph_data is None:
        raise ValueError("graph_data is required to intervene on pumping groups per target well")

    fac_pump_cols = sorted(
        {
            j
            for j, col in enumerate(cols_map.get("facility", ()))
            if group_map.get(("facility", str(col))) == PUMPING_MARKER
        }
    )
    fac_full_cols = len(fac_pump_cols) == len(cols_map.get("facility", ()))

    subsets_to_wells: dict[tuple[int, ...], list[str]] = {}
    for code in selected_wells:
        w_idx = code_to_idx[code]
        g_w_idx = _well_graph_index(net, graph_data, data, w_idx)
        fac_map = facility_groups_for_well(graph_data, g_w_idx)
        fac_subset = tuple(sorted(i for i, grp in fac_map.items() if grp in pump_groups))
        subsets_to_wells.setdefault(fac_subset, []).append(code)

    if base_mean is None:
        has_nonempty = bool(non_pump_by_nt) or any(bool(sub) for sub in subsets_to_wells)
        if has_nonempty:
            base_mean = _predict_window_means_m(
                net, x_dyn, data, graph_data, t_idx, device=device, crop_weeks=crop_weeks
            )

    non_pump_nodes = (
        [(nt, i) for nt in non_pump_by_nt for i in range(int(x_dyn[nt].shape[0]))]
        if all_full_nt
        else []
    )

    out_vals: dict[str, float] = {}
    for fac_subset, grp_wells in subsets_to_wells.items():
        if all_full_nt and fac_full_cols:
            nodes = non_pump_nodes + [("facility", i) for i in fac_subset]
            d_sub = intervene_blackbox_nodes(
                net,
                data,
                graph_data,
                nodes,
                target,
                x_ref=x_ref,
                wells=grp_wells,
                base_mean=base_mean,
                device=device,
                crop_weeks=crop_weeks,
            )
            for code in grp_wells:
                out_vals[code] = float(d_sub.loc[code])
        else:
            if not non_pump_pairs and not fac_subset:
                for code in grp_wells:
                    out_vals[code] = 0.0
                continue
            x_mod = dict(x_dyn)
            copied = set()
            for nt, j in non_pump_pairs:
                if nt not in copied:
                    arr = x_dyn[nt]
                    x_mod[nt] = (
                        arr.detach().cpu().numpy().copy()
                        if isinstance(arr, torch.Tensor)
                        else np.array(arr, copy=True)
                    )
                    copied.add(nt)
                x_mod[nt][:, : t_end + 1, j] = x_ref[nt][:, : t_end + 1, j]
            if fac_subset:
                if "facility" not in copied:
                    arr = x_dyn["facility"]
                    x_mod["facility"] = (
                        arr.detach().cpu().numpy().copy()
                        if isinstance(arr, torch.Tensor)
                        else np.array(arr, copy=True)
                    )
                    copied.add("facility")
                idx_arr = list(fac_subset)
                for j in fac_pump_cols:
                    x_mod["facility"][idx_arr, : t_end + 1, j] = x_ref["facility"][idx_arr, : t_end + 1, j]
            mod_mean = _predict_window_means_m(
                net, x_mod, data, graph_data, t_idx, device=device, crop_weeks=crop_weeks
            )
            assert base_mean is not None
            for code in grp_wells:
                wi = code_to_idx[code]
                out_vals[code] = float(mod_mean[wi] - base_mean[wi])

    return pd.Series(
        [out_vals[c] for c in selected_wells],
        index=pd.Index(selected_wells, name="code_bss"),
        name="delta_head_m",
    )


def intervene_blackbox_nodes(
    net: nn.Module,
    data: Mapping,
    graph_data,
    nodes_to_replace: Iterable[tuple[str, int]],
    target: str | tuple[str, str],
    *,
    x_ref: Mapping[str, np.ndarray] | None = None,
    train_window: tuple[str | pd.Timestamp, str | pd.Timestamp] | None = None,
    wells: Iterable[str] | None = None,
    base_mean: np.ndarray | None = None,
    device: str | torch.device | None = None,
    crop_weeks: bool | str = "window",
) -> pd.Series:
    """Replace all dynamic columns of specific ``(node_type, node_idx)`` nodes with ``x_ref``
    over ``[0, target_end]`` and return ``mean(h_intervened) - mean(h_orig)`` (metres).
    """
    x_dyn = data["x_dyn"]
    t_idx, _ = _target_week_indices(data["weeks"], target)
    t_end = int(t_idx[-1])
    nodes_list = [(str(nt), int(n_idx)) for nt, n_idx in nodes_to_replace]
    selected = _filter_wells(data["codes"], wells) if wells is not None else list(data["codes"])
    if not nodes_list:
        return pd.Series(0.0, index=pd.Index(selected, name="code_bss"), name="delta_head_m")

    if x_ref is None:
        if train_window is None:
            raise ValueError("Provide either x_ref or train_window")
        x_ref = reference_inputs(x_dyn, data["weeks"], train_window)

    x_mod = dict(x_dyn)
    copied: set[str] = set()
    for nt, n_idx in nodes_list:
        if nt not in x_dyn:
            raise ValueError(f"Node type {nt!r} has no dynamic inputs")
        if nt not in copied:
            arr = x_dyn[nt]
            x_mod[nt] = arr.detach().cpu().numpy().copy() if isinstance(arr, torch.Tensor) else np.array(arr, copy=True)
            copied.add(nt)
        x_mod[nt][n_idx, : t_end + 1, :] = x_ref[nt][n_idx, : t_end + 1, :]

    if base_mean is None:
        base_mean = _predict_window_means_m(net, x_dyn, data, graph_data, t_idx, device=device, crop_weeks=crop_weeks)
    mod_mean = _predict_window_means_m(net, x_mod, data, graph_data, t_idx, device=device, crop_weeks=crop_weeks)

    delta = pd.Series(mod_mean - base_mean, index=pd.Index(data["codes"], name="code_bss"), name="delta_head_m")
    if wells is not None:
        delta = delta.loc[selected]
    return delta


class SpatialNodeInterventionCache:
    """Exact temporal-encoding cache for repeated node/group interventions on ``HeteroSTGNN``.

    Because ``TemporalEncoder`` operates independently per node and is strictly causal, replacing
    all dynamic columns of any subset of nodes with ``x_ref`` over ``[0, t_end]`` produces the
    exact same temporal representations at ``t_idx`` as splicing precomputed ``h_ref`` rows into
    ``h_orig`` and running only the spatial ``HeteroConv`` layers and decoder on the target weeks.
    """

    def __init__(
        self,
        net: S.HeteroSTGNN,
        data: Mapping,
        graph_data,
        t_idx: np.ndarray,
        x_ref: Mapping[str, np.ndarray],
        *,
        device: str | torch.device | None = None,
        crop_weeks: bool | str = "window",
    ):
        self.net = net
        self.t_idx = np.asarray(t_idx, dtype=np.int64)
        start, stop = _resolve_crop_bounds(net, data, self.t_idx, crop_weeks)
        t_idx_rel = self.t_idx - start

        param = next(net.parameters(), None)
        dev = (
            torch.device(device)
            if device is not None
            else (param.device if param is not None else torch.device("cpu"))
        )
        dtype = param.dtype if param is not None and param.is_floating_point() else torch.float32
        self.dev = dev
        self.dtype = dtype
        self.x_dyn_types = frozenset(data["x_dyn"].keys())

        net.eval()
        self.net = net.to(dev)
        self.gd_dev = S._graph_to_device(graph_data, dev, dtype=dtype)
        x_in_dev = S._to_device_dict(_slice_x_dyn(data["x_dyn"], start, stop), dev, dtype=dtype)
        x_ref_dev = S._to_device_dict(_slice_x_dyn(x_ref, start, stop), dev, dtype=dtype)

        with torch.no_grad(), torch.autocast(device_type=dev.type, enabled=False):
            self.h_orig = _encode_temporal_for_window(self.net, x_in_dev, self.gd_dev, t_idx_rel)
            self.h_ref = _encode_temporal_for_window(self.net, x_ref_dev, self.gd_dev, t_idx_rel)

        self.edge_index_dict = {et: self.gd_dev[et].edge_index for et in self.net.edge_types}
        self.edge_weight_dict = {et: S.extract_edge_weight(self.gd_dev, et).detach() for et in self.net.edge_types}

        well_stat = self.gd_dev[self.net.well_type].x
        if self.net.well_graph_idx is not None:
            well_stat = well_stat[self.net.well_graph_idx]
        self.stat_exp = well_stat.unsqueeze(1).expand(-1, len(t_idx_rel), -1).contiguous()

        n_wells = len(data["codes"])
        mu_vec = np.empty(n_wells, dtype=np.float64)
        sd_vec = np.empty(n_wells, dtype=np.float64)
        for wi in range(n_wells):
            mu_vec[wi], sd_vec[wi] = _well_stats_for(data, wi)
        self.mu_vec = mu_vec
        self.sd_safe_vec = sd_vec
        self.base_means_m = self._run_spatial(self.h_orig)

    def _run_spatial(self, h_dict: Mapping[str, torch.Tensor]) -> np.ndarray:
        h: Mapping[str, torch.Tensor] = h_dict
        with torch.no_grad(), torch.autocast(device_type=self.dev.type, enabled=False):
            for layer_idx, conv in enumerate(self.net.convs):
                out = (
                    conv(h, self.edge_index_dict, edge_weight_dict=self.edge_weight_dict)
                    if self.net.edge_types
                    else {}
                )
                norms = self.net.spatial_norms[layer_idx]
                next_h = {}
                for nt in self.net.node_types:
                    base = h[nt] + out[nt] if nt in out else h[nt]
                    next_h[nt] = self.net.drop(F.relu(norms[nt](base)))
                h = next_h
            well_h = h[self.net.well_type]
            if self.net.well_graph_idx is not None:
                well_h = well_h[self.net.well_graph_idx]
            y_hat = self.net.decoder(torch.cat([well_h, self.stat_exp], dim=-1)).squeeze(-1)
            y_mean = y_hat.mean(dim=1).detach().cpu().numpy().astype(np.float64)
        return self.mu_vec + self.sd_safe_vec * y_mean

    def predict_means_m(self, nodes_to_replace: Iterable[tuple[str, int]]) -> np.ndarray:
        """Return ``(N_wells,)`` mean simulated heads (m) after replacing ``nodes_to_replace``."""
        by_nt: dict[str, list[int]] = {}
        for nt, n_idx in nodes_to_replace:
            nt_s = str(nt)
            if nt_s not in self.x_dyn_types:
                raise ValueError(f"Node type {nt_s!r} has no dynamic inputs")
            by_nt.setdefault(nt_s, []).append(int(n_idx))
        if not by_nt:
            return self.base_means_m.copy()
        h_mod = dict(self.h_orig)
        for nt_s, idx_list in by_nt.items():
            h_nt = self.h_orig[nt_s].clone()
            idx_t = torch.as_tensor(idx_list, dtype=torch.long, device=self.dev)
            h_nt[idx_t] = self.h_ref[nt_s][idx_t]
            h_mod[nt_s] = h_nt
        return self._run_spatial(h_mod)


def fidelity_blackbox_models(
    seed_models: Mapping[int, nn.Module],
    data: Mapping,
    graph_data,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    *,
    x_ref: Mapping[str, np.ndarray] | None = None,
    train_window: tuple[str | pd.Timestamp, str | pd.Timestamp] | None = None,
    dyn_cols: Mapping[str, Iterable[str]] | None = None,
    n_steps: int = DEFAULT_IG_STEPS,
    method: str = DEFAULT_IG_METHOD,
    internal_batch_size: int = 1,
    device: str | torch.device | None = None,
    crop_weeks: bool | str = "window",
    group_map: Mapping[tuple[str, str], str] = BLACKBOX_DRIVER_GROUPS,
    groups_path: str | Path = GROUPS_PATH,
    ig_by_seed: Mapping[int, dict] | None = None,
    groups: Iterable[str] | None = None,
) -> dict:
    """Compute IG vs input-space intervention fidelity+/− and superposition error across seeds.

    Uses the exact definitions of ``src/explain/faithfulness.py`` (Azzolin et al. 2024,
    arXiv:2406.15156):
    - ``stated_m`` = mean IG attribution over seeds for each ``(code_bss, report_group)``;
    - ``intervened_m`` = ``mean(h_orig) - mean(h_removed) = -delta_remove_m``;
    - ``diff_m`` = ``stated_m - intervened_m`` (non-zero for nonlinear networks: the measurement);
    - ``fidelity_plus_m`` = ``|mean_seed(h_removed(top_group) - h_orig)|``;
    - ``fidelity_minus_m`` = ``|mean_seed(h_keep_only(top_group) - h_orig)|``
      = ``|total_anomaly - anomaly_with_only_top_group_kept|``;
    - ``superposition_max_err_m`` = ``max_seed |sum_g(delta_remove_g) - delta_remove_all|``.

    Pass ``groups`` (e.g. the report groups shared with the hybrid) to restrict the fidelity+/−
    interventions and ``top_group`` selection to a subset of active intervenable groups while
    retaining all IG group sums in ``by_report_group``.
    """
    if not seed_models:
        raise ValueError("seed_models must be non-empty")

    x_dyn = data["x_dyn"]
    cols_map = infer_dynamic_cols(x_dyn, dyn_cols)
    all_interv = active_blackbox_groups(cols_map, include_residual=False, group_map=group_map, groups_path=groups_path)
    all_groups = active_blackbox_groups(cols_map, include_residual=True, group_map=group_map, groups_path=groups_path)
    if groups is None:
        interv_groups = all_interv
    else:
        req = list(dict.fromkeys(str(g) for g in groups))
        bad = [g for g in req if g not in all_interv]
        if bad:
            raise ValueError(f"Unknown or non-intervenable black-box group(s): {bad} (allowed: {all_interv})")
        if not req:
            raise ValueError("groups must be non-empty when provided")
        interv_groups = req

    if x_ref is None:
        if train_window is None:
            raise ValueError("Provide either x_ref or train_window")
        x_ref = reference_inputs(x_dyn, data["weeks"], train_window)

    t_idx, target_str = _target_week_indices(data["weeks"], target)
    selected_wells = _filter_wells(data["codes"], wells)
    selected_seeds = sorted(int(s) for s in seed_models)

    ig_results: dict[int, dict] = {}
    ps_stated_rows: list[dict] = []
    ps_tot_rows: list[dict] = []

    for s in selected_seeds:
        if ig_by_seed is not None and s in ig_by_seed:
            ig_res = ig_by_seed[s]
        else:
            ig_res = integrated_gradients(
                seed_models[s],
                data,
                graph_data,
                target,
                wells=selected_wells,
                x_ref=x_ref,
                dyn_cols=cols_map,
                n_steps=n_steps,
                method=method,
                internal_batch_size=internal_batch_size,
                device=device,
                crop_weeks=crop_weeks,
                group_map=group_map,
                groups_path=groups_path,
            )
        ig_results[s] = ig_res
        for rec in ig_res["by_group"].to_dict(orient="records"):
            ps_stated_rows.append({"seed": s, **rec})
        for rec in ig_res["summary"].to_dict(orient="records"):
            ps_tot_rows.append({"seed": s, "code_bss": rec["code_bss"], "total_stated_m": rec["attr_sum_m"]})

    ps_stated = pd.DataFrame(ps_stated_rows)
    ps_tot = pd.DataFrame(ps_tot_rows)
    stated_stats = (
        ps_stated.groupby(["code_bss", "report_group"], sort=True)["attr_m"]
        .agg(
            stated_m="mean",
            stated_sd_m=lambda col: float(np.std(col.to_numpy(dtype=np.float64), ddof=1))
            if len(col) > 1
            else float("nan"),
        )
        .reset_index()
    )
    if groups is None:
        tot_stated = ps_tot.groupby("code_bss", sort=True)["total_stated_m"].mean().reindex(selected_wells)
    else:
        tot_stated = (
            stated_stats[stated_stats["report_group"].isin(interv_groups)]
            .groupby("code_bss", sort=True)["stated_m"]
            .sum()
            .reindex(selected_wells)
        )

    stated_interv = stated_stats[stated_stats["report_group"].isin(interv_groups)].copy()
    top_group_of: dict[str, str] = {}
    for code in selected_wells:
        sub = stated_interv[stated_interv["code_bss"] == code]
        idx_top = sub["stated_m"].abs().idxmax()
        top_group_of[code] = str(sub.loc[idx_top, "report_group"])

    per_seed_interv: list[dict] = []
    sup_rows: list[dict] = []
    keep_only_by_seed: dict[int, dict[str, pd.Series]] = {}

    for s in selected_seeds:
        net = seed_models[s]
        base_mean = _predict_window_means_m(net, x_dyn, data, graph_data, t_idx, device=device, crop_weeks=crop_weeks)
        rem_deltas: dict[str, pd.Series] = {}
        for rg in interv_groups:
            d_rem = intervene_blackbox(
                net,
                data,
                graph_data,
                rg,
                target,
                x_ref=x_ref,
                wells=selected_wells,
                dyn_cols=cols_map,
                base_mean=base_mean,
                device=device,
                crop_weeks=crop_weeks,
                group_map=group_map,
            )
            rem_deltas[rg] = d_rem
            for code in selected_wells:
                per_seed_interv.append(
                    {
                        "seed": s,
                        "code_bss": code,
                        "report_group": rg,
                        "delta_remove_m": float(d_rem.loc[code]),
                        "intervened_m": float(-d_rem.loc[code]),
                    }
                )

        keep_deltas: dict[str, pd.Series] = {}
        for tg in sorted(set(top_group_of.values())):
            tg_wells = [c for c in selected_wells if top_group_of[c] == tg]
            others = [g for g in interv_groups if g != tg]
            if others:
                keep_deltas[tg] = intervene_blackbox(
                    net,
                    data,
                    graph_data,
                    others,
                    target,
                    x_ref=x_ref,
                    wells=tg_wells,
                    dyn_cols=cols_map,
                    base_mean=base_mean,
                    device=device,
                    crop_weeks=crop_weeks,
                    group_map=group_map,
                )
            else:
                keep_deltas[tg] = pd.Series(0.0, index=pd.Index(tg_wells, name="code_bss"))
        keep_only_by_seed[s] = keep_deltas

        d_all = intervene_blackbox(
            net,
            data,
            graph_data,
            interv_groups,
            target,
            x_ref=x_ref,
            wells=selected_wells,
            dyn_cols=cols_map,
            base_mean=base_mean,
            device=device,
            crop_weeks=crop_weeks,
            group_map=group_map,
        )
        d_sum = sum(rem_deltas.values())
        for code in selected_wells:
            s_val = float(d_sum.loc[code])
            a_val = float(d_all.loc[code])
            sup_rows.append(
                {
                    "seed": s,
                    "code_bss": code,
                    "sum_remove_m": s_val,
                    "all_remove_m": a_val,
                    "total_intervened_m": -a_val,
                    "abs_err_m": abs(s_val - a_val),
                }
            )

    ps_interv = pd.DataFrame(per_seed_interv)
    ps_sup = pd.DataFrame(sup_rows)
    interv_stats = (
        ps_interv.groupby(["code_bss", "report_group"], sort=True)["intervened_m"]
        .agg(
            intervened_m="mean",
            intervened_sd_m=lambda col: float(np.std(col.to_numpy(dtype=np.float64), ddof=1))
            if len(col) > 1
            else float("nan"),
        )
        .reset_index()
    )

    by_rg = stated_stats.merge(interv_stats, on=["code_bss", "report_group"], how="left")
    by_rg["diff_m"] = by_rg["stated_m"] - by_rg["intervened_m"]
    by_rg["abs_diff_m"] = by_rg["diff_m"].abs()
    tot_abs = by_rg["code_bss"].map(tot_stated.abs())
    by_rg["rel_to_total"] = np.where(tot_abs > 0.0, by_rg["diff_m"] / tot_abs, np.nan)
    by_rg["abs_rel_to_total"] = by_rg["rel_to_total"].abs()
    by_rg["n_seeds"] = len(selected_seeds)
    rg_ord = {g: i for i, g in enumerate(all_groups)}
    by_rg["_ord"] = by_rg["report_group"].map(lambda g: rg_ord.get(g, 999))
    by_rg = (
        by_rg.sort_values(["code_bss", "_ord"], kind="mergesort")
        .drop(columns="_ord")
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

    by_rg_idx = by_rg.set_index(["code_bss", "report_group"])
    tot_interv_mean = ps_sup.groupby("code_bss")["total_intervened_m"].mean()
    sup_max_by_well = ps_sup.groupby("code_bss")["abs_err_m"].max()

    well_rows: list[dict] = []
    for code in selected_wells:
        tg = top_group_of[code]
        top_row = by_rg_idx.loc[(code, tg)]
        rem_vals = ps_interv[(ps_interv["code_bss"] == code) & (ps_interv["report_group"] == tg)][
            "delta_remove_m"
        ].to_numpy(dtype=np.float64)
        keep_vals = np.array(
            [float(keep_only_by_seed[s][tg].loc[code]) for s in selected_seeds], dtype=np.float64
        )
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
                "fidelity_plus_m": float(abs(rem_vals.mean())),
                "fidelity_minus_m": float(abs(keep_vals.mean())),
                "superposition_max_err_m": float(sup_max_by_well.loc[code]),
                "n_seeds": len(selected_seeds),
            }
        )
    by_well = pd.DataFrame(well_rows)
    max_sup = float(ps_sup["abs_err_m"].max()) if not ps_sup.empty else 0.0

    return {
        "target": target_str,
        "n_target_weeks": int(len(t_idx)),
        "seeds": selected_seeds,
        "n_seeds": len(selected_seeds),
        "groups": all_groups,
        "intervenable_groups": interv_groups,
        "by_report_group": by_rg,
        "by_well": by_well,
        "superposition": {"max_abs_err_m": max_sup},
        "per_seed": {
            "stated": ps_stated,
            "by_report_group": ps_interv,
            "superposition": ps_sup,
        },
        "ig": ig_results,
    }


def load_blackbox_run(
    run: str | Path,
    seeds: Iterable[int] | str | None = "all",
    *,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    prep: dict | None = None,
    device: str | torch.device | None = None,
) -> dict:
    """Validate and load a saved ``HeteroSTGNN`` run folder and its selected seed checkpoints."""
    run_dir, cfg = validate_blackbox_run(run, dataset=dataset)
    avail = available_ckpt_seeds(run_dir)
    selected_seeds = parse_seeds_arg(seeds, avail)
    if prep is None:
        prep = S.prepare(S.args_from_config(cfg), verbose=False)
    seed_models = {}
    for s in selected_seeds:
        net, _, _ = S.load_seed_model(run_dir, s, prep=prep, device=device)
        seed_models[s] = net
    tr_win = training_window(cfg, dataset=dataset, dataset_dir=dataset_dir)
    return {
        "run_dir": run_dir,
        "config": cfg,
        "prep": prep,
        "data": prep["data"],
        "graph_data": prep["graph_data"],
        "seeds": selected_seeds,
        "seed_models": seed_models,
        "train_window": tr_win,
    }


def explain_run(
    run: str | Path,
    target: str | tuple[str, str],
    wells: Iterable[str] | None = None,
    *,
    seeds: Iterable[int] | str | None = "all",
    n_steps: int = DEFAULT_IG_STEPS,
    method: str = DEFAULT_IG_METHOD,
    run_gnnexplainer: bool = False,
    gnn_epochs: int = DEFAULT_GNN_EPOCHS,
    gnn_lr: float = DEFAULT_GNN_LR,
    device: str | torch.device | None = None,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    train_window: tuple[str, str] | None = None,
    prep: dict | None = None,
    crop_weeks: bool | str = "window",
) -> dict:
    """Run IG, input-space fidelity+/−, relation occlusion, and (optionally) GNNExplainer on a run."""
    loaded = load_blackbox_run(
        run, seeds=seeds, dataset=dataset, dataset_dir=dataset_dir, prep=prep, device=device
    )
    run_dir = loaded["run_dir"]
    data = loaded["data"]
    gd = loaded["graph_data"]
    seed_models = loaded["seed_models"]
    selected_seeds = loaded["seeds"]
    tr_win = _parse_window(train_window) if train_window is not None else loaded["train_window"]
    selected_wells = _filter_wells(data["codes"], wells)
    x_ref = reference_inputs(data["x_dyn"], data["weeks"], tr_win)

    fid = fidelity_blackbox_models(
        seed_models,
        data,
        gd,
        target,
        wells=selected_wells,
        x_ref=x_ref,
        n_steps=n_steps,
        method=method,
        device=device,
        crop_weeks=crop_weeks,
    )

    occ_parts: list[pd.DataFrame] = []
    gnn_parts: list[pd.DataFrame] = []
    long_rows: list[dict] = []

    for s in selected_seeds:
        ig_res = fid["ig"][s]
        delta_map = dict(zip(ig_res["summary"]["code_bss"], ig_res["summary"]["convergence_delta_m"]))
        for rec in ig_res["by_group"].to_dict(orient="records"):
            long_rows.append(
                {
                    "seed": int(s),
                    "code_bss": rec["code_bss"],
                    "method": "ig",
                    "unit_kind": "report_group",
                    "unit": rec["report_group"],
                    "value": float(rec["attr_m"]),
                    "extra_count": float("nan"),
                    "convergence_delta_m": float(delta_map[rec["code_bss"]]),
                }
            )

        ps_i = fid["per_seed"]["by_report_group"]
        for rec in ps_i[ps_i["seed"] == s].to_dict(orient="records"):
            long_rows.append(
                {
                    "seed": int(s),
                    "code_bss": rec["code_bss"],
                    "method": "intervention",
                    "unit_kind": "report_group",
                    "unit": rec["report_group"],
                    "value": float(rec["intervened_m"]),
                    "extra_count": float("nan"),
                    "convergence_delta_m": float("nan"),
                }
            )

        occ_df = relation_occlusion(
            seed_models[s], data, gd, target, wells=selected_wells, device=device, crop_weeks=crop_weeks
        )
        occ_df.insert(0, "seed", int(s))
        occ_parts.append(occ_df)
        for rec in occ_df.to_dict(orient="records"):
            long_rows.append(
                {
                    "seed": int(s),
                    "code_bss": rec["code_bss"],
                    "method": "relation_occlusion",
                    "unit_kind": "relation",
                    "unit": rec["relation"],
                    "value": float(rec["effect_m"]),
                    "extra_count": float(rec["n_directed_edges"]),
                    "convergence_delta_m": float("nan"),
                }
            )

        if run_gnnexplainer:
            gnn_res = gnn_explainer(
                seed_models[s],
                data,
                gd,
                target,
                wells=selected_wells,
                epochs=gnn_epochs,
                lr=gnn_lr,
                seed=int(s),
                device=device,
                crop_weeks=crop_weeks,
            )
            gdf = gnn_res["by_relation"].copy()
            gdf.insert(0, "seed", int(s))
            gnn_parts.append(gdf)
            for rec in gdf.to_dict(orient="records"):
                long_rows.append(
                    {
                        "seed": int(s),
                        "code_bss": rec["code_bss"],
                        "method": "gnnexplainer",
                        "unit_kind": "relation",
                        "unit": rec["relation"],
                        "value": float(rec["mean_mask"]),
                        "extra_count": float(rec["n_edges_2hop"]),
                        "convergence_delta_m": float("nan"),
                    }
                )

    occ_all = pd.concat(occ_parts, ignore_index=True)
    gnn_all = pd.concat(gnn_parts, ignore_index=True) if gnn_parts else None
    table = pd.DataFrame(long_rows)

    ig_summaries = pd.concat(
        [fid["ig"][s]["summary"].assign(seed=int(s)) for s in selected_seeds], ignore_index=True
    )
    summary_json = {
        "run": run_dir.name,
        "dataset": dataset,
        "target": list(fid["target"]),
        "n_target_weeks": fid["n_target_weeks"],
        "reference": {
            "kind": "average_forcing",
            "space": "input",
            "window": [str(tr_win[0].date()), str(tr_win[1].date())],
            "woy_rule": "ISO week, 53 merged into 52",
        },
        "seeds": selected_seeds,
        "ig": {
            "n_steps": int(n_steps),
            "method": str(method),
            "max_rel_completeness_err": float(ig_summaries["rel_completeness_err"].max()),
            "max_abs_completeness_err_m": float(ig_summaries["completeness_err_m"].abs().max()),
        },
        "superposition_max_err_m": fid["superposition"]["max_abs_err_m"],
        "by_well": fid["by_well"].to_dict(orient="records"),
        "gnnexplainer_enabled": bool(run_gnnexplainer),
    }

    return {
        "run_dir": run_dir,
        "target": fid["target"],
        "table": table,
        "fidelity": fid,
        "occlusion": occ_all,
        "gnnexplainer": gnn_all,
        "summary": summary_json,
    }


def format_report(result: dict) -> str:
    """Format an ``explain_run()`` result as plain-text tables for the CLI."""
    s = result["summary"]
    fid = result["fidelity"]
    lines = [
        f"Black-box explanations: {s['run']} (dataset={s['dataset']}, seeds={s['seeds']})",
        (
            f"Target: {s['target'][0]} .. {s['target'][1]} ({s['n_target_weeks']} weeks) | "
            f"IG: {s['ig']['method']} ({s['ig']['n_steps']} steps), "
            f"max rel completeness err = {s['ig']['max_rel_completeness_err']:.2e}"
        ),
        f"Superposition max |sum(single) - all| = {s['superposition_max_err_m']:.4f} m",
        "",
        "Integrated Gradients vs input-space intervention by report group (metres):",
        fid["by_report_group"][
            ["code_bss", "report_group", "stated_m", "intervened_m", "diff_m"]
        ].to_string(index=False),
        f"Note: pumping_indirect = {PUMPING_INDIRECT_LABELS['label_en']} (black-box only; no hybrid counterpart).",
        "",
        "Per-well fidelity summary (metres; Azzolin et al., arXiv:2406.15156):",
        fid["by_well"][
            [
                "code_bss",
                "top_group",
                "total_stated_m",
                "total_intervened_m",
                "fidelity_plus_m",
                "fidelity_minus_m",
                "superposition_max_err_m",
            ]
        ].to_string(index=False),
        "",
        "Relation occlusion (mean effect_m across seeds, metres):",
        (
            result["occlusion"]
            .groupby(["code_bss", "relation"], sort=True)["effect_m"]
            .mean()
            .reset_index()
            .to_string(index=False)
        ),
    ]
    if result["gnnexplainer"] is not None:
        lines.extend(
            [
                "",
                "GNNExplainer (mean 2-hop edge mask across seeds):",
                (
                    result["gnnexplainer"]
                    .groupby(["code_bss", "relation"], sort=True)
                    .agg(mean_mask=("mean_mask", "mean"), n_edges_2hop=("n_edges_2hop", "first"))
                    .reset_index()
                    .to_string(index=False)
                ),
            ]
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# A7. CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Black-box Hetero-STGNN explanations: IG, relation occlusion, GNNExplainer, fidelity+/−."
    )
    ap.add_argument("run", help="Run name under results/<dataset>/ or path to a Hetero-STGNN run folder.")
    ap.add_argument("--target", required=True, help="Inclusive target window 'YYYY-MM-DD:YYYY-MM-DD'.")
    ap.add_argument(
        "--well",
        nargs="+",
        action="extend",
        default=None,
        help="One or more well codes (code_bss) to explain.",
    )
    ap.add_argument("--seeds", default="all", help="Seeds to explain: 'all' or comma-separated list like '0,1'.")
    ap.add_argument("--steps", type=int, default=DEFAULT_IG_STEPS, help=f"IG integration steps (default: {DEFAULT_IG_STEPS}).")
    ap.add_argument(
        "--method",
        default=DEFAULT_IG_METHOD,
        choices=["gausslegendre", "riemann_middle", "riemann_trapezoid"],
        help=f"IG quadrature method (default: {DEFAULT_IG_METHOD}).",
    )
    ap.add_argument("--gnnexplainer", action="store_true", help="Also run edge-mask GNNExplainer.")
    ap.add_argument("--gnn-epochs", type=int, default=DEFAULT_GNN_EPOCHS, help=f"GNNExplainer epochs (default: {DEFAULT_GNN_EPOCHS}).")
    ap.add_argument("--gnn-lr", type=float, default=DEFAULT_GNN_LR, help=f"GNNExplainer learning rate (default: {DEFAULT_GNN_LR}).")
    ap.add_argument("--device", default="cpu", choices=["cpu", "cuda"], help="Compute device (default: cpu).")
    ap.add_argument("--dataset", default=DATASET, help=f"Dataset version (default: {DATASET}).")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    result = explain_run(
        args.run,
        target=args.target,
        wells=args.well,
        seeds=args.seeds,
        n_steps=args.steps,
        method=args.method,
        run_gnnexplainer=args.gnnexplainer,
        gnn_epochs=args.gnn_epochs,
        gnn_lr=args.gnn_lr,
        device=args.device,
        dataset=args.dataset,
    )
    start_s, end_s = result["target"]
    out_parquet = result["run_dir"] / f"explain_blackbox_{start_s}_{end_s}.parquet"
    out_json = result["run_dir"] / f"explain_blackbox_{start_s}_{end_s}.json"
    result["table"].to_parquet(out_parquet, index=False)
    out_json.write_text(json.dumps(result["summary"], indent=2), encoding="utf-8")
    print(format_report(result))
    print(f"\nWrote {out_parquet} and {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
