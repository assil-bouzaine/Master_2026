"""Interactive what-if simulator for pumping, canal and crop-change scenarios (v5 plan R6.1).

Replays saved Hybrid-GNN v2 checkpoints through ``src/explain/whatif.py`` and
``src/explain/cropscenario.py`` without modifying model internals, input tables,
saved scenario files, or results caches. Test windows and scenario periods past
``2022-04-30`` are guarded by ``explain_tab.TEST_WINDOWS_OPEN`` (opened
2026-12-14 after Gate R4).
"""
from __future__ import annotations

from datetime import date
import hashlib
from html import escape
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pydeck as pdk
import streamlit as st

from src.config import DATASET, DATASET_DIR, INTERIM, PROCESSED
from src.dashboard import data, explain_tab
from src.dataset import canal_basins as CB
from src.dataset import crop_demand as CD
from src.explain import cropscenario, whatif
from src.models import hybrid_gnn as H


KIND_ORDER = {"pumping": 0, "canal": 1, "pumping+canal": 2, "crop": 3}
NEG_RGB = (178, 24, 43)
MID_RGB = (247, 247, 247)
POS_RGB = (33, 102, 172)

TEXT = {
    "en": {
        "title": "What-if mitigation simulator",
        "guard": "Target windows and scenario periods ending after 2022-04-30 are refused while the test period is closed (it opens once a dataset's runs are scored and its gate passes).",
        "source": "Scenario source",
        "stored": "Stored scenario",
        "custom": "Build your own",
        "stored_picker": "Stored scenario",
        "stored_locked_tag": "disabled: test period closed",
        "stored_locked_info": "Pre-registered 2023/2024 scenarios are listed below but disabled while the test period is closed (it opens once a dataset's runs are scored and its gate passes).",
        "stored_locked_error": "Scenario '{id}' has period {start}..{end}, which ends after 2022-04-30; it is disabled while the test period is closed.",
        "kind": "Scenario kind",
        "kind_labels": {
            "pumping": "Pumping",
            "canal": "Canal",
            "pumping+canal": "Pumping + canal",
            "crop": "Crop change (CQ16)",
        },
        "scenario_period": "Scenario period",
        "target_window": "Target evaluation window",
        "scenario_start": "Scenario period start",
        "scenario_end": "Scenario period end",
        "assumptions": "Assumptions",
        "ranking": "Connected-well ranking order",
        "ranking_labels": {
            "signed_desc": "Signed head change (largest rise first)",
            "abs_desc": "Absolute head change (largest magnitude first)",
        },
        "use": "Groundwater water use(s)",
        "unit_group": "Attributed aquifer group(s)",
        "confidence": "Attribution confidence level(s)",
        "confidence_help": "Only the engine's valid attribution levels (confident, probable, possible) are offered; leave empty for any rank-1 attribution.",
        "use_centre": "Restrict to facilities within a radius of a centre well",
        "radius_km": "Radius around centre well (km)",
        "factor": "Multiplicative factor",
        "canal_basins": "Export canal basin(s)",
        "crop_well": "Zone well (3 km CropDemandZone)",
        "base_crop": "Baseline crop class",
        "alt_crop": "Alternative crop class",
        "area_ha": "Substituted area (ha)",
        "gw_share": "Groundwater share(s) in [0, 1] (single value or comma-separated list)",
        "gw_share_help": "User-supplied ExpertHypothesis values; several shares produce side-by-side scenarios with no shared ranking.",
        "rf_fraction": "Return-flow fraction in [0, 1] (ExpertHypothesis, reported separately and not simulated)",
        "crop_metric": "CQ16 ranking metric",
        "gw_share_error": "Groundwater share must be a number or comma-separated numbers (e.g. 0.5 or 0.0, 0.5, 1.0).",
        "button": "Run what-if scenario",
        "busy": "Replaying Hybrid-GNN v2 under baseline and scenario inputs…",
        "timing_hint": "Measured on the 1-seed smoke run: ≈ 16–18 s for a first run (≈ 8–10 s after baseline preparation is cached; longer with multiple seeds). Results are cached per selection.",
        "run_time": "Scenario replay: {value:.2f} s (cached for these selections).",
        "caveat_heading": "Caveat",
        "map_title": "Spatial impact map — median head change over target window",
        "map_legend": "Median head change (m)",
        "map_help": "All 65 wells are shown. Connected wells follow a symmetric diverging scale centred at 0 m; grey marks unconnected wells (or wells outside this model run).",
        "outside_model": "not in this model run",
        "connected_status": "connected",
        "one_seed": "one seed: no spread",
        "no_connected": "No well's routed inputs changed in this scenario.",
        "connected_title": "Ranked connected wells",
        "unconnected_title": "Unconnected wells ({count}) — {status}",
        "channel_check": "Channel sum check: {verdict} (max |sum(channels) - Δh| = {err:.2e} m; tolerance {tol:.1e} m).",
        "pass": "PASSED",
        "fail": "FAILED",
        "weekly_title": "Weekly head change over target window",
        "weekly_well": "Connected well for weekly series",
        "weekly_median": "Median head change (m)",
        "weekly_band": "Seed min–max (m)",
        "weekly_y": "Head change (m)",
        "eligibility": "Zone eligibility",
        "eligible": "ELIGIBLE",
        "ineligible": "INELIGIBLE",
        "demand_title": "Irrigation demand change (LU-3, weekly & total)",
        "demand_total": "Total demand over scenario period: baseline {base:,.1f} m³ → alternative {alt:,.1f} m³ (Δd = {delta:+,.1f} m³ over {weeks} weeks, SAFRAN cell {cell}).",
        "demand_y": "Weekly demand change Δd (m³/week)",
        "multi_share_note": "Multiple groundwater shares provided: shown in separate blocks side by side with no shared ranking across shares.",
        "variant_title": "Groundwater share = {share} ({vid})",
        "pathway_summary": "Water-pathway summary (never netted)",
        "pot_abs": "Potential abstraction change ΔA (m³)",
        "req_abs": "Routed requested ΔA (m³)",
        "app_abs": "Applied abstraction change ΔA (m³)",
        "clipped": "Clipped at 0 m³/wk (m³)",
        "rf_change": "Return-flow change ΔR (m³)",
        "rf_status": "Return-flow status",
        "not_simulated_variant": "Model replay was not run for this variant ({reason}).",
        "missing_assumptions": "Missing required assumptions: {items}.",
        "cq16_section": "CQ16 RDF facts, SHACL validation and SPARQL query",
        "cq16_shacl": "CQ16 SHACL validation: {verdict} ({triples} triples, {violations} violations, {warnings} warnings).",
        "cq16_time": "CQ16 query time: context copy {context_copy:.1f} ms; SPARQL queries {queries:.1f} ms (total {total:.1f} ms).",
        "cq16_potential_note": "Note (T121): potentialAbstractionChangeM3 in the CQ16 query is the potential abstraction change (water_source_share × Δd) before facility allocation and 0 m³ clipping; applied ΔA appears above.",
        "cq16_status_title": "CQ16 status",
        "markdown": "Engine full report",
        "date_error": "The end date must be on or after the start date.",
        "error": "What-if simulation failed",
        "tooltip_well": "Well",
        "tooltip_status": "Status",
        "tooltip_rank": "Rank",
        "tooltip_median": "Median Δh",
        "tooltip_spread": "Seed spread",
        "tooltip_routed": "Routed Δinputs (10³ m³/wk)",
        "col_rank": "Rank",
        "col_code": "BSS code",
        "col_name": "Well name",
        "col_med": "Median Δh (m)",
        "col_mean": "Mean Δh (m)",
        "col_min": "Min Δh (m)",
        "col_max": "Max Δh (m)",
        "col_spread": "Seed min–max",
        "col_score": "Ranking score",
        "col_metric": "Ranking metric",
        "col_pathways": "Moved pathways",
        "col_status": "Status",
        "expert_hyp": "ExpertHypothesis (user value, no external source)",
        "allocation": "Allocation rule",
    },
    "fr": {
        "title": "Simulateur de scénarios d'atténuation",
        "guard": "Les fenêtres cibles et périodes de scénario se terminant après le 2022-04-30 sont refusées tant que la période de test est fermée (elle ouvre une fois les simulations du jeu de données évaluées et sa porte validée).",
        "source": "Source du scénario",
        "stored": "Scénario enregistré",
        "custom": "Construire un scénario",
        "stored_picker": "Scénario enregistré",
        "stored_locked_tag": "désactivé : période de test fermée",
        "stored_locked_info": "Les scénarios pré-enregistrés 2023/2024 sont affichés ci-dessous mais désactivés tant que la période de test est fermée (elle ouvre une fois les simulations du jeu de données évaluées et sa porte validée).",
        "stored_locked_error": "Le scénario « {id} » couvre {start}..{end}, au-delà du 2022-04-30 ; il est désactivé tant que la période de test est fermée.",
        "kind": "Type de scénario",
        "kind_labels": {
            "pumping": "Prélèvements",
            "canal": "Canaux",
            "pumping+canal": "Prélèvements + canaux",
            "crop": "Changement de culture (CQ16)",
        },
        "scenario_period": "Période du scénario",
        "target_window": "Fenêtre d'évaluation cible",
        "scenario_start": "Début de la période du scénario",
        "scenario_end": "Fin de la période du scénario",
        "assumptions": "Hypothèses",
        "ranking": "Ordre de classement des puits reliés",
        "ranking_labels": {
            "signed_desc": "Variation signée (plus forte hausse en premier)",
            "abs_desc": "Variation absolue (plus forte amplitude en premier)",
        },
        "use": "Usage(s) d'eau souterraine",
        "unit_group": "Groupe(s) aquifère(s) attribué(s)",
        "confidence": "Niveau(x) de confiance d'attribution",
        "confidence_help": "Seuls les niveaux valides du moteur (confident, probable, possible) sont proposés ; laisser vide pour accepter toute attribution de rang 1.",
        "use_centre": "Restreindre aux ouvrages dans un rayon autour d'un puits central",
        "radius_km": "Rayon autour du puits central (km)",
        "factor": "Facteur multiplicatif",
        "canal_basins": "Bassin(s) de canaux de l'export",
        "crop_well": "Puits de zone (CropDemandZone de 3 km)",
        "base_crop": "Classe de culture de référence",
        "alt_crop": "Classe de culture alternative",
        "area_ha": "Surface substituée (ha)",
        "gw_share": "Part(s) souterraine(s) dans [0, 1] (valeur unique ou liste séparée par des virgules)",
        "gw_share_help": "Valeurs ExpertHypothesis fournies par l'utilisateur ; plusieurs parts donnent des scénarios côte à côte sans classement commun.",
        "rf_fraction": "Fraction de retour d'irrigation dans [0, 1] (ExpertHypothesis, affichée séparément et non simulée)",
        "crop_metric": "Métrique de classement CQ16",
        "gw_share_error": "La part souterraine doit être un nombre ou une liste de nombres séparés par des virgules (ex. 0.5 ou 0.0, 0.5, 1.0).",
        "button": "Lancer le scénario",
        "busy": "Rejeu de Hybrid-GNN v2 sur les entrées de référence et du scénario…",
        "timing_hint": "Mesuré sur la simulation de contrôle à 1 départ : ≈ 16–18 s au premier lancement (≈ 8–10 s une fois la référence en cache ; plus long avec plusieurs départs). Résultats mis en cache pour cette sélection.",
        "run_time": "Rejeu du scénario : {value:.2f} s (en cache pour cette sélection).",
        "caveat_heading": "Avertissement",
        "map_title": "Carte d'impact spatial — variation médiane de niveau sur la fenêtre cible",
        "map_legend": "Variation médiane de niveau (m)",
        "map_help": "Les 65 puits sont affichés. Les puits reliés suivent une échelle divergente symétrique centrée sur 0 m ; le gris indique les puits non reliés (ou absents de cette simulation).",
        "outside_model": "absent de cette simulation",
        "connected_status": "relié",
        "one_seed": "un seul départ : pas de dispersion",
        "no_connected": "Aucune entrée acheminée n'a changé pour les piézomètres dans ce scénario.",
        "connected_title": "Piézomètres reliés classés",
        "unconnected_title": "Piézomètres non reliés ({count}) — {status}",
        "channel_check": "Vérification de somme par canal : {verdict} (max |somme(canaux) - Δh| = {err:.2e} m ; tolérance {tol:.1e} m).",
        "pass": "RÉUSSIE",
        "fail": "ÉCHEC",
        "weekly_title": "Variation hebdomadaire de niveau sur la fenêtre cible",
        "weekly_well": "Puits relié pour la série hebdomadaire",
        "weekly_median": "Variation médiane (m)",
        "weekly_band": "Min–max entre départs (m)",
        "weekly_y": "Variation de niveau (m)",
        "eligibility": "Éligibilité de la zone",
        "eligible": "ÉLIGIBLE",
        "ineligible": "NON ÉLIGIBLE",
        "demand_title": "Variation de demande d'irrigation (LU-3, hebdomadaire et totale)",
        "demand_total": "Demande totale sur la période du scénario : référence {base:,.1f} m³ → alternative {alt:,.1f} m³ (Δd = {delta:+,.1f} m³ sur {weeks} semaines, maille SAFRAN {cell}).",
        "demand_y": "Variation hebdomadaire Δd (m³/sem)",
        "multi_share_note": "Plusieurs parts souterraines fournies : présentées dans des blocs séparés côte à côte sans classement commun entre parts.",
        "variant_title": "Part souterraine = {share} ({vid})",
        "pathway_summary": "Bilan des voies d'effet (jamais compensées)",
        "pot_abs": "Variation potentielle de prélèvement ΔA (m³)",
        "req_abs": "ΔA acheminé demandé (m³)",
        "app_abs": "Variation appliquée de prélèvement ΔA (m³)",
        "clipped": "Écrêté à 0 m³/sem (m³)",
        "rf_change": "Variation de retour d'irrigation ΔR (m³)",
        "rf_status": "Statut du retour d'irrigation",
        "not_simulated_variant": "Le rejeu du modèle n'a pas été exécuté pour cette variante ({reason}).",
        "missing_assumptions": "Hypothèses requises manquantes : {items}.",
        "cq16_section": "Faits RDF CQ16, validation SHACL et requête SPARQL",
        "cq16_shacl": "Validation SHACL CQ16 : {verdict} ({triples} triplets, {violations} violations, {warnings} avertissements).",
        "cq16_time": "Temps de requête CQ16 : copie du contexte {context_copy:.1f} ms ; requêtes SPARQL {queries:.1f} ms (total {total:.1f} ms).",
        "cq16_potential_note": "Note (T121) : potentialAbstractionChangeM3 dans la requête CQ16 est la variation potentielle de prélèvement (part_souterraine × Δd) avant répartition sur les ouvrages et écrêtage à 0 m³ ; ΔA appliqué figure ci-dessus.",
        "cq16_status_title": "Statut CQ16",
        "markdown": "Rapport complet du moteur",
        "date_error": "La date de fin doit être égale ou postérieure à la date de début.",
        "error": "Échec de la simulation de scénario",
        "tooltip_well": "Puits",
        "tooltip_status": "Statut",
        "tooltip_rank": "Rang",
        "tooltip_median": "Δh médian",
        "tooltip_spread": "Dispersion départs",
        "tooltip_routed": "Δentrées acheminées (10³ m³/sem)",
        "col_rank": "Rang",
        "col_code": "Code BSS",
        "col_name": "Nom du puits",
        "col_med": "Δh médian (m)",
        "col_mean": "Δh moyen (m)",
        "col_min": "Δh min (m)",
        "col_max": "Δh max (m)",
        "col_spread": "Min–max départs",
        "col_score": "Score de classement",
        "col_metric": "Métrique de classement",
        "col_pathways": "Voies modifiées",
        "col_status": "Statut",
        "expert_hyp": "ExpertHypothesis (valeur utilisateur, sans source externe)",
        "allocation": "Règle de répartition",
    },
}


def scenario_kind(scenario):
    """Identify whether a validated scenario is pumping, canal, combined, or crop."""
    if scenario.get("kind") == "crop_change":
        return "crop"
    stresses = {ch["stress"] for ch in scenario.get("changes", [])}
    if stresses == {"pumping"}:
        return "pumping"
    if stresses == {"canal"}:
        return "canal"
    return "pumping+canal"


def scenario_period(scenario):
    """Return ``(start_iso, end_iso)`` spanning a what-if or crop-change scenario."""
    if scenario.get("kind") == "crop_change":
        return scenario["period"]["start"], scenario["period"]["end"]
    starts = [ch["period"]["start"] for ch in scenario["changes"]]
    ends = [ch["period"]["end"] for ch in scenario["changes"]]
    return min(starts), max(ends)


def is_period_closed(period):
    """Return True when a period extends past validation end while test dates are closed."""
    if explain_tab.TEST_WINDOWS_OPEN:
        return False
    start, end = (date.fromisoformat(str(v)) for v in period)
    return max(start, end) > explain_tab.VALIDATION_END


def validate_whatif_windows(target, scenario, language="en"):
    """Enforce date order and the shared test-period guard."""
    text = TEXT[language]
    t_start, t_end = (date.fromisoformat(str(v)) for v in target)
    if t_end < t_start:
        raise ValueError(text["date_error"])
    if is_period_closed(target):
        raise ValueError(text["guard"])
    if scenario is not None:
        p_start_s, p_end_s = scenario_period(scenario)
        p_start, p_end = date.fromisoformat(p_start_s), date.fromisoformat(p_end_s)
        if p_end < p_start:
            raise ValueError(text["date_error"])
        if is_period_closed((p_start_s, p_end_s)):
            raise ValueError(text["guard"])
        allow = explain_tab.TEST_WINDOWS_OPEN
        if scenario.get("kind") == "crop_change":
            cropscenario.check_crop_window_allowed(target, scenario, allow_test_period=allow)
        else:
            whatif.check_window_allowed(target, scenario, allow_test_period=allow)


@st.cache_data(show_spinner=False)
def cached_stored_scenarios():
    """Load and validate all stored scenarios through the two engines."""
    entries = []
    for scen in whatif.list_scenarios():
        kind = scenario_kind(scen)
        period = scenario_period(scen)
        entries.append({"id": scen["id"], "kind": kind, "period": period, "scenario": scen})
    for scen in cropscenario.list_crop_scenarios():
        period = scenario_period(scen)
        entries.append({"id": scen["id"], "kind": "crop", "period": period, "scenario": scen})
    entries.sort(key=lambda e: (KIND_ORDER.get(e["kind"], 9), e["id"]))
    return entries


@st.cache_data(show_spinner=False)
def cached_pumping_options(dataset=DATASET):
    """Read distinct groundwater uses, unit groups and valid confidences from engine tables."""
    pts = pd.read_parquet(DATASET_DIR / "pumping_points.parquet", columns=["code_ouvrage", "source"])
    gw_codes = set(pts.loc[pts["source"] == "groundwater", "code_ouvrage"].astype(str))
    pw = pd.read_parquet(DATASET_DIR / "pumping_weekly.parquet", columns=["code_ouvrage", "usage"])
    uses = sorted(pw.loc[pw["code_ouvrage"].isin(gw_codes), "usage"].dropna().astype(str).unique())

    attr = pd.read_parquet(INTERIM / "pump_unit_attribution.parquet", columns=["rank", "unit_group", "confidence"])
    primary = attr[attr["rank"] == 1] if "rank" in attr.columns else attr
    unit_groups = sorted(primary["unit_group"].dropna().astype(str).unique())
    raw_confs = sorted(primary["confidence"].dropna().astype(str).unique())
    # Keep only the confidence levels accepted by whatif.validate_scenario.
    conf_order = ["confident", "probable", "possible"]
    confidences = [c for c in conf_order if c in raw_confs and c in whatif.VALID_CONFIDENCES]
    return {"uses": uses, "unit_groups": unit_groups, "confidences": confidences}


@st.cache_data(show_spinner=False)
def cached_canal_basins(run_path, dataset=DATASET):
    """Read export canal basin nodes (``canal:<basin>``) for the chosen run's policy."""
    policy = "main"
    cfg_path = Path(run_path) / "config.json"
    if cfg_path.is_file():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            policy = cfg.get("policy") or "main"
        except (OSError, ValueError):
            policy = "main"
    for pol in (policy, "main"):
        nodes_path = PROCESSED / "kg" / f"export_{dataset}_{pol}" / "nodes.parquet"
        if nodes_path.is_file():
            nodes = pd.read_parquet(nodes_path, columns=["type", "code"])
            basins = sorted(nodes.loc[nodes["type"] == "canal", "code"].dropna().astype(str).unique())
            if basins:
                return basins
    return [f"canal:{b}" for b in CB.BASINS]


@st.cache_data(show_spinner=False)
def cached_crop_classes():
    """Read crop classes from ``configs/lu_crop_classes.csv`` via the engine's loader."""
    return list(CD.load_classes().index.astype(str))


def _short_hash(payload):
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:8]


def build_custom_pumping_scenario(uses, unit_groups, confidences, centre_well, radius_km, factor, period):
    """Construct and engine-validate a custom multiplicative pumping scenario."""
    selector = {}
    if uses:
        selector["use"] = list(uses)
    if unit_groups:
        selector["unit_group"] = list(unit_groups)
    if confidences:
        selector["confidence"] = list(confidences)
    if centre_well:
        selector["within_km_of_well"] = {"well": str(centre_well), "radius_km": float(radius_km)}

    start, end = str(period[0]), str(period[1])
    settings = {"kind": "pumping", "selector": selector, "factor": float(factor), "period": [start, end]}
    scen_id = f"custom_pumping_{_short_hash(settings)}"

    parts_en, parts_fr = [], []
    if uses:
        parts_en.append(f"use in ({', '.join(uses)})")
        parts_fr.append(f"usage dans ({', '.join(uses)})")
    if unit_groups:
        parts_en.append(f"unit group in ({', '.join(unit_groups)})")
        parts_fr.append(f"groupe aquifère dans ({', '.join(unit_groups)})")
    if confidences:
        parts_en.append(f"attribution confidence in ({', '.join(confidences)})")
        parts_fr.append(f"confiance d'attribution dans ({', '.join(confidences)})")
    if centre_well:
        parts_en.append(f"within {float(radius_km):g} km of {centre_well}")
        parts_fr.append(f"à moins de {float(radius_km):g} km de {centre_well}")
    desc_en = "; ".join(parts_en) or "no filter"
    desc_fr = " ; ".join(parts_fr) or "aucun filtre"
    factor_f = float(factor)

    raw = {
        "id": scen_id,
        "title_en": f"Custom pumping x{factor_f:.2f} ({desc_en}; {start} to {end})",
        "title_fr": f"Prélèvements personnalisés x{factor_f:.2f} ({desc_fr} ; {start} au {end})",
        "assumptions": {
            "en": [
                f"Groundwater abstraction at facilities matching {desc_en} is multiplied by {factor_f:.2f} "
                f"during {start} to {end}; all other weeks, facilities, weather, river, and canal inputs are unchanged.",
                "Model parameters, graph structure, and fixed training-period centres stay identical to the "
                "baseline checkpoint; only the routed pumping series change.",
                "Pumping effects in this model are identified from between-year and between-well variation "
                "under the dataset's seasonal pumping spread, not from a controlled field experiment.",
                "Only wells connected to the selected facilities in the model's graph can move; unconnected "
                "wells have zero change by construction, not evidence of no physical effect.",
            ],
            "fr": [
                f"Les prélèvements souterrains des ouvrages correspondant à {desc_fr} sont multipliés par "
                f"{factor_f:.2f} du {start} au {end} ; toutes les autres semaines, ouvrages, forçages "
                "météorologiques, cours d'eau et canaux restent inchangés.",
                "Les paramètres du modèle, la structure du graphe et les centres fixes de la période "
                "d'apprentissage restent identiques au modèle de référence ; seules les séries de "
                "prélèvements acheminées changent.",
                "Les effets de prélèvement de ce modèle sont identifiés à partir de la variabilité "
                "interannuelle et inter-ouvrages sous le profil saisonnier du jeu de données, et non "
                "d'une expérience de terrain.",
                "Seuls les piézomètres reliés aux ouvrages sélectionnés dans le graphe du modèle peuvent "
                "réagir ; les piézomètres non reliés ont une variation nulle par construction, et non "
                "la preuve d'une absence d'effet physique.",
            ],
        },
        "changes": [
            {
                "stress": "pumping",
                "selector": selector,
                "factor": factor_f,
                "period": {"start": start, "end": end},
            }
        ],
    }
    return whatif.load_scenario(raw)


def build_custom_canal_scenario(basins, factor, period):
    """Construct and engine-validate a custom multiplicative canal scenario."""
    basin_list = list(basins)
    start, end = str(period[0]), str(period[1])
    factor_f = float(factor)
    settings = {"kind": "canal", "basin": basin_list, "factor": factor_f, "period": [start, end]}
    scen_id = f"custom_canal_{_short_hash(settings)}"
    b_text = ", ".join(basin_list) if basin_list else "none"

    raw = {
        "id": scen_id,
        "title_en": f"Custom canal ({b_text}) x{factor_f:.2f} ({start} to {end})",
        "title_fr": f"Canaux personnalisés ({b_text}) x{factor_f:.2f} ({start} au {end})",
        "assumptions": {
            "en": [
                f"The river-basin canal diversion series ({b_text}) is multiplied by {factor_f:.2f} "
                f"during {start} to {end}; all other basins, weeks, weather, pumping, and river inputs are unchanged.",
                "Model parameters, graph structure, and fixed training-period centres stay identical to the "
                "baseline checkpoint; only the routed canal input changes.",
                "Canal volumes are annual BNPE intake totals spread over April-October by the local climatic "
                "deficit, and serve as a proxy for conveyance seepage and irrigation return flow rather than "
                "a gauged canal discharge.",
                f"Only wells carrying a canal edge for {b_text} in the model's graph can move; unconnected "
                "wells have zero change by construction, not evidence of no physical effect.",
            ],
            "fr": [
                f"La série de dérivations des canaux ({b_text}) est multipliée par {factor_f:.2f} du "
                f"{start} au {end} ; tous les autres bassins, semaines, forçages météorologiques, "
                "prélèvements et cours d'eau restent inchangés.",
                "Les paramètres du modèle, la structure du graphe et les centres fixes de la période "
                "d'apprentissage restent identiques au modèle de référence ; seule l'entrée canal acheminée change.",
                "Les volumes des canaux sont des totaux annuels BNPE répartis d'avril à octobre selon le "
                "déficit climatique local, utilisés comme indicateur des pertes en réseau et retours "
                "d'irrigation plutôt que comme débit jaugé.",
                f"Seuls les piézomètres reliés à {b_text} dans le graphe du modèle peuvent réagir ; les "
                "piézomètres non reliés ont une variation nulle par construction, et non la preuve d'une "
                "absence d'effet physique.",
            ],
        },
        "changes": [
            {
                "stress": "canal",
                "selector": {"basin": basin_list},
                "factor": factor_f,
                "period": {"start": start, "end": end},
            }
        ],
    }
    return whatif.load_scenario(raw)


def parse_gw_shares(raw_text, language="en"):
    """Parse one groundwater share or a comma-separated list of shares."""
    cleaned = str(raw_text).strip()
    if not cleaned:
        return None
    parts = [part.strip() for part in cleaned.split(",")]
    if any(not part for part in parts):
        raise ValueError(TEXT[language]["gw_share_error"])
    values = []
    for part in parts:
        try:
            values.append(float(part))
        except ValueError as err:
            raise ValueError(TEXT[language]["gw_share_error"]) from err
    return values[0] if len(values) == 1 else values


def build_custom_crop_scenario(
    zone_well, baseline_crop, alternative_crop, area_ha, gw_shares, return_flow_fraction, ranking_metric, period
):
    """Construct and engine-validate a custom CQ16 crop-change scenario.

    Both user-supplied assumptions carry ``evidence_kind: "ExpertHypothesis"``
    and never an external ``source``.
    """
    start, end = str(period[0]), str(period[1])
    area_f = float(area_ha)
    rf_f = float(return_flow_fraction) if return_flow_fraction is not None else None
    settings = {
        "kind": "crop_change",
        "zone_well": str(zone_well),
        "baseline_crop_class": str(baseline_crop),
        "alternative_crop_class": str(alternative_crop),
        "substituted_area_ha": area_f,
        "water_source_share": gw_shares,
        "return_flow_fraction": rf_f,
        "ranking_metric": str(ranking_metric),
        "period": [start, end],
    }
    scen_id = f"custom_crop_{_short_hash(settings)}"

    shares_list = gw_shares if isinstance(gw_shares, list) else ([gw_shares] if gw_shares is not None else [])
    shares_text = ", ".join(f"{s:g}" for s in shares_list) if shares_list else "missing"
    rf_text = f"{rf_f:g}" if rf_f is not None else "missing"

    ws_spec = {"value": gw_shares, "evidence_kind": "ExpertHypothesis"} if gw_shares is not None else None
    rf_spec = {"value": rf_f, "evidence_kind": "ExpertHypothesis"} if rf_f is not None else None

    raw = {
        "kind": "crop_change",
        "id": scen_id,
        "title_en": (
            f"Custom crop change ({zone_well}): replace {area_f:g} ha of {baseline_crop} "
            f"with {alternative_crop} ({start} to {end})"
        ),
        "title_fr": (
            f"Changement de culture personnalisé ({zone_well}) : remplacer {area_f:g} ha de "
            f"{baseline_crop} par {alternative_crop} ({start} au {end})"
        ),
        "zone_well": str(zone_well),
        "baseline_crop_class": str(baseline_crop),
        "alternative_crop_class": str(alternative_crop),
        "substituted_area_ha": area_f,
        "period": {"start": start, "end": end},
        "ranking_metric": str(ranking_metric),
        "assumptions": {
            "water_source_share": ws_spec,
            "return_flow_fraction": rf_spec,
            "en": [
                f"Replaces {area_f:.2f} ha of {baseline_crop} with {alternative_crop} in the 3 km "
                f"CropDemandZone around {zone_well} during {start} to {end}; all other land use, "
                "weather, river, canal, and non-irrigation pumping inputs are unchanged.",
                f"Assumes groundwater share(s) = {shares_text} (ExpertHypothesis) and return-flow "
                f"fraction = {rf_text} (ExpertHypothesis, reported separately and not simulated).",
                "Model parameters, graph structure, and fixed training-period centres stay identical "
                "to the baseline checkpoint; only the routed irrigation pumping deltas change.",
                "Only wells connected to the zone's groundwater irrigation facilities in the model's "
                "graph can move; unconnected wells have zero change by construction, not evidence of "
                "no physical effect.",
            ],
            "fr": [
                f"Remplace {area_f:.2f} ha de {baseline_crop} par {alternative_crop} dans la zone de "
                f"demande de 3 km autour de {zone_well} du {start} au {end} ; toutes les autres "
                "cultures, la météo, les cours d'eau, les canaux et les autres prélèvements restent inchangés.",
                f"Suppose une part souterraine = {shares_text} (ExpertHypothesis) et une fraction de "
                f"retour = {rf_text} (ExpertHypothesis, affichée séparément et non simulée).",
                "Les paramètres du modèle, la structure du graphe et les centres fixes de la période "
                "d'apprentissage restent identiques au modèle de référence ; seuls les deltas de "
                "prélèvements d'irrigation acheminés changent.",
                "Seuls les piézomètres reliés aux ouvrages d'irrigation souterraine de la zone dans "
                "le graphe du modèle peuvent réagir ; les piézomètres non reliés ont une variation "
                "nulle par construction, et non la preuve d'une absence d'effet physique.",
            ],
        },
    }
    return cropscenario.load_crop_scenario(raw)


@st.cache_resource(show_spinner=False)
def cached_baseline_prep(run_path):
    """Prepare the unchanged baseline inputs once per run to speed up repeat scenarios."""
    cfg = json.loads((Path(run_path) / "config.json").read_text(encoding="utf-8"))
    return H.prepare(H.args_from_config(cfg), verbose=False)


@st.cache_data(show_spinner=False)
def cached_whatif_run(run_path, scenario_json, target, ranking, allow_test_period):
    """Run and cache a pumping/canal scenario keyed by (run, sorted JSON, window, ranking)."""
    scen = whatif.load_scenario(json.loads(scenario_json))
    whatif.check_window_allowed(target, scen, allow_test_period=allow_test_period)
    base_prep = cached_baseline_prep(run_path)
    return whatif.run_scenario(
        run_path,
        scen,
        target,
        ranking=ranking,
        dataset="v5",
        allow_test_period=allow_test_period,
        baseline_prep=base_prep,
    )


@st.cache_data(show_spinner=False)
def cached_crop_run(run_path, scenario_json, target, ranking, allow_test_period):
    """Run and cache a CQ16 crop-change scenario keyed by (run, sorted JSON, window, ranking)."""
    scen = cropscenario.load_crop_scenario(json.loads(scenario_json))
    cropscenario.check_crop_window_allowed(target, scen, allow_test_period=allow_test_period)
    base_prep = cached_baseline_prep(run_path)
    return cropscenario.run_crop_scenario(
        run_path,
        scen,
        target=target,
        ranking=ranking,
        dataset="v5",
        allow_test_period=allow_test_period,
        baseline_prep=base_prep,
    )


@st.cache_data(show_spinner=False)
def cached_cq16_facts(run_path, scenario_json, target, ranking, allow_test_period, _store):
    """Build, SHACL-validate, and query CQ16 RDF facts on the loaded graph store."""
    run_result = cached_crop_run(run_path, scenario_json, target, ranking, allow_test_period)
    graph, refs = cropscenario.build_cq16_graph(run_result, store=_store)
    conforms, _, sh_res = cropscenario.validate_cq16_graph(graph, store=_store)
    cq16 = cropscenario.query_cq16(graph, refs, base_store=_store)
    return {
        "conforms": bool(conforms),
        "triples": int(len(graph)),
        "violations": int(cropscenario._violations_count(sh_res)),
        "warnings": int(cropscenario._warnings_count(sh_res)),
        "shacl_results": dict(sh_res),
        "cq16": cq16,
    }


def diverging_color(value, limit):
    """Map a head change in ``[-limit, +limit]`` to a RdBu diverging RGB triplet."""
    if not math.isfinite(value) or limit <= 0.0:
        return list(MID_RGB)
    t = max(-1.0, min(1.0, float(value) / float(limit)))
    end = POS_RGB if t >= 0.0 else NEG_RGB
    w = abs(t)
    return [int(round(MID_RGB[i] + w * (end[i] - MID_RGB[i]))) for i in range(3)]


def build_impact_map_points(wells_table, by_well, n_seeds, language):
    """Join all 65 wells with scenario results, returning ``(points_df, sym_limit)``."""
    text = TEXT[language]
    base = wells_table[["code_bss", "libelle_pe", "x", "y"]].copy()
    if by_well.empty:
        merged = base.copy()
        merged["connected"] = pd.NA
    else:
        keep = [
            "code_bss",
            "connected",
            "rank",
            "delta_head_median_m",
            "delta_head_min_m",
            "delta_head_max_m",
            "delta_pump_gw_thousand_m3_wk",
            "delta_pump_un_thousand_m3_wk",
            "delta_canal_thousand_m3_wk",
            f"status_note_{language}",
        ]
        avail = [c for c in keep if c in by_well.columns]
        merged = base.merge(by_well[avail], on="code_bss", how="left", validate="one_to_one")

    conn_mask = merged["connected"].eq(True)
    if conn_mask.any():
        limit = float(merged.loc[conn_mask, "delta_head_median_m"].abs().max())
    else:
        limit = 0.0

    rows = []
    for row in merged.itertuples(index=False):
        name = escape(str(row.libelle_pe)) if pd.notna(row.libelle_pe) else escape(str(row.code_bss))
        code = escape(str(row.code_bss))
        in_model = pd.notna(row.connected)
        is_conn = bool(row.connected) if in_model else False

        if not in_model:
            color = list(data.GREY)
            status_txt = escape(text["outside_model"])
            rank_txt = "—"
            med_txt = "—"
            spread_txt = "—"
            routed_txt = "—"
        elif not is_conn:
            color = list(data.GREY)
            note = getattr(row, f"status_note_{language}", whatif.NOT_CONNECTED_NOTE[language])
            status_txt = escape(str(note or whatif.NOT_CONNECTED_NOTE[language]))
            rank_txt = "—"
            med_txt = "0.0000 m"
            spread_txt = escape(text["one_seed"]) if n_seeds == 1 else "0.0000 .. 0.0000 m"
            routed_txt = "pump_gw: 0.00, pump_un: 0.00, canal: 0.00"
        else:
            med = float(row.delta_head_median_m)
            lo = float(row.delta_head_min_m)
            hi = float(row.delta_head_max_m)
            color = diverging_color(med, limit)
            status_txt = escape(text["connected_status"])
            rank_txt = f"#{int(row.rank)}" if pd.notna(row.rank) else "—"
            med_txt = f"{med:+.4f} m"
            spread_txt = (
                escape(text["one_seed"]) if n_seeds == 1 else f"{lo:+.4f} .. {hi:+.4f} m"
            )
            routed_txt = (
                f"pump_gw: {float(row.delta_pump_gw_thousand_m3_wk):+.2f}, "
                f"pump_un: {float(row.delta_pump_un_thousand_m3_wk):+.2f}, "
                f"canal: {float(row.delta_canal_thousand_m3_wk):+.2f}"
            )

        rows.append(
            {
                "code_bss": str(row.code_bss),
                "x": float(row.x),
                "y": float(row.y),
                "color": color,
                "well_label": f"{name} ({code})",
                "status_text": status_txt,
                "rank_text": rank_txt,
                "median_text": med_txt,
                "spread_text": spread_txt,
                "routed_text": routed_txt,
            }
        )
    return pd.DataFrame(rows), limit


def render_impact_map(wells_table, by_well, n_seeds, language, key_suffix):
    """Render the 65-well pydeck spatial impact map with a numeric diverging legend."""
    text = TEXT[language]
    st.subheader(text["map_title"])
    points, limit = build_impact_map_points(wells_table, by_well, n_seeds, language)
    tooltip = "<br/>".join(
        f"<b>{escape(text[label])}</b>: {{{col}}}"
        for label, col in (
            ("tooltip_well", "well_label"),
            ("tooltip_status", "status_text"),
            ("tooltip_rank", "rank_text"),
            ("tooltip_median", "median_text"),
            ("tooltip_spread", "spread_text"),
            ("tooltip_routed", "routed_text"),
        )
    )
    deck = pdk.Deck(
        layers=[
            pdk.Layer(
                "ScatterplotLayer",
                points,
                get_position=["x", "y"],
                get_fill_color="color",
                get_line_color=[60, 60, 60],
                stroked=True,
                line_width_min_pixels=1,
                get_radius=130,
                radius_min_pixels=5,
                pickable=True,
            )
        ],
        initial_view_state=pdk.ViewState(
            latitude=float(wells_table["y"].mean()),
            longitude=float(wells_table["x"].mean()),
            zoom=9.5,
        ),
        map_provider="carto",
        map_style=pdk.map_styles.LIGHT,
        tooltip={"html": tooltip},
    )
    st.pydeck_chart(deck, key=f"whatif_map_{key_suffix}")
    st.caption(text["map_help"])
    legend_items = [
        (f"{-limit:+.4f} m", NEG_RGB),
        ("0.0000 m", MID_RGB),
        (f"{+limit:+.4f} m", POS_RGB),
        (whatif.NOT_CONNECTED_NOTE[language], data.GREY),
    ]
    st.markdown(f"**{text['map_legend']}**")
    st.markdown(
        " &nbsp; ".join(
            f'<span style="color:rgb({rgb[0]},{rgb[1]},{rgb[2]})">●</span> {escape(label)}'
            for label, rgb in legend_items
        ),
        unsafe_allow_html=True,
    )


def connected_wells_table(by_well, wells_table, channels, n_seeds, language):
    """Build the full-precision ranked table of connected wells with additive channel columns."""
    text = TEXT[language]
    conn = by_well[by_well["connected"]].copy()
    if conn.empty:
        return pd.DataFrame()
    names = wells_table.set_index("code_bss")["libelle_pe"].fillna("").to_dict()
    out = pd.DataFrame(
        {
            "rank": conn["rank"].astype(int),
            "code_bss": conn["code_bss"].astype(str),
            "libelle_pe": [names.get(c, c) or c for c in conn["code_bss"]],
            "delta_head_median_m": conn["delta_head_median_m"].astype(float),
            "delta_head_mean_m": conn["delta_head_mean_m"].astype(float),
            "delta_head_min_m": conn["delta_head_min_m"].astype(float),
            "delta_head_max_m": conn["delta_head_max_m"].astype(float),
            "seed_spread": [
                text["one_seed"] if n_seeds == 1 else f"{lo:+.4f} .. {hi:+.4f} m"
                for lo, hi in zip(conn["delta_head_min_m"], conn["delta_head_max_m"])
            ],
        }
    )
    if "ranking_score" in conn.columns:
        out["ranking_score"] = conn["ranking_score"].astype(float)
    if "ranking_metric_cq16" in conn.columns:
        out["ranking_metric_cq16"] = conn["ranking_metric_cq16"].astype(str)
    out["moved_pathways"] = conn["moved_pathways"].astype(str)
    for col in (
        "delta_pump_gw_thousand_m3_wk",
        "delta_pump_un_thousand_m3_wk",
        "delta_canal_thousand_m3_wk",
    ):
        if col in conn.columns:
            out[col] = conn[col].astype(float)
    for ch in channels:
        col = f"delta_ch_{ch}_mean_m"
        if col in conn.columns:
            out[col] = conn[col].astype(float)
    return out.reset_index(drop=True)


def unconnected_wells_table(by_well, wells_table, language):
    """Build the unconnected-wells table carrying the engine's exact status wording."""
    unconn = by_well[~by_well["connected"]].copy()
    if unconn.empty:
        return pd.DataFrame()
    names = wells_table.set_index("code_bss")["libelle_pe"].fillna("").to_dict()
    note_col = f"status_note_{language}"
    notes = (
        unconn[note_col].astype(str).tolist()
        if note_col in unconn.columns
        else [whatif.NOT_CONNECTED_NOTE[language]] * len(unconn)
    )
    return pd.DataFrame(
        {
            "code_bss": unconn["code_bss"].astype(str),
            "libelle_pe": [names.get(c, c) or c for c in unconn["code_bss"]],
            "status": notes,
            "delta_head_median_m": unconn["delta_head_median_m"].astype(float),
        }
    ).reset_index(drop=True)


def weekly_head_figure(weekly, code_bss, target, language):
    """Plot weekly head change over ``target`` (median over seeds with min–max band)."""
    text = TEXT[language]
    weeks = pd.DatetimeIndex(weekly["weeks"])
    mask = (weeks >= pd.Timestamp(target[0])) & (weeks <= pd.Timestamp(target[1]))
    sel_weeks = weeks[mask]
    well_idx = weekly["codes"].index(code_bss)
    arr = np.asarray(weekly["delta_head_m"], dtype=np.float64)[:, well_idx, mask]
    med = np.median(arr, axis=0)
    lo = np.min(arr, axis=0)
    hi = np.max(arr, axis=0)

    fig = go.Figure()
    if arr.shape[0] > 1:
        fig.add_trace(
            go.Scatter(
                x=sel_weeks,
                y=hi,
                mode="lines",
                line={"width": 0},
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=sel_weeks,
                y=lo,
                mode="lines",
                line={"width": 0},
                fill="tonexty",
                fillcolor="rgba(33, 102, 172, 0.22)",
                name=text["weekly_band"],
            )
        )
    fig.add_trace(
        go.Scatter(
            x=sel_weeks,
            y=med,
            mode="lines+markers",
            line={"color": "rgb(33, 102, 172)", "width": 2},
            name=text["weekly_median"],
        )
    )
    fig.add_hline(y=0.0, line_dash="dash", line_color="gray", line_width=1)
    fig.update_layout(
        xaxis_title=text["target_window"],
        yaxis_title=text["weekly_y"],
        margin={"l": 0, "r": 0, "t": 16, "b": 0},
    )
    return fig


def render_whatif_block(result, wells_table, language, key_suffix, by_well_override=None):
    """Render map, ranked connected table, unconnected table, channel check, and weekly chart."""
    text = TEXT[language]
    by_well = by_well_override if by_well_override is not None else result["by_well"]
    n_seeds = int(result["n_seeds"])
    channels = list(result["channels"])

    render_impact_map(wells_table, by_well, n_seeds, language, key_suffix)

    conn_df = connected_wells_table(by_well, wells_table, channels, n_seeds, language)
    unconn_df = unconnected_wells_table(by_well, wells_table, language)

    st.subheader(text["connected_title"])
    if conn_df.empty:
        st.info(text["no_connected"])
    else:
        st.dataframe(conn_df, hide_index=True, key=f"whatif_connected_{key_suffix}")
        if n_seeds == 1:
            st.caption(text["one_seed"])

    if not unconn_df.empty:
        note = whatif.NOT_CONNECTED_NOTE[language]
        st.markdown(f"**{text['unconnected_title'].format(count=len(unconn_df), status=note)}**")
        st.dataframe(unconn_df, hide_index=True, key=f"whatif_unconnected_{key_suffix}")

    chk = result["channel_check"]
    verdict = text["pass"] if chk["passed"] else text["fail"]
    st.caption(
        text["channel_check"].format(verdict=verdict, err=chk["max_abs_err_m"], tol=chk["tol_m"])
    )

    if not conn_df.empty:
        st.subheader(text["weekly_title"])
        codes = conn_df["code_bss"].tolist()
        labels = {
            row.code_bss: f"#{int(row.rank)} {row.libelle_pe} ({row.code_bss})"
            for row in conn_df.itertuples(index=False)
        }
        chosen = st.selectbox(
            text["weekly_well"],
            codes,
            format_func=lambda c: labels[c],
            key=f"whatif_weekly_well_{key_suffix}",
        )
        fig = weekly_head_figure(result["weekly"], chosen, result["target"], language)
        st.plotly_chart(fig, key=f"whatif_weekly_chart_{key_suffix}")
        if n_seeds == 1:
            st.caption(text["one_seed"])


def render_assumptions_list(statements, language):
    text = TEXT[language]
    st.markdown(f"**{text['assumptions']}**")
    for item in statements:
        st.markdown(f"- {item}")


def _crop_assumption_lines(scen, language):
    """Format a crop scenario's structured assumptions and text notes in ``language``."""
    text = TEXT[language]
    assump = scen["assumptions"]
    lines = []
    ws = assump.get("water_source_share")
    if ws is not None:
        ev = ws.get("source") or text["expert_hyp"]
        vals = ", ".join(f"{v:g}" for v in ws["value"])
        lines.append(f"water_source_share = [{vals}] ({ev})")
    rf = assump.get("return_flow_fraction")
    if rf is not None:
        ev = rf.get("source") or text["expert_hyp"]
        lines.append(
            f"return_flow_fraction = {rf['value']:g} ({ev}; {cropscenario.RETURN_FLOW_NOTE[language]})"
        )
    cl = assump.get("climate_case")
    if cl is not None:
        lines.append(cl.get(f"label_{language}") or f"climate_case = {cl['value']:g}")
    lines.append(f"{text['allocation']}: {cropscenario.ALLOCATION_RULE[language]}")
    lines.extend(assump.get(language) or [])
    return lines


def render_whatif_results(result, wells_table, language):
    """Display pumping/canal scenario caveat, assumptions, map, tables, chart and full report."""
    text = TEXT[language]
    scen = result["scenario"]
    st.markdown(f"### {scen[f'title_{language}']}")
    st.info(f"**{text['caveat_heading']}:** {result['caveat'][language]}")
    render_assumptions_list(result["assumptions"][language], language)
    render_whatif_block(result, wells_table, language, key_suffix=scen["id"])
    with st.expander(text["markdown"]):
        st.markdown(f"```text\n{whatif.format_report(result, lang=language)}\n```")


def render_crop_results(result, cq16_answer, cq16_error, wells_table, language):
    """Display CQ16 crop-change caveat, assumptions, eligibility, demand, per-share blocks and CQ16 RDF."""
    text = TEXT[language]
    scen = result["scenario"]
    elig = result["eligibility"]
    dem = result["demand"]

    st.markdown(f"### {scen[f'title_{language}']}")
    st.info(f"**{text['caveat_heading']}:** {result['caveat'][language]}")
    render_assumptions_list(_crop_assumption_lines(scen, language), language)

    # Eligibility verdict and reason.
    st.subheader(text["eligibility"])
    verdict = text["eligible"] if elig["eligible"] else text["ineligible"]
    badge_color = "green" if elig["eligible"] else "red"
    st.badge(f"{text['eligibility']}: {verdict}", color=badge_color)
    st.markdown(elig[f"reason_{language}"])
    if result["missing_assumptions"]:
        st.warning(text["missing_assumptions"].format(items=", ".join(result["missing_assumptions"])))

    # Weekly and total irrigation demand change (LU-3).
    st.subheader(text["demand_title"])
    st.markdown(
        text["demand_total"].format(
            base=dem["total_demand_base_m3"],
            alt=dem["total_demand_alt_m3"],
            delta=dem["total_delta_demand_m3"],
            weeks=dem["n_weeks"],
            cell=dem["cell_id"],
        )
    )
    weekly_dem = dem["weekly"][["week", "demand_base_m3", "demand_alt_m3", "delta_demand_m3"]].copy()
    fig_dem = go.Figure(
        go.Bar(x=weekly_dem["week"], y=weekly_dem["delta_demand_m3"], name="Δd (m³/week)")
    )
    fig_dem.update_layout(
        xaxis_title=text["scenario_period"],
        yaxis_title=text["demand_y"],
        margin={"l": 0, "r": 0, "t": 12, "b": 0},
    )
    st.plotly_chart(fig_dem, key=f"whatif_crop_demand_chart_{scen['id']}")
    st.dataframe(weekly_dem, hide_index=True, key=f"whatif_crop_demand_{scen['id']}")

    if result["multi_share"]:
        st.info(text["multi_share_note"])

    # Separate block per groundwater share (no shared ranking across shares).
    for var in result["variants"]:
        vid = var["variant_id"]
        share_str = f"{var['water_source_share']:.0%}" if var["water_source_share"] is not None else "—"
        st.markdown(f"#### {text['variant_title'].format(share=share_str, vid=vid)}")
        st.caption(var["pathway_report"])

        pathway_rows = [
            {
                "variant_id": vid,
                "water_source_share": var["water_source_share"],
                "delta_demand_m3": var["delta_demand_m3"],
                "abstraction_change_potential_m3": var["abstraction_change_potential_m3"],
                "abstraction_change_routed_requested_m3": var["abstraction_change_routed_requested_m3"],
                "abstraction_change_applied_m3": var["abstraction_change_applied_m3"],
                "clipped_m3": var["clipped_m3"],
                "n_clipped_cells": var["n_clipped_cells"],
                "return_flow_change_m3": var["return_flow_change_m3"],
                "return_flow_status": var["return_flow_note"][language],
            }
        ]
        st.markdown(f"**{text['pathway_summary']}**")
        st.dataframe(pd.DataFrame(pathway_rows), hide_index=True, key=f"whatif_pathway_{vid}")

        if var["simulated"] and var["whatif_result"] is not None:
            render_whatif_block(
                var["whatif_result"],
                wells_table,
                language,
                key_suffix=vid,
                by_well_override=var["by_well"],
            )
        else:
            why = elig[f"reason_{language}"]
            if var["missing_assumptions"]:
                why = text["missing_assumptions"].format(items=", ".join(var["missing_assumptions"]))
            st.info(text["not_simulated_variant"].format(reason=why))

    # Collapsed CQ16 RDF facts + SHACL validation + bounded SPARQL query.
    with st.expander(text["cq16_section"]):
        if cq16_error is not None:
            st.error(f"{text['error']}: {cq16_error}")
        elif cq16_answer is not None:
            verdict = text["pass"] if cq16_answer["conforms"] else text["fail"]
            st.caption(
                text["cq16_shacl"].format(
                    verdict=verdict,
                    triples=cq16_answer["triples"],
                    violations=cq16_answer["violations"],
                    warnings=cq16_answer["warnings"],
                )
            )
            timings = cq16_answer["cq16"]["timings_ms"]
            st.caption(
                text["cq16_time"].format(
                    context_copy=timings["context_copy"],
                    queries=timings["queries"],
                    total=timings["context_copy"] + timings["queries"],
                )
            )
            st.caption(text["cq16_potential_note"])
            st.dataframe(
                data.display_table(cq16_answer["cq16"]["scenario_rows"]),
                hide_index=True,
                key=f"whatif_cq16_rows_{scen['id']}",
            )
            statuses = [v["status"] for v in cq16_answer["cq16"]["by_variant"].values()]
            st.markdown(f"**{text['cq16_status_title']}**")
            st.dataframe(
                data.display_table(statuses),
                hide_index=True,
                key=f"whatif_cq16_status_{scen['id']}",
            )

    with st.expander(text["markdown"]):
        st.markdown(f"```text\n{cropscenario.format_report(result, lang=language)}\n```")


def _render_stored_controls(language):
    """Render stored-scenario controls and return ``(scenario, kind, error_message)``."""
    text = TEXT[language]
    entries = sorted(
        cached_stored_scenarios(),
        key=lambda e: (is_period_closed(e["period"]), KIND_ORDER.get(e["kind"], 9), e["id"]),
    )
    by_id = {entry["id"]: entry for entry in entries}
    if any(is_period_closed(e["period"]) for e in entries):
        st.caption(text["stored_locked_info"])

    def _fmt(sid):
        entry = by_id[sid]
        scen = entry["scenario"]
        k_label = text["kind_labels"].get(entry["kind"], entry["kind"])
        p0, p1 = entry["period"]
        label = f"{scen[f'title_{language}']} [{k_label}] ({p0} .. {p1})"
        if is_period_closed(entry["period"]):
            label += f" — [{text['stored_locked_tag']}]"
        return label

    chosen_id = st.selectbox(
        text["stored_picker"],
        list(by_id),
        format_func=_fmt,
        key="whatif_stored",
    )
    entry = by_id[chosen_id]
    scen = entry["scenario"]
    p0, p1 = entry["period"]
    st.caption(f"{text['scenario_period']}: {p0} → {p1}")

    if entry["kind"] == "crop":
        render_assumptions_list(_crop_assumption_lines(scen, language), language)
    else:
        render_assumptions_list(scen["assumptions"][language], language)

    if is_period_closed(entry["period"]):
        return scen, entry["kind"], text["stored_locked_error"].format(id=chosen_id, start=p0, end=p1)
    return scen, entry["kind"], None


def _render_custom_controls(run_path, wells_table, app_text, language, well_picker):
    """Render build-your-own controls and return ``(scenario, kind, error_message)``."""
    text = TEXT[language]
    kind = st.radio(
        text["kind"],
        ["pumping", "canal", "crop"],
        format_func=lambda k: text["kind_labels"][k],
        horizontal=True,
        key="whatif_custom_kind",
    )

    p_start = st.date_input(text["scenario_start"], date(2020, 6, 1), key="whatif_custom_start")
    p_end = st.date_input(text["scenario_end"], date(2020, 9, 30), key="whatif_custom_end")
    period = (p_start.isoformat(), p_end.isoformat())

    try:
        if kind == "pumping":
            opts = cached_pumping_options(DATASET)
            default_use = ["drinking water"] if "drinking water" in opts["uses"] else []
            default_grp = ["Pliocene multilayer"] if "Pliocene multilayer" in opts["unit_groups"] else []
            default_conf = [c for c in ("confident", "probable") if c in opts["confidences"]]
            uses = st.multiselect(text["use"], opts["uses"], default=default_use, key="whatif_pump_use")
            groups = st.multiselect(
                text["unit_group"], opts["unit_groups"], default=default_grp, key="whatif_pump_group"
            )
            confs = st.multiselect(
                text["confidence"],
                opts["confidences"],
                default=default_conf,
                key="whatif_pump_conf",
                help=text["confidence_help"],
            )
            use_centre = st.checkbox(text["use_centre"], value=True, key="whatif_pump_use_centre")
            centre_well = None
            radius_km = 5.0
            if use_centre:
                centre_well = well_picker(wells_table, app_text, "whatif_pump_well")
                radius_km = st.slider(
                    text["radius_km"],
                    min_value=0.5,
                    max_value=25.0,
                    value=5.0,
                    step=0.5,
                    key="whatif_pump_radius",
                )
            factor = st.slider(
                text["factor"],
                min_value=0.0,
                max_value=1.5,
                value=0.85,
                step=0.05,
                key="whatif_pump_factor",
            )
            if p_end < p_start:
                return None, kind, text["date_error"]
            scen = build_custom_pumping_scenario(uses, groups, confs, centre_well, radius_km, factor, period)
            return scen, kind, None

        if kind == "canal":
            basin_opts = cached_canal_basins(run_path, DATASET)
            default_basins = ["canal:Tet"] if "canal:Tet" in basin_opts else basin_opts[:1]
            basins = st.multiselect(
                text["canal_basins"], basin_opts, default=default_basins, key="whatif_canal_basins"
            )
            factor = st.slider(
                text["factor"],
                min_value=0.0,
                max_value=2.0,
                value=1.2,
                step=0.05,
                key="whatif_canal_factor",
            )
            if p_end < p_start:
                return None, kind, text["date_error"]
            scen = build_custom_canal_scenario(basins, factor, period)
            return scen, kind, None

        # Crop change (CQ16)
        crop_classes = cached_crop_classes()
        zone_well = well_picker(wells_table, app_text, "whatif_crop_well")
        base_idx = crop_classes.index("orchard_deciduous") if "orchard_deciduous" in crop_classes else 0
        alt_idx = crop_classes.index("vine") if "vine" in crop_classes else min(1, len(crop_classes) - 1)
        base_crop = st.selectbox(text["base_crop"], crop_classes, index=base_idx, key="whatif_crop_base")
        alt_crop = st.selectbox(text["alt_crop"], crop_classes, index=alt_idx, key="whatif_crop_alt")
        area_ha = st.number_input(
            text["area_ha"], min_value=0.0, value=20.0, step=5.0, key="whatif_crop_area"
        )
        gw_raw = st.text_input(
            text["gw_share"], value="0.5", key="whatif_crop_gw_share", help=text["gw_share_help"]
        )
        rf_val = st.number_input(
            text["rf_fraction"],
            min_value=0.0,
            max_value=1.0,
            value=0.25,
            step=0.05,
            key="whatif_crop_rf",
        )
        metrics = list(cropscenario.RANKING_METRIC_IRI.keys())
        metric = st.selectbox(text["crop_metric"], metrics, key="whatif_crop_metric")
        if p_end < p_start:
            return None, kind, text["date_error"]
        gw_shares = parse_gw_shares(gw_raw, language)
        scen = build_custom_crop_scenario(
            zone_well, base_crop, alt_crop, area_ha, gw_shares, rf_val, metric, period
        )
        return scen, kind, None
    except ValueError as err:
        return None, kind, str(err)


def render(store, table, app_text, language, well_picker):
    """Render tab 4 (What-if simulator), isolating failures inside the tab."""
    text = TEXT[language]
    try:
        runs = data.explanation_runs()
        if not runs:
            st.info(explain_tab.TEXT[language]["none"])
            return

        st.subheader(text["title"])

        paths = {run["path"]: run for run in runs}
        run_path = st.selectbox(
            explain_tab.TEXT[language]["run"],
            list(paths),
            index=data.default_run_index(runs),
            format_func=lambda p: explain_tab.run_label(paths[p], language),
            key="whatif_run",
        )
        if paths[run_path]["smoke"]:
            st.warning(explain_tab.TEXT[language]["smoke"])
        if not explain_tab.TEST_WINDOWS_OPEN:
            st.info(text["guard"])

        source = st.radio(
            text["source"],
            ["stored", "custom"],
            format_func=lambda s: text[s],
            horizontal=True,
            key="whatif_source",
        )
        if source == "stored":
            scenario, kind, build_error = _render_stored_controls(language)
        else:
            scenario, kind, build_error = _render_custom_controls(
                run_path, table, app_text, language, well_picker
            )

        ranking = st.selectbox(
            text["ranking"],
            list(whatif.VALID_RANKINGS),
            format_func=lambda r: text["ranking_labels"][r],
            key="whatif_ranking",
        )

        st.markdown(f"**{text['target_window']}**")
        t_start = st.date_input(app_text["start"], date(2020, 6, 1), key="whatif_target_start")
        t_end = st.date_input(app_text["end"], date(2020, 9, 30), key="whatif_target_end")
        target = (t_start.isoformat(), t_end.isoformat())

        validation_error = build_error
        if validation_error is None:
            try:
                validate_whatif_windows(target, scenario, language)
            except ValueError as err:
                validation_error = str(err)

        st.caption(text["timing_hint"])
        if validation_error is not None:
            st.error(validation_error)
            st.button(text["button"], key="run_whatif", disabled=True)
            return

        scenario_json = json.dumps(scenario, sort_keys=True, ensure_ascii=False)
        signature = (run_path, scenario_json, target, ranking)
        allow_test = explain_tab.TEST_WINDOWS_OPEN

        if st.button(text["button"], key="run_whatif"):
            st.session_state.pop("whatif_answer", None)
            began = perf_counter()
            with st.spinner(text["busy"]):
                if kind == "crop":
                    result = cached_crop_run(run_path, scenario_json, target, ranking, allow_test)
                    cq16_answer, cq16_error = None, None
                    try:
                        cq16_answer = cached_cq16_facts(
                            run_path, scenario_json, target, ranking, allow_test, store
                        )
                    except Exception as err:
                        cq16_error = str(err)
                    answer = {
                        "kind": "crop",
                        "result": result,
                        "cq16": cq16_answer,
                        "cq16_error": cq16_error,
                        "seconds": perf_counter() - began,
                    }
                else:
                    result = cached_whatif_run(run_path, scenario_json, target, ranking, allow_test)
                    answer = {
                        "kind": kind,
                        "result": result,
                        "seconds": perf_counter() - began,
                    }
                st.session_state["whatif_answer"] = (signature, answer)

        previous = st.session_state.get("whatif_answer")
        if not previous or previous[0] != signature:
            return

        answer = previous[1]
        st.caption(text["run_time"].format(value=answer["seconds"]))
        if answer["kind"] == "crop":
            render_crop_results(answer["result"], answer["cq16"], answer["cq16_error"], table, language)
        else:
            render_whatif_results(answer["result"], table, language)
    except Exception as err:
        st.error(f"{text['error']}: {err}")
