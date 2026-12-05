"""Checks for the what-if pumping and canal scenario engine (v5 plan R5.2; CQ16).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_whatif

Why this test exists (docs/v5_plan.md R5.2; docs/competency_questions.md CQ16; T114)
------------------------------------------------------------------------------------
1. Synthetic Hybrid-GNN v2 run (hard monotone pumping signs, 2 seeds, 2 wells, real
   ``routing.facility_volumes`` wrapping):
   - a no-change scenario (factor 1.0) changes no input and no head (<= 1e-9 m);
   - cutting pumping of facilities attributed to well W0 never lowers W0's simulated head in
     any seed and week;
   - well W1 (not connected to those facilities) is reported ``not_connected`` with
     ``"not connected to the changed drivers in this graph"``, ``rank = <NA>``, and head
     change == 0.0 (<= 1e-9 m) in every seed and week;
   - per-channel contribution differences add up to the head change (<= 1e-6 m), including
     when multiple pathways (``pump_gw`` and ``pump_un``) move together.
2. Real v5 export edge check:
   - the routed input change under ``pliocene_dw_cut15`` equals ``Wp @ Delta_vol`` computed
     directly from ``export_v5_main/edges_D.parquet`` for the selected facilities (both total
     and declared-only), and is exactly 0 outside the change period and on all other channels;
   - ``tet_canal_plus20`` scales ``canal`` by +20 % during the change period on the wells with
     ``canal:Tet`` edges in ``edges_D.parquet`` and leaves every other well and week unchanged.
3. Context manager restoration, schema validation, and pre-Gate-R3 window guard:
   - ``apply_scenario`` restores ``routing.facility_volumes``, ``hybrid_gnn._canal_basin_wide``,
     and ``hybrid_gnn._plain_canal_series`` after normal exit and after an exception;
   - windows past ``2022-04-30`` (target or scenario change period) are refused by both the
     Python API and CLI unless ``allow_test_period=True`` / ``--allow-test-period`` is passed.
4. Example scenarios and smoke run end-to-end (``results/v5/_smoke/hgnn_D``, validation window
   ``2020-06-01:2020-09-30``):
   - ``pliocene_dw_cut15`` and ``tet_canal_plus20`` load, validate, and select facilities /
     ``canal:Tet`` on real v5 tables (prints facility count and 2020 declared volume);
   - no-change scenario on the smoke run gives exact 0 change (<= 1e-9 m);
   - both example scenarios run end-to-end in EN and FR via the CLI (writing ``.parquet`` +
     ``.json`` to a temp folder), pass channel additivity (<= 1e-6 m), and leave every file
     in ``results/v5/_cache/`` byte-for-byte unchanged (verified by SHA-256).
"""
from __future__ import annotations

from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import HeteroData

from src.config import DATASET_DIR, PROCESSED, ROOT
from src.explain import whatif as W
from src.models import hybrid_gnn as H
from src.models import routing as RT
from src.models.lstm import save_seed, save_seed_model

SMOKE_RUN = ROOT / "results" / "v5" / "_smoke" / "hgnn_D"
CACHE_DIR = ROOT / "results" / "v5" / "_cache"
VAL_WINDOW = "2020-06-01:2020-09-30"


def _dir_hashes(folder: Path) -> dict[str, tuple[int, str]]:
    """Map relative file path -> (size, sha256) for every file under ``folder``."""
    out: dict[str, tuple[int, str]] = {}
    if not folder.is_dir():
        return out
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            h = hashlib.sha256()
            with p.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            out[str(p.relative_to(folder))] = (p.stat().st_size, h.hexdigest())
    return out


def _synthetic_heterodata() -> HeteroData:
    hd = HeteroData()
    hd["well"].x = torch.tensor([[0.5, -0.2, 1.0, 0.0], [-0.4, 0.8, 0.2, 1.0]], dtype=torch.float32)
    hd["aquifer_unit"].x = torch.tensor([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=torch.float32)
    hd["well", "well_link", "well"].edge_index = torch.tensor([[0, 1], [1, 0]], dtype=torch.long)
    hd["well", "well_link", "well"].edge_attr = torch.tensor([[0.8, 0.1], [0.8, 0.1]], dtype=torch.float32)
    hd["aquifer_unit", "monitors", "well"].edge_index = torch.tensor([[0, 1], [0, 1]], dtype=torch.long)
    hd["aquifer_unit", "monitors", "well"].edge_attr = torch.tensor([[1.0, 0.0], [1.0, 0.0]], dtype=torch.float32)
    return hd


def test_synthetic_monotone_nochange_and_additivity():
    """Synthetic hard-monotone Hybrid-GNN v2 run: no-change == 0, cut never lowers head, unconnected == 0."""
    t0 = time.perf_counter()
    with TemporaryDirectory() as tmp:
        run_dir = Path(tmp) / "syn_hgnn"
        run_dir.mkdir()

        K = 12
        weeks = pd.date_range("2018-01-07", "2021-12-26", freq="W-SUN")
        T, N = len(weeks), 2
        codes = ["W0", "W1"]
        facs = ["F0", "F1", "F2"]
        train_mask_1d = weeks <= pd.Timestamp("2019-12-31")
        split_1d = np.where(train_mask_1d, "train", "validation")

        # Synthetic source tables (W0 at (2.84, 42.63), W1 ~20 km north; F0 & F2 near W0, F1 near W1).
        syn_wells = pd.DataFrame([
            {"code_bss": "W0", "x": 2.84, "y": 42.63, "core": True, "group": "Pliocene multilayer"},
            {"code_bss": "W1", "x": 2.84, "y": 42.83, "core": True, "group": "recent alluvium"},
        ])
        syn_pts = pd.DataFrame([
            {"code_ouvrage": "F0", "longitude": 2.85, "latitude": 42.63, "source": "groundwater"},
            {"code_ouvrage": "F1", "longitude": 2.85, "latitude": 42.83, "source": "groundwater"},
            {"code_ouvrage": "F2", "longitude": 2.845, "latitude": 42.635, "source": "groundwater"},
        ])
        syn_attr = pd.DataFrame([
            {"code_ouvrage": "F0", "unit": "671AA00", "unit_group": "Pliocene multilayer", "confidence": "confident", "rank": 1},
            {"code_ouvrage": "F1", "unit": "718BP02", "unit_group": "recent alluvium", "confidence": "probable", "rank": 1},
            {"code_ouvrage": "F2", "unit": "671AA00", "unit_group": "Pliocene multilayer", "confidence": "possible", "rank": 1},
        ])
        # Weekly volumes in m3 (all declared) for F0, F1, F2; canal volumes for Tet.
        woy = weeks.isocalendar().week.to_numpy(dtype=np.float64)
        season = 1.0 - 0.4 * np.cos(2.0 * np.pi * (woy - 1.0) / 52.0)
        pw_rows = []
        for f_code, use_name, base_m3 in (("F0", "drinking water", 50_000.0), ("F1", "drinking water", 30_000.0), ("F2", "irrigation", 20_000.0)):
            for wk, s_val in zip(weeks, season):
                pw_rows.append({
                    "code_ouvrage": f_code,
                    "usage": use_name,
                    "week": wk,
                    "volume_m3": float(base_m3 * s_val),
                    "imputed": False,
                    "imputation": "",
                })
        syn_pw = pd.DataFrame(pw_rows)
        syn_cb = pd.DataFrame([
            {"week": wk, "basin": "Tet", "volume_m3": float(2.0e6 * s_val)}
            for wk, s_val in zip(weeks, season)
        ])
        syn_tables = {
            "wells": syn_wells,
            "pumping_points": syn_pts,
            "pumping_weekly": syn_pw,
            "pump_unit_attribution": syn_attr,
            "canal_basins_weekly": syn_cb,
        }

        # Synthetic edges: F0 -> W0 (pumping, w=0.8), F2 -> W0 (pumping_unattributed, w=0.6), F1 -> W1 (pumping, w=0.9).
        syn_edges = pd.DataFrame([
            {"relation": "pumping", "src_type": "facility", "src": "F0", "dst": "W0", "weight": 0.8},
            {"relation": "pumping_unattributed", "src_type": "facility", "src": "F2", "dst": "W0", "weight": 0.6},
            {"relation": "pumping", "src_type": "facility", "src": "F1", "dst": "W1", "weight": 0.9},
        ])

        # Synthetic panel matching hybrid_arrays expectations.
        mu_vec = np.array([15.0, 22.0], dtype=np.float64)
        sd_vec = np.array([1.2, 0.9], dtype=np.float64)
        panel_rows = []
        for wi, code in enumerate(codes):
            grp = syn_wells.loc[wi, "group"]
            for ti, wk in enumerate(weeks):
                panel_rows.append({
                    "code_bss": code,
                    "week": wk,
                    "split": split_1d[ti],
                    "core": True,
                    "group": grp,
                    "head": float(mu_vec[wi] + 0.5 * sd_vec[wi] * np.sin(2.0 * np.pi * ti / 52.0)),
                    "mu": float(mu_vec[wi]),
                    "sd": float(sd_vec[wi]),
                })
        syn_panel = pd.DataFrame(panel_rows)

        # Base facility_volumes & canal_basin_wide functions that apply_scenario will wrap!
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
            wide = syn_cb.pivot(index="week", columns="basin", values="volume_m3") / 1e6
            return wide, "basin"

        graph_data = _synthetic_heterodata()

        def syn_prepare(_args, verbose=False):
            # Calls RT.facility_volumes dynamically so apply_scenario wraps it identically to real v5!
            tbl = RT.facility_volumes(weeks, facs, reconstruction=1)
            vol = tbl.reindex(index=weeks, columns=facs).fillna(0.0).to_numpy(dtype=float).T
            tbl_d = RT.facility_volumes(weeks, facs, reconstruction=1, declared_only=True)
            vol_d = tbl_d.reindex(index=weeks, columns=facs).fillna(0.0).to_numpy(dtype=float).T
            Wp_gw = RT._matrix(syn_edges, "pumping", codes, facs)
            Wp_un = RT._matrix(syn_edges, "pumping_unattributed", codes, facs)
            wide_c, _ = H._canal_basin_wide(weeks, 1)
            tet_c = wide_c["Tet"].reindex(weeks).fillna(0.0).to_numpy(dtype=float)

            phase = 2.0 * np.pi * (woy - 1.0) / 52.0
            rain = np.vstack([15.0 + 6.0 * np.cos(phase), 12.0 + 5.0 * np.cos(phase)])
            etp = np.vstack([10.0 - 4.0 * np.cos(phase), 11.0 - 4.0 * np.cos(phase)])
            routed = {
                "codes": codes,
                "weeks": weeks,
                "rain_recharge_local": rain,
                "ETP_recharge_local": etp,
                "has_recharge_local": np.array([True, True]),
                "rain_recharge_regional": np.zeros((N, T)),
                "ETP_recharge_regional": np.zeros((N, T)),
                "has_recharge_regional": np.array([False, False]),
                "rain_recharge_leakage": np.zeros((N, T)),
                "ETP_recharge_leakage": np.zeros((N, T)),
                "has_recharge_leakage": np.array([False, False]),
                "pump_gw": Wp_gw @ vol,
                "pump_gw_decl": Wp_gw @ vol_d,
                "has_pumping": Wp_gw.sum(axis=1) > 0,
                "pump_un": Wp_un @ vol,
                "pump_un_decl": Wp_un @ vol_d,
                "has_pumping_unattributed": Wp_un.sum(axis=1) > 0,
                "river": np.zeros((N, T)),
                "has_river": np.array([False, False]),
                "canal": np.vstack([np.zeros(T), tet_c]),
                "has_canal": np.array([False, True]),
            }
            data = H.hybrid_arrays(syn_panel, routed, kernel_weeks=K, river_c_wells=(), canal_c_wells=("W1",))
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

        cfg = {
            "model": "hybrid_gnn_v2",
            "dataset": "v5",
            "run": "syn_hgnn",
            "arm": "D",
            "policy": "main",
            "regime": "R1",
            "stage": "B",
            "signs": "gate3",
            "residual": "none",
            "pumping_reconstruction": 1,
            "kernel_weeks": K,
            "epochs": 5,
            "epochs_b": 2,
            "lam_shape": 0.1,
            "lam_gain": 0.01,
            "lam_delta": 0.1,
            "hidden": 8,
            "heads": 2,
            "dropout": 0.0,
            "n_layers": 1,
            "seeds": [0, 1],
            "fingerprint": "syn_whatif_fp",
        }
        (run_dir / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")

        with (
            patch.object(RT, "facility_volumes", base_facility_volumes),
            patch.object(H, "_canal_basin_wide", base_canal_basin_wide),
            patch.object(H, "prepare", syn_prepare),
        ):
            base_prep = syn_prepare(H.args_from_config(cfg))
            X_t = {k: torch.from_numpy(v) for k, v in base_prep["data"]["X"].items()}
            obs_train = torch.from_numpy(train_mask_1d[None, :].repeat(N, 0))
            for s in (0, 1):
                torch.manual_seed(200 + s)
                gen = torch.Generator().manual_seed(200 + s)
                net = H.HybridGNN(graph_data=graph_data, init_sd=0.35, generator=gen, **base_prep["model_kwargs"])
                with torch.no_grad():
                    net.delta.normal_(0.0, 0.15, generator=gen)
                net.eval()
                net.estimate_centres(X_t, obs_train, graph_data)
                pz, _, _ = H.seed_outputs(net, base_prep["data"], graph_data)
                save_seed_model(run_dir, s, net.state_dict(), 0.0, 0, "syn_whatif_fp")
                save_seed(run_dir / f"seed_{s}.parquet", pz, codes, weeks.to_numpy(), 0.0, 0, "syn_whatif_fp")

            # 1a. No-change scenario (factor = 1.0): exact 0 input & head change (<= 1e-9 m).
            nochange_scen = {
                "id": "syn_nochange",
                "title_en": "No-change check",
                "title_fr": "Vérification sans changement",
                "assumptions": {"en": ["Factor 1.0 changes nothing."], "fr": ["Facteur 1,0 sans changement."]},
                "changes": [{
                    "stress": "pumping",
                    "selector": {"facilities": ["F0"]},
                    "factor": 1.0,
                    "period": {"start": "2020-06-01", "end": "2020-09-30"},
                }],
            }
            res_nc = W.run_scenario(
                run_dir, nochange_scen, target=VAL_WINDOW, dataset="v5", tables=syn_tables
            )
            max_nc_head = float(np.abs(res_nc["weekly"]["delta_head_m"]).max())
            assert max_nc_head <= W.NO_CHANGE_TOL_M, max_nc_head
            assert res_nc["n_wells_connected"] == 0
            assert (res_nc["by_well"]["status"] == "not_connected").all()
            assert res_nc["by_well"]["rank"].isna().all()
            assert res_nc["by_well"]["delta_pump_gw_thousand_m3_wk"].abs().max() == 0.0

            # 1b. Cut F0 (Pliocene drinking water within 5 km of W0) by 50%:
            #     W0 head NEVER drops in any seed or week; W1 is "not connected" and exactly 0.
            cut_scen = {
                "id": "syn_cut_w0",
                "title_en": "Cut W0 Pliocene DW by 50%",
                "title_fr": "Réduction de 50 % à W0",
                "assumptions": {"en": ["Cut F0 by 50%."], "fr": ["Réduction de 50 % de F0."]},
                "changes": [{
                    "stress": "pumping",
                    "selector": {
                        "use": ["drinking water"],
                        "unit_group": ["Pliocene multilayer"],
                        "confidence": ["confident"],
                        "within_km_of_well": {"well": "W0", "radius_km": 5.0},
                    },
                    "factor": 0.5,
                    "period": {"start": "2020-06-01", "end": "2020-09-30"},
                }],
            }
            res_cut = W.run_scenario(
                run_dir, cut_scen, target=VAL_WINDOW, dataset="v5", tables=syn_tables
            )
            assert res_cut["resolved_changes"][0]["selected_facilities"] == ["F0"]
            assert res_cut["channel_check"]["passed"], res_cut["channel_check"]
            assert res_cut["channel_check"]["max_abs_err_m"] <= W.CHANNEL_SUM_TOL_M

            bw = res_cut["by_well"].set_index("code_bss")
            assert bool(bw.loc["W0", "connected"]) is True
            assert int(bw.loc["W0", "rank"]) == 1
            assert bw.loc["W0", "moved_pathways"] == "pump_gw"
            assert float(bw.loc["W0", "delta_pump_gw_thousand_m3_wk"]) < 0.0
            assert float(bw.loc["W0", "delta_head_median_m"]) > 0.0
            # Hard monotone pumping sign: cutting pumping NEVER lowers W0's head in any seed or week!
            w0_idx = res_cut["weekly"]["codes"].index("W0")
            w1_idx = res_cut["weekly"]["codes"].index("W1")
            min_w0_dh = float(res_cut["weekly"]["delta_head_m"][:, w0_idx, :].min())
            assert min_w0_dh >= -1e-7, f"Monotone pumping violated on W0: min dh={min_w0_dh}"

            # Unconnected well W1: exact 0 in every seed and week, reported "not connected", unranked.
            assert bool(bw.loc["W1", "connected"]) is False
            assert bw.loc["W1", "status"] == "not_connected"
            assert bw.loc["W1", "status_note_en"] == W.NOT_CONNECTED_NOTE["en"]
            assert pd.isna(bw.loc["W1", "rank"])
            max_w1_dh = float(np.abs(res_cut["weekly"]["delta_head_m"][:, w1_idx, :]).max())
            assert max_w1_dh <= W.NO_CHANGE_TOL_M, max_w1_dh

            # 1c. Multi-pathway cut (F0 on pump_gw AND F2 on pump_un): channels still add up <= 1e-6 m.
            both_scen = {
                "id": "syn_cut_both",
                "title_en": "Cut F0 and F2",
                "title_fr": "Réduction F0 et F2",
                "assumptions": {"en": ["Cut both pathways."], "fr": ["Réduction des deux voies."]},
                "changes": [{
                    "stress": "pumping",
                    "selector": {"unit_group": ["Pliocene multilayer"], "within_km_of_well": {"well": "W0", "radius_km": 5.0}},
                    "factor": 0.7,
                    "period": {"start": "2020-06-01", "end": "2020-09-30"},
                }],
            }
            res_both = W.run_scenario(
                run_dir, both_scen, target=VAL_WINDOW, dataset="v5", tables=syn_tables
            )
            assert res_both["resolved_changes"][0]["selected_facilities"] == ["F0", "F2"]
            assert res_both["channel_check"]["passed"], res_both["channel_check"]
            bw_b = res_both["by_well"].set_index("code_bss")
            assert bw_b.loc["W0", "moved_pathways"] == "pump_gw,pump_un"
            assert float(bw_b.loc["W0", "delta_ch_pumping_mean_m"]) > 0.0
            assert float(bw_b.loc["W0", "delta_ch_pumping_unattributed_mean_m"]) > 0.0
            assert float(res_both["weekly"]["delta_head_m"][:, w0_idx, :].min()) >= -1e-7

            # 1d. Additive per-facility, per-week deltas with clipping at 0 m3 reported.
            summer_wks = [
                str(wk.date())
                for wk in weeks
                if pd.Timestamp("2020-06-01") <= wk <= pd.Timestamp("2020-09-30")
            ]
            # F2 summer volume is ~24,000-28,000 m3/wk; subtract 40,000 m3/wk to force clipping at 0.
            f2_base_summer = syn_pw[
                (syn_pw["code_ouvrage"] == "F2")
                & (syn_pw["week"] >= "2020-06-01")
                & (syn_pw["week"] <= "2020-09-30")
            ]["volume_m3"].to_numpy(dtype=float)
            req_f2_per_wk = -40_000.0
            expected_clip_m3 = float(np.maximum(0.0, -(f2_base_summer + req_f2_per_wk)).sum())
            assert expected_clip_m3 > 0.0
            add_scen = {
                "id": "syn_additive_clip",
                "title_en": "Additive pumping cut with zero clipping",
                "title_fr": "Réduction additive avec écrêtage à zéro",
                "assumptions": {"en": ["Additive deltas clipped at 0."], "fr": ["Deltas additifs écrêtés à 0."]},
                "changes": [{
                    "stress": "pumping",
                    "deltas_m3": {
                        "F0": {wk: -10_000.0 for wk in summer_wks},
                        "F2": {wk: req_f2_per_wk for wk in summer_wks},
                    },
                    "period": {"start": "2020-06-01", "end": "2020-09-30"},
                }],
            }
            res_add = W.run_scenario(
                run_dir, add_scen, target=VAL_WINDOW, dataset="v5", tables=syn_tables
            )
            rc_add = res_add["resolved_changes"][0]
            assert rc_add["mode"] == "additive"
            assert abs(rc_add["clipped_m3"] - expected_clip_m3) <= 1e-6, (rc_add["clipped_m3"], expected_clip_m3)
            assert rc_add["n_clipped_cells"] == len(summer_wks)
            assert abs(rc_add["clipped_by_facility"]["F2"] - expected_clip_m3) <= 1e-6
            assert "F0" not in rc_add["clipped_by_facility"]
            assert res_add["channel_check"]["passed"]
            assert float(res_add["by_well"].set_index("code_bss").loc["W0", "delta_head_median_m"]) > 0.0

            # 1e. Ranking option: signed_desc vs abs_desc when W0 has a small rise and W1 has a larger drop.
            rank_scen = {
                "id": "syn_rank_sign_vs_abs",
                "title_en": "Small rise at W0, larger drawdown at W1",
                "title_fr": "Petite hausse à W0, baisse plus forte à W1",
                "assumptions": {"en": ["Opposite-sign changes."], "fr": ["Variations de signes opposés."]},
                "changes": [{
                    "stress": "pumping",
                    "deltas_m3": {
                        "F0": {wk: -2_000.0 for wk in summer_wks},
                        "F1": {wk: +80_000.0 for wk in summer_wks},
                    },
                    "period": {"start": "2020-06-01", "end": "2020-09-30"},
                }],
            }
            res_signed = W.run_scenario(
                run_dir, rank_scen, target=VAL_WINDOW, ranking="signed_desc", dataset="v5", tables=syn_tables
            )
            res_abs = W.run_scenario(
                run_dir, rank_scen, target=VAL_WINDOW, ranking="abs_desc", dataset="v5", tables=syn_tables
            )
            assert res_signed["ranking"] == "signed_desc"
            assert res_signed["ranking_metric"] == "delta_head_median_m_desc"
            assert res_abs["ranking"] == "abs_desc"
            assert res_abs["ranking_metric"] == "abs_delta_head_median_m_desc"
            bw_s = res_signed["by_well"].set_index("code_bss")
            bw_a = res_abs["by_well"].set_index("code_bss")
            assert float(bw_s.loc["W0", "delta_head_median_m"]) > 0.0
            assert float(bw_s.loc["W1", "delta_head_median_m"]) < 0.0
            assert abs(float(bw_s.loc["W1", "delta_head_median_m"])) > abs(float(bw_s.loc["W0", "delta_head_median_m"]))
            assert int(bw_s.loc["W0", "rank"]) == 1 and int(bw_s.loc["W1", "rank"]) == 2
            assert int(bw_a.loc["W1", "rank"]) == 1 and int(bw_a.loc["W0", "rank"]) == 2
            assert "|median head change|" in W.format_report(res_abs, lang="en")
            assert "|variation médiane|" in W.format_report(res_abs, lang="fr")

    print(
        f"  1. synthetic hard-monotone run ({time.perf_counter() - t0:.2f}s): "
        f"no-change max|dh|={max_nc_head:.2e} m; "
        f"W0 cut dHead={float(bw.loc['W0', 'delta_head_median_m']):+.4f} m (min over all seeds/weeks={min_w0_dh:+.2e} m); "
        f"unconnected W1 max|dh|={max_w1_dh:.2e} m; "
        f"additive clip={rc_add['clipped_m3']:,.0f} m3; ranking signed_desc vs abs_desc verified; "
        f"channel additivity max_err={max(res_cut['channel_check']['max_abs_err_m'], res_both['channel_check']['max_abs_err_m'], res_add['channel_check']['max_abs_err_m']):.2e} m"
    )


def test_routed_input_change_matches_export_edges():
    """Real v5 export check: routed input delta equals Wp @ Delta_vol directly from edges_D.parquet."""
    t0 = time.perf_counter()
    edges_d = pd.read_parquet(PROCESSED / "kg" / "export_v5_main" / "edges_D.parquet")

    # 2a. Pumping scenario: pliocene_dw_cut15
    scen_p = W.load_scenario("pliocene_dw_cut15")
    resolved_p = W.resolve_scenario(scen_p, dataset="v5", reconstruction=1)
    sel_fac = resolved_p[0]["selected_facilities"]
    factor = resolved_p[0]["factor"]
    p_start = pd.Timestamp(resolved_p[0]["period"]["start"])
    p_end = pd.Timestamp(resolved_p[0]["period"]["end"])

    r_base = H.routed_v5_inputs("D", "main", reconstruction=1)
    with W.apply_scenario(scen_p, resolved=resolved_p, dataset="v5", reconstruction=1):
        r_scen = H.routed_v5_inputs("D", "main", reconstruction=1)

    codes = r_base["codes"]
    weeks = pd.DatetimeIndex(r_base["weeks"])
    wk_mask = (weeks >= p_start) & (weeks <= p_end)

    # Direct oracle: Wp @ Delta_vol from export edges_D.parquet + RT.facility_volumes for selected facilities.
    vol_base = RT.facility_volumes(weeks, sel_fac, reconstruction=1).reindex(index=weeks, columns=sel_fac).fillna(0.0)
    vol_decl_base = (
        RT.facility_volumes(weeks, sel_fac, reconstruction=1, declared_only=True)
        .reindex(index=weeks, columns=sel_fac)
        .fillna(0.0)
    )
    dvol = np.zeros_like(vol_base.to_numpy(dtype=float).T)
    dvol[:, wk_mask] = (factor - 1.0) * vol_base.to_numpy(dtype=float).T[:, wk_mask]
    dvol_decl = np.zeros_like(vol_decl_base.to_numpy(dtype=float).T)
    dvol_decl[:, wk_mask] = (factor - 1.0) * vol_decl_base.to_numpy(dtype=float).T[:, wk_mask]

    edges_sel = edges_d[edges_d["src"].isin(sel_fac)]
    max_err = 0.0
    for name, rel in (("pump_gw", "pumping"), ("pump_un", "pumping_unattributed")):
        Wp = RT._matrix(edges_sel, rel, codes, sel_fac)
        expected = Wp @ dvol
        got = np.nan_to_num(r_scen[name] - r_base[name], nan=0.0)
        err = float(np.abs(got - expected).max())
        max_err = max(max_err, err)
        assert err <= 1e-9, (name, err)

        expected_decl = Wp @ dvol_decl
        got_decl = np.nan_to_num(r_scen[f"{name}_decl"] - r_base[f"{name}_decl"], nan=0.0)
        err_decl = float(np.abs(got_decl - expected_decl).max())
        max_err = max(max_err, err_decl)
        assert err_decl <= 1e-9, (f"{name}_decl", err_decl)

        # Weeks outside period are strictly unchanged.
        assert float(np.abs(got[:, ~wk_mask]).max()) == 0.0

    # Non-pumping routed series are untouched.
    for key in ("rain_recharge_local", "ETP_recharge_local", "river", "canal"):
        np.testing.assert_array_equal(
            np.nan_to_num(r_scen[key], nan=-999.0),
            np.nan_to_num(r_base[key], nan=-999.0),
        )

    # 2b. Canal scenario: tet_canal_plus20
    scen_c = W.load_scenario("tet_canal_plus20")
    resolved_c = W.resolve_scenario(scen_c, dataset="v5", reconstruction=1)
    c_start = pd.Timestamp(resolved_c[0]["period"]["start"])
    c_end = pd.Timestamp(resolved_c[0]["period"]["end"])
    c_mask = (weeks >= c_start) & (weeks <= c_end)
    with W.apply_scenario(scen_c, resolved=resolved_c, dataset="v5", reconstruction=1):
        r_scen_c = H.routed_v5_inputs("D", "main", reconstruction=1)

    tet_wells = set(edges_d.loc[(edges_d["relation"] == "canal") & (edges_d["src"] == "canal:Tet"), "dst"])
    cb = pd.read_parquet(DATASET_DIR / "canal_basins_weekly.parquet")
    tet_mm3 = (
        cb[cb["basin"] == "Tet"]
        .set_index("week")["volume_m3"]
        .reindex(weeks)
        .fillna(0.0)
        .to_numpy(dtype=float)
        / 1e6
    )
    expected_canal_delta = np.zeros((len(codes), len(weeks)), dtype=float)
    for wi, code in enumerate(codes):
        if code in tet_wells:
            expected_canal_delta[wi, c_mask] = (resolved_c[0]["factor"] - 1.0) * tet_mm3[c_mask]
    got_canal_delta = np.nan_to_num(r_scen_c["canal"] - r_base["canal"], nan=0.0)
    canal_err = float(np.abs(got_canal_delta - expected_canal_delta).max())
    assert canal_err <= 1e-9, canal_err
    assert float(np.abs(got_canal_delta[:, ~c_mask]).max()) == 0.0

    # 2c. Additive pumping deltas on real v5 edges_D.parquet (including zero-clipping on small facility).
    summer_wks = [str(w.date()) for w in weeks[wk_mask]]
    deltas_real = {fac: {wk: -5_000.0 for wk in summer_wks} for fac in sel_fac}
    scen_add = {
        "id": "v5_additive_oracle",
        "title_en": "Additive oracle",
        "title_fr": "Oracle additif",
        "assumptions": {"en": ["Additive test."], "fr": ["Test additif."]},
        "changes": [{
            "stress": "pumping",
            "deltas_m3": deltas_real,
            "period": {"start": "2020-06-01", "end": "2020-09-30"},
        }],
    }
    res_add_v5 = W.resolve_scenario(scen_add, dataset="v5", reconstruction=1)
    with W.apply_scenario(scen_add, resolved=res_add_v5, dataset="v5", reconstruction=1):
        r_scen_add = H.routed_v5_inputs("D", "main", reconstruction=1)

    vol_b_arr = vol_base.to_numpy(dtype=float).T  # (n_fac, T) in thousand m3/wk
    dvol_req = np.zeros_like(vol_b_arr)
    dvol_req[:, wk_mask] = -5.0  # -5,000 m3/wk = -5.0 thousand m3/wk
    vol_s_eff = np.maximum(vol_b_arr + dvol_req, 0.0)
    dvol_eff = vol_s_eff - vol_b_arr
    exp_clip_v5 = float(((vol_s_eff - (vol_b_arr + dvol_req)) * 1e3).sum())
    assert exp_clip_v5 > 0.0 and abs(res_add_v5[0]["clipped_m3"] - exp_clip_v5) <= 1e-6
    add_err = 0.0
    for name, rel in (("pump_gw", "pumping"), ("pump_un", "pumping_unattributed")):
        Wp = RT._matrix(edges_sel, rel, codes, sel_fac)
        expected = Wp @ dvol_eff
        got = np.nan_to_num(r_scen_add[name] - r_base[name], nan=0.0)
        err = float(np.abs(got - expected).max())
        add_err = max(add_err, err)
        assert err <= 1e-9, (name, err)
        assert float(np.abs(got[:, ~wk_mask]).max()) == 0.0

    print(
        f"  2. export Wp @ Delta_vol & canal oracle ({time.perf_counter() - t0:.2f}s): "
        f"pumping max_err={max_err:.2e} thousand m3/wk, additive max_err={add_err:.2e} (clipped={exp_clip_v5:,.0f} m3), "
        f"canal max_err={canal_err:.2e} Mm3/wk ({len(tet_wells)} canal:Tet wells)"
    )


def test_context_manager_restoration_and_window_guard():
    """apply_scenario restores hooks on success & error; schema & Gate-R3 window guards refuse bad calls."""
    t0 = time.perf_counter()
    orig_fv = RT.facility_volumes
    orig_cbw = H._canal_basin_wide
    orig_pcs = H._plain_canal_series

    # Normal exit restores exact function objects.
    with W.apply_scenario("pliocene_dw_cut15", dataset="v5"):
        assert RT.facility_volumes is not orig_fv
        assert H._canal_basin_wide is not orig_cbw
        assert H._plain_canal_series is not orig_pcs
    assert RT.facility_volumes is orig_fv
    assert H._canal_basin_wide is orig_cbw
    assert H._plain_canal_series is orig_pcs

    # Exception inside context still restores exact function objects.
    try:
        with W.apply_scenario("tet_canal_plus20", dataset="v5"):
            assert RT.facility_volumes is not orig_fv
            raise RuntimeError("intentional failure")
    except RuntimeError:
        pass
    else:
        raise AssertionError("RuntimeError was swallowed")
    assert RT.facility_volumes is orig_fv
    assert H._canal_basin_wide is orig_cbw
    assert H._plain_canal_series is orig_pcs

    # Schema validation rejects invalid factors, unknown keys, and bad canal syntax.
    bad_scen = W.load_scenario("tet_canal_plus20")
    bad_scen["changes"][0]["factor"] = -0.1
    for invalid in (
        bad_scen,
        {**W.load_scenario("tet_canal_plus20"), "changes": [{
            "stress": "canal",
            "selector": {"basin": ["Tet"]},  # missing 'canal:' prefix
            "factor": 1.1,
            "period": {"start": "2020-06-01", "end": "2020-09-30"},
        }]},
        {**W.load_scenario("pliocene_dw_cut15"), "changes": [{
            "stress": "pumping",
            "selector": {"bogus_key": ["x"]},
            "factor": 0.9,
            "period": {"start": "2020-06-01", "end": "2020-09-30"},
        }]},
        {**W.load_scenario("pliocene_dw_cut15"), "changes": [{
            "stress": "pumping",
            "selector": {"facilities": ["OPR0000058781"]},
            "factor": 0.9,
            "deltas_m3": {"OPR0000058781": {"2020-06-07": -100.0}},
            "period": {"start": "2020-06-01", "end": "2020-09-30"},
        }]},
        {**W.load_scenario("tet_canal_plus20"), "changes": [{
            "stress": "canal",
            "deltas_m3": {"Tet": {"2020-06-07": -100.0}},
            "period": {"start": "2020-06-01", "end": "2020-09-30"},
        }]},
    ):
        try:
            W.validate_scenario(invalid)
            raise AssertionError(f"Expected validation error for {invalid}")
        except ValueError:
            pass

    # list_scenarios ignores kind == 'crop_change' files in configs/scenarios/.
    listed_ids = {s["id"] for s in W.list_scenarios()}
    assert {"pliocene_dw_cut15", "tet_canal_plus20"}.issubset(listed_ids)
    assert "millas_orchard_to_vine_20ha" not in listed_ids

    # Invalid ranking mode is refused.
    try:
        W.run_scenario(SMOKE_RUN, "pliocene_dw_cut15", target=VAL_WINDOW, ranking="bogus", dataset="v5")
        raise AssertionError("Invalid ranking mode should be refused")
    except ValueError:
        pass

    # Pre-Gate-R3 window rule: target past 2022-04-30 is refused without allow_test_period=True.
    try:
        W.run_scenario(SMOKE_RUN, "pliocene_dw_cut15", target="2022-06-01:2022-09-30", dataset="v5")
        raise AssertionError("Test-period target should be refused without allow_test_period=True")
    except ValueError as exc:
        assert "2022-04-30" in str(exc)

    # Scenario change period past 2022-04-30 is also refused without allow_test_period=True.
    late_scen = W.load_scenario("tet_canal_plus20")
    late_scen["changes"][0]["period"] = {"start": "2023-06-01", "end": "2023-09-30"}
    try:
        W.run_scenario(SMOKE_RUN, late_scen, target=VAL_WINDOW, dataset="v5")
        raise AssertionError("Test-period change should be refused without allow_test_period=True")
    except ValueError as exc:
        assert "2022-04-30" in str(exc)

    # CLI also refuses a test-period window without --allow-test-period.
    try:
        W.main([str(SMOKE_RUN), "pliocene_dw_cut15", "--target", "2022-05-01:2022-08-31", "--dataset", "v5"])
        raise AssertionError("CLI should refuse test-period target without --allow-test-period")
    except ValueError as exc:
        assert "2022-04-30" in str(exc)

    print(
        f"  3. context restoration, schema & window guard ({time.perf_counter() - t0:.2f}s): "
        "hooks restored on success/exception; test windows past 2022-04-30 refused by API and CLI"
    )


def test_smoke_run_example_scenarios_nochange_and_cache_hash():
    """Example scenarios load/validate/select on v5, run on smoke run (EN & FR), cache untouched."""
    assert SMOKE_RUN.is_dir(), f"Missing smoke run: {SMOKE_RUN}"
    t0 = time.perf_counter()
    cache_before = _dir_hashes(CACHE_DIR)

    # 4a. Load, validate, and resolve the two example scenarios on real v5 tables.
    scen_plio = W.load_scenario("pliocene_dw_cut15")
    scen_tet = W.load_scenario("tet_canal_plus20")
    res_plio = W.resolve_scenario(scen_plio, dataset="v5", reconstruction=1)
    res_tet = W.resolve_scenario(scen_tet, dataset="v5", reconstruction=1)

    n_plio_fac = res_plio[0]["n_selected_facilities"]
    plio_decl_yr = res_plio[0]["sum_declared_volume_years_m3"]
    plio_decl_per = res_plio[0]["sum_declared_volume_period_m3"]
    assert n_plio_fac >= 1 and plio_decl_yr > 0.0
    assert res_tet[0]["selected_basins"] == ["Tet"]
    assert res_tet[0]["selected_basin_nodes"] == ["canal:Tet"]
    assert res_tet[0]["sum_volume_period_m3"] > 0.0

    # Prepare baseline once so all three smoke checks reuse it cleanly.
    smoke_cfg = json.loads((SMOKE_RUN / "config.json").read_text(encoding="utf-8"))
    base_prep = H.prepare(H.args_from_config(smoke_cfg), verbose=False)

    # 4b. No-change scenario (factor = 1.0) on smoke run -> exact 0 (<= 1e-9 m).
    nc_scen = W.load_scenario("pliocene_dw_cut15")
    nc_scen["id"] = "pliocene_dw_nochange"
    nc_scen["changes"][0]["factor"] = 1.0
    out_nc = W.run_scenario(
        SMOKE_RUN, nc_scen, target=VAL_WINDOW, dataset="v5", baseline_prep=base_prep
    )
    smoke_nc_max = float(np.abs(out_nc["weekly"]["delta_head_m"]).max())
    assert smoke_nc_max <= W.NO_CHANGE_TOL_M, smoke_nc_max
    assert out_nc["n_wells_connected"] == 0
    assert out_nc["by_well"]["delta_pump_gw_thousand_m3_wk"].abs().max() == 0.0

    # 4c. End-to-end API & CLI runs on smoke run for both example scenarios (EN and FR).
    with TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)

        out_plio = W.run_scenario(
            SMOKE_RUN, scen_plio, target=VAL_WINDOW, dataset="v5", baseline_prep=base_prep
        )
        assert out_plio["channel_check"]["passed"], out_plio["channel_check"]
        assert out_plio["n_wells_connected"] >= 1
        assert out_plio["n_wells_not_connected"] >= 1
        bw_p = out_plio["by_well"]
        unconn_p = bw_p[~bw_p["connected"]]
        assert (unconn_p["status"] == "not_connected").all()
        assert (unconn_p["status_note_en"] == W.NOT_CONNECTED_NOTE["en"]).all()
        assert (unconn_p["status_note_fr"] == W.NOT_CONNECTED_NOTE["fr"]).all()
        assert unconn_p["rank"].isna().all()
        assert float(unconn_p["delta_head_median_m"].abs().max()) == 0.0
        conn_p = bw_p[bw_p["connected"]]
        assert list(conn_p["rank"].astype(int)) == list(range(1, len(conn_p) + 1))

        out_tet = W.run_scenario(
            SMOKE_RUN, scen_tet, target=VAL_WINDOW, dataset="v5", baseline_prep=base_prep
        )
        assert out_tet["channel_check"]["passed"], out_tet["channel_check"]
        assert out_tet["n_wells_connected"] == 4
        assert out_tet["n_wells_not_connected"] == out_tet["n_wells_total"] - 4
        assert (out_tet["by_well"].loc[out_tet["by_well"]["connected"], "moved_pathways"] == "canal").all()

        # Verify write_outputs + format_report in EN and FR, and one real CLI invocation per scenario.
        pq_p, js_p = W.write_outputs(out_plio, out_dir=tmp_dir)
        assert pq_p.name == "whatif_pliocene_dw_cut15_2020-06-01_2020-09-30.parquet"
        assert js_p.name == "whatif_pliocene_dw_cut15_2020-06-01_2020-09-30.json"
        meta_p = json.loads(js_p.read_text(encoding="utf-8"))
        for key in ("scenario", "assumptions", "run", "seeds", "code_version", "caveat", "channel_check"):
            assert key in meta_p, key
        assert meta_p["caveat"]["en"] == W.CAVEAT["en"]
        assert meta_p["caveat"]["fr"] == W.CAVEAT["fr"]
        df_back = pd.read_parquet(pq_p)
        assert len(df_back) == out_plio["n_wells_total"]

        for lang in ("en", "fr"):
            txt_p = W.format_report(out_plio, lang=lang)
            txt_t = W.format_report(out_tet, lang=lang)
            assert W.CAVEAT[lang] in txt_p and W.CAVEAT[lang] in txt_t
            assert scen_plio[f"title_{lang}"] in txt_p
            assert scen_tet[f"title_{lang}"] in txt_t

        # Full CLI smoke check on tet_canal_plus20 (--lang fr, writing to tmp_dir).
        buf = StringIO()
        with redirect_stdout(buf):
            rc = W.main([
                str(SMOKE_RUN),
                "tet_canal_plus20",
                "--target",
                VAL_WINDOW,
                "--lang",
                "fr",
                "--dataset",
                "v5",
                "--out-dir",
                str(tmp_dir),
            ])
        assert rc == 0
        assert W.CAVEAT["fr"] in buf.getvalue()
        assert (tmp_dir / "whatif_tet_canal_plus20_2020-06-01_2020-09-30.parquet").is_file()
        assert (tmp_dir / "whatif_tet_canal_plus20_2020-06-01_2020-09-30.json").is_file()

    # 4d. Cache directory must be completely unchanged.
    cache_after = _dir_hashes(CACHE_DIR)
    assert cache_after == cache_before, "results/v5/_cache/ was modified by a scenario run!"

    print(
        f"  4. smoke run & example scenarios ({time.perf_counter() - t0:.2f}s): "
        f"pliocene_dw_cut15 selects {n_plio_fac} facilities "
        f"(2020 declared volume={plio_decl_yr:,.0f} m3, summer={plio_decl_per:,.0f} m3; "
        f"{out_plio['n_wells_connected']} connected wells, ch_err={out_plio['channel_check']['max_abs_err_m']:.2e} m, "
        f"replay={out_plio['runtime_s']['replay_per_seed_mean']:.2f} s/seed); "
        f"tet_canal_plus20 selects canal:Tet ({out_tet['n_wells_connected']} connected wells, "
        f"ch_err={out_tet['channel_check']['max_abs_err_m']:.2e} m); "
        f"smoke no-change max|dh|={smoke_nc_max:.2e} m; "
        f"results/v5/_cache/ unchanged ({len(cache_after)} files)"
    )


def main():
    started = time.perf_counter()
    test_synthetic_monotone_nochange_and_additivity()
    test_routed_input_change_matches_export_edges()
    test_context_manager_restoration_and_window_guard()
    test_smoke_run_example_scenarios_nochange_and_cache_hash()
    print(f"\ntest_whatif: all checks passed ({time.perf_counter() - started:.1f}s)")


if __name__ == "__main__":
    main()
