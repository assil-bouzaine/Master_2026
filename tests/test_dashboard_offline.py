"""Check the single-file defence backup without a browser or network (R6.2).

Parse actual HTML resources separately from literal evidence IRIs. Compare
the embedded tables and plots with direct graph and explanation calls so a
well-formed but stale snapshot cannot pass.
"""
import base64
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

from src.config import DATASET, ROOT
from src.dashboard import cq_cards, data, explain_tab, offline
from src.explain import report, result_graph
from src.kg import cq, release


class SnapshotParser(HTMLParser):
    """Collect JSON, visible cells, sections, case studies and benchmark elements."""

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
        self.section_stack = []
        self.section_text = {}
        self.section_links = {}
        self.section_tables = {}
        self.section_images = {}
        self.tag_depth = {}
        self.case_stack = []
        self.case_occurrences = []
        self.case_tags = {}
        self.case_open = {}
        self.case_langs = {}
        self.lang_stack = []
        self.case_lang_text = {}

    def handle_decl(self, declaration):
        if declaration.lower() == "doctype html":
            self.doctypes += 1

    def check_css(self, value):
        assert not re.search(r'@import\b', value, re.I), "CSS import"
        for resource in re.findall(r'url\(\s*[\'"]?([^\s)\'"]+)', value, re.I):
            assert not resource.lower().startswith(("http:", "https:", "//")), f"network CSS: {resource}"
            assert resource.startswith(("data:", "#")), f"external CSS: {resource}"

    def _current_section(self):
        for ident in reversed(self.section_stack):
            if ident in ("explanations", "case-studies", "benchmark", "outputs"):
                return ident
        return None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tag_depth[tag] = self.tag_depth.get(tag, 0) + 1
        if tag == "html":
            self.documents += 1
        ident = attrs.get("id")
        if ident:
            assert ident not in self.ids, f"duplicate id {ident}"
            self.ids.add(ident)
        for name, value in attrs.items():
            if name in ("src", "href", "srcset", "poster", "data"):
                assert value, f"empty {tag} {name}"
                assert not value.lower().startswith(("http:", "https:", "//")), f"network {tag} {name}={value}"
                assert value.startswith(("#", "data:")), f"external {tag} {name}={value}"
            if name == "style":
                self.check_css(value)
        if tag == "section":
            self.section_stack.append(ident)
        cur_section = self._current_section()
        if "data-case-id" in attrs:
            cid = attrs["data-case-id"]
            self.case_stack.append((tag, self.tag_depth[tag], cid))
            self.case_occurrences.append((cur_section, cid))
            self.case_tags[cid] = tag
            self.case_open[cid] = "open" in attrs
            self.case_langs.setdefault(cid, [])
        if "data-lang" in attrs:
            lang = attrs["data-lang"]
            self.lang_stack.append((tag, self.tag_depth[tag], lang))
            if self.case_stack and "md-report" in (attrs.get("class") or "").split():
                cid = self.case_stack[-1][2]
                self.case_langs[cid].append(lang)
                self.case_lang_text.setdefault((cid, lang), [])
        if tag == "a":
            self.links.append(attrs["href"])
            if cur_section:
                self.section_links.setdefault(cur_section, []).append(attrs["href"])
        if tag == "img" and cur_section:
            self.section_images.setdefault(cur_section, []).append(attrs.get("src", ""))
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
            if ident is not None:
                self.tables[ident] = []
            if cur_section:
                self.section_tables[cur_section] = self.section_tables.get(cur_section, 0) + 1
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
        cur_section = self._current_section()
        if cur_section and not self.script and not self.in_style:
            self.section_text.setdefault(cur_section, []).append(value)
        if self.case_stack and self.lang_stack and not self.script and not self.in_style:
            key = (self.case_stack[-1][2], self.lang_stack[-1][2])
            if key in self.case_lang_text:
                self.case_lang_text[key].append(value)

    def handle_endtag(self, tag):
        depth = self.tag_depth.get(tag, 0)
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
        if self.lang_stack and self.lang_stack[-1][0] == tag and self.lang_stack[-1][1] == depth:
            self.lang_stack.pop()
        if self.case_stack and self.case_stack[-1][0] == tag and self.case_stack[-1][1] == depth:
            self.case_stack.pop()
        if tag == "section" and self.section_stack:
            self.section_stack.pop()
        if depth > 0:
            self.tag_depth[tag] = depth - 1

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
    expected_cells = [[offline.readable(value) if pd.notna(value) else "—" for value in row]
                      for row in displayed.itertuples(index=False, name=None)]
    # what is shown is the exact answer, rounded: never off by more than half of its last printed step, and only decimal numbers are touched
    for row, cells in zip(displayed.itertuples(index=False, name=None), expected_cells):
        for value, text in zip(row, cells):
            if isinstance(value, float) and pd.notna(value):
                step = 0.5 if abs(value) >= 99.995 else 0.005 if abs(value) >= 1 else 0.0051 * abs(value)
                assert abs(float(text.replace(",", "")) - value) <= step * (1 + 1e-9), (ident, value, text)
            elif pd.notna(value):
                assert text == str(value), (ident, value, text)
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


def test_readable():
    for value, text in ((266.6666666666667, "267"), (785097.5946693851, "785,098"), (-9.949999999999996, "-9.95"), (0.0, "0"), (-0.0, "0"), (5000.0, "5000"), (2024.0, "2024"), (10000.0, "10,000"), (4436.8086, "4437"), (9999.6, "10,000"), (46.5, "46.5"), (99.996, "100"), (-11586.56, "-11,587"), (0.625, "0.625"),
                        (0.00012345, "0.000123"), (1e-07, "1e-07"), (-0.001234, "-0.00123"), (2.0, "2"), (2024, "2024"), (True, "True"), ("671AA00", "671AA00"), ("12.50", "12.50")):
        assert offline.readable(value) == text, (value, offline.readable(value), text)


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
    flat = offline.render_markdown("See [report.md](flagships/report.md) and [graph.ttl](cq10/graph.ttl).")
    assert "<a " not in flat and "href=" not in flat
    assert "report.md" in flat and "graph.ttl" in flat
    try:
        offline.render_markdown("![x](https://example.org/x.png)", base_dir=ROOT)
    except ValueError:
        pass
    else:
        raise AssertionError("remote markdown image escaped rejection")
    print("  1. resource checks reject remote/local dependencies; literal IRIs, escaped evidence and flattened markdown links are allowed")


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
        context.update(aquifer=choices["aquifer"]["DG243"], kind=choices["kind"]["IntensiveAbstraction"], commune=choices["well_commune"][code],
                       conversion=choices["conversion"]["soilless-greenhouse"])
        for card in cq_cards.CARDS:
            if card.active:
                for spec in card.queries:
                    rows = cq.ask(store, spec.name, **spec.params(context))
                    same_table(parsed, f'console-{index}-{spec.name}', rows)
                    total += 1
    shown = " ".join(" ".join(parts) for parts in parsed.section_text.values())
    assert shown.count("conversion = olive-grove-to-soilless-greenhouse") == 2 and shown.count("yearStart = 2017") == 2 and "aquifer = DG243" in shown and "W = <http" not in shown, "the parameters are not in words"
    assert total == 104
    print("  3. all 104 frozen query answers and visible cells equal direct cq.ask calls")


def test_explanations(parsed, store):
    assert len(offline.EXPLANATIONS) == 4
    exp_text = "".join(parsed.section_text.get("explanations", []))
    assert "p5_M2_D_r1" in exp_text
    assert "_smoke" not in exp_text
    for index, (run_name, well_code, target, reference) in enumerate(offline.EXPLANATIONS):
        assert run_name == "p5_M2_D_r1"
        run = data.RUN_ROOT / run_name
        direct = report.build_report_data(run, well_code, target, reference=reference, dataset="v5", store=store)
        prefix = f"explanation-{index}"
        saved = parsed.blocks[prefix + "-report"]
        for key in ("contributions", "statements"):
            assert canonical(saved[key]) == canonical(direct[key]), (prefix, key)
        assert canonical([saved["total"]]) == canonical([direct["total"]]), prefix
        assert saved == json_values(direct), prefix
        assert saved["records"] == direct["records"], prefix
        for lang in ("en", "fr"):
            figure = parsed.blocks[prefix + "-contributions-json"][lang]
            assert figure["data"][0]["y"] == [row["mean_m"] for row in direct["contributions"]]
            same_table(parsed, prefix + "-contributions-" + lang,
                       explain_tab.contribution_table(direct, lang).to_dict("records"))
        graph, refs, _ = result_graph.build_result_graph(
            run, well_code, target, reference=reference, dataset="v5", store=store
        )
        cq10 = result_graph.query_cq10(graph, refs, base_store=store)
        same_table(parsed, prefix + "-cq10-explanation", cq10["explanation_rows"])
        same_table(parsed, prefix + "-cq10-status", [cq10["status"]])
    print(f"  4. all {len(offline.EXPLANATIONS)} p5_M2_D_r1 explanations (average year + reference windows) match the direct pipeline; no _smoke run")


def test_case_studies(parsed):
    manifest = json.loads((offline.CASE_STUDIES_DIR / "manifest.json").read_text(encoding="utf-8"))
    cases = manifest["cases"]
    expected = [item["case_id"] for bucket in ("flagships", "sample", "mitigations") for item in cases[bucket]]
    in_section = [cid for section, cid in parsed.case_occurrences if section == "case-studies"]
    assert len(in_section) == len(expected) == len(set(in_section))
    assert set(in_section) == set(expected)
    assert not parsed.section_links.get("case-studies"), "links inside case studies must be plain text"
    section_text = "".join(parsed.section_text.get("case-studies", []))
    assert "docs/case_studies_v5/" in section_text
    for item in cases.get("sensitivity", []):
        assert item["case_id"] not in parsed.case_tags
    for bucket in ("flagships", "sample", "mitigations"):
        for item in cases[bucket]:
            cid = item["case_id"]
            assert parsed.case_langs.get(cid) == ["en", "fr"], f"{cid} languages: {parsed.case_langs.get(cid)}"
            for lang, key in (("en", "file_en"), ("fr", "file_fr")):
                first_heading = next(
                    line.lstrip("# ").strip()
                    for line in (offline.CASE_STUDIES_DIR / item[key]).read_text(encoding="utf-8").splitlines()
                    if line.startswith("#")
                )
                rendered_text = "".join(parsed.case_lang_text[(cid, lang)])
                assert first_heading.replace("`", "") in rendered_text, (cid, lang, first_heading)
            if item.get("section") in ("flagship_b", "sample"):
                assert parsed.case_tags[cid] == "details" and not parsed.case_open[cid], cid
    print(f"  5. all {len(expected)} case studies (flagships, sample, mitigations) appear once in EN/FR; links flattened; sensitivity omitted")


def test_benchmark(parsed):
    # The expected content follows docs/xai_benchmark_v5.md, so the check stays right when the black-box rows and
    # Table 4 arrive (src.explain.r5_xai report after the GPU step r5_xai_bb).
    md_text = (ROOT / "docs" / "xai_benchmark_v5.md").read_text(encoding="utf-8")
    n_tables = sum(line.startswith("## Table ") for line in md_text.splitlines())
    assert parsed.section_tables.get("benchmark") == n_tables, (parsed.section_tables.get("benchmark"), n_tables)
    images = parsed.section_images.get("benchmark", [])
    assert len(images) == 2, f"expected 2 benchmark images, got {len(images)}"
    expected_pngs = [
        (ROOT / "reports/figures/r5_randomisation_v5.png").read_bytes(),
        (ROOT / "reports/figures/r5_deletion_v5.png").read_bytes(),
    ]
    for uri, raw_png in zip(images, expected_pngs):
        assert uri.startswith("data:image/png;base64,"), uri[:40]
        assert base64.b64decode(uri.split(",", 1)[1]) == raw_png
    bench_text = "".join(parsed.section_text.get("benchmark", []))
    assert "How to read this" in bench_text
    pending = "pending (final fits not yet available)"
    assert (pending in bench_text) == (pending in md_text)
    print(f"  6. benchmark section has {n_tables} tables, 'How to read this', the black-box rows as the report has them, "
          "and 2 exact base64 PNGs")


def test_outputs(parsed):
    images = parsed.section_images.get("outputs", [])
    assert [base64.b64decode(uri.split(",", 1)[1]) for uri in images] == [figure.read_bytes() for _, figure in offline.OUTPUTS] and len(images) == 4
    text = "".join(parsed.section_text.get("outputs", []))
    for path, _ in offline.OUTPUTS:
        assert next(line.lstrip("# ") for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("# ")) in text
    print("  7. the zone, crop, farm and greenhouse reports are there, each with its exact figure")


def main():
    started = perf_counter()
    assert DATASET == "v5", "set PFE_DATASET=v5"
    with patch("socket.create_connection", side_effect=AssertionError("network forbidden")), \
         patch("socket.socket.connect", side_effect=AssertionError("network forbidden")):
        test_readable()
        test_resource_detection()
        store = cq.kg_store("v5")
        with TemporaryDirectory(prefix="T132-") as folder:
            out = Path(folder) / "nested/index.html"
            out_second = Path(folder) / "nested_second/index.html"
            built = offline.build_offline(out, store=store)
            built_second = offline.build_offline(out_second, store=store)
            assert built["seconds"] < 180, built
            assert built["bytes"] < 30 * 1000 * 1000, f'file too large: {built["bytes"]:,} bytes'
            assert out.is_file() and list(out.parent.iterdir()) == [out]
            first_bytes = out.read_bytes()
            second_bytes = out_second.read_bytes()
            if first_bytes != second_bytes:
                first_txt = first_bytes.decode("utf-8", errors="replace")
                second_txt = second_bytes.decode("utf-8", errors="replace")
                pos = next((i for i, (a, b) in enumerate(zip(first_txt, second_txt)) if a != b),
                           min(len(first_txt), len(second_txt)))
                raise AssertionError(
                    f"two consecutive builds are not byte-identical at char {pos}: "
                    f"{first_txt[max(0, pos - 40):pos + 80]!r} != {second_txt[max(0, pos - 40):pos + 80]!r}"
                )
            print(f'  0. two consecutive builds are byte-identical ({built["bytes"]:,} bytes, '
                  f'{built["seconds"]:.2f} s & {built_second["seconds"]:.2f} s)')
            text = out.read_text(encoding="utf-8")
            parsed = SnapshotParser()
            parsed.feed(text)
            parsed.close()
            assert parsed.documents == parsed.doctypes == 1
            assert text.rstrip().endswith("</html>")
            assert all(link[1:] in parsed.ids for link in parsed.links)
            expected_plots = 1 + len(data.wells_table().loc[lambda df: df["core"]]) + len(offline.EXPLANATIONS)
            assert sum(kind == "plotly" for kind in parsed.kinds.values()) == expected_plots
            for block, kind in parsed.kinds.items():
                if kind == "plotly":
                    for figure in parsed.blocks[block].values():
                        assert "data" in figure and "layout" in figure
            assert '<script src=' not in text.lower()
            assert "plotly.js" in text and "Plotly.newPlot" in text
            decoded = unescape(text)
            for lang in ("en", "fr"):
                assert explain_tab.TEXT[lang]["smoke"] not in decoded
                assert report.CAVEAT_LINE[lang] in decoded
                for card in cq_cards.CARDS:
                    if card.active:
                        assert (card.en if lang == "en" else card.fr) in decoded
            assert 'value="fr"' in text and "plotly_click" in text and "Plotly.react" in text
            metadata = parsed.blocks["snapshot-metadata"]
            test_map_and_wells(parsed, metadata, store)
            test_console(parsed, store)
            test_explanations(parsed, store)
            test_case_studies(parsed)
            test_benchmark(parsed)
            test_outputs(parsed)
            print(f'     file: {built["bytes"]:,} bytes ({built["bytes"] / 1024**2:.2f} MiB); '
                  f'build {built["seconds"]:.2f} s; outcrop polygons {metadata["outcrops"]["polygons"]}')
    print(f'test_dashboard_offline: all checks passed in {perf_counter() - started:.1f} s')


if __name__ == "__main__":
    main()
