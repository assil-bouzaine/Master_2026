# Groundwater knowledge dashboard

From the repository root, start the app with the installed environment:

```sh
PFE_DATASET=v5 .venv/bin/streamlit run src/dashboard/app.py
```

Select English or Français and the site in the sidebar. Roussillon uses the
validated v5 graph through an **in-memory Oxigraph store by default**.
`st.cache_resource` shares it across reruns and sessions in the app process.
The initial load takes about 12 s; a spinner says this in English and French.
Later queries reuse the loaded graph. The app never writes to either store.

For a machine with little memory, choose the read-only disk store at launch:

```sh
PFE_DATASET=v5 .venv/bin/streamlit run src/dashboard/app.py -- --store disk
```

`--store memory` explicitly selects the default. Disk opens quickly and uses
less memory, but measured console calls took 1.5–2.3 s in T112/T116, above
Gate R6's one-second target. Memory pays the parsing and RAM cost once for
faster queries. The existing `docs/cq_timing_v5.md` audit of 6,106 calls on
2026-11-28 found every called query below 1 s in memory (CQ2 candidates max
0.595 s; CQ12 accounting max 0.927 s). These are single-user laptop timings.

The T117 dashboard check on 2026-12-05 ran all 40 active query files twice
with the UI defaults. Both passes stayed below 1 s; only the second decides
the test result. The slowest five on each pass were:

| First-pass query | ms | Second-pass query | ms |
|---|---:|---|---:|
| `cq12_accounting` | 349.9 | `cq12_accounting` | 369.6 |
| `cq02_candidates` | 311.6 | `cq08_status` | 258.6 |
| `cq15_status` | 246.2 | `cq02_candidates` | 250.3 |
| `cq15_classifications` | 225.0 | `cq15_classifications` | 242.5 |
| `cq08_status` | 222.5 | `cq15_status` | 240.2 |

That run loaded memory in 5.726 s and opened disk in 0.700 s. The approximate
12 s spinner retains the earlier laptop estimate. With four logical CPUs,
the 1/5/15-minute load averages were 2.196/2.546/3.142 on the first pass and
2.501/2.604/3.157 beside the second pass's slowest calls. No other heavy task
was launched during this check. Headless-app process peak RSS after checking
both stores was 1020.9 MiB; it includes the harness and pipeline libraries,
so it does not measure the graph alone or the disk option's memory saving.
Bounded CQ10 took 34.3 ms with memory and 61.6 ms with disk in this run;
the complete explanation build still took 21.21 s. Query latency excludes
store loading and explanation construction.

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

The Explanations tab discovers Hybrid-GNN v2 configurations with actual
`seed_<k>.pt` checkpoints anywhere under `results/v5/`, including `_smoke/`.
The picker shows the run path, arm, checkpoint seed count and smoke status, and
preselects `p5_M2_D_r1` (the pre-registered main model, plan v3 §9 item 7) when
present while keeping the listed runs unchanged.
An empty run root produces just one info line. The requested `_smoke/hgnn_D` run is
labelled **smoke run: structure only, numbers meaningless**. It has eight
epochs and one seed; it only checks the pipeline's structure.

The well picker is the same core-first list of 65 wells used by the Map tab,
with NYLS-1 selected by default. Dates default to 2020-06-01 → 2020-09-30.
The Explanations and What-if tabs share `src/dashboard/explain_tab.py:TEST_WINDOWS_OPEN`.
It was opened (`True`) on 2026-12-14 after v5's R4 runs were scored and Gate R4
passed (`docs/gate_r4_checklist.md`), allowing post-`2022-04-30` exploration
(such as NYLS-1 in summer 2024 on `p5_M2_D_r1`) and the pre-registered 2023/2024
scenarios. To close the test period again for a future dataset whose runs are
not yet scored, set `TEST_WINDOWS_OPEN = False` in `src/dashboard/explain_tab.py`;
while closed, every window ending after `2022-04-30` is refused before any
computation and an info notice explains why.

Press **Build explanation** to use `build_report_data` with its default
average-year forcing reference. The tab shows observed and saved simulated
heads over the target and the preceding year, and highlights the target.
Observations use the pipeline's placeholder mask. A bar chart and a table
show exact window-mean driver contributions in metres, seed SD, sign
agreement, status and reasons. Labels follow the report language; error
bars appear only when there is more than one seed. A single seed has no
spread estimate. These are model attributions, not measured physical effects.

Statements and withholding reasons use the pipeline's own EN/FR wording.
Record tables appear only for accepted or qualified driver groups: top
facilities plus their counts, declared volumes and routed share; nearby
unattributed facility totals; recharge cells/weights/units/channels; gauges
and their paths; canal intake groups. Every supplied record field is retained.
Record and provenance column names retain the pipeline's source wording;
IRIs are shortened with `cq.local`. The requested smoke window supplies
recharge records only because the other four driver statements are withheld.

Collapsed sections show the full `render_report` Markdown (including head
and SGI summaries, data quality and reference details) and CQ10 provenance.
The latter calls `build_result_graph` for the same run/well/window and then
`query_cq10`, displaying both explanation rows and the status row. Its
milliseconds separately show the bounded context copy and the two queries.
They include the pipeline's temporary in-memory query-store assembly using
whichever base store the app loaded. This is not a claim of <50 ms latency.

The report dictionary, hydrograph data and CQ10 result use `st.cache_data`
per run/well/window. Language changes reuse the numbers and render translated
text. Results disappear when selections change; building again reuses cached
data. Restart the app or clear Streamlit's cache after replacing a run's
files. The build timing measures the last button press, including cache
lookups when results already exist. Failures show their messages inside the
tab. A provenance or hydrograph failure still allows the report to appear.

The What-if tab (`src/dashboard/whatif_tab.py`) drives the two reviewed scenario
engines (`src/explain/whatif.py` for pumping and canal interventions;
`src/explain/cropscenario.py` for CQ16 crop-change scenarios) over the same
Hybrid-GNN v2 runs discovered by `data.explanation_runs()` (preselecting
`p5_M2_D_r1` when present). An empty run root
produces just one info line, and `_smoke/hgnn_D` carries the same
**smoke run: structure only, numbers meaningless** label and warning banner.
Both target windows and scenario periods ending after `2022-04-30` are guarded
by `explain_tab.TEST_WINDOWS_OPEN` (opened on 2026-12-14 after Gate R4; set to
`False` to re-close for an unscored dataset), and `allow_test_period` is
always forwarded from that single switch.

Users choose between **Stored scenario** and **Build your own**:

- **Stored scenarios** come from `whatif.list_scenarios()` and
  `cropscenario.list_crop_scenarios()`, showing each scenario's kind, period and
  assumptions in the chosen language before running. Pre-registered 2023/2024
  scenarios (`pliocene_dw_cut15_2024`, `tet_canal_2022_level_2023`,
  `millas_orchard_to_vine_20ha_2023`) are enabled while `TEST_WINDOWS_OPEN` is
  `True`, and are listed with a disabled notice and blocked from running when
  the switch is set to `False`.
- **Build your own** builds a scenario dict with a deterministic hash ID,
  fixed-template EN/FR titles and assumptions, and validates every dict through
  `whatif.load_scenario` or `cropscenario.load_crop_scenario` (surfacing the
  engine's own validation error message on invalid inputs; never writing to
  `configs/scenarios/`, `results/` or `data/`):
  - *Pumping:* multiselects populated from the v5 facility tables (groundwater
    uses, rank-1 attributed unit groups, and the engine's valid confidence
    levels `confident`/`probable`/`possible`), optional core-first centre well
    with a radius slider (km), multiplicative factor slider (`0.0–1.5`, step
    `0.05`, default `0.85`), and scenario period.
  - *Canal:* export canal basins (`canal:Agly`, `canal:Reart`, `canal:Tech`,
    `canal:Tet`), multiplicative factor slider (`0.0–2.0`, default `1.20`), and
    period.
  - *Crop change (CQ16):* core-first zone well, baseline and alternative crop
    classes loaded from `configs/lu_crop_classes.csv`, substituted area (ha),
    single or comma-separated groundwater share(s), return-flow fraction,
    CQ16 ranking metric (`HeadChangeAtWell`, `HeadChangePerHectare`,
    `TotalHeadChange`), and period. Both user-supplied assumptions carry
    `evidence_kind: "ExpertHypothesis"` and never an external source.

Press **Run what-if scenario** to replay the selected checkpoint (measured on
the 1-seed smoke run at ≈ 16–18 s on a first run, and ≈ 8–10 s once the
unchanged baseline preparation is cached per run; results are cached with
`st.cache_data` per run, sorted scenario JSON, target window and ranking
direction). Results display, in order:

1. The engine's caveat and every assumption in the chosen language above all
   numbers.
2. A 65-well PyDeck spatial impact map: connected wells use a symmetric
   diverging scale centred at `0 m` (red negative to blue positive) with a
   numeric legend; unconnected wells (and the 1 outside-plain well absent from
   the 64-well model, `BSS003IGLM/X`) appear in grey. Tooltips show the well,
   status, rank, median head change, seed min–max spread (or `"one seed: no
   spread"`), and routed input changes.
3. The ranked table of connected wells (rank, well, median/mean/min/max head
   change, seed spread, moved pathways, routed input deltas, and additive
   per-channel mean changes), followed by the unconnected wells under the
   engine's exact status (`"not connected to the changed drivers in this
   graph"` / `"non relié aux forçages modifiés dans ce graphe"`, never `"no
   effect"`), and the one-line channel sum check (`channel_check`).
4. A Plotly weekly head-change chart for a picked connected well over the
   target window (median line with seed min–max band when `n_seeds > 1`).
5. For crop scenarios: the zone eligibility verdict and reason, weekly and
   total LU-3 irrigation demand change, one separate block per groundwater
   share (no shared ranking across shares) showing potential vs routed
   requested vs applied abstraction change (with clipped volume) separately from
   return-flow change marked `"not simulated"`, and a collapsed CQ16 section
   running `build_cq16_graph` + `validate_cq16_graph` + `query_cq16` with
   timings in ms (noting the T121 rename: `potentialAbstractionChangeM3` is the
   potential abstraction change before clipping).
6. The engine's full `format_report` output in a collapsed section.

The Queries tab has one expandable card for each CQ1–CQ21. English titles
copy the catalogue in `docs/competency_questions.md` §3. The French question
translations are by the worker and need review (the registry records this
explicitly). Interface labels and help are translated. Source column names,
evidence text, policy identifiers and stored IPS values retain their original
wording. The CQ10 card remains inactive; the Explanations tab provides CQ10
for the selected saved run (guarded by `TEST_WINDOWS_OPEN`). Since ontology
0.15.0 (2026-12-29) the CQ16 card answers the subject's own question, "les
zones où une transition vers des cultures moins exigeantes en eau aurait
l'impact le plus fort sur la recharge de la nappe X": pick the aquifer, read
the communes in order with their range. The two older CQ16 queries (one
scenario at one well) wait for scenario facts; the What-if tab runs them.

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
| CQ16 | Aquifer X (Pliocene or Quaternary): the groundwater bodies that have crop results; `cq16_scenario` and `cq16_status` are listed, not run |
| CQ17 | Role for water (intensive abstraction by default); drainage answers "unknown" with its reason |
| CQ18 | Commune: the chosen well's commune by default |
| CQ19 | Greenhouse: soilless or soil-grown; its land-use and greenhouse tables take no parameter |
| CQ20, CQ21 | none |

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
compare smoke-window explanation numbers and CQ10 answers with direct
pipeline calls in both languages, compare stored pumping (`pliocene_dw_cut15`),
custom canal (`tet_canal_plus20` settings) and stored crop-change
(`millas_orchard_to_vine_20ha` + CQ16) tab 4 results with direct engine calls,
verify default `p5_M2_D_r1` preselection, check both the open test-window state
(2023/2024 windows/scenarios enabled and `allow_test_period=True` forwarded) and
the closed guard state (`TEST_WINDOWS_OPEN` patched to `False`, rejecting test
dates and disabled 2023/2024 scenarios without computation),
and verify empty runs, caching and isolated failures. The module prints its
total time (about 160 s on the laptop) and individual tab timings. It does
not fit a model or run the slow full CQ test suite. The latency check runs
all 40 active console query files with their default parameters twice in
memory, prints the slowest five on each pass with `os.getloadavg()`, and
fails if any **second-pass** query takes at least 1 s. The first pass is
reported because it may include one-off costs. Run this check without other
heavy work. Store load time and Linux headless-app process peak RSS are
printed too; RSS includes the test harness and imported pipeline libraries.
The checks also open the disk option and compare its CQ10 answers with memory.

## Offline defence backup (R6.2)

Build the backup from the repository root with the installed environment:

```sh
PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.dashboard.offline
```

The default output is `reports/dashboard_offline/index.html`. Use
`--out /path/to/index.html` to choose another destination. Copy that one file
to the defence machine and open it directly in a browser. It needs no server,
Python installation or network. Plotly is inlined once with
`include_plotlyjs=True`; there are no external scripts, fonts, images or tiles.
The English/Français selector switches embedded interface text, questions,
chart labels and explanation statements. Result columns and evidence retain
their source wording, as in the live app. French questions still need review.

The map places all 65 wells on equal-aspect longitude/latitude axes. Its
stored IPS colours, eight-week freshness rule and tooltip fields match tab 1.
Grey outlines come from the validated graph's GeoSPARQL WKT geometries of
elementary polygons where a unit is first in the BD LISA stack. Their embedded
Lambert-93 CRS is transformed locally to WGS84. All polygon rings are retained;
these outlines show mapped surface units, including confining units, rather
than the full underground extent of an aquifer. The initial view covers the
wells, with a small margin; zoom out to inspect more distant outcrops.

Click a core-well point or use the list to jump to its section. Every core
well has its five-year observed hydrograph and tab 1's CQ1 assignments/stack
and CQ14 setting/status tables. Other wells retain their map tooltips.
Charts below the map render as they enter view to keep opening the file fast.

For NYLS-1 and C2-1 the frozen console contains every active card, with the
same defaults and calls as tab 3: monitored unit from CQ1, year 2024, main
policy, radius 5000 m, train window, restriction dates 2023-07-01 through
2023-09-30, seasons 2017–2025 and the first sorted independent CQ13 pair.
Every query has its measured build-time duration, complete answer table and
returned status badges. CQ12 still has no status query; the file says so.
The inactive CQ10 console card is omitted. CQ16 shows the Pliocene, CQ17 the
intensive abstraction zones and CQ18 the well's commune. CQ10 is included with the
explanation. This is a snapshot; browser interactions do not rerun SPARQL.

`src/dashboard/offline.py:EXPLANATIONS` lists saved runs, wells and windows
to include. Its initial entry is `_smoke/hgnn_D`, NYLS-1,
2020-06-01 through 2020-09-30, labelled **smoke run: structure only, numbers
meaningless** in both languages. It uses the pipeline's contributions chart,
full-precision contribution table, statements, all supplied driver records,
full Markdown report and CQ10 answers/timings. No model is fitted. The live
tab's `TEST_WINDOWS_OPEN` guard applies here too (opened on 2026-12-14 after
Gate R4; set back to `False` for a dataset whose runs are not scored yet).

The header records dataset v5, the graph release time, the code commit and
dirty flag, and the UTC build time. The code identifier uses the repository's
`git_version` convention: dirty source includes a hash of its uncommitted
changes. Embedded metadata also records release file hashes and outline
provenance. Footer caveats preserve the live dashboard's limitations.
Original query rows and report data are embedded as inert JSON for auditing;
evidence IRIs are text, not links or resources. Rebuild after changing data,
graph releases or run files. The builder prints the output size and elapsed
time; the target is about three minutes.

Run the offline and live regression checks separately, without a network:

```sh
PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_dashboard_offline
PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_dashboard
```

The offline check blocks Python socket connections, parses the whole file
with `html.parser`, rejects external resource references while allowing
literal IRIs, and parses all Plotly JSON blocks with strict JSON numbers.
It checks all map points, every core hydrograph/context table, all 80 query
answers against direct `cq.ask` calls, the smoke explanation against
`build_report_data`, and CQ10 against the result graph pipeline. It prints
the single file's size and build time. This check does not execute browser
JavaScript or claim a visual browser inspection.
