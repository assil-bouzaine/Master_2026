# Groundwater knowledge dashboard

From the repository root, start the app with the installed environment:

```sh
PFE_DATASET=v5 .venv/bin/streamlit run src/dashboard/app.py
```

Select English or Français and the site in the sidebar. Roussillon uses the
validated v5 graph through one cached, read-only persisted Oxigraph store.
Manouba shows only a notice: its graph awaits the aquifer papers. The app
does not fetch data or change graph facts. Base-map tiles need internet in
the browser; the Python app and tests make no network calls.

The Map tab shows all 65 wells. Colours follow the seven **stored** IPS
classes from very low to very high. Grey means no recent observation or a
missing class. An observation is old when it precedes the full weekly
table's newest week by more than eight weeks, rather than being compared
with today's date. Tooltips retain the last observed date, head, SGI and
IPS class even for old observations. No drought class is recalculated.
The picker lists core wells first. Below it are the last five years of
observed heads, measured relative to the table's newest week, and the
chosen well's CQ1 assignments/stack and CQ14 setting/status (train window).
Mapped cover, confinement and pressure remain separate in those answers.

The Explanations tab and What-if tab are placeholders: both need the R4/R5
model runs. No predictions, contributions or scenario effects are invented.

The Queries tab has one expandable card for each CQ1–CQ16. English titles
copy the catalogue in `docs/competency_questions.md` §3. The French question
translations are by the worker and need review (the registry records this
explicitly). Interface labels and help are translated. Source column names,
evidence text, policy identifiers and stored IPS values retain their original
wording. CQ10 and CQ16 are inactive: only fixture data are available for
this dashboard task, and their R4/R5 results are pending.

Press a card's button to run its existing `tests/cq/*.rq` files. Each result
has a table, its measured query time in milliseconds, and a coloured status
badge where a status query exists. IRIs are shortened with `cq.local` for
display. The collapsed SPARQL section shows the original query templates;
the listed parameters identify their bindings. A failed query shows an error
inside its card and does not stop other queries. Results persist across
reruns only while their parameters match, so changed selections never show
an old answer as if it answered the new question.

CQ12 is an existing-query limitation: there is **no `cq12_status.rq`** in
the repository. Its card says so and infers no status. Its tables retain
the whole declared denominator and unresolved amounts, rather than filtering
away allocations to other units. The selected unit has no binding in these
two queries. Similarly, CQ3 returns the recorded spatial witnesses for U;
its query has no S parameter. CQ5 associations and gauges cover the whole
well's reach zone; its statements/status use the selected U.

Parameter bindings follow the real-data tests, not guessed IRI patterns:

| Card | Parameters and source |
|---|---|
| CQ1 | W: `cq.iris` Piezometer/bssCode lookup, `test_data`; assignments, bodies, series, stack, status |
| CQ2 | W, float r (default 5000), policy; unresolved/status omit policy, `test_data_pumps` |
| CQ3 | U: bdlisaCode lookup, `test_data`; relations and status |
| CQ4 | U and S: chosen well's OutcropSearchZone lookup, `test_data_forcing`; outcrop, coverage, cells, status |
| CQ5 | S: ReachSearchZone lookup; statements/status also U, `test_data_rivers`; optional time filter left unbound as in its data checks |
| CQ6 | U and S: same ReachSearchZone, `test_data_rivers`; optional time filter left unbound |
| CQ7 | W and integer year, `test_data_landuse` |
| CQ8 | W and policy; status only W, `test_data_pumps` / `test_data_recharge` / `test_data_rivers` |
| CQ9 | W, periodStart/periodEnd as xsd:date literals, `test_data_cq09` and its DATE helper; default 2023-07-01 to 2023-09-30 |
| CQ10 | Inactive; run, W, periodStart, periodEnd declared by the query headers |
| CQ11 | W, float r, policy; status only W and r, `test_data` |
| CQ12 | Integer year, extent plain-box-margin from the graph's geo:Feature lookup; accounting also policy, `test_data_pumps` |
| CQ13 | Pair IRI discovered from existing WellPair facts; window as an Oxigraph literal (train/f25/f50), `test_data_cq13` and query headers |
| CQ14 | W and literal window (train/f25/f50), CQ14 query headers and `tests/test_cq14.py` window checks |
| CQ15 | CropDemandZone lookup; classifications/status use year, zone_share uses yearStart/yearEnd (2017–2025 by default), supply_context only zone, `test_data_cq15` |
| CQ16 | Inactive; scenario parameter from the query headers |

The well defaults to NYLS-1 (`10964X0119/NYLS-1`). The unit defaults to its
CQ1 monitored unit; it stays unselected for a well without an assignment.
Year choices are 2015–2025 (default 2024); an absent edition returns the
graph's honest unknown answer. Policy IRIs are discovered from the graph's
ExportPolicy instances and correspond to the data tests' `d("policy/...")`
values: main, confident-only and all-links. Changing r filters the existing
queries; it does not regenerate fixed search zones or derived graph links.
CQ13's pair picker is independent of the well picker and names both wells.

Run the checks without a browser or server:

```sh
PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_dashboard
PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_store
```

These checks read real v5 data and use Streamlit's headless AppTest. They
do not fit a model or run the slow full CQ test suite.
