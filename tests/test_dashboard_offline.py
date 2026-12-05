"""Check the single-file defence backup without a browser or network (R6.2).

Parse actual HTML resources separately from literal evidence IRIs. Compare
the embedded tables and plots with direct graph and explanation calls so a
well-formed but stale snapshot cannot pass.
"""
from datetime import date
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import pandas as pd
import pyoxigraph as ox

from src.config import DATASET
from src.dashboard import cq_cards, data, explain_tab, offline
from src.explain import report, result_graph
from src.kg import cq, release


class SnapshotParser(HTMLParser):
    """Collect JSON and visible cells, rejecting resources rather than text IRIs."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.documents = 0
        self.doctypes = 0
        self.ids = set()
        self.links = []
        self.blocks = {}
        self.kinds = {}
        self.script = None
        self.script_parts = []
        self.in_style = False
        self.table = None
        self.tables = {}
        self.cell = None

    def handle_decl(self, declaration):
        if declaration.lower() == "doctype html":
            self.doctypes += 1

    def check_css(self, value):
        assert not re.search(r'@import\b', value, re.I), "CSS import"
        for resource in re.findall(r'url\(\s*[\'"]?([^\s)\'"]+)', value, re.I):
            assert resource.startswith(("data:", "#")), f"external CSS: {resource}"

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.documents += 1
        ident = attrs.get("id")
        if ident:
            assert ident not in self.ids, f"duplicate id {ident}"
            self.ids.add(ident)
        for name, value in attrs.items():
            if name in ("src", "href", "srcset", "poster", "data"):
                assert value and value.startswith(("#", "data:")), f"external {tag} {name}={value}"
            if name == "style":
                self.check_css(value)
        if tag == "a":
            self.links.append(attrs["href"])
        if tag == "script":
            assert "src" not in attrs, "script src is forbidden"
            if attrs.get("type") == "application/json":
                self.script = ident
                self.script_parts = []
                self.kinds[ident] = attrs.get("data-kind")
        if tag == "style":
            self.in_style = True
        if tag == "table":
            self.table = ident
            self.tables[ident] = []
        if tag == "tr" and self.table:
            self.row = []
        if tag == "td" and self.table:
            self.cell = []

    def handle_data(self, value):
        if self.script:
            self.script_parts.append(value)
        if self.in_style:
            self.check_css(value)
        if self.cell is not None:
            self.cell.append(value)

    def handle_endtag(self, tag):
        if tag == "script" and self.script:
            self.blocks[self.script] = json.loads("".join(self.script_parts), parse_constant=self.bad_number)
            self.script = None
        if tag == "style":
            self.in_style = False
        if tag == "td" and self.cell is not None:
            self.row.append("".join(self.cell))
            self.cell = None
        if tag == "tr" and self.table and self.row:
            self.tables[self.table].append(self.row)
        if tag == "table":
            self.table = None

    @staticmethod
    def bad_number(value):
        raise AssertionError(f"non-JSON number: {value}")


def json_values(value):
    """JSON has arrays and null, whereas the pipeline also has tuples and NaN."""
    if isinstance(value, dict):
        return {key: json_values(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_values(item) for item in value]
    if isinstance(value, float) and pd.isna(value):
        return None
    return value


def canonical(rows):
    """SPARQL row order is unspecified, including the CQ10 GROUP_CONCAT."""
    cleaned = []
    for row in rows:
        row = json_values(row)
        if row.get("citedInfluences"):
            row["citedInfluences"] = " ".join(sorted(row["citedInfluences"].split()))
        cleaned.append(json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False))
    return sorted(cleaned)


def same_table(parsed, ident, expected):
    assert canonical(parsed.blocks[ident + "-rows"]) == canonical(expected), ident
    displayed = data.display_table(expected)
    expected_cells = [[str(value) if pd.notna(value) else "—" for value in row]
                      for row in displayed.itertuples(index=False, name=None)]
    # GROUP_CONCAT tokens can differ in order in separately evaluated CQ10.
    if ident.endswith("-cq10-explanation"):
        column = list(displayed.columns).index("citedInfluences")
        actual_cells = [row[:] for row in parsed.tables[ident]]
        for rows in (expected_cells, actual_cells):
            for row in rows:
                row[column] = " ".join(sorted(row[column].split()))
    else:
        actual_cells = parsed.tables.get(ident, [])
    assert sorted(actual_cells) == sorted(expected_cells), ident


def test_resource_detection():
    good = ('<!DOCTYPE html><html><body><table><tr><td>https://example.org/evidence</td></tr></table>'
            '<script>const iri="http://example.org/text";</script><a href="#well">Well</a></body></html>')
    SnapshotParser().feed(good)
    bad = ('<img src="https://example.org/image">', '<a href="http://example.org/">x</a>',
           '<script src="plotly.js"></script>', '<script src="https://example.org/js"></script>',
           '<link href="//example.org/style.css">', '<style>@import "https://example.org/css";</style>',
           '<style>body{background:url(https://example.org/image)}</style>',
           '<p style="background:url(\'http://example.org/image\')">x</p>')
    for text in bad:
        try:
            SnapshotParser().feed(text)
        except AssertionError:
            pass
        else:
            raise AssertionError(f"resource escaped detection: {text}")
    hostile = [{"text": '</script><script src="https://example.org/js">', "missing": float("nan")}]
    parsed = SnapshotParser()
    parsed.feed(offline.html_table("escaping", hostile))
    assert parsed.blocks["escaping-rows"][0] == {"text": hostile[0]["text"], "missing": None}
    print("  1. resource checks reject remote/local dependencies; literal IRIs and escaped evidence are allowed")


def test_map_and_wells(parsed, metadata, store):
    table = data.wells_table()
    core = table.loc[table["core"]]
    assert metadata["map_points"] == len(table) == 65
    assert metadata["core_wells"] == core.code_bss.tolist()
    assert metadata["graph_release"] == release.check("v5")["released"]
    assert metadata["code_version"] and isinstance(metadata["dirty"], bool)
    figures = parsed.blocks["well-map-json"]
    for lang in ("en", "fr"):
        figure = figures[lang]
        points = [trace for trace in figure["data"] if trace.get("meta") == "wells"]
        assert len(points) == 1
        points = points[0]
        assert points["x"] == table.x.tolist() and points["y"] == table.y.tolist()
        assert len(points["x"]) == 65
        expected_colors = [data.IPS_COLORS.get(value, data.GREY) for value in table.map_class]
        assert points["marker"]["color"] == [f'rgb({r},{g},{b})' for r, g, b in expected_colors]
        assert figure["layout"]["yaxis"]["scaleanchor"] == "x"
        assert figure["layout"]["yaxis"]["scaleratio"] == 1
        for point, (_, well) in zip(points["text"], table.iterrows()):
            assert well["code_bss"] in point
            if pd.notna(well["head"]):
                assert f'{well["head"]:.2f}' in point
            if pd.notna(well["latest_week"]):
                assert well["latest_week"].strftime("%Y-%m-%d") in point
        assert {anchor for anchor in points["customdata"] if anchor} == {offline.well_id(code) for code in core.code_bss}
    assert metadata["outcrops"]["polygons"] > 0
    assert len(figures["en"]["data"]) == len(metadata["outcrops"]["units"]) + 1
    for index, code in enumerate(core.code_bss):
        assert offline.well_id(code) in parsed.ids
        assert "#" + offline.well_id(code) in parsed.links
        hydro = data.well_hydrograph(code)
        for lang in ("en", "fr"):
            trace = parsed.blocks[f'hydro-{index}-json'][lang]["data"][0]
            assert trace["x"] == hydro.week.dt.strftime("%Y-%m-%d").tolist()
            assert trace["y"] == hydro["head"].tolist()
        for name, rows in data.well_context(store, code).items():
            same_table(parsed, offline.well_id(code) + "-" + name, rows.to_dict("records"))
    print(f"  2. all 65 map points, colours/tooltips/anchors, {len(core)} core hydrographs and CQ1/CQ14 tables match")


def test_console(parsed, store):
    choices = cq_cards.graph_choices(store)
    total = 0
    for index, code in enumerate(("10964X0119/NYLS-1", "10906X0039/C2-1")):
        assignments = cq.ask(store, "cq01_assignments", W=choices["W"][code])
        context = {"W": choices["W"][code], "U": choices["U"][assignments[0]["unitCode"]],
                   "year": 2024, "r": 5000.0, "policy": choices["policy"]["main"],
                   "extent": choices["extent"], "window": ox.Literal("train"),
                   "pair": choices["pair"][sorted(choices["pair"])[0]], "yearStart": 2017, "yearEnd": 2025,
                   "periodStart": cq_cards.date_term(date(2023, 7, 1)),
                   "periodEnd": cq_cards.date_term(date(2023, 9, 30))}
        context.update({key: choices[key][code] for key in ("outcrop_zone", "reach_zone", "crop_zone")})
        for card in cq_cards.CARDS:
            if card.active:
                for spec in card.queries:
                    rows = cq.ask(store, spec.name, **spec.params(context))
                    same_table(parsed, f'console-{index}-{spec.name}', rows)
                    assert parsed.blocks[f'console-{index}-{spec.name}-timing'] >= 0
                    total += 1
    assert total == 80
    print("  3. all 80 frozen query answers and visible cells equal direct cq.ask calls")


def test_explanation(parsed, store):
    run = data.RUN_ROOT / "_smoke/hgnn_D"
    target = ("2020-06-01", "2020-09-30")
    direct = report.build_report_data(run, data.DEFAULT_WELL, target, dataset="v5", store=store)
    saved = parsed.blocks["explanation-0-report"]
    for key in ("contributions", "statements"):
        assert canonical(saved[key]) == canonical(direct[key]), key
    assert canonical([saved["total"]]) == canonical([direct["total"]])
    assert saved == json_values(direct)
    assert saved["records"] == direct["records"]
    for lang in ("en", "fr"):
        figure = parsed.blocks["explanation-0-contributions-json"][lang]
        assert figure["data"][0]["y"] == [row["mean_m"] for row in direct["contributions"]]
        same_table(parsed, "explanation-0-contributions-" + lang,
                   explain_tab.contribution_table(direct, lang).to_dict("records"))
    graph, refs, _ = result_graph.build_result_graph(run, data.DEFAULT_WELL, target, dataset="v5", store=store)
    cq10 = result_graph.query_cq10(graph, refs, base_store=store)
    same_table(parsed, "explanation-0-cq10-explanation", cq10["explanation_rows"])
    same_table(parsed, "explanation-0-cq10-status", [cq10["status"]])
    print("  4. smoke contributions, statements, records, totals and CQ10 equal the direct explanation pipeline")


def main():
    started = perf_counter()
    assert DATASET == "v5", "set PFE_DATASET=v5"
    with patch("socket.create_connection", side_effect=AssertionError("network forbidden")), \
         patch("socket.socket.connect", side_effect=AssertionError("network forbidden")):
        test_resource_detection()
        store = cq.kg_store("v5")
        with TemporaryDirectory(prefix="T119-") as folder:
            out = Path(folder) / "nested/index.html"
            built = offline.build_offline(out, store=store)
            assert built["seconds"] < 180, built
            assert out.is_file() and list(out.parent.iterdir()) == [out]
            text = out.read_text(encoding="utf-8")
            parsed = SnapshotParser()
            parsed.feed(text)
            parsed.close()
            assert parsed.documents == parsed.doctypes == 1
            assert text.rstrip().endswith("</html>")
            assert all(link[1:] in parsed.ids for link in parsed.links)
            assert sum(kind == "plotly" for kind in parsed.kinds.values()) == 35
            for block, kind in parsed.kinds.items():
                if kind == "plotly":
                    for figure in parsed.blocks[block].values():
                        assert "data" in figure and "layout" in figure
            assert '<script src=' not in text.lower()
            assert "plotly.js" in text and "Plotly.newPlot" in text
            decoded = unescape(text)
            for lang in ("en", "fr"):
                assert explain_tab.TEXT[lang]["smoke"] in decoded
                assert report.CAVEAT_LINE[lang] in decoded
                for card in cq_cards.CARDS:
                    if card.active:
                        assert (card.en if lang == "en" else card.fr) in decoded
            assert 'value="fr"' in text and "plotly_click" in text and "Plotly.react" in text
            metadata = parsed.blocks["snapshot-metadata"]
            test_map_and_wells(parsed, metadata, store)
            test_console(parsed, store)
            test_explanation(parsed, store)
            print(f'     file: {built["bytes"]:,} bytes ({built["bytes"] / 1024**2:.2f} MiB); '
                  f'build {built["seconds"]:.2f} s; outcrop polygons {metadata["outcrops"]["polygons"]}')
    print(f'test_dashboard_offline: all checks passed in {perf_counter() - started:.1f} s')


if __name__ == "__main__":
    main()
