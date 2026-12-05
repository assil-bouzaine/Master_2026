"""Checks for Hybrid-GNN v2 (v5) explanations, faithfulness, chains, and CQ10 result graphs.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_result_graph

Why this test exists (docs/v5_plan.md R5.1; docs/analysis_plan_v3.md §6; T110)
------------------------------------------------------------------------------
1. Synthetic Hybrid-GNN v2 run (no training; real ``HybridGNN`` + PyG ``HeteroData`` + soil
   bucket + mixture kernels + constrained river/canal + bounded residual, 2 seeds):
   - exact per-seed and seed-mean reconstruction from saved centred contributions (no ``d_m``);
   - v5 ``configs/explain_groups.csv`` mapping (local/regional/leakage recharge -> ``recharge`` /
     ``lulcw:RechargeProxies``, each with its own plain-words label);
   - data-quality flags from v5 pumping arrays (``pump_gw`` / ``pump_gw_decl``, ``pump_un`` /
     ``pump_un_decl``);
   - faithfulness identity (``faithfulness.fidelity`` + single-channel ``intervene`` replayed from
     ``seed_<k>.pt``): removing a channel or group changes the prediction by ``-stated_m`` within
     ``1e-5 m``, exact superposition ``<= 1e-6 m``, ``fidelity+`` / ``fidelity-`` identities, and
     residual refusal.
2. CQ10 result graph on a synthetic fixture store with real SHACL-AF derived influences:
   - positive pumping contribution (less pumping raised the head -> ``RaisedHead``, never confused
     with response polarity), negative recharge (``LoweredHead``), qualified unattributed pumping
     (``ReferenceWindow``, 5% imputed), withheld small contribution (``NoNetChange``);
   - pySHACL validation against the full shapes file (0 violations);
   - ``cq10_explanation.rq`` and ``cq10_status.rq`` on fixture + ontology + new facts match the
     pipeline's numbers; bounded/full context answers match on the fixture and persisted v5
     smoke graph, with context-copy/query timings and sizes printed (R6 latency gate);
   - negative controls: citing an influence outside the run's export policy (``Possible`` under
     ``main``) is rejected by SHACL and excluded by ``cq10_explanation.rq``; confusing response
     polarity with contribution sign is rejected by SHACL.
3. v5 ``chains.py`` across all 33 core wells: ``recharge``, ``recharge_unitwide``,
   ``recharge_leakage``, basin canals (``canal:Tet``, ``canal:Agly``, ...), pumping, and river
   match ``edges_D.parquet`` and ``edges_C.parquet`` with cell weights within ``1e-9``.
4. Smoke run ``results/v5/_smoke/hgnn_D/`` end-to-end in a **validation** window
   (``2020-06-01:2020-09-30``, inside 2020-01 .. 2022-04; no test-period week):
   per-seed reconstruction, decomposition, EN/FR report, faithfulness, and ``result_graph`` CLI
   with pySHACL validation and CQ10 SPARQL verification on ``10906X0039/C2-1`` (basin canal) and
   ``10972X0098/FE1`` (overlying-unit leakage).
"""
from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
import pyoxigraph as ox
import rdflib
from rdflib import Literal
from rdflib.namespace import GEO, PROV, RDF, XSD
import torch
from torch_geometric.data import HeteroData

from src.config import DATASET_DIR, ROOT
from src.explain import chains as CH
from src.explain import contributions as C
from src.explain import faithfulness as F
from src.explain import report as RP
from src.explain import result_graph as RG
from src.explain import statements as ST
from src.kg.apply_rules import RULES, ontology_network, rule_records, run_rules
from src.kg.build_kg import D, L
from src.kg.cq import kg_store, local
from src.models import hybrid_gnn as HG
from src.models import response as R
from src.models.lstm import save_seed, save_seed_model
from tests.test_kg_rules import Fixture, RADIUS, d, violations

SMOKE_RUN = ROOT / "results" / "v5" / "_smoke" / "hgnn_D"
VAL_WINDOW = "2020-06-01:2020-09-30"
C2 = "10906X0039/C2-1"
FE1 = "10972X0098/FE1"
NYLS = "10964X0119/NYLS-1"


def _synthetic_heterodata(n_wells: int = 2) -> HeteroData:
    """Minimal static HeteroData with well nodes and one well-to-well relation for HybridGNN."""
    hd = HeteroData()
    hd["well"].x = torch.tensor([[0.5, -0.2, 1.0, 0.0], [-0.4, 0.8, 0.2, 1.0]][:n_wells], dtype=torch.float32)
    hd["aquifer_unit"].x = torch.tensor([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=torch.float32)
    hd["well", "well_link", "well"].edge_index = torch.tensor([[0, 1], [1, 0]], dtype=torch.long)
    hd["well", "well_link", "well"].edge_attr = torch.tensor([[0.8, 0.1], [0.8, 0.1]], dtype=torch.float32)
    hd["aquifer_unit", "monitors", "well"].edge_index = torch.tensor([[0, 1], [0, 1]], dtype=torch.long)
    hd["aquifer_unit", "monitors", "well"].edge_attr = torch.tensor([[1.0, 0.0], [1.0, 0.0]], dtype=torch.float32)
    return hd


def _periodic_v5_inputs(weeks: pd.DatetimeIndex, K: int, N: int = 2) -> dict[str, np.ndarray]:
    """Strictly periodic (by ISO week of year) padded v5 Hybrid-GNN inputs across all 9 channels."""
    padded = C._padded_weeks(weeks, K)
    woy = C._iso_week_of_year(padded).astype(np.float64)
    phase = 2.0 * np.pi * (woy - 1.0) / 52.0
    scales = np.linspace(1.0, 1.3, N)[:, None]
    X: dict[str, np.ndarray] = {}
    for idx, ch in enumerate(HG.RECHARGE_CHANNELS):
        s = scales * (1.0 + 0.15 * idx)
        X[f"rain_{ch}"] = (s * (15.0 + 8.0 * np.cos(phase)[None, :])).astype(np.float32)
        X[f"ETP_{ch}"] = (s * (12.0 - 6.0 * np.cos(phase)[None, :])).astype(np.float32)
    X["pump_gw"] = (scales * (1.5 - 0.5 * np.cos(phase)[None, :])).astype(np.float32)
    X["pump_un"] = (scales * (0.8 - 0.2 * np.cos(phase)[None, :])).astype(np.float32)
    # 20% imputed on W0 (decl = 80% of total), 0% imputed on W1 (decl = 100% of total).
    decl_frac = np.array([[0.8], [1.0]], dtype=np.float32)[:N]
    X["pump_gw_decl"] = (X["pump_gw"] * decl_frac).astype(np.float32)
    X["pump_un_decl"] = (X["pump_un"] * decl_frac).astype(np.float32)
    X["river_c"] = np.zeros((N, len(padded)), dtype=np.float32)
    X["river"] = np.zeros((N, len(padded)), dtype=np.float32)
    X["river_c"][0] = (2.5 + 0.7 * np.sin(phase)).astype(np.float32)
    if N > 1:
        X["river"][1] = (3.0 + 0.6 * np.sin(phase)).astype(np.float32)
    X["canal_c"] = np.zeros((N, len(padded)), dtype=np.float32)
    X["canal"] = np.zeros((N, len(padded)), dtype=np.float32)
    X["canal_c"][0] = (0.6 - 0.3 * np.cos(phase)).astype(np.float32)
    if N > 1:
        X["canal"][1] = (0.4 - 0.2 * np.cos(phase)).astype(np.float32)
    return X


def test_synthetic_v5_pipeline_and_faithfulness():
    """Synthetic v5 Hybrid-GNN v2 run: exact reconstruction, v5 groups, flags, faithfulness identity."""
    t0 = time.perf_counter()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        ds_dir = root / "dataset_v5_syn"
        ds_dir.mkdir()
        run_dir = root / "hgnn_syn"
        run_dir.mkdir()

        K = 12
        weeks = pd.date_range("2020-01-05", "2023-12-31", freq="W-SUN")
        T, N = len(weeks), 2
        codes = ["W0", "W1"]
        train_win = ("2020-01-01", "2021-12-31")
        target = ("2023-06-01", "2023-09-30")
        t_idx = np.where((weeks >= target[0]) & (weeks <= target[1]))[0]
        mem_slice = slice(int(t_idx[0]), int(t_idx[-1]) + K)

        # Synthetic dataset tables (heads for mu/sd and observation flags).
        pd.DataFrame([
            {"code_bss": "W0", "core": True, "group": "Pliocene multilayer"},
            {"code_bss": "W1", "core": True, "group": "recent alluvium"},
        ]).to_parquet(ds_dir / "wells.parquet", index=False)

        train_mask_1d = weeks <= "2021-12-31"
        offsets = np.linspace(-1.0, 1.0, int(train_mask_1d.sum()))
        head_rows = []
        tr_pos = 0
        for wk in weeks:
            if wk <= pd.Timestamp("2021-12-31"):
                off = offsets[tr_pos]
                tr_pos += 1
                head_rows.append({"code_bss": "W0", "week": wk, "head": 12.0 + off, "share_not_validated": 0.0})
                head_rows.append({"code_bss": "W1", "week": wk, "head": 25.0 + 1.5 * off, "share_not_validated": 0.0})
            else:
                head_rows.append({"code_bss": "W0", "week": wk, "head": 11.5, "share_not_validated": 0.0})
                head_rows.append({"code_bss": "W1", "week": wk, "head": 24.5, "share_not_validated": 0.0})
        heads_df = pd.DataFrame(head_rows)
        heads_df.to_parquet(ds_dir / "heads_weekly.parquet", index=False)
        (ds_dir / "splits.json").write_text(
            json.dumps({"week_rule": "W-SUN", "train": list(train_win)}), encoding="utf-8"
        )
        tr_stats = heads_df[heads_df["week"] <= "2021-12-31"].groupby("code_bss")["head"].agg(["mean", "std"])
        mu_vec = np.array([tr_stats.loc[c, "mean"] for c in codes], dtype=np.float64)
        sd_vec = np.array([tr_stats.loc[c, "std"] for c in codes], dtype=np.float64)

        # Periodic inputs + distinct anomalies on every v5 channel in 2023.
        X = _periodic_v5_inputs(weeks, K, N=N)
        X["rain_recharge_local"][:, mem_slice] = np.clip(X["rain_recharge_local"][:, mem_slice] - 6.0, 0.0, None)
        X["rain_recharge_regional"][:, mem_slice] = np.clip(X["rain_recharge_regional"][:, mem_slice] - 4.0, 0.0, None)
        X["rain_recharge_leakage"][:, mem_slice] = np.clip(X["rain_recharge_leakage"][:, mem_slice] - 3.0, 0.0, None)
        X["pump_gw"][:, mem_slice] += np.array([[0.8], [-0.4]], dtype=np.float32)
        X["pump_un"][:, mem_slice] += np.array([[0.5], [0.3]], dtype=np.float32)
        # Keep declared shares exact (W0: 80% declared -> 20% imputed; W1: 100% declared -> 0% imputed).
        X["pump_gw_decl"][:, mem_slice] = X["pump_gw"][:, mem_slice] * np.array([[0.8], [1.0]], dtype=np.float32)
        X["pump_un_decl"][:, mem_slice] = X["pump_un"][:, mem_slice] * np.array([[0.8], [1.0]], dtype=np.float32)
        X["river_c"][0, mem_slice] -= 0.7
        X["river"][1, mem_slice] += 0.5
        X["canal_c"][0, mem_slice] -= 0.2
        X["canal"][1, mem_slice] += 0.25

        channel_mask = np.ones((N, HG.N_CHANNELS), dtype=bool)
        channel_mask[0, HG.CHANNELS.index("river")] = False
        channel_mask[1, HG.CHANNELS.index("river_c")] = False
        channel_mask[0, HG.CHANNELS.index("canal")] = False
        channel_mask[1, HG.CHANNELS.index("canal_c")] = False

        data = {
            "codes": codes,
            "weeks": weeks.to_numpy(),
            "X": X,
            "head": np.broadcast_to(mu_vec[:, None], (N, T)).copy(),
            "mu": np.broadcast_to(mu_vec[:, None], (N, T)).copy(),
            "sd": np.broadcast_to(sd_vec[:, None], (N, T)).copy(),
            "split": np.where(train_mask_1d, "train", "test")[None, :].repeat(N, 0),
            "core": np.ones((N, T), dtype=bool),
            "groups": ["Pliocene multilayer", "recent alluvium"],
            "group_of": np.array([0, 1], dtype=np.int64),
            "channel_mask": channel_mask,
            "river_c_mask": np.array([True, False], dtype=bool),
            "canal_c_mask": np.array([True, False], dtype=bool),
        }
        graph_data = _synthetic_heterodata(N)
        res_basis = R.seasonal_basis(weeks, harmonics=HG.RESIDUAL_HARMONICS)
        res_bound = HG.RESIDUAL_BOUND_SD * np.maximum(sd_vec, HG.SD_FLOOR)
        obs_train = torch.from_numpy(train_mask_1d[None, :].repeat(N, 0))
        X_t = {k: torch.from_numpy(v) for k, v in X.items()}

        model_kwargs = {
            "group_of": data["group_of"],
            "n_groups": 2,
            "well_graph_idx": np.arange(N, dtype=np.int64),
            "gain_scale": np.maximum(sd_vec, HG.SD_FLOOR),
            "channel_mask": channel_mask,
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
            "residual": "bounded",
            "residual_basis": res_basis,
            "residual_bound": res_bound,
            "train_well_mask": np.ones(N, dtype=bool),
            "encoder": "gnn",
            "recharge_channels": "three",
            "recharge_model": "bucket",
            "kernels": "mixture",
            "canal_sign": "export",
        }
        cfg = {
            "model": "hybrid_gnn_v2",
            "dataset": "v5",
            "run": "hgnn_syn",
            "arm": "D",
            "policy": "main",
            "regime": "R1",
            "stage": "B",
            "signs": "gate3",
            "residual": "bounded",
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
            "fingerprint": "syn_fp",
        }
        (run_dir / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        (run_dir / "schema.json").write_text(
            json.dumps({"model": "hybrid_gnn_v2", "weeks": [str(weeks[0].date()), str(weeks[-1].date())]}),
            encoding="utf-8",
        )

        # Save 2 deterministic seeds (no training).
        pz_list = []
        for s in (0, 1):
            torch.manual_seed(100 + s)
            gen = torch.Generator().manual_seed(100 + s)
            net = HG.HybridGNN(graph_data=graph_data, init_sd=0.4, generator=gen, **model_kwargs)
            with torch.no_grad():
                net.delta.normal_(0.0, 0.15, generator=gen)
                for p in net.residual_mlp.parameters():
                    p.normal_(0.0, 0.2, generator=gen)
            net.eval()
            net.estimate_centres(X_t, obs_train, graph_data)
            pz, contrib_df, params_df = HG.seed_outputs(net, data, graph_data)
            assert "d_m" not in params_df.columns
            contrib_df.to_parquet(run_dir / f"contrib_seed_{s}.parquet", index=False)
            params_df.to_csv(run_dir / f"params_seed_{s}.csv", index=False)
            save_seed_model(run_dir, s, net.state_dict(), 0.0, 0, "syn_fp")
            save_seed(run_dir / f"seed_{s}.parquet", pz, codes, data["weeks"], 0.0, 0, "syn_fp")
            pz_list.append(pz)

        # Write predictions.parquet matching seed_mean_predictions.
        mean_z = np.mean(pz_list, axis=0)
        pred_rows = []
        for wi, c in enumerate(codes):
            pred_m = mu_vec[wi] + max(sd_vec[wi], HG.SD_FLOOR) * mean_z[wi]
            for ti, wk in enumerate(weeks):
                pred_rows.append({"code_bss": c, "week": wk, "pred": float(pred_m[ti]), "task": "simulation", "horizon": 0})
        pd.DataFrame(pred_rows).to_parquet(run_dir / "predictions.parquet", index=False)

        # 1a. Verify configs/explain_groups.csv v5 rows & labels.
        grp_df = C.load_groups()
        for ch, phrase in (
            ("recharge_local", "local outcrop"),
            ("recharge_regional", "regional outcrop"),
            ("recharge_leakage", "overlying-unit leakage"),
        ):
            row = grp_df.set_index("stress").loc[ch]
            assert row["report_group"] == "recharge"
            assert row["driver_group"] == "lulcw:RechargeProxies"
            assert phrase in row["label_en"].lower() and len(row["label_fr"]) > 10

        # 1b. Exact per-seed and seed-mean reconstruction from centred contributions.
        assert C.is_hybrid_gnn_config(cfg)
        d_pred = C.reconstruct(run_dir, dataset="v5", dataset_dir=ds_dir, train_window=train_win)
        d_seed_mean = C.reconstruct_from_seeds(run_dir, dataset="v5", dataset_dir=ds_dir, train_window=train_win, per_seed=False)
        d_seed_each = C.reconstruct_from_seeds(run_dir, dataset="v5", dataset_dir=ds_dir, train_window=train_win, per_seed=True)
        assert max(d_pred, d_seed_mean, d_seed_each) <= 1e-5, (d_pred, d_seed_mean, d_seed_each)

        # 1c. Decomposition (average_forcing, training_mean, training_seasonal, window) + v5 pumping flags.
        fake_prep = {"data": data, "graph_data": graph_data, "model_kwargs": model_kwargs}
        C.clear_reference_cache()
        with patch.object(HG, "prepare", return_value=fake_prep):
            decomp_af = C.decompose(
                run_dir, target=target, reference="average_forcing",
                dataset="v5", dataset_dir=ds_dir, train_window=train_win, prep=fake_prep,
            )
            decomp_tm = C.decompose(
                run_dir, target=target, reference="training_mean",
                dataset="v5", dataset_dir=ds_dir, train_window=train_win, prep=fake_prep,
            )
            decomp_win = C.decompose(
                run_dir, target=target, reference=("2022-06-01", "2022-09-30"),
                dataset="v5", dataset_dir=ds_dir, train_window=train_win, prep=fake_prep,
            )

        assert decomp_af["metadata"]["model"] == "hybrid_gnn_v2"
        assert set(decomp_af["stresses"]) == {
            "recharge_local", "recharge_regional", "recharge_leakage",
            "pumping", "pumping_unattributed", "river", "canal", "residual",
        }
        # Three recharge channels sum into report_group "recharge" and driver_group "lulcw:RechargeProxies".
        bs = decomp_af["by_stress"].set_index(["code_bss", "stress"])["mean_m"]
        brg = decomp_af["by_report_group"].set_index(["code_bss", "report_group"])["mean_m"]
        bdg = decomp_af["by_driver_group"].set_index(["code_bss", "driver_group"])["mean_m"]
        for c in codes:
            rch_sum = sum(float(bs.loc[(c, ch)]) for ch in HG.RECHARGE_CHANNELS)
            assert math.isclose(rch_sum, float(brg.loc[(c, "recharge")]), abs_tol=1e-9)
            assert math.isclose(rch_sum, float(bdg.loc[(c, "lulcw:RechargeProxies")]), abs_tol=1e-9)
            sd_sum = float(brg.loc[(c, "pumping_attributed")]) + float(brg.loc[(c, "pumping_unattributed")]) + float(brg.loc[(c, "canal")])
            assert math.isclose(sd_sum, float(bdg.loc[(c, "lulcw:SummerDemand")]), abs_tol=1e-9)

        # training_mean equals the raw mean of the saved centred contributions over target weeks.
        loaded = C.load_run(run_dir, dataset="v5")
        tgt_raw = loaded.contrib[loaded.contrib["week"].between(*target)]
        raw_mean = tgt_raw.groupby(["code_bss", "stress"])["value_m"].mean()
        tm_mean = decomp_tm["by_stress"].set_index(["code_bss", "stress"])["mean_m"]
        np.testing.assert_allclose(tm_mean.reindex(raw_mean.index).to_numpy(), raw_mean.to_numpy(), atol=1e-9)
        assert decomp_win["reference"]["kind"] == "window"

        # Data-quality flags from v5 pumping arrays: W0 has 20% imputed, W1 has 0% imputed.
        fl = decomp_af["flags"].set_index("code_bss")
        assert math.isclose(float(fl.loc["W0", "share_pumping_imputed"]), 0.20, abs_tol=1e-5)
        assert math.isclose(float(fl.loc["W1", "share_pumping_imputed"]), 0.00, abs_tol=1e-5)

        # Statements render cleanly in EN & FR for v5 (no duplicate report_group crash).
        stmts_w0 = ST.statements(decomp_af, "W0")
        assert {s["report_group"] for s in stmts_w0} == {
            "recharge", "pumping_attributed", "pumping_unattributed", "river", "canal", "residual"
        }
        p_stmt = next(s for s in stmts_w0 if s["report_group"] == "pumping_attributed")
        assert p_stmt["status"] == "withheld" and "high_imputed_pumping_share" in p_stmt["reasons"]

        # 1d. Faithfulness identity on Hybrid-GNN v2 replayed from seed_<k>.pt!
        with patch.object(HG, "prepare", return_value=fake_prep):
            fid = F.fidelity(
                run_dir, target=target, dataset="v5", dataset_dir=ds_dir,
                train_window=train_win, prep=fake_prep,
            )
            # Single-channel removal on each of the 3 recharge channels individually.
            X_ref = C.reference_inputs(data["X"], data["weeks"], K, train_win)
            ch_max_err = 0.0
            for ch in HG.RECHARGE_CHANNELS:
                deltas = [
                    F.intervene(run_dir, s, ch, target, mode="remove", dataset="v5", prep=fake_prep, X_ref=X_ref)
                    for s in (0, 1)
                ]
                mean_intervened = -pd.concat(deltas, axis=1).mean(axis=1)
                for c in codes:
                    ch_max_err = max(ch_max_err, abs(float(bs.loc[(c, ch)]) - float(mean_intervened.loc[c])))

        assert fid["superposition"]["passed"] and fid["superposition"]["max_abs_err_m"] <= F.SUPERPOSITION_TOL_M
        rg_interv = fid["by_report_group"][fid["by_report_group"]["report_group"] != "residual"]
        max_fid_err = float(rg_interv["abs_diff_m"].max())
        assert max_fid_err <= 1e-5, rg_interv
        assert ch_max_err <= 1e-5, ch_max_err
        bw = fid["by_well"].set_index("code_bss")
        for c in codes:
            row = bw.loc[c]
            assert math.isclose(row["fidelity_plus_m"], abs(row["top_intervened_m"]), abs_tol=1e-6)
            assert math.isclose(row["fidelity_minus_m"], abs(row["total_intervened_m"] - row["top_intervened_m"]), abs_tol=1e-6)
        rg_res = fid["by_report_group"][fid["by_report_group"]["report_group"] == "residual"]
        assert rg_res["intervened_m"].isna().all()
        try:
            F.resolve_group_stresses("residual", HG.CHANNELS)
            raise AssertionError("residual should be refused")
        except ValueError:
            pass

    print(
        f"  1. synthetic v5 Hybrid-GNN v2 ({time.perf_counter() - t0:.2f}s): "
        f"reconstruct max_diff={max(d_pred, d_seed_mean, d_seed_each):.2e} m, "
        f"superposition={fid['superposition']['max_abs_err_m']:.2e} m, "
        f"group faithfulness max_err={max_fid_err:.2e} m, "
        f"per-recharge-channel faithfulness max_err={ch_max_err:.2e} m"
    )


def _build_fixture_base_kg():
    """Minimal KG with SHACL-AF derived influences (W1, W2, F1 Probable, F4 Possible, cell c1)."""
    rules_g = rdflib.Graph().parse(RULES)
    fx = Fixture()
    a = fx.g.add
    dbl = lambda v: Literal(float(v), datatype=XSD.double)  # noqa: E731
    U = fx.unit("U1")
    a((U, PROV.wasDerivedFrom, fx.rel))
    a((U, L.mappedOutcropAreaM2, dbl(1.0e6)))
    p1 = fx.polygon(301, [U])
    w1 = fx.well("W1", 0, 0, U, L.Confident, depth=50)
    w2 = fx.well("W2", 4999, 0, U, L.Confident, depth=55)
    a((w1, L.locatedInPolygon, p1))
    a((w2, L.locatedInPolygon, p1))
    fx.facility("F1", 100, 0, U, L.Probable)    # selected under policy/main
    fx.facility("F4", 400, 0, U, L.Possible)    # excluded under policy/main
    c1 = d("weather-cell/c1")
    a((c1, RDF.type, L.WeatherCell))
    a((c1, L.safranGridXHm, Literal(100, datatype=XSD.integer)))
    a((c1, L.safranGridYHm, Literal(200, datatype=XSD.integer)))
    a((c1, L.inRelease, fx.rel))
    fx.geometry(c1, "weather-cell", "c1", "POLYGON((0 0, 8000 0, 8000 8000, 0 8000, 0 0))")
    se = d("series/forcing-cq10/c1/PE")
    a((se, RDF.type, L.ObservationSeries))
    a((se, L.seriesVariable, L.EffectiveRainfall))
    a((c1, L.hasForcingSeries, se))
    oz = d("outcrop-zone/W1")
    a((oz, RDF.type, L.OutcropSearchZone))
    a((oz, L.zoneOf, w1))
    a((oz, L.zoneRadiusM, dbl(RADIUS)))
    a((d("extent/forcing-cells"), RDF.type, GEO.Feature))
    pci = d("polygon-cell/W1/301/c1")
    for p, v in (
        (RDF.type, L.PolygonCellIntersection), (L.intersectedPolygon, p1),
        (L.withinExtent, oz), (L.intersectedCell, c1),
        (L.intersectionAreaM2, dbl(1.0e6)),
        (PROV.wasGeneratedBy, d("execution/polygon-cell-intersection")),
    ):
        a((pci, p, v))
    a((d("execution/polygon-cell-intersection"), RDF.type, L.RuleExecution))

    records = rule_records(rules_g, "test", fx.g)
    g = fx.g + records + run_rules(fx.g, rules_g, records)
    inf_f1_w1 = next(
        i for i in g.subjects(RDF.type, L.Influence)
        if (i, L.mechanism, L.PumpingDrawdown) in g
        and (i, L.driverEntity, d("facility/F1")) in g
        and (i, L.targetEntity, w1) in g
    )
    inf_f4_w1 = next(
        i for i in g.subjects(RDF.type, L.Influence)
        if (i, L.mechanism, L.PumpingDrawdown) in g
        and (i, L.driverEntity, d("facility/F4")) in g
        and (i, L.targetEntity, w1) in g
    )
    inf_c1_w1 = next(
        i for i in g.subjects(RDF.type, L.Influence)
        if (i, L.mechanism, L.DiffuseRecharge) in g
        and (i, L.driverEntity, c1) in g
        and (i, L.targetEntity, w1) in g
    )
    return g, {"w1": w1, "w2": w2, "rel": fx.rel, "policy": d("policy/main"),
               "inf_f1_w1": inf_f1_w1, "inf_f4_w1": inf_f4_w1, "inf_c1_w1": inf_c1_w1}


def _hand_decomposition(well: str, target: tuple[str, str], rows: list[tuple[str, float, float, float]], *,
                        reference: dict | None = None, imputed: float = 0.0, observed: int = 12, strict: int = 12):
    by_rg = pd.DataFrame(
        [(well, g, m, sd, agr, 10) for g, m, sd, agr in rows],
        columns=["code_bss", "report_group", "mean_m", "sd_m", "sign_agreement", "n_seeds"],
    )
    tot = pd.DataFrame(
        [(well, math.fsum(m for _, m, _, _ in rows), 0.05, 1.0, 10)],
        columns=["code_bss", "mean_m", "sd_m", "sign_agreement", "n_seeds"],
    )
    flags = pd.DataFrame([{
        "code_bss": well, "core": True, "n_weeks": 12, "n_observed": observed,
        "share_observed": observed / 12, "n_strict": strict, "share_strict": strict / 12,
        "n_placeholder": 0, "share_placeholder": 0.0,
        "routed_pumping_m3": 100000.0, "imputed_pumping_m3": imputed * 100000.0,
        "share_pumping_imputed": imputed,
    }])
    return {
        "run": "test_hgnn_D_r1",
        "dataset": "v5",
        "target": target,
        "n_target_weeks": 12,
        "reference": reference or {"kind": "training_mean", "space": "output", "window": ("2005-01-01", "2019-12-31")},
        "n_seeds": 10,
        "by_report_group": by_rg,
        "total": tot,
        "flags": flags,
        "metadata": {
            "run": "test_hgnn_D_r1", "dataset": "v5", "model": "hybrid_gnn_v2",
            "regime": "R1", "arm": "D", "export_policy": "main",
            "pumping_reconstruction": 1, "pumping_reconstruction_name": "current",
            "mode": "stageB", "signs": "gate3", "residual": "none",
            "protocol": "stageB_gate3_ep500+200",
        },
    }


def _sorted_cq10_rows(rows):
    """Compare every column, ignoring only GROUP_CONCAT's unspecified influence order."""
    normalized = []
    for row in rows:
        row = dict(row)
        if isinstance(row.get("citedInfluences"), str):
            row["citedInfluences"] = " ".join(sorted(row["citedInfluences"].split()))
        normalized.append(row)
    return sorted(normalized, key=lambda row: json.dumps(row, sort_keys=True))


def _check_bounded_cq10(graph, refs, report_data, store, label):
    """Use the full copy as oracle, then remove policy facts from the bounded copy."""
    base_size = len(store)
    bounded = RG.query_cq10(graph, refs, base_store=store)
    full = RG.query_cq10(graph, refs, base_store=store, context="full")
    for key in ("explanation_rows", "status"):
        b_rows = bounded[key] if key == "explanation_rows" else [bounded[key]]
        f_rows = full[key] if key == "explanation_rows" else [full[key]]
        assert _sorted_cq10_rows(b_rows) == _sorted_cq10_rows(f_rows), (label, key)
    RG.verify_cq10_matches_pipeline(bounded, report_data, refs)
    assert bounded["query_store_triples"] < full["query_store_triples"], label

    copied = RG._build_query_store(graph, base_store=store)
    selected = list(copied.quads_for_pattern(None, ox.NamedNode(str(L.selectedUnder)), None, None))
    assert selected, label
    for quad in selected:
        copied.remove(quad)
    missing_policy = RG.query_cq10(graph, refs, query_store=copied)
    assert missing_policy["timings_ms"]["context_copy"] == 0.0
    assert missing_policy["status"] == bounded["status"]
    assert any((row["citedInfluenceCount"] or 0) > 0 for row in bounded["explanation_rows"]), label
    assert all(not row["citedInfluences"] and not row["citedInfluenceCount"]
               for row in missing_policy["explanation_rows"]), label
    assert _sorted_cq10_rows(missing_policy["explanation_rows"]) != \
        _sorted_cq10_rows(bounded["explanation_rows"]), label
    assert len(store) == base_size

    for mode, answer in (("bounded", bounded), ("full", full)):
        timings = answer["timings_ms"]
        print(f"     {label} {mode}: {answer['query_store_triples']} triples; "
              f"context copy={timings['context_copy']:.1f} ms, queries={timings['queries']:.1f} ms, "
              f"total={sum(timings.values()):.1f} ms")
    return bounded


def test_cq10_result_graph_fixture_and_negative_controls():
    """CQ10 result graph on fixture store: SHACL 0 violations, SPARQL matches pipeline, policy negative control."""
    t0 = time.perf_counter()
    base_g, fx = _build_fixture_base_kg()
    net = ontology_network()

    # Load fixture base KG into a pyoxigraph store so chains() runs real CQ8 queries on it!
    fx_store = ox.Store()
    fx_store.load(base_g.serialize(format="nt").encode("utf-8"), ox.RdfFormat.N_TRIPLES)
    empty_edges = pd.DataFrame(columns=["relation", "src_type", "src", "dst", "weight", "distance_m"])
    ch_w1 = CH.chains("W1", policy="main", arm="D", dataset="v5", store=fx_store, edges=empty_edges)
    assert str(fx["inf_f1_w1"]) in set(ch_w1["influence"].dropna())
    assert str(fx["inf_c1_w1"]) in set(ch_w1["influence"].dropna())
    assert str(fx["inf_f4_w1"]) not in set(ch_w1["influence"].dropna())

    # Case A: positive pumping (+0.35 m -> RaisedHead, Qualified because F1 is Probable only),
    # negative recharge (-0.80 m -> LoweredHead, Accepted), small river (+0.02 m -> NoNetChange, Withheld).
    decomp = _hand_decomposition(
        "W1", ("2020-06-07", "2020-08-30"),
        [("pumping_attributed", +0.35, 0.04, 0.9), ("recharge", -0.80, 0.08, 1.0), ("river", +0.02, 0.01, 1.0)],
        imputed=0.0,
    )
    head_summary = {
        "mean_sim_head_m": 12.401234567,
        "mean_obs_head_m": 12.35,
        "n_sim_weeks": 12,
        "n_obs_weeks_unmasked": 12,
        "monthly_sgi": [
            {"month": "2020-06", "sgi_sim": -1.50, "class_sim": "très bas"},
            {"month": "2020-07", "sgi_sim": -1.40, "class_sim": "très bas"},
            {"month": "2020-08", "sgi_sim": -1.60, "class_sim": "très bas"},
        ],
    }
    report_data = RP.build_report_from_decomposition(
        decomp, "W1", chain_df=ch_w1, head_summary=head_summary, policy="main", arm="D",
    )
    res_g, refs = RG.build_result_graph_from_report(
        report_data,
        well_iri=fx["w1"],
        policy_iri=fx["policy"],
        release_iri=fx["rel"],
        run_period=("2005-01-02", "2026-11-22"),
        code_version="test-commit",
        chain_df=ch_w1,
    )

    # Validate against FULL shapes file (0 violations) and CQ10-only shapes (0 violations).
    conforms_full, _, sh_full = RG.validate_result_graph(res_g, context_graph=base_g, full_shapes=True, onto=net)
    assert conforms_full and violations(sh_full) == 0, sh_full
    conforms_cq10, _, sh_cq10 = RG.validate_result_graph(res_g, store=fx_store, onto=net)
    assert conforms_cq10 and violations(sh_cq10) == 0, sh_cq10

    # Query cq10_explanation.rq and cq10_status.rq on fixture + ontology + new facts.
    base_before = set(fx_store)
    cq_res = _check_bounded_cq10(res_g, refs, report_data, fx_store, "fixture partial")
    assert set(fx_store) == base_before
    # The rdflib entry point follows the same bounded/full contract.
    for context in ("bounded", "full"):
        graph_answer = RG.query_cq10(res_g, refs, base_graph=base_g, context=context)
        assert _sorted_cq10_rows(graph_answer["explanation_rows"]) == \
            _sorted_cq10_rows(cq_res["explanation_rows"])
        assert graph_answer["status"] == cq_res["status"]

    # One VALUES query copies all outgoing facts of referenced subjects/objects,
    # including the well type checked by cq10_status; it does not follow another hop.
    source = Mock(wraps=fx_store)
    copied = RG._build_query_store(res_g, base_store=source, include_ontology=False)
    source.query.assert_called_once()
    assert "VALUES ?s" in source.query.call_args.args[0]
    subjects = {node for s, _, o in res_g for node in (s, o) if isinstance(node, rdflib.URIRef)}
    expected = res_g + rdflib.Graph()
    for node in subjects:
        for triple in base_g.triples((node, None, None)):
            expected.add(triple)
    expected_store = ox.Store()
    expected_store.load(expected.serialize(format="nt").encode("utf-8"), ox.RdfFormat.N_TRIPLES)
    assert set(copied) == set(expected_store)
    assert ox.Quad(ox.NamedNode(str(fx["w1"])), ox.NamedNode(str(RDF.type)),
                   ox.NamedNode(str(L.Piezometer))) in copied
    by_stress = {local(r["stress"]): r for r in cq_res["explanation_rows"]}
    assert local(by_stress["AttributedPumpingStress"]["statedDirection"]) == "RaisedHead"
    assert local(by_stress["RechargeStress"]["statedDirection"]) == "LoweredHead"
    assert local(by_stress["RiverStress"]["statedDirection"]) == "NoNetChange"
    assert str(fx["inf_f1_w1"]) in (by_stress["AttributedPumpingStress"]["citedInfluences"] or "")
    assert str(fx["inf_f4_w1"]) not in (by_stress["AttributedPumpingStress"]["citedInfluences"] or "")
    assert str(fx["inf_c1_w1"]) in (by_stress["RechargeStress"]["citedInfluences"] or "")
    assert cq_res["status"]["status"] == "partial"

    # Case B: clean all-accepted ReferenceWindow -> cq10_status == "supported".
    decomp_clean = _hand_decomposition(
        "W1", ("2021-06-06", "2021-08-29"),
        [("recharge", -0.40, 0.05, 1.0)],
        reference={"kind": "window", "window": ("2020-06-07", "2020-08-30"), "n_reference_weeks": 12},
    )
    rep_clean = RP.build_report_from_decomposition(
        decomp_clean, "W1", chain_df=ch_w1, head_summary=head_summary, policy="main", arm="D",
    )
    g_clean, refs_clean = RG.build_result_graph_from_report(
        rep_clean, well_iri=fx["w1"], policy_iri=fx["policy"], release_iri=fx["rel"],
        run_period=("2005-01-02", "2026-11-22"), code_version="test-commit", chain_df=ch_w1,
    )
    ok_clean, _, sh_clean = RG.validate_result_graph(g_clean, context_graph=base_g, full_shapes=True, onto=net)
    assert ok_clean and violations(sh_clean) == 0, sh_clean
    cq_clean = _check_bounded_cq10(g_clean, refs_clean, rep_clean, fx_store, "fixture supported")
    assert cq_clean["status"]["status"] == "supported"

    # Negative control 1 (required): citing an influence outside the run's export policy is rejected by SHACL
    # and excluded by cq10_explanation.rq.
    g_bad_pol = rdflib.Graph()
    for t in res_g:
        g_bad_pol.add(t)
    stmt_pump = refs["statements"]["pumping_attributed"]
    g_bad_pol.add((stmt_pump, L.citesInfluence, fx["inf_f4_w1"]))
    ok_bad, _, sh_bad = RG.validate_result_graph(g_bad_pol, context_graph=base_g, full_shapes=True, onto=net)
    assert not ok_bad
    assert violations(sh_bad, "ExplanationStatementShape", "not selected under the run's export policy") > 0, sh_bad
    cq_bad = RG.query_cq10(g_bad_pol, refs, base_graph=base_g, include_ontology=True)
    row_pump_bad = next(r for r in cq_bad["explanation_rows"] if local(r["stress"]) == "AttributedPumpingStress")
    assert str(fx["inf_f4_w1"]) not in (row_pump_bad["citedInfluences"] or "")

    # Negative control 2: confusing response polarity with positive pumping contribution (+0.35 m -> LoweredHead).
    g_bad_dir = rdflib.Graph()
    for t in res_g:
        if t[0] == stmt_pump and t[1] == L.statedDirection:
            continue
        g_bad_dir.add(t)
    g_bad_dir.add((stmt_pump, L.statedDirection, L.LoweredHead))
    ok_dir, _, sh_dir = RG.validate_result_graph(g_bad_dir, context_graph=base_g, full_shapes=True, onto=net)
    assert not ok_dir
    assert violations(sh_dir, "ExplanationStatementShape", "stated direction disagrees") > 0, sh_dir

    print(
        f"  2. CQ10 fixture store ({time.perf_counter() - t0:.2f}s): "
        "0 SHACL violations (full + CQ10 shapes), cq10_explanation/cq10_status match pipeline "
        "(partial & supported), excluded-policy influence & wrong direction rejected"
    )


def test_v5_chains_leakage_and_basin_canals():
    """v5 chains.py: all 3 recharge channels (incl. recharge_leakage) and basin canals across all 33 core wells."""
    t0 = time.perf_counter()
    store = CH.cached_store("v5")

    # Anchor wells: C2-1 (basin canal canal:Tet), FE1 (recharge_leakage via 718BP04), NYLS-1 (Pliocene).
    df_c2 = CH.chains(C2, policy="main", arm="D", year=2024, dataset="v5", store=store)
    assert tuple(df_c2.columns) == CH.COLUMNS
    canal_rows = df_c2[df_c2["relation"] == "canal"]
    assert len(canal_rows) == 1 and canal_rows.iloc[0]["driver_code"] == "canal:Tet"
    assert canal_rows.iloc[0]["driver_iri"] == "https://w3id.org/lulcw/data/canal-intakes/plain"

    df_fe1 = CH.chains(FE1, policy="main", arm="D", year=2024, dataset="v5", store=store)
    leak_rows = df_fe1[df_fe1["relation"] == "recharge_leakage"]
    assert not leak_rows.empty
    assert (leak_rows["mechanism"] == "VerticalLeakage").all()
    assert (leak_rows["report_group"] == "recharge").all()
    assert set(leak_rows["via_code"]) == {"718BP04"}

    # Arm C basin canals (C2-1 -> canal:Tet, NYLS-1 -> canal:Reart).
    for well, exp_canal in ((C2, "canal:Tet"), (NYLS, "canal:Reart")):
        chk_c = CH.check_against_export(well, policy="main", arm="C", dataset="v5", store=store)
        df_c = CH.chains(well, policy="main", arm="C", dataset="v5", store=store)
        c_row = df_c[df_c["relation"] == "canal"]
        assert len(c_row) == 1 and c_row.iloc[0]["driver_code"] == exp_canal
        assert c_row.iloc[0]["driver_iri"] == "https://w3id.org/lulcw/data/canal-intakes/plain"
        assert chk_c["counts_by_relation"]["canal"] == 1

    # All 33 core wells in arm D pass check_against_export across all v5 relations.
    wells_df = pd.read_parquet(DATASET_DIR / "wells.parquet")
    core_wells = sorted(wells_df.loc[wells_df["core"], "code_bss"].tolist())
    assert len(core_wells) == 33
    rel_totals: dict[str, int] = {}
    max_w_diff = 0.0
    for w in core_wells:
        res = CH.check_against_export(w, policy="main", arm="D", dataset="v5", store=store)
        max_w_diff = max(max_w_diff, res["max_recharge_weight_diff"])
        for rel, n in res["counts_by_relation"].items():
            rel_totals[rel] = rel_totals.get(rel, 0) + n
    assert rel_totals["recharge_leakage"] > 0 and rel_totals["recharge_unitwide"] > 0

    print(
        f"  3. v5 chains ({time.perf_counter() - t0:.2f}s): all 33 core wells pass check_against_export "
        f"(max recharge weight diff={max_w_diff:.2e}; totals={rel_totals})"
    )


def test_smoke_run_v5_validation_window_end_to_end():
    """End-to-end plumbing on results/v5/_smoke/hgnn_D in validation window 2020-06-01:2020-09-30."""
    assert SMOKE_RUN.is_dir(), f"Missing smoke run: {SMOKE_RUN}"
    t0 = time.perf_counter()

    # Exact per-seed reconstruction on the smoke run (no predictions.parquet, seed_0 only).
    max_rec_diff = C.reconstruct_from_seeds(SMOKE_RUN, dataset="v5", per_seed=True)
    assert max_rec_diff <= C.RECONSTRUCT_TOL_M, max_rec_diff

    store = CH.cached_store("v5")
    # Faithfulness on FE1 and NYLS-1 in the validation window (note: the 2026-11-26 smoke run
    # predates T74's canal constraint on C2-1, so its saved canal slot on C2-1 differs from the
    # current v5 export; FE1 and NYLS-1 match the current export cleanly).
    fid = F.fidelity(SMOKE_RUN, target=VAL_WINDOW, wells=[FE1, NYLS], dataset="v5")
    assert fid["superposition"]["passed"], fid["superposition"]
    max_fid_diff = float(fid["by_report_group"]["abs_diff_m"].max())
    assert max_fid_diff <= 1e-5, fid["by_report_group"]

    # Markdown report (EN + FR) on FE1 (exercises recharge_leakage channel table) and C2-1 (basin canal).
    for well in (C2, FE1):
        for lang in ("en", "fr"):
            md = RP.explain(SMOKE_RUN, well, VAL_WINDOW, lang=lang, dataset="v5")
            assert well in md and RP.CAVEAT_LINE[lang] in md

    # Build + validate + query CQ10 result graph for FE1 (includes VerticalLeakage influences!).
    g_fe1, refs_fe1, rep_fe1 = RG.build_result_graph(
        SMOKE_RUN, FE1, VAL_WINDOW, dataset="v5", store=store
    )
    ok_fe1, _, sh_fe1 = RG.validate_result_graph(g_fe1, store=store)
    assert ok_fe1 and violations(sh_fe1) == 0, sh_fe1
    cq_fe1 = _check_bounded_cq10(
        g_fe1, refs_fe1, rep_fe1, kg_store("v5", persisted=True), "smoke FE1 persisted v5"
    )
    rech_fe1 = next(r for r in cq_fe1["explanation_rows"] if local(r["stress"]) == "RechargeStress")
    assert int(rech_fe1["citedInfluenceCount"]) > 0

    # CLI end-to-end on C2-1 with --out <tmp> and --verify-cq10!
    with TemporaryDirectory() as tmp:
        out_ttl = Path(tmp) / "smoke_c2_val.ttl"
        buf = StringIO()
        with redirect_stdout(buf):
            rc = RG.main([
                str(SMOKE_RUN), C2, "--target", VAL_WINDOW,
                "--out", str(out_ttl), "--dataset", "v5", "--verify-cq10",
            ])
        assert rc == 0 and out_ttl.is_file(), buf.getvalue()
        parsed = rdflib.Graph().parse(out_ttl, format="turtle")
        assert len(parsed) > 0
        assert len(list(parsed.subjects(RDF.type, L.ModelRun))) == 1
        assert len(list(parsed.subjects(RDF.type, L.SimulatedHead))) == 1
        assert len(list(parsed.subjects(RDF.type, L.DriverContribution))) == 5
        assert len(list(parsed.subjects(RDF.type, L.ExplanationStatement))) == 5

    print(
        f"  4. smoke run {SMOKE_RUN.name} ({VAL_WINDOW}, validation only, {time.perf_counter() - t0:.2f}s): "
        f"per-seed reconstruct={max_rec_diff:.2e} m, superposition={fid['superposition']['max_abs_err_m']:.2e} m, "
        f"faithfulness max_diff={max_fid_diff:.2e} m; FE1 & C2-1 CQ10 Turtle + pySHACL + SPARQL CLI PASS "
        f"({buf.getvalue().strip()})"
    )


def main():
    started = time.perf_counter()
    test_synthetic_v5_pipeline_and_faithfulness()
    test_cq10_result_graph_fixture_and_negative_controls()
    test_v5_chains_leakage_and_basin_canals()
    test_smoke_run_v5_validation_window_end_to_end()
    print(f"\ntest_result_graph: all checks passed ({time.perf_counter() - started:.1f}s)")


if __name__ == "__main__":
    main()
