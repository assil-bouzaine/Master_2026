"""Freeze the dashboard in one local HTML file (v5 plan R6.2).

The defence room may have no network or Python server. Store the real query
answers, observed heads and a saved-run explanation beside an inline Plotly
library. Nothing here fits a model or changes the graph.
"""
import argparse
from datetime import date, datetime, timezone
from html import escape
import json
from pathlib import Path
from time import perf_counter

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.utils import PlotlyJSONEncoder
import pyoxigraph as ox
from pyproj import Transformer
from shapely import from_wkt
from shapely.ops import transform

from src.config import DATASET, ROOT
from src.dashboard import cq_cards, data, explain_tab
from src.dashboard.app import STATUS_COLORS, TEXT
from src.explain import report, result_graph
from src.kg import cq, release
from src.kg.build_kg import git_version


DEFAULT_OUT = ROOT / "reports/dashboard_offline/index.html"
CONSOLE_WELLS = (data.DEFAULT_WELL, "10906X0039/C2-1")
# The lead can replace or extend this list with reviewed R4/R5 runs later.
EXPLANATIONS = (("_smoke/hgnn_D", data.DEFAULT_WELL, ("2020-06-01", "2020-09-30")),)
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


def html_table(ident, rows):
    """Display every row at full numeric precision, with raw answers for audit.

    IRIs are text, never network links. Shortening follows the live dashboard.
    The embedded original rows let checks distinguish IRIs from resources.
    """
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
        parts.append("<tr>" + "".join(
            f'<td>{escape(str(value)) if pd.notna(value) else "—"}</td>' for value in row) + "</tr>")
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


def console_html(store, choices, code, index):
    context = default_context(store, choices, code)
    parts = [f'<section id="console-{index}"><h3>{escape(code)}</h3>',
             f'<p>{label("parameters")}: {escape(str({k: str(v) for k, v in context.items()}))}</p>']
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
            parts.extend([f'<h4>{answer["name"]}</h4>',
                          json_block(ident + "-timing", "timing", answer["milliseconds"]),
                          '<p>' + bilingual(TEXT["en"]["time"].format(value=answer["milliseconds"]),
                                            TEXT["fr"]["time"].format(value=answer["milliseconds"])) + '</p>',
                          badges(answer["rows"]), html_table(ident, answer["rows"])])
        parts.append('</details>')
    return "".join(parts) + '</section>'


def explanation_html(store, spec, index):
    run, code, target = spec
    explain_tab.validate_window(target)
    graph, refs, payload = result_graph.build_result_graph(data.RUN_ROOT / run, code, target,
                                                          dataset="v5", store=store)
    provenance = result_graph.query_cq10(graph, refs, base_store=store)
    prefix = f'explanation-{index}'
    parts = [f'<section id="{prefix}"><h3>{escape(run)} — {escape(code)} — {escape(" → ".join(target))}</h3>']
    if "_smoke" in Path(run).parts:
        parts.append('<p class="notice">' + bilingual(explain_tab.TEXT["en"]["smoke"],
                                                       explain_tab.TEXT["fr"]["smoke"]) + '</p>')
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
    for lang in ("en", "fr"):
        parts.append(f'<p data-lang="{lang}">' + escape(explain_tab.TEXT[lang]["query_time"].format(
            **provenance["timings_ms"])) + '</p>')
    parts.extend([html_table(prefix + "-cq10-explanation", provenance["explanation_rows"]),
                  html_table(prefix + "-cq10-status", [provenance["status"]]), '</section>'])
    return "".join(parts)


STYLE = """
body{font:16px/1.5 system-ui,sans-serif;color:#20313e;background:#f4f6f7;margin:0}
header,main,footer{max-width:1150px;margin:auto;padding:24px}header{border-bottom:1px solid #ccd5da}
h1,h2,h3{line-height:1.25}section{background:white;padding:22px;margin:24px 0;border-radius:8px}
a{color:#135c86}nav{display:flex;flex-wrap:wrap;gap:18px}button,select{font:inherit;padding:6px}
details{border-top:1px solid #d9e0e4;padding:12px 0}summary{cursor:pointer;font-weight:600}
.table-scroll{overflow:auto;max-height:520px}table{border-collapse:collapse;font-size:13px;width:100%}
th,td{border:1px solid #d9e0e4;padding:6px;text-align:left;vertical-align:top;overflow-wrap:anywhere}
th{background:#edf2f4;position:sticky;top:0}.badge{display:inline-block;border:2px solid;padding:2px 8px}
pre{white-space:pre-wrap;overflow-wrap:anywhere}.notice{background:#fff0cd;padding:12px}
.plot{height:350px}.legend{display:flex;flex-wrap:wrap;gap:14px}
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


def build_offline(out=DEFAULT_OUT, store=None):
    """Write the complete snapshot and return measured build details."""
    if DATASET != "v5":
        raise ValueError("Set PFE_DATASET=v5 before building the offline dashboard")
    started = perf_counter()
    built = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest = release.check("v5")
    store = cq.kg_store("v5") if store is None else store
    table = data.wells_table()
    core = table.loc[table["core"]]
    choices = cq_cards.graph_choices(store)
    outlines, outline_info = outcrop_traces(store)
    version = git_version(("src", "ontology", "configs", "tests/test_dashboard_offline.py"))
    metadata = {"dataset": "v5", "graph_release": manifest["released"],
                "graph_files": manifest["files"], "code_version": version,
                "dirty": "+uncommitted-" in version, "built_at": built,
                "map_points": len(table), "core_wells": core["code_bss"].tolist(), "outcrops": outline_info}
    parts = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<title>Groundwater dashboard — offline backup</title>', f'<style>{STYLE}</style></head><body>',
             '<header><h1>' + bilingual("Groundwater dashboard — offline backup", "Tableau de bord des nappes — sauvegarde hors ligne") + '</h1>',
             '<label for="language">English / Français </label><select id="language"><option value="en">English</option>'
             '<option value="fr">Français</option></select>',
             f'<p>Dataset / Jeu : v5 · Graph release / Graphe : {escape(manifest["released"])}<br>'
             f'Code : {escape(version)} · dirty : {str(metadata["dirty"]).lower()}<br>UTC : {built}</p>',
             '<nav><a href="#map">' + bilingual("Map", "Carte") + '</a><a href="#core">' + bilingual("Core wells", "Puits principaux")
             + '</a><a href="#console">' + bilingual("Frozen queries", "Requêtes figées") + '</a><a href="#explanations">'
             + bilingual("Frozen explanations", "Explications figées") + '</a></nav>', '</header><main>',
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
    parts.append('</section></main><footer>')
    for key in ("source_text", "translation", "manouba_info", "scenario_wait"):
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
    options = parser.parse_args()
    built = build_offline(options.out)
    print(f'{built["path"]}: {built["bytes"]:,} bytes ({built["bytes"] / 1024**2:.2f} MiB), '
          f'{built["seconds"]:.2f} s; {built["map_points"]} wells, '
          f'{built["outcrops"]["polygons"]} outcrop polygons')


if __name__ == "__main__":
    main()
