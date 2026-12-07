# What-if & crop-change scenario files (`configs/scenarios/`)

Scenario files define explicit, hypothetical input perturbations replayed through a saved Hybrid-GNN v2 checkpoint (`src/explain/whatif.py` for pumping/canal scenarios and `src/explain/cropscenario.py` for CQ16 crop-change scenarios; v5 plan step R5.2 / CQ16).

Every scenario describes a **model response under stated assumptions**, never a measured or validated real-world intervention effect or a land-use recommendation. Until Gate R3 passes, both Python APIs and CLIs refuse any target window or change period ending after `2022-04-30` (end of the validation period) unless `allow_test_period=True` / `--allow-test-period` is explicitly set.

## 1. Pumping and canal what-if schema (`src/explain/whatif.py`)

One JSON object per file `configs/scenarios/<id>.json` (no `"kind": "crop_change"`):

| Field | Type | Required | Meaning |
|---|---|---|---|
| `id` | string | yes | Stable identifier (`^[A-Za-z0-9][A-Za-z0-9_-]*$`), matching the filename stem. |
| `title_en` | string | yes | Short plain-English title. |
| `title_fr` | string | yes | Short plain-French title. |
| `assumptions` | object | yes | `{"en": [str, ...], "fr": [str, ...]}` — explicit modelling and data assumptions in both languages. |
| `changes` | array | yes | Non-empty list of multiplicative or additive input perturbations applied in order. |

### Change object

Each change specifies `"stress"`, `"period"`, and **either** `"factor"` (multiplicative) **or** `"deltas_m3"` (additive per-facility, per-week pumping deltas, for `"stress": "pumping"` only):

| Field | Type | Required | Meaning |
|---|---|---|---|
| `stress` | `"pumping"` or `"canal"` | yes | Which source stress table is modified. `"pumping"` perturbs groundwater facility volumes (via `routing.facility_volumes`, both total and declared-only); `"canal"` scales river-basin canal series (via `canal_basins_weekly.parquet` / basin canal routing, and the corresponding delta in plain-wide canal mode). |
| `selector` | object | multiplicative: yes; additive: optional | Filter selecting which facilities or canal basins are changed. Unknown keys are rejected. |
| `factor` | number (`>= 0`) | multiplicative only | Multiplicative factor applied during `period` (`0.85` = −15 %, `1.20` = +20 %, `1.0` = no change). |
| `deltas_m3` | object (`{facility: {YYYY-MM-DD: float}}`) | additive pumping only | Additive per-facility, per-week volume deltas in m³/week applied inside `period`. Weekly facility volumes are clipped at `0 m³`, and any clipped volume is reported in `resolved_changes`. |
| `period` | object | yes | `{"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}` (inclusive). Weeks outside this interval are untouched. |

### Selectors

#### Pumping (`"stress": "pumping"`)

All supplied keys combine with **AND** over groundwater facilities (`pumping_points.parquet`, `source == "groundwater"`):

- `facilities` (string or list of strings): explicit BNPE facility codes (`code_ouvrage`).
- `use` (string or list of strings): water-use values from `pumping_weekly.parquet` (`usage` column: `"drinking water"`, `"irrigation"`, `"industry"`, `"canals"`, `"energy"`). Note: `pumping_points.parquet` has no use column; dated uses live in `pumping_weekly.parquet` (CQ12). When a change `period` is supplied, facilities are matched on rows whose `week` falls inside `[start, end]`, so inactive or later replacement BNPE identifiers are not selected.
- `unit` (string or list of strings): BD LISA unit code(s) (e.g. `"671AA00"`), matched against `data/interim/pump_unit_attribution.parquet` (`unit` column, primary candidate `rank == 1`). Note: `export_v5_main/nodes.parquet` leaves `unit` and `group` null on facility nodes, so unit attribution comes from the attribution table.
- `unit_group` (string or list of strings): aquifer group(s) (e.g. `"Pliocene multilayer"`, `"recent alluvium"`, `"ancient alluvium"`, `"Corbières karst"`, `"other"`), matched against `pump_unit_attribution.parquet` (`unit_group` column, `rank == 1`).
- `confidence` (string or list of strings, optional): attribution confidence levels from `{"confident", "probable", "possible"}` (`confidence` column in `pump_unit_attribution.parquet`). Omit to accept any `rank == 1` attribution; set `["confident", "probable"]` to match the main KG export policy.
- `within_km_of_well` (object): `{"well": "<code_bss>", "radius_km": <float > 0>}` — inclusive Euclidean distance (`<= radius_km * 1000 m`) in Lambert-93 (`EPSG:2154`) between the well (`wells.parquet`) and each groundwater facility (`pumping_points.parquet`).

#### Canal (`"stress": "canal"`)

- `basin` (string or list of strings): export canal node identifier(s) of the form `"canal:<basin>"`, where `<basin>` is a basin column of `canal_basins_weekly.parquet` (`"Tet"`, `"Agly"`, `"Tech"`, `"Reart"`, `"other"`, `"unknown"`), e.g. `"canal:Tet"`.

## 2. Crop-change scenario schema (`src/explain/cropscenario.py`, CQ16)

One JSON object per file `configs/scenarios/<id>.json` with `"kind": "crop_change"`:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `kind` | `"crop_change"` | yes (in files) | Marks a CQ16 crop-change scenario so `whatif.list_scenarios()` skips it and `cropscenario.list_crop_scenarios()` loads it. |
| `id` | string | yes | Stable identifier (`^[A-Za-z0-9][A-Za-z0-9_-]*$`). |
| `title_en`, `title_fr` | string | yes | Short plain-English and plain-French titles. |
| `zone_well` | string | yes | Monitoring well `code_bss` whose 3 km `lulcw:CropDemandZone` defines the scenario zone. |
| `baseline_crop_class` | string | yes | Crop class from `configs/lu_crop_classes.csv` to replace (must occupy at least `substituted_area_ha` in the period's RPG edition). |
| `alternative_crop_class` | string | yes | Replacement crop class from `configs/lu_crop_classes.csv` (must differ from `baseline_crop_class`). |
| `substituted_area_ha` | number (`>= 0`) | yes | Substituted area in hectares (stored as `lulcw:substitutedAreaM2 = area_ha * 10000`). |
| `period` | object | yes | `{"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}` (inclusive). |
| `ranking_metric` | string | yes | One of `"HeadChangeAtWell"`, `"HeadChangePerHectare"`, `"TotalHeadChange"` (`lulcw:RankingMetric`). |
| `assumptions` | object | yes | `water_source_share` (number or list of numbers in `[0, 1]`, or `{value, source|evidence_kind}`), `return_flow_fraction` (number in `[0, 1]`, or `{value, source|evidence_kind}`), optional `climate_case`, and optional `en`/`fr` text notes. Missing `water_source_share` or `return_flow_fraction` triggers a SHACL warning and withholds `ScenarioResult` facts. |

When `water_source_share` is a list of alternative values, `cropscenario.py` emits one `lulcw:CropChangeScenario` per value side by side with **no single combined ranking** across shares. Return-flow changes (`ΔR`) are always reported separately and labelled `"not simulated: the model has no farm return-flow pathway"`.

## Example scenarios

- [`pliocene_dw_cut15.json`](pliocene_dw_cut15.json): −15 % drinking-water abstraction at facilities attributed (`confident` or `probable`) to the Pliocene multilayer (`671AA00`) within 5 km of `10964X0119/NYLS-1` during summer 2020 (`2020-06-01` to `2020-09-30`, validation period).
- [`tet_canal_plus20.json`](tet_canal_plus20.json): +20 % Têt river-basin canal diversion series (`canal:Tet`) during summer 2020 (`2020-06-01` to `2020-09-30`, validation period).
- [`millas_orchard_to_vine_20ha.json`](millas_orchard_to_vine_20ha.json): CQ16 crop-change scenario replacing 20 ha of `orchard_deciduous` with `vine` in the 3 km `CropDemandZone` of `10906X0039/C2-1` (Millas, Têt valley) during summer 2020 (`water_source_share = 0.5`, `return_flow_fraction = 0.25`, `HeadChangeAtWell`).

## Pre-registered R5 mitigations (`docs/analysis_plan_v3.md` §9 item 7)

The three files below are R5's pre-registered what-if mitigations (`docs/analysis_plan_v3.md` §9 item 7), replayed together by `src/explain/case_studies.py`. Their windows lie in the 2023–2024 test period and open only after Gate R4 passes (explicit `--allow-test-period` required):

- [`pliocene_dw_cut15_2024.json`](pliocene_dw_cut15_2024.json): R5 pre-registered mitigation (i) — −15 % drinking-water abstraction (`factor = 0.85`) at Pliocene multilayer facilities (`confident` or `probable`) within 5 km of `10964X0119/NYLS-1` during summer 2024 (`2024-06-01` to `2024-09-30`, test period; opens only after Gate R4).
- [`tet_canal_2022_level_2023.json`](tet_canal_2022_level_2023.json): R5 pre-registered mitigation (ii) — Têt river-basin canal diversions (`canal:Tet`) for 2023 (`2023-01-01` to `2023-12-31`, test period; opens only after Gate R4) raised to their 2022 level with `factor = 1.4943942377104706`, computed as the basin's 2022 total (`129.18 Mm³`) divided by its 2023 total (`86.45 Mm³`) in `data/processed/dataset_v5/canal_basins_weekly.parquet` (`case_studies.canal_basin_factor`), read in summer 2023.
- [`millas_orchard_to_vine_20ha_2023.json`](millas_orchard_to_vine_20ha_2023.json): R5 pre-registered mitigation (iii) — CQ16 crop substitution replacing 20 ha of `orchard_deciduous` with `vine` in the 3 km `CropDemandZone` of `10906X0039/C2-1` (Millas, Têt valley) during summer 2023 (`2023-06-01` to `2023-09-30`, test period; opens only after Gate R4; `water_source_share = 0.5`, `return_flow_fraction = 0.25`, `climate_case = 2023`, `HeadChangeAtWell`).

## Running from the CLI

```bash
# Pumping / canal what-if scenario (--ranking signed_desc | abs_desc)
PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.whatif \
    _smoke/hgnn_D pliocene_dw_cut15 --target 2020-06-01:2020-09-30 --ranking signed_desc --lang en

# CQ16 crop-change scenario (writes .parquet, .json, and validated CQ16 .ttl)
PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.cropscenario \
    _smoke/hgnn_D millas_orchard_to_vine_20ha --target 2020-06-01:2020-09-30 --verify-cq16 --lang en
```
