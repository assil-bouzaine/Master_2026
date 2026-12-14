"""Explore exact model explanations for saved Hybrid-GNN v2 runs (v5 plan R6.1).

The reviewed explanation pipeline owns the numbers, statements and provenance.
This tab only presents them. ``TEST_WINDOWS_OPEN`` guards post-validation dates
and was opened on 2026-12-14 after Gate R4 (``docs/gate_r4_checklist.md``).
"""
from datetime import date
from time import perf_counter

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.dashboard import data
from src.explain import contributions, report, result_graph


# Opened 2026-12-14 after Gate R4 (docs/gate_r4_checklist.md); set back to False for a dataset whose runs are not scored yet.
TEST_WINDOWS_OPEN = True
VALIDATION_END = date(2022, 4, 30)
TEXT = {
    "en": {
        "none": "No v5 Hybrid-GNN v2 checkpoint runs found.",
        "guard": "Windows ending after 2022-04-30 are refused while the test period is closed (it opens once a dataset's runs are scored and its gate passes).",
        "smoke": "smoke run: structure only, numbers meaningless",
        "regular": "model run", "run": "Run", "arm": "arm", "seeds": "seeds",
        "button": "Build explanation", "busy": "Building the explanation…",
        "hydro": "Observed and simulated heads — target window and year before",
        "observed": "Observed", "simulated": "Simulated", "head": "Head (m NGF)",
        "drivers": "Driver-group contributions", "group": "Driver group",
        "mean": "Contribution (m)", "sd": "Seed SD (m)", "agreement": "Sign agreement",
        "status": "Status", "reasons": "Reasons", "statements": "Rule-checked statements",
        "records": "Records behind each stated driver", "empty": "No records to list.",
        "top_facilities": "Top abstraction facilities", "cells": "Weather cells",
        "gauges": "River gauges", "intakes": "Canal intake groups",
        "provenance": "CQ10 provenance", "markdown": "Full Markdown report",
        "time": "Explanation build: {value:.2f} s (cached for these selections).",
        "query_time": "CQ10: context copy {context_copy:.1f} ms; queries {queries:.1f} ms.",
        "error": "Explanation failed", "date_error": "The end must be on or after the start.",
        "single": "One seed: seed spread is unavailable.",
    },
    "fr": {
        "none": "Aucune simulation Hybrid-GNN v2 v5 avec checkpoint trouvée.",
        "guard": "Les périodes se terminant après le 2022-04-30 sont refusées tant que la période de test est fermée (elle ouvre une fois les simulations du jeu de données évaluées et sa porte validée).",
        "smoke": "simulation de contrôle : structure seule, chiffres sans signification",
        "regular": "simulation du modèle", "run": "Simulation", "arm": "bras", "seeds": "départs",
        "button": "Construire l’explication", "busy": "Construction de l’explication…",
        "hydro": "Niveaux observés et simulés — période cible et année précédente",
        "observed": "Observé", "simulated": "Simulé", "head": "Niveau (m NGF)",
        "drivers": "Contributions des groupes de forçages", "group": "Groupe de forçages",
        "mean": "Contribution (m)", "sd": "Écart-type entre départs (m)", "agreement": "Accord de signe",
        "status": "Statut", "reasons": "Motifs", "statements": "Énoncés vérifiés par les règles",
        "records": "Enregistrements derrière chaque forçage retenu ou nuancé",
        "empty": "Aucun enregistrement à afficher.",
        "top_facilities": "Principaux ouvrages de prélèvement", "cells": "Mailles météorologiques",
        "gauges": "Stations hydrométriques", "intakes": "Groupes de prises de canaux",
        "provenance": "Provenance CQ10", "markdown": "Rapport Markdown complet",
        "time": "Construction de l’explication : {value:.2f} s (en cache pour cette sélection).",
        "query_time": "CQ10 : copie du contexte {context_copy:.1f} ms ; requêtes {queries:.1f} ms.",
        "error": "Échec de l’explication", "date_error": "La fin doit suivre ou égaler le début.",
        "single": "Un seul départ : la dispersion entre départs est indisponible.",
    },
}


def validate_window(target, language="en"):
    """Refuse test dates before any report, replay, hydrograph or CQ10 call."""
    start, end = (date.fromisoformat(str(value)) for value in target)
    if not TEST_WINDOWS_OPEN and max(start, end) > VALIDATION_END:
        raise ValueError(TEXT[language]["guard"])
    if end < start:
        raise ValueError(TEXT[language]["date_error"])


def run_label(run, language):
    text = TEXT[language]
    kind = text["smoke"] if run["smoke"] else text["regular"]
    return (f"{run['name']} — {text['arm']} {run['arm']} — "
            f"{run['n_seeds']} {text['seeds']} — {kind}")


@st.cache_data(show_spinner=False)
def cached_report(run, well, target, _store):
    """Cache the pipeline's pickleable report dictionary per run/well/window."""
    validate_window(target)
    return report.build_report_data(run, well, target, dataset="v5", store=_store)


@st.cache_data(show_spinner=False)
def cached_hydrograph(run, well, target):
    """Read existing simulations and masked observations; no scoring or fitting."""
    validate_window(target)
    start = pd.Timestamp(target[0]) - pd.DateOffset(years=1)
    end = pd.Timestamp(target[1])
    simulated = contributions.simulated_heads(run, wells=[well], dataset="v5")
    observed = report._load_masked_heads("v5")
    observed = observed[(observed["code_bss"] == well) & observed["week"].between(start, end)]
    simulated = simulated[simulated["week"].between(start, end)]
    return (observed[["week", "head"]].sort_values("week").reset_index(drop=True),
            simulated[["week", "pred"]].sort_values("week").reset_index(drop=True))


@st.cache_data(show_spinner=False)
def cached_provenance(run, well, target, _store):
    """Build the same explanation's RDF and query it without changing the base KG."""
    validate_window(target)
    graph, refs, _ = result_graph.build_result_graph(run, well, target, dataset="v5", store=_store)
    answer = result_graph.query_cq10(graph, refs, base_store=_store)
    return answer, answer["timings_ms"]


def group_label(group, language):
    return report._GROUP_SHORT.get(group, {}).get(language, group)


def contribution_table(payload, language):
    """Keep full-precision numbers and the pipeline's translated labels/reasons."""
    text = TEXT[language]
    rows = []
    for item in payload["contributions"]:
        rows.append({"report_group": item["report_group"],
                     text["group"]: group_label(item["report_group"], language),
                     text["mean"]: item["mean_m"], text["sd"]: item["sd_m"],
                     text["agreement"]: item["sign_agreement"],
                     text["status"]: report._STATUS_LABEL[item["status"]][language],
                     text["reasons"]: "; ".join(report._format_reason(r, language) for r in item["reasons"])})
    return pd.DataFrame(rows)


def contributions_figure(payload, language):
    text = TEXT[language]
    items = payload["contributions"]
    error = {"type": "data", "array": [c["sd_m"] for c in items]} if payload["n_seeds"] > 1 else None
    figure = go.Figure(go.Bar(x=[group_label(c["report_group"], language) for c in items],
                             y=[c["mean_m"] for c in items], error_y=error, name=text["mean"]))
    figure.update_layout(xaxis_title=text["group"], yaxis_title=text["mean"])
    return figure


def show_records(payload, language):
    """Show every supplied record field; withheld drivers have no record section."""
    text = TEXT[language]
    st.subheader(text["records"])
    if not payload["records"]:
        st.caption(text["empty"])
    for group, record in payload["records"].items():
        st.markdown(f"**{group_label(group, language)}**")
        summary = {key: value for key, value in record.items() if not isinstance(value, list)}
        if summary:
            st.dataframe(data.display_table([summary]), hide_index=True, key=f"explain_{group}_summary")
        for key, rows in record.items():
            if isinstance(rows, list):
                st.caption(text.get(key, key))
                st.dataframe(data.display_table(rows), hide_index=True, key=f"explain_{group}_{key}")
                if not rows:
                    st.caption(text["empty"])


def show_report(payload, language):
    text = TEXT[language]
    st.caption(report.CAVEAT_LINE[language])
    st.subheader(text["drivers"])
    st.plotly_chart(contributions_figure(payload, language), key="explain_contribution_chart")
    st.dataframe(contribution_table(payload, language), hide_index=True, key="explain_contributions")
    if payload["n_seeds"] == 1:
        st.caption(text["single"])
    st.subheader(text["statements"])
    for statement in payload["statements"]:
        label = group_label(statement["report_group"], language)
        status = report._STATUS_LABEL[statement["status"]][language]
        reasons = "; ".join(report._format_reason(r, language) for r in statement["reasons"])
        st.markdown(f"**{label}** — *{status}*" + (f" ({reasons})" if reasons else ""))
        if statement[f"text_{language}"] is not None:
            st.markdown(statement[f"text_{language}"])
    show_records(payload, language)
    with st.expander(text["markdown"]):
        st.markdown(report.render_report(payload, lang=language))


def render(store, table, app_text, language, well_picker):
    """Keep failures inside this tab, and hide results when their inputs change."""
    text = TEXT[language]
    try:
        runs = data.explanation_runs()
        if not runs:
            st.info(text["none"])
            return
        paths = {run["path"]: run for run in runs}
        run = st.selectbox(text["run"], list(paths), index=data.default_run_index(runs),
                           format_func=lambda p: run_label(paths[p], language),
                           key="explain_run")
        if paths[run]["smoke"]:
            st.warning(text["smoke"])
        if not TEST_WINDOWS_OPEN:
            st.info(text["guard"])
        well = well_picker(table, app_text, "explain_well")
        start = st.date_input(app_text["start"], date(2020, 6, 1), key="explain_start")
        end = st.date_input(app_text["end"], date(2020, 9, 30), key="explain_end")
        target = (start.isoformat(), end.isoformat())
        try:
            validate_window(target, language)
        except ValueError as error:
            st.error(str(error))
            st.button(text["button"], key="build_explanation", disabled=True)
            return
        signature = (run, well, target)
        if st.button(text["button"], key="build_explanation"):
            # Clear an earlier result before computing, so a failed retry cannot
            # leave a successful old result looking like the new answer.
            st.session_state.pop("explain_answer", None)
            began = perf_counter()
            with st.spinner(text["busy"]):
                payload = cached_report(run, well, target, store)
                answer = {"report": payload}
                # A chart or provenance failure should not hide the report.
                for key, compute in (
                    ("hydrograph", lambda: cached_hydrograph(run, well, target)),
                    ("provenance", lambda: cached_provenance(run, well, target, store)),
                ):
                    try:
                        answer[key] = compute()
                    except Exception as error:
                        answer[f"{key}_error"] = str(error)
                answer["seconds"] = perf_counter() - began
                st.session_state["explain_answer"] = (signature, answer)
        previous = st.session_state.get("explain_answer")
        if not previous or previous[0] != signature:
            return
        answer = previous[1]
        st.caption(text["time"].format(value=answer["seconds"]))
        st.subheader(text["hydro"])
        if "hydrograph_error" in answer:
            st.error(f"{text['error']}: {answer['hydrograph_error']}")
        else:
            observed, simulated = answer["hydrograph"]
            figure = go.Figure()
            figure.add_scatter(x=observed["week"], y=observed["head"], name=text["observed"], mode="lines")
            figure.add_scatter(x=simulated["week"], y=simulated["pred"], name=text["simulated"], mode="lines")
            figure.add_vrect(x0=target[0], x1=target[1], fillcolor="lightblue", opacity=0.2, line_width=0)
            figure.update_layout(xaxis_title=app_text["week"], yaxis_title=text["head"])
            st.plotly_chart(figure, key="explain_hydrograph")
        show_report(answer["report"], language)
        with st.expander(text["provenance"]):
            if "provenance_error" in answer:
                st.error(f"{text['error']}: {answer['provenance_error']}")
            else:
                provenance, timings = answer["provenance"]
                st.caption(text["query_time"].format(**timings))
                st.dataframe(data.display_table(provenance["explanation_rows"]), hide_index=True,
                             key="explain_cq10")
                st.dataframe(data.display_table([provenance["status"]]), hide_index=True,
                             key="explain_cq10_status")
    except Exception as error:
        st.error(f"{text['error']}: {error}")
