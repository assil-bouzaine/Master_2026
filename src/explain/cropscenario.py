"""Crop-change scenario engine through the what-if pipeline, written as CQ16 RDF facts (R5.2, CQ16).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.cropscenario \\
        _smoke/hgnn_D millas_orchard_to_vine_20ha --target 2020-06-01:2020-09-30 --lang en

Why this module exists (docs/v5_plan.md R5.2; docs/competency_questions.md §4 CQ16)
-----------------------------------------------------------------------------------
Competency question CQ16 asks which locations have sufficient evidence to simulate a stated
hypothetical crop substitution (for example, replacing 20 ha of deciduous orchard with wine
grapes in the 3 km crop demand zone around one monitoring well over one summer), what forcing
changes arise on the groundwater abstraction and irrigation return-flow pathways separately,
and how modelled groundwater head responses rank under explicit assumptions.

Fixed method implemented by this module
---------------------------------------
1. **Scenario specification:** one ``lulcw:CropDemandZone`` (the 3 km Lambert-93 buffer around
   one monitoring well), a baseline crop class and a distinct alternative crop class from
   ``configs/lu_crop_classes.csv``, a substituted area in hectares (``>= 0``), an inclusive
   period, a declared ``lulcw:RankingMetric`` (``HeadChangeAtWell``, ``HeadChangePerHectare``,
   or ``TotalHeadChange``), and explicit assumptions: the **groundwater share** of the
   substituted parcels' irrigation (one value in ``[0, 1]`` or a list of alternatives), the
   **return-flow fraction** (in ``[0, 1]``), and the **climate case** (observed SAFRAN weather
   of the period). Every assumption either cites a source IRI (``prov:wasDerivedFrom``) or is
   labelled ``lulcw:evidenceKind lulcw:ExpertHypothesis``.
2. **Zone eligibility:** the baseline crop class must occupy at least the substituted area in
   the zone in the period's RPG edition (reusing ``src/dataset/crop_demand.py`` clipped areas
   and edition mapping); otherwise ``lulcw:scenarioEligible`` is ``false`` with the reason in
   words and no ``lulcw:ScenarioResult`` is written. A zone with no groundwater irrigation
   facility (dated ``pumping_weekly.usage == "irrigation"`` inside the 3 km zone with positive
   declared volume) is eligible for the demand calculation, but its abstraction pathway is
   reported empty and never yields a groundwater head change.
3. **Weekly irrigation demand change (LU-3 formula):** reusing ``crop_demand.load_classes``
   and ``crop_demand.kc_weekly`` with the zone well's SAFRAN cell:

       Δd(t) [m³/week] = A_ha × 10 × [max(0, Kc_alt(t)·ETP(t) − rain(t))
                                      − max(0, Kc_base(t)·ETP(t) − rain(t))]

   So the crop scenario and the LU-3 crop-demand index use the exact same Kc calendar and
   deficit formula; when ``A_ha = 0`` or ``Kc_alt = Kc_base``, ``Δd(t) = 0`` identically.
4. **Abstraction change ΔA(t):** ``ΔA(t) = gw_share × Δd(t)``, spread across the zone's
   groundwater irrigation facilities in proportion to their declared irrigation volume in the
   period's calendar year(s), passed to ``src/explain/whatif.py`` as additive per-facility,
   per-week deltas (``deltas_m3``). A facility's weekly volume never goes below 0 m³: any
   negative overshoot is clipped at 0 and the clipped volume is reported.
5. **Return-flow change ΔR(t):** ``ΔR(t) = return_flow_fraction × Δd(t)``, reported strictly
   apart from ``ΔA(t)`` and labelled ``"not simulated: the model has no farm return-flow
   pathway"``. The two pathways are never netted, because lower crop demand reduces both
   abstraction (reducing drawdown) and irrigation return flow (reducing recharge).
6. **Model run and ranking:** every eligible scenario with complete required assumptions runs
   through ``whatif.run_scenario`` (the same ``apply_scenario`` path, every checkpoint seed,
   fixed parameters and centres, exact per-channel additivity). Connected wells are ranked
   within each scenario using the declared ``lulcw:RankingMetric`` and ``whatif`` ranking
   direction (``signed_desc`` or ``abs_desc``):
   - ``HeadChangeAtWell``: modelled median head change at the well (m);
   - ``HeadChangePerHectare``: modelled median head change divided by substituted hectares
     (m/ha; 0 when area is 0);
   - ``TotalHeadChange``: total modelled head change produced over the full substituted area
     (m, as opposed to per-hectare; the sum across connected wells is also reported).
7. **Multiple groundwater shares:** when ``water_source_share`` is given as a list of
   alternative values, one separate ``lulcw:CropChangeScenario`` is built, run, and reported
   side by side for each value, with **no single combined ranking** across shares.
8. **CQ16 RDF facts, SHACL validation, and SPARQL verification:** emits Turtle using only
   terms declared in ``ontology/modules/lulcw-xai.ttl`` and ``lulcw-core.ttl``, validates with
   pySHACL against the CQ16 shapes in ``ontology/shapes/lulcw-shapes.ttl``, and queries with
   ``tests/cq/cq16_scenario.rq`` and ``tests/cq/cq16_status.rq`` over a bounded 1-hop context
   copy (matching ``src/explain/result_graph.py``). Note: ``?potentialAbstractionChangeM3``,
   ``?returnFlowChangeM3``, and ``?pathwayReport`` are computed directly in
   ``cq16_scenario.rq`` from the ``ScenarioAssumption`` nodes rather than stored as extra RDF
   properties. The potential abstraction change is the stated demand change times the stated
   groundwater share, before it is spread over the zone's groundwater facilities. The applied
   change can be smaller because each facility's weekly pumping is clipped at 0 m³, or there
   is no facility pathway. It is reported as ``abstraction_change_applied_m3`` by this module,
   not stored in RDF. ``?returnFlowChangeM3`` is the change implied by the stated return-flow
   fraction and is never simulated.
9. **Pre-Gate-R3 window guard:** refuses any target window or scenario period ending after
   ``2022-04-30`` unless ``allow_test_period=True`` / ``--allow-test-period`` is explicitly
   provided.
"""
from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Iterable, Mapping
import json
import math
from pathlib import Path
import re
import time
from typing import Any
from typing import Literal as TypingLiteral

import numpy as np
import pandas as pd
import pyoxigraph as ox
import rdflib
from rdflib import BNode, Literal, URIRef
from rdflib.namespace import PROV, RDF, RDFS, SKOS, XSD

from src.config import DATASET, INTERIM, ROOT
from src.dataset import crop_demand as CD
from src.explain import result_graph as RG
from src.explain import whatif as W
from src.explain.chains import cached_store
from src.explain.contributions import _dataset_dir, _parse_window, _run_dir, is_hybrid_gnn_config
from src.kg.apply_rules import SHAPES, check
from src.kg.build_kg import D, L, git_version
from src.kg.cq import ask, one
from src.models import hybrid_gnn as H

SCENARIOS_DIR = W.SCENARIOS_DIR
VALIDATION_END = W.VALIDATION_END
VALID_LANGS = W.VALID_LANGS
VALID_RANKINGS = W.VALID_RANKINGS
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")

CQ16_SHAPE_NAMES = (
    "ModelRunShape",
    "CropChangeScenarioShape",
    "CropChangeScenarioAssumptionsShape",
    "ScenarioAssumptionShape",
    "ScenarioEligibilityShape",
    "ScenarioResultShape",
)

RANKING_METRIC_IRI: dict[str, URIRef] = {
    "HeadChangeAtWell": L.HeadChangeAtWell,
    "HeadChangePerHectare": L.HeadChangePerHectare,
    "TotalHeadChange": L.TotalHeadChange,
}

RETURN_FLOW_NOTE: dict[str, str] = {
    "en": "not simulated: the model has no farm return-flow pathway",
    "fr": "non simulé : le modèle ne dispose pas de voie de retour d'irrigation agricole",
}

ALLOCATION_RULE: dict[str, str] = {
    "en": (
        "Groundwater abstraction change ΔA(t) = water_source_share × Δd(t) is spread across the "
        "zone's groundwater irrigation facilities in proportion to their declared irrigation volume "
        "in the period's calendar year(s), clipped at 0 m³/week per facility."
    ),
    "fr": (
        "La variation de prélèvement souterrain ΔA(t) = part_souterraine × Δd(t) est répartie sur "
        "les ouvrages d'irrigation souterraine de la zone au prorata de leur volume d'irrigation "
        "déclaré sur l'année de la période, écrêtée à 0 m³/sem par ouvrage."
    ),
}

CAVEAT: dict[str, str] = {
    "en": (
        "Conditional scenario demonstration under stated assumptions: reports the model's "
        "groundwater abstraction response separately from unsimulated farm return flow; "
        "never a land-use recommendation or a validated real-world intervention effect."
    ),
    "fr": (
        "Démonstration conditionnelle sous hypothèses explicites : présente la réponse modélisée "
        "aux prélèvements souterrains séparément du retour d'irrigation non simulé ; ne constitue "
        "ni une recommandation d'assolement ni un effet réel validé."
    ),
}

_CQ16_SHAPES_CACHE: dict[Path, rdflib.Graph] = {}


# ---------------------------------------------------------------------------
# Scenario loading, validation, and pre-Gate-R3 window guard
# ---------------------------------------------------------------------------

def _parse_assumption_entry(
    raw: Any,
    field: str,
    *,
    allow_list: bool = False,
    min_val: float | None = None,
    max_val: float | None = None,
) -> dict[str, Any] | None:
    """Normalize an assumption spec (None, float, list[float], or dict with value/source)."""
    if raw is None:
        return None
    source: str | None = None
    evidence_kind: str | None = None
    unit: str | None = None
    if isinstance(raw, Mapping):
        if "value" not in raw:
            raise ValueError(f"{field} mapping must contain 'value'")
        val_raw = raw["value"]
        if val_raw is None:
            return None
        source = raw.get("source")
        if source is not None and (not isinstance(source, str) or not source.strip()):
            raise ValueError(f"{field}.source must be a non-empty IRI string or null")
        evidence_kind = raw.get("evidence_kind")
        if evidence_kind is not None and evidence_kind != "ExpertHypothesis":
            raise ValueError(
                f"{field}.evidence_kind must be 'ExpertHypothesis' when set, got {evidence_kind!r}"
            )
        unit = raw.get("unit")
    else:
        val_raw = raw

    def _check_num(x: Any) -> float:
        if isinstance(x, bool) or not isinstance(x, (int, float, np.number)):
            raise ValueError(f"{field} value must be numeric, got {x!r}")
        v = float(x)
        if not math.isfinite(v):
            raise ValueError(f"{field} value must be finite, got {x!r}")
        if min_val is not None and v < min_val:
            raise ValueError(f"{field} value must be >= {min_val}, got {v}")
        if max_val is not None and v > max_val:
            raise ValueError(f"{field} value must be <= {max_val}, got {v}")
        return v

    if isinstance(val_raw, (list, tuple)):
        if not allow_list:
            raise ValueError(f"{field} must be a single number, not a list")
        if not val_raw:
            raise ValueError(f"{field} list must not be empty")
        vals: list[float] = []
        for item in val_raw:
            v = _check_num(item)
            if v not in vals:
                vals.append(v)
        value: Any = vals
    else:
        v = _check_num(val_raw)
        value = [v] if allow_list else v

    if source is None and evidence_kind is None:
        evidence_kind = "ExpertHypothesis"

    return {
        "value": value,
        "source": source,
        "evidence_kind": evidence_kind,
        "unit": unit,
    }


def validate_crop_scenario(
    scenario: Mapping[str, Any],
    *,
    classes: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Validate a crop-change scenario dict and return a normalized copy."""
    if not isinstance(scenario, Mapping):
        raise ValueError(f"Crop scenario must be a mapping, got {type(scenario).__name__}")

    required = (
        "id",
        "title_en",
        "title_fr",
        "zone_well",
        "baseline_crop_class",
        "alternative_crop_class",
        "substituted_area_ha",
        "period",
        "ranking_metric",
        "assumptions",
    )
    missing = [k for k in required if k not in scenario]
    if missing:
        raise ValueError(f"Crop scenario is missing required field(s): {missing}")

    scen_id = scenario["id"]
    if not isinstance(scen_id, str) or not _ID_RE.match(scen_id):
        raise ValueError(f"Crop scenario 'id' must match {_ID_RE.pattern!r}, got {scen_id!r}")
    title_en = str(scenario["title_en"]).strip()
    title_fr = str(scenario["title_fr"]).strip()
    if not title_en or not title_fr:
        raise ValueError("Crop scenario 'title_en' and 'title_fr' must be non-empty strings")

    zone_well = str(scenario["zone_well"]).strip()
    if not zone_well:
        raise ValueError("Crop scenario 'zone_well' must be a non-empty well code_bss")

    cls_df = CD.load_classes() if classes is None else classes
    valid_classes = set(cls_df.index.astype(str))
    base_cls = str(scenario["baseline_crop_class"]).strip()
    alt_cls = str(scenario["alternative_crop_class"]).strip()
    if base_cls not in valid_classes:
        raise ValueError(
            f"Unknown baseline_crop_class {base_cls!r}; valid classes: {sorted(valid_classes)}"
        )
    if alt_cls not in valid_classes:
        raise ValueError(
            f"Unknown alternative_crop_class {alt_cls!r}; valid classes: {sorted(valid_classes)}"
        )
    if base_cls == alt_cls:
        raise ValueError(
            f"baseline_crop_class and alternative_crop_class must differ (both {base_cls!r})"
        )

    area_raw = scenario["substituted_area_ha"]
    if isinstance(area_raw, bool) or not isinstance(area_raw, (int, float, np.number)):
        raise ValueError(f"substituted_area_ha must be numeric, got {area_raw!r}")
    area_ha = float(area_raw)
    if not math.isfinite(area_ha) or area_ha < 0.0:
        raise ValueError(f"substituted_area_ha must be finite and >= 0, got {area_ha!r}")

    period = W._normalize_period(scenario["period"], context="period")

    metric = str(scenario["ranking_metric"]).strip()
    if metric not in RANKING_METRIC_IRI:
        raise ValueError(
            f"Unknown ranking_metric {metric!r}; allowed: {sorted(RANKING_METRIC_IRI)}"
        )

    assump_raw = scenario["assumptions"]
    if not isinstance(assump_raw, Mapping):
        raise ValueError("assumptions must be a mapping")

    ws = _parse_assumption_entry(
        assump_raw.get("water_source_share"),
        "assumptions.water_source_share",
        allow_list=True,
        min_val=0.0,
        max_val=1.0,
    )
    rf = _parse_assumption_entry(
        assump_raw.get("return_flow_fraction"),
        "assumptions.return_flow_fraction",
        allow_list=False,
        min_val=0.0,
        max_val=1.0,
    )

    p_start = pd.Timestamp(period["start"])
    cl_raw = assump_raw.get("climate_case")
    if cl_raw is None:
        cl: dict[str, Any] = {
            "value": float(p_start.year),
            "source": None,  # populated with dataset DataRelease IRI when building RDF
            "evidence_kind": None,
            "unit": "year",
            "label_en": f"Observed SAFRAN weather ({period['start']}..{period['end']})",
            "label_fr": f"Météo SAFRAN observée ({period['start']}..{period['end']})",
        }
    else:
        parsed_cl = _parse_assumption_entry(cl_raw, "assumptions.climate_case", allow_list=False)
        assert parsed_cl is not None
        cl = {
            "value": float(parsed_cl["value"]),
            "source": parsed_cl["source"],
            "evidence_kind": parsed_cl["evidence_kind"] if parsed_cl["source"] is None else None,
            "unit": parsed_cl["unit"] or "year",
            "label_en": (
                str(cl_raw.get("label_en"))
                if isinstance(cl_raw, Mapping) and cl_raw.get("label_en")
                else f"Observed SAFRAN weather ({period['start']}..{period['end']})"
            ),
            "label_fr": (
                str(cl_raw.get("label_fr"))
                if isinstance(cl_raw, Mapping) and cl_raw.get("label_fr")
                else f"Météo SAFRAN observée ({period['start']}..{period['end']})"
            ),
        }

    notes_en = list(assump_raw.get("en") or [])
    notes_fr = list(assump_raw.get("fr") or [])

    return {
        "kind": "crop_change",
        "id": scen_id,
        "title_en": title_en,
        "title_fr": title_fr,
        "zone_well": zone_well,
        "baseline_crop_class": base_cls,
        "alternative_crop_class": alt_cls,
        "substituted_area_ha": area_ha,
        "substituted_area_m2": area_ha * 1e4,
        "period": period,
        "ranking_metric": metric,
        "assumptions": {
            "water_source_share": ws,
            "return_flow_fraction": rf,
            "climate_case": cl,
            "en": [str(x) for x in notes_en],
            "fr": [str(x) for x in notes_fr],
        },
    }


def load_crop_scenario(
    scenario: str | Path | Mapping[str, Any],
    *,
    classes: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Load and validate a crop-change scenario from a dict, path, or ``configs/scenarios/<id>.json``."""
    if isinstance(scenario, Mapping):
        return validate_crop_scenario(scenario, classes=classes)
    raw_path = Path(scenario)
    candidates = [raw_path]
    if not raw_path.is_absolute():
        candidates.append(SCENARIOS_DIR / raw_path)
        if raw_path.suffix != ".json":
            candidates.append(SCENARIOS_DIR / f"{scenario}.json")
    for path in candidates:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            return validate_crop_scenario(data, classes=classes)
    raise FileNotFoundError(
        f"Crop scenario {scenario!r} not found (checked {[str(p) for p in candidates]})"
    )


def list_crop_scenarios(directory: Path = SCENARIOS_DIR) -> list[dict[str, Any]]:
    """Discover and validate all ``kind == 'crop_change'`` JSON files under ``directory``."""
    if not directory.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(directory.glob("*.json")):
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, Mapping) and raw.get("kind") == "crop_change":
            out.append(validate_crop_scenario(raw))
    return out


def check_crop_window_allowed(
    target: str | tuple[str, str] | list[str] | None,
    scenario: Mapping[str, Any],
    *,
    allow_test_period: bool = False,
    validation_end: pd.Timestamp = VALIDATION_END,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Enforce the pre-Gate-R3 cutoff (``2022-04-30``) on both ``target`` and ``scenario['period']``."""
    p_start, p_end = _parse_window((scenario["period"]["start"], scenario["period"]["end"]))
    tgt = (scenario["period"]["start"], scenario["period"]["end"]) if target is None else target
    t_start, t_end = _parse_window(tgt)
    if not allow_test_period:
        if t_start > validation_end or t_end > validation_end:
            raise ValueError(
                f"Target window {t_start.date()}..{t_end.date()} extends past validation end "
                f"{validation_end.date()}; pass allow_test_period=True / --allow-test-period "
                "after Gate R3."
            )
        if p_start > validation_end or p_end > validation_end:
            raise ValueError(
                f"Crop scenario period {p_start.date()}..{p_end.date()} extends past validation "
                f"end {validation_end.date()}; pass allow_test_period=True / --allow-test-period "
                "after Gate R3."
            )
    return t_start, t_end


# ---------------------------------------------------------------------------
# Source tables, eligibility, LU-3 demand change, and facility allocation
# ---------------------------------------------------------------------------

def _load_table(
    name: str,
    tables: Mapping[str, pd.DataFrame] | None,
    *,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    reconstruction: int = 1,
) -> pd.DataFrame:
    if tables is not None and name in tables:
        return tables[name]
    ds_dir = _dataset_dir(dataset=dataset, dataset_dir=dataset_dir)
    if name == "crop_area_3km":
        path = INTERIM / "crop_area_3km.parquet"
        if not path.is_file():
            raise FileNotFoundError(f"Missing clipped crop areas table: {path}")
        return pd.read_parquet(path)
    if name == "forcing_weekly":
        return pd.read_parquet(
            ds_dir / "forcing_weekly.parquet", columns=["cell_id", "week", "ETP", "rain"]
        )
    return W._get_table(
        name, tables, dataset=dataset, dataset_dir=dataset_dir, reconstruction=reconstruction
    )


def assess_eligibility(
    scenario: Mapping[str, Any],
    *,
    classes: pd.DataFrame | None = None,
    zone_radius_m: float = float(CD.BUFFER_M),
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    reconstruction: int = 1,
    tables: Mapping[str, pd.DataFrame] | None = None,
) -> dict[str, Any]:
    """Assess zone eligibility and resolve groundwater irrigation facilities inside the zone.

    Eligibility rule (Method #2):
    - Baseline crop class must occupy at least ``substituted_area_ha`` in the well's 3 km
      ``CropDemandZone`` in the period's RPG edition(s) (``crop_area_3km.parquet`` +
      ``crop_demand.code_to_class`` / ``crop_demand.year_map``); otherwise ineligible.
    - Groundwater facilities inside the 3 km zone whose dated ``pumping_weekly.usage`` is
      ``"irrigation"`` during the period are weighted in proportion to their declared
      irrigation volume in the period's calendar year(s). If none exist (or declared total is
      0), the zone stays eligible for demand calculation, but ``abstraction_pathway_empty`` is
      ``True`` and stated in ``reason_en`` / ``reason_fr``; it never yields a groundwater change.
    """
    cls_df = CD.load_classes() if classes is None else classes
    zone_well = scenario["zone_well"]
    base_cls = scenario["baseline_crop_class"]
    area_ha = float(scenario["substituted_area_ha"])
    p_start = pd.Timestamp(scenario["period"]["start"])
    p_end = pd.Timestamp(scenario["period"]["end"])
    period_years = sorted(set(range(p_start.year, p_end.year + 1)))

    # 1. Baseline crop class area in the period's RPG edition(s).
    areas = _load_table(
        "crop_area_3km", tables, dataset=dataset, dataset_dir=dataset_dir, reconstruction=reconstruction
    )
    avail_editions = sorted(int(y) for y in areas["rpg_year"].dropna().unique())
    if not avail_editions:
        raise ValueError("crop_area_3km table contains no RPG editions")
    ymap = CD.year_map(period_years, avail_editions)
    used_editions = sorted(set(ymap.values()))

    sub_a = areas[(areas["code_bss"] == zone_well) & (areas["rpg_year"].isin(used_editions))].copy()
    if sub_a.empty:
        area_by_edition = {ed: 0.0 for ed in used_editions}
    else:
        sub_a["crop_class"] = CD.code_to_class(
            sub_a["CODE_CULTU"].to_numpy(), sub_a["CODE_GROUP"].to_numpy(), cls_df
        ).to_numpy()
        by_ed = (
            sub_a[sub_a["crop_class"] == base_cls]
            .groupby("rpg_year")["ha"]
            .sum()
            .to_dict()
        )
        area_by_edition = {ed: float(by_ed.get(ed, 0.0)) for ed in used_editions}

    baseline_area_ha = min(area_by_edition.values()) if area_by_edition else 0.0
    ed_str = ", ".join(str(e) for e in used_editions)
    yrs_str = ", ".join(str(y) for y in period_years)

    # 2. Groundwater irrigation facilities inside the 3 km zone and their declared-volume weights.
    pw = _load_table(
        "pumping_weekly", tables, dataset=dataset, dataset_dir=dataset_dir, reconstruction=reconstruction
    )
    pts = _load_table(
        "pumping_points", tables, dataset=dataset, dataset_dir=dataset_dir, reconstruction=reconstruction
    )
    all_gw = set(pts.loc[pts["source"] == "groundwater", "code_ouvrage"].astype(str))
    known_uses = set(pw.loc[pw["code_ouvrage"].isin(all_gw), "usage"].dropna().astype(str).unique())

    if "irrigation" in known_uses:
        irr_facs = W.select_facilities(
            {
                "use": ["irrigation"],
                "within_km_of_well": {"well": zone_well, "radius_km": zone_radius_m / 1000.0},
            },
            period=scenario["period"],
            dataset=dataset,
            dataset_dir=dataset_dir,
            reconstruction=reconstruction,
            tables=tables,
        )
    else:
        irr_facs = []

    fac_weights: dict[str, float] = {}
    fac_declared_year_m3: dict[str, float] = {}
    if irr_facs:
        sub_pw = pw[pw["code_ouvrage"].isin(irr_facs) & (pw["usage"] == "irrigation")].copy()
        wks = pd.to_datetime(sub_pw["week"])
        in_yrs = sub_pw[wks.dt.year.isin(period_years)]
        decl = (
            in_yrs[~in_yrs["imputed"].astype(bool)]
            .groupby("code_ouvrage")["volume_m3"]
            .sum()
            .to_dict()
        )
        pos_decl = {f: float(decl.get(f, 0.0)) for f in irr_facs if float(decl.get(f, 0.0)) > 0.0}
        tot_decl = float(sum(pos_decl.values()))
        if tot_decl > 0.0:
            fac_declared_year_m3 = {f: pos_decl[f] for f in sorted(pos_decl)}
            fac_weights = {f: pos_decl[f] / tot_decl for f in sorted(pos_decl)}
    total_decl_m3 = float(sum(fac_declared_year_m3.values()))
    abstraction_pathway_empty = len(fac_weights) == 0

    # 3. Combine into eligibility decision and plain-language reasons.
    if baseline_area_ha + 1e-9 < area_ha:
        eligible = False
        reason_en = (
            f"baseline crop class '{base_cls}' occupies {baseline_area_ha:.2f} ha in "
            f"{zone_well} ({int(zone_radius_m)} m zone, RPG {ed_str}), less than the requested "
            f"{area_ha:.2f} ha"
        )
        reason_fr = (
            f"la classe de culture de référence « {base_cls} » occupe {baseline_area_ha:.2f} ha "
            f"dans la zone de {int(zone_radius_m)} m autour de {zone_well} (RPG {ed_str}), "
            f"moins que les {area_ha:.2f} ha demandés"
        )
    elif abstraction_pathway_empty:
        eligible = True
        reason_en = (
            f"baseline crop class '{base_cls}' occupies {baseline_area_ha:.2f} ha "
            f"(>= {area_ha:.2f} ha, RPG {ed_str}): eligible for demand calculation, but no "
            f"groundwater irrigation facility with declared irrigation volume lies inside the "
            f"{int(zone_radius_m)} m zone so the abstraction pathway is empty (yields no "
            "groundwater change)"
        )
        reason_fr = (
            f"la classe de référence « {base_cls} » occupe {baseline_area_ha:.2f} ha "
            f"(>= {area_ha:.2f} ha, RPG {ed_str}) : éligible pour le calcul de demande, mais "
            f"aucun ouvrage d'irrigation souterraine déclaré ne se trouve dans la zone de "
            f"{int(zone_radius_m)} m ; la voie de prélèvement est vide (aucune variation "
            "piézométrique)"
        )
    else:
        eligible = True
        reason_en = (
            f"baseline crop class '{base_cls}' occupies {baseline_area_ha:.2f} ha "
            f"(>= {area_ha:.2f} ha, RPG {ed_str}) and {len(fac_weights)} groundwater irrigation "
            f"facilities inside the {int(zone_radius_m)} m zone declare {total_decl_m3:,.0f} m3 "
            f"in {yrs_str}"
        )
        reason_fr = (
            f"la classe de référence « {base_cls} » occupe {baseline_area_ha:.2f} ha "
            f"(>= {area_ha:.2f} ha, RPG {ed_str}) et {len(fac_weights)} ouvrages d'irrigation "
            f"souterraine dans la zone de {int(zone_radius_m)} m déclarent {total_decl_m3:,.0f} m3 "
            f"en {yrs_str}"
        )

    return {
        "zone_well": zone_well,
        "zone_radius_m": float(zone_radius_m),
        "eligible": eligible,
        "reason_en": reason_en,
        "reason_fr": reason_fr,
        "rpg_editions": used_editions,
        "period_years": period_years,
        "baseline_area_by_edition_ha": area_by_edition,
        "baseline_area_ha": float(baseline_area_ha),
        "substituted_area_ha": area_ha,
        "abstraction_pathway_empty": abstraction_pathway_empty,
        "irrigation_facilities_in_zone": sorted(fac_weights.keys()),
        "n_irrigation_facilities": len(fac_weights),
        "facility_declared_year_m3": fac_declared_year_m3,
        "total_declared_irrigation_year_m3": total_decl_m3,
        "facility_weights": fac_weights,
        "allocation_rule": dict(ALLOCATION_RULE),
    }


def compute_demand_change(
    scenario: Mapping[str, Any],
    *,
    classes: pd.DataFrame | None = None,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    tables: Mapping[str, pd.DataFrame] | None = None,
) -> dict[str, Any]:
    """Compute weekly irrigation demand change Δd(t) (m³/week) via LU-3's exact formula.

    Reuses ``crop_demand.load_classes`` and ``crop_demand.kc_weekly`` on the zone well's
    SAFRAN cell:
        Δd(t) = area_ha × 10 × [max(0, Kc_alt(t)·ETP(t) − rain(t))
                                − max(0, Kc_base(t)·ETP(t) − rain(t))]
    """
    cls_df = CD.load_classes() if classes is None else classes
    zone_well = scenario["zone_well"]
    base_cls = scenario["baseline_crop_class"]
    alt_cls = scenario["alternative_crop_class"]
    area_ha = float(scenario["substituted_area_ha"])
    p_start = pd.Timestamp(scenario["period"]["start"])
    p_end = pd.Timestamp(scenario["period"]["end"])

    wells = _load_table("wells", tables, dataset=dataset, dataset_dir=dataset_dir)
    w_row = wells[wells["code_bss"] == zone_well]
    if w_row.empty:
        raise ValueError(f"Unknown zone well {zone_well!r} in wells table")
    cell_id = str(w_row.iloc[0]["cell_id"])

    forcing = _load_table("forcing_weekly", tables, dataset=dataset, dataset_dir=dataset_dir)
    fc = forcing[forcing["cell_id"].astype(str) == cell_id].copy()
    if fc.empty:
        raise ValueError(f"SAFRAN cell {cell_id!r} (well {zone_well}) not found in forcing_weekly")
    fc["week"] = pd.to_datetime(fc["week"])
    fc = fc[(fc["week"] >= p_start) & (fc["week"] <= p_end)].sort_values("week")
    if fc.empty:
        raise ValueError(
            f"No forcing weeks for cell {cell_id!r} inside {p_start.date()}..{p_end.date()}"
        )

    weeks = pd.DatetimeIndex(fc["week"])
    kc = CD.kc_weekly(weeks, cls_df)
    etp = fc["ETP"].to_numpy(dtype=np.float64)
    rain = fc["rain"].to_numpy(dtype=np.float64)
    kc_base = kc[base_cls].to_numpy(dtype=np.float64)
    kc_alt = kc[alt_cls].to_numpy(dtype=np.float64)

    need_base = np.maximum(0.0, kc_base * etp - rain)
    need_alt = np.maximum(0.0, kc_alt * etp - rain)
    d_base = area_ha * 10.0 * need_base
    d_alt = area_ha * 10.0 * need_alt
    delta_d = area_ha * 10.0 * (need_alt - need_base)

    weekly_df = pd.DataFrame(
        {
            "week": weeks,
            "ETP_mm": etp,
            "rain_mm": rain,
            "kc_base": kc_base,
            "kc_alt": kc_alt,
            "need_base_mm": need_base,
            "need_alt_mm": need_alt,
            "demand_base_m3": d_base,
            "demand_alt_m3": d_alt,
            "delta_demand_m3": delta_d,
        }
    )

    return {
        "cell_id": cell_id,
        "n_weeks": int(len(weekly_df)),
        "weekly": weekly_df,
        "total_demand_base_m3": float(d_base.sum()),
        "total_demand_alt_m3": float(d_alt.sum()),
        "total_delta_demand_m3": float(delta_d.sum()),
    }


def build_abstraction_deltas(
    demand_info: Mapping[str, Any],
    eligibility: Mapping[str, Any],
    water_source_share: float,
) -> tuple[dict[str, dict[str, float]], float]:
    """Spread ``ΔA(t) = water_source_share × Δd(t)`` over zone groundwater irrigation facilities.

    Returns ``(deltas_m3, routed_requested_total_m3)`` where ``deltas_m3`` is
    ``{code_ouvrage: {week_iso: delta_m3}}`` ready for ``whatif.py`` additive pumping changes.
    Empty when ``water_source_share == 0``, ``Δd(t) == 0``, or the zone has no groundwater
    irrigation facilities.
    """
    share = float(water_source_share)
    fac_weights: Mapping[str, float] = eligibility["facility_weights"]
    weekly_df: pd.DataFrame = demand_info["weekly"]
    delta_a = share * weekly_df["delta_demand_m3"].to_numpy(dtype=np.float64)

    if eligibility["abstraction_pathway_empty"] or share == 0.0 or float(np.abs(delta_a).max()) == 0.0:
        return {}, 0.0

    wks_iso = [str(pd.Timestamp(w).date()) for w in weekly_df["week"]]
    deltas: dict[str, dict[str, float]] = {}
    for fac, weight in sorted(fac_weights.items()):
        deltas[fac] = {
            wk_iso: float(weight * da) for wk_iso, da in zip(wks_iso, delta_a)
        }
    return deltas, float(delta_a.sum())


def ranking_score(
    delta_head_m: float,
    metric: str,
    substituted_area_ha: float,
) -> float:
    """Compute the numeric ranking score for one connected well under ``lulcw:RankingMetric``.

    - ``HeadChangeAtWell``: modelled median head change at the well (m);
    - ``HeadChangePerHectare``: modelled median head change divided by substituted hectares
      (m/ha; ``0.0`` when substituted area is ``0``);
    - ``TotalHeadChange``: total modelled head change over the substituted area (m; as opposed
      to per-hectare normalisation).
    """
    dh = float(delta_head_m)
    if metric == "HeadChangeAtWell":
        return dh
    if metric == "HeadChangePerHectare":
        return dh / float(substituted_area_ha) if float(substituted_area_ha) > 0.0 else 0.0
    if metric == "TotalHeadChange":
        return dh
    raise ValueError(f"Unknown ranking_metric {metric!r}")


def _rank_by_well(
    by_well: pd.DataFrame,
    metric: str,
    substituted_area_ha: float,
    ranking: str,
) -> pd.DataFrame:
    """Re-rank connected wells within one scenario variant under ``metric`` and ``ranking``."""
    df = by_well.copy()
    df["ranking_metric_cq16"] = metric
    df["ranking_score"] = [
        ranking_score(float(dh), metric, substituted_area_ha) if bool(conn) else float("nan")
        for dh, conn in zip(df["delta_head_median_m"], df["connected"])
    ]
    conn = df[df["connected"]].copy()
    if ranking == "signed_desc":
        conn = conn.sort_values(
            by=["ranking_score", "code_bss"], ascending=[False, True], kind="mergesort"
        )
    else:
        conn["_abs_score"] = conn["ranking_score"].abs()
        conn = conn.sort_values(
            by=["_abs_score", "code_bss"], ascending=[False, True], kind="mergesort"
        ).drop(columns=["_abs_score"])
    conn["rank"] = pd.array(range(1, len(conn) + 1), dtype="Int64")

    unconn = df[~df["connected"]].sort_values(by="code_bss", ascending=True, kind="mergesort").copy()
    unconn["rank"] = pd.array([pd.NA] * len(unconn), dtype="Int64")
    return pd.concat([conn, unconn], ignore_index=True)


def _variant_id(base_id: str, share: float | None, multi: bool) -> str:
    if not multi or share is None:
        return base_id
    pct = f"{share * 100.0:.4g}".replace(".", "p")
    return f"{base_id}_gw{pct}"


def _pathway_report_text(
    missing_assumptions: list[str],
    demand_m3: float | None,
    abstraction_m3: float | None,
    return_flow_m3: float | None,
) -> str:
    """Mirror the exact pathway-report wording of ``tests/cq/cq16_scenario.rq``."""
    if missing_assumptions:
        return "unsupported assumptions: missing " + " ".join(missing_assumptions)
    if demand_m3 is None:
        return "irrigation-demand change assumption not stated"
    assert abstraction_m3 is not None and return_flow_m3 is not None
    if abstraction_m3 < 0 and return_flow_m3 < 0:
        return (
            "opposing pathways: less groundwater abstraction (reduces drawdown) and less "
            "return flow (reduces recharge); net sign undetermined from crop demand alone"
        )
    if abstraction_m3 > 0 and return_flow_m3 > 0:
        return (
            "opposing pathways: more groundwater abstraction (increases drawdown) and more "
            "return flow (increases recharge); net sign undetermined from crop demand alone"
        )
    if abstraction_m3 == 0 and return_flow_m3 == 0:
        return "no forcing change (zero groundwater abstraction change and zero return-flow change)"
    if abstraction_m3 == 0 and return_flow_m3 != 0:
        return "surface-supplied: zero groundwater abstraction change; return-flow pathway only"
    if abstraction_m3 != 0 and return_flow_m3 == 0:
        return "groundwater abstraction pathway only (zero return-flow fraction)"
    return "single active pathway"


# ---------------------------------------------------------------------------
# Engine: run one crop-change scenario (1 or more groundwater-share variants)
# ---------------------------------------------------------------------------

def run_crop_scenario(
    run: str | Path,
    scenario: str | Path | Mapping[str, Any],
    target: str | tuple[str, str] | list[str] | None = None,
    wells: Iterable[str] | None = None,
    seeds: Iterable[int] | str | None = "all",
    *,
    ranking: str = "signed_desc",
    classes: pd.DataFrame | None = None,
    zone_radius_m: float = float(CD.BUFFER_M),
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    allow_test_period: bool = False,
    baseline_prep: dict[str, Any] | None = None,
    tables: Mapping[str, pd.DataFrame] | None = None,
) -> dict[str, Any]:
    """Run a CQ16 crop-change scenario through the what-if engine for every groundwater share.

    - Enforces the pre-Gate-R3 cutoff (``2022-04-30``) on both ``target`` and ``scenario.period``.
    - Assesses zone eligibility and groundwater irrigation facilities inside the 3 km zone.
    - Computes weekly irrigation demand change ``Δd(t)`` (LU-3 formula), return-flow change
      ``ΔR(t)`` (reported separately and unsimulated), and additive facility deltas ``ΔA(f, t)``.
    - Skips the model run (writing 0 ``ScenarioResult``s) when the zone is ineligible or when
      ``WaterSourceShare`` or ``ReturnFlowFraction`` is missing (matching CQ16 SHACL rules).
    - When several groundwater shares are provided, runs one scenario per value side by side
      with **no shared ranking** across shares.
    """
    if ranking not in VALID_RANKINGS:
        raise ValueError(f"ranking must be one of {VALID_RANKINGS}, got {ranking!r}")

    t_total0 = time.perf_counter()
    cls_df = CD.load_classes() if classes is None else classes
    scen = load_crop_scenario(scenario, classes=cls_df)
    t_start, t_end = check_crop_window_allowed(
        target, scen, allow_test_period=allow_test_period
    )
    target_pair = [str(t_start.date()), str(t_end.date())]

    run_dir = _run_dir(run, dataset=dataset)
    cfg_path = run_dir / "config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Missing config.json in {run_dir}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not is_hybrid_gnn_config(cfg):
        raise ValueError(f"{run_dir}: crop scenario engine requires a Hybrid-GNN v2 run")
    if cfg.get("dataset") is not None and cfg["dataset"] != dataset:
        raise ValueError(
            f"{run_dir}: run was saved for dataset {cfg['dataset']!r}, requested {dataset!r}"
        )

    selected_seeds = W._select_seeds(run_dir, seeds)
    reconstruction = int(cfg.get("pumping_reconstruction", 1))
    run_period = _covered_period(run_dir, selected_seeds)
    run_code_version = RG._run_code_version(run_dir)

    eligibility = assess_eligibility(
        scen,
        classes=cls_df,
        zone_radius_m=zone_radius_m,
        dataset=dataset,
        dataset_dir=dataset_dir,
        reconstruction=reconstruction,
        tables=tables,
    )
    demand_info = compute_demand_change(
        scen,
        classes=cls_df,
        dataset=dataset,
        dataset_dir=dataset_dir,
        tables=tables,
    )

    ws_entry = scen["assumptions"]["water_source_share"]
    rf_entry = scen["assumptions"]["return_flow_fraction"]
    cl_entry = scen["assumptions"]["climate_case"]

    missing_assumptions: list[str] = []
    if ws_entry is None:
        missing_assumptions.append("WaterSourceShare")
    if rf_entry is None:
        missing_assumptions.append("ReturnFlowFraction")

    shares: list[float | None] = list(ws_entry["value"]) if ws_entry is not None else [None]
    multi_share = len(shares) > 1
    rf_val: float | None = float(rf_entry["value"]) if rf_entry is not None else None
    delta_d_total = float(demand_info["total_delta_demand_m3"])

    can_simulate = bool(eligibility["eligible"]) and len(missing_assumptions) == 0

    # Prepare baseline once and reuse across all groundwater-share variants.
    base_prep = baseline_prep
    if can_simulate and base_prep is None:
        base_prep = H.prepare(H.args_from_config(cfg), verbose=False)

    variants: list[dict[str, Any]] = []
    for share in shares:
        vid = _variant_id(scen["id"], share, multi_share)
        pot_abs_m3 = float(delta_d_total * share) if share is not None else None
        rf_change_m3 = float(delta_d_total * rf_val) if rf_val is not None else None
        pathway_rep = _pathway_report_text(
            missing_assumptions, delta_d_total, pot_abs_m3, rf_change_m3
        )

        deltas_m3: dict[str, dict[str, float]] = {}
        routed_req_m3 = 0.0
        if share is not None:
            deltas_m3, routed_req_m3 = build_abstraction_deltas(demand_info, eligibility, share)

        variant: dict[str, Any] = {
            "variant_id": vid,
            "water_source_share": share,
            "return_flow_fraction": rf_val,
            "climate_case": cl_entry,
            "missing_assumptions": list(missing_assumptions),
            "eligible": bool(eligibility["eligible"]),
            "abstraction_pathway_empty": bool(eligibility["abstraction_pathway_empty"]),
            "delta_demand_m3": delta_d_total,
            "abstraction_change_potential_m3": pot_abs_m3,
            "abstraction_change_routed_requested_m3": float(routed_req_m3),
            "abstraction_change_applied_m3": 0.0,
            "clipped_m3": 0.0,
            "n_clipped_cells": 0,
            "clipped_by_facility": {},
            "return_flow_change_m3": rf_change_m3,
            "return_flow_note": dict(RETURN_FLOW_NOTE),
            "pathway_report": pathway_rep,
            "ranking_metric": scen["ranking_metric"],
            "ranking_direction": ranking,
            "simulated": False,
            "n_wells_connected": 0,
            "n_wells_total": 0,
            "sum_connected_delta_head_m": 0.0,
            "channel_check": None,
            "by_well": pd.DataFrame(),
            "whatif_result": None,
        }

        if can_simulate:
            assert share is not None and rf_val is not None
            whatif_scen = {
                "id": vid,
                "title_en": f"{scen['title_en']} (GW share={share:.0%})" if multi_share else scen["title_en"],
                "title_fr": f"{scen['title_fr']} (part souterraine={share:.0%})" if multi_share else scen["title_fr"],
                "assumptions": {
                    "en": [
                        f"Crop substitution: {scen['baseline_crop_class']} -> {scen['alternative_crop_class']} "
                        f"over {scen['substituted_area_ha']:.2f} ha in zone {scen['zone_well']}.",
                        f"Water-source groundwater share = {share:.3g}; return-flow fraction = {rf_val:.3g} "
                        f"({RETURN_FLOW_NOTE['en']}).",
                        ALLOCATION_RULE["en"],
                        *scen["assumptions"]["en"],
                    ],
                    "fr": [
                        f"Substitution de culture : {scen['baseline_crop_class']} -> {scen['alternative_crop_class']} "
                        f"sur {scen['substituted_area_ha']:.2f} ha dans la zone {scen['zone_well']}.",
                        f"Part souterraine = {share:.3g} ; fraction de retour = {rf_val:.3g} "
                        f"({RETURN_FLOW_NOTE['fr']}).",
                        ALLOCATION_RULE["fr"],
                        *scen["assumptions"]["fr"],
                    ],
                },
                "changes": [
                    {
                        "stress": "pumping",
                        "deltas_m3": deltas_m3,
                        "period": dict(scen["period"]),
                    }
                ],
            }
            w_res = W.run_scenario(
                run_dir,
                whatif_scen,
                target=tuple(target_pair),
                wells=wells,
                seeds=selected_seeds,
                ranking=ranking,
                dataset=dataset,
                dataset_dir=dataset_dir,
                allow_test_period=allow_test_period,
                baseline_prep=base_prep,
                tables=tables,
            )
            rc0 = w_res["resolved_changes"][0]
            ranked_bw = _rank_by_well(
                w_res["by_well"],
                scen["ranking_metric"],
                scen["substituted_area_ha"],
                ranking,
            )
            conn_bw = ranked_bw[ranked_bw["connected"]]
            variant.update(
                {
                    "simulated": True,
                    "abstraction_change_applied_m3": float(rc0.get("sum_applied_delta_m3", 0.0)),
                    "clipped_m3": float(rc0.get("clipped_m3", 0.0)),
                    "n_clipped_cells": int(rc0.get("n_clipped_cells", 0)),
                    "clipped_by_facility": dict(rc0.get("clipped_by_facility") or {}),
                    "n_wells_connected": int(w_res["n_wells_connected"]),
                    "n_wells_total": int(w_res["n_wells_total"]),
                    "sum_connected_delta_head_m": float(conn_bw["delta_head_median_m"].sum())
                    if not conn_bw.empty
                    else 0.0,
                    "channel_check": w_res["channel_check"],
                    "by_well": ranked_bw,
                    "whatif_result": w_res,
                }
            )
        variants.append(variant)

    # Side-by-side table across variants (no shared cross-variant ranking when multi_share is True).
    parts = []
    for var in variants:
        if not var["by_well"].empty:
            df_v = var["by_well"].copy()
            df_v.insert(0, "variant_id", var["variant_id"])
            df_v.insert(1, "water_source_share", var["water_source_share"])
            df_v.insert(2, "return_flow_fraction", var["return_flow_fraction"])
            parts.append(df_v)
    by_well_all = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(
        columns=[
            "variant_id",
            "water_source_share",
            "return_flow_fraction",
            "rank",
            "code_bss",
            "connected",
            "status",
            "delta_head_median_m",
            "delta_head_min_m",
            "delta_head_max_m",
            "ranking_metric_cq16",
            "ranking_score",
        ]
    )

    return {
        "scenario": scen,
        "eligibility": eligibility,
        "demand": demand_info,
        "missing_assumptions": missing_assumptions,
        "multi_share": multi_share,
        "shared_ranking_withheld": multi_share,
        "variants": variants,
        "by_well": by_well_all,
        "run": cfg.get("run", run_dir.name),
        "run_dir": str(run_dir),
        "run_period": list(run_period),
        "run_code_version": run_code_version,
        "dataset": dataset,
        "arm": cfg.get("arm"),
        "policy": cfg.get("policy") or "main",
        "regime": cfg.get("regime") or "R1",
        "fitting_protocol": _fitting_protocol(cfg),
        "pumping_reconstruction": reconstruction,
        "target": target_pair,
        "seeds": selected_seeds,
        "n_seeds": len(selected_seeds),
        "ranking": ranking,
        "ranking_metric": scen["ranking_metric"],
        "caveat": dict(CAVEAT),
        "return_flow_note": dict(RETURN_FLOW_NOTE),
        "runtime_s": round(time.perf_counter() - t_total0, 4),
        "code_version": git_version(),
    }


def _covered_period(run_dir: Path, seeds: list[int]) -> tuple[str, str]:
    """Return ``(start_date, end_date)`` covered by a run, falling back to ``seed_<k>.parquet``."""
    try:
        return RG._run_covered_period(run_dir)
    except FileNotFoundError:
        for s in seeds:
            p = run_dir / f"seed_{s}.parquet"
            if p.is_file():
                wks = pd.to_datetime(pd.read_parquet(p, columns=["week"])["week"])
                return str(wks.min().date()), str(wks.max().date())
        raise


def _fitting_protocol(cfg: Mapping[str, Any]) -> str:
    stage = cfg.get("stage", "B")
    signs = cfg.get("signs", "gate3")
    ep = cfg.get("epochs")
    ep_b = cfg.get("epochs_b")
    if ep is not None and ep_b is not None:
        return f"stage{stage}_{signs}_ep{ep}+{ep_b}"
    return f"stage{stage}_{signs}"


# ---------------------------------------------------------------------------
# CQ16 RDF serialization, pySHACL validation, bounded SPARQL query & verify
# ---------------------------------------------------------------------------

def cq16_shapes(shapes_path: str | Path = SHAPES) -> rdflib.Graph:
    """Extract the six CQ16 + ModelRun ``sh:NodeShape`` subgraphs from ``lulcw-shapes.ttl``."""
    path = Path(shapes_path).resolve()
    if path in _CQ16_SHAPES_CACHE:
        return _CQ16_SHAPES_CACHE[path]

    full = rdflib.Graph().parse(path)
    sub = rdflib.Graph()
    for prefix, ns in full.namespaces():
        sub.bind(prefix, ns)

    roots = [RG.SHAPES_HEADER, *(RG.LULCWSH[name] for name in CQ16_SHAPE_NAMES)]
    queue: deque = deque(roots)
    visited: set = set(roots)
    while queue:
        node = queue.popleft()
        for s, p, o in full.triples((node, None, None)):
            sub.add((s, p, o))
            if isinstance(o, BNode) and o not in visited:
                visited.add(o)
                queue.append(o)

    _CQ16_SHAPES_CACHE[path] = sub
    return sub


def _resolve_cq16_store_iris(
    store: ox.Store,
    zone_well: str,
    base_crop: str,
    alt_crop: str,
    well_codes: Iterable[str],
    policy: str,
    dataset: str,
    release_iri: str | URIRef | None = None,
) -> dict[str, Any]:
    """Resolve ``zone``, ``baseline_crop``, ``alternative_crop``, ``wells``, ``policy``, ``release`` IRIs."""
    z_rows = list(
        store.query(
            "PREFIX lulcw: <https://w3id.org/lulcw#> "
            "SELECT ?z ?w WHERE { "
            f'?w a lulcw:Piezometer ; lulcw:bssCode "{zone_well}" . '
            "?z a lulcw:CropDemandZone ; lulcw:zoneOf ?w }"
        )
    )
    if not z_rows:
        raise ValueError(
            f"CropDemandZone for well {zone_well!r} not found in the KG store"
        )
    zone_u = URIRef(z_rows[0]["z"].value)

    crop_iris: dict[str, URIRef] = {}
    for cls_name in (base_crop, alt_crop):
        c_rows = list(
            store.query(
                "PREFIX lulcw: <https://w3id.org/lulcw#> "
                "PREFIX skos: <http://www.w3.org/2004/02/skos/core#> "
                f'SELECT ?c WHERE {{ ?c a lulcw:CropClass ; skos:notation "{cls_name}" }}'
            )
        )
        if not c_rows:
            raise ValueError(f"CropClass {cls_name!r} not found in the KG store")
        crop_iris[cls_name] = URIRef(c_rows[0]["c"].value)

    _, policy_u, release_u = RG._resolve_store_iris(
        store, zone_well, policy, dataset, release_iri=release_iri
    )

    well_map: dict[str, URIRef] = {}
    codes_needed = sorted(set(well_codes))
    if codes_needed:
        vals = " ".join(f'"{c}"' for c in codes_needed)
        for row in store.query(
            "PREFIX lulcw: <https://w3id.org/lulcw#> "
            f"SELECT ?b ?w WHERE {{ VALUES ?b {{ {vals} }} ?w a lulcw:Piezometer ; lulcw:bssCode ?b }}"
        ):
            well_map[row["b"].value] = URIRef(row["w"].value)
        missing_w = sorted(set(codes_needed) - set(well_map))
        if missing_w:
            raise ValueError(f"Well(s) not found as lulcw:Piezometer in the store: {missing_w}")

    return {
        "zone": zone_u,
        "baseline_crop": crop_iris[base_crop],
        "alternative_crop": crop_iris[alt_crop],
        "wells": well_map,
        "policy": policy_u,
        "release": release_u,
    }


def build_cq16_graph(
    run_result: Mapping[str, Any],
    *,
    store: ox.Store | None = None,
    iris: Mapping[str, Any] | None = None,
    release_iri: str | URIRef | None = None,
) -> tuple[rdflib.Graph, dict[str, Any]]:
    """Build CQ16 RDF facts for a ``run_crop_scenario`` result using only ``lulcw-xai`` / ``lulcw-core`` terms."""
    scen = run_result["scenario"]
    elig = run_result["eligibility"]

    conn_codes: list[str] = []
    for var in run_result["variants"]:
        bw = var["by_well"]
        if not bw.empty:
            conn_codes.extend(bw.loc[bw["connected"], "code_bss"].astype(str).tolist())

    if iris is None:
        kg = cached_store(run_result["dataset"]) if store is None else store
        resolved_iris = _resolve_cq16_store_iris(
            kg,
            scen["zone_well"],
            scen["baseline_crop_class"],
            scen["alternative_crop_class"],
            conn_codes,
            run_result["policy"],
            run_result["dataset"],
            release_iri=release_iri,
        )
    else:
        resolved_iris = dict(iris)

    zone_u = URIRef(str(resolved_iris["zone"]))
    base_crop_u = URIRef(str(resolved_iris["baseline_crop"]))
    alt_crop_u = URIRef(str(resolved_iris["alternative_crop"]))
    policy_u = URIRef(str(resolved_iris["policy"]))
    release_u = URIRef(str(resolved_iris["release"]))
    well_iris = {str(k): URIRef(str(v)) for k, v in resolved_iris["wells"].items()}

    g = rdflib.Graph()
    g.bind("lulcw", L)
    g.bind("prov", PROV)
    g.bind("rdfs", RDFS)
    g.bind("skos", SKOS)
    g.bind("xsd", XSD)
    add = g.add

    run_slug = RG._slug(run_result["run"])
    run_u = URIRef(f"{D}run/{run_slug}")
    run_start, run_end = str(run_result["run_period"][0])[:10], str(run_result["run_period"][1])[:10]

    # 1. lulcw:ModelRun (referenced by every ScenarioResult via prov:wasGeneratedBy)
    for p, v in (
        (RDF.type, L.ModelRun),
        (L.runIdentifier, Literal(str(run_result["run"]), datatype=XSD.string)),
        (L.usesExportPolicy, policy_u),
        (PROV.used, release_u),
        (L.regime, Literal(str(run_result["regime"]), datatype=XSD.string)),
        (L.pumpingReconstruction, Literal(int(run_result["pumping_reconstruction"]), datatype=XSD.integer)),
        (L.fittingProtocol, Literal(str(run_result["fitting_protocol"]), datatype=XSD.string)),
        (L.startCount, Literal(int(run_result["n_seeds"]), datatype=XSD.integer)),
        (L.periodStart, RG._date_lit(run_start)),
        (L.periodEnd, RG._date_lit(run_end)),
    ):
        add((run_u, p, v))
    if run_result.get("run_code_version"):
        add((run_u, L.codeVersion, Literal(str(run_result["run_code_version"]), datatype=XSD.string)))

    p_start, p_end = scen["period"]["start"], scen["period"]["end"]
    t_start, t_end = run_result["target"][0], run_result["target"][1]
    metric_u = RANKING_METRIC_IRI[scen["ranking_metric"]]
    ws_spec = scen["assumptions"]["water_source_share"]
    rf_spec = scen["assumptions"]["return_flow_fraction"]
    cl_spec = scen["assumptions"]["climate_case"]

    scenario_refs: list[dict[str, Any]] = []

    for var in run_result["variants"]:
        vid = var["variant_id"]
        v_slug = RG._slug(vid)
        sc_u = URIRef(f"{D}scenario/{v_slug}")
        el_u = URIRef(f"{D}scenario-eligibility/{v_slug}")

        # 2. lulcw:CropChangeScenario
        label_en = (
            f"{scen['title_en']} (GW share={var['water_source_share']:.0%})"
            if run_result["multi_share"] and var["water_source_share"] is not None
            else scen["title_en"]
        )
        label_fr = (
            f"{scen['title_fr']} (part souterraine={var['water_source_share']:.0%})"
            if run_result["multi_share"] and var["water_source_share"] is not None
            else scen["title_fr"]
        )
        for p, v in (
            (RDF.type, L.CropChangeScenario),
            (RDFS.label, Literal(label_en, lang="en")),
            (RDFS.label, Literal(label_fr, lang="fr")),
            (L.baselineCropClass, base_crop_u),
            (L.alternativeCropClass, alt_crop_u),
            (L.substitutedAreaM2, RG._dbl(scen["substituted_area_m2"])),
            (L.scenarioZone, zone_u),
            (L.periodStart, RG._date_lit(p_start)),
            (L.periodEnd, RG._date_lit(p_end)),
            (L.rankingMetric, metric_u),
        ):
            add((sc_u, p, v))

        # 3. lulcw:ScenarioEligibility (linked to both zone and this scenario)
        for p, v in (
            (RDF.type, L.ScenarioEligibility),
            (L.scenarioZone, zone_u),
            (L.scenarioOf, sc_u),
            (L.scenarioEligible, Literal(bool(elig["eligible"]), datatype=XSD.boolean)),
            (L.eligibilityReason, Literal(str(elig["reason_en"]), datatype=XSD.string)),
        ):
            add((el_u, p, v))

        # 4. lulcw:ScenarioAssumption nodes
        assump_refs: dict[str, URIRef] = {}

        def _add_assumption(
            suffix: str,
            kind: URIRef,
            value: float,
            unit: str,
            *,
            source: str | URIRef | None = None,
            expert: bool = False,
        ) -> URIRef:
            a_u = URIRef(f"{D}scenario-assumption/{v_slug}/{suffix}")
            for p, v in (
                (RDF.type, L.ScenarioAssumption),
                (L.assumptionKind, kind),
                (L.assumptionValue, RG._dbl(value)),
                (L.assumptionUnit, Literal(unit, datatype=XSD.string)),
            ):
                add((a_u, p, v))
            if source is not None:
                add((a_u, PROV.wasDerivedFrom, URIRef(str(source))))
            if expert or source is None:
                add((a_u, L.evidenceKind, L.ExpertHypothesis))
            add((sc_u, L.hasAssumption, a_u))
            return a_u

        if var["water_source_share"] is not None:
            assump_refs["WaterSourceShare"] = _add_assumption(
                "ws",
                L.WaterSourceShare,
                float(var["water_source_share"]),
                (ws_spec.get("unit") if ws_spec else None) or "dimensionless",
                source=ws_spec.get("source") if ws_spec else None,
                expert=(ws_spec is None or ws_spec.get("source") is None),
            )
        if var["return_flow_fraction"] is not None:
            assump_refs["ReturnFlowFraction"] = _add_assumption(
                "rf",
                L.ReturnFlowFraction,
                float(var["return_flow_fraction"]),
                (rf_spec.get("unit") if rf_spec else None) or "dimensionless",
                source=rf_spec.get("source") if rf_spec else None,
                expert=(rf_spec is None or rf_spec.get("source") is None),
            )
        assump_refs["IrrigationDemandChange"] = _add_assumption(
            "id",
            L.IrrigationDemandChange,
            float(var["delta_demand_m3"]),
            "m3",
            source=release_u,
            expert=False,
        )
        if cl_spec is not None:
            cl_source = cl_spec.get("source") if cl_spec.get("source") is not None else release_u
            assump_refs["ClimateCase"] = _add_assumption(
                "cl",
                L.ClimateCase,
                float(cl_spec["value"]),
                cl_spec.get("unit") or "year",
                source=cl_source,
                expert=False,
            )

        # 5. lulcw:ScenarioResult — one per connected well (only when eligible & complete assumptions)
        res_refs: dict[str, URIRef] = {}
        bw = var["by_well"]
        if var["simulated"] and elig["eligible"] and not var["missing_assumptions"] and not bw.empty:
            conn_df = bw[bw["connected"]]
            for row in conn_df.itertuples(index=False):
                code = str(row.code_bss)
                w_u = well_iris[code]
                r_u = URIRef(f"{D}scenario-result/{v_slug}/{RG._slug(code)}")
                med = float(row.delta_head_median_m)
                lo = min(float(row.delta_head_min_m), med)
                hi = max(float(row.delta_head_max_m), med)
                for p, v in (
                    (RDF.type, L.ScenarioResult),
                    (L.scenarioOf, sc_u),
                    (PROV.wasGeneratedBy, run_u),
                    (L.simulatedAt, w_u),
                    (L.periodStart, RG._date_lit(t_start)),
                    (L.periodEnd, RG._date_lit(t_end)),
                    (L.headChangeM, RG._dbl(med)),
                    (L.headChangeLowM, RG._dbl(lo)),
                    (L.headChangeHighM, RG._dbl(hi)),
                    (L.rankingMetric, metric_u),
                ):
                    add((r_u, p, v))
                if pd.notna(row.rank):
                    add((r_u, L.rank, Literal(int(row.rank), datatype=XSD.integer)))
                res_refs[code] = r_u

        scenario_refs.append(
            {
                "variant_id": vid,
                "scenario": sc_u,
                "eligibility": el_u,
                "assumptions": assump_refs,
                "results": res_refs,
            }
        )

    refs = {
        "run": run_u,
        "zone": zone_u,
        "baseline_crop": base_crop_u,
        "alternative_crop": alt_crop_u,
        "policy": policy_u,
        "release": release_u,
        "wells": well_iris,
        "ranking_metric": metric_u,
        "scenarios": scenario_refs,
    }
    return g, refs


def extract_cq16_context_graph(store: ox.Store, scenario_graph: rdflib.Graph) -> rdflib.Graph:
    """Copy the minimal KG context referenced by ``scenario_graph`` for fast pySHACL validation."""
    ctx = rdflib.Graph()
    nodes: set[URIRef] = set()
    for p in (
        L.scenarioZone,
        L.baselineCropClass,
        L.alternativeCropClass,
        L.simulatedAt,
        L.usesExportPolicy,
        PROV.used,
        PROV.wasDerivedFrom,
    ):
        for o in scenario_graph.objects(None, p):
            if isinstance(o, URIRef):
                nodes.add(o)
    if not nodes:
        return ctx

    preds = (RDF.type, L.zoneOf, L.zoneRadiusM, L.bssCode, SKOS.notation, SKOS.inScheme, RDFS.label)
    pred_values = " ".join(f"<{p}>" for p in preds)
    subj_values = " ".join(f"<{s}>" for s in sorted(nodes))
    q = f"SELECT ?s ?p ?o WHERE {{ VALUES ?s {{ {subj_values} }} VALUES ?p {{ {pred_values} }} ?s ?p ?o }}"
    for row in store.query(q):
        s_u = URIRef(row["s"].value)
        p_u = URIRef(row["p"].value)
        o_t = row["o"]
        if isinstance(o_t, ox.NamedNode):
            o_val: Any = URIRef(o_t.value)
        elif isinstance(o_t, ox.Literal):
            if o_t.language:
                o_val = Literal(o_t.value, lang=o_t.language)
            else:
                o_val = Literal(o_t.value, datatype=URIRef(o_t.datatype.value))
        else:
            continue
        ctx.add((s_u, p_u, o_val))
    return ctx


def validate_cq16_graph(
    scenario_graph: rdflib.Graph,
    *,
    store: ox.Store | None = None,
    context_graph: rdflib.Graph | None = None,
    full_shapes: bool = False,
    onto: rdflib.Graph | None = None,
) -> tuple[bool, rdflib.Graph, dict[str, int]]:
    """Validate CQ16 facts with pySHACL (``src.kg.apply_rules.check``)."""
    if context_graph is None:
        if store is None:
            raise ValueError("Provide either store or context_graph to validate_cq16_graph()")
        context_graph = extract_cq16_context_graph(store, scenario_graph)
    shapes = rdflib.Graph().parse(SHAPES) if full_shapes else cq16_shapes()
    net = RG._cached_ontology() if onto is None else onto
    return check(context_graph + scenario_graph, shapes, net)


def _violations_count(results: Mapping[str, int]) -> int:
    return sum(n for k, n in results.items() if k.startswith("Violation"))


def _warnings_count(results: Mapping[str, int]) -> int:
    return sum(n for k, n in results.items() if k.startswith("Warning"))


def _build_cq16_query_store(
    scenario_graph: rdflib.Graph,
    *,
    base_store: ox.Store | None = None,
    base_graph: rdflib.Graph | None = None,
    include_ontology: bool = True,
    context: TypingLiteral["bounded", "full"] = "bounded",
) -> ox.Store:
    """Copy one hop of referenced base facts for CQ16 (same bounded-context pattern as T116)."""
    return RG._build_query_store(
        scenario_graph,
        base_store=base_store,
        base_graph=base_graph,
        include_ontology=include_ontology,
        context=context,
    )


def query_cq16(
    scenario_graph: rdflib.Graph,
    refs: Mapping[str, Any],
    *,
    base_store: ox.Store | None = None,
    base_graph: rdflib.Graph | None = None,
    query_store: ox.Store | None = None,
    include_ontology: bool = True,
    context: TypingLiteral["bounded", "full"] = "bounded",
) -> dict[str, Any]:
    """Run ``cq16_scenario.rq`` and ``cq16_status.rq`` for every scenario variant in ``refs``."""
    started = time.perf_counter()
    if query_store is None:
        s = _build_cq16_query_store(
            scenario_graph,
            base_store=base_store,
            base_graph=base_graph,
            include_ontology=include_ontology,
            context=context,
        )
        context_ms = (time.perf_counter() - started) * 1000.0
    else:
        s = query_store
        context_ms = 0.0

    started = time.perf_counter()
    by_variant: dict[str, dict[str, Any]] = {}
    all_rows: list[dict[str, Any]] = []
    for sref in refs["scenarios"]:
        vid = sref["variant_id"]
        sc_u = sref["scenario"]
        s_rows = ask(s, "cq16_scenario", scenario=sc_u)
        st_row = one(s, "cq16_status", scenario=sc_u)
        by_variant[vid] = {"scenario_rows": s_rows, "status": st_row}
        all_rows.extend(s_rows)
    query_ms = (time.perf_counter() - started) * 1000.0
    return {
        "scenario_rows": all_rows,
        "by_variant": by_variant,
        "timings_ms": {"context_copy": context_ms, "queries": query_ms},
        "query_store_triples": len(s),
    }


def verify_cq16_matches_pipeline(
    cq_result: Mapping[str, Any],
    run_result: Mapping[str, Any],
    refs: Mapping[str, Any],
    *,
    tol: float = 1e-9,
) -> None:
    """Assert that ``cq16_scenario.rq`` and ``cq16_status.rq`` match the pipeline's numbers."""
    scen = run_result["scenario"]
    elig = run_result["eligibility"]
    well_iris = {str(k): str(v) for k, v in refs["wells"].items()}

    for var, sref in zip(run_result["variants"], refs["scenarios"]):
        vid = var["variant_id"]
        v_cq = cq_result["by_variant"][vid]
        rows = v_cq["scenario_rows"]
        status = v_cq["status"]

        bw = var["by_well"]
        conn_df = bw[bw["connected"]] if (var["simulated"] and not bw.empty) else pd.DataFrame()
        n_exp_res = len(conn_df) if (elig["eligible"] and not var["missing_assumptions"]) else 0

        if n_exp_res == 0:
            assert len(rows) == 1, (vid, len(rows))
            r0 = rows[0]
            assert r0["result"] is None, r0
            rows_to_check = [r0]
        else:
            assert len(rows) == n_exp_res, (vid, len(rows), n_exp_res)
            rows_to_check = rows

        exp_missing = " ".join(var["missing_assumptions"])
        for row in rows_to_check:
            assert row["scenario"] == str(sref["scenario"])
            assert row["zone"] == str(refs["zone"])
            assert row["baselineCrop"] == str(refs["baseline_crop"])
            assert row["alternativeCrop"] == str(refs["alternative_crop"])
            assert math.isclose(
                float(row["substitutedAreaM2"]), float(scen["substituted_area_m2"]), rel_tol=0.0, abs_tol=tol
            )
            assert row["periodStart"] == scen["period"]["start"]
            assert row["periodEnd"] == scen["period"]["end"]
            assert row["rankingMetric"] == str(refs["ranking_metric"])
            assert bool(row["eligible"]) is bool(elig["eligible"])
            assert row["eligibilityReason"] == elig["reason_en"]
            assert row["missingAssumptions"] == exp_missing
            assert math.isclose(
                float(row["demandChangeM3"]), float(var["delta_demand_m3"]), rel_tol=0.0, abs_tol=tol
            )
            if var["water_source_share"] is not None:
                assert math.isclose(
                    float(row["waterSourceShare"]), float(var["water_source_share"]), rel_tol=0.0, abs_tol=tol
                )
                assert math.isclose(
                    float(row["potentialAbstractionChangeM3"]),
                    float(var["abstraction_change_potential_m3"]),
                    rel_tol=0.0,
                    abs_tol=tol,
                )
            else:
                assert row["waterSourceShare"] is None and row["potentialAbstractionChangeM3"] is None
            if var["return_flow_fraction"] is not None:
                assert math.isclose(
                    float(row["returnFlowFraction"]), float(var["return_flow_fraction"]), rel_tol=0.0, abs_tol=tol
                )
                assert math.isclose(
                    float(row["returnFlowChangeM3"]),
                    float(var["return_flow_change_m3"]),
                    rel_tol=0.0,
                    abs_tol=tol,
                )
            else:
                assert row["returnFlowFraction"] is None and row["returnFlowChangeM3"] is None
            assert row["pathwayReport"] == var["pathway_report"], (
                row["pathwayReport"], var["pathway_report"]
            )

        n_ambig = 0
        if n_exp_res > 0:
            got_by_well = {row["well"]: row for row in rows}
            for pipe_row in conn_df.itertuples(index=False):
                code = str(pipe_row.code_bss)
                w_iri = well_iris[code]
                assert w_iri in got_by_well, (vid, code, w_iri)
                q_row = got_by_well[w_iri]
                med = float(pipe_row.delta_head_median_m)
                lo = min(float(pipe_row.delta_head_min_m), med)
                hi = max(float(pipe_row.delta_head_max_m), med)
                assert q_row["run"] == str(refs["run"])
                assert math.isclose(float(q_row["headChangeM"]), med, rel_tol=0.0, abs_tol=tol)
                assert math.isclose(float(q_row["headChangeLowM"]), lo, rel_tol=0.0, abs_tol=tol)
                assert math.isclose(float(q_row["headChangeHighM"]), hi, rel_tol=0.0, abs_tol=tol)
                assert int(q_row["rank"]) == int(pipe_row.rank)
                if lo < 0.0 and hi > 0.0:
                    n_ambig += 1

        # Verify cq16_status.rq
        if not elig["eligible"]:
            exp_status = "not_applicable"
        elif var["missing_assumptions"]:
            exp_status = "unknown"
        elif n_exp_res == 0 or n_ambig > 0:
            exp_status = "partial"
        else:
            exp_status = "supported"

        assert status["status"] == exp_status, (vid, status, exp_status)
        assert bool(status["eligible"]) is bool(elig["eligible"])
        assert status["missingAssumptions"] == exp_missing
        assert int(status["resultCount"]) == n_exp_res


# ---------------------------------------------------------------------------
# Output persistence, reporting, and CLI
# ---------------------------------------------------------------------------

def output_paths(
    run_result: Mapping[str, Any],
    out_dir: str | Path | None = None,
) -> tuple[Path, Path, Path]:
    """Return ``(parquet_path, json_path, ttl_path)`` next to the what-if outputs."""
    folder = Path(out_dir) if out_dir is not None else Path(run_result["run_dir"])
    scen_id = run_result["scenario"]["id"]
    start, end = run_result["target"]
    stem = f"cropscenario_{scen_id}_{start}_{end}"
    return folder / f"{stem}.parquet", folder / f"{stem}.json", folder / f"{stem}.ttl"


def write_outputs(
    run_result: Mapping[str, Any],
    *,
    scenario_graph: rdflib.Graph | None = None,
    refs: Mapping[str, Any] | None = None,
    out_dir: str | Path | None = None,
    store: ox.Store | None = None,
    validate: bool = True,
    verify_cq16: bool = False,
) -> tuple[Path, Path, Path, dict[str, Any]]:
    """Write ``.parquet``, ``.json``, and CQ16 ``.ttl`` files, optionally validating & verifying."""
    kg = store
    if scenario_graph is None or refs is None:
        if kg is None:
            kg = cached_store(run_result["dataset"])
        scenario_graph, refs = build_cq16_graph(run_result, store=kg)

    val_summary: dict[str, Any] = {
        "triples": len(scenario_graph),
        "conforms": None,
        "violations": 0,
        "warnings": 0,
        "shacl_results": None,
        "cq16": None,
    }
    if validate:
        if kg is None:
            kg = cached_store(run_result["dataset"])
        conforms, _, sh_res = validate_cq16_graph(scenario_graph, store=kg)
        n_viol = _violations_count(sh_res)
        n_warn = _warnings_count(sh_res)
        val_summary["conforms"] = bool(conforms)
        val_summary["violations"] = n_viol
        val_summary["warnings"] = n_warn
        val_summary["shacl_results"] = sh_res
        if not conforms or n_viol > 0:
            raise ValueError(f"CQ16 SHACL validation failed ({n_viol} violation(s)): {sh_res}")
    if verify_cq16:
        if kg is None:
            kg = cached_store(run_result["dataset"])
        cq_res = query_cq16(scenario_graph, refs, base_store=kg)
        verify_cq16_matches_pipeline(cq_res, run_result, refs)
        val_summary["cq16"] = {
            "timings_ms": cq_res["timings_ms"],
            "query_store_triples": cq_res["query_store_triples"],
            "statuses": {k: v["status"] for k, v in cq_res["by_variant"].items()},
        }

    pq_path, json_path, ttl_path = output_paths(run_result, out_dir=out_dir)
    pq_path.parent.mkdir(parents=True, exist_ok=True)
    run_result["by_well"].to_parquet(pq_path, index=False)

    ttl_text = RG.serialize_turtle(scenario_graph)
    ttl_path.write_text(ttl_text, encoding="utf-8")

    variants_meta = []
    for var in run_result["variants"]:
        variants_meta.append(
            {
                "variant_id": var["variant_id"],
                "water_source_share": var["water_source_share"],
                "return_flow_fraction": var["return_flow_fraction"],
                "missing_assumptions": var["missing_assumptions"],
                "eligible": var["eligible"],
                "abstraction_pathway_empty": var["abstraction_pathway_empty"],
                "delta_demand_m3": var["delta_demand_m3"],
                "abstraction_change_potential_m3": var["abstraction_change_potential_m3"],
                "abstraction_change_routed_requested_m3": var["abstraction_change_routed_requested_m3"],
                "abstraction_change_applied_m3": var["abstraction_change_applied_m3"],
                "clipped_m3": var["clipped_m3"],
                "n_clipped_cells": var["n_clipped_cells"],
                "clipped_by_facility": var["clipped_by_facility"],
                "return_flow_change_m3": var["return_flow_change_m3"],
                "return_flow_note": var["return_flow_note"],
                "pathway_report": var["pathway_report"],
                "ranking_metric": var["ranking_metric"],
                "ranking_direction": var["ranking_direction"],
                "simulated": var["simulated"],
                "n_wells_connected": var["n_wells_connected"],
                "n_wells_total": var["n_wells_total"],
                "sum_connected_delta_head_m": var["sum_connected_delta_head_m"],
                "channel_check": var["channel_check"],
            }
        )

    meta = {
        "scenario": run_result["scenario"],
        "eligibility": run_result["eligibility"],
        "demand": {
            "cell_id": run_result["demand"]["cell_id"],
            "n_weeks": run_result["demand"]["n_weeks"],
            "total_demand_base_m3": run_result["demand"]["total_demand_base_m3"],
            "total_demand_alt_m3": run_result["demand"]["total_demand_alt_m3"],
            "total_delta_demand_m3": run_result["demand"]["total_delta_demand_m3"],
        },
        "missing_assumptions": run_result["missing_assumptions"],
        "multi_share": run_result["multi_share"],
        "shared_ranking_withheld": run_result["shared_ranking_withheld"],
        "variants": variants_meta,
        "run": {
            "name": run_result["run"],
            "dir": run_result["run_dir"],
            "dataset": run_result["dataset"],
            "arm": run_result["arm"],
            "policy": run_result["policy"],
            "regime": run_result["regime"],
            "pumping_reconstruction": run_result["pumping_reconstruction"],
            "fitting_protocol": run_result["fitting_protocol"],
            "period": run_result["run_period"],
        },
        "target": run_result["target"],
        "seeds": run_result["seeds"],
        "n_seeds": run_result["n_seeds"],
        "ranking": run_result["ranking"],
        "ranking_metric": run_result["ranking_metric"],
        "validation": val_summary,
        "runtime_s": run_result["runtime_s"],
        "code_version": run_result["code_version"],
        "caveat": run_result["caveat"],
        "return_flow_note": run_result["return_flow_note"],
        "files": {
            "parquet": pq_path.name,
            "json": json_path.name,
            "ttl": ttl_path.name,
        },
    }
    json_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return pq_path, json_path, ttl_path, val_summary


def format_report(run_result: Mapping[str, Any], lang: str = "en") -> str:
    """Format a ``run_crop_scenario`` result in plain English or French."""
    if lang not in VALID_LANGS:
        raise ValueError(f"lang must be one of {VALID_LANGS}, got {lang!r}")

    scen = run_result["scenario"]
    elig = run_result["eligibility"]
    dem = run_result["demand"]
    title = scen["title_en"] if lang == "en" else scen["title_fr"]
    p0, p1 = scen["period"]["start"], scen["period"]["end"]
    t0, t1 = run_result["target"]
    reason = elig["reason_en"] if lang == "en" else elig["reason_fr"]

    if lang == "en":
        lines = [
            f"Crop-change scenario (CQ16): {title} ({scen['id']})",
            (
                f"Run: {run_result['run']} (dataset={run_result['dataset']}, arm={run_result['arm']}, "
                f"policy={run_result['policy']}, seeds={run_result['n_seeds']})"
            ),
            (
                f"Zone: {elig['zone_well']} ({int(elig['zone_radius_m'])} m CropDemandZone, "
                f"SAFRAN cell {dem['cell_id']}, RPG edition(s) {elig['rpg_editions']})"
            ),
            (
                f"Substitution: {scen['baseline_crop_class']} -> {scen['alternative_crop_class']} "
                f"over {scen['substituted_area_ha']:.2f} ha ({scen['substituted_area_m2']:,.0f} m2), "
                f"period {p0}..{p1} ({dem['n_weeks']} weeks), target {t0}..{t1}"
            ),
            f"Ranking metric: {scen['ranking_metric']} (order: {run_result['ranking']})",
            f"Eligibility: {'ELIGIBLE' if elig['eligible'] else 'INELIGIBLE'} — {reason}",
            (
                f"Groundwater irrigation facilities in zone: {elig['n_irrigation_facilities']} "
                f"(declared {elig['period_years']} total: {elig['total_declared_irrigation_year_m3']:,.0f} m3)"
            ),
            f"Allocation rule: {ALLOCATION_RULE['en']}",
            (
                f"Irrigation demand change (LU-3): baseline {dem['total_demand_base_m3']:,.1f} m3, "
                f"alternative {dem['total_demand_alt_m3']:,.1f} m3, "
                f"Delta_d = {dem['total_delta_demand_m3']:+,.1f} m3"
            ),
        ]
    else:
        lines = [
            f"Scénario de changement de culture (CQ16) : {title} ({scen['id']})",
            (
                f"Simulation : {run_result['run']} (jeu={run_result['dataset']}, bras={run_result['arm']}, "
                f"politique={run_result['policy']}, départs={run_result['n_seeds']})"
            ),
            (
                f"Zone : {elig['zone_well']} (zone de demande {int(elig['zone_radius_m'])} m, "
                f"maille SAFRAN {dem['cell_id']}, édition(s) RPG {elig['rpg_editions']})"
            ),
            (
                f"Substitution : {scen['baseline_crop_class']} -> {scen['alternative_crop_class']} "
                f"sur {scen['substituted_area_ha']:.2f} ha ({scen['substituted_area_m2']:,.0f} m2), "
                f"période {p0}..{p1} ({dem['n_weeks']} semaines), cible {t0}..{t1}"
            ),
            f"Métrique de classement : {scen['ranking_metric']} (ordre : {run_result['ranking']})",
            f"Éligibilité : {'ÉLIGIBLE' if elig['eligible'] else 'NON ÉLIGIBLE'} — {reason}",
            (
                f"Ouvrages d'irrigation souterraine dans la zone : {elig['n_irrigation_facilities']} "
                f"(volume déclaré {elig['period_years']} : {elig['total_declared_irrigation_year_m3']:,.0f} m3)"
            ),
            f"Règle de répartition : {ALLOCATION_RULE['fr']}",
            (
                f"Variation de demande d'irrigation (LU-3) : référence {dem['total_demand_base_m3']:,.1f} m3, "
                f"alternative {dem['total_demand_alt_m3']:,.1f} m3, "
                f"Delta_d = {dem['total_delta_demand_m3']:+,.1f} m3"
            ),
        ]

    if run_result["multi_share"]:
        lines.append("")
        lines.append(
            "Multiple groundwater shares provided: reported side by side as separate scenarios; "
            "no single ranking is computed across shares (CQ16)."
            if lang == "en"
            else "Plusieurs parts souterraines fournies : présentées côte à côte comme scénarios "
            "distincts ; aucun classement unique n'est calculé entre elles (CQ16)."
        )

    for var in run_result["variants"]:
        lines.append("")
        ws_s = f"{var['water_source_share']:.2f}" if var["water_source_share"] is not None else "MISSING"
        rf_s = f"{var['return_flow_fraction']:.2f}" if var["return_flow_fraction"] is not None else "MISSING"
        if lang == "en":
            lines.append(
                f"--- Scenario variant: {var['variant_id']} "
                f"(water_source_share={ws_s}, return_flow_fraction={rf_s}) ---"
            )
            if var["missing_assumptions"]:
                lines.append(
                    f"Missing required assumptions: {', '.join(var['missing_assumptions'])} "
                    "(no ScenarioResult written)."
                )
            lines.append(f"Pathway report: {var['pathway_report']}")
            if var["abstraction_change_potential_m3"] is not None:
                clip_s = (
                    f", clipped at 0: {var['clipped_m3']:,.1f} m3 ({var['n_clipped_cells']} cells)"
                    if var["clipped_m3"] > 0.0
                    else ", no clipping at 0"
                )
                lines.append(
                    f"  Abstraction pathway: potential Delta_A = {var['abstraction_change_potential_m3']:+,.1f} m3; "
                    f"routed requested = {var['abstraction_change_routed_requested_m3']:+,.1f} m3; "
                    f"applied = {var['abstraction_change_applied_m3']:+,.1f} m3{clip_s}"
                )
            if var["return_flow_change_m3"] is not None:
                lines.append(
                    f"  Return-flow pathway: Delta_R = {var['return_flow_change_m3']:+,.1f} m3 "
                    f"({RETURN_FLOW_NOTE['en']})"
                )
        else:
            lines.append(
                f"--- Variante de scénario : {var['variant_id']} "
                f"(part_souterraine={ws_s}, fraction_retour={rf_s}) ---"
            )
            if var["missing_assumptions"]:
                lines.append(
                    f"Hypothèses requises manquantes : {', '.join(var['missing_assumptions'])} "
                    "(aucun ScenarioResult écrit)."
                )
            lines.append(f"Voies d'effet : {var['pathway_report']}")
            if var["abstraction_change_potential_m3"] is not None:
                clip_s = (
                    f", écrêté à 0 : {var['clipped_m3']:,.1f} m3 ({var['n_clipped_cells']} cellules)"
                    if var["clipped_m3"] > 0.0
                    else ", aucun écrêtage à 0"
                )
                lines.append(
                    f"  Voie prélèvement : Delta_A potentiel = {var['abstraction_change_potential_m3']:+,.1f} m3 ; "
                    f"acheminé demandé = {var['abstraction_change_routed_requested_m3']:+,.1f} m3 ; "
                    f"appliqué = {var['abstraction_change_applied_m3']:+,.1f} m3{clip_s}"
                )
            if var["return_flow_change_m3"] is not None:
                lines.append(
                    f"  Voie retour d'irrigation : Delta_R = {var['return_flow_change_m3']:+,.1f} m3 "
                    f"({RETURN_FLOW_NOTE['fr']})"
                )

        if not var["simulated"]:
            lines.append(
                "  Model results: none (not simulated)."
                if lang == "en"
                else "  Résultats du modèle : aucun (non simulé)."
            )
            continue

        bw = var["by_well"]
        conn = bw[bw["connected"]]
        if conn.empty:
            lines.append(
                "  Connected wells: none (0.0000 m groundwater head change)."
                if lang == "en"
                else "  Piézomètres reliés : aucun (variation piézométrique de 0,0000 m)."
            )
        else:
            view = pd.DataFrame(
                {
                    "rank": conn["rank"].astype(int),
                    "code_bss": conn["code_bss"],
                    "dHead_med_m": conn["delta_head_median_m"].map(lambda x: f"{x:+.5f}"),
                    "min..max_m": [
                        f"{lo:+.5f}..{hi:+.5f}"
                        for lo, hi in zip(conn["delta_head_min_m"], conn["delta_head_max_m"])
                    ],
                    "score": conn["ranking_score"].map(lambda x: f"{x:+.5f}"),
                    "pathways": conn["moved_pathways"],
                    "d_pump_gw": conn["delta_pump_gw_thousand_m3_wk"].map(lambda x: f"{x:+.3f}"),
                    "d_pump_un": conn["delta_pump_un_thousand_m3_wk"].map(lambda x: f"{x:+.3f}"),
                }
            )
            lines.append(view.to_string(index=False))

    lines.append("")
    if lang == "en":
        lines.append(f"Caveat: {CAVEAT['en']}")
    else:
        lines.append(f"Avertissement : {CAVEAT['fr']}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Run a CQ16 crop-change scenario through Hybrid-GNN v2 and write CQ16 Turtle facts."
    )
    ap.add_argument("run", help="Run name under results/<dataset>/ or path to run folder")
    ap.add_argument("scenario", help="Crop scenario ID (in configs/scenarios/) or path to JSON file")
    ap.add_argument(
        "--target",
        default=None,
        help="Optional target window START:END (defaults to scenario period)",
    )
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
        help="Well ranking direction: 'signed_desc' (default) or 'abs_desc'",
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
    ap.add_argument(
        "--no-validate",
        action="store_true",
        default=False,
        help="Skip pySHACL CQ16 validation",
    )
    ap.add_argument(
        "--verify-cq16",
        action="store_true",
        default=False,
        help="Run cq16_scenario.rq and cq16_status.rq and assert numbers match the pipeline",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    seeds = W._parse_seeds_arg(args.seeds)
    run_result = run_crop_scenario(
        args.run,
        args.scenario,
        target=args.target,
        wells=args.well,
        seeds=seeds,
        ranking=args.ranking,
        dataset=args.dataset,
        allow_test_period=args.allow_test_period,
    )
    pq_path, json_path, ttl_path, val = write_outputs(
        run_result,
        out_dir=args.out_dir,
        validate=not args.no_validate,
        verify_cq16=args.verify_cq16,
    )
    print(format_report(run_result, lang=args.lang))
    print(
        f"\nWrote {pq_path}, {json_path}, and {ttl_path} "
        f"({val['triples']} triples, shacl_violations={val['violations']}, warnings={val['warnings']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
