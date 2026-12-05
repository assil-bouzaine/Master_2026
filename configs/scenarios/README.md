# What-if scenario files (`configs/scenarios/`)

Scenario files define explicit, hypothetical input perturbations replayed through a saved Hybrid-GNN v2 checkpoint (`src/explain/whatif.py`, v5 plan step R5.2 / CQ16).

Every scenario describes a **model response under stated assumptions**, never a measured or validated real-world intervention effect. Until Gate R3 passes, both the Python API and the CLI refuse any target window or change period ending after `2022-04-30` (end of the validation period) unless `allow_test_period=True` / `--allow-test-period` is explicitly set.

## JSON schema

One JSON object per file `configs/scenarios/<id>.json`:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `id` | string | yes | Stable identifier (`^[A-Za-z0-9][A-Za-z0-9_-]*$`), matching the filename stem. |
| `title_en` | string | yes | Short plain-English title. |
| `title_fr` | string | yes | Short plain-French title. |
| `assumptions` | object | yes | `{"en": [str, ...], "fr": [str, ...]}` — explicit modelling and data assumptions in both languages. |
| `changes` | array | yes | Non-empty list of multiplicative input perturbations applied in order. |

### Change object

| Field | Type | Required | Meaning |
|---|---|---|---|
| `stress` | `"pumping"` or `"canal"` | yes | Which source stress table is modified. `"pumping"` scales groundwater facility volumes (via `routing.facility_volumes`, both total and declared-only); `"canal"` scales river-basin canal series (via `canal_basins_weekly.parquet` / basin canal routing, and the corresponding delta in plain-wide canal mode). |
| `selector` | object | yes | Non-empty filter selecting which facilities or canal basins are changed. Unknown keys are rejected. |
| `factor` | number (`>= 0`) | yes | Multiplicative factor applied during `period` (`0.85` = −15 %, `1.20` = +20 %, `1.0` = no change). |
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

## Example scenarios

- [`pliocene_dw_cut15.json`](pliocene_dw_cut15.json): −15 % drinking-water abstraction at facilities attributed (`confident` or `probable`) to the Pliocene multilayer (`671AA00`) within 5 km of `10964X0119/NYLS-1` during summer 2020 (`2020-06-01` to `2020-09-30`, validation period).
- [`tet_canal_plus20.json`](tet_canal_plus20.json): +20 % Têt river-basin canal diversion series (`canal:Tet`) during summer 2020 (`2020-06-01` to `2020-09-30`, validation period).

## Running from the CLI

```bash
PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.explain.whatif \
    _smoke/hgnn_D pliocene_dw_cut15 --target 2020-06-01:2020-09-30 --lang en
```
