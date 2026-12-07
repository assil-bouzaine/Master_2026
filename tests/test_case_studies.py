"""Checks for the pre-registered R5 case-study orchestrator (src/explain/case_studies.py).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_case_studies

Why this test exists (docs/v5_plan.md step 5.2; docs/analysis_plan_v3.md §9 item 7; T125)
-----------------------------------------------------------------------------------------
Copies the tiny synthetic Hybrid-GNN v2 + KG fixture approach of ``tests/test_whatif.py``,
``tests/test_cropscenario.py``, and ``tests/test_result_graph.py`` (no real model fitting;
small synthetic 5-well, 2-seed runs) to verify every pre-registered requirement:

1. **Sample selection rule** on a hand-made ``metrics_per_well.csv``:
   - filters strictly to ``split == "test_drought"``, ``variant == "all"``, ``core == True``;
   - picks median-closest (breaking equidistant ties by smaller ``code_bss``) and lowest drought
     NSE (worst) per aquifer group;
   - collapses one-well groups and groups where median-closest == worst to a single row.
2. **Canal factor computation** on a hand-made basin table, plus exact agreement between
   ``configs/scenarios/tet_canal_2022_level_2023.json`` and dataset v5's
   ``canal_basins_weekly.parquet``, and schema validation of all three new scenario files.
3. **Guards and refusals**:
   - refuses without ``--allow-test-period`` (both Python API and CLI exit code 1);
   - refuses when primary, ``_r2``, or ``_r3`` lacks a finished ``predictions.parquet``;
   - refuses test-only window overrides on the CLI (``--windows`` is not an accepted CLI flag).
4. **End-to-end synthetic run** (``syn_M2_D_r1`` + siblings ``_r2`` and ``_r3``, 5 wells,
   2020–2024 weekly timeline, real three new scenario JSON files, synthetic KG fixture with
   SHACL-AF influences and CQ16 zone/crops):
   - every pre-registered case (flagship a1, a2, b summary + b core wells, c, sample wells, and
     all three mitigations) produces EN and FR Markdown files and an index line in ``README.md``
     and ``README_fr.md`` whose relative links resolve to existing files;
   - every ``average_forcing`` case (flagship a1, every flagship b well, every sample well) also
     produces EN and FR output-space sensitivity files (``reference="training_seasonal"``) in the
     same section folder, listed under the separate sensitivity heading on both index pages, with
     finite, non-negative ``max_abs_driver_group_diff_m`` recorded in ``manifest.json``;
     reference-window cases (a2, c), the flagship b medians summary, and all three mitigations get
     no sensitivity;
   - every flagship explanation writes pySHACL-validated CQ10 Turtle (0 violations);
   - mitigation 3 writes pySHACL-validated CQ16 Turtle (0 violations);
   - ``manifest.json`` records primary/sibling fingerprints, ``code_version()``, exact SHA-256
     hashes of all three scenario files, and the sample selection table with each well's drought
     NSE;
   - negative control: a forced SHACL violation causes exit code 1 naming the offending case;
   - test-only ``windows`` override works via the Python API (never the CLI).
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

import numpy as np
import pandas as pd
import pyoxigraph as ox
import rdflib
from rdflib import Literal
from rdflib.namespace import GEO, RDF, SKOS, XSD
import torch
from torch_geometric.data import HeteroData

from src.config import DATASET_DIR, ROOT
from src.dataset import crop_demand as CD
from src.explain import case_studies as CS_MOD
from src.explain import contributions as C
from src.explain import cropscenario as CROP
from src.explain import report as RP
from src.explain import result_graph as RG
from src.explain import whatif as W
from src.kg.apply_rules import RULES, ontology_network, rule_records, run_rules
from src.kg.build_kg import L
from src.models import hybrid_gnn as H
from src.models import routing as RT
from src.models.lstm import save_seed, save_seed_model
from src.models.manifest import sha256_file
from tests.test_kg_rules import Fixture, d

WELL_NYLS = CS_MOD.NYLS_WELL            # "10964X0119/NYLS-1" (Pliocene multilayer)
WELL_PLIO2 = "10912X0110/TOR3"          # Pliocene multilayer
WELL_KARST = "10795X0028/CARSTE"        # Corbières karst
WELL_C2 = CS_MOD.C2_WELL                # "10906X0039/C2-1" (recent alluvium)
WELL_ANCIENT = "10962X0074/PZ"          # ancient alluvium
SYN_CODES = [WELL_NYLS, WELL_PLIO2, WELL_KARST, WELL_C2, WELL_ANCIENT]


# ---------------------------------------------------------------------------
# 1. Sample selection rule unit tests
# ---------------------------------------------------------------------------

def test_sample_selection_rule():
    """Check median-closest, ties by code, worst, one-well groups, and median == worst."""
    t0 = time.perf_counter()
    rows = [
        # Group A (3 core wells): median = 0.50 -> exact median A2, worst A3.
        {"code_bss": "A1", "split": "test_drought", "variant": "all", "NSE": 0.90, "group": "G_normal", "core": True},
        {"code_bss": "A2", "split": "test_drought", "variant": "all", "NSE": 0.50, "group": "G_normal", "core": True},
        {"code_bss": "A3", "split": "test_drought", "variant": "all", "NSE": 0.10, "group": "G_normal", "core": True},
        # Non-core and other splits/variants MUST be ignored!
        {"code_bss": "A0_noncore", "split": "test_drought", "variant": "all", "NSE": -9.0, "group": "G_normal", "core": False},
        {"code_bss": "A2", "split": "validation", "variant": "all", "NSE": -5.0, "group": "G_normal", "core": True},
        {"code_bss": "A2", "split": "test_drought", "variant": "strict", "NSE": -5.0, "group": "G_normal", "core": True},
        # Group B (4 core wells): NSEs [0.10, 0.40, 0.60, 0.90], median = 0.50 ->
        # B_low (0.40) and B_high (0.60) tie at distance 0.10 -> smaller code "B_high" wins!
        # Worst is "B_worst" (0.10).
        {"code_bss": "B_low", "split": "test_drought", "variant": "all", "NSE": 0.40, "group": "G_tie", "core": True},
        {"code_bss": "B_high", "split": "test_drought", "variant": "all", "NSE": 0.60, "group": "G_tie", "core": True},
        {"code_bss": "B_worst", "split": "test_drought", "variant": "all", "NSE": 0.10, "group": "G_tie", "core": True},
        {"code_bss": "B_best", "split": "test_drought", "variant": "all", "NSE": 0.90, "group": "G_tie", "core": True},
        # Group C (1 core well): gives exactly ONE row with roles "median,worst".
        {"code_bss": "C_only", "split": "test_drought", "variant": "all", "NSE": 0.35, "group": "G_one", "core": True},
        # Group D (2 core wells): median = 0.50; D_a has 0.20 (dist 0.30, smaller code) and D_b has 0.80 (dist 0.30) ->
        # median-closest = D_a (tie broken by code), worst = D_a -> SAME well -> ONE row!
        {"code_bss": "D_a", "split": "test_drought", "variant": "all", "NSE": 0.20, "group": "G_med_is_worst", "core": True},
        {"code_bss": "D_b", "split": "test_drought", "variant": "all", "NSE": 0.80, "group": "G_med_is_worst", "core": True},
        # Group E (3 core wells, two tied for worst): median = 0.20 (E1/E2); E1 < E2 -> E1 is BOTH median and worst!
        {"code_bss": "E2", "split": "test_drought", "variant": "all", "NSE": 0.20, "group": "G_tie_worst", "core": True},
        {"code_bss": "E1", "split": "test_drought", "variant": "all", "NSE": 0.20, "group": "G_tie_worst", "core": True},
        {"code_bss": "E3", "split": "test_drought", "variant": "all", "NSE": 0.80, "group": "G_tie_worst", "core": True},
    ]
    df = pd.DataFrame(rows)
    sel = CS_MOD.select_sample_wells(df)

    by_grp = {g: grp.to_dict(orient="records") for g, grp in sel.groupby("group", sort=True)}

    # G_normal: A2 (median) and A3 (worst)
    assert [(r["code_bss"], r["roles"]) for r in by_grp["G_normal"]] == [
        ("A2", "median"),
        ("A3", "worst"),
    ], by_grp["G_normal"]
    assert math.isclose(by_grp["G_normal"][0]["drought_nse"], 0.50)
    assert math.isclose(by_grp["G_normal"][1]["drought_nse"], 0.10)

    # G_tie: B_high beats B_low lexicographically on tie at |NSE - 0.50| = 0.10; B_worst is worst
    assert [(r["code_bss"], r["roles"]) for r in by_grp["G_tie"]] == [
        ("B_high", "median"),
        ("B_worst", "worst"),
    ], by_grp["G_tie"]

    # G_one: single well -> one row
    assert [(r["code_bss"], r["roles"]) for r in by_grp["G_one"]] == [
        ("C_only", "median,worst")
    ], by_grp["G_one"]

    # G_med_is_worst: D_a is both median-closest and worst -> collapsed to one row
    assert [(r["code_bss"], r["roles"]) for r in by_grp["G_med_is_worst"]] == [
        ("D_a", "median,worst")
    ], by_grp["G_med_is_worst"]

    # G_tie_worst: E1 is both median and worst (ties broken by code) -> collapsed to one row
    assert [(r["code_bss"], r["roles"]) for r in by_grp["G_tie_worst"]] == [
        ("E1", "median,worst")
    ], by_grp["G_tie_worst"]

    print(
        f"  1. sample selection rule ({time.perf_counter() - t0:.2f}s): "
        "median-closest, equidistant tie-break, worst, 1-well group, and median==worst verified"
    )


# ---------------------------------------------------------------------------
# 2. Canal factor computation and scenario JSON validation
# ---------------------------------------------------------------------------

def test_canal_factor_and_scenario_files():
    """Check canal_basin_factor on a hand-made table and verify all three new scenario files."""
    t0 = time.perf_counter()
    hand_cb = pd.DataFrame([
        {"week": "2022-05-01", "basin": "Tet", "volume_m3": 60_000_000.0},
        {"week": "2022-08-07", "basin": "Tet", "volume_m3": 90_000_000.0},
        {"week": "2023-05-07", "basin": "Tet", "volume_m3": 40_000_000.0},
        {"week": "2023-08-06", "basin": "Tet", "volume_m3": 60_000_000.0},
        {"week": "2022-07-03", "basin": "Agly", "volume_m3": 12_000_000.0},
        {"week": "2023-07-02", "basin": "Agly", "volume_m3": 6_000_000.0},
    ])
    res_tet = CS_MOD.canal_basin_factor(hand_cb, basin="Tet", num_year=2022, den_year=2023)
    assert math.isclose(res_tet["num_total_m3"], 150_000_000.0)
    assert math.isclose(res_tet["den_total_m3"], 100_000_000.0)
    assert math.isclose(res_tet["factor"], 1.5, rel_tol=0.0, abs_tol=1e-12)

    res_agly = CS_MOD.canal_basin_factor(hand_cb, basin="Agly", num_year=2022, den_year=2023)
    assert math.isclose(res_agly["factor"], 2.0, rel_tol=0.0, abs_tol=1e-12)

    # Verify real dataset_v5 canal factor matches configs/scenarios/tet_canal_2022_level_2023.json.
    v5_cb_path = DATASET_DIR / "canal_basins_weekly.parquet"
    if v5_cb_path.is_file():
        real_tet = CS_MOD.canal_basin_factor(v5_cb_path, basin="Tet", num_year=2022, den_year=2023)
        scen_tet = W.load_scenario("tet_canal_2022_level_2023")
        assert scen_tet["changes"][0]["selector"] == {"basin": ["canal:Tet"]}
        assert scen_tet["changes"][0]["period"] == {"start": "2023-01-01", "end": "2023-12-31"}
        assert math.isclose(
            scen_tet["changes"][0]["factor"], real_tet["factor"], rel_tol=0.0, abs_tol=1e-9
        ), (scen_tet["changes"][0]["factor"], real_tet["factor"])

    # Verify all three new scenario files validate under whatif / cropscenario.
    s1 = W.load_scenario("pliocene_dw_cut15_2024")
    assert s1["changes"][0]["factor"] == 0.85
    assert s1["changes"][0]["period"] == {"start": "2024-06-01", "end": "2024-09-30"}
    s3 = CROP.load_crop_scenario("millas_orchard_to_vine_20ha_2023")
    assert s3["period"] == {"start": "2023-06-01", "end": "2023-09-30"}
    assert math.isclose(s3["assumptions"]["climate_case"]["value"], 2023.0)

    print(
        f"  2. canal factor & scenario configs ({time.perf_counter() - t0:.2f}s): "
        "hand-made ratios (1.5, 2.0) and all 3 new v5 scenario files validated"
    )


# ---------------------------------------------------------------------------
# Synthetic 5-well Hybrid-GNN v2 + KG fixture builder
# (follows tests/test_whatif.py, tests/test_cropscenario.py, tests/test_result_graph.py)
# ---------------------------------------------------------------------------

def _synthetic_heterodata(n_wells: int) -> HeteroData:
    hd = HeteroData()
    rng = np.random.default_rng(125)
    hd["well"].x = torch.tensor(rng.normal(0.0, 0.5, size=(n_wells, 4)), dtype=torch.float32)
    hd["aquifer_unit"].x = torch.tensor([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]], dtype=torch.float32)
    src_w = list(range(n_wells))
    dst_w = [(i + 1) % n_wells for i in range(n_wells)]
    hd["well", "well_link", "well"].edge_index = torch.tensor([src_w + dst_w, dst_w + src_w], dtype=torch.long)
    hd["well", "well_link", "well"].edge_attr = torch.ones((2 * n_wells, 2), dtype=torch.float32)
    u_src = [0, 0, 1, 2, 2][:n_wells]
    hd["aquifer_unit", "monitors", "well"].edge_index = torch.tensor([u_src, list(range(n_wells))], dtype=torch.long)
    hd["aquifer_unit", "monitors", "well"].edge_attr = torch.ones((n_wells, 2), dtype=torch.float32)
    return hd


def _build_synthetic_kg() -> tuple[rdflib.Graph, ox.Store]:
    """Minimal valid KG fixture containing the 5 synthetic wells, CropDemandZones, and CropClasses."""
    rules_g = rdflib.Graph().parse(RULES)
    fx = Fixture()
    a = fx.g.add
    dbl = lambda v: Literal(float(v), datatype=XSD.double)  # noqa: E731
    u_plio = fx.unit("671AA00")
    u_karst = fx.unit("547AA00")
    u_alluv = fx.unit("718BP02")
    a((d("extent/forcing-cells"), RDF.type, GEO.Feature))

    well_specs = [
        (WELL_NYLS, 0, 0, u_plio),
        (WELL_PLIO2, 2000, 0, u_plio),
        (WELL_KARST, 25000, 0, u_karst),
        (WELL_C2, 12000, 5000, u_alluv),
        (WELL_ANCIENT, 15000, 5000, u_alluv),
    ]
    for idx, (code, x, y, unit_u) in enumerate(well_specs):
        w_u = fx.well(code, x, y, unit_u, L.Confident, depth=35)
        z_u = d(f"zone/z{idx}")
        a((z_u, RDF.type, L.CropDemandZone))
        a((z_u, L.zoneOf, w_u))
        a((z_u, L.zoneRadiusM, dbl(3000.0)))

    cscheme = d("crop-class-scheme/lulcw")
    a((cscheme, RDF.type, SKOS.ConceptScheme))
    for name, assump in (
        ("orchard_deciduous", L.UsuallyIrrigated),
        ("vine", L.PartlyIrrigated),
    ):
        c = d(f"crop-class/{name}")
        a((c, RDF.type, L.CropClass))
        a((c, SKOS.inScheme, cscheme))
        a((c, SKOS.notation, Literal(name)))
        a((c, L.irrigationAssumption, assump))
        for prop, v in ((L.kcInitial, 0.55), (L.kcMid, 0.90), (L.kcEnd, 0.65)):
            a((c, prop, dbl(v)))
        for prop, v in (
            (L.initialStageDays, 30),
            (L.developmentStageDays, 50),
            (L.midSeasonStageDays, 130),
            (L.lateSeasonStageDays, 30),
            (L.plantingMonth, 3),
        ):
            a((c, prop, Literal(v, datatype=XSD.integer)))

    records = rule_records(rules_g, "test", fx.g)
    g = fx.g + records + run_rules(fx.g, rules_g, records)
    store = ox.Store()
    store.load(g.serialize(format="nt").encode("utf-8"), ox.RdfFormat.N_TRIPLES)
    return g, store


def _make_synthetic_environment(root: Path, *, end_date: str = "2024-12-29") -> dict:
    """Create tiny synthetic dataset + 3 Hybrid-GNN v2 runs (_r1, _r2, _r3) under ``root``."""
    ds_dir = root / "dataset_v5_syn"
    ds_dir.mkdir(parents=True, exist_ok=True)
    runs_dir = root / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    K = 12
    weeks = pd.date_range("2020-01-05", end_date, freq="W-SUN")
    T, N = len(weeks), len(SYN_CODES)
    train_end = "2021-12-31"
    train_mask_1d = weeks <= pd.Timestamp(train_end)
    split_1d = np.where(train_mask_1d, "train", "test_drought")

    # 5 synthetic wells matching real flagship codes and covering 4 aquifer groups.
    syn_wells = pd.DataFrame([
        {"code_bss": WELL_NYLS, "x": 2.84, "y": 42.63, "cell_id": "C0", "core": True, "group": "Pliocene multilayer", "code_bdlisa": "671AA00"},
        {"code_bss": WELL_PLIO2, "x": 2.86, "y": 42.63, "cell_id": "C0", "core": True, "group": "Pliocene multilayer", "code_bdlisa": "671AA00"},
        {"code_bss": WELL_KARST, "x": 2.88, "y": 42.85, "cell_id": "C0", "core": True, "group": "Corbières karst", "code_bdlisa": "547AA00"},
        {"code_bss": WELL_C2, "x": 2.69, "y": 42.69, "cell_id": "C0", "core": True, "group": "recent alluvium", "code_bdlisa": "718BP02"},
        {"code_bss": WELL_ANCIENT, "x": 2.71, "y": 42.68, "cell_id": "C0", "core": True, "group": "ancient alluvium", "code_bdlisa": "718BP02"},
    ])
    syn_wells.to_parquet(ds_dir / "wells.parquet", index=False)

    # Facilities: F_PLIO_DW near NYLS-1 (Pliocene DW, confident), F_MILLAS_IRR near C2-1 (irrigation).
    facs = ["F_PLIO_DW", "F_MILLAS_IRR"]
    syn_pts = pd.DataFrame([
        {"code_ouvrage": "F_PLIO_DW", "longitude": 2.845, "latitude": 42.63, "source": "groundwater"},
        {"code_ouvrage": "F_MILLAS_IRR", "longitude": 2.695, "latitude": 42.69, "source": "groundwater"},
    ])
    syn_pts.to_parquet(ds_dir / "pumping_points.parquet", index=False)

    syn_attr = pd.DataFrame([
        {"code_ouvrage": "F_PLIO_DW", "unit": "671AA00", "unit_group": "Pliocene multilayer", "confidence": "confident", "rank": 1},
        {"code_ouvrage": "F_MILLAS_IRR", "unit": "718BP02", "unit_group": "recent alluvium", "confidence": "possible", "rank": 1},
    ])

    woy = weeks.isocalendar().week.to_numpy(dtype=np.float64)
    phase = 2.0 * np.pi * (woy - 1.0) / 52.0
    season = 1.0 - 0.35 * np.cos(phase)

    pw_rows = []
    for f_code, use_name, base_m3 in (("F_PLIO_DW", "drinking water", 45_000.0), ("F_MILLAS_IRR", "irrigation", 8_000.0)):
        for wk, s_val in zip(weeks, season):
            yr_mult = 0.85 if wk.year == 2024 and f_code == "F_PLIO_DW" else 1.0
            pw_rows.append({
                "code_ouvrage": f_code,
                "usage": use_name,
                "week": wk,
                "volume_m3": float(base_m3 * s_val * yr_mult),
                "imputed": False,
                "imputation": "",
            })
    syn_pw = pd.DataFrame(pw_rows)
    syn_pw.to_parquet(ds_dir / "pumping_weekly.parquet", index=False)

    # Canal basins weekly (Tet drops in 2023 vs 2022).
    cb_rows = []
    for wk, s_val in zip(weeks, season):
        yr_mult = 0.67 if wk.year == 2023 else 1.0
        cb_rows.append({"week": wk, "basin": "Tet", "volume_m3": float(2.0e6 * s_val * yr_mult)})
    syn_cb = pd.DataFrame(cb_rows)
    syn_cb.to_parquet(ds_dir / "canal_basins_weekly.parquet", index=False)

    # Forcing (dry 2023 summer).
    etp_1d = 26.0 - 15.0 * np.cos(phase)
    rain_1d = np.where(weeks.year == 2023, 6.0 + 4.0 * np.cos(phase), 14.0 + 9.0 * np.cos(phase))
    syn_forcing = pd.DataFrame({"cell_id": "C0", "week": weeks, "ETP": etp_1d, "rain": rain_1d})
    syn_forcing.to_parquet(ds_dir / "forcing_weekly.parquet", index=False)

    # Clipped crop areas for Millas C2-1 (enough orchard_deciduous in 2020..2024).
    area_rows = []
    for yr in (2020, 2021, 2022, 2023, 2024):
        area_rows.append({"code_bss": WELL_C2, "CODE_CULTU": "PEC", "CODE_GROUP": 20, "ha": 120.0, "rpg_year": yr})
        area_rows.append({"code_bss": WELL_C2, "CODE_CULTU": "VRC", "CODE_GROUP": 21, "ha": 80.0, "rpg_year": yr})
    syn_areas = pd.DataFrame(area_rows)

    # Heads & splits.
    mu_vec = np.array([15.0, 18.0, 42.0, 95.0, 88.0], dtype=np.float64)
    sd_vec = np.array([1.1, 0.9, 1.5, 0.8, 0.7], dtype=np.float64)
    head_rows = []
    panel_rows = []
    for wi, code in enumerate(SYN_CODES):
        grp = syn_wells.loc[wi, "group"]
        for ti, wk in enumerate(weeks):
            h_val = float(mu_vec[wi] + 0.6 * sd_vec[wi] * np.cos(phase[ti]))
            head_rows.append({"code_bss": code, "week": wk, "head": h_val, "share_not_validated": 0.0})
            panel_rows.append({
                "code_bss": code,
                "week": wk,
                "split": split_1d[ti],
                "core": True,
                "group": grp,
                "head": h_val,
                "mu": float(mu_vec[wi]),
                "sd": float(sd_vec[wi]),
            })
    pd.DataFrame(head_rows).to_parquet(ds_dir / "heads_weekly.parquet", index=False)
    syn_panel = pd.DataFrame(panel_rows)
    (ds_dir / "splits.json").write_text(
        json.dumps({"week_rule": "W-SUN", "train": ["2020-01-01", train_end]}), encoding="utf-8"
    )

    syn_edges = pd.DataFrame([
        {"relation": "pumping", "src_type": "facility", "src": "F_PLIO_DW", "dst": WELL_NYLS, "weight": 0.85, "distance_m": 600.0},
        {"relation": "pumping", "src_type": "facility", "src": "F_PLIO_DW", "dst": WELL_PLIO2, "weight": 0.40, "distance_m": 2100.0},
        {"relation": "pumping_unattributed", "src_type": "facility", "src": "F_MILLAS_IRR", "dst": WELL_C2, "weight": 0.75, "distance_m": 800.0},
    ])

    def base_facility_volumes(wks, facilities=None, reconstruction=1, declared_only=False):
        sub = syn_pw
        if facilities is not None:
            sub = sub[sub["code_ouvrage"].isin(facilities)]
        if declared_only:
            sub = sub[~sub["imputed"].astype(bool)]
        cols = list(facilities) if facilities is not None else facs
        scale = {1: 1.0, 2: 0.95, 3: 1.05}.get(int(reconstruction), 1.0)
        return (
            sub.groupby(["week", "code_ouvrage"])["volume_m3"]
            .sum()
            .unstack("code_ouvrage")
            .reindex(index=pd.DatetimeIndex(wks), columns=cols)
            .fillna(0.0)
            * scale
            / 1e3
        )

    def base_canal_basin_wide(wks, reconstruction, canal_basins_weekly=None, canal_intakes_basin=None):
        wide = syn_cb.pivot(index="week", columns="basin", values="volume_m3") / 1e6
        return wide, "basin"

    graph_data = _synthetic_heterodata(N)

    def syn_prepare(args, verbose=False):
        recon = int(getattr(args, "pumping_reconstruction", 1))
        tbl = RT.facility_volumes(weeks, facs, reconstruction=recon)
        vol = tbl.reindex(index=weeks, columns=facs).fillna(0.0).to_numpy(dtype=float).T
        tbl_d = RT.facility_volumes(weeks, facs, reconstruction=recon, declared_only=True)
        vol_d = tbl_d.reindex(index=weeks, columns=facs).fillna(0.0).to_numpy(dtype=float).T
        Wp_gw = RT._matrix(syn_edges, "pumping", SYN_CODES, facs)
        Wp_un = RT._matrix(syn_edges, "pumping_unattributed", SYN_CODES, facs)
        wide_c, _ = H._canal_basin_wide(weeks, recon)
        tet_c = wide_c["Tet"].reindex(weeks).fillna(0.0).to_numpy(dtype=float)

        rain_mat = np.broadcast_to(rain_1d[None, :], (N, T)).copy()
        etp_mat = np.broadcast_to(etp_1d[None, :], (N, T)).copy()
        canal_mat = np.zeros((N, T), dtype=float)
        canal_mat[3, :] = tet_c   # C2-1
        canal_mat[4, :] = tet_c   # ancient alluvium well also on Tet

        routed = {
            "codes": SYN_CODES,
            "weeks": weeks,
            "rain_recharge_local": rain_mat,
            "ETP_recharge_local": etp_mat,
            "has_recharge_local": np.ones(N, dtype=bool),
            "rain_recharge_regional": np.zeros((N, T)),
            "ETP_recharge_regional": np.zeros((N, T)),
            "has_recharge_regional": np.zeros(N, dtype=bool),
            "rain_recharge_leakage": np.zeros((N, T)),
            "ETP_recharge_leakage": np.zeros((N, T)),
            "has_recharge_leakage": np.zeros(N, dtype=bool),
            "pump_gw": Wp_gw @ vol,
            "pump_gw_decl": Wp_gw @ vol_d,
            "has_pumping": Wp_gw.sum(axis=1) > 0,
            "pump_un": Wp_un @ vol,
            "pump_un_decl": Wp_un @ vol_d,
            "has_pumping_unattributed": Wp_un.sum(axis=1) > 0,
            "river": np.zeros((N, T)),
            "has_river": np.zeros(N, dtype=bool),
            "canal": canal_mat,
            "has_canal": np.array([False, False, False, True, True]),
        }
        data = H.hybrid_arrays(
            syn_panel, routed, kernel_weeks=K, river_c_wells=(), canal_c_wells=(WELL_C2,)
        )
        model_kwargs = {
            "group_of": data["group_of"],
            "n_groups": len(data["groups"]),
            "well_graph_idx": np.arange(N, dtype=np.int64),
            "gain_scale": np.maximum(sd_vec, H.SD_FLOOR),
            "channel_mask": data["channel_mask"],
            "stage": "B",
            "signs": "gate3",
            "sign_ref": "gate3",
            "soft_stresses": None,
            "kernel_weeks": K,
            "hidden": 8,
            "heads": 2,
            "dropout": 0.0,
            "n_layers": 1,
            "bucket_smooth": 0.0,
            "residual": "none",
            "residual_basis": None,
            "residual_bound": None,
            "train_well_mask": np.ones(N, dtype=bool),
            "encoder": "gnn",
            "recharge_channels": "three",
            "recharge_model": "bucket",
            "kernels": "mixture",
            "canal_sign": "export",
        }
        return {"data": data, "routed": routed, "graph_data": graph_data, "model_kwargs": model_kwargs}

    # Build 3 sibling runs: syn_M2_D_r1, syn_M2_D_r2, syn_M2_D_r3 (2 seeds each).
    run_dirs: dict[int, Path] = {}
    fingerprints_expected: dict[str, str] = {}
    prep_by_run: dict[Path, dict] = {}

    with (
        patch.object(RT, "facility_volumes", base_facility_volumes),
        patch.object(H, "_canal_basin_wide", base_canal_basin_wide),
    ):
        for recon in (1, 2, 3):
            rname = f"syn_M2_D_r{recon}"
            rdir = runs_dir / rname
            rdir.mkdir(parents=True, exist_ok=True)
            fp = f"syn_fp_r{recon}_abcdef0123456789"
            fingerprints_expected[rname] = fp
            cfg = {
                "model": "hybrid_gnn_v2",
                "dataset": "v5",
                "run": rname,
                "arm": "D",
                "policy": "main",
                "regime": "R1",
                "stage": "B",
                "signs": "gate3",
                "residual": "none",
                "pumping_reconstruction": recon,
                "kernel_weeks": K,
                "epochs": 4,
                "epochs_b": 2,
                "lam_shape": 0.1,
                "lam_gain": 0.01,
                "lam_delta": 0.1,
                "hidden": 8,
                "heads": 2,
                "dropout": 0.0,
                "n_layers": 1,
                "seeds": [0, 1],
                "fingerprint": fp,
            }
            (rdir / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
            (rdir / "schema.json").write_text(
                json.dumps({"weeks": [str(weeks[0].date()), str(weeks[-1].date())]}), encoding="utf-8"
            )

            prep = syn_prepare(H.args_from_config(cfg))
            prep_by_run[rdir] = prep
            X_t = {k: torch.from_numpy(v) for k, v in prep["data"]["X"].items()}
            obs_train = torch.from_numpy(train_mask_1d[None, :].repeat(N, 0))
            seed_preds = []
            for s in (0, 1):
                torch.manual_seed(500 + 10 * recon + s)
                gen = torch.Generator().manual_seed(500 + 10 * recon + s)
                net = H.HybridGNN(
                    graph_data=graph_data, init_sd=0.25, generator=gen, **prep["model_kwargs"]
                )
                with torch.no_grad():
                    net.delta.normal_(0.0, 0.15, generator=gen)
                net.eval()
                net.estimate_centres(X_t, obs_train, graph_data)
                pz, c_df, p_df = H.seed_outputs(net, prep["data"], graph_data)
                sd_safe = np.maximum(prep["data"]["sd"], H.SD_FLOOR)
                pred_m = prep["data"]["mu"] + sd_safe * pz
                seed_preds.append(pred_m)
                save_seed(rdir / f"seed_{s}.parquet", pz, SYN_CODES, weeks.to_numpy(), 0.0, 0, fp)
                c_df.to_parquet(rdir / f"contrib_seed_{s}.parquet", index=False)
                p_df.to_csv(rdir / f"params_seed_{s}.csv", index=False)
                save_seed_model(rdir, s, net.state_dict(), 0.0, 0, fp)

            mean_pred = np.mean(seed_preds, axis=0)
            pred_rows = [
                {
                    "code_bss": SYN_CODES[wi],
                    "week": weeks[ti],
                    "task": "simulation",
                    "horizon": 0,
                    "pred": float(mean_pred[wi, ti]),
                }
                for wi in range(N)
                for ti in range(T)
            ]
            pd.DataFrame(pred_rows).to_parquet(rdir / "predictions.parquet", index=False)

            # metrics_per_well.csv on primary run (and siblings for completeness).
            nse_map = {
                WELL_NYLS: 0.72,
                WELL_PLIO2: 0.35,
                WELL_KARST: 0.41,
                WELL_C2: 0.64,
                WELL_ANCIENT: 0.22,
            }
            m_rows = [
                {
                    "code_bss": code,
                    "task": "simulation",
                    "horizon": 0,
                    "split": "test_drought",
                    "variant": "all",
                    "n_weeks": 50,
                    "support": 50,
                    "NSE": nse_map[code],
                    "group": syn_wells.loc[wi, "group"],
                    "core": True,
                    "libelle_pe": code,
                }
                for wi, code in enumerate(SYN_CODES)
            ]
            pd.DataFrame(m_rows).to_csv(rdir / "metrics_per_well.csv", index=False)
            run_dirs[recon] = rdir

    syn_tables = {
        "wells": syn_wells,
        "pumping_points": syn_pts,
        "pumping_weekly": syn_pw,
        "pump_unit_attribution": syn_attr,
        "canal_basins_weekly": syn_cb,
        "forcing_weekly": syn_forcing,
        "crop_area_3km": syn_areas,
    }
    return {
        "ds_dir": ds_dir,
        "run_dirs": run_dirs,
        "fingerprints": fingerprints_expected,
        "prep_by_run": prep_by_run,
        "syn_tables": syn_tables,
        "syn_edges": syn_edges,
        "base_facility_volumes": base_facility_volumes,
        "base_canal_basin_wide": base_canal_basin_wide,
        "syn_prepare": syn_prepare,
    }


# ---------------------------------------------------------------------------
# 3 & 4. Guards, end-to-end synthetic run, CQ10 violation negative control, test-only windows
# ---------------------------------------------------------------------------

def test_guards_and_end_to_end_synthetic():
    """Verify refusals, full synthetic run (EN/FR, CQ10, CQ16, index, manifest), and window override."""
    t0 = time.perf_counter()
    _base_g, fx_store = _build_synthetic_kg()
    onto_net = ontology_network()
    classes = CD.load_classes()

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = _make_synthetic_environment(root, end_date="2024-12-29")
        r1_dir = env["run_dirs"][1]
        r2_dir = env["run_dirs"][2]
        r3_dir = env["run_dirs"][3]
        out_dir = root / "out_case_studies"

        # 3a. Refusal without --allow-test-period (API and CLI).
        try:
            CS_MOD.run_case_studies(r1_dir, out_dir=out_dir, allow_test_period=False, dataset="v5")
            raise AssertionError("Expected ValueError when allow_test_period=False")
        except ValueError as exc:
            assert "allow-test-period" in str(exc) or "allow_test_period" in str(exc)

        err_buf = StringIO()
        with redirect_stderr(err_buf):
            rc = CS_MOD.main(["--run", str(r1_dir), "--out-dir", str(out_dir), "--dataset", "v5"])
        assert rc == 1, rc
        assert "allow-test-period" in err_buf.getvalue()

        # 3b. CLI must NEVER accept --windows (pre-registration guard).
        parser = CS_MOD.build_parser()
        try:
            with redirect_stderr(StringIO()):
                parser.parse_args(["--allow-test-period", "--windows", "2020-06-01:2020-09-30"])
            raise AssertionError("CLI parser must refuse --windows")
        except SystemExit as exc:
            assert exc.code != 0

        # 3c. Refusal when a sibling (_r3) lacks predictions.parquet.
        r3_pred = r3_dir / "predictions.parquet"
        r3_pred_bak = r3_dir / "predictions.parquet.bak"
        r3_pred.rename(r3_pred_bak)
        try:
            try:
                CS_MOD.run_case_studies(r1_dir, out_dir=out_dir, allow_test_period=True, dataset="v5")
                raise AssertionError("Expected FileNotFoundError when sibling _r3 lacks predictions.parquet")
            except FileNotFoundError as exc:
                assert "syn_M2_D_r3" in str(exc) and "predictions.parquet" in str(exc)

            err_buf2 = StringIO()
            with redirect_stderr(err_buf2):
                rc2 = CS_MOD.main(
                    ["--allow-test-period", "--run", str(r1_dir), "--out-dir", str(out_dir), "--dataset", "v5"]
                )
            assert rc2 == 1, rc2
            assert "syn_M2_D_r3" in err_buf2.getvalue()
        finally:
            r3_pred_bak.rename(r3_pred)

        # 4a. Full end-to-end synthetic run using the REAL 3 scenario files & 2022-2024 windows!
        RP.clear_cache()
        with (
            patch.object(RT, "facility_volumes", env["base_facility_volumes"]),
            patch.object(H, "_canal_basin_wide", env["base_canal_basin_wide"]),
            patch.object(H, "prepare", env["syn_prepare"]),
        ):
            manifest = CS_MOD.run_case_studies(
                r1_dir,
                out_dir=out_dir,
                allow_test_period=True,
                dataset="v5",
                dataset_dir=env["ds_dir"],
                store=fx_store,
                onto=onto_net,
                tables=env["syn_tables"],
                classes=classes,
                baseline_prep=env["prep_by_run"][r1_dir],
                prep_by_run=env["prep_by_run"],
                edges=env["syn_edges"],
            )

        # Check index pages and manifest exist.
        readme_en = (out_dir / "README.md").read_text(encoding="utf-8")
        readme_fr = (out_dir / "README_fr.md").read_text(encoding="utf-8")
        manifest_disk = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
        assert manifest_disk["run"] == "syn_M2_D_r1"
        assert manifest_disk["siblings"] == ["syn_M2_D_r2", "syn_M2_D_r3"]

        # Fingerprints of primary and both siblings match config.json.
        assert manifest_disk["fingerprints"] == env["fingerprints"], manifest_disk["fingerprints"]

        # Code version recorded from src.models.manifest.code_version().
        assert "src_sha256" in manifest_disk["code_version"]
        assert len(manifest_disk["code_version"]["src_sha256"]) == 64

        # Scenario SHA-256 hashes match the 3 real scenario files on disk.
        for sid in CS_MOD.SCENARIO_IDS.values():
            expected_sha = sha256_file(W.SCENARIOS_DIR / f"{sid}.json")
            assert sid in manifest_disk["scenario_sha256"], manifest_disk["scenario_sha256"]
            assert manifest_disk["scenario_sha256"][sid]["sha256"] == expected_sha

        # Sample selection table recorded with each well's drought NSE.
        sel_rows = manifest_disk["sample_selection"]
        assert len(sel_rows) >= 4
        for row in sel_rows:
            assert "code_bss" in row and "drought_nse" in row and np.isfinite(row["drought_nse"])

        # Every listed case produces EN & FR files AND an index line in README.md and README_fr.md!
        flagships = manifest_disk["cases"]["flagships"]
        samples = manifest_disk["cases"]["sample"]
        mitigations = manifest_disk["cases"]["mitigations"]

        # Expected counts: a1 + a2 + b_summary + 3 b_wells (NYLS, PLIO2, KARST) + c = 7 flagship entries (6 with CQ10).
        assert len(flagships) == 7, [c["case_id"] for c in flagships]
        assert len(mitigations) == 3, [c["case_id"] for c in mitigations]
        assert len(samples) == len(sel_rows)

        all_cases = [*flagships, *samples, *mitigations]
        for case in all_cases:
            p_en = out_dir / case["file_en"]
            p_fr = out_dir / case["file_fr"]
            assert p_en.is_file() and p_en.stat().st_size > 0, f"Missing EN file: {p_en}"
            assert p_fr.is_file() and p_fr.stat().st_size > 0, f"Missing FR file: {p_fr}"
            assert case["file_en"] in readme_en, f"{case['file_en']} missing from README.md"
            assert case["file_fr"] in readme_fr, f"{case['file_fr']} missing from README_fr.md"

        # Every flagship explanation (except the group-medians summary) has validated CQ10 RDF.
        cq10_cases = [c for c in flagships if c["section"] != "flagship_b_summary"]
        assert len(cq10_cases) == 6
        for c in cq10_cases:
            ttl_path = out_dir / c["cq10_ttl"]
            assert ttl_path.is_file() and ttl_path.stat().st_size > 0, ttl_path
            assert c["cq10"]["conforms"] is True and c["cq10"]["violations"] == 0
            assert c["cq10_ttl"] in readme_en and c["cq10_ttl"] in readme_fr
            parsed = rdflib.Graph().parse(ttl_path, format="turtle")
            assert len(parsed) == c["cq10"]["triples"]

        # Mitigation 3 CQ16 RDF validated with 0 violations.
        m3 = mitigations[2]
        assert m3["cq16_validation"]["conforms"] is True and m3["cq16_validation"]["violations"] == 0
        assert (out_dir / m3["cq16_ttl"]).is_file()

        # Flagship (b) group medians appear in both summary file and README index.
        assert RP._translate_aquifer_group("Pliocene multilayer", "en") in readme_en
        assert RP._translate_aquifer_group("Corbières karst", "en") in readme_en
        assert RP._translate_aquifer_group("Pliocene multilayer", "fr") in readme_fr
        assert RP._translate_aquifer_group("Corbières karst", "fr") in readme_fr

        # Output-space reference sensitivity (reference="training_seasonal"):
        # every average_forcing per-well case (a1, every flagship b well, every sample well)
        # gets EN/FR sensitivity files, index lines under the separate heading, and finite >= 0
        # max_abs_driver_group_diff_m in the manifest. Reference-window cases & mitigations get none.
        sens_heading_en = "## 4. Sensitivity: output-space reference"
        sens_heading_fr = "## 4. Sensibilité : référence dans l'espace des sorties"
        assert sens_heading_en in readme_en, "Missing EN sensitivity heading in README.md"
        assert sens_heading_fr in readme_fr, "Missing FR sensitivity heading in README_fr.md"
        sens_sec_en = readme_en.split(sens_heading_en, 1)[1]
        sens_sec_fr = readme_fr.split(sens_heading_fr, 1)[1]

        sensitivities = manifest_disk["cases"]["sensitivity"]
        expected_sens_bases = [
            "flagship_a_nyls1_2024_vs_avg",
            *[c["case_id"] for c in flagships if c["section"] == "flagship_b"],
            *[c["case_id"] for c in samples],
        ]
        assert [s["base_case_id"] for s in sensitivities] == expected_sens_bases, (
            [s["base_case_id"] for s in sensitivities],
            expected_sens_bases,
        )

        # Direct unit check of max_driver_group_abs_diff on hand-made tables.
        hand_diff = CS_MOD.max_driver_group_abs_diff(
            {
                "by_driver_group": pd.DataFrame([
                    {"code_bss": "W1", "driver_group": "lulcw:RechargeProxies", "mean_m": -2.288},
                    {"code_bss": "W1", "driver_group": "lulcw:SummerDemand", "mean_m": 0.120},
                ])
            },
            {
                "by_driver_group": pd.DataFrame([
                    {"code_bss": "W1", "driver_group": "lulcw:RechargeProxies", "mean_m": -2.127},
                    {"code_bss": "W1", "driver_group": "lulcw:SummerDemand", "mean_m": 0.118},
                ])
            },
            "W1",
        )
        assert math.isclose(hand_diff, 0.161, rel_tol=0.0, abs_tol=1e-12), hand_diff

        for s in sensitivities:
            assert s["reference"] == "training_seasonal", s
            assert s["case_id"] == f"{s['base_case_id']}_sensitivity", s
            expected_folder = "sample" if s["section"] == "sample" else "flagships"
            assert s["file_en"] == f"{expected_folder}/{s['case_id']}_en.md", s
            assert s["file_fr"] == f"{expected_folder}/{s['case_id']}_fr.md", s
            p_en = out_dir / s["file_en"]
            p_fr = out_dir / s["file_fr"]
            assert p_en.is_file() and p_en.stat().st_size > 0, f"Missing EN sensitivity file: {p_en}"
            assert p_fr.is_file() and p_fr.stat().st_size > 0, f"Missing FR sensitivity file: {p_fr}"
            txt_en = p_en.read_text(encoding="utf-8")
            txt_fr = p_fr.read_text(encoding="utf-8")
            assert "seasonal mean of the model's contributions" in txt_en, p_en
            assert "moyenne saisonnière des contributions du modèle" in txt_fr, p_fr
            assert s["file_en"] in sens_sec_en, f"{s['file_en']} missing from EN sensitivity index"
            assert s["file_fr"] in sens_sec_fr, f"{s['file_fr']} missing from FR sensitivity index"
            diff_val = s["max_abs_driver_group_diff_m"]
            assert isinstance(diff_val, (int, float)) and np.isfinite(diff_val) and diff_val >= 0.0, s

        # Cross-check NYLS-1 summer 2024 manifest difference against direct decompose() calls.
        with (
            patch.object(RT, "facility_volumes", env["base_facility_volumes"]),
            patch.object(H, "_canal_basin_wide", env["base_canal_basin_wide"]),
            patch.object(H, "prepare", env["syn_prepare"]),
        ):
            d_avg_chk = C.decompose(
                r1_dir,
                target=CS_MOD.DEFAULT_WINDOWS["summer_2024"],
                reference="average_forcing",
                wells=[WELL_NYLS],
                dataset="v5",
                dataset_dir=env["ds_dir"],
                prep=env["prep_by_run"][r1_dir],
            )
            d_sens_chk = C.decompose(
                r1_dir,
                target=CS_MOD.DEFAULT_WINDOWS["summer_2024"],
                reference="training_seasonal",
                wells=[WELL_NYLS],
                dataset="v5",
                dataset_dir=env["ds_dir"],
                prep=env["prep_by_run"][r1_dir],
            )
        expected_nyls_diff = CS_MOD.max_driver_group_abs_diff(d_avg_chk, d_sens_chk, WELL_NYLS)
        assert math.isclose(
            sensitivities[0]["max_abs_driver_group_diff_m"],
            expected_nyls_diff,
            rel_tol=0.0,
            abs_tol=1e-12,
        ), (sensitivities[0]["max_abs_driver_group_diff_m"], expected_nyls_diff)

        # Reference-window cases, flagship (b) summary, and mitigations must get NO sensitivity.
        no_sens_ids = [
            "flagship_a_nyls1_2024_vs_2023",
            "flagship_b_2023_drop_medians",
            "flagship_c_c2_1_2023_vs_2022",
            *[m["case_id"] for m in mitigations],
        ]
        sens_bases_set = {s["base_case_id"] for s in sensitivities}
        for cid in no_sens_ids:
            assert cid not in sens_bases_set, f"Unexpected sensitivity for {cid}"
            assert cid not in sens_sec_en, f"Unexpected {cid} in EN sensitivity section"
            assert cid not in sens_sec_fr, f"Unexpected {cid} in FR sensitivity section"
            assert not list(out_dir.rglob(f"*{cid}*sensitivity*")), f"Unexpected sensitivity file for {cid}"
        assert not list((out_dir / "mitigations").glob("*sensitivity*"))

        # 4b. Negative control: a SHACL violation exits 1 naming the case.
        bad_out = root / "out_bad_cq10"
        with (
            patch.object(RT, "facility_volumes", env["base_facility_volumes"]),
            patch.object(H, "_canal_basin_wide", env["base_canal_basin_wide"]),
            patch.object(H, "prepare", env["syn_prepare"]),
            patch.object(
                RG,
                "validate_result_graph",
                return_value=(False, rdflib.Graph(), {"Violation:synthetic": 1}),
            ),
        ):
            try:
                CS_MOD.run_case_studies(
                    r1_dir,
                    out_dir=bad_out,
                    allow_test_period=True,
                    dataset="v5",
                    dataset_dir=env["ds_dir"],
                    store=fx_store,
                    onto=onto_net,
                    tables=env["syn_tables"],
                    classes=classes,
                    baseline_prep=env["prep_by_run"][r1_dir],
                    prep_by_run=env["prep_by_run"],
                    edges=env["syn_edges"],
                )
                raise AssertionError("Expected CQ10ValidationError on forced SHACL violation")
            except CS_MOD.CQ10ValidationError as exc:
                assert exc.case_id == "flagship_a_nyls1_2024_vs_avg"
                assert "flagship_a_nyls1_2024_vs_avg" in str(exc)

        # 4c. Test-only windows override works via function argument (e.g. on a 2020-2022 run).
        short_out = root / "out_custom_windows"
        custom_wins = {
            "summer_2022": ("2021-06-01", "2021-09-30"),
            "summer_2023": ("2022-06-01", "2022-09-30"),
            "summer_2024": ("2022-06-01", "2022-09-30"),
        }
        # Point scenario_paths to temporary copies matching custom_wins so mitigation periods align.
        sc_dir = root / "custom_scens"
        sc_dir.mkdir()
        s1_c = json.loads((W.SCENARIOS_DIR / "pliocene_dw_cut15_2024.json").read_text(encoding="utf-8"))
        s1_c["changes"][0]["period"] = {"start": "2022-06-01", "end": "2022-09-30"}
        (sc_dir / "s1.json").write_text(json.dumps(s1_c), encoding="utf-8")
        s2_c = json.loads((W.SCENARIOS_DIR / "tet_canal_2022_level_2023.json").read_text(encoding="utf-8"))
        s2_c["changes"][0]["period"] = {"start": "2022-01-01", "end": "2022-12-31"}
        (sc_dir / "s2.json").write_text(json.dumps(s2_c), encoding="utf-8")
        s3_c = json.loads((W.SCENARIOS_DIR / "millas_orchard_to_vine_20ha_2023.json").read_text(encoding="utf-8"))
        s3_c["period"] = {"start": "2022-06-01", "end": "2022-09-30"}
        (sc_dir / "s3.json").write_text(json.dumps(s3_c), encoding="utf-8")

        with (
            patch.object(RT, "facility_volumes", env["base_facility_volumes"]),
            patch.object(H, "_canal_basin_wide", env["base_canal_basin_wide"]),
            patch.object(H, "prepare", env["syn_prepare"]),
        ):
            m_win = CS_MOD.run_case_studies(
                r1_dir,
                out_dir=short_out,
                allow_test_period=True,
                dataset="v5",
                windows=custom_wins,
                dataset_dir=env["ds_dir"],
                store=fx_store,
                onto=onto_net,
                tables=env["syn_tables"],
                classes=classes,
                baseline_prep=env["prep_by_run"][r1_dir],
                prep_by_run=env["prep_by_run"],
                scenario_paths={
                    "mitigation_1": sc_dir / "s1.json",
                    "mitigation_2": sc_dir / "s2.json",
                    "mitigation_3": sc_dir / "s3.json",
                },
                edges=env["syn_edges"],
            )
        assert m_win["windows"]["summer_2024"] == ["2022-06-01", "2022-09-30"]
        assert (short_out / "README.md").is_file() and (short_out / "README_fr.md").is_file()

    print(
        f"  3. guards, synthetic end-to-end, CQ10/CQ16 & manifest ({time.perf_counter() - t0:.2f}s): "
        f"{len(all_cases)} cases EN/FR + {len(sensitivities)} output-space sensitivities + "
        f"{len(cq10_cases)} validated CQ10 graphs + CQ16 + "
        "refusals, negative control, and test-only windows passed"
    )


def main():
    started = time.perf_counter()
    test_sample_selection_rule()
    test_canal_factor_and_scenario_files()
    test_guards_and_end_to_end_synthetic()
    print(f"\ntest_case_studies: all checks passed ({time.perf_counter() - started:.1f}s)")


if __name__ == "__main__":
    main()
