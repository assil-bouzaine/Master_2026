"""Freeze the dashboard in one local HTML file (v5 plan R6.2).

The defence room may have no network or Python server. Store the real query
answers, observed heads, main-model explanations on the pre-registered windows,
the R5 case studies (including what-if mitigations), and the R5.3 explanation
benchmark with embedded figures beside an inline Plotly library. Nothing here
fits a model or changes the graph.
"""
import argparse
import base64
from datetime import date, datetime, timezone
from html import escape
import json
from pathlib import Path
from time import perf_counter

from markdown_it import MarkdownIt
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.utils import PlotlyJSONEncoder
import pyoxigraph as ox
from pyproj import Transformer
from shapely import from_wkt
from shapely.ops import transform

from src.config import DATASET, DATASET_DIR, ROOT
from src.dashboard import cq_cards, data, explain_tab
from src.dashboard.app import STATUS_COLORS, TEXT
from src.explain import report, result_graph
from src.kg import cq, release
from src.kg.build_kg import git_version


DEFAULT_OUT = ROOT / "reports/dashboard_offline/index.html"
CASE_STUDIES_DIR = ROOT / "docs/case_studies_v5"
BENCHMARK_MD = ROOT / "docs/xai_benchmark_v5.md"
OUTPUTS = tuple((ROOT / "docs" / f"results_{report}.md", ROOT / "reports" / "figures" / f"{figure}.png")
                for report, figure in (("zones", "functional_zones"), ("crop_change", "crop_change"), ("farms_and_uses", "farms_and_uses"), ("greenhouse", "greenhouse")))
CONSOLE_WELLS = (data.DEFAULT_WELL, "10906X0039/C2-1")
# Main model on the pre-registered windows (plan v3 §9 item 7): each flagship
# well against the average year and against its pre-registered reference window.
EXPLANATIONS = (
    (data.DEFAULT_RUN_NAME, data.DEFAULT_WELL, ("2024-06-01", "2024-09-30"), "average_forcing"),
    (data.DEFAULT_RUN_NAME, data.DEFAULT_WELL, ("2024-06-01", "2024-09-30"), ("2023-06-01", "2023-09-30")),
    (data.DEFAULT_RUN_NAME, "10906X0039/C2-1", ("2023-06-01", "2023-09-30"), "average_forcing"),
    (data.DEFAULT_RUN_NAME, "10906X0039/C2-1", ("2023-06-01", "2023-09-30"), ("2022-06-01", "2022-09-30")),
)
AQUIFER_GROUP_FR = {
    "Pliocene multilayer": "multicouche pliocène",
    "Corbières karst": "karst des Corbières",
    "recent alluvium": "alluvions récentes",
    "ancient alluvium": "alluvions anciennes",
    "other": "autre",
}
OUTCROP_QUERY = """PREFIX lulcw: <https://w3id.org/lulcw#>
PREFIX geo: <http://www.opengis.net/ont/geosparql#>
SELECT ?unitCode ?wkt WHERE {
  ?p lulcw:hasStackLayer ?l ; geo:hasGeometry/geo:asWKT ?wkt .
  ?l lulcw:layerOrder 1 ; lulcw:layerUnit/lulcw:bdlisaCode ?unitCode .
} ORDER BY ?unitCode ?wkt"""


def bilingual(en, fr):
    """Keep both texts in the document; English also works without JavaScript."""
    return f'<span data-lang="en">{escape(en)}</span><span data-lang="fr">{escape(fr)}</span>'


def label(key):
    return bilingual(TEXT["en"][key], TEXT["fr"][key])


def json_text(value):
    """Encode missing numbers as null and prevent data from ending a script tag."""
    return (json.dumps(value, cls=PlotlyJSONEncoder, ensure_ascii=False)
            .replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e"))


def json_block(ident, kind, value):
    return f'<script type="application/json" id="{ident}" data-kind="{kind}">{json_text(value)}</script>'


def well_id(code):
    # BSS codes contain a slash. Hex keeps anchors unique and safe in selectors.
    return "well-" + code.encode("utf-8").hex()


def readable(value):
    """A decimal number as a person reads it: thousands marked from 10,000 up, no decimals from 100 up, two from 1 up, three figures below. Integers, codes and words stay as they are."""
    if isinstance(value, bool) or not isinstance(value, float):
        return str(value)
    if value.is_integer() and abs(value) < 1e15:  # also a year in a column with gaps, which pandas stores as 2024.0
        return f"{value:,.0f}" if abs(value) >= 10_000 else f"{value + 0.0:.0f}"      # + 0.0 turns -0.0 into 0
    size = abs(value)
    text = f"{value:,.0f}" if size >= 9999.5 else f"{value:.0f}" if size >= 99.995 else f"{value:.2f}" if size >= 1 else f"{value:.3g}"
    return text.rstrip("0").rstrip(".") if "." in text and "e" not in text else text


def html_table(ident, rows):
    """Display every row, decimal numbers rounded for reading: the exact value is in the cell's tooltip and in the embedded answer.

    IRIs are text, never network links. Shortening follows the live dashboard.
    The embedded original rows let checks distinguish IRIs from resources.
    """
    def cell(value):
        if not pd.notna(value):
            return "<td>—</td>"
        text = readable(value)
        return f'<td title="{escape(str(value))}">{escape(text)}</td>' if text != str(value) else f"<td>{escape(text)}</td>"

    table = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    raw = table.to_dict("records") if isinstance(rows, pd.DataFrame) else rows
    parts = [json_block(ident + "-rows", "table", raw)]
    if table.empty:
        return "".join(parts) + f'<p>{label("empty")}</p>'
    shown = data.display_table(table)
    parts.append(f'<div class="table-scroll"><table id="{ident}"><thead><tr>')
    parts.extend(f'<th scope="col">{escape(str(column))}</th>' for column in shown.columns)
    parts.append("</tr></thead><tbody>")
    for row in shown.itertuples(index=False, name=None):
        parts.append("<tr>" + "".join(map(cell, row)) + "</tr>")
    parts.append("</tbody></table></div>")
    return "".join(parts)


def badges(rows):
    statuses = dict.fromkeys(row.get("status") for row in rows if row.get("status"))
    return " ".join(f'<span class="badge" style="border-color:{STATUS_COLORS.get(status, "gray")}">'
                    f'{label("status")}: {bilingual(TEXT["en"].get(status, status), TEXT["fr"].get(status, status))}'
                    '</span>' for status in statuses)


def default_context(store, choices, code):
    """Use tab 3's defaults, including its independent first sorted CQ13 pair."""
    assignments = cq.ask(store, "cq01_assignments", W=choices["W"][code])
    units = [row["unitCode"] for row in assignments if row.get("unitCode")]
    context = {"W": choices["W"][code], "U": choices["U"].get(units[0]) if units else None,
               "year": 2024, "r": 5000.0, "policy": choices["policy"]["main"],
               "extent": choices["extent"], "window": ox.Literal("train"),
               "pair": choices["pair"][sorted(choices["pair"])[0]],
               "periodStart": cq_cards.date_term(date(2023, 7, 1)),
               "periodEnd": cq_cards.date_term(date(2023, 9, 30)),
               "yearStart": 2017, "yearEnd": 2025}
    context.update({key: choices[key][code] for key in ("outcrop_zone", "reach_zone", "crop_zone")})
    context.update(aquifer=choices["aquifer"]["DG243"], kind=choices["kind"]["IntensiveAbstraction"], commune=choices["well_commune"][code],
                   conversion=choices["conversion"]["soilless-greenhouse"])  # the soil-grown one is in the greenhouse report
    return context


def outcrop_traces(store):
    """Draw the release's elementary polygons where a unit is first in the stack.

    These are mapped surface units, not subsurface aquifer boundaries. The CRS
    comes from each WKT literal; coordinates are transformed to longitude and
    latitude locally. Keep all polygon rings without simplifying the evidence.
    """
    units = {}
    transformers = {}
    polygons = 0
    for row in store.query(OUTCROP_QUERY):
        literal = row["wkt"].value
        crs, wkt = literal.split(">", 1)
        crs = crs.lstrip("<")
        if crs not in transformers:
            transformers[crs] = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        geometry = transform(transformers[crs].transform, from_wkt(wkt.strip()))
        code = row["unitCode"].value
        x, y = units.setdefault(code, ([], []))
        for polygon in geometry.geoms if geometry.geom_type == "MultiPolygon" else [geometry]:
            for ring in [polygon.exterior, *polygon.interiors]:
                rx, ry = ring.xy
                x.extend([*rx, None])
                y.extend([*ry, None])
        polygons += 1
    traces = [go.Scatter(x=x, y=y, mode="lines", name=code, legendgroup="outcrops",
                         showlegend=False, line={"width": 0.7, "color": "#b2bdc3"},
                         hovertemplate=f'{escape(code)}<extra></extra>')
              for code, (x, y) in sorted(units.items())]
    return traces, {"source": "validated graph: layerOrder 1, geo:hasGeometry/geo:asWKT",
                    "polygons": polygons, "units": sorted(units)}


def map_figure(table, outlines, language):
    """Use tab 1's exact tooltip fields, freshness and stored IPS colours."""
    text = TEXT[language]
    figure = go.Figure(outlines)
    fields = (("name", "libelle_pe"), ("code", "code_bss"), ("commune", "nom_commune"),
              ("group", "group"), ("latest", "latest_week"), ("head", "head"),
              ("sgi", "sgi"), ("ips", "ips_class"))
    hover = []
    for _, row in table.iterrows():
        values = []
        for title, key in fields:
            value = row[key]
            if pd.isna(value):
                value = text["missing"]
            elif key == "latest_week":
                value = value.strftime("%Y-%m-%d")
            elif key in ("head", "sgi"):
                value = f"{value:.2f}"
            values.append(f'<b>{text[title]}</b>: {escape(str(value))}')
        hover.append("<br>".join(values))
    figure.add_trace(go.Scatter(x=table["x"].tolist(), y=table["y"].tolist(), mode="markers",
                               meta="wells", name=text["well"], showlegend=False,
                               customdata=[well_id(code) if core else None
                                           for code, core in zip(table["code_bss"], table["core"])],
                               marker={"size": 9, "line": {"width": 1, "color": "#303b45"},
                                       "color": [f'rgb({c[0]},{c[1]},{c[2]})' for c in
                                                 (data.IPS_COLORS.get(v, data.GREY) for v in table["map_class"])]},
                               text=hover, hovertemplate="%{text}<extra></extra>"))
    figure.update_layout(xaxis={"title": "Longitude (°)", "range": [table.x.min() - .04, table.x.max() + .04]},
                         yaxis={"title": "Latitude (°)", "range": [table.y.min() - .04, table.y.max() + .04],
                                "scaleanchor": "x", "scaleratio": 1}, height=650,
                         margin={"l": 55, "r": 25, "t": 20, "b": 55}, template="plotly_white")
    return figure


def hydrograph_figure(hydro, language):
    text = TEXT[language]
    figure = go.Figure(go.Scatter(x=hydro["week"].dt.strftime("%Y-%m-%d").tolist(),
                                 y=hydro["head"].tolist(), mode="lines", name=text["head"],
                                 customdata=hydro[["sgi", "ips_class"]].values.tolist(),
                                 hovertemplate=(f'{text["week"]}: %{{x}}<br>{text["head"]}: %{{y:.2f}}'
                                                f'<br>SGI: %{{customdata[0]}}<br>IPS: %{{customdata[1]}}<extra></extra>')))
    figure.update_layout(xaxis_title=text["week"], yaxis_title=text["head"], height=320,
                         margin={"l": 55, "r": 25, "t": 20, "b": 50}, template="plotly_white")
    return figure


def figure_html(ident, figures, inline_library=False):
    """Inline Plotly once; subsequent graphs use JSON and render when visible."""
    payload = {lang: json.loads(pio.to_json(fig)) for lang, fig in figures.items()}
    if inline_library:
        html = pio.to_html(figures["en"], full_html=False, include_plotlyjs=True,
                           div_id=ident, config={"responsive": True, "displaylogo": False})
    else:
        html = f'<div id="{ident}" class="plot" aria-label="{ident}"></div>'
    return html + json_block(ident + "-json", "plotly", payload)


def render_markdown(text, *, base_dir=None):
    """Render Markdown to offline-safe HTML with tables enabled and links flattened.

    Links (to .md, .ttl or external URLs) render as plain text because a single
    HTML file cannot follow them offline. When ``base_dir`` is given, local PNG
    images are inlined as base64 data URIs; remote image URLs are rejected.
    """
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    md.add_render_rule("link_open", lambda self, tokens, idx, options, env: "")
    md.add_render_rule("link_close", lambda self, tokens, idx, options, env: "")
    md.add_render_rule("table_open", lambda self, tokens, idx, options, env: '<div class="table-scroll"><table>\n')
    md.add_render_rule("table_close", lambda self, tokens, idx, options, env: "</table></div>\n")

    def render_image(self, tokens, idx, options, env):
        token = tokens[idx]
        src = (token.attrGet("src") or "").strip()
        lower = src.lower()
        if not src or lower.startswith(("http:", "https:", "//")):
            raise ValueError(f"Offline snapshot refuses external image URL: {src!r}")
        if base_dir is None:
            raise ValueError(f"Unexpected image in Markdown without base_dir: {src!r}")
        image_path = (Path(base_dir) / src).resolve()
        if not image_path.is_file():
            raise FileNotFoundError(f"Markdown image not found: {image_path}")
        if image_path.suffix.lower() != ".png":
            raise ValueError(f"Only local PNG images may be embedded: {image_path}")
        encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
        alt = self.renderInlineAsText(token.children, options, env) if token.children else ""
        return f'<img class="figure-img" src="data:image/png;base64,{encoded}" alt="{escape(alt, quote=True)}">'

    md.add_render_rule("image", render_image)
    return md.render(text)


def short(term):
    """A query parameter in words: the end of an IRI, the value of a literal."""
    return term.value if isinstance(term, ox.Literal) else cq.local(term.value) if isinstance(term, ox.NamedNode) else cq.local(str(term)) if str(term).startswith("http") else readable(term)


def console_html(store, choices, code, index):
    context = default_context(store, choices, code)
    parts = [f'<section id="console-{index}"><h3>{escape(code)}</h3>',
             f'<p>{label("parameters")}: {escape(", ".join(f"{k} = {short(v)}" for k, v in context.items()))}</p>']
    for card in cq_cards.CARDS:
        if not card.active:
            continue
        parts.append(f'<details><summary>CQ{card.number} — {bilingual(card.en, card.fr)}</summary>')
        if card.number == 12:
            parts.append(f'<p>{label("no_status")}</p>')
        for answer in cq_cards.run_card(store, card, context):
            # An incomplete backup must fail visibly at build time, not hide a lost query.
            if answer["error"]:
                raise RuntimeError(f'{code} {answer["name"]}: {answer["error"]}')
            ident = f'console-{index}-{answer["name"]}'
            # Omit wall-clock query milliseconds so consecutive offline builds stay byte-identical.
            parts.extend([f'<h4>{answer["name"]}</h4>',
                          badges(answer["rows"]), html_table(ident, answer["rows"])])
        parts.append('</details>')
    return "".join(parts) + '</section>'


def _canonical_cq10_rows(rows):
    """Sort SPARQL GROUP_CONCAT tokens so CQ10 tables stay byte-identical across runs."""
    normalized = []
    for row in rows:
        item = dict(row)
        if item.get("citedInfluences"):
            item["citedInfluences"] = " ".join(sorted(str(item["citedInfluences"]).split()))
        normalized.append(item)
    return normalized


def _reference_label(reference):
    if reference == "average_forcing":
        return bilingual("vs average year", "vs année moyenne")
    if isinstance(reference, (tuple, list)) and len(reference) == 2:
        window = f"{reference[0]} → {reference[1]}"
        return bilingual(f"vs {window}", f"vs {window}")
    text = str(reference)
    return bilingual(f"vs {text}", f"vs {text}")


def explanation_html(store, spec, index):
    if len(spec) == 3:
        run, code, target = spec
        reference = "average_forcing"
    elif len(spec) == 4:
        run, code, target, reference = spec
    else:
        raise ValueError(f"Expected 3- or 4-tuple explanation spec, got {spec!r}")
    explain_tab.validate_window(target)
    if isinstance(reference, (tuple, list)):
        explain_tab.validate_window(reference)
    graph, refs, payload = result_graph.build_result_graph(
        data.RUN_ROOT / run, code, target, reference=reference, dataset="v5", store=store
    )
    provenance = result_graph.query_cq10(graph, refs, base_store=store)
    cq10_rows = _canonical_cq10_rows(provenance["explanation_rows"])
    prefix = f'explanation-{index}'
    parts = [f'<section id="{prefix}"><h3>{escape(run)} — {escape(code)} — '
             f'{escape(" → ".join(target))} ({_reference_label(reference)})</h3>']
    parts.append(json_block(prefix + "-report", "report", payload))
    parts.append(figure_html(prefix + "-contributions", {
        lang: explain_tab.contributions_figure(payload, lang) for lang in ("en", "fr")}))
    for lang in ("en", "fr"):
        text = explain_tab.TEXT[lang]
        parts.append(f'<div data-lang="{lang}"><p>{escape(report.CAVEAT_LINE[lang])}</p>')
        parts.append(html_table(prefix + "-contributions-" + lang, explain_tab.contribution_table(payload, lang)))
        if payload["n_seeds"] == 1:
            parts.append(f'<p>{escape(text["single"])}</p>')
        parts.append(f'<h4>{escape(text["statements"])}</h4>')
        for statement in payload["statements"]:
            reasons = "; ".join(report._format_reason(reason, lang) for reason in statement["reasons"])
            parts.append(f'<p><b>{escape(explain_tab.group_label(statement["report_group"], lang))}</b> — '
                         f'{escape(report._STATUS_LABEL[statement["status"]][lang])}: {escape(reasons)}</p>')
            if statement[f'text_{lang}'] is not None:
                parts.append(f'<p>{escape(statement[f"text_{lang}"])}</p>')
        parts.append(f'<h4>{escape(text["records"])}</h4>')
        for group, record in payload["records"].items():
            parts.append(f'<h5>{escape(explain_tab.group_label(group, lang))}</h5>')
            summary = {key: value for key, value in record.items() if not isinstance(value, list)}
            if summary:
                parts.append(html_table(f'{prefix}-{lang}-{group}-summary', [summary]))
            for key, rows in record.items():
                if isinstance(rows, list):
                    parts.append(f'<p>{escape(text.get(key, key))}</p>')
                    parts.append(html_table(f'{prefix}-{lang}-{group}-{key}', rows))
        parts.append(f'<details><summary>{escape(text["markdown"])}</summary>'
                     f'<pre>{escape(report.render_report(payload, lang=lang))}</pre></details></div>')
    parts.append('<h4>CQ10</h4>' + badges([provenance["status"]]))
    parts.extend([html_table(prefix + "-cq10-explanation", cq10_rows),
                  html_table(prefix + "-cq10-status", [provenance["status"]]), '</section>'])
    return "".join(parts)


def _case_body(case_dir, item):
    en_text = (case_dir / item["file_en"]).read_text(encoding="utf-8")
    fr_text = (case_dir / item["file_fr"]).read_text(encoding="utf-8")
    return (f'<div class="md-report" data-lang="en">{render_markdown(en_text)}</div>'
            f'<div class="md-report" data-lang="fr">{render_markdown(fr_text)}</div>')


def _case_article(case_dir, item):
    cid = item["case_id"]
    return f'<article id="case-{escape(cid)}" data-case-id="{escape(cid)}">{_case_body(case_dir, item)}</article>'


def _case_details(case_dir, item, summary_html):
    cid = item["case_id"]
    return (f'<details id="case-{escape(cid)}" data-case-id="{escape(cid)}">'
            f'<summary>{summary_html}</summary>{_case_body(case_dir, item)}</details>')


def case_studies_html(case_dir=CASE_STUDIES_DIR):
    """Render the pre-registered R5 case studies and mitigations from manifest.json.

    Sensitivity reports (output-space reference) are omitted to keep the backup
    compact and are noted in the section intro as living in docs/case_studies_v5/.
    """
    case_dir = Path(case_dir)
    manifest = json.loads((case_dir / "manifest.json").read_text(encoding="utf-8"))
    cases = manifest["cases"]
    flagships = cases["flagships"]
    sample = cases["sample"]
    mitigations = cases["mitigations"]
    n_sensitivity = len(cases.get("sensitivity", []))
    run_name = manifest["run"]
    siblings = ", ".join(manifest.get("siblings", []))
    parts = [
        '<section id="case-studies"><h2>'
        + bilingual("Case studies (R5)", "Études de cas (R5)") + '</h2>',
        '<p>' + bilingual(
            f"Pre-registered R5 case studies and what-if mitigations for {run_name} "
            f"(pumping-reconstruction siblings: {siblings}; generated {manifest['generated_at_utc']}). "
            f"The {n_sensitivity} output-space reference sensitivity reports (reference=\"training_seasonal\") "
            "are omitted here to keep the offline file compact; they exist in docs/case_studies_v5/. "
            "Report links to .md and .ttl files are shown as plain text because this backup is a single file.",
            f"Études de cas R5 pré-enregistrées et scénarios d’atténuation pour {run_name} "
            f"(reconstructions de prélèvements comparées : {siblings} ; généré le {manifest['generated_at_utc']}). "
            f"Les {n_sensitivity} rapports de sensibilité à la référence en espace de sortie "
            "(reference=\"training_seasonal\") sont omis ici pour limiter la taille du fichier hors ligne ; "
            "ils se trouvent dans docs/case_studies_v5/. Les liens vers les fichiers .md et .ttl sont "
            "affichés en texte brut car cette sauvegarde est un fichier unique.",
        ) + '</p>',
    ]
    flagship_a = [item for item in flagships if item.get("section") == "flagship_a"]
    flagship_b_summary = [item for item in flagships if item.get("section") == "flagship_b_summary"]
    flagship_b = [item for item in flagships if item.get("section") == "flagship_b"]
    flagship_c = [item for item in flagships if item.get("section") == "flagship_c"]
    handled = len(flagship_a) + len(flagship_b_summary) + len(flagship_b) + len(flagship_c)
    if handled != len(flagships):
        raise ValueError(f"Unhandled flagship section(s) in {case_dir / 'manifest.json'}")

    parts.append('<h3>' + bilingual("Flagship (a) — NYLS-1 summer 2024",
                                    "Cas phare (a) — NYLS-1 été 2024") + '</h3>')
    for item in flagship_a:
        parts.append(_case_article(case_dir, item))

    parts.append('<h3>' + bilingual("Flagship (b) — 2023 drop (Pliocene & Corbières karst)",
                                    "Cas phare (b) — Baisse de 2023 (Pliocène et karst des Corbières)") + '</h3>')
    for item in flagship_b_summary:
        parts.append(_case_article(case_dir, item))
    for item in flagship_b:
        group_en = item.get("group", "")
        group_fr = AQUIFER_GROUP_FR.get(group_en, group_en)
        well = item.get("well", item["case_id"])
        summary = f'{escape(well)} — ' + bilingual(f'{group_en} ({item["window"]})',
                                                   f'{group_fr} ({item["window"]})')
        parts.append(_case_details(case_dir, item, summary))

    parts.append('<h3>' + bilingual("Flagship (c) — MILLAS C2-1 canal drop (summer 2023 vs 2022)",
                                    "Cas phare (c) — Baisse des canaux à MILLAS C2-1 (été 2023 vs 2022)") + '</h3>')
    for item in flagship_c:
        parts.append(_case_article(case_dir, item))

    parts.append('<h3>' + bilingual("Rule-selected sample", "Échantillon sélectionné par règle") + '</h3>')
    parts.append(
        '<details id="case-studies-sample"><summary>'
        + bilingual(
            f"Rule-selected sample ({len(sample)} wells: median and worst drought NSE per aquifer group)",
            f"Échantillon sélectionné par règle ({len(sample)} piézomètres : NSE de sécheresse médian et pire par groupe aquifère)",
        ) + '</summary>'
    )
    for item in sample:
        group_en = item.get("group", "")
        group_fr = AQUIFER_GROUP_FR.get(group_en, group_en)
        well = item.get("well", item["case_id"])
        roles = item.get("roles", "")
        nse = item.get("drought_nse")
        nse_txt = f"NSE {nse:.3f}" if isinstance(nse, (int, float)) else ""
        summary = f'{escape(well)} — ' + bilingual(
            f'{group_en} ({roles}, {nse_txt})',
            f'{group_fr} ({roles}, {nse_txt})',
        )
        parts.append(_case_details(case_dir, item, summary))
    parts.append('</details>')

    parts.append('<h3>' + bilingual("What-if mitigations", "Scénarios d’atténuation") + '</h3>')
    for item in mitigations:
        parts.append(_case_article(case_dir, item))

    parts.append('</section>')
    return "".join(parts), {
        "run": run_name,
        "generated_at_utc": manifest["generated_at_utc"],
        "flagships": len(flagships),
        "sample": len(sample),
        "mitigations": len(mitigations),
        "sensitivity_omitted": n_sensitivity,
    }


def benchmark_html(benchmark_md=BENCHMARK_MD):
    """Render docs/xai_benchmark_v5.md with its PNG figures embedded as data URIs."""
    benchmark_md = Path(benchmark_md)
    rendered = render_markdown(benchmark_md.read_text(encoding="utf-8"), base_dir=benchmark_md.parent)
    parts = [
        '<section id="benchmark"><h2>'
        + bilingual("Explanation benchmark (R5.3)", "Banc d’essai des explications (R5.3)") + '</h2>',
        '<p data-lang="fr">'
        + escape("Le rapport du banc d’essai ci-dessous est rendu directement depuis docs/xai_benchmark_v5.md "
                 "(en anglais) avec ses deux figures intégrées hors ligne.")
        + '</p>',
        f'<div class="md-report">{rendered}</div></section>',
    ]
    return "".join(parts)


def outputs_html(outputs=OUTPUTS):
    """The zone, crop and farm reports, as they are in docs/, each under its figure."""
    parts = ['<section id="outputs"><h2>' + bilingual("Zones, crops, farms and greenhouses", "Zones, cultures, exploitations et serres") + '</h2>',
             '<p data-lang="fr">' + escape("Les trois rapports ci-dessous sont rendus tels quels depuis docs/ (en anglais).") + '</p>']
    for path, figure in outputs:
        text = path.read_text(encoding="utf-8")
        title = next(line.lstrip("# ") for line in text.splitlines() if line.startswith("# "))
        parts.append(f'<details><summary>{escape(title)}</summary>' + render_markdown(f"![{title}]({figure})\n\n" + text, base_dir=path.parent) + '</details>')
    return "".join(parts) + '</section>'


def newest_input_timestamp(manifest, case_dir=CASE_STUDIES_DIR, benchmark_md=BENCHMARK_MD):
    """Return a deterministic UTC timestamp from the newest snapshot input file."""
    paths = [DATASET_DIR / "wells.parquet", DATASET_DIR / "heads_weekly.parquet",
             Path(benchmark_md), Path(case_dir) / "manifest.json"]
    for entry in manifest.get("files", {}).values():
        if isinstance(entry, dict) and entry.get("path"):
            paths.append(ROOT / entry["path"])
    for spec in EXPLANATIONS:
        run_dir = data.RUN_ROOT / spec[0]
        paths.extend((run_dir / "config.json", run_dir / "manifest.json"))
    case_manifest = json.loads((Path(case_dir) / "manifest.json").read_text(encoding="utf-8"))
    for bucket in ("flagships", "sample", "mitigations"):
        for item in case_manifest["cases"][bucket]:
            paths.append(Path(case_dir) / item["file_en"])
            paths.append(Path(case_dir) / item["file_fr"])
    paths.extend((ROOT / "reports/figures/r5_randomisation_v5.png",
                  ROOT / "reports/figures/r5_deletion_v5.png", *(path for pair in OUTPUTS for path in pair)))
    mtimes = [int(path.stat().st_mtime) for path in paths if path.is_file()]
    return datetime.fromtimestamp(max(mtimes), tz=timezone.utc).isoformat(timespec="seconds")


STYLE = """
body{font:16px/1.5 system-ui,sans-serif;color:#20313e;background:#f4f6f7;margin:0}
header,main,footer{max-width:1150px;margin:auto;padding:24px}header{border-bottom:1px solid #ccd5da}
h1,h2,h3{line-height:1.25}section{background:white;padding:22px;margin:24px 0;border-radius:8px}
a{color:#135c86}nav{display:flex;flex-wrap:wrap;gap:18px}button,select{font:inherit;padding:6px}
details{border-top:1px solid #d9e0e4;padding:12px 0}summary{cursor:pointer;font-weight:600}
.table-scroll{overflow:auto;max-height:520px}table{border-collapse:collapse;font-size:13px;min-width:100%}
th,td{border:1px solid #d9e0e4;padding:6px;text-align:left;vertical-align:top;max-width:360px;overflow-wrap:break-word}
th{background:#edf2f4;position:sticky;top:0}.badge{display:inline-block;border:2px solid;padding:2px 8px}
pre{white-space:pre-wrap;overflow-wrap:anywhere}.notice{background:#fff0cd;padding:12px}
.plot{height:350px}.legend{display:flex;flex-wrap:wrap;gap:14px}
.md-report h1{font-size:1.2em;margin-top:1em}.md-report h2{font-size:1.08em}.md-report h3{font-size:1em}
.md-report blockquote{border-left:3px solid #ccd5da;margin:10px 0;padding:4px 12px;color:#415463}
.figure-img{max-width:100%;height:auto;display:block;margin:12px auto;border:1px solid #d9e0e4}
article{border-top:1px solid #e3e9ec;padding-top:14px;margin-top:14px}
html[lang=en] [data-lang=fr],html[lang=fr] [data-lang=en]{display:none}
:target{outline:2px solid #135c86;outline-offset:4px}
"""

JAVASCRIPT = """
const blocks = [...document.querySelectorAll('script[data-kind="plotly"]')];
const figures = blocks.map(block => ({id:block.id.slice(0,-5), specs:JSON.parse(block.textContent)}));
const drawn = new Set(['well-map']);
function draw(item) {
  const figure = item.specs[document.documentElement.lang];
  Plotly.react(item.id, figure.data, figure.layout, {responsive:true, displaylogo:false});
  drawn.add(item.id);
}
function jumpToWell(event) {
  const anchor = event.points[0].customdata;
  if (typeof anchor === 'string' && document.getElementById(anchor)) location.hash = anchor;
}
document.getElementById('well-map').on('plotly_click', jumpToWell);
document.getElementById('language').addEventListener('change', event => {
  document.documentElement.lang = event.target.value;
  figures.filter(item => drawn.has(item.id)).forEach(draw);
});
if ('IntersectionObserver' in window) {
  const observer = new IntersectionObserver(entries => {
    entries.filter(entry => entry.isIntersecting).forEach(entry => {
      draw(figures.find(item => item.id === entry.target.id)); observer.unobserve(entry.target);
    });
  }, {rootMargin:'300px'});
  figures.filter(item => !drawn.has(item.id)).forEach(item => observer.observe(document.getElementById(item.id)));
} else figures.filter(item => !drawn.has(item.id)).forEach(draw);
"""


def build_offline(out=DEFAULT_OUT, store=None, built_at=None):
    """Write the complete snapshot and return measured build details."""
    if DATASET != "v5":
        raise ValueError("Set PFE_DATASET=v5 before building the offline dashboard")
    started = perf_counter()
    manifest = release.check("v5")
    built = str(built_at) if built_at is not None else newest_input_timestamp(manifest)
    store = cq.kg_store("v5") if store is None else store
    table = data.wells_table()
    core = table.loc[table["core"]]
    choices = cq_cards.graph_choices(store)
    outlines, outline_info = outcrop_traces(store)
    case_section, case_info = case_studies_html()
    benchmark_section = benchmark_html()
    version = git_version(("src", "ontology", "configs", "tests/test_dashboard_offline.py"))
    metadata = {"dataset": "v5", "graph_release": manifest["released"],
                "graph_files": manifest["files"], "code_version": version,
                "dirty": "+uncommitted-" in version, "built_at": built,
                "map_points": len(table), "core_wells": core["code_bss"].tolist(),
                "outcrops": outline_info,
                "explanations": [{"run": s[0], "well": s[1], "target": list(s[2]),
                                  "reference": list(s[3]) if isinstance(s[3], (tuple, list)) else s[3]}
                                 for s in EXPLANATIONS],
                "case_studies": case_info}
    parts = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<title>Groundwater dashboard — offline backup</title>', f'<style>{STYLE}</style></head><body>',
             '<header><h1>' + bilingual("Groundwater dashboard — offline backup", "Tableau de bord des nappes — sauvegarde hors ligne") + '</h1>',
             '<label for="language">English / Français </label><select id="language"><option value="en">English</option>'
             '<option value="fr">Français</option></select>',
             f'<p>Dataset / Jeu : v5 · Graph release / Graphe : {escape(manifest["released"])}<br>'
             f'Code : {escape(version)} · dirty : {str(metadata["dirty"]).lower()}<br>Inputs UTC : {escape(built)}</p>',
             '<nav><a href="#map">' + bilingual("Map", "Carte") + '</a><a href="#core">' + bilingual("Core wells", "Puits principaux")
             + '</a><a href="#console">' + bilingual("Frozen queries", "Requêtes figées") + '</a><a href="#explanations">'
             + bilingual("Frozen explanations", "Explications figées") + '</a><a href="#case-studies">'
             + bilingual("Case studies (R5)", "Études de cas (R5)") + '</a><a href="#benchmark">'
             + bilingual("Explanation benchmark (R5.3)", "Banc d’essai des explications (R5.3)") + '</a><a href="#outputs">'
             + bilingual("Zones, crops, farms and greenhouses", "Zones, cultures, exploitations et serres") + '</a></nav>',
             '</header><main>',
             '<section id="map"><h2>' + label("map_title") + '</h2>',
             '<p>' + bilingual("65 wells; click a core well to open its section. Grey outlines are mapped surface units.",
                               "65 puits ; cliquez sur un puits principal pour ouvrir sa section. Les contours gris représentent les unités affleurantes.") + '</p>',
             figure_html("well-map", {lang: map_figure(table, outlines, lang) for lang in ("en", "fr")}, inline_library=True),
             '<div class="legend">']
    for index, color in enumerate([*data.IPS_COLORS.values(), data.GREY, data.GREY]):
        title = (bilingual(TEXT["en"]["ips_labels"][index], TEXT["fr"]["ips_labels"][index]) if index < 7
                 else label("no_recent" if index == 7 else "missing_ips"))
        parts.append(f'<span><span style="color:rgb({color[0]},{color[1]},{color[2]})">●</span> {title}</span>')
    parts.extend(['</div><p>' + label("freshness") + '</p></section>',
                  '<section id="core"><h2>' + bilingual("Core wells", "Puits principaux") + '</h2><ul>'])
    for _, well in core.iterrows():
        code = well["code_bss"]
        parts.append(f'<li><a href="#{well_id(code)}">{escape(str(well["libelle_pe"]))} ({escape(code)})</a></li>')
    parts.append('</ul></section>')
    for index, (_, well) in enumerate(core.iterrows()):
        code = well["code_bss"]
        ident = well_id(code)
        hydro = data.well_hydrograph(code)
        parts.extend([f'<section id="{ident}"><h3>{escape(str(well["libelle_pe"]))} ({escape(code)})</h3>',
                      '<h4>' + label("hydrograph") + '</h4>',
                      figure_html(f'hydro-{index}', {lang: hydrograph_figure(hydro, lang) for lang in ("en", "fr")})])
        if hydro.empty:
            parts.append('<p>' + label("no_heads") + '</p>')
        for name, rows in data.well_context(store, code).items():
            parts.append(f'<h4>{name}</h4>' + html_table(f'{ident}-{name}', rows))
        parts.append('</section>')
    parts.append('<section id="console"><h2>' + bilingual("Frozen query console", "Console de requêtes figée") + '</h2>')
    for index, code in enumerate(CONSOLE_WELLS):
        parts.append(console_html(store, choices, code, index))
    parts.append('</section><section id="explanations"><h2>' + bilingual("Frozen explanations", "Explications figées") + '</h2>')
    for index, spec in enumerate(EXPLANATIONS):
        parts.append(explanation_html(store, spec, index))
    parts.append('</section>')
    parts.append(case_section)
    parts.append(benchmark_section)
    parts.append(outputs_html())
    parts.append('</main><footer>')
    for key in ("source_text", "translation", "manouba_info"):
        parts.append('<p>' + label(key) + '</p>')
    parts.append('<p>' + bilingual(explain_tab.TEXT["en"]["guard"], explain_tab.TEXT["fr"]["guard"]) + '</p>')
    parts.append('<p>' + bilingual(report.CAVEAT_LINE["en"], report.CAVEAT_LINE["fr"]) + '</p></footer>')
    parts.extend([json_block("snapshot-metadata", "metadata", metadata), f'<script>{JAVASCRIPT}</script></body></html>'])
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(parts), encoding="utf-8")
    return {**metadata, "path": str(out), "bytes": out.stat().st_size, "seconds": perf_counter() - started}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--built-at", default=None,
                        help="Optional fixed UTC timestamp string (defaults to newest input file mtime).")
    options = parser.parse_args()
    built = build_offline(options.out, built_at=options.built_at)
    print(f'{built["path"]}: {built["bytes"]:,} bytes ({built["bytes"] / 1024**2:.2f} MiB), '
          f'{built["seconds"]:.2f} s; {built["map_points"]} wells, '
          f'{built["outcrops"]["polygons"]} outcrop polygons, '
          f'{len(built["explanations"])} explanations, '
          f'{built["case_studies"]["flagships"]} flagships / '
          f'{built["case_studies"]["sample"]} sample / '
          f'{built["case_studies"]["mitigations"]} mitigations')


if __name__ == "__main__":
    main()
