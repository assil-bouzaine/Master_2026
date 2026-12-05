"""Check the read-only dashboard on real v5 data (v5 plan R6.1).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_dashboard

Use independent pandas selections for observations, direct CQ answers for
context and rendered console tables, and Streamlit's headless tester for
both sites/languages. No model fitting, server or network is needed.
Run all active console queries twice with default parameters in memory.
Report both passes, but enforce the <1 s limit only on the second pass:
the first call can include one-off costs. Run without other heavy work;
load averages beside timings help identify a busy measurement.
"""
from datetime import date
import json
import os
from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import pandas as pd
from pandas.testing import assert_frame_equal
import pyoxigraph as ox
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.config import DATASET, DATASET_DIR, ROOT
from src.dashboard import cq_cards, data, explain_tab
from src.explain import contributions, report, result_graph
from src.kg import cq


APP = ROOT / "src" / "dashboard" / "app.py"


def same_rows(actual, expected):
    """SPARQL GROUP_CONCAT has no ordering guarantee for its space-separated values."""
    def normalized(table):
        table = table.copy()
        for column in ("coveringUnits", "omittedPathways", "drivers", "uses", "alternatives", "citedInfluences"):
            if column in table:
                separator = "; " if column == "alternatives" else " "
                table[column] = table[column].map(
                    lambda value: separator.join(sorted(value.split(separator)))
                    if isinstance(value, str) else value)
        return table.reset_index(drop=True)

    assert_frame_equal(normalized(actual), normalized(expected), check_dtype=False)


def test_observations():
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    heads = pd.read_parquet(DATASET_DIR / "heads_weekly.parquet")
    table = data.wells_table()
    assert len(table) == 65 and table["code_bss"].is_unique
    assert set(table["code_bss"]) == set(wells["code_bss"])
    assert table["x"].between(2.0, 3.2).all() and table["y"].between(42.3, 43.0).all()
    assert set(table["ips_class"].dropna()) <= set(heads["ips_class"].dropna())
    assert set(table["map_class"].dropna()) <= set(heads["ips_class"].dropna()) | {data.NO_RECENT}
    assert set(heads["ips_class"].dropna()) == set(data.IPS_COLORS)
    assert table["core"].tolist() == sorted(table["core"], reverse=True)
    # Select each observed maximum directly, rather than relying on the UI's sort/merge.
    for row in table.itertuples(index=False):
        observed = heads[(heads["code_bss"] == row.code_bss) & heads["head"].notna()]
        if observed.empty:
            assert pd.isna(row.latest_week) and row.no_recent_data
            continue
        last = observed.loc[observed["week"].idxmax()]
        actual = pd.DataFrame([dict(week=row.latest_week, head=row.head, sgi=row.sgi, ips_class=row.ips_class)])
        expected = pd.DataFrame([last[["week", "head", "sgi", "ips_class"]].to_dict()])
        assert_frame_equal(actual, expected, check_dtype=False)
        stale = (heads["week"].max() - last["week"]) > pd.Timedelta(weeks=8)
        assert row.no_recent_data == stale
        if stale:
            assert row.map_class == data.NO_RECENT
    for code in (data.DEFAULT_WELL, "10906X0039/C2-1", "10795X0068/S107"):
        for years in (1, 5):
            actual = data.well_hydrograph(code, years)
            expected = heads[(heads["code_bss"] == code) & heads["head"].notna()
                             & (heads["week"] >= heads["week"].max() - pd.DateOffset(years=years))]
            expected = expected[["week", "head", "sgi", "ips_class"]].sort_values("week").reset_index(drop=True)
            assert_frame_equal(actual, expected)
    print(f"  1. observations: 65 wells, coordinates/last observations/IPS match pandas; "
          f"{table.no_recent_data.sum()} old wells; three hydrographs match at 1 and 5 years")


def test_observation_boundaries():
    wells = pd.DataFrame([
        {"code_bss": code, "libelle_pe": code, "core": False} for code in ("edge", "old", "absent")])
    # The newest row has no head; the last head's null SGI/IPS must not be
    # replaced by values from an earlier observation (groupby.last would do so).
    heads = pd.DataFrame([
        ("edge", "2024-12-29", 1.0, 0.1, "bas"),
        ("edge", "2025-01-05", 2.0, None, None),
        ("edge", "2025-03-02", None, None, None),
        ("old", "2024-12-29", 3.0, 0.2, "haut"),
    ], columns=["code_bss", "week", "head", "sgi", "ips_class"])
    heads["week"] = pd.to_datetime(heads["week"])
    with patch.object(data.pd, "read_parquet", side_effect=[wells, heads]):
        got = data.wells_table().set_index("code_bss")
    assert not got.loc["edge", "no_recent_data"]   # exactly eight weeks
    assert pd.isna(got.loc["edge", "sgi"]) and pd.isna(got.loc["edge", "ips_class"])
    assert got.loc["old", "no_recent_data"] and got.loc["absent", "no_recent_data"]
    assert got.loc["absent", "map_class"] == data.NO_RECENT
    print("  2. boundaries: eight weeks inclusive, missing heads/classes stay missing")


def test_context(store):
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    karst = wells.loc[wells["group"] == "Corbières karst", "code_bss"].iloc[0]
    # This lookup is copied from test_cq.test_data, not the dashboard's helper.
    pz = cq.iris(store, "SELECT ?c ?w WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?c }")
    for code in (data.DEFAULT_WELL, "10906X0039/C2-1", karst):
        actual = data.well_context(store, code)
        for name in ("cq01_assignments", "cq01_stack", "cq14_setting", "cq14_status"):
            params = {"W": pz[code]}
            if name.startswith("cq14"):
                params["window"] = ox.Literal("train")
            same_rows(actual[name], pd.DataFrame(cq.ask(store, name, **params)))
    print(f"  3. context: CQ1/CQ14 match direct answers for NYLS-1, C2-1, {karst}")


def test_registry(store):
    """Time all 40 active queries twice; only the second run decides latency."""
    catalogue = (ROOT / "docs" / "competency_questions.md").read_text()
    questions = {int(line.split("|")[1].strip()[2:]): line.split("|")[2].strip()
                 for line in catalogue.splitlines() if line.startswith("| CQ")}
    assert [card.number for card in cq_cards.CARDS] == list(range(1, 17))
    assert {q.name for card in cq_cards.CARDS for q in card.queries} == {f.stem for f in cq.CQ.glob("*.rq")}
    for card in cq_cards.CARDS:
        assert card.en == questions[card.number], card.number
        assert card.fr and card.fr_note == "translation by the worker, to review"
    choices = cq_cards.graph_choices(store)
    pz = cq.iris(store, "SELECT ?c ?w WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?c }")
    assignments = cq.ask(store, "cq01_assignments", W=pz[data.DEFAULT_WELL])
    unit = assignments[0]["unitCode"]
    context = {"W": pz[data.DEFAULT_WELL], "U": choices["U"][unit], "year": 2024,
               "policy": choices["policy"]["main"], "r": 5000.0, "extent": choices["extent"],
               "window": ox.Literal("train"), "pair": choices["pair"][sorted(choices["pair"])[0]],
               "yearStart": 2017, "yearEnd": 2025,
               "periodStart": cq_cards.date_term(date(2023, 7, 1)),
               "periodEnd": cq_cards.date_term(date(2023, 9, 30))}
    for kind in ("outcrop_zone", "reach_zone", "crop_zone"):
        context[kind] = choices[kind][data.DEFAULT_WELL]
    expected_names = {q.name for card in cq_cards.CARDS if card.active for q in card.queries}
    assert len(expected_names) == 40
    runs = []
    for run in (1, 2):
        timings = []
        print(f"     memory run {run}: starting CPU load (1/5/15 min)={os.getloadavg()}")
        for card in cq_cards.CARDS:
            for result in cq_cards.run_card(store, card, context):
                assert result["error"] is None, result
                assert result["milliseconds"] >= 0
                timings.append((result["milliseconds"], result["name"], len(result["rows"]), os.getloadavg()))
        assert {name for _, name, _, _ in timings} == expected_names
        assert len(timings) == len(expected_names)
        runs.append(timings)
        print(f"     memory run {run}: slowest five of {len(timings)} queries "
              f"(CPU load 1/5/15 min; {os.cpu_count()} logical CPUs)")
        for milliseconds, name, rows, load in sorted(timings, reverse=True)[:5]:
            print(f"       {name}: {milliseconds:.1f} ms, {rows} rows; CPU load={load}")
    slow = [(name, milliseconds) for milliseconds, name, _, _ in runs[1] if milliseconds >= 1000]
    assert not slow, f"Second-run memory queries must be < 1000 ms: {slow}"
    with patch.object(cq, "ask", side_effect=AssertionError("inactive card ran a query")):
        assert cq_cards.run_card(store, cq_cards.CARDS[9], {}) == []
        assert cq_cards.run_card(store, cq_cards.CARDS[15], {}) == []
    print("  4. all 16 registry titles/files match catalogue; 40 active memory queries pass twice; "
          "second run < 1 s; CQ10/CQ16 run nothing")


def assert_clean(app):
    assert not app.exception, [(e.message, e.stack_trace) for e in app.exception]
    assert not app.error, [e.value for e in app.error]


def test_store_selection():
    """Open each real store once and check reuse across sessions and languages."""
    st.cache_resource.clear()
    opened = []
    original = cq.kg_store

    def load(*args, **kwargs):
        began = perf_counter()
        store = original(*args, **kwargs)
        opened.append(store)
        print(f"     {'disk' if kwargs.get('persisted') else 'memory'} store load: "
              f"{perf_counter() - began:.3f} s; CPU load={os.getloadavg()}")
        return store

    with patch.object(cq, "kg_store", side_effect=load) as factory, \
         patch.object(st, "spinner", wraps=st.spinner) as spinner:
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        assert_clean(app)
        factory.assert_called_once_with("v5")
        message = spinner.call_args.args[0]
        assert "Loading the graph" in message and "Chargement du graphe" in message
        assert "12 s" in message and "once" in message and "une fois" in message
        app.selectbox(key="language").set_value("Français").run()
        assert_clean(app)
        assert_clean(AppTest.from_file(str(APP), default_timeout=60).run())
        assert factory.call_count == spinner.call_count == 1
        # Script arguments follow Streamlit's -- separator in a real launch.
        with patch.object(sys, "argv", [str(APP), "--store", "disk"]):
            disk_app = AppTest.from_file(str(APP), default_timeout=60).run()
            assert_clean(disk_app)
            factory.assert_called_with("v5", persisted=True)
            disk_app.selectbox(key="language").set_value("Français").run()
            assert_clean(disk_app)
            assert_clean(AppTest.from_file(str(APP), default_timeout=60).run())
        assert factory.call_count == spinner.call_count == 2
    print(f"     headless app process peak RSS: "
          f"{resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.1f} MiB (Linux)")
    print("     default memory and optional disk render; each loads once across sessions/languages")
    return opened


def test_app_sites_languages():
    app = AppTest.from_file(str(APP), default_timeout=40).run()
    assert_clean(app)
    for language, tabs in (("English", ["Map", "Explanations", "Queries", "What-if"]),
                           ("Français", ["Carte", "Explications", "Requêtes", "Scénarios"])):
        app.selectbox(key="language").set_value(language).run()
        for site in ("roussillon", "manouba"):
            app.selectbox(key="site").set_value(site).run()
            assert_clean(app)
            assert [tab.label for tab in app.tabs] == tabs
            if site == "manouba":
                expected = ("The Manouba graph is not built yet (it waits for the aquifer papers)."
                            if language == "English" else
                            "Le graphe de Manouba n’est pas encore construit (il attend les articles sur l’aquifère).")
                assert [info.value for info in app.info] == [expected]
                assert not app.dataframe and not app.button and not app.get("deck_gl_json_chart")
            else:
                assert len(app.tabs[0].dataframe) == 4
                # Strict parsing also checks that missing SGI values do not put
                # NaN into the map JSON that the browser must parse.
                def refuse_constant(value):
                    raise AssertionError(f"invalid map JSON: {value}")
                deck = json.loads(app.get("deck_gl_json_chart")[0].proto.json, parse_constant=refuse_constant)
                points = deck["layers"][0]["data"]
                assert len(points) == 65 and len({p["code_bss"] for p in points}) == 65
                table = data.wells_table().set_index("code_bss")
                for point in points:
                    expected = data.IPS_COLORS.get(table.loc[point["code_bss"], "map_class"], data.GREY)
                    assert point["color"] == expected
                options = app.selectbox(key="map_well").options
                assert len(options) == 65 and all("(" in option for option in options)
                assert app.selectbox(key="query_well").value == data.DEFAULT_WELL
                assert app.selectbox(key=f"query_unit_{data.DEFAULT_WELL}").value == "671AA00"
                assert app.number_input(key="query_year").value == 2024
                assert app.number_input(key="query_radius").value == 5000.0
                assert app.selectbox(key="query_policy").value == "main"
    print("  5. AppTest: both sites/languages, 4 translated tabs, 65 coloured points, defaults; Manouba only a notice")


def test_console(store):
    app = AppTest.from_file(str(APP), default_timeout=40).run()
    pz = cq.iris(store, "SELECT ?c ?w WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?c }")
    # These are the real-data checks' parameters, constructed independently.
    from rdflib import URIRef
    well = pz["10964X0119/NYLS-1"]
    params = {"W": well, "r": 5000.0, "policy": URIRef("https://w3id.org/lulcw/data/policy/main"),
              "window": ox.Literal("train")}
    expected_tables, expected_names = [], []
    expected_badges = []
    longest = (0, "")
    for number in (1, 2, 8, 14):
        card = cq_cards.CARDS[number - 1]
        app.button(key=f"run_cq{number}").click().run()
        assert_clean(app)
        for spec in card.queries:
            direct_params = {variable: params[variable] for variable, _ in spec.bindings}
            start = perf_counter()
            rows = cq.ask(store, spec.name, **direct_params)
            elapsed = (perf_counter() - start) * 1000
            longest = max(longest, (elapsed, spec.name))
            expected_tables.append(data.display_table(rows))
            expected_names.append(spec.name)
            for status in dict.fromkeys(row["status"] for row in rows if row.get("status")):
                colour = {"supported": "green", "partial": "orange", "unknown": "gray",
                          "conflicting": "red", "not_applicable": "blue"}[status]
                label = {"supported": "Supported", "partial": "Partial", "unknown": "Unknown",
                         "conflicting": "Conflicting", "not_applicable": "Not applicable"}[status]
                expected_badges.append(f":{colour}-badge[Status: {label}]")
        # Tables are rendered in registry order, including earlier requested cards.
        actual_tables = app.tabs[2].dataframe
        assert len(actual_tables) == len(expected_tables)
        for actual, expected in zip(actual_tables, expected_tables):
            same_rows(actual.value, expected)
        times = [c.value for c in app.tabs[2].caption if " ms" in c.value]
        assert len(times) == len(expected_names) and all("Query time:" in value for value in times)
        badges = [m.value for m in app.tabs[2].markdown if "-badge[Status:" in m.value]
        assert badges == expected_badges
    assert "run_cq10" not in [button.key for button in app.button]
    assert "run_cq16" not in [button.key for button in app.button]
    assert sum("fixtures only" in info.value for info in app.info) == 2
    # Changing an input hides answers to the previous input; reruns don't requery.
    with patch.object(cq, "ask", side_effect=AssertionError("unexpected query during rerun")):
        app.number_input(key="query_radius").set_value(4000.0).run()
    assert_clean(app)
    assert len(app.tabs[2].dataframe) == len(cq_cards.CARDS[0].queries) + 2 + 2
    # A single failing query stays in the card; later queries and other tabs work.
    original = cq.ask
    def fail_candidates(store, name, **kwargs):
        if name == "cq02_candidates":
            raise RuntimeError("intentional query failure")
        return original(store, name, **kwargs)
    with patch.object(cq, "ask", side_effect=fail_candidates):
        app.button(key="run_cq2").click().run()
    assert not app.exception
    assert len(app.error) == 1 and "intentional query failure" in app.error[0].value
    assert len(app.tabs[0].dataframe) == 4
    assert any("Status:" in m.value for m in app.tabs[2].markdown)
    print("  6. console AppTest: CQ1/2/8/14 displayed tables = direct cq.ask; coloured statuses and ms; "
          "inactive cards, stale answers and query failure checked")
    print(f"     slowest console oracle: {longest[1]} {longest[0]:.1f} ms")


def test_explanation_runs():
    smoke = ROOT / "results/v5/_smoke/hgnn_D"
    runs = data.explanation_runs()
    selected = next(run for run in runs if run["path"] == str(smoke))
    assert selected["smoke"] and selected["arm"] == "D" and selected["n_seeds"] == 1
    assert "smoke run: structure only, numbers meaningless" in explain_tab.run_label(selected, "en")
    # Check the exact pipeline predicate, checkpoint names, nested folders and
    # malformed/unrelated configs without writing or fitting any real run.
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with patch.object(data, "RUN_ROOT", root):
            app = AppTest.from_file(str(APP), default_timeout=60).run()
        assert_clean(app)
        tab = app.tabs[1]
        assert [i.value for i in tab.info] == [explain_tab.TEXT["en"]["none"]]
        assert not tab.selectbox and not tab.button and not tab.dataframe
        configs = {
            "v2": {"model": "hybrid_gnn_v2", "arm": "C", "dataset": "v5"},
            "_smoke/legacy": {"stage": "B", "lam_shape": 0.1, "arm": "D"},
            "unrelated": {"model": "lstm"},
            "wrong_dataset": {"model": "hybrid_gnn_v2", "dataset": "v4"},
            "no_checkpoint": {"model": "hybrid_gnn_v2"},
            "array": [],
        }
        for name, config in configs.items():
            folder = root / name
            folder.mkdir(parents=True)
            (folder / "config.json").write_text(json.dumps(config), encoding="utf-8")
            if name != "no_checkpoint":
                (folder / "seed_0.pt").touch()
                (folder / "seed_notes.pt").touch()
        (root / "v2/seed_2.pt").touch()
        (root / "broken").mkdir()
        (root / "broken/config.json").write_text("{bad", encoding="utf-8")
        found = {r["name"]: r for r in data.explanation_runs(root)}
        assert set(found) == {"v2", "_smoke/legacy"}
        assert found["v2"]["n_seeds"] == 2 and found["_smoke/legacy"]["smoke"]
    print("  7. explanation runs: real smoke labelled; exact config/checkpoint filtering; empty tab = one info line")


def test_explanation_window_guard():
    assert not explain_tab.TEST_WINDOWS_OPEN
    explain_tab.validate_window(("2022-04-01", "2022-04-30"))
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    assert app.selectbox(key="explain_well").value == data.DEFAULT_WELL
    assert len(app.selectbox(key="explain_well").options) == 65
    assert app.date_input(key="explain_start").value == date(2020, 6, 1)
    assert app.date_input(key="explain_end").value == date(2020, 9, 30)
    # Patching the actual pipeline entry points makes accidental eager work fail.
    with patch.object(report, "build_report_data", side_effect=AssertionError("report must not run")) as rp, \
         patch.object(result_graph, "build_result_graph", side_effect=AssertionError("RDF must not run")) as rg, \
         patch.object(contributions, "simulated_heads", side_effect=AssertionError("heads must not run")) as heads:
        for language, lang in (("English", "en"), ("Français", "fr")):
            app.selectbox(key="language").set_value(language).run()
            app.date_input(key="explain_end").set_value(date(2022, 5, 1)).run()
            assert not app.exception
            assert [e.value for e in app.tabs[1].error] == [explain_tab.TEXT[lang]["guard"]]
            assert app.button(key="build_explanation").disabled
            assert not app.tabs[1].dataframe
            assert len(app.tabs[0].dataframe) == 4
        assert rp.call_count == rg.call_count == heads.call_count == 0
    print("  8. window guard: 2022-04-30 allowed; May 1 refused in EN/FR with zero pipeline calls; other tabs work")


def test_explanations(store, disk_store):
    run = ROOT / "results/v5/_smoke/hgnn_D"
    target = ("2020-06-01", "2020-09-30")
    explain_tab.cached_report.clear()
    explain_tab.cached_hydrograph.clear()
    explain_tab.cached_provenance.clear()
    app = AppTest.from_file(str(APP), default_timeout=120).run()
    assert str(run) in [r["path"] for r in data.explanation_runs()]
    app.selectbox(key="explain_run").set_value(str(run)).run()
    assert [w.value for w in app.tabs[1].warning] == [explain_tab.TEXT["en"]["smoke"]]
    began = perf_counter()
    with patch.object(result_graph, "_build_query_store", wraps=result_graph._build_query_store) as build_context, \
         patch.object(result_graph, "query_cq10", wraps=result_graph.query_cq10) as query:
        app.button(key="build_explanation").click().run()
        query.assert_called_once()
        # The tab leaves context selection at the public default, which must
        # reach the builder as bounded (never the slow full-store reference).
        assert "context" not in query.call_args.kwargs
        assert query.call_args.kwargs["base_store"] is store
        build_context.assert_called_once()
        assert build_context.call_args.kwargs["context"] == "bounded"
    seconds = perf_counter() - began
    assert_clean(app)
    provenance, timings = app.session_state["explain_answer"][1]["provenance"]
    assert timings == provenance["timings_ms"]
    assert timings["context_copy"] > 0 and timings["queries"] > 0
    direct = report.build_report_data(run, data.DEFAULT_WELL, target, dataset="v5", store=store)
    graph, refs, _ = result_graph.build_result_graph(run, data.DEFAULT_WELL, target, dataset="v5", store=store)
    cq10 = result_graph.query_cq10(graph, refs, base_store=store)
    result_graph.verify_cq10_matches_pipeline(cq10, direct, refs)
    # Changing language and pressing again must reuse all three cached results.
    with patch.object(report, "build_report_data", side_effect=AssertionError("uncached report")), \
         patch.object(result_graph, "build_result_graph", side_effect=AssertionError("uncached RDF")), \
         patch.object(result_graph, "query_cq10", side_effect=AssertionError("uncached CQ10")), \
         patch.object(contributions, "simulated_heads", side_effect=AssertionError("uncached hydrograph")):
        for language, lang in (("English", "en"), ("Français", "fr")):
            app.selectbox(key="language").set_value(language).run()
            app.button(key="build_explanation").click().run()
            assert_clean(app)
            text = explain_tab.TEXT[lang]
            tables = [d.value for d in app.tabs[1].dataframe]
            actual = next(t for t in tables if "report_group" in t.columns)
            # Numerical expectations come directly from the pipeline, not from
            # the UI's contribution_table helper.
            expected = pd.DataFrame(direct["contributions"])
            for output, source in ((text["mean"], "mean_m"), (text["sd"], "sd_m"),
                                   (text["agreement"], "sign_agreement")):
                assert actual[output].tolist() == expected[source].tolist() or \
                    (source == "sd_m" and actual[output].isna().all() and expected[source].isna().all())
            assert actual["report_group"].tolist() == expected["report_group"].tolist()
            assert actual[text["group"]].tolist() == [report._GROUP_SHORT[g][lang] for g in expected["report_group"]]
            markdown = [m.value for m in app.tabs[1].markdown]
            for statement in direct["statements"]:
                if statement[f"text_{lang}"] is not None:
                    assert statement[f"text_{lang}"] in markdown
                for reason in statement["reasons"]:
                    assert any(report._format_reason(reason, lang) in m for m in markdown)
            same_rows(next(t for t in tables if "contributionM" in t.columns),
                      data.display_table(cq10["explanation_rows"]))
            same_rows(next(t for t in tables if "nContributions" in t.columns),
                      data.display_table([cq10["status"]]))
            same_rows(next(t for t in tables if "cell_weight" in t.columns),
                      data.display_table(direct["records"]["recharge"]["cells"]))
            assert report.render_report(direct, lang=lang).strip() in markdown
            expected_caption = text["query_time"].format(**timings)
            assert expected_caption in [c.value for c in app.tabs[1].caption]
            assert len(app.tabs[1].get("plotly_chart")) == 2
            assert len([e for e in app.tabs[1].expander if not e.proto.expanded]) == 2
        app.date_input(key="explain_start").set_value(date(2020, 6, 2)).run()
        assert_clean(app)
        assert not app.tabs[1].dataframe
    # Compare the plotted window data with independent, real source selections.
    observed, simulated = explain_tab.cached_hydrograph(str(run), data.DEFAULT_WELL, target)
    source = pd.read_parquet(DATASET_DIR / "heads_weekly.parquet")
    source = source[(source["code_bss"] == data.DEFAULT_WELL) & source["week"].between("2019-06-01", target[1])]
    assert_frame_equal(observed, source[["week", "head"]].sort_values("week").reset_index(drop=True))
    expected_sim = contributions.simulated_heads(run, wells=[data.DEFAULT_WELL], dataset="v5")
    expected_sim = expected_sim[expected_sim["week"].between("2019-06-01", target[1])]
    assert_frame_equal(simulated, expected_sim[["week", "pred"]].sort_values("week").reset_index(drop=True))
    figure = explain_tab.contributions_figure(direct, "en")
    assert not figure.data[0].error_y.array
    multiple = dict(direct, n_seeds=2, contributions=[dict(c, sd_m=0.1) for c in direct["contributions"]])
    assert list(explain_tab.contributions_figure(multiple, "fr").data[0].error_y.array) == [0.1] * 5
    # Failures remain local and cannot leave an old answer on screen.
    app.date_input(key="explain_start").set_value(date(2020, 6, 1)).run()
    with patch.object(explain_tab, "cached_provenance", side_effect=RuntimeError("intentional CQ10 failure")):
        app.button(key="build_explanation").click().run()
    assert not app.exception and "intentional CQ10 failure" in app.error[0].value
    assert any("report_group" in t.value.columns for t in app.tabs[1].dataframe)
    with patch.object(explain_tab, "cached_report", side_effect=RuntimeError("intentional report failure")):
        app.button(key="build_explanation").click().run()
    assert not app.exception and "intentional report failure" in app.error[0].value
    assert not app.tabs[1].dataframe and len(app.tabs[0].dataframe) == 4
    print(f"  9. smoke button: {seconds:.2f} s; 5 contributions, statements/reasons/records, CQ10 rows/status "
          "and full report match direct pipeline in EN/FR; hydrograph, caching, stale inputs, spread and errors pass")
    print(f"     CQ10 bounded: {provenance['query_store_triples']} triples; "
          f"context copy={timings['context_copy']:.1f} ms, queries={timings['queries']:.1f} ms, "
          f"total={sum(timings.values()):.1f} ms; displayed timings match in EN/FR")
    # Reuse the report/hydrograph, but assemble CQ10 again from the disk store.
    # This checks the actual tab-to-pipeline handoff for the low-memory option.
    explain_tab.cached_provenance.clear()
    with patch.object(sys, "argv", [str(APP), "--store", "disk"]):
        disk_app = AppTest.from_file(str(APP), default_timeout=60).run()
        disk_app.selectbox(key="explain_run").set_value(str(run)).run()
        with patch.object(result_graph, "query_cq10", wraps=result_graph.query_cq10) as query:
            disk_app.button(key="build_explanation").click().run()
        assert_clean(disk_app)
        query.assert_called_once()
        assert query.call_args.kwargs["base_store"] is disk_store
        disk_answer, disk_timings = disk_app.session_state["explain_answer"][1]["provenance"]
        same_rows(data.display_table(disk_answer["explanation_rows"]), data.display_table(cq10["explanation_rows"]))
        same_rows(data.display_table([disk_answer["status"]]), data.display_table([cq10["status"]]))
        print(f"     disk option CQ10: context copy={disk_timings['context_copy']:.1f} ms, "
              f"queries={disk_timings['queries']:.1f} ms; answers equal memory")


def main():
    start = perf_counter()
    assert DATASET == "v5", "set PFE_DATASET=v5"
    # Any accidental Python network call fails the checks immediately.
    with patch("socket.create_connection", side_effect=AssertionError("network forbidden")), \
         patch("socket.socket.connect", side_effect=AssertionError("network forbidden")):
        test_observations()
        test_observation_boundaries()
        store, disk_store = test_store_selection()
        test_context(store)
        test_registry(store)
        test_app_sites_languages()
        test_console(store)
        test_explanation_runs()
        test_explanation_window_guard()
        test_explanations(store, disk_store)
    print(f"test_dashboard: all checks passed in {perf_counter() - start:.1f} s (target about 240 s)")


if __name__ == "__main__":
    main()
