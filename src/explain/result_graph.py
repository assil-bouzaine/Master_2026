"""Serialize one model explanation as CQ10 RDF Turtle and validate it with SHACL (R5.1, CQ10).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.result_graph \\
        RUN WELL --target START:END [--out PATH]

Why this module exists (docs/v5_plan.md R5.1; docs/analysis_plan_v3.md §6; CQ10)
---------------------------------------------------------------------------------
The explanation pipeline computes exact additive driver contributions
(``src/explain/contributions.py``), rule-checked English and French statements
(``src/explain/statements.py``), monthly SGI drought classes from the frozen training
reference (``src/explain/report.py``), and policy-selected knowledge-graph paths
(``src/explain/chains.py``). To answer competency question CQ10 directly in SPARQL
(``tests/cq/cq10_explanation.rq`` and ``tests/cq/cq10_status.rq``) and enforce ontology
consistency with pySHACL (``ontology/shapes/lulcw-shapes.ttl``), this module writes those
explanation facts as Turtle using only terms declared in ``ontology/modules/lulcw-xai.ttl``
and ``ontology/modules/lulcw-core.ttl``:

- ``lulcw:ModelRun`` with its identifier, export policy, data release, regime, pumping
  reconstruction, fitting protocol, start count, covered period, and code version;
- ``lulcw:SimulatedHead`` kept strictly distinct from any observed head, carrying mean
  simulated head (m NGF) and, when the well has a frozen training reference, its SGI value,
  BRGM IPS class, and SGI reference end date;
- one ``lulcw:DriverContribution`` per report group with ``contributionM``, ``startSdM``
  (``0.0`` when a run has a single start), ``startSignAgreement``, ``referenceCondition``
  (plus ``referenceStart`` / ``referenceEnd`` for ``ReferenceWindow``), and
  ``imputedPumpingShare`` on pumping groups when routed volume is positive;
- one ``lulcw:ExplanationStatement`` per report group with ``statedDirection`` (the
  contribution's sign relative to reference, never the response polarity),
  ``statementStatus`` and ``statementReason`` from the fixed statement rules, English and
  French ``statementText``, and ``citesInfluence`` pointing only to influences selected
  under the run's export policy.

Three properties remain separate (docs/analysis_plan.md §12): this module checks
**ontology consistency** (SHACL shapes + CQ10 SPARQL queries), ``faithfulness.py`` checks
**model faithfulness**, and the twin / independent evidence speak to **physical validity**.
"""
from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Iterable, Mapping
import io
import json
import math
from pathlib import Path
import re
from time import perf_counter
from typing import Any
from typing import Literal as TypingLiteral

import numpy as np
import pandas as pd
import pyoxigraph as ox
import rdflib
from rdflib import BNode, Literal, Namespace, URIRef
from rdflib.namespace import PROV, RDF, RDFS, SH, SKOS, XSD

from src.analysis import hydro_errors as H
from src.config import DATASET
from src.dataset.build import TRAIN_END
from src.explain.chains import VALID_ARMS as CHAIN_ARMS, cached_store, chains
from src.explain.contributions import (
    _CONTRIB_RE,
    _run_dir,
    _seed_files,
)
from src.explain.report import (
    _REASON_LABEL,
    _probable_only_map,
    build_report_data,
)
from src.explain.statements import MIN_CONTRIBUTION_M, MIN_SIGN_AGREEMENT, PUMPING_GROUPS
from src.kg.apply_rules import SHAPES, check, ontology_network
from src.kg.build_kg import D, ExactTurtle, L, git_version
from src.kg.cq import ask, local, one

LULCWSH = Namespace("https://w3id.org/lulcw/shapes#")
SHAPES_HEADER = URIRef("https://w3id.org/lulcw/shapes")

CQ10_SHAPE_NAMES = (
    "ModelRunShape",
    "SimulatedHeadShape",
    "DriverContributionShape",
    "ExplanationStatementShape",
)

# Report group -> lulcw:ModelStress individual (ontology/modules/lulcw-xai.ttl).
REPORT_GROUP_STRESS: dict[str, URIRef] = {
    "recharge": L.RechargeStress,
    "pumping_attributed": L.AttributedPumpingStress,
    "pumping_unattributed": L.UnattributedPumpingStress,
    "river": L.RiverStress,
    "canal": L.CanalStress,
    "residual": L.SeasonalResidual,
}

# Report group -> lulcw:DriverGroup individual (absent for residual, which has no driver).
REPORT_GROUP_DRIVER_GROUP: dict[str, URIRef] = {
    "recharge": L.RechargeProxies,
    "pumping_attributed": L.SummerDemand,
    "pumping_unattributed": L.SummerDemand,
    "river": L.RiverDischargeGroup,
    "canal": L.SummerDemand,
}

# Reference kind -> lulcw:ReferenceCondition individual.
REFERENCE_CONDITION_IRI: dict[str, URIRef] = {
    "training_mean": L.TrainingMean,
    "average_forcing": L.TrainingSeasonalMean,
    "training_seasonal": L.TrainingSeasonalMean,
    "window": L.ReferenceWindow,
}

# Statement status string -> lulcw:StatementStatus individual.
STATEMENT_STATUS_IRI: dict[str, URIRef] = {
    "accepted": L.AcceptedStatement,
    "qualified": L.QualifiedStatement,
    "withheld": L.WithheldStatement,
}

# BRGM IPS class index (0..6, matching src/analysis/hydro_errors.py CLASSES) -> lulcw:SgiClass.
SGI_CLASS_IRI: tuple[URIRef, ...] = (
    L.VeryLowLevel,
    L.LowLevel,
    L.ModeratelyLowLevel,
    L.NearAverageLevel,
    L.ModeratelyHighLevel,
    L.HighLevel,
    L.VeryHighLevel,
)

_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")
_CQ10_SHAPES_CACHE: dict[Path, rdflib.Graph] = {}
_ONTO_CACHE: rdflib.Graph | None = None


def _slug(value: str) -> str:
    cleaned = _SLUG_RE.sub("-", str(value).strip()).strip("-")
    return cleaned or "item"


def _dbl(value: float) -> Literal:
    return Literal(float(value), datatype=XSD.double)


def _date_lit(iso_date: str) -> Literal:
    return Literal(str(iso_date)[:10], datatype=XSD.date)


def _ox_date(iso_date: str) -> ox.Literal:
    return ox.Literal(str(iso_date)[:10], datatype=ox.NamedNode(str(XSD.date)))


def _cached_ontology() -> rdflib.Graph:
    global _ONTO_CACHE
    if _ONTO_CACHE is None:
        _ONTO_CACHE = ontology_network()
    return _ONTO_CACHE


def cq10_shapes(shapes_path: str | Path = SHAPES) -> rdflib.Graph:
    """Extract the four CQ10 ``sh:NodeShape`` subgraphs from ``ontology/shapes/lulcw-shapes.ttl``.

    Reads directly from the authoritative shapes file (never duplicates shape logic) and pulls
    the prefix declaration block plus every blank node reachable from the four CQ10 node shapes.
    """
    path = Path(shapes_path).resolve()
    if path in _CQ10_SHAPES_CACHE:
        return _CQ10_SHAPES_CACHE[path]

    full = rdflib.Graph().parse(path)
    sub = rdflib.Graph()
    for prefix, ns in full.namespaces():
        sub.bind(prefix, ns)

    roots = [SHAPES_HEADER, *(LULCWSH[name] for name in CQ10_SHAPE_NAMES)]
    queue: deque = deque(roots)
    visited: set = set(roots)
    while queue:
        node = queue.popleft()
        for s, p, o in full.triples((node, None, None)):
            sub.add((s, p, o))
            if isinstance(o, BNode) and o not in visited:
                visited.add(o)
                queue.append(o)

    _CQ10_SHAPES_CACHE[path] = sub
    return sub


def stated_direction_iri(contribution_m: float) -> URIRef:
    """Map a contribution magnitude (m) to ``lulcw:ContributionDirection``.

    States the contribution's sign relative to the reference (never the response polarity),
    using ``lulcw:NoNetChange`` whenever ``|contribution_m| < MIN_CONTRIBUTION_M`` (0.05 m),
    matching ``lulcwsh:ExplanationStatementShape`` check 3.
    """
    val = float(contribution_m)
    if abs(val) < MIN_CONTRIBUTION_M:
        return L.NoNetChange
    return L.RaisedHead if val > 0.0 else L.LoweredHead


def sgi_from_head_summary(
    head_summary: Mapping[str, Any] | None,
) -> tuple[float | None, int | None, URIRef | None]:
    """Aggregate monthly simulated SGI over the explained window and classify under BRGM IPS bounds.

    Reuses ``src.analysis.hydro_errors.classify`` (exact ``<`` on the BRGM IPS quantiles).
    Returns ``(None, None, None)`` when no month has a finite frozen-reference SGI.
    """
    if not head_summary:
        return None, None, None
    monthly = head_summary.get("monthly_sgi") or []
    vals = [
        float(m["sgi_sim"])
        for m in monthly
        if m.get("sgi_sim") is not None and np.isfinite(float(m["sgi_sim"]))
    ]
    if not vals:
        return None, None, None
    z = float(np.mean(vals))
    cls_idx = int(H.classify(np.array([z], dtype=float))[0])
    if cls_idx < 0:
        return None, None, None
    return z, cls_idx, SGI_CLASS_IRI[cls_idx]


def _reason_summary(reasons: Iterable[str], lang: str = "en") -> str:
    parts = []
    for code in reasons:
        label = _REASON_LABEL.get(code, {}).get(lang)
        parts.append(label if label else str(code))
    return "; ".join(parts)


def _withheld_statement_text(reasons: Iterable[str], lang: str) -> str:
    summary = _reason_summary(reasons, lang=lang)
    if lang == "fr":
        return f"Non retenu : {summary}." if summary else "Non retenu."
    return f"Withheld: {summary}." if summary else "Withheld."


def _resolve_store_iris(
    store: ox.Store,
    well_code: str,
    policy: str,
    dataset: str,
    release_iri: str | URIRef | None = None,
) -> tuple[URIRef, URIRef, URIRef]:
    """Resolve ``(well_iri, policy_iri, release_iri)`` against ``store``."""
    w_rows = list(
        store.query(
            "PREFIX lulcw: <https://w3id.org/lulcw#> "
            f'SELECT ?w WHERE {{ ?w a lulcw:Piezometer ; lulcw:bssCode "{well_code}" }}'
        )
    )
    if not w_rows:
        raise ValueError(f"Well {well_code!r} not found as a lulcw:Piezometer in the store")
    well_iri = URIRef(w_rows[0]["w"].value)

    pol_uri = URIRef(f"{D}policy/{policy}")
    pol_ok = bool(
        store.query(
            f"PREFIX lulcw: <https://w3id.org/lulcw#> ASK {{ <{pol_uri}> a lulcw:ExportPolicy }}"
        )
    )
    if not pol_ok:
        raise ValueError(f"Export policy {pol_uri} not found as a lulcw:ExportPolicy in the store")

    if release_iri is not None:
        rel_uri = URIRef(str(release_iri))
    else:
        preferred = URIRef(f"{D}release/dataset-{dataset}")
        pref_ok = bool(
            store.query(
                f"PREFIX lulcw: <https://w3id.org/lulcw#> ASK {{ <{preferred}> a lulcw:DataRelease }}"
            )
        )
        if pref_ok:
            rel_uri = preferred
        else:
            r_rows = list(
                store.query(
                    "PREFIX lulcw: <https://w3id.org/lulcw#> "
                    "SELECT ?r WHERE { ?r a lulcw:DataRelease } ORDER BY STR(?r) LIMIT 1"
                )
            )
            if not r_rows:
                raise ValueError("No lulcw:DataRelease node found in the store")
            rel_uri = URIRef(r_rows[0]["r"].value)

    return well_iri, pol_uri, rel_uri


def _run_covered_period(run_dir: Path) -> tuple[str, str]:
    """Return ``(start_date, end_date)`` (``YYYY-MM-DD``) covered by a saved model run."""
    schema_path = run_dir / "schema.json"
    if schema_path.is_file():
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        weeks = schema.get("weeks")
        if isinstance(weeks, list) and len(weeks) == 2:
            return str(weeks[0])[:10], str(weeks[1])[:10]

    contrib_files = _seed_files(run_dir, _CONTRIB_RE)
    if not contrib_files:
        raise FileNotFoundError(f"No schema.json or contrib_seed_*.parquet in {run_dir}")
    first = contrib_files[min(contrib_files)]
    wks = pd.to_datetime(pd.read_parquet(first, columns=["week"])["week"])
    return str(wks.min().date()), str(wks.max().date())


def _run_code_version(run_dir: Path) -> str:
    """Resolve the code version for a run from ``schema.json`` or the repository git hash."""
    schema_path = run_dir / "schema.json"
    if schema_path.is_file():
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        exp = schema.get("export") or {}
        if exp.get("code_version"):
            return str(exp["code_version"])
    try:
        return str(git_version(("src/explain", "src/models", "ontology")))
    except Exception:
        return "unknown"


def build_result_graph_from_report(
    report_data: Mapping[str, Any],
    *,
    well_iri: str | URIRef,
    policy_iri: str | URIRef,
    release_iri: str | URIRef,
    run_period: tuple[str, str],
    code_version: str | None = None,
    chain_df: pd.DataFrame | None = None,
    sgi_reference_end: str = TRAIN_END,
) -> tuple[rdflib.Graph, dict[str, Any]]:
    """Build CQ10 RDF triples from an assembled explanation report payload.

    Uses only terms declared in ``ontology/modules/lulcw-xai.ttl`` and
    ``ontology/modules/lulcw-core.ttl``. Returns ``(graph, refs)``.
    """
    g = rdflib.Graph()
    g.bind("lulcw", L)
    g.bind("prov", PROV)
    g.bind("rdfs", RDFS)
    g.bind("skos", SKOS)
    g.bind("xsd", XSD)
    add = g.add

    meta = report_data.get("metadata") or {}
    run_id = str(report_data.get("run") or meta.get("run") or "unknown_run")
    well_code = str(report_data["well"]["code_bss"])
    t_start, t_end = str(report_data["target"][0])[:10], str(report_data["target"][1])[:10]
    run_start, run_end = str(run_period[0])[:10], str(run_period[1])[:10]

    well_u = URIRef(str(well_iri))
    policy_u = URIRef(str(policy_iri))
    release_u = URIRef(str(release_iri))

    run_slug = _slug(run_id)
    well_slug = _slug(well_code)
    win_slug = f"{t_start}_{t_end}"

    run_u = URIRef(f"{D}run/{run_slug}")
    sim_u = URIRef(f"{D}sim-head/{run_slug}/{well_slug}/{win_slug}")

    # 1. lulcw:ModelRun
    regime = str(meta.get("regime") or "R1")
    recon = int(meta.get("pumping_reconstruction", 1))
    protocol = str(meta.get("protocol") or "unknown")
    n_seeds = int(report_data.get("n_seeds") or report_data["total"]["n_seeds"] or 1)
    for p, v in (
        (RDF.type, L.ModelRun),
        (L.runIdentifier, Literal(run_id, datatype=XSD.string)),
        (L.usesExportPolicy, policy_u),
        (PROV.used, release_u),
        (L.regime, Literal(regime, datatype=XSD.string)),
        (L.pumpingReconstruction, Literal(recon, datatype=XSD.integer)),
        (L.fittingProtocol, Literal(protocol, datatype=XSD.string)),
        (L.startCount, Literal(n_seeds, datatype=XSD.integer)),
        (L.periodStart, _date_lit(run_start)),
        (L.periodEnd, _date_lit(run_end)),
    ):
        add((run_u, p, v))
    if code_version:
        add((run_u, L.codeVersion, Literal(str(code_version), datatype=XSD.string)))

    # 2. lulcw:SimulatedHead (distinct from any observed head)
    head_summary = report_data.get("head_summary") or {}
    mean_sim = head_summary.get("mean_sim_head_m")
    if mean_sim is None or not np.isfinite(float(mean_sim)):
        raise ValueError(
            f"Cannot build lulcw:SimulatedHead for {well_code} ({t_start}..{t_end}): "
            f"missing finite simulated head (got {mean_sim!r})"
        )
    sgi_val, sgi_cls_idx, sgi_cls_iri = sgi_from_head_summary(head_summary)

    for p, v in (
        (RDF.type, L.SimulatedHead),
        (PROV.wasGeneratedBy, run_u),
        (L.simulatedAt, well_u),
        (L.periodStart, _date_lit(t_start)),
        (L.periodEnd, _date_lit(t_end)),
        (L.simulatedHeadM, _dbl(float(mean_sim))),
    ):
        add((sim_u, p, v))
    if sgi_val is not None and sgi_cls_iri is not None:
        add((sim_u, L.sgiValue, _dbl(sgi_val)))
        add((sim_u, L.sgiClass, sgi_cls_iri))
        add((sim_u, L.sgiReferenceEnd, _date_lit(sgi_reference_end)))

    # Reference condition
    ref_info = report_data["reference"]
    ref_kind = str(ref_info["kind"])
    if ref_kind not in REFERENCE_CONDITION_IRI:
        raise ValueError(f"Unsupported reference condition {ref_kind!r}")
    ref_cond_iri = REFERENCE_CONDITION_IRI[ref_kind]
    ref_win = ref_info.get("window")

    # Data-quality imputed pumping share (emitted on pumping groups when finite).
    flags = report_data.get("flags") or {}
    imp_raw = flags.get("share_pumping_imputed")
    imp_share = float(imp_raw) if imp_raw is not None and np.isfinite(float(imp_raw)) else None

    # Policy-selected KG influences grouped by report_group (arm D only; never for unattributed/residual).
    eff_arm = report_data.get("arm") or meta.get("arm")
    influences_by_group: dict[str, list[URIRef]] = {}
    if eff_arm == "D" and chain_df is not None and not chain_df.empty:
        sel_rows = chain_df[chain_df["selected"].astype(bool) & chain_df["influence"].notna()]
        for grp, sub in sel_rows.groupby("report_group", sort=False):
            if grp not in REPORT_GROUP_DRIVER_GROUP:
                continue
            expected_dg = f"lulcw:{local(str(REPORT_GROUP_DRIVER_GROUP[grp]))}"
            iris_seen: list[URIRef] = []
            seen_str: set[str] = set()
            for r in sub.itertuples(index=False):
                inf_s = str(r.influence)
                # Guard against driver-group mismatch (CQ10 shape check 2).
                if r.driver_group and str(r.driver_group) != expected_dg:
                    continue
                if inf_s not in seen_str:
                    seen_str.add(inf_s)
                    iris_seen.append(URIRef(inf_s))
            if iris_seen:
                influences_by_group[str(grp)] = iris_seen

    stmt_by_group = {s["report_group"]: s for s in report_data["statements"]}
    contrib_refs: dict[str, URIRef] = {}
    stmt_refs: dict[str, URIRef] = {}

    for c_row in report_data["contributions"]:
        group = str(c_row["report_group"])
        if group not in REPORT_GROUP_STRESS:
            raise ValueError(
                f"Report group {group!r} has no lulcw:ModelStress term in ontology/modules/lulcw-xai.ttl"
            )
        stress_iri = REPORT_GROUP_STRESS[group]
        mean_m = float(c_row["mean_m"])
        sd_raw = float(c_row["sd_m"])
        # DriverContributionShape requires xsd:double >= 0.0; a 1-seed run has ddof=1 NaN -> 0.0.
        sd_m = sd_raw if np.isfinite(sd_raw) and sd_raw >= 0.0 else 0.0
        agr = float(c_row["sign_agreement"])
        if not np.isfinite(agr):
            agr = 0.0
        agr = min(max(agr, 0.0), 1.0)

        grp_slug = _slug(group)
        c_u = URIRef(f"{D}contrib/{run_slug}/{well_slug}/{win_slug}/{grp_slug}")
        s_u = URIRef(f"{D}stmt/{run_slug}/{well_slug}/{win_slug}/{grp_slug}")
        contrib_refs[group] = c_u
        stmt_refs[group] = s_u

        # 3. lulcw:DriverContribution
        for p, v in (
            (RDF.type, L.DriverContribution),
            (L.contributionTo, sim_u),
            (L.contributionStress, stress_iri),
            (L.referenceCondition, ref_cond_iri),
            (L.contributionM, _dbl(mean_m)),
            (L.startSdM, _dbl(sd_m)),
            (L.startSignAgreement, _dbl(agr)),
        ):
            add((c_u, p, v))
        if ref_cond_iri == L.ReferenceWindow and ref_win and len(ref_win) == 2:
            add((c_u, L.referenceStart, _date_lit(ref_win[0])))
            add((c_u, L.referenceEnd, _date_lit(ref_win[1])))
        if group in PUMPING_GROUPS and imp_share is not None:
            add((c_u, L.imputedPumpingShare, _dbl(min(max(imp_share, 0.0), 1.0))))

        # 4. lulcw:ExplanationStatement
        st = stmt_by_group[group]
        status = str(st["status"])
        reasons = list(st.get("reasons") or [])
        # CQ10 shape check 6 forbids any non-withheld statement with startSignAgreement < 0.8
        # (including seasonal residual if its seeds ever disagree on sign).
        if status != "withheld" and agr < MIN_SIGN_AGREEMENT:
            status = "withheld"
            if "low_sign_agreement" not in reasons:
                reasons.insert(0, "low_sign_agreement")

        status_iri = STATEMENT_STATUS_IRI[status]
        dir_iri = stated_direction_iri(mean_m)

        text_en = st.get("text_en")
        text_fr = st.get("text_fr")
        if status == "withheld":
            text_en = _withheld_statement_text(reasons, "en")
            text_fr = _withheld_statement_text(reasons, "fr")
        else:
            if not text_en:
                text_en = _withheld_statement_text(reasons, "en")
            if not text_fr:
                text_fr = _withheld_statement_text(reasons, "fr")

        for p, v in (
            (RDF.type, L.ExplanationStatement),
            (L.explains, sim_u),
            (L.citesContribution, c_u),
            (L.statedDirection, dir_iri),
            (L.statementStatus, status_iri),
            (L.statementText, Literal(str(text_en), lang="en")),
            (L.statementText, Literal(str(text_fr), lang="fr")),
        ):
            add((s_u, p, v))

        if reasons:
            add((s_u, L.statementReason, Literal(_reason_summary(reasons, "en"), datatype=XSD.string)))

        for inf_u in influences_by_group.get(group, ()):
            add((s_u, L.citesInfluence, inf_u))

    refs = {
        "run": run_u,
        "well": well_u,
        "policy": policy_u,
        "release": release_u,
        "simulated_head": sim_u,
        "period_start": t_start,
        "period_end": t_end,
        "run_period": (run_start, run_end),
        "contributions": contrib_refs,
        "statements": stmt_refs,
        "sgi_value": sgi_val,
        "sgi_class_index": sgi_cls_idx,
        "sgi_class": sgi_cls_iri,
        "sgi_reference_end": sgi_reference_end if sgi_val is not None else None,
    }
    return g, refs


def build_result_graph(
    run: str | Path,
    well: str,
    target: str | tuple[str, str],
    *,
    reference: str | tuple[str, str] = "average_forcing",
    siblings: Iterable[str | Path] | Mapping[int, dict] | None = None,
    policy: str | None = None,
    arm: str | None = None,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    store: ox.Store | None = None,
    release_iri: str | URIRef | None = None,
    code_version: str | None = None,
) -> tuple[rdflib.Graph, dict[str, Any], dict[str, Any]]:
    """Build CQ10 RDF facts for one saved run, well and window.

    Returns ``(graph, refs, report_data)``.
    """
    run_dir = _run_dir(run, dataset=dataset)
    kg = cached_store(dataset) if store is None else store

    report_data = build_report_data(
        run_dir,
        well,
        target,
        reference=reference,
        siblings=siblings,
        policy=policy,
        arm=arm,
        dataset=dataset,
        dataset_dir=dataset_dir,
        store=kg,
    )
    meta = report_data["metadata"]
    eff_arm = report_data["arm"]
    eff_policy = report_data["policy"] or "main"

    well_u, policy_u, release_u = _resolve_store_iris(
        kg, well, eff_policy, dataset, release_iri=release_iri
    )
    run_period = _run_covered_period(run_dir)
    version = code_version if code_version is not None else _run_code_version(run_dir)

    chain_df: pd.DataFrame | None = None
    if eff_arm in CHAIN_ARMS:
        cfg_path = run_dir / "config.json"
        recharge_rel = "recharge"
        if cfg_path.is_file():
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            if meta.get("model") == "hybrid_gnn_v2":
                recharge_rel = "recharge" if cfg.get("recharge_channels") == "local" else "all"
            else:
                recharge_rel = cfg.get("recharge_relation") or "recharge"
        chain_df = chains(
            well,
            policy=eff_policy,
            arm=eff_arm,
            year=report_data["volume_year"],
            recharge=recharge_rel if eff_arm == "D" else "recharge",
            dataset=dataset,
            store=kg,
        )

    graph, refs = build_result_graph_from_report(
        report_data,
        well_iri=well_u,
        policy_iri=policy_u,
        release_iri=release_u,
        run_period=run_period,
        code_version=version,
        chain_df=chain_df,
    )
    return graph, refs, report_data


def extract_context_graph(store: ox.Store, result_graph: rdflib.Graph) -> rdflib.Graph:
    """Copy the minimal KG context referenced by ``result_graph`` into an ``rdflib.Graph``.

    Extracts only the triples needed by the four CQ10 SHACL shapes (piezometer, export policy,
    data release, and every cited ``lulcw:Influence`` with its target, policy selections, and
    driver group) so pySHACL validates in under a second even against the full v5 release.
    """
    ctx = rdflib.Graph()
    nodes: set[URIRef] = set()
    for p in (L.simulatedAt, L.usesExportPolicy, PROV.used, L.citesInfluence):
        for o in result_graph.objects(None, p):
            if isinstance(o, URIRef):
                nodes.add(o)

    if not nodes:
        return ctx

    preds = (
        RDF.type,
        L.targetEntity,
        L.selectedUnder,
        L.driverGroup,
        L.driverEntity,
        L.mechanism,
        L.bssCode,
    )
    pred_values = " ".join(f"<{p}>" for p in preds)
    subj_values = " ".join(f"<{s}>" for s in sorted(nodes))
    q = f"SELECT ?s ?p ?o WHERE {{ VALUES ?s {{ {subj_values} }} VALUES ?p {{ {pred_values} }} ?s ?p ?o }}"
    for row in store.query(q):
        s_u = URIRef(row["s"].value)
        p_u = URIRef(row["p"].value)
        o_t = row["o"]
        if isinstance(o_t, ox.NamedNode):
            o_val = URIRef(o_t.value)
        elif isinstance(o_t, ox.Literal):
            if o_t.language:
                o_val = Literal(o_t.value, lang=o_t.language)
            else:
                o_val = Literal(o_t.value, datatype=URIRef(o_t.datatype.value))
        else:
            continue
        ctx.add((s_u, p_u, o_val))
    return ctx


def validate_result_graph(
    result_graph: rdflib.Graph,
    *,
    store: ox.Store | None = None,
    context_graph: rdflib.Graph | None = None,
    full_shapes: bool = False,
    onto: rdflib.Graph | None = None,
) -> tuple[bool, rdflib.Graph, dict[str, int]]:
    """Validate ``result_graph`` with pySHACL using the CQ10 shapes (or all shapes on a fixture).

    Uses ``src.kg.apply_rules.check`` (the exact same pySHACL validator used by the release).
    Returns ``(conforms, report_graph, results_by_key)``.
    """
    if context_graph is None:
        if store is None:
            raise ValueError("Provide either store or context_graph to validate_result_graph()")
        context_graph = extract_context_graph(store, result_graph)

    shapes = rdflib.Graph().parse(SHAPES) if full_shapes else cq10_shapes()
    net = _cached_ontology() if onto is None else onto
    return check(context_graph + result_graph, shapes, net)


def _violations_count(results: Mapping[str, int]) -> int:
    return sum(n for k, n in results.items() if k.startswith("Violation"))


def serialize_turtle(graph: rdflib.Graph) -> str:
    """Serialize an RDF graph to UTF-8 Turtle with exact ``xsd:double`` precision."""
    g = rdflib.Graph()
    g.bind("lulcw", L)
    g.bind("prov", PROV)
    g.bind("rdfs", RDFS)
    g.bind("skos", SKOS)
    g.bind("xsd", XSD)
    for t in graph:
        g.add(t)
    buf = io.BytesIO()
    ExactTurtle(g).serialize(buf, encoding="utf-8")
    return buf.getvalue().decode("utf-8")


def _build_query_store(
    result_graph: rdflib.Graph,
    *,
    base_store: ox.Store | None = None,
    base_graph: rdflib.Graph | None = None,
    include_ontology: bool = True,
    context: TypingLiteral["bounded", "full"] = "bounded",
) -> ox.Store:
    """Copy one hop of referenced base facts for CQ10 (v5 plan R6 latency gate).

    Pattern by pattern, ``cq10_explanation.rq`` reads:
    - Result facts: run type, identifier and policy; simulated-head type, run, well,
      period, head, optional SGI value/class/reference end; contribution type, head,
      stress, reference, magnitude, SD, sign agreement, optional reference dates and
      imputed share; statement type, head, contribution, direction, status, optional
      reasons and EN/FR texts. Its citation subquery also reads the result's head
      type/run/well/period, run policy, and statement head/cited influences.
    - ``lulcw-xai.ttl``: each stress's ``skos:notation`` and ``lulcw:stressDriverGroup``.
    - Base facts: each cited influence's ``lulcw:targetEntity`` and ``lulcw:selectedUnder``.

    ``cq10_status.rq`` reads result run type/period, head type/run/well/period/SGI
    class, contribution type/head, and statement type/head/status. It ALSO reads
    the base fact ``?W a lulcw:Piezometer`` to check applicability.

    All base subjects above occur as IRIs in the result's subjects or objects.
    One VALUES-bound query copies their outgoing triples; no second hop is needed.
    ``full`` keeps the previous whole-base copy as a reference. Neither mode mutates
    either base source. ``base_graph`` takes precedence when both are supplied.
    The optional ontology load supplies the two stress columns without reasoning.
    """
    if context not in ("bounded", "full"):
        raise ValueError(f"Unknown CQ10 context {context!r}; use 'bounded' or 'full'")
    s = ox.Store()
    nodes = {
        node for subj, _, obj in result_graph for node in (subj, obj)
        if isinstance(node, URIRef)
    }
    if base_graph is not None:
        if context == "full":
            copied = base_graph
        else:
            copied = rdflib.Graph()
            for node in nodes:
                for triple in base_graph.triples((node, None, None)):
                    copied.add(triple)
        s.load(copied.serialize(format="nt").encode("utf-8"), ox.RdfFormat.N_TRIPLES)
    elif base_store is not None:
        if context == "full":
            s.extend(base_store)
        elif nodes:
            values = " ".join(str(ox.NamedNode(str(node))) for node in sorted(nodes))
            triples = base_store.query(
                "CONSTRUCT { ?s ?p ?o } WHERE { "
                f"VALUES ?s {{ {values} }} ?s ?p ?o }}"
            )
            s.extend(ox.Quad(t.subject, t.predicate, t.object) for t in triples)
    if include_ontology:
        xai_path = Path(SHAPES).resolve().parents[1] / "modules" / "lulcw-xai.ttl"
        if xai_path.is_file():
            s.load(path=str(xai_path), format=ox.RdfFormat.TURTLE)
    s.load(serialize_turtle(result_graph).encode("utf-8"), ox.RdfFormat.TURTLE)
    return s


def query_cq10(
    result_graph: rdflib.Graph,
    refs: Mapping[str, Any],
    *,
    base_store: ox.Store | None = None,
    base_graph: rdflib.Graph | None = None,
    query_store: ox.Store | None = None,
    include_ontology: bool = True,
    context: TypingLiteral["bounded", "full"] = "bounded",
) -> dict[str, Any]:
    """Run both CQ10 queries, reporting context-copy and query times in milliseconds.

    Bounded context is the interactive default; full context is the reference.
    Context-copy time includes ontology/result loading. A supplied ``query_store``
    is used as-is, so its context-copy time is zero.
    """
    started = perf_counter()
    if query_store is None:
        s = _build_query_store(
            result_graph,
            base_store=base_store,
            base_graph=base_graph,
            include_ontology=include_ontology,
            context=context,
        )
        context_ms = (perf_counter() - started) * 1000
    else:
        s = query_store
        context_ms = 0.0

    started = perf_counter()
    params = {
        "run": refs["run"],
        "W": refs["well"],
        "periodStart": _ox_date(refs["period_start"]),
        "periodEnd": _ox_date(refs["period_end"]),
    }
    explanation_rows = ask(s, "cq10_explanation", **params)
    status_row = one(s, "cq10_status", **params)
    query_ms = (perf_counter() - started) * 1000
    return {
        "explanation_rows": explanation_rows,
        "status": status_row,
        "timings_ms": {"context_copy": context_ms, "queries": query_ms},
        "query_store_triples": len(s),
    }


def verify_cq10_matches_pipeline(
    cq_result: Mapping[str, Any],
    report_data: Mapping[str, Any],
    refs: Mapping[str, Any],
    *,
    tol: float = 1e-9,
) -> None:
    """Assert that ``cq10_explanation.rq`` and ``cq10_status.rq`` match the pipeline's numbers."""
    rows = cq_result["explanation_rows"]
    status = cq_result["status"]

    expected_by_stress = {
        str(REPORT_GROUP_STRESS[c["report_group"]]): c for c in report_data["contributions"]
    }
    got_by_stress = {row["stress"]: row for row in rows}
    if set(got_by_stress) != set(expected_by_stress):
        raise AssertionError(
            f"CQ10 stresses {sorted(got_by_stress)} != pipeline stresses {sorted(expected_by_stress)}"
        )

    stmt_by_group = {s["report_group"]: s for s in report_data["statements"]}
    sim_head_m = float(report_data["head_summary"]["mean_sim_head_m"])
    flags = report_data.get("flags") or {}
    imp_raw = flags.get("share_pumping_imputed")
    imp_expected = float(imp_raw) if imp_raw is not None and np.isfinite(float(imp_raw)) else None

    n_acc = n_qual = n_with = 0
    for stress_iri, c_row in expected_by_stress.items():
        row = got_by_stress[stress_iri]
        group = c_row["report_group"]
        st = stmt_by_group[group]

        assert math.isclose(float(row["simulatedHeadM"]), sim_head_m, rel_tol=0.0, abs_tol=tol), (
            group, row["simulatedHeadM"], sim_head_m
        )
        if refs["sgi_value"] is not None:
            assert math.isclose(float(row["sgiValue"]), float(refs["sgi_value"]), rel_tol=0.0, abs_tol=tol)
            assert row["sgiClass"] == str(refs["sgi_class"])
        else:
            assert row["sgiValue"] is None and row["sgiClass"] is None

        assert math.isclose(float(row["contributionM"]), float(c_row["mean_m"]), rel_tol=0.0, abs_tol=tol), (
            group, row["contributionM"], c_row["mean_m"]
        )
        sd_exp = float(c_row["sd_m"]) if np.isfinite(float(c_row["sd_m"])) else 0.0
        assert math.isclose(float(row["startSdM"]), sd_exp, rel_tol=0.0, abs_tol=tol), (
            group, row["startSdM"], sd_exp
        )
        agr_exp = float(c_row["sign_agreement"]) if np.isfinite(float(c_row["sign_agreement"])) else 0.0
        assert math.isclose(float(row["startSignAgreement"]), agr_exp, rel_tol=0.0, abs_tol=tol), (
            group, row["startSignAgreement"], agr_exp
        )
        if group in PUMPING_GROUPS and imp_expected is not None:
            assert math.isclose(
                float(row["imputedPumpingShare"]), imp_expected, rel_tol=0.0, abs_tol=tol
            )

        exp_dir = str(stated_direction_iri(float(c_row["mean_m"])))
        assert row["statedDirection"] == exp_dir, (group, row["statedDirection"], exp_dir)

        exp_status = str(st["status"])
        if exp_status != "withheld" and agr_exp < MIN_SIGN_AGREEMENT:
            exp_status = "withheld"
        assert row["statementStatus"] == str(STATEMENT_STATUS_IRI[exp_status]), (
            group, row["statementStatus"], exp_status
        )
        assert row["statementTextEn"] and row["statementTextFr"], (group, row)

        if exp_status == "accepted":
            n_acc += 1
        elif exp_status == "qualified":
            n_qual += 1
        else:
            n_with += 1

    assert int(status["nContributions"]) == len(expected_by_stress), status
    assert int(status["nAccepted"]) == n_acc, status
    assert int(status["nQualified"]) == n_qual, status
    assert int(status["nWithheld"]) == n_with, status
    expected_cq_status = (
        "partial" if (n_qual > 0 or n_with > 0 or refs["sgi_class"] is None) else "supported"
    )
    assert status["status"] == expected_cq_status, (status, expected_cq_status)


def write_result_graph(
    out: str | Path,
    run: str | Path,
    well: str,
    target: str | tuple[str, str],
    *,
    reference: str | tuple[str, str] = "average_forcing",
    siblings: Iterable[str | Path] | Mapping[int, dict] | None = None,
    policy: str | None = None,
    arm: str | None = None,
    dataset: str = DATASET,
    dataset_dir: str | Path | None = None,
    store: ox.Store | None = None,
    validate: bool = True,
    verify_cq10: bool = False,
) -> tuple[Path, dict[str, Any]]:
    """Build, optionally validate and verify, and write one CQ10 Turtle file to ``out``."""
    kg = cached_store(dataset) if store is None else store
    graph, refs, report_data = build_result_graph(
        run,
        well,
        target,
        reference=reference,
        siblings=siblings,
        policy=policy,
        arm=arm,
        dataset=dataset,
        dataset_dir=dataset_dir,
        store=kg,
    )
    summary: dict[str, Any] = {
        "triples": len(graph),
        "refs": refs,
        "conforms": None,
        "violations": 0,
        "cq10": None,
    }
    if validate:
        conforms, _, results = validate_result_graph(graph, store=kg)
        n_viol = _violations_count(results)
        summary["conforms"] = bool(conforms)
        summary["violations"] = n_viol
        summary["shacl_results"] = results
        if not conforms or n_viol > 0:
            raise ValueError(f"CQ10 SHACL validation failed ({n_viol} violation(s)): {results}")
    if verify_cq10:
        cq_res = query_cq10(graph, refs, base_store=kg)
        verify_cq10_matches_pipeline(cq_res, report_data, refs)
        summary["cq10"] = cq_res

    ttl = serialize_turtle(graph)
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(ttl, encoding="utf-8")
    return path, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write CQ10 explanation facts as Turtle for one run, well and window."
    )
    parser.add_argument("run", help="Run name under results/<dataset>/ or path to a run folder.")
    parser.add_argument("well", help="Piezometer BSS code (e.g. 10964X0119/NYLS-1).")
    parser.add_argument(
        "--target",
        required=True,
        help="Inclusive target window 'YYYY-MM-DD:YYYY-MM-DD'.",
    )
    parser.add_argument(
        "--reference",
        default="average_forcing",
        help="Reference condition: 'average_forcing' (default), 'training_mean', 'training_seasonal', or 'START:END'.",
    )
    parser.add_argument(
        "--sibling",
        nargs="+",
        action="extend",
        default=[],
        help="Optional sibling run(s) with other pumping reconstructions.",
    )
    parser.add_argument(
        "--policy",
        default=None,
        help="Export policy override (defaults to the run's config.json).",
    )
    parser.add_argument(
        "--arm",
        default=None,
        help="Graph arm override (defaults to the run's config.json).",
    )
    parser.add_argument(
        "--dataset",
        default=DATASET,
        help=f"Dataset version (default: {DATASET}).",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Optional output Turtle path. Prints Turtle to stdout when omitted.",
    )
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="Skip pySHACL CQ10 validation.",
    )
    parser.add_argument(
        "--verify-cq10",
        action="store_true",
        help="Also run cq10_explanation.rq and cq10_status.rq against the combined store and check values.",
    )
    args = parser.parse_args(argv)
    siblings = args.sibling if args.sibling else None

    if args.out is not None:
        out_path, summary = write_result_graph(
            args.out,
            args.run,
            args.well,
            args.target,
            reference=args.reference,
            siblings=siblings,
            policy=args.policy,
            arm=args.arm,
            dataset=args.dataset,
            validate=not args.no_validate,
            verify_cq10=args.verify_cq10,
        )
        status_note = ""
        if summary["cq10"] is not None:
            st = summary["cq10"]["status"]
            status_note = f", cq10_status={st['status']} ({st['nContributions']} groups)"
        val_note = (
            f", shacl={'PASS' if summary['conforms'] else 'FAIL'}"
            if summary["conforms"] is not None
            else ""
        )
        print(f"-> {out_path} ({summary['triples']} triples{val_note}{status_note})")
        return 0

    kg = cached_store(args.dataset)
    graph, refs, report_data = build_result_graph(
        args.run,
        args.well,
        args.target,
        reference=args.reference,
        siblings=siblings,
        policy=args.policy,
        arm=args.arm,
        dataset=args.dataset,
        store=kg,
    )
    if not args.no_validate:
        conforms, _, results = validate_result_graph(graph, store=kg)
        n_viol = _violations_count(results)
        if not conforms or n_viol > 0:
            raise SystemExit(f"CQ10 SHACL validation failed ({n_viol} violation(s)): {results}")
    if args.verify_cq10:
        cq_res = query_cq10(graph, refs, base_store=kg)
        verify_cq10_matches_pipeline(cq_res, report_data, refs)

    print(serialize_turtle(graph), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
