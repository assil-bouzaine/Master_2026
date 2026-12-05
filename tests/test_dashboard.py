"""Check the read-only dashboard on real v5 data (v5 plan R6.1).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_dashboard

Use independent pandas selections for observations, direct CQ answers for
context and rendered console tables, and Streamlit's headless tester for
both sites/languages. No model fitting, server or network is needed.
"""
from datetime import date
import json
from time import perf_counter
from unittest.mock import patch

import pandas as pd
from pandas.testing import assert_frame_equal
import pyoxigraph as ox
from streamlit.testing.v1 import AppTest

from src.config import DATASET, DATASET_DIR, ROOT
from src.dashboard import cq_cards, data
from src.kg import cq


APP = ROOT / "src" / "dashboard" / "app.py"


def same_rows(actual, expected):
    """SPARQL GROUP_CONCAT has no ordering guarantee for its space-separated values."""
    def normalized(table):
        table = table.copy()
        for column in ("coveringUnits", "omittedPathways", "drivers", "uses", "alternatives"):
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
               "window": ox.Literal("train"), "pair": next(iter(choices["pair"].values())),
               "yearStart": 2017, "yearEnd": 2025,
               "periodStart": cq_cards.date_term(date(2023, 7, 1)),
               "periodEnd": cq_cards.date_term(date(2023, 9, 30))}
    for kind in ("outcrop_zone", "reach_zone", "crop_zone"):
        context[kind] = choices[kind][data.DEFAULT_WELL]
    timings = []
    for card in cq_cards.CARDS:
        for result in cq_cards.run_card(store, card, context):
            assert result["error"] is None, result
            assert result["milliseconds"] >= 0
            timings.append((result["milliseconds"], result["name"], len(result["rows"])))
    with patch.object(cq, "ask", side_effect=AssertionError("inactive card ran a query")):
        assert cq_cards.run_card(store, cq_cards.CARDS[9], {}) == []
        assert cq_cards.run_card(store, cq_cards.CARDS[15], {}) == []
    print(f"  4. all 16 registry titles/files match catalogue; {len(timings)} active queries pass on disk; "
          "CQ10/CQ16 run nothing")
    for milliseconds, name, rows in sorted(timings, reverse=True)[:5]:
        print(f"     {name}: {milliseconds:.1f} ms, {rows} rows")


def assert_clean(app):
    assert not app.exception, [(e.message, e.stack_trace) for e in app.exception]
    assert not app.error, [e.value for e in app.error]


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


def main():
    start = perf_counter()
    assert DATASET == "v5", "set PFE_DATASET=v5"
    # Any accidental Python network call fails the checks immediately.
    with patch("socket.create_connection", side_effect=AssertionError("network forbidden")), \
         patch("socket.socket.connect", side_effect=AssertionError("network forbidden")):
        test_observations()
        test_observation_boundaries()
        store = cq.kg_store("v5", persisted=True)
        test_context(store)
        test_registry(store)
        test_app_sites_languages()
        test_console(store)
    print(f"test_dashboard: all checks passed in {perf_counter() - start:.1f} s (target about 180 s)")


if __name__ == "__main__":
    main()
