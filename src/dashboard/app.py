"""Explore observed wells, explanations, KG queries and what-if scenarios (v5 plan R6.1).

Run with PFE_DATASET=v5 .venv/bin/streamlit run src/dashboard/app.py.
Test windows past 2022-04-30 opened on 2026-12-14 after Gate R4
(docs/gate_r4_checklist.md); set explain_tab.TEST_WINDOWS_OPEN = False to
close them again for a dataset whose runs are not scored yet.
"""
from pathlib import Path
import argparse
import sys

# Streamlit puts this script's directory, rather than the repository, on sys.path.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from datetime import date
from html import escape

import pandas as pd
import plotly.graph_objects as go
import pydeck as pdk
import pyoxigraph as ox
import streamlit as st

from src.config import DATASET
from src.dashboard import cq_cards, data, explain_tab, whatif_tab
from src.kg import cq


# All interface wording lives here; question wording lives in the card registry.
TEXT = {
    "en": {
        "title": "Groundwater knowledge dashboard", "language": "Language", "site": "Site",
        "roussillon": "Roussillon (France)", "manouba": "Manouba (Tunisia)",
        "tabs": ["Map", "Explanations", "Queries", "What-if"],
        "manouba_info": "The Manouba graph is not built yet (it waits for the aquifer papers).",
        "well": "Well", "unit": "Unit", "choose_unit": "Select a unit", "year": "Year", "policy": "Export policy",
        "radius": "Search radius (m)", "window": "Training window", "pair": "Well pair",
        "start": "Period start", "end": "Period end", "yearStart": "First season year",
        "yearEnd": "Last season year", "well_help": "Core wells come first. Labels show the name and BSS code.",
        "unit_help": "The default is the chosen well's monitored unit from CQ1; other graph units remain available.",
        "radius_help": "This filters the query. Derived links and fixed search zones retain their recorded scope.",
        "policy_help": "Main accepts confident and probable links; the other policies show sensitivity choices.",
        "period_help": "The dates are inclusive. Restriction records are context, not a model input.",
        "map_title": "Observed groundwater levels", "legend": "Latest stored IPS class",
        "map_help": "One point per well. Grey marks no recent data or a missing IPS class. The base map loads in your browser.",
        "freshness": "No recent data means the last observed head is over 8 weeks older than the table's newest week.",
        "no_recent": "No recent data", "missing_ips": "IPS unavailable", "missing": "Unknown",
        "name": "Name", "code": "BSS code", "commune": "Commune", "group": "Aquifer group",
        "latest": "Latest observed week", "head": "Head (m NGF)", "sgi": "SGI", "ips": "Stored IPS class",
        "hydrograph": "Observed weekly heads — last 5 years", "week": "Week",
        "no_heads": "No observed heads in this period.", "context": "Knowledge graph context",
        "assignments": "CQ1 — Monitoring assignments", "stack": "CQ1 — Local geological stack",
        "setting": "CQ14 — Cover, confinement and pressure", "setting_status": "CQ14 — Answer status",
        "queries_title": "Semantic intelligence queries", "parameters": "Parameters",
        "files": "Query files", "run": "Run CQ{number}", "time": "Query time: {value:.1f} ms",
        "sparql": "SPARQL text", "status": "Status", "empty": "No rows returned.",
        "error": "Query failed", "graph_error": "The validated graph could not be opened",
        "fixtures": "No real data yet: fixtures only; this card runs nothing and needs the R4/R5 model runs.",
        "no_status": "CQ12 has no status query in tests/cq/; no answer status is inferred.",
        "aquifer": "Aquifer X", "kind": "Role for water", "commune_pick": "Commune C",
        "greenhouse": "Greenhouse", "greenhouses": {"soil-grown-greenhouse": "crops in the soil", "soilless-greenhouse": "soilless crops"},
        "one_hectare": "One hectare of roof on a former rain-fed olive grove, per year. Positive: groundwater, nitrate or cost goes up. The land-use and greenhouse tables do not depend on the choice above. A description under the stated assumptions, not advice.",
        "confidence_levels": {"Confident": "confident", "Probable": "probable", "Possible": "possible"},
        "map_note_16": "Darker blue: more water kept in an average year (limits 10,000, 30,000 and 60,000 m³). Grey: none, or a loss. Black outline: a first choice whatever the assumption. Point at a commune for its rank, mean and range.",
        "map_note_17": "Darker blue: more confidence. A place without colour is not shown to have the role; it is never evidence that it has none.",
        "kinds": {"IntensiveAbstraction": "Intensive abstraction", "PriorityRecharge": "Priority recharge", "CompetingUses": "Competing uses", "AgriculturalDrainage": "Agricultural drainage"},
        "not_advice": "Communes in order of the water aquifer X would keep if one tenth of the irrigated land turned to vines without irrigation (m³ a year). A description under the stated assumptions, not advice.",
        "extent": "Reporting extent: plain-box-margin (the real-data tests' facility selection).",
        "zones": "S uses the well's recorded search zone: 5 km for outcrops/rivers, 3 km for crops.",
        "date_error": "The end must be on or after the start.",
        "years_error": "The last season must be on or after the first.",
        "no_pairs": "No comparable well pairs are recorded in this graph.",
        "translation": "French questions: translation by the worker, to review.",
        "source_text": "Result column names, evidence text and stored class labels retain their source wording.",
        "supported": "Supported", "partial": "Partial", "unknown": "Unknown",
        "conflicting": "Conflicting", "not_applicable": "Not applicable",
        "ips_labels": ["Very low", "Low", "Moderately low", "Around average", "Moderately high", "High", "Very high"],
    },
    "fr": {
        "title": "Tableau de bord des connaissances sur les nappes", "language": "Langue", "site": "Site",
        "roussillon": "Roussillon (France)", "manouba": "Manouba (Tunisie)",
        "tabs": ["Carte", "Explications", "Requêtes", "Scénarios"],
        "manouba_info": "Le graphe de Manouba n’est pas encore construit (il attend les articles sur l’aquifère).",
        "well": "Puits", "unit": "Unité", "choose_unit": "Sélectionner une unité", "year": "Année", "policy": "Politique d’export",
        "radius": "Rayon de recherche (m)", "window": "Fenêtre d’apprentissage", "pair": "Paire de puits",
        "start": "Début de la période", "end": "Fin de la période", "yearStart": "Première année de saison",
        "yearEnd": "Dernière année de saison", "well_help": "Les puits principaux apparaissent en premier. Le libellé indique le nom et le code BSS.",
        "unit_help": "L’unité suivie par le puits, donnée par CQ1, est sélectionnée par défaut ; les autres unités du graphe restent disponibles.",
        "radius_help": "Ce filtre agit sur la requête. Les liens dérivés et les zones fixes gardent leur portée enregistrée.",
        "policy_help": "La politique main accepte les liens confident et probable ; les autres politiques servent à tester la sensibilité.",
        "period_help": "Les dates sont incluses. Les restrictions servent de contexte, pas d’entrée au modèle.",
        "map_title": "Niveaux observés des nappes", "legend": "Dernière classe IPS enregistrée",
        "map_help": "Un point par puits. Le gris indique des données anciennes ou une classe IPS absente. Le fond de carte se charge dans votre navigateur.",
        "freshness": "Les données sont anciennes si le dernier niveau observé précède de plus de 8 semaines la semaine la plus récente du tableau.",
        "no_recent": "Pas de données récentes", "missing_ips": "IPS indisponible", "missing": "Inconnu",
        "name": "Nom", "code": "Code BSS", "commune": "Commune", "group": "Groupe aquifère",
        "latest": "Dernière semaine observée", "head": "Niveau (m NGF)", "sgi": "SGI", "ips": "Classe IPS enregistrée",
        "hydrograph": "Niveaux hebdomadaires observés — 5 dernières années", "week": "Semaine",
        "no_heads": "Aucun niveau observé sur cette période.", "context": "Contexte du graphe de connaissances",
        "assignments": "CQ1 — Attributions de suivi", "stack": "CQ1 — Pile géologique locale",
        "setting": "CQ14 — Couverture, confinement et pression", "setting_status": "CQ14 — Statut de la réponse",
        "queries_title": "Requêtes d’intelligence sémantique", "parameters": "Paramètres",
        "files": "Fichiers de requêtes", "run": "Exécuter CQ{number}", "time": "Durée de la requête : {value:.1f} ms",
        "sparql": "Texte SPARQL", "status": "Statut", "empty": "Aucune ligne renvoyée.",
        "error": "Échec de la requête", "graph_error": "Impossible d’ouvrir le graphe validé",
        "fixtures": "Pas encore de données réelles : cas de test uniquement ; cette carte n’exécute rien et nécessite les simulations R4/R5 du modèle.",
        "no_status": "CQ12 n’a pas de requête de statut dans tests/cq/ ; aucun statut de réponse n’est déduit.",
        "aquifer": "Nappe X", "kind": "Rôle pour l’eau", "commune_pick": "Commune C",
        "greenhouse": "Serre", "greenhouses": {"soil-grown-greenhouse": "cultures en pleine terre", "soilless-greenhouse": "cultures hors-sol"},
        "one_hectare": "Un hectare de toiture sur une ancienne oliveraie non irriguée, par an. Positif : l’eau souterraine, les nitrates ou le coût augmentent. Les tableaux des usages et des serres ne dépendent pas du choix ci-dessus. Une description sous les hypothèses indiquées, pas un conseil.",
        "confidence_levels": {"Confident": "confiant", "Probable": "probable", "Possible": "possible"},
        "map_note_16": "Bleu plus foncé : plus d’eau gardée dans une année moyenne (limites 10 000, 30 000 et 60 000 m³). Gris : rien, ou une perte. Contour noir : un premier choix quelle que soit l’hypothèse. Survolez une commune pour son rang, sa moyenne et sa fourchette.",
        "map_note_17": "Bleu plus foncé : plus de confiance. Un lieu sans couleur n’est pas montré comme ayant ce rôle ; cela ne prouve jamais qu’il ne l’a pas.",
        "kinds": {"IntensiveAbstraction": "Abstraction intensive", "PriorityRecharge": "Recharge prioritaire", "CompetingUses": "Usages concurrents", "AgriculturalDrainage": "Drainage agricole"},
        "not_advice": "Communes dans l’ordre de l’eau que la nappe X garderait si un dixième des terres irriguées passait en vigne non irriguée (m³ par an). Une description sous les hypothèses indiquées, pas un conseil.",
        "extent": "Étendue des déclarations : plain-box-margin (sélection des ouvrages utilisée par les tests sur données réelles).",
        "zones": "S utilise la zone enregistrée du puits : 5 km pour les affleurements et rivières, 3 km pour les cultures.",
        "date_error": "La fin doit être égale ou postérieure au début.",
        "years_error": "La dernière saison doit être égale ou postérieure à la première.",
        "no_pairs": "Aucune paire de puits comparable n’est enregistrée dans ce graphe.",
        "translation": "Questions françaises : traduction du travailleur, à relire.",
        "source_text": "Les noms de colonnes, textes de preuves et classes enregistrées conservent le texte de leur source.",
        "supported": "Étayé", "partial": "Partiel", "unknown": "Inconnu",
        "conflicting": "Contradictoire", "not_applicable": "Sans objet",
        "ips_labels": ["Très bas", "Bas", "Modérément bas", "Autour de la moyenne", "Modérément haut", "Haut", "Très haut"],
    },
}
STATUS_COLORS = {"supported": "green", "partial": "orange", "unknown": "gray",
                 "conflicting": "red", "not_applicable": "blue"}


@st.cache_resource(show_spinner=False)
def graph_store(dataset, store_kind="memory"):
    """Load once per process and share the graph without changing its facts.

    Memory pays the parsing cost once to keep console queries under one second
    (v5 plan R6). Disk opens quickly and uses less memory on smaller machines.
    """
    if store_kind == "memory":
        message = ("Loading the graph (≈ 12 s, once per process) / "
                   "Chargement du graphe (≈ 12 s, une fois par processus)")
        with st.spinner(message):
            return cq.kg_store(dataset)
    if store_kind == "disk":
        with st.spinner("Opening the graph / Ouverture du graphe"):
            return cq.kg_store(dataset, persisted=True)
    raise ValueError(f"Unknown graph store: {store_kind}")


@st.cache_data(show_spinner=False)
def cached_wells(dataset):
    return data.wells_table()


@st.cache_data(show_spinner=False)
def cached_choices(_store, dataset):
    return cq_cards.graph_choices(_store)


@st.cache_data(show_spinner=False)
def cached_context(_store, dataset, code):
    return data.well_context(_store, code)


@st.cache_data(show_spinner=False)
def cached_hydrograph(dataset, code):
    return data.well_hydrograph(code)


def well_picker(table, text, key):
    names = table.set_index("code_bss")["libelle_pe"].fillna("").to_dict()
    codes = table["code_bss"].tolist()
    return st.selectbox(text["well"], codes, index=codes.index(data.DEFAULT_WELL),
                        format_func=lambda code: f"{names[code] or code} ({code})",
                        key=key, help=text["well_help"])


def status_badges(rows, text):
    for status in dict.fromkeys(row.get("status") for row in rows if row.get("status")):
        st.badge(f"{text['status']}: {text.get(status, status)}", color=STATUS_COLORS.get(status, "gray"))


def map_tab(store, table, text):
    st.subheader(text["map_title"])
    points = table[["code_bss", "libelle_pe", "nom_commune", "group", "x", "y",
                    "latest_week", "head", "sgi", "ips_class", "map_class"]].copy()
    points["color"] = points["map_class"].map(lambda value: data.IPS_COLORS.get(value, data.GREY))
    # Use presentation columns so missing readings never become a fabricated zero.
    for column in ("libelle_pe", "nom_commune", "group", "ips_class"):
        points[column] = points[column].map(lambda value: escape(str(value)) if pd.notna(value) else text["missing"])
    points["latest_text"] = points["latest_week"].dt.strftime("%Y-%m-%d").fillna(text["missing"])
    for column in ("head", "sgi"):
        points[f"{column}_text"] = points[column].map(lambda value: f"{value:.2f}" if pd.notna(value) else text["missing"])
    tooltip = "<br/>".join(f"<b>{text[label]}</b>: {{{column}}}" for label, column in (
        ("name", "libelle_pe"), ("code", "code_bss"), ("commune", "nom_commune"), ("group", "group"),
        ("latest", "latest_text"), ("head", "head_text"), ("sgi", "sgi_text"), ("ips", "ips_class")))
    st.pydeck_chart(pdk.Deck(
        layers=[pdk.Layer("ScatterplotLayer", points.drop(columns=["latest_week", "head", "sgi", "map_class"]),
                          get_position=["x", "y"], get_fill_color="color", get_radius=120,
                          radius_min_pixels=4, pickable=True)],
        initial_view_state=pdk.ViewState(latitude=float(table["y"].mean()),
                                        longitude=float(table["x"].mean()), zoom=9.5),
        map_provider="carto", map_style=pdk.map_styles.LIGHT, tooltip={"html": tooltip}),
        alt=text["map_title"])
    st.caption(text["map_help"])
    st.markdown(f"**{text['legend']}**")
    legend = [(label, color) for label, color in zip(text["ips_labels"], data.IPS_COLORS.values())]
    legend += [(text["no_recent"], data.GREY), (text["missing_ips"], data.GREY)]
    st.markdown(" &nbsp; ".join(
        f'<span style="color:rgb({color[0]},{color[1]},{color[2]})">●</span> {escape(label)}'
        for label, color in legend), unsafe_allow_html=True)
    st.caption(text["freshness"])
    code = well_picker(table, text, "map_well")
    st.subheader(text["hydrograph"])
    hydro = cached_hydrograph(DATASET, code)
    if hydro.empty:
        st.info(text["no_heads"])
    else:
        fig = go.Figure(go.Scatter(x=hydro["week"], y=hydro["head"], mode="lines", name=text["head"],
                                  customdata=hydro[["sgi", "ips_class"]].values,
                                  hovertemplate=(f"{text['week']}: %{{x|%Y-%m-%d}}<br>"
                                      f"{text['head']}: %{{y:.2f}}<br>{text['sgi']}: %{{customdata[0]}}<br>"
                                      f"{text['ips']}: %{{customdata[1]}}<extra></extra>")))
        fig.update_layout(xaxis_title=text["week"], yaxis_title=text["head"], margin=dict(l=0, r=0, t=12, b=0))
        st.plotly_chart(fig, key="well_hydrograph")
    st.subheader(text["context"])
    try:
        context = cached_context(store, DATASET, code)
        for name, label in (("cq01_assignments", "assignments"), ("cq01_stack", "stack"),
                            ("cq14_setting", "setting"), ("cq14_status", "setting_status")):
            st.markdown(f"**{text[label]}**")
            st.dataframe(data.display_table(context[name]), hide_index=True, key=f"map_{name}")
    except Exception as error:
        st.error(f"{text['error']}: {error}")


GAIN_STEPS = (10_000, 30_000, 60_000)                    # m³ a year: the limits between the four blues of the CQ16 map
BLUES = ([190, 214, 245], [116, 168, 230], [42, 110, 190], [13, 54, 107])
CONFIDENCE_BLUE = {"Possible": BLUES[0], "Probable": BLUES[1], "Confident": BLUES[3]}


@st.cache_data(show_spinner=False)
def cached_shapes(kind):
    return data.place_shapes(kind)


def place_table(rows, text):
    """The places of a CQ16 or CQ17 answer with their colour, outline and tooltip words; empty when nothing can be drawn."""
    out = []
    for r in rows:
        if r.get("waterGainM3Yr") is not None:
            gain = r["waterGainM3Yr"]
            color = data.GREY if gain <= 0 else BLUES[sum(gain > step for step in GAIN_STEPS)]
            words = f"{r['rank']}. {gain:,.0f} m³ ({r['lowM3Yr']:,.0f} / {r['highM3Yr']:,.0f})"
            out.append({"key": cq.local(r["commune"]), "name": r["name"], "color": color, "first": bool(r["robustFirstChoice"]), "words": words})
        elif r.get("confidence") and r.get("place"):
            level = cq.local(r["confidence"])
            words = text["confidence_levels"][level] + (f", {r['aquifer']}" if r.get("aquifer") else f", {r['pumpedM3Yr']:,.0f} / {r['rechargeM3Yr']:,.0f} m³")
            out.append({"key": cq.local(r["place"]), "name": r["name"], "color": CONFIDENCE_BLUE[level], "first": False, "words": words})
    return pd.DataFrame(out)


def place_map(rows, text, note):
    """The answer on a map: 'montrez-moi les zones'."""
    places = place_table(rows, text)
    if places.empty:
        return
    shapes = cached_shapes("square" if "_" in places["key"].iloc[0] else "commune").merge(places, on="key")
    shapes["line"] = [[0, 0, 0] if first else [255, 255, 255] for first in shapes["first"]]
    shapes["width"] = [3 if first else 1 for first in shapes["first"]]
    st.pydeck_chart(pdk.Deck(
        layers=[pdk.Layer("PolygonLayer", shapes, get_polygon="ring", get_fill_color="color", get_line_color="line", get_line_width="width", line_width_units="'pixels'",
                          stroked=True, filled=True, opacity=0.75, pickable=True)],
        initial_view_state=pdk.ViewState(latitude=42.68, longitude=2.87, zoom=9.3),
        map_provider="carto", map_style=pdk.map_styles.LIGHT, tooltip={"html": "<b>{name}</b><br/>{words}"}))
    st.caption(text[note])


def query_results(answers, text):
    for answer in answers:
        st.markdown(f"**{answer['name']}**")
        st.caption(text["time"].format(value=answer["milliseconds"]))
        if answer["error"]:
            st.error(f"{text['error']}: {answer['error']}")
            continue
        status_badges(answer["rows"], text)
        st.dataframe(data.display_table(answer["rows"]), hide_index=True, key=f"result_{answer['name']}")
        if not answer["rows"]:
            st.caption(text["empty"])


def queries_tab(store, table, text, language):
    st.subheader(text["queries_title"])
    st.caption(text["source_text"])
    if language == "fr":
        st.caption(text["translation"])
    choices = cached_choices(store, DATASET)
    code = well_picker(table, text, "query_well")
    well = choices["W"][code]
    # The default follows CQ1 rather than reconstructing a unit IRI from metadata.
    assignments = cached_context(store, DATASET, code)["cq01_assignments"]
    monitored = assignments["unitCode"].dropna().tolist() if "unitCode" in assignments else []
    units = sorted(choices["U"])
    unit = st.selectbox(text["unit"], units,
                        index=units.index(monitored[0]) if monitored and monitored[0] in units else None,
                        key=f"query_unit_{code}", help=text["unit_help"], placeholder=text["choose_unit"])
    year = st.number_input(text["year"], min_value=2015, max_value=2025, value=2024, key="query_year")
    policy = st.selectbox(text["policy"], list(choices["policy"]), key="query_policy", help=text["policy_help"])
    radius = st.number_input(text["radius"], min_value=0.0, value=5000.0, step=500.0,
                             key="query_radius", help=text["radius_help"])
    context = {"W": well, "year": int(year), "policy": choices["policy"][policy], "r": float(radius),
               "extent": choices["extent"], "U": choices["U"].get(unit)}
    context.update({key: choices[key][code] for key in ("outcrop_zone", "reach_zone", "crop_zone")})
    st.caption(text["zones"])
    for card in cq_cards.CARDS:
        question = card.fr if language == "fr" else card.en
        with st.expander(f"CQ{card.number} — {question}"):
            st.caption(f"{text['files']}: " + ", ".join(f"tests/cq/{spec.name}.rq" for spec in card.files))
            st.caption(f"{text['parameters']}: " + ", ".join(
                f"{spec.name}: " + (", ".join("?" + variable for variable, _ in spec.bindings) or "—")
                for spec in card.queries))
            if not card.active:
                st.info(text["fixtures"])
                continue
            if card.waiting:
                st.info(f"{', '.join(spec.name for spec in card.waiting)}: {text['fixtures']}")
            params = dict(context)
            valid = True
            if card.number in (13, 14):
                window = st.selectbox(text["window"], ["train", "f25", "f50"], key=f"cq{card.number}_window")
                params["window"] = ox.Literal(window)
            if card.number == 13:
                pairs = sorted(choices["pair"])
                pair = st.selectbox(text["pair"], pairs, key="cq13_pair")
                params["pair"] = choices["pair"].get(pair)
                if not pairs:
                    st.info(text["no_pairs"])
                    valid = False
            if card.number == 9:
                start = st.date_input(text["start"], date(2023, 7, 1), key="cq9_start", help=text["period_help"])
                end = st.date_input(text["end"], date(2023, 9, 30), key="cq9_end")
                params.update(periodStart=cq_cards.date_term(start), periodEnd=cq_cards.date_term(end))
                if end < start:
                    st.error(text["date_error"])
                    valid = False
            if card.number == 15:
                first = st.number_input(text["yearStart"], 2015, 2025, 2017, key="cq15_first")
                last = st.number_input(text["yearEnd"], 2015, 2025, 2025, key="cq15_last")
                params.update(yearStart=int(first), yearEnd=int(last))
                if last < first:
                    st.error(text["years_error"])
                    valid = False
            if card.number == 16:
                bodies = sorted(choices["aquifer"])
                body = st.selectbox(text["aquifer"], bodies, format_func=lambda k: cq_cards.AQUIFER_NAMES.get(k, k), key="cq16_aquifer")
                params["aquifer"] = choices["aquifer"][body]
                st.caption(text["not_advice"])
            if card.number == 17:
                kind = st.selectbox(text["kind"], list(choices["kind"]), format_func=lambda k: text["kinds"][k], key="cq17_kind")
                params["kind"] = choices["kind"][kind]
            if card.number == 18:
                towns = sorted(choices["commune"])
                here = next((n for n, c in choices["commune"].items() if c == choices["well_commune"].get(code)), None)
                town = st.selectbox(text["commune_pick"], towns, index=towns.index(here) if here in towns else 0, key=f"cq18_commune_{code}")
                params["commune"] = choices["commune"][town]
            if card.number == 19:
                greenhouse = st.selectbox(text["greenhouse"], sorted(choices["conversion"], reverse=True), format_func=lambda k: text["greenhouses"].get(k, k), key="cq19_conversion")
                params["conversion"] = choices["conversion"][greenhouse]
                st.caption(text["one_hectare"])
            if card.number == 12:
                st.caption(text["extent"])
                st.info(text["no_status"])
            if "U" in card.parameters and unit is None:
                valid = False
            signature = tuple((key, str(params.get(key))) for key in card.parameters)
            result_key = f"cq{card.number}_answer"
            if st.button(text["run"].format(number=card.number), key=f"run_cq{card.number}", disabled=not valid):
                st.session_state[result_key] = (signature, cq_cards.run_card(store, card, params))
            previous = st.session_state.get(result_key)
            if valid and previous and previous[0] == signature:
                query_results(previous[1], text)
                if card.number in (16, 17):
                    place_map(previous[1][0]["rows"], text, f"map_note_{card.number}")
            with st.expander(text["sparql"]):
                for spec in card.files:
                    st.caption(f"tests/cq/{spec.name}.rq")
                    st.code((cq.CQ / f"{spec.name}.rq").read_text(encoding="utf-8"), language="sparql")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", choices=("memory", "disk"), default="memory",
                        help="Memory loads once for faster queries; disk uses less memory.")
    options = parser.parse_args()
    language = "fr" if st.session_state.get("language") == "Français" else "en"
    text = TEXT[language]
    st.set_page_config(page_title=text["title"], layout="wide")
    st.sidebar.selectbox(text["language"], ["English", "Français"], key="language")
    site = st.sidebar.selectbox(text["site"], ["roussillon", "manouba"],
                                format_func=lambda value: text[value], key="site")
    if site != "manouba":
        st.title(text["title"])
    tabs = st.tabs(text["tabs"])
    if site == "manouba":
        st.info(text["manouba_info"])
        return
    try:
        store = graph_store(DATASET, options.store)
        table = cached_wells(DATASET)
    except Exception as error:
        st.error(f"{text['graph_error']}: {error}")
        return
    with tabs[0]:
        map_tab(store, table, text)
    with tabs[1]:
        explain_tab.render(store, table, text, language, well_picker)
    with tabs[2]:
        queries_tab(store, table, text, language)
    with tabs[3]:
        whatif_tab.render(store, table, text, language, well_picker)


if __name__ == "__main__":
    main()
