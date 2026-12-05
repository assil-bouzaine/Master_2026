"""Checks for CQ16 crop-change scenarios through the what-if engine (v5 plan R5.2; CQ16).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_cropscenario

Why this test exists (docs/v5_plan.md R5.2; docs/competency_questions.md §4 CQ16; T118)
---------------------------------------------------------------------------------------
1. Synthetic Hybrid-GNN v2 + CQ16 KG fixture (no training; 2 seeds, 2 wells, 2 facilities):
   - substituted area 0 AND Kc_alt == Kc_base: zero forcing change (Δd = ΔA = ΔR = 0) and
     zero head change (<= 1e-9 m); SHACL conforms; CQ16 SPARQL matches pipeline;
   - groundwater share 0 (surface-supplied): ΔA = 0 and zero head change (<= 1e-9 m), while
     Δd and ΔR are reported separately with the "not simulated" label;
   - zone without groundwater irrigation facilities (W1): eligible for demand, abstraction
     pathway empty with reason stated, zero groundwater change, 0 ScenarioResults;
   - insufficient baseline crop area: ineligible, 0 ScenarioResults written, SHACL conforms;
     negative control: hand-adding a ScenarioResult for that ineligible zone is REJECTED by
     pySHACL (ScenarioResultShape);
   - missing ReturnFlowFraction assumption: pySHACL emits a Warning (0 violations) and the
     tool writes 0 ScenarioResults; negative control: hand-adding a ScenarioResult is REJECTED
     by pySHACL (ScenarioResultShape);
   - clipping at 0 m3/week reported accurately when negative ΔA exceeds facility pumping;
   - three groundwater shares ([0.0, 0.5, 1.0]): three separate scenarios, no shared ranking
     across shares, ranks follow HeadChangeAtWell / HeadChangePerHectare / TotalHeadChange
     and both signed_desc and abs_desc orders; SHACL conforms and CQ16 SPARQL matches pipeline.
2. Real v5 export oracle (`edges_D.parquet`), clipping, empty-pathway v5 zone, and window guard:
   - routed input change equals ``Wp @ ΔA_eff`` from ``edges_D.parquet`` (both unclipped 20 ha
     and clipped 500 ha with ``clipped_m3 > 0``);
   - real v5 zone with no groundwater irrigation facilities (``10912X0112/BAR3``) reports
     empty abstraction pathway cleanly;
   - pre-Gate-R3 cutoff (``2022-04-30``) refused by both Python API and CLI.
3. Example scenario ``configs/scenarios/millas_orchard_to_vine_20ha.json`` end-to-end on
   ``results/v5/_smoke/hgnn_D`` (validation summer ``2020-06-01:2020-09-30``):
   - prints zone, facilities, Δd, ΔA, ΔR totals, and well responses;
   - runs CLI in EN and FR writing ``.parquet``, ``.json``, and ``.ttl`` to a temp folder;
   - pySHACL conforms (0 violations); bounded vs full context ``cq16_scenario.rq`` and
     ``cq16_status.rq`` match identically and match the pipeline; ``results/v5/_cache/`` is
     byte-for-byte unchanged.
"""
from __future__ import annotations

from contextlib import redirect_stdout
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
from rdflib.namespace import GEO, PROV, RDF, SKOS, XSD
import torch

from src.config import PROCESSED, ROOT
from src.dataset import crop_demand as CD
from src.explain import chains as CH
from src.explain import cropscenario as CS
from src.explain import whatif as W
from src.kg.apply_rules import RULES, ontology_network, rule_records, run_rules
from src.kg.build_kg import L
from src.models import hybrid_gnn as H
from src.models import routing as RT
from src.models.lstm import save_seed, save_seed_model
from tests.test_kg_rules import Fixture, d, violations
from tests.test_whatif import CACHE_DIR, SMOKE_RUN, VAL_WINDOW, _dir_hashes, _synthetic_heterodata

EXAMPLE_ID = "millas_orchard_to_vine_20ha"


def _build_synthetic_kg() -> tuple[rdflib.Graph, ox.Store, dict[str, rdflib.URIRef]]:
    """Minimal valid KG with W0, W1, their CropDemandZones, and CropClasses (incl. orchard_twin)."""
    rules_g = rdflib.Graph().parse(RULES)
    fx = Fixture()
    a = fx.g.add
    dbl = lambda v: Literal(float(v), datatype=XSD.double)  # noqa: E731
    U = fx.unit("U1")
    a((d("extent/forcing-cells"), RDF.type, GEO.Feature))
    w0 = fx.well("W0", 0, 0, U, L.Confident, depth=30)
    w1 = fx.well("W1", 20000, 0, U, L.Confident, depth=30)

    z0, z1 = d("zone/W0"), d("zone/W1")
    for z, w in ((z0, w0), (z1, w1)):
        a((z, RDF.type, L.CropDemandZone))
        a((z, L.zoneOf, w))
        a((z, L.zoneRadiusM, dbl(3000.0)))

    cscheme = d("crop-class-scheme/lulcw")
    a((cscheme, RDF.type, SKOS.ConceptScheme))
    cls_iris: dict[str, rdflib.URIRef] = {}
    for name, assump in (
        ("orchard_deciduous", L.UsuallyIrrigated),
        ("orchard_twin", L.UsuallyIrrigated),
        ("vine", L.PartlyIrrigated),
    ):
        c = cls_iris[name] = d(f"crop-class/{name}")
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
    return g, store, {"w0": w0, "w1": w1, "z0": z0, "z1": z1, "rel": fx.rel, "cls": cls_iris}


def _synthetic_crop_classes() -> pd.DataFrame:
    """Real lu_crop_classes.csv plus an 'orchard_twin' row with identical Kc to 'orchard_deciduous'."""
    df = CD.load_classes().copy()
    twin = df.loc["orchard_deciduous"].copy()
    twin["rpg_groups"] = ""
    twin["code_overrides"] = ""
    df.loc["orchard_twin"] = twin
    return df


def _base_scenario(
    scen_id: str,
    *,
    zone_well: str = "W0",
    base_cls: str = "orchard_deciduous",
    alt_cls: str = "vine",
    area_ha: float = 10.0,
    metric: str = "HeadChangeAtWell",
    ws: object = 0.5,
    rf: object = 0.25,
) -> dict:
    return {
        "kind": "crop_change",
        "id": scen_id,
        "title_en": f"Synthetic {scen_id}",
        "title_fr": f"Synthétique {scen_id}",
        "zone_well": zone_well,
        "baseline_crop_class": base_cls,
        "alternative_crop_class": alt_cls,
        "substituted_area_ha": area_ha,
        "period": {"start": "2020-06-01", "end": "2020-09-30"},
        "ranking_metric": metric,
        "assumptions": {
            "water_source_share": ws,
            "return_flow_fraction": rf,
        },
    }


def test_synthetic_crop_scenarios_and_cq16_shacl():
    """All CQ16 acceptance cases, negative controls, clipping, 3 shares, and ranking metrics."""
    t0 = time.perf_counter()
    base_g, fx_store, fx_refs = _build_synthetic_kg()
    onto_net = ontology_network()
    classes = _synthetic_crop_classes()

    with TemporaryDirectory() as tmp:
        run_dir = Path(tmp) / "syn_crop_hgnn"
        run_dir.mkdir()

        K = 12
        weeks = pd.date_range("2018-01-07", "2021-12-26", freq="W-SUN")
        T, N = len(weeks), 2
        codes = ["W0", "W1"]
        facs = ["F0", "F1"]
        train_mask_1d = weeks <= pd.Timestamp("2019-12-31")
        split_1d = np.where(train_mask_1d, "train", "validation")

        # W0 at (2.84, 42.63); W1 ~22 km north (so W1's 3 km zone has 0 irrigation facilities).
        # Both F0 and F1 lie inside W0's 3 km zone!
        syn_wells = pd.DataFrame([
            {"code_bss": "W0", "x": 2.84, "y": 42.63, "cell_id": "C0", "core": True, "group": "Pliocene multilayer"},
            {"code_bss": "W1", "x": 2.84, "y": 42.83, "cell_id": "C0", "core": True, "group": "recent alluvium"},
        ])
        syn_pts = pd.DataFrame([
            {"code_ouvrage": "F0", "longitude": 2.845, "latitude": 42.63, "source": "groundwater"},
            {"code_ouvrage": "F1", "longitude": 2.835, "latitude": 42.63, "source": "groundwater"},
        ])
        # F0 declares 75% of zone irrigation volume, F1 declares 25%.
        # Summer weekly volume: F0 ~ 3,000 m3/wk, F1 ~ 1,000 m3/wk.
        woy = weeks.isocalendar().week.to_numpy(dtype=np.float64)
        season = 1.0 - 0.3 * np.cos(2.0 * np.pi * (woy - 1.0) / 52.0)
        pw_rows = []
        for f_code, base_m3 in (("F0", 2_500.0), ("F1", 833.3333333333334)):
            for wk, s_val in zip(weeks, season):
                pw_rows.append({
                    "code_ouvrage": f_code,
                    "usage": "irrigation",
                    "week": wk,
                    "volume_m3": float(base_m3 * s_val),
                    "imputed": False,
                    "imputation": "",
                })
        syn_pw = pd.DataFrame(pw_rows)

        # Synthetic SAFRAN forcing (hot dry summer so orchard > vine demand strongly).
        phase = 2.0 * np.pi * (woy - 1.0) / 52.0
        etp_1d = 28.0 - 18.0 * np.cos(phase)   # ~46 mm/wk in summer
        rain_1d = 12.0 + 10.0 * np.cos(phase)  # ~2 mm/wk in summer
        syn_forcing = pd.DataFrame({
            "cell_id": "C0",
            "week": weeks,
            "ETP": etp_1d,
            "rain": rain_1d,
        })

        # Clipped crop areas: both W0 and W1 have 100 ha orchard_deciduous (PEC, group 20) and 80 ha vine (VRC, group 21) in 2020.
        syn_areas = pd.DataFrame([
            {"code_bss": "W0", "CODE_CULTU": "PEC", "CODE_GROUP": 20, "ha": 100.0, "rpg_year": 2020},
            {"code_bss": "W0", "CODE_CULTU": "VRC", "CODE_GROUP": 21, "ha": 80.0, "rpg_year": 2020},
            {"code_bss": "W1", "CODE_CULTU": "PEC", "CODE_GROUP": 20, "ha": 100.0, "rpg_year": 2020},
            {"code_bss": "W1", "CODE_CULTU": "VRC", "CODE_GROUP": 21, "ha": 80.0, "rpg_year": 2020},
        ])
        syn_cb = pd.DataFrame([{"week": wk, "basin": "Tet", "volume_m3": 1.0e6} for wk in weeks])
        syn_tables = {
            "wells": syn_wells,
            "pumping_points": syn_pts,
            "pumping_weekly": syn_pw,
            "forcing_weekly": syn_forcing,
            "crop_area_3km": syn_areas,
            "canal_basins_weekly": syn_cb,
        }

        # F0 connects to W0 (pumping, w=0.9), F1 connects to W1 (pumping_unattributed, w=0.6) ->
        # both W0 and W1 respond differently when W0's zone irrigation changes!
        syn_edges = pd.DataFrame([
            {"relation": "pumping", "src_type": "facility", "src": "F0", "dst": "W0", "weight": 0.9},
            {"relation": "pumping_unattributed", "src_type": "facility", "src": "F1", "dst": "W1", "weight": 0.6},
        ])

        mu_vec = np.array([15.0, 22.0], dtype=np.float64)
        sd_vec = np.array([1.2, 0.9], dtype=np.float64)
        panel_rows = []
        for wi, code in enumerate(codes):
            grp = syn_wells.loc[wi, "group"]
            for ti, wk in enumerate(weeks):
                panel_rows.append({
                    "code_bss": code, "week": wk, "split": split_1d[ti], "core": True, "group": grp,
                    "head": float(mu_vec[wi] + 0.5 * sd_vec[wi] * np.sin(2.0 * np.pi * ti / 52.0)),
                    "mu": float(mu_vec[wi]), "sd": float(sd_vec[wi]),
                })
        syn_panel = pd.DataFrame(panel_rows)

        def base_facility_volumes(wks, facilities=None, reconstruction=1, declared_only=False):
            sub = syn_pw
            if facilities is not None:
                sub = sub[sub["code_ouvrage"].isin(facilities)]
            if declared_only:
                sub = sub[~sub["imputed"].astype(bool)]
            cols = list(facilities) if facilities is not None else facs
            return (
                sub.groupby(["week", "code_ouvrage"])["volume_m3"]
                .sum()
                .unstack("code_ouvrage")
                .reindex(index=pd.DatetimeIndex(wks), columns=cols)
                .fillna(0.0)
                / 1e3
            )

        def base_canal_basin_wide(wks, reconstruction, canal_basins_weekly=None, canal_intakes_basin=None):
            return syn_cb.pivot(index="week", columns="basin", values="volume_m3") / 1e6, "basin"

        graph_data = _synthetic_heterodata()

        def syn_prepare(_args, verbose=False):
            tbl = RT.facility_volumes(weeks, facs, reconstruction=1)
            vol = tbl.reindex(index=weeks, columns=facs).fillna(0.0).to_numpy(dtype=float).T
            tbl_d = RT.facility_volumes(weeks, facs, reconstruction=1, declared_only=True)
            vol_d = tbl_d.reindex(index=weeks, columns=facs).fillna(0.0).to_numpy(dtype=float).T
            Wp_gw = RT._matrix(syn_edges, "pumping", codes, facs)
            Wp_un = RT._matrix(syn_edges, "pumping_unattributed", codes, facs)
            rain = np.vstack([rain_1d, rain_1d])
            etp = np.vstack([etp_1d, etp_1d])
            routed = {
                "codes": codes, "weeks": weeks,
                "rain_recharge_local": rain, "ETP_recharge_local": etp,
                "has_recharge_local": np.array([True, True]),
                "rain_recharge_regional": np.zeros((N, T)), "ETP_recharge_regional": np.zeros((N, T)),
                "has_recharge_regional": np.array([False, False]),
                "rain_recharge_leakage": np.zeros((N, T)), "ETP_recharge_leakage": np.zeros((N, T)),
                "has_recharge_leakage": np.array([False, False]),
                "pump_gw": Wp_gw @ vol, "pump_gw_decl": Wp_gw @ vol_d,
                "has_pumping": Wp_gw.sum(axis=1) > 0,
                "pump_un": Wp_un @ vol, "pump_un_decl": Wp_un @ vol_d,
                "has_pumping_unattributed": Wp_un.sum(axis=1) > 0,
                "river": np.zeros((N, T)), "has_river": np.array([False, False]),
                "canal": np.zeros((N, T)), "has_canal": np.array([False, False]),
            }
            data = H.hybrid_arrays(syn_panel, routed, kernel_weeks=K, river_c_wells=(), canal_c_wells=())
            model_kwargs = {
                "group_of": data["group_of"], "n_groups": len(data["groups"]),
                "well_graph_idx": np.arange(N, dtype=np.int64),
                "gain_scale": np.maximum(sd_vec, H.SD_FLOOR),
                "channel_mask": data["channel_mask"],
                "stage": "B", "signs": "gate3", "sign_ref": "gate3", "soft_stresses": None,
                "kernel_weeks": K, "hidden": 8, "heads": 2, "dropout": 0.0, "n_layers": 1,
                "bucket_smooth": 0.0, "residual": "none", "residual_basis": None,
                "residual_bound": None, "train_well_mask": np.ones(N, dtype=bool),
                "encoder": "gnn", "recharge_channels": "three", "recharge_model": "bucket",
                "kernels": "mixture", "canal_sign": "export",
            }
            return {"data": data, "routed": routed, "graph_data": graph_data, "model_kwargs": model_kwargs}

        cfg = {
            "model": "hybrid_gnn_v2", "dataset": "v5", "run": "syn_crop_hgnn",
            "arm": "D", "policy": "main", "regime": "R1", "stage": "B", "signs": "gate3",
            "residual": "none", "pumping_reconstruction": 1, "kernel_weeks": K,
            "epochs": 5, "epochs_b": 2, "hidden": 8, "heads": 2, "dropout": 0.0,
            "n_layers": 1, "seeds": [0, 1], "fingerprint": "syn_crop_fp",
        }
        (run_dir / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        (run_dir / "schema.json").write_text(
            json.dumps({"model": "hybrid_gnn_v2", "weeks": [str(weeks[0].date()), str(weeks[-1].date())]}),
            encoding="utf-8",
        )

        with (
            patch.object(RT, "facility_volumes", base_facility_volumes),
            patch.object(H, "_canal_basin_wide", base_canal_basin_wide),
            patch.object(H, "prepare", syn_prepare),
        ):
            base_prep = syn_prepare(H.args_from_config(cfg))
            X_t = {k: torch.from_numpy(v) for k, v in base_prep["data"]["X"].items()}
            obs_train = torch.from_numpy(train_mask_1d[None, :].repeat(N, 0))
            for s in (0, 1):
                torch.manual_seed(300 + s)
                gen = torch.Generator().manual_seed(300 + s)
                net = H.HybridGNN(graph_data=graph_data, init_sd=0.35, generator=gen, **base_prep["model_kwargs"])
                with torch.no_grad():
                    net.delta.normal_(0.0, 0.15, generator=gen)
                net.eval()
                net.estimate_centres(X_t, obs_train, graph_data)
                pz, _, _ = H.seed_outputs(net, base_prep["data"], graph_data)
                save_seed_model(run_dir, s, net.state_dict(), 0.0, 0, "syn_crop_fp")
                save_seed(run_dir / f"seed_{s}.parquet", pz, codes, weeks.to_numpy(), 0.0, 0, "syn_crop_fp")

            def _run_and_verify(sc_dict, *, ranking="signed_desc", expect_warn=False):
                res = CS.run_crop_scenario(
                    run_dir, sc_dict, target=VAL_WINDOW, ranking=ranking,
                    classes=classes, dataset="v5", baseline_prep=base_prep, tables=syn_tables,
                )
                g_cq, refs = CS.build_cq16_graph(res, store=fx_store)
                ok_full, _, sh_full = CS.validate_cq16_graph(g_cq, context_graph=base_g, full_shapes=True, onto=onto_net)
                assert ok_full and violations(sh_full) == 0, sh_full
                ok_cq, _, sh_cq = CS.validate_cq16_graph(g_cq, store=fx_store, onto=onto_net)
                assert ok_cq and violations(sh_cq) == 0, sh_cq
                if expect_warn:
                    assert CS._warnings_count(sh_cq) > 0, sh_cq
                    assert any("CropChangeScenarioAssumptionsShape" in k for k in sh_cq), sh_cq
                else:
                    assert CS._warnings_count(sh_cq) == 0, sh_cq
                cq = CS.query_cq16(g_cq, refs, base_store=fx_store)
                CS.verify_cq16_matches_pipeline(cq, res, refs)
                return res, g_cq, refs, cq

            # 1a. Substituted area 0 -> zero forcing change & zero head change (<= 1e-9 m).
            res_0, _, _, cq_0 = _run_and_verify(_base_scenario("syn_area0", area_ha=0.0))
            v0 = res_0["variants"][0]
            assert v0["delta_demand_m3"] == 0.0
            assert v0["abstraction_change_potential_m3"] == 0.0
            assert v0["return_flow_change_m3"] == 0.0
            assert float(np.abs(v0["whatif_result"]["weekly"]["delta_head_m"]).max()) <= W.NO_CHANGE_TOL_M
            assert "no forcing change" in cq_0["scenario_rows"][0]["pathwayReport"]

            # 1b. Kc_alt == Kc_base (orchard_deciduous -> orchard_twin) -> zero forcing & zero head change.
            res_kc, _, _, cq_kc = _run_and_verify(
                _base_scenario("syn_same_kc", base_cls="orchard_deciduous", alt_cls="orchard_twin", area_ha=10.0)
            )
            vkc = res_kc["variants"][0]
            assert vkc["delta_demand_m3"] == 0.0
            assert vkc["abstraction_change_potential_m3"] == 0.0
            assert vkc["return_flow_change_m3"] == 0.0
            assert float(np.abs(vkc["whatif_result"]["weekly"]["delta_head_m"]).max()) <= W.NO_CHANGE_TOL_M
            assert "no forcing change" in cq_kc["scenario_rows"][0]["pathwayReport"]

            # 1c. Groundwater share 0 (surface-supplied): ΔA = 0 & zero head change, Δd & ΔR reported.
            res_s0, _, _, cq_s0 = _run_and_verify(_base_scenario("syn_gw0", area_ha=10.0, ws=0.0, rf=0.25))
            vs0 = res_s0["variants"][0]
            assert vs0["delta_demand_m3"] < 0.0
            assert vs0["abstraction_change_potential_m3"] == 0.0
            assert vs0["abstraction_change_applied_m3"] == 0.0
            assert math.isclose(vs0["return_flow_change_m3"], 0.25 * vs0["delta_demand_m3"], abs_tol=1e-9)
            assert vs0["return_flow_note"]["en"] == CS.RETURN_FLOW_NOTE["en"]
            assert float(np.abs(vs0["whatif_result"]["weekly"]["delta_head_m"]).max()) <= W.NO_CHANGE_TOL_M
            assert "surface-supplied" in cq_s0["scenario_rows"][0]["pathwayReport"]

            # 1d. Zone without groundwater irrigation facilities (W1): no groundwater change, reason stated.
            res_nofac, g_nf, _, cq_nf = _run_and_verify(_base_scenario("syn_no_irr_fac", zone_well="W1", area_ha=10.0))
            assert res_nofac["eligibility"]["eligible"] is True
            assert res_nofac["eligibility"]["abstraction_pathway_empty"] is True
            assert "no groundwater irrigation facility" in res_nofac["eligibility"]["reason_en"].lower()
            vnf = res_nofac["variants"][0]
            assert vnf["abstraction_change_routed_requested_m3"] == 0.0
            assert vnf["abstraction_change_applied_m3"] == 0.0
            assert vnf["n_wells_connected"] == 0
            assert float(np.abs(vnf["whatif_result"]["weekly"]["delta_head_m"]).max()) <= W.NO_CHANGE_TOL_M
            assert len(list(g_nf.subjects(RDF.type, L.ScenarioResult))) == 0
            assert cq_nf["by_variant"]["syn_no_irr_fac"]["status"]["resultCount"] == 0

            # 1e. Not enough baseline area (500 ha > 100 ha): ineligible, no ScenarioResult, negative control.
            res_inel, g_inel, refs_inel, cq_inel = _run_and_verify(
                _base_scenario("syn_ineligible", area_ha=500.0)
            )
            assert res_inel["eligibility"]["eligible"] is False
            assert res_inel["variants"][0]["simulated"] is False
            assert len(list(g_inel.subjects(RDF.type, L.ScenarioResult))) == 0
            assert cq_inel["by_variant"]["syn_ineligible"]["status"]["status"] == "not_applicable"
            # Negative control: adding a ScenarioResult by hand for this ineligible zone is rejected!
            g_bad_inel = rdflib.Graph()
            for t in g_inel:
                g_bad_inel.add(t)
            bad_r = d("scenario-result/hand-added-ineligible")
            for p, v in (
                (RDF.type, L.ScenarioResult),
                (L.scenarioOf, refs_inel["scenarios"][0]["scenario"]),
                (PROV.wasGeneratedBy, refs_inel["run"]),
                (L.simulatedAt, fx_refs["w0"]),
                (L.periodStart, Literal("2020-06-01", datatype=XSD.date)),
                (L.periodEnd, Literal("2020-09-30", datatype=XSD.date)),
                (L.headChangeM, Literal(0.05, datatype=XSD.double)),
                (L.headChangeLowM, Literal(0.01, datatype=XSD.double)),
                (L.headChangeHighM, Literal(0.09, datatype=XSD.double)),
                (L.rankingMetric, L.HeadChangeAtWell),
            ):
                g_bad_inel.add((bad_r, p, v))
            ok_bi, _, sh_bi = CS.validate_cq16_graph(g_bad_inel, context_graph=base_g, full_shapes=True, onto=onto_net)
            assert not ok_bi
            assert violations(sh_bi, "ScenarioResultShape", "eligibility is false") > 0, sh_bi

            # 1f. Missing return-flow assumption: SHACL warns, tool writes no ScenarioResult, negative control.
            res_miss, g_miss, refs_miss, cq_miss = _run_and_verify(
                _base_scenario("syn_missing_rf", area_ha=10.0, ws=0.5, rf=None),
                expect_warn=True,
            )
            assert res_miss["missing_assumptions"] == ["ReturnFlowFraction"]
            assert res_miss["variants"][0]["simulated"] is False
            assert len(list(g_miss.subjects(RDF.type, L.ScenarioResult))) == 0
            st_miss = cq_miss["by_variant"]["syn_missing_rf"]["status"]
            assert st_miss["status"] == "unknown" and st_miss["missingAssumptions"] == "ReturnFlowFraction"
            # Negative control: adding a ScenarioResult by hand for this scenario is rejected!
            g_bad_miss = rdflib.Graph()
            for t in g_miss:
                g_bad_miss.add(t)
            bad_rm = d("scenario-result/hand-added-missing-rf")
            for p, v in (
                (RDF.type, L.ScenarioResult),
                (L.scenarioOf, refs_miss["scenarios"][0]["scenario"]),
                (PROV.wasGeneratedBy, refs_miss["run"]),
                (L.simulatedAt, fx_refs["w0"]),
                (L.periodStart, Literal("2020-06-01", datatype=XSD.date)),
                (L.periodEnd, Literal("2020-09-30", datatype=XSD.date)),
                (L.headChangeM, Literal(0.02, datatype=XSD.double)),
                (L.headChangeLowM, Literal(0.01, datatype=XSD.double)),
                (L.headChangeHighM, Literal(0.03, datatype=XSD.double)),
                (L.rankingMetric, L.HeadChangeAtWell),
            ):
                g_bad_miss.add((bad_rm, p, v))
            ok_bm, _, sh_bm = CS.validate_cq16_graph(g_bad_miss, context_graph=base_g, full_shapes=True, onto=onto_net)
            assert not ok_bm
            assert violations(sh_bm, "ScenarioResultShape", "missing a WaterSourceShare or ReturnFlowFraction") > 0, sh_bm

            # 1g. Clipping at 0 reported when large negative ΔA exceeds facility weekly pumping.
            # 90 ha orchard -> vine with gw_share=1.0 requests > 6,000 m3/wk total (> ~4,000 m3/wk F0+F1).
            res_clip, _, _, _ = _run_and_verify(_base_scenario("syn_clip", area_ha=90.0, ws=1.0, rf=0.25))
            vc = res_clip["variants"][0]
            assert vc["clipped_m3"] > 0.0 and vc["n_clipped_cells"] > 0
            assert abs(
                (vc["abstraction_change_routed_requested_m3"] + vc["clipped_m3"]) - vc["abstraction_change_applied_m3"]
            ) <= 1e-6

            # 1h. Three groundwater shares ([0.0, 0.5, 1.0]) + all three ranking metrics + signed vs abs.
            res_3, g_3, refs_3, cq_3 = _run_and_verify(
                _base_scenario("syn_three_shares", area_ha=10.0, ws=[0.0, 0.5, 1.0], rf=0.25, metric="HeadChangePerHectare")
            )
            assert res_3["multi_share"] is True and res_3["shared_ranking_withheld"] is True
            assert len(res_3["variants"]) == 3
            assert len(list(g_3.subjects(RDF.type, L.CropChangeScenario))) == 3
            assert res_3["variants"][0]["n_wells_connected"] == 0
            # Independent within-scenario ranks [1, 2] for gw=0.5 and gw=1.0 (no shared 1..4 ranking).
            for v_idx in (1, 2):
                conn = res_3["variants"][v_idx]["by_well"]
                conn = conn[conn["connected"]]
                assert list(conn["rank"].astype(int)) == [1, 2]
                # HeadChangePerHectare: ranking_score == delta_head_median_m / 10.0
                for row in conn.itertuples(index=False):
                    assert math.isclose(row.ranking_score, row.delta_head_median_m / 10.0, abs_tol=1e-12)

            # Pumping increase (vine -> orchard_deciduous -> negative dh): signed_desc vs abs_desc invert ranks!
            res_inc_s, _, _, _ = _run_and_verify(
                _base_scenario("syn_inc_signed", base_cls="vine", alt_cls="orchard_deciduous", area_ha=10.0, ws=1.0, metric="TotalHeadChange"),
                ranking="signed_desc",
            )
            res_inc_a, _, _, _ = _run_and_verify(
                _base_scenario("syn_inc_abs", base_cls="vine", alt_cls="orchard_deciduous", area_ha=10.0, ws=1.0, metric="TotalHeadChange"),
                ranking="abs_desc",
            )
            order_s = res_inc_s["variants"][0]["by_well"].loc[res_inc_s["variants"][0]["by_well"]["connected"], "code_bss"].tolist()
            order_a = res_inc_a["variants"][0]["by_well"].loc[res_inc_a["variants"][0]["by_well"]["connected"], "code_bss"].tolist()
            assert len(order_s) == 2 and order_s == list(reversed(order_a)), (order_s, order_a)

    print(
        f"  1. synthetic CQ16 suite ({time.perf_counter() - t0:.2f}s): "
        "area=0 & Kc_alt=Kc_base == 0; gw_share=0 ΔA=0 & ΔR separate; no-facility zone empty pathway; "
        "ineligible & missing-RF negative controls caught by pySHACL; "
        f"clipping={vc['clipped_m3']:,.0f} m3; 3 shares (no shared ranking) & all 3 metrics verified"
    )


def test_v5_export_additive_oracle_clipping_and_window_guard():
    """Real v5: Wp @ ΔA_eff matches export edges_D.parquet (unclipped + clipped), empty zone, window guard."""
    t0 = time.perf_counter()
    assert any(s["id"] == EXAMPLE_ID for s in CS.list_crop_scenarios())
    scen = CS.load_crop_scenario(EXAMPLE_ID)
    elig = CS.assess_eligibility(scen, dataset="v5", reconstruction=1)
    dem = CS.compute_demand_change(scen, dataset="v5")
    assert elig["eligible"] is True and not elig["abstraction_pathway_empty"]
    assert elig["n_irrigation_facilities"] > 0 and dem["total_delta_demand_m3"] < 0.0

    edges_d = pd.read_parquet(PROCESSED / "kg" / "export_v5_main" / "edges_D.parquet")
    r_base = H.routed_v5_inputs("D", "main", reconstruction=1)
    codes = r_base["codes"]
    weeks = pd.DatetimeIndex(r_base["weeks"])
    p_start, p_end = pd.Timestamp(scen["period"]["start"]), pd.Timestamp(scen["period"]["end"])
    wk_mask = (weeks >= p_start) & (weeks <= p_end)

    # Check both unclipped (20 ha, gw=0.5) and clipped (500 ha, gw=1.0 -> clips some small facilities at 0).
    max_err = 0.0
    clipped_500 = 0.0
    for label, area_ha, share in (("20ha_gw50", 20.0, 0.5), ("500ha_gw100", 500.0, 1.0)):
        sc_case = dict(scen, substituted_area_ha=area_ha, substituted_area_m2=area_ha * 1e4)
        dem_case = CS.compute_demand_change(sc_case, dataset="v5")
        deltas_m3, _ = CS.build_abstraction_deltas(dem_case, elig, share)
        facs = sorted(deltas_m3.keys())
        wi_scen = {
            "id": f"v5_crop_oracle_{label}",
            "title_en": label, "title_fr": label,
            "assumptions": {"en": ["Oracle check."], "fr": ["Vérification oracle."]},
            "changes": [{"stress": "pumping", "deltas_m3": deltas_m3, "period": dict(scen["period"])}],
        }
        resolved = W.resolve_scenario(wi_scen, dataset="v5", reconstruction=1)
        with W.apply_scenario(wi_scen, resolved=resolved, dataset="v5", reconstruction=1):
            r_scen = H.routed_v5_inputs("D", "main", reconstruction=1)

        vol_base = RT.facility_volumes(weeks, facs, reconstruction=1).reindex(index=weeks, columns=facs).fillna(0.0)
        vol_b_arr = vol_base.to_numpy(dtype=float).T
        dvol_req = np.zeros_like(vol_b_arr)
        wk_pos = {str(w.date()): i for i, w in enumerate(weeks)}
        for fi, fac in enumerate(facs):
            for wk_iso, val_m3 in deltas_m3[fac].items():
                pos = wk_pos.get(wk_iso)
                if pos is not None and wk_mask[pos]:
                    dvol_req[fi, pos] = val_m3 / 1e3
        vol_s_eff = np.maximum(vol_b_arr + dvol_req, 0.0)
        dvol_eff = vol_s_eff - vol_b_arr
        exp_clip = float(((vol_s_eff - (vol_b_arr + dvol_req)) * 1e3).sum())
        assert abs(resolved[0]["clipped_m3"] - exp_clip) <= 1e-6, (label, resolved[0]["clipped_m3"], exp_clip)
        if label == "500ha_gw100":
            assert exp_clip > 0.0
            clipped_500 = exp_clip

        edges_sel = edges_d[edges_d["src"].isin(facs)]
        for name, rel in (("pump_gw", "pumping"), ("pump_un", "pumping_unattributed")):
            Wp = RT._matrix(edges_sel, rel, codes, facs)
            expected = Wp @ dvol_eff
            got = np.nan_to_num(r_scen[name] - r_base[name], nan=0.0)
            err = float(np.abs(got - expected).max())
            max_err = max(max_err, err)
            assert err <= 1e-9, (label, name, err)
            assert float(np.abs(got[:, ~wk_mask]).max()) == 0.0

    # Real v5 zone without groundwater irrigation facilities: 10912X0112/BAR3 (6.9 ha vegetable, 0 irr facilities).
    bar3_scen = CS.validate_crop_scenario({
        "kind": "crop_change",
        "id": "bar3_veg_to_vine",
        "title_en": "BAR3 empty abstraction pathway check",
        "title_fr": "BAR3 vérification voie de prélèvement vide",
        "zone_well": "10912X0112/BAR3",
        "baseline_crop_class": "vegetable",
        "alternative_crop_class": "vine",
        "substituted_area_ha": 5.0,
        "period": {"start": "2020-06-01", "end": "2020-09-30"},
        "ranking_metric": "HeadChangeAtWell",
        "assumptions": {"water_source_share": 0.5, "return_flow_fraction": 0.25},
    })
    elig_bar3 = CS.assess_eligibility(bar3_scen, dataset="v5", reconstruction=1)
    assert elig_bar3["eligible"] is True and elig_bar3["abstraction_pathway_empty"] is True
    assert elig_bar3["n_irrigation_facilities"] == 0

    # Pre-Gate-R3 window guard: refuses target or scenario period past 2022-04-30 (API and CLI).
    try:
        CS.run_crop_scenario(SMOKE_RUN, EXAMPLE_ID, target="2022-06-01:2022-09-30", dataset="v5")
        raise AssertionError("Expected window guard refusal on target past 2022-04-30")
    except ValueError as exc:
        assert "2022-04-30" in str(exc)

    late_scen = dict(scen, period={"start": "2023-06-01", "end": "2023-09-30"})
    try:
        CS.run_crop_scenario(SMOKE_RUN, late_scen, target=VAL_WINDOW, dataset="v5")
        raise AssertionError("Expected window guard refusal on scenario period past 2022-04-30")
    except ValueError as exc:
        assert "2022-04-30" in str(exc)

    try:
        CS.main([str(SMOKE_RUN), EXAMPLE_ID, "--target", "2022-05-01:2022-08-31", "--dataset", "v5"])
        raise AssertionError("Expected CLI window guard refusal")
    except ValueError as exc:
        assert "2022-04-30" in str(exc)

    print(
        f"  2. v5 export Wp @ ΔA oracle & window guard ({time.perf_counter() - t0:.2f}s): "
        f"max_err={max_err:.2e} thousand m3/wk (500 ha clip={clipped_500:,.1f} m3); "
        "10912X0112/BAR3 empty abstraction pathway verified; test windows refused by API & CLI"
    )


def test_smoke_run_example_end_to_end_en_fr_and_cq16_verify():
    """End-to-end example on results/v5/_smoke/hgnn_D (EN & FR), SHACL, bounded CQ16 SPARQL, cache untouched."""
    assert SMOKE_RUN.is_dir(), f"Missing smoke run: {SMOKE_RUN}"
    t0 = time.perf_counter()
    cache_before = _dir_hashes(CACHE_DIR)
    store = CH.cached_store("v5")

    res = CS.run_crop_scenario(SMOKE_RUN, EXAMPLE_ID, target=VAL_WINDOW, dataset="v5")
    elig = res["eligibility"]
    dem = res["demand"]
    var = res["variants"][0]
    assert elig["eligible"] is True and not elig["abstraction_pathway_empty"]
    assert var["simulated"] is True and var["channel_check"]["passed"]
    assert var["n_wells_connected"] >= 1

    # Print zone, facilities, Δd, ΔA, ΔR totals clearly as requested by the brief.
    top_facs = sorted(
        elig["facility_declared_year_m3"].items(), key=lambda kv: (-kv[1], kv[0])
    )[:5]
    print(
        f"     example zone={elig['zone_well']} (cell={dem['cell_id']}, RPG={elig['rpg_editions']}, "
        f"orchard_ha={elig['baseline_area_ha']:.1f} ha); "
        f"facilities={elig['n_irrigation_facilities']} "
        f"(2020 declared={elig['total_declared_irrigation_year_m3']:,.0f} m3; "
        f"top 5: {', '.join(f'{f}={v:,.0f}' for f, v in top_facs)}); "
        f"Δd={var['delta_demand_m3']:+,.1f} m3, ΔA_req={var['abstraction_change_routed_requested_m3']:+,.1f} m3, "
        f"ΔA_applied={var['abstraction_change_applied_m3']:+,.1f} m3 (clipped={var['clipped_m3']:,.1f} m3), "
        f"ΔR={var['return_flow_change_m3']:+,.1f} m3 ({CS.RETURN_FLOW_NOTE['en']})"
    )

    # Build CQ16 Turtle, validate with pySHACL, and verify bounded == full CQ16 SPARQL!
    g_cq, refs = CS.build_cq16_graph(res, store=store)
    conforms, _, sh_res = CS.validate_cq16_graph(g_cq, store=store)
    assert conforms and violations(sh_res) == 0, sh_res

    cq_bounded = CS.query_cq16(g_cq, refs, base_store=store, context="bounded")
    cq_full = CS.query_cq16(g_cq, refs, base_store=store, context="full")
    assert cq_bounded["scenario_rows"] == cq_full["scenario_rows"]
    assert cq_bounded["by_variant"] == cq_full["by_variant"]
    assert cq_bounded["query_store_triples"] < cq_full["query_store_triples"]
    CS.verify_cq16_matches_pipeline(cq_bounded, res, refs)

    # Reports in both EN and FR include return-flow not-simulated label and CQ16 caveat.
    for lang in ("en", "fr"):
        txt = CS.format_report(res, lang=lang)
        assert CS.RETURN_FLOW_NOTE[lang] in txt
        assert CS.CAVEAT[lang] in txt
        assert res["scenario"][f"title_{lang}"] in txt

    # CLI end-to-end in both EN and FR writing .parquet, .json, and .ttl into a temp directory.
    with TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for lang in ("en", "fr"):
            buf = StringIO()
            with redirect_stdout(buf):
                rc = CS.main([
                    str(SMOKE_RUN), EXAMPLE_ID, "--target", VAL_WINDOW,
                    "--lang", lang, "--dataset", "v5", "--out-dir", str(tmp_dir),
                    "--verify-cq16",
                ])
            assert rc == 0, buf.getvalue()
            out_txt = buf.getvalue()
            assert CS.RETURN_FLOW_NOTE[lang] in out_txt
            assert CS.CAVEAT[lang] in out_txt

        pq_p = tmp_dir / f"cropscenario_{EXAMPLE_ID}_2020-06-01_2020-09-30.parquet"
        js_p = tmp_dir / f"cropscenario_{EXAMPLE_ID}_2020-06-01_2020-09-30.json"
        ttl_p = tmp_dir / f"cropscenario_{EXAMPLE_ID}_2020-06-01_2020-09-30.ttl"
        assert pq_p.is_file() and js_p.is_file() and ttl_p.is_file()
        parsed_ttl = rdflib.Graph().parse(ttl_p, format="turtle")
        assert len(parsed_ttl) == len(g_cq)
        meta = json.loads(js_p.read_text(encoding="utf-8"))
        assert meta["validation"]["conforms"] is True and meta["validation"]["violations"] == 0
        assert meta["validation"]["cq16"] is not None

    cache_after = _dir_hashes(CACHE_DIR)
    assert cache_after == cache_before, "results/v5/_cache/ was modified!"

    print(
        f"  3. smoke run {EXAMPLE_ID} ({time.perf_counter() - t0:.2f}s): "
        f"{var['n_wells_connected']} connected wells, ch_err={var['channel_check']['max_abs_err_m']:.2e} m; "
        f"SHACL PASS (0 violations, {len(g_cq)} triples); "
        f"bounded CQ16 ({cq_bounded['query_store_triples']} triples, "
        f"{sum(cq_bounded['timings_ms'].values()):.1f} ms) == full ({cq_full['query_store_triples']} triples); "
        f"CLI EN & FR OK; _cache/ unchanged ({len(cache_after)} files)"
    )


def main():
    started = time.perf_counter()
    test_synthetic_crop_scenarios_and_cq16_shacl()
    test_v5_export_additive_oracle_clipping_and_window_guard()
    test_smoke_run_example_end_to_end_en_fr_and_cq16_verify()
    print(f"\ntest_cropscenario: all checks passed ({time.perf_counter() - started:.1f}s)")


if __name__ == "__main__":
    main()
