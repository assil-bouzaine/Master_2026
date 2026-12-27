"""Checks of the R7.1 post-freeze extension and scorer (docs/analysis_plan_v3.md §9 item 13).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_post_freeze

No network access and no real post-freeze observations are used. Covers:
1. Part A (`PFE_DATASET_DIR`): absolute, relative and unset overrides in a clean subprocess,
   verifying `src.config.DATASET_DIR`, `src.explain.contributions._dataset_dir`, `evaluate.DS`,
   `load.DS`, `pumping.DS` and `placeholders.OUT`.
2. Part B (`src.ingest.safran --snapshot DAY`): writes into `snapshots/DAY/` with `latest`
   merged, logs server dates in sidecar JSON, is resumable without extra downloads, and never
   touches base `sim2_66_*.parquet` files; `build.safran_files` overrides snapshot years cleanly.
3. Part C (`src.dataset.post_freeze`): candidate config differs from base only in the three
   snapshot keys; `--dry-run` writes nothing; synthetic merge keeps every frozen table whole up to
   its own frozen last week (including trailing weeks past `meta['last_week']`), appends candidate's
   later complete-forcing weeks with zero duplicates and base entities only, and records
   `frozen_last_weeks` in `meta.json['post_freeze']`.
4. Part D (`src.analysis.post_freeze`): refuses without `--confirmed`, enforces >= 4 window
   weeks and >= half-observed qualifying core wells (excluding placeholders), matches
   `src.models.naive.climatology` (training weeks only, circularly smoothed over 5 weeks, verified
   against `results/v5/naive_climatology`), RMSE, bias, skill, NSE, SGI agreement and
   `arms_report` cluster-bootstrap log(RMSE) comparisons, and renders the descriptive report.
5. Seasonal drinking water (`src.dataset.pumping.seasonal_drinking_water`): byte-for-byte
   unchanged on frozen `dataset_v5` and `dataset_v4` (no `post_freeze` record); with a
   `post_freeze` record, freezes `annual` and `tot` denominators at each table's frozen last week
   so frozen rows never shift while later rows use those frozen denominators (and new calendar
   years use their own sums).
6. Real-data integration check (no network): builds synthetic post-freeze extensions of copies of
   `dataset_v5` and `dataset_v4` through `merge_post_freeze` (+4 weeks after 2026-11-22), shows
   `p5_M2_D_r1` seed 0 and `p4_B2_D_r1` seed 0 FAIL replay integrity (> 1e-4 m) without Fix 1
   and PASS (<= 1e-4 m) with Fix 1, leaving `results/v4/` and `results/v5/` unchanged.
"""
from __future__ import annotations

import datetime as dt
import gzip
import io
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.analysis import arms_report as AR
from src.analysis import hydro_errors as HE
from src.analysis import post_freeze as PF_SCORE
from src.config import PROCESSED, ROOT
from src.dataset import build as B
from src.dataset import post_freeze as PF_BUILD
from src.dataset import pumping as PUMP
from src.ingest import safran as SAF
from src.models.naive import climatology as naive_climatology


# ---------------------------------------------------------------------------
# 1. Part A: PFE_DATASET_DIR override
# ---------------------------------------------------------------------------

def test_config_override():
    with tempfile.TemporaryDirectory(prefix="pfe_test_cfg_") as tmp:
        tiny = Path(tmp) / "tiny_v5"
        tiny.mkdir()
        (tiny / "meta.json").write_text(json.dumps({"version": "v5", "last_week": "2026-11-22"}))

        code = (
            "import json; "
            "import src.config as C; "
            "import src.explain.contributions as EC; "
            "import src.models.evaluate as E; "
            "import src.dataset.load as L; "
            "import src.dataset.pumping as P; "
            "import src.dataset.placeholders as PH; "
            "print(json.dumps({"
            "'dataset': C.DATASET, "
            "'dataset_dir': str(C.DATASET_DIR), "
            "'contrib_dir': str(EC._dataset_dir()), "
            "'eval_ds': str(E.DS), "
            "'load_ds': str(L.DS), "
            "'pump_ds': str(P.DS), "
            "'ph_out': str(PH.OUT)"
            "}))"
        )

        # Absolute PFE_DATASET_DIR
        env = os.environ.copy()
        env["PFE_DATASET"] = "v5"
        env["PFE_DATASET_DIR"] = str(tiny)
        out = subprocess.check_output([sys.executable, "-c", code], cwd=ROOT, env=env, text=True)
        got = json.loads(out)
        assert got["dataset"] == "v5", got
        for key in ("dataset_dir", "contrib_dir", "eval_ds", "load_ds", "pump_ds"):
            assert Path(got[key]) == tiny, (key, got[key], tiny)
        assert Path(got["ph_out"]) == tiny / "placeholder_weeks.parquet", got["ph_out"]

        # Relative PFE_DATASET_DIR (relative to repo ROOT)
        env["PFE_DATASET_DIR"] = "data/processed/dataset_v5_post_synthetic"
        out_rel = subprocess.check_output([sys.executable, "-c", code], cwd=ROOT, env=env, text=True)
        got_rel = json.loads(out_rel)
        expected_rel = ROOT / "data/processed/dataset_v5_post_synthetic"
        assert got_rel["dataset"] == "v5"
        assert Path(got_rel["dataset_dir"]) == expected_rel
        assert Path(got_rel["contrib_dir"]) == expected_rel

        # Unset PFE_DATASET_DIR -> default PROCESSED / "dataset_v5"
        env.pop("PFE_DATASET_DIR", None)
        out_def = subprocess.check_output([sys.executable, "-c", code], cwd=ROOT, env=env, text=True)
        got_def = json.loads(out_def)
        assert Path(got_def["dataset_dir"]) == PROCESSED / "dataset_v5"
        assert Path(got_def["contrib_dir"]) == PROCESSED / "dataset_v5"

    print("  1. Part A (PFE_DATASET_DIR): absolute, relative and unset overrides reach config, "
          "contributions, evaluate, load, pumping and placeholders")


# ---------------------------------------------------------------------------
# 2. Part B: SAFRAN snapshot paths & resumability (fake session, no network)
# ---------------------------------------------------------------------------

def _make_sim2_gz_bytes(rows: list[dict]) -> bytes:
    df = pd.DataFrame(rows)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
        gz.write(df.to_csv(sep=";", index=False).encode("utf-8"))
    return buf.getvalue()


class _FakeResponse:
    def __init__(self, headers: dict, content: bytes = b""):
        self.headers = headers
        self._content = content

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size=1 << 20):
        yield self._content

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeSafranSession:
    def __init__(self, payloads: dict[str, tuple[str, bytes]]):
        self.payloads = payloads
        self.head_calls: list[str] = []
        self.get_calls: list[str] = []

    def head(self, url, timeout=None):
        self.head_calls.append(url)
        mod, data = self.payloads[url]
        return _FakeResponse({"Last-Modified": mod, "Content-Length": str(len(data))})

    def get(self, url, stream=False, timeout=None):
        self.get_calls.append(url)
        mod, data = self.payloads[url]
        return _FakeResponse({"Last-Modified": mod, "Content-Length": str(len(data))}, data)


def test_safran_snapshot():
    with tempfile.TemporaryDirectory(prefix="pfe_test_safran_") as tmp:
        raw_root = Path(tmp) / "raw"
        saf_dir = raw_root / "safran"
        saf_dir.mkdir(parents=True)

        # Static grid with 2 cells inside DEPT_BBOX (plus one outside in payloads to test filtering).
        cells = pd.DataFrame([
            {"LAMBX": 6280, "LAMBY": 17450, "lat": 42.68, "lon": 2.68, "cell_id": "6280_17450"},
            {"LAMBX": 6440, "LAMBY": 17210, "lat": 42.47, "lon": 2.89, "cell_id": "6440_17210"},
        ])
        cells.to_parquet(saf_dir / "grid_cells_66.parquet", index=False)

        # Frozen base 2025 file (must stay untouched).
        base_2025 = pd.DataFrame([{
            "LAMBX": 6280, "LAMBY": 17450, "PRELIQ": 1.0, "PRENEI": 0.0, "T": 10.0,
            "ETP": 2.0, "EVAP": 1.0, "PE": -1.0, "SWI": 0.5, "DRAINC": 0.1, "RUNC": 0.0,
            "date": pd.Timestamp("2025-12-28"),
        }])
        base_2025_path = saf_dir / "sim2_66_2025.parquet"
        base_2025.to_parquet(base_2025_path, index=False)
        base_bytes_before = base_2025_path.read_bytes()

        def _row(lx, ly, dstr, preliq):
            return {"LAMBX": lx, "LAMBY": ly, "DATE": dstr, "PRELIQ": preliq, "PRENEI": 0.0,
                    "T": 12.0, "ETP": 1.5, "EVAP": 1.0, "PE": preliq - 1.5,
                    "SWI": 0.6, "DRAINC": 0.2, "RUNC": 0.0}

        gz_2026 = _make_sim2_gz_bytes([
            _row(6280, 17450, "20261122", 2.0),
            _row(6440, 17210, "20261122", 3.0),
            _row(9999, 99999, "20261122", 99.0),  # outside dept 66 -> filtered out
        ])
        gz_latest = _make_sim2_gz_bytes([
            _row(6280, 17450, "20261129", 5.0),
            _row(6440, 17210, "20261129", 6.0),
        ])
        payloads = {
            f"{SAF.BASE}/QUOT_SIM2_2026.csv.gz": ("Tue, 01 Dec 2026 10:00:00 GMT", gz_2026),
            f"{SAF.BASE}/QUOT_SIM2_latest.csv.gz": ("Sun, 20 Dec 2026 06:00:00 GMT", gz_latest),
        }
        session = _FakeSafranSession(payloads)

        with patch.object(SAF, "OUT", saf_dir), patch.object(B, "RAW", raw_root):
            snap_dir = SAF.run(start=2026, snapshot="2026-12-20", session=session, today=dt.date(2026, 12, 20))
            assert snap_dir == saf_dir / "snapshots" / "2026-12-20"
            assert (snap_dir / "sim2_66_2026.parquet").is_file()
            assert (snap_dir / "sim2_66_2026.json").is_file()
            assert (snap_dir / "sim2_66_latest.parquet").is_file()
            assert (snap_dir / "sim2_66_latest.json").is_file()

            # Merged 2026 has both 2026-11-22 and latest's 2026-11-29, without cell 9999_99999.
            df26 = pd.read_parquet(snap_dir / "sim2_66_2026.parquet")
            assert sorted(df26["date"].dt.strftime("%Y-%m-%d").unique()) == ["2026-11-22", "2026-11-29"]
            assert len(df26) == 4
            assert 9999 not in set(df26["LAMBX"])

            # Sidecar logs server Last-Modified and retrieval date.
            meta26 = json.loads((snap_dir / "sim2_66_2026.json").read_text())
            assert meta26["last_modified"] == "Tue, 01 Dec 2026 10:00:00 GMT"
            assert meta26["retrieved"] == "2026-12-20"

            # Base cache untouched (no 2026 file written to base, 2025 byte-identical, no stray .gz).
            assert base_2025_path.read_bytes() == base_bytes_before
            assert not (saf_dir / "sim2_66_2026.parquet").exists()
            assert not list(saf_dir.glob("*.csv.gz"))
            assert not list(snap_dir.glob("*.csv.gz"))

            # Resumable: second run with unchanged server Last-Modified makes 0 GET requests.
            gets_first = len(session.get_calls)
            assert gets_first == 2
            SAF.run(start=2026, snapshot="2026-12-20", session=session, today=dt.date(2026, 12, 20))
            assert len(session.get_calls) == gets_first

            # build.safran_files combines base 2025 with snapshot 2026 and rejects missing snapshot.
            files = B.safran_files("2026-12-20")
            assert files == [base_2025_path, snap_dir / "sim2_66_2026.parquet"]
            try:
                B.safran_files("2099-01-01")
            except FileNotFoundError:
                pass
            else:
                raise AssertionError("Missing SAFRAN snapshot must raise FileNotFoundError")

    print("  2. Part B (SAFRAN snapshot): writes snapshots/DAY/, merges latest, logs server dates, "
          "resumes cleanly, leaves base cache untouched")


# ---------------------------------------------------------------------------
# 3. Part C: candidate config, dry-run, and synthetic post-freeze merge
# ---------------------------------------------------------------------------

def test_candidate_config_and_dry_run():
    for base in ("v5c", "v5", "v4"):
        orig = PF_BUILD.base_config(base)
        cand = PF_BUILD.candidate_config(base, "2026-12-20")
        # Candidate differs from base in the three snapshot keys only.
        non_snap_orig = {k: v for k, v in orig.items() if k not in PF_BUILD.SNAPSHOT_KEYS}
        non_snap_cand = {k: v for k, v in cand.items() if k not in PF_BUILD.SNAPSHOT_KEYS}
        assert non_snap_orig == non_snap_cand, (base, non_snap_orig, non_snap_cand)
        for key in PF_BUILD.SNAPSHOT_KEYS:
            assert cand[key] == "2026-12-20"
        # The base's settings stay untouched, and v5c's are those its frozen folder records.
        assert PF_BUILD.base_config(base) == orig and (base == "v5c" or B.VERSIONS[base] == orig)
    built = json.loads((PROCESSED / "dataset_v5c" / "meta.json").read_text())["config"]
    assert {k: v for k, v in PF_BUILD.base_config("v5c").items() if k in built} == built, "v5c's settings differ from its build record"

    with tempfile.TemporaryDirectory(prefix="pfe_test_dry_") as tmp:
        proc = Path(tmp) / "processed"
        raw = Path(tmp) / "raw"
        (proc / "dataset_v5").mkdir(parents=True)
        (proc / "dataset_v5" / "meta.json").write_text(json.dumps({"version": "v5", "last_week": "2026-11-22"}))
        res = PF_BUILD.build_post_freeze("v5", "2026-12-20", dry_run=True, processed_root=proc, raw_root=raw)
        assert res is None
        assert not (proc / "dataset_v5_post_2026-12-20").exists()

    print("  3. Part C config & dry-run: candidate config differs from v4/v5/v5c in snapshot keys only; "
          "--dry-run writes nothing")


def _write_synthetic_dataset(folder: Path, *, weeks: list[str], head_shift: float = 0.0,
                             extra_well: bool = False, partial_river_week: str | None = None,
                             extra_forcing_pumping_weeks: list[str] = (),
                             forcing_shift: float = 0.0,
                             incomplete_forcing_week: str | None = None,
                             placeholder_weeks_list: list[tuple[str, str]] = ()):
    folder.mkdir(parents=True, exist_ok=True)
    well_codes = ["W1", "W2", "W3"] + (["W_NEW"] if extra_well else [])
    wells = pd.DataFrame([
        {"code_bss": c, "libelle_pe": c, "x": 2.7 + 0.05 * i, "y": 42.6 + 0.02 * i,
         "group": "Pliocene multilayer", "core": c != "W3", "fold": i % 2}
        for i, c in enumerate(well_codes)
    ])
    wells.to_parquet(folder / "wells.parquet", index=False)

    gauges = pd.DataFrame([
        {"code_station": "G1", "libelle_station": "Tet"},
        {"code_station": "G2", "libelle_station": "Agly"},
    ])
    gauges.to_parquet(folder / "gauges.parquet", index=False)

    pts = pd.DataFrame([
        {"code_ouvrage": "F1", "source": "groundwater", "cell_id": "C1"},
        {"code_ouvrage": "F2", "source": "surface", "cell_id": "C2"},
    ])
    pts.to_parquet(folder / "pumping_points.parquet", index=False)

    # Static CQ15 file
    pd.DataFrame([{"code_bss": "W1", "year": "2019", "share_positive": 0.42}]).to_parquet(
        folder / "irrigation_s2_wells.parquet", index=False
    )

    wk_ts = [pd.Timestamp(w) for w in weeks]
    fp_ts = wk_ts + [pd.Timestamp(w) for w in extra_forcing_pumping_weeks]
    head_rows = []
    for wi, w in enumerate(wk_ts):
        for ci, c in enumerate(well_codes):
            head_rows.append({
                "week": w, "head": 10.0 + ci + 0.1 * wi + head_shift, "n_days": 7,
                "share_not_validated": 0.0, "share_reconstructed": 0.0,
                "code_bss": c, "sgi": -0.5, "ips_class": "modérément bas",
            })
    pd.DataFrame(head_rows).to_parquet(folder / "heads_weekly.parquet", index=False)

    forcing_rows = []
    for wi, w in enumerate(fp_ts):
        for cid in ("C1", "C2"):
            forcing_rows.append({
                "cell_id": cid, "week": w, "PRELIQ": 5.0 + wi + forcing_shift, "PRENEI": 0.0,
                "ETP": 2.0, "EVAP": 1.0, "PE": 3.0 + wi + forcing_shift, "DRAINC": 0.5,
                "RUNC": 0.1, "T": 10.0, "SWI": 0.5, "rain": 5.0 + wi + forcing_shift,
            })
    if incomplete_forcing_week is not None:
        # Only C1 present (C2 missing) -> must NOT count as complete forcing in every cell.
        forcing_rows.append({
            "cell_id": "C1", "week": pd.Timestamp(incomplete_forcing_week),
            "PRELIQ": 9.0, "PRENEI": 0.0, "ETP": 2.0, "EVAP": 1.0, "PE": 7.0,
            "DRAINC": 0.5, "RUNC": 0.1, "T": 10.0, "SWI": 0.5, "rain": 9.0,
        })
    pd.DataFrame(forcing_rows).to_parquet(folder / "forcing_weekly.parquet", index=False)

    river_rows = []
    for wi, w in enumerate(wk_ts):
        for g in ("G1", "G2"):
            river_rows.append({"week": w, "q_m3s": 2.0 + 0.2 * wi, "n_days": 7, "code_station": g})
    if partial_river_week is not None:
        river_rows.append({"week": pd.Timestamp(partial_river_week), "q_m3s": 99.0, "n_days": 2, "code_station": "G1"})
    pd.DataFrame(river_rows).to_parquet(folder / "rivers_weekly.parquet", index=False)

    pump_rows = []
    for wi, w in enumerate(fp_ts):
        pump_rows.append({"code_ouvrage": "F1", "usage": "drinking water", "week": w,
                          "volume_m3": 100.0 + wi + forcing_shift, "imputed": True, "imputation": "fill"})
        pump_rows.append({"code_ouvrage": "F2", "usage": "canals", "week": w,
                          "volume_m3": 50.0 + wi, "imputed": True, "imputation": "fill"})
    pd.DataFrame(pump_rows).to_parquet(folder / "pumping_weekly.parquet", index=False)

    cb_rows = []
    for wi, w in enumerate(wk_ts):
        for b in ("Tet", "Agly"):
            cb_rows.append({"week": w, "basin": b, "volume_m3": 25.0 + wi})
    pd.DataFrame(cb_rows).to_parquet(folder / "canal_basins_weekly.parquet", index=False)

    restr_rows = [{"zone": "Z1", "week": w, "level": 1} for w in wk_ts]
    pd.DataFrame(restr_rows).to_parquet(folder / "restrictions_weekly.parquet", index=False)

    ph_df = pd.DataFrame(
        [{"code_bss": c, "week": pd.Timestamp(w)} for c, w in placeholder_weeks_list],
        columns=["code_bss", "week"],
    )
    ph_df["week"] = pd.to_datetime(ph_df["week"])
    ph_df.to_parquet(folder / "placeholder_weeks.parquet", index=False)

    splits = {
        "week_rule": "W-SUN", "model_start": "2005-01-01", "forcing_start": "1990-01-01",
        "train": ["2005-01-01", "2019-12-31"], "validation": ["2020-01-01", "2022-04-30"],
        "test": ["2022-05-01", weeks[-1]],
    }
    (folder / "splits.json").write_text(json.dumps(splits, indent=1))
    meta = {"version": "v5", "built": "2026-11-26", "last_week": weeks[-1]}
    (folder / "meta.json").write_text(json.dumps(meta, indent=1))


def test_post_freeze_merge():
    base_weeks = ["2026-11-01", "2026-11-08", "2026-11-15", "2026-11-22"]
    cand_weeks = base_weeks + ["2026-11-29", "2026-12-06", "2026-12-13", "2026-12-20"]

    with tempfile.TemporaryDirectory(prefix="pfe_test_merge_") as tmp:
        root = Path(tmp)
        base_dir = root / "dataset_v5"
        cand_dir = root / "candidate"
        out_dir = root / "dataset_v5_post_2026-12-20"

        _write_synthetic_dataset(
            base_dir,
            weeks=base_weeks,
            head_shift=0.0,
            partial_river_week="2026-11-29",  # mimics frozen v5's 2-day partial river week after last_week
            placeholder_weeks_list=[("W1", "2026-11-08")],
        )
        _write_synthetic_dataset(
            cand_dir,
            weeks=cand_weeks,
            head_shift=0.25,  # deliberate historical revision on shared weeks (must NOT alter frozen rows)
            extra_well=True,  # W_NEW must NOT leak into merged heads_weekly
            incomplete_forcing_week="2026-12-27",  # partial forcing week must NOT extend new_last_week
            placeholder_weeks_list=[("W1", "2026-11-08"), ("W2", "2026-11-15"), ("W2", "2026-12-06")],
        )

        meta = PF_BUILD.merge_post_freeze(base_dir, cand_dir, out_dir, base="v5", pull_date="2026-12-20")
        pf = meta["post_freeze"]

        # Static files copied byte-for-byte unchanged.
        for static_name in ("wells.parquet", "gauges.parquet", "pumping_points.parquet",
                            "irrigation_s2_wells.parquet", "splits.json"):
            assert (out_dir / static_name).read_bytes() == (base_dir / static_name).read_bytes(), static_name

        # Check post_freeze record including per-table frozen_last_weeks.
        assert pf["pull_date"] == "2026-12-20"
        assert pf["snapshots"] == {
            "piezo_snapshot": "2026-12-20",
            "hydro_snapshot": "2026-12-20",
            "safran_snapshot": "2026-12-20",
        }
        assert pf["base_last_week"] == "2026-11-22"
        assert pf["frozen_last_weeks"]["heads_weekly"] == "2026-11-22"
        assert pf["frozen_last_weeks"]["forcing_weekly"] == "2026-11-22"
        assert pf["frozen_last_weeks"]["pumping_weekly"] == "2026-11-22"
        # v5's 2-day 2026-11-29 river row is an input of no frozen prediction (rivers enter no calendar-year sum):
        # the rivers are frozen at the base's last week and that row comes from the pull.
        assert pf["frozen_last_weeks"]["rivers_weekly"] == "2026-11-22"
        assert pf["frozen_last_weeks"]["placeholder_weeks"] == "2026-11-22"
        assert pf["new_last_week"] == "2026-12-20"  # 2026-12-27 ignored because C2 was missing
        assert pf["appended_weeks"] == 4
        assert abs(pf["shared_max_diff"]["heads_weekly"]["per_column"]["head"] - 0.25) < 1e-12

        # Check every weekly table: every frozen row kept up to the table's frozen last week,
        # candidate rows appended strictly after it, no duplicates, no retroactive placeholders.
        for stem, keys, _ in PF_BUILD.WEEKLY_TABLES:
            b = pd.read_parquet(base_dir / f"{stem}.parquet")
            c = pd.read_parquet(cand_dir / f"{stem}.parquet")
            m = pd.read_parquet(out_dir / f"{stem}.parquet")
            tbl_last = pd.Timestamp(pf["frozen_last_weeks"][stem])

            assert not m.duplicated(list(keys)).any(), f"duplicated keys in {stem}"

            m_frozen = m[m["week"] <= tbl_last].reset_index(drop=True)
            b_frozen = b[b["week"] <= tbl_last].reset_index(drop=True)
            pd.testing.assert_frame_equal(m_frozen, b_frozen, check_exact=True)
            if len(b_frozen) != len(b):
                assert pf["frozen_rows_replaced"][stem]["rows"] == len(b) - len(b_frozen), stem
            else:
                assert stem not in pf["frozen_rows_replaced"], stem

            m_app = m[m["week"] > tbl_last].reset_index(drop=True)
            assert len(m_app) == pf["rows_appended"][stem], stem
            c_exp = c[(c["week"] > tbl_last) & (c["week"] <= pd.Timestamp("2026-12-20"))]
            if "code_bss" in c_exp.columns:
                c_exp = c_exp[c_exp["code_bss"].isin(["W1", "W2", "W3"])]
            c_exp = c_exp[list(b.columns)].reset_index(drop=True)
            pd.testing.assert_frame_equal(m_app, c_exp, check_exact=True)

        # The frozen 2-day 2026-11-29 river row (q_m3s=99.0, 2 days) is replaced by the candidate's full week
        # (q_m3s=2.8, 7 days) and recorded; the scored weeks 2026-11-29 .. 2026-12-20 all come from the candidate.
        riv = pd.read_parquet(out_dir / "rivers_weekly.parquet")
        r29 = riv[(riv["week"] == pd.Timestamp("2026-11-29")) & (riv["code_station"] == "G1")]
        assert len(r29) == 1 and int(r29["n_days"].iloc[0]) == 7 and abs(r29["q_m3s"].iloc[0] - 2.8) < 1e-12
        assert sorted(riv[riv["week"] > pd.Timestamp("2026-11-22")]["week"].dt.strftime("%Y-%m-%d").unique()) == [
            "2026-11-29", "2026-12-06", "2026-12-13", "2026-12-20"
        ]
        rep_riv = pf["frozen_rows_replaced"]["rivers_weekly"]
        assert rep_riv["rows"] == 1 and rep_riv["weeks"] == ["2026-11-29"], rep_riv
        assert rep_riv["diff"]["per_column"]["n_days"] == 5.0, rep_riv
        assert abs(rep_riv["diff"]["per_column"]["q_m3s"] - (99.0 - 2.8)) < 1e-12, rep_riv
        assert set(pf["frozen_rows_replaced"]) == {"rivers_weekly"}, pf["frozen_rows_replaced"]

        # A "v5" base whose last week is not item 13's boundary is refused.
        bad_base = root / "dataset_v5_bad"
        _write_synthetic_dataset(bad_base, weeks=base_weeks[:-1])
        try:
            PF_BUILD.merge_post_freeze(bad_base, cand_dir, root / "bad_out", base="v5", pull_date="2026-12-20")
        except ValueError as exc:
            assert "item 13" in str(exc), exc
        else:
            raise AssertionError("a v5 base ending 2026-11-15 was accepted")

        # Mimic dataset_v4: forcing_weekly and pumping_weekly run to 2026-10-11 past meta last_week 2026-10-04.
        v4_base = root / "dataset_v4"
        v4_cand = root / "candidate_v4"
        v4_out = root / "dataset_v4_post_2026-12-20"
        v4_base_weeks = ["2026-09-27", "2026-10-04"]
        v4_cand_weeks = [str(w.date()) for w in pd.date_range("2026-09-27", "2026-12-20", freq="W-SUN")]
        _write_synthetic_dataset(
            v4_base,
            weeks=v4_base_weeks,
            extra_forcing_pumping_weeks=["2026-10-11"],
            partial_river_week="2026-10-18",
            forcing_shift=0.0,
        )
        _write_synthetic_dataset(
            v4_cand,
            weeks=v4_cand_weeks,
            forcing_shift=3.5,  # deliberate revision on 2026-10-11 (must NOT overwrite frozen v4 row)
        )
        v4_meta = PF_BUILD.merge_post_freeze(v4_base, v4_cand, v4_out, base="v4", pull_date="2026-12-20")
        v4_pf = v4_meta["post_freeze"]
        assert v4_pf["base_last_week"] == "2026-10-04"
        assert v4_pf["frozen_last_weeks"]["forcing_weekly"] == "2026-10-11"
        assert v4_pf["frozen_last_weeks"]["pumping_weekly"] == "2026-10-11"
        # v4's rivers are frozen at its last week: its partial 2026-10-18 row comes from the pull, while forcing and
        # pumping (read by calendar-year sums) keep their 2026-10-11 rows.
        assert v4_pf["frozen_last_weeks"]["rivers_weekly"] == "2026-10-04"
        assert v4_pf["frozen_rows_replaced"]["rivers_weekly"]["weeks"] == ["2026-10-18"], v4_pf["frozen_rows_replaced"]
        assert set(v4_pf["frozen_rows_replaced"]) == {"rivers_weekly"}, v4_pf["frozen_rows_replaced"]
        assert v4_pf["new_last_week"] == "2026-12-20"
        f_base = pd.read_parquet(v4_base / "forcing_weekly.parquet")
        f_merged = pd.read_parquet(v4_out / "forcing_weekly.parquet")
        pd.testing.assert_frame_equal(
            f_merged[f_merged["week"] <= pd.Timestamp("2026-10-11")].reset_index(drop=True),
            f_base.reset_index(drop=True),
            check_exact=True,
        )
        # Scored window still starts strictly after v5's 2026-11-22.
        win = PF_SCORE.post_freeze_window("2026-11-22", pf["new_last_week"], v4_pf["new_last_week"])
        assert str(win[0].date()) == "2026-11-29" and len(win) == 4

    print("  4. Part C synthetic merge: every frozen row a frozen prediction depends on kept (v4 forcing/pumping "
          "to 2026-10-11 for the calendar-year sums), later frozen rows replaced by the candidate's and recorded "
          "(v5's 2-day 2026-11-29 and v4's 2026-10-18 river rows), frozen_last_weeks recorded, no duplicates, "
          "incomplete forcing & extra well excluded, a v5 base off item 13's boundary refused")


# ---------------------------------------------------------------------------
# 4. Part D: guards, window/well rules, and hand-made scoring maths
# ---------------------------------------------------------------------------

def test_scoring_guards_and_maths():
    # Refusal without --confirmed
    rc = PF_SCORE.main(["score", "--pull-date", "2026-12-20"])
    assert rc != 0, "score must refuse without --confirmed"
    # ... and with it, as long as the final model is not frozen (Gate 2: no such tag, no look)
    assert not PF_SCORE.freeze_tag_exists("no-such-tag") and PF_SCORE.freeze_tag_exists("phase4-v1-frozen")
    real, PF_SCORE.freeze_tag_exists = PF_SCORE.freeze_tag_exists, lambda *a: False
    try:
        assert PF_SCORE.main(["score", "--pull-date", "2026-12-20", "--confirmed"]) != 0, "score must refuse before the freeze"
    finally:
        PF_SCORE.freeze_tag_exists = real
    # --after DAY: the first scored week is the first one that starts after DAY (a Sunday label ends its week)
    for day, first in (("2026-12-27", "2027-01-03"), ("2026-12-28", "2027-01-10"), ("2027-01-02", "2027-01-10")):
        start = PF_SCORE.sunday_on_or_after(day)
        week = PF_SCORE.post_freeze_window(start, "2027-06-06")[0]
        assert str(week.date()) == first and week - pd.Timedelta(days=6) > pd.Timestamp(day), (day, week)
    assert {m.key for m in PF_SCORE.MODELS} >= {k for _, a, b in PF_SCORE.CONTRASTS for k in (a, b)}

    # Window rule: < 4 weeks refused, >= 4 weeks accepted
    try:
        PF_SCORE.post_freeze_window("2026-11-22", "2026-12-13")
    except ValueError as exc:
        assert "4" in str(exc)
    else:
        raise AssertionError("Window of 3 weeks must be refused")

    win = PF_SCORE.post_freeze_window("2026-11-22", "2026-12-27", "2026-12-20")      # the earliest base's end
    assert len(win) == 4 and str(win[0].date()) == "2026-11-29" and str(win[-1].date()) == "2026-12-20"

    # Hand-made synthetic setup: 6 qualifying core wells spread across 6 spatial clusters,
    # plus 2 excluded core wells (too few weeks; too few after placeholder masking) and 1 non-core well.
    well_specs = [
        ("C0", True, 2.50, 42.50),
        ("C1", True, 2.70, 42.50),
        ("C2", True, 2.90, 42.50),
        ("C3", True, 2.50, 42.70),
        ("C4", True, 2.70, 42.70),
        ("C5", True, 2.90, 42.70),
        ("C_FEW", True, 3.05, 42.70),      # only 1 of 4 weeks -> excluded
        ("C_MASKED", True, 3.05, 42.50),   # 2 of 4 weeks, 1 masked by placeholder -> excluded
        ("NONCORE", False, 2.60, 42.60),   # not core -> excluded
    ]
    wells = pd.DataFrame([
        {"code_bss": c, "libelle_pe": c, "group": "Pliocene multilayer",
         "core": core, "x": lon, "y": lat}
        for c, core, lon, lat in well_specs
    ])

    # Training heads (2014..2019 = 6 years -> valid SGI reference >= 5 years) with known ISO-week values.
    # Include ISO week 53 (e.g., 2015-12-31 is in ISO week 53 -> Sunday 2016-01-03 is W53 of 2015)
    # to test week 53 folding into week 52.
    tr_weeks = pd.date_range("2014-01-05", "2019-12-29", freq="W-SUN")
    tr_rows = []
    for ci, (code, _, _, _) in enumerate(well_specs):
        base_lvl = 10.0 + ci
        for w in tr_weeks:
            woy = min(int(w.isocalendar().week), 52)
            # Linear trend across years so monthly SGI references have distinct sorted values,
            # mean over 2014..2019 (offsets -2.5..+2.5) equals base_lvl + 0.01 * woy exactly!
            yr_off = (w.year - 2016.5) * 0.2
            tr_rows.append({"code_bss": code, "week": w, "head": base_lvl + 0.01 * woy + yr_off})
    # Include pre-training warm-up rows (2013) with a huge +50 m shift to verify train_start excludes them.
    warmup_rows = [
        {"code_bss": code, "week": w, "head": 60.0 + ci}
        for ci, (code, _, _, _) in enumerate(well_specs)
        for w in pd.date_range("2013-01-06", "2013-12-29", freq="W-SUN")
    ]
    base_heads = pd.DataFrame(warmup_rows + tr_rows)
    clim = PF_SCORE.training_climatology(base_heads, "2014-01-01", "2019-12-31")
    tr_only = base_heads[base_heads["week"] >= pd.Timestamp("2014-01-01")]
    expected_clim = naive_climatology(tr_only, pd.Timestamp("2019-12-31"))
    pd.testing.assert_frame_equal(clim, expected_clim, check_exact=True)
    # Check week 53 folded into week 52 (2016-01-03 has ISO week 53) and circular 5-week smoothing is active
    # (ISO week 51 averages [49, 50, 51, 52, 1], which differs from the unsmoothed week-51 mean).
    assert int(pd.Timestamp("2016-01-03").isocalendar().week) == 53
    unsmoothed_w51 = tr_only[(tr_only["code_bss"] == "C0")
                             & (tr_only["week"].dt.isocalendar().week == 51)]["head"].mean()
    assert abs(clim.at["C0", 51] - unsmoothed_w51) > 0.05

    # Parity on frozen dataset_v5 with the project's saved results/v5/naive_climatology benchmark.
    v5_splits = json.loads((PROCESSED / "dataset_v5" / "splits.json").read_text())
    v5_heads = pd.read_parquet(PROCESSED / "dataset_v5" / "heads_weekly.parquet")
    v5_clim = PF_SCORE.training_climatology(v5_heads, v5_splits["train"][0], v5_splits["train"][1])
    nav_path = ROOT / "results" / "v5" / "naive_climatology" / "predictions.parquet"
    if nav_path.is_file():
        nav = pd.read_parquet(nav_path)
        nav_26 = nav[nav["week"] >= pd.Timestamp("2026-01-01")]
        got_nav = PF_SCORE.lookup_climatology(v5_clim, nav_26["code_bss"], nav_26["week"])
        assert np.max(np.abs(got_nav - nav_26["pred"].to_numpy())) < 1e-12

    # Post-freeze window observations
    obs_rows = []
    # C0..C4 have all 4 weeks; C5 has 2 of 4 weeks (exact half -> qualifies!)
    for ci in range(6):
        code = f"C{ci}"
        use_weeks = win if ci < 5 else win[:2]
        for wi, w in enumerate(use_weeks):
            # Observed head slightly varies around 10 + ci + 0.5 + 0.1 * wi
            obs_rows.append({
                "code_bss": code, "week": w, "head": 10.0 + ci + 0.5 + 0.1 * wi,
                "share_not_validated": 0.25 if wi == 0 else 0.0,
            })
    obs_rows.append({"code_bss": "C_FEW", "week": win[0], "head": 10.0, "share_not_validated": 0.0})
    obs_rows.append({"code_bss": "C_MASKED", "week": win[0], "head": 10.0, "share_not_validated": 0.0})
    obs_rows.append({"code_bss": "C_MASKED", "week": win[1], "head": 10.1, "share_not_validated": 0.0})
    for w in win:
        obs_rows.append({"code_bss": "NONCORE", "week": w, "head": 10.0, "share_not_validated": 0.0})
    pf_heads = pd.DataFrame(obs_rows)
    placeholder_mask = pd.DataFrame([{"code_bss": "C_MASKED", "week": win[1]}])

    obs_df, qualifying = PF_SCORE.select_window_observations(pf_heads, wells, win, placeholder_mask)
    assert qualifying == ["C0", "C1", "C2", "C3", "C4", "C5"], qualifying
    assert len(obs_df) == 5 * 4 + 2

    # Hand-made predictions:
    # v5_D has constant error +0.10 m on every well-week -> RMSE = 0.10, bias = +0.10
    # v4_D has constant error +0.20 m on every well-week -> RMSE = 0.20, bias = +0.20
    # v5_C has constant error -0.10 m on every well-week -> RMSE = 0.10, bias = -0.10
    pred_v5_d = obs_df[["code_bss", "week"]].assign(pred=obs_df["head"] + 0.10, pred_seed_sd=0.01)
    pred_v4_d = obs_df[["code_bss", "week"]].assign(pred=obs_df["head"] + 0.20, pred_seed_sd=0.02)
    pred_v5_c = obs_df[["code_bss", "week"]].assign(pred=obs_df["head"] - 0.10, pred_seed_sd=0.01)

    sgi_refs = HE.references(base_heads)
    pw_d, sgi_d, _ = PF_SCORE.score_model_window("v5_D", pred_v5_d, obs_df, wells, clim, sgi_refs)
    pw_4, sgi_4, _ = PF_SCORE.score_model_window("v4_D", pred_v4_d, obs_df, wells, clim, sgi_refs)
    pw_c, _, _ = PF_SCORE.score_model_window("v5_C", pred_v5_c, obs_df, wells, clim, sgi_refs)

    assert len(pw_d) == 6
    assert np.allclose(pw_d["RMSE"], 0.10, atol=1e-12)
    assert np.allclose(pw_d["bias"], 0.10, atol=1e-12)
    assert np.allclose(pw_4["RMSE"], 0.20, atol=1e-12)
    assert np.allclose(pw_c["bias"], -0.10, atol=1e-12)
    assert sgi_d["well_months"] > 0 and 0.0 <= sgi_d["exact"] <= 1.0

    # Hand-check skill, NSE and validated_share for C0
    g0 = obs_df[obs_df["code_bss"] == "C0"].copy()
    o0 = g0["head"].to_numpy()
    s0 = o0 + 0.10
    c0 = PF_SCORE.lookup_climatology(clim, g0["code_bss"], g0["week"])
    exp_skill = 1.0 - np.sum((s0 - o0) ** 2) / np.sum((c0 - o0) ** 2)
    exp_nse = 1.0 - np.sum((s0 - o0) ** 2) / np.sum((o0 - o0.mean()) ** 2)
    row0 = pw_d.set_index("code_bss").loc["C0"]
    assert abs(row0["skill"] - exp_skill) < 1e-12
    assert abs(row0["NSE"] - exp_nse) < 1e-12
    assert abs(row0["validated_share"] - (1.0 - 0.25 / 4.0)) < 1e-12

    # Comparisons via arms_report._descriptive_contrast
    comp_v5_v4 = PF_SCORE.compare_models(pw_d, pw_4, wells, name="v5 D vs v4 D", model_a="v5_D", model_b="v4_D")
    expected_log_ratio = float(np.log(0.10 / 0.20))  # -ln(2)
    assert abs(comp_v5_v4["median_log_rmse_ratio"] - expected_log_ratio) < 1e-12
    assert abs(comp_v5_v4["ci_lo"] - expected_log_ratio) < 1e-12
    assert abs(comp_v5_v4["ci_hi"] - expected_log_ratio) < 1e-12
    assert comp_v5_v4["ci_hi"] < 0
    assert comp_v5_v4["share_a_better"] == 1.0
    assert comp_v5_v4["support_mismatch"] == 0
    assert "v5 confirmed over v4" in comp_v5_v4["reading"]

    # Direct parity with arms_report._descriptive_contrast
    direct = AR._descriptive_contrast(
        pw_d.assign(task="simulation", split="test_drought", variant="all", core=True),
        pw_4.assign(task="simulation", split="test_drought", variant="all", core=True),
        wells,
    )
    assert abs(comp_v5_v4["median_log_rmse_ratio"] - direct[AR.EFFECT]) < 1e-12
    assert comp_v5_v4["ci_lo"] == direct["interval"][0] and comp_v5_v4["ci_hi"] == direct["interval"][1]

    comp_d_c = PF_SCORE.compare_models(pw_d, pw_c, wells, name="v5 D vs v5 C", model_a="v5_D", model_b="v5_C")
    assert abs(comp_d_c["median_log_rmse_ratio"]) < 1e-12
    assert "includes 0" in comp_d_c["reading"]

    # Report rendering contains required descriptive label & item-13 reading rule
    summary_df = pd.DataFrame([{
        "model": "v5_D", "label": "v5 D (p5_M2_D_r1)", "n_wells": 6,
        "median_RMSE": 0.10, "median_bias": 0.10, "median_skill": float(pw_d["skill"].median()),
        "median_NSE": float(pw_d["NSE"].median()), "sgi_exact": sgi_d["exact"],
        "sgi_within_one": sgi_d["within_one"], "sgi_well_months": sgi_d["well_months"],
    }])
    md = PF_SCORE.render_report(
        pull_date="2026-12-20",
        window_weeks=win,
        base_last_weeks={"v5": "2026-11-22", "v4": "2026-10-04"},
        qualifying_wells=qualifying,
        total_core_wells=8,
        validated_share=0.95,
        strict_validated_share=0.75,
        integrity_summaries=[{
            "label": "v5 D (p5_M2_D_r1)", "dataset": "v5", "n_seeds": 10,
            "base_last_week": "2026-11-22", "max_abs_head_m": 1.2e-5, "tol_m": 1e-4, "elapsed_s": 5.0,
        }],
        summary_df=summary_df,
        comparisons_df=pd.DataFrame([comp_v5_v4, comp_d_c]),
        per_well_df=pd.concat([pw_d, pw_4, pw_c], ignore_index=True),
        out_dir_rel="results/v5/post_freeze_2026-12-20",
    )
    assert "descriptive" in md.lower()
    assert "v5 confirmed over v4 if the interval lies below 0" in md

    # Integrity helper detects a breach above tol on weeks <= base_last_week while ignoring later weeks.
    saved_z = pd.DataFrame([
        {"code_bss": "C0", "week": pd.Timestamp("2026-11-15"), "z": 1.0},
        {"code_bss": "C0", "week": pd.Timestamp("2026-11-22"), "z": 2.0},
    ])
    reb_ok = pd.DataFrame([
        {"code_bss": "C0", "week": pd.Timestamp("2026-11-15"), "z": 1.0},
        {"code_bss": "C0", "week": pd.Timestamp("2026-11-22"), "z": 2.0 + 1e-6},
        {"code_bss": "C0", "week": pd.Timestamp("2026-11-29"), "z": 99.0},  # post-freeze week ignored
    ])
    diff_ok, n_wks, _, _ = PF_SCORE._seed_max_diff_m(
        reb_ok, saved_z, {"C0": 2.0}, 1e-3, pd.Timestamp("2026-11-22")
    )
    assert n_wks == 2 and abs(diff_ok - 2e-6) < 1e-12
    reb_bad = reb_ok.copy()
    reb_bad.loc[1, "z"] = 2.01
    diff_bad, _, worst_c, worst_w = PF_SCORE._seed_max_diff_m(
        reb_bad, saved_z, {"C0": 2.0}, 1e-3, pd.Timestamp("2026-11-22")
    )
    assert diff_bad > PF_SCORE.DEFAULT_TOL_M and worst_c == "C0" and worst_w == "2026-11-22"

    print("  5. Part D guards & maths: refuses without --confirmed and < 4 weeks; filters core wells "
          "and placeholders; naive.climatology 5-week circular smooth matches results/v5 benchmark; "
          "exact RMSE, bias, skill, NSE, SGI, integrity diff and arms_report bootstrap match")


# ---------------------------------------------------------------------------
# 5. Fix 1: seasonal_drinking_water unchanged without post_freeze; frozen denominators with it
# ---------------------------------------------------------------------------

def _legacy_seasonal_drinking_water(ds_dir: Path, pw: pd.DataFrame, pts: pd.DataFrame) -> pd.DataFrame:
    """Exact pre-T134 formula (sums over all rows present)."""
    f = pd.read_parquet(ds_dir / "forcing_weekly.parquet", columns=["cell_id", "week", "ETP", "rain"])
    f["year"] = f["week"].dt.year
    f["deficit"] = (f["ETP"] - f["rain"]).clip(lower=0)
    f.loc[~f["week"].dt.month.between(4, 10), "deficit"] = 0.0
    tot = f.groupby(["cell_id", "year"])["deficit"].transform("sum")
    f["w"] = f["deficit"] / tot
    d = pw.merge(pts[["code_ouvrage", "cell_id"]], on="code_ouvrage")
    dw = d["usage"] == "drinking water"
    d["year"] = d["week"].dt.year
    annual = d[dw].groupby(["code_ouvrage", "year"])["volume_m3"].transform("sum")
    d = d.merge(f[["cell_id", "week", "w"]], on=["cell_id", "week"], how="left")
    flat = d.loc[dw, "volume_m3"]
    d.loc[dw, "volume_m3"] = ((1 - PUMP.SEASONAL_SHARE) * flat
                              + PUMP.SEASONAL_SHARE * annual * d.loc[dw, "w"].fillna(0))
    return d[pw.columns]


def test_seasonal_drinking_water_post_freeze():
    # (a) Byte-for-byte unchanged on frozen dataset_v5 and dataset_v4 (no post_freeze record).
    for version in ("v5", "v4"):
        ds_dir = PROCESSED / f"dataset_{version}"
        pw = pd.read_parquet(ds_dir / "pumping_weekly.parquet")
        pts = pd.read_parquet(ds_dir / "pumping_points.parquet")
        expected = _legacy_seasonal_drinking_water(ds_dir, pw, pts)
        with patch.object(PUMP, "DS", ds_dir):
            got = PUMP.seasonal_drinking_water(pw, pts)
        pd.testing.assert_frame_equal(got, expected, check_exact=True)

    # (b) With post_freeze record: frozen rows unchanged; later rows in the partial year reuse
    # frozen denominators (including Apr-Oct rows with deficit > 0); new calendar year uses its own.
    with tempfile.TemporaryDirectory(prefix="pfe_test_sdw_") as tmp:
        root = Path(tmp)
        frozen_dir = root / "frozen"
        ext_dir = root / "extended"
        frozen_dir.mkdir()
        ext_dir.mkdir()

        pts = pd.DataFrame([
            {"code_ouvrage": "F1", "cell_id": "C1"},
            {"code_ouvrage": "F2", "cell_id": "C1"},
        ])
        frozen_weeks = pd.to_datetime(["2026-07-05", "2026-10-04", "2026-10-11"])
        ext_weeks = pd.to_datetime([
            "2026-07-05", "2026-10-04", "2026-10-11",
            "2026-10-18", "2026-11-01",
            "2027-05-02", "2027-05-09",
        ])

        def _forcing(wks):
            return pd.DataFrame([
                {"cell_id": "C1", "week": w, "ETP": 10.0 + i, "rain": 2.0}
                for i, w in enumerate(wks)
            ])

        def _pumping(wks):
            rows = []
            for w in wks:
                rows.append({"code_ouvrage": "F1", "usage": "drinking water", "week": w, "volume_m3": 100.0})
                rows.append({"code_ouvrage": "F2", "usage": "irrigation", "week": w, "volume_m3": 40.0})
            return pd.DataFrame(rows)

        _forcing(frozen_weeks).to_parquet(frozen_dir / "forcing_weekly.parquet", index=False)
        pw_frozen = _pumping(frozen_weeks)
        (frozen_dir / "meta.json").write_text(json.dumps({"version": "v4", "last_week": "2026-10-04"}))

        _forcing(ext_weeks).to_parquet(ext_dir / "forcing_weekly.parquet", index=False)
        pw_ext = _pumping(ext_weeks)
        (ext_dir / "meta.json").write_text(json.dumps({
            "version": "v4",
            "last_week": "2026-10-04",
            "post_freeze": {
                "base": "v4",
                "pull_date": "2027-05-09",
                "base_last_week": "2026-10-04",
                "frozen_last_weeks": {
                    "forcing_weekly": "2026-10-11",
                    "pumping_weekly": "2026-10-11",
                },
                "new_last_week": "2027-05-09",
            },
        }))

        with patch.object(PUMP, "DS", frozen_dir):
            out_frozen = PUMP.seasonal_drinking_water(pw_frozen, pts)
        with patch.object(PUMP, "DS", ext_dir):
            out_ext = PUMP.seasonal_drinking_water(pw_ext, pts)

        # Frozen rows (<= 2026-10-11) match byte-for-byte.
        got_frozen_part = out_ext[out_ext["week"] <= pd.Timestamp("2026-10-11")].reset_index(drop=True)
        pd.testing.assert_frame_equal(got_frozen_part, out_frozen.reset_index(drop=True), check_exact=True)

        # Post-freeze Oct 18 (index 3 -> ETP=13, rain=2, deficit=11) uses frozen 2026 tot (8+9+10=27)
        # and frozen 2026 annual (3 * 100 = 300).
        dw_ext = out_ext[out_ext["usage"] == "drinking water"].set_index("week")["volume_m3"]
        exp_oct18 = 0.5 * 100.0 + 0.5 * 300.0 * (11.0 / 27.0)
        assert abs(dw_ext.loc[pd.Timestamp("2026-10-18")] - exp_oct18) < 1e-12
        # Post-freeze Nov 01 (outside Apr-Oct -> w=0): 0.5 * flat.
        assert abs(dw_ext.loc[pd.Timestamp("2026-11-01")] - 50.0) < 1e-12
        # New calendar year 2027 (indices 5,6 -> deficits 13, 14 -> tot=27; annual=200).
        exp_27_0 = 0.5 * 100.0 + 0.5 * 200.0 * (13.0 / 27.0)
        exp_27_1 = 0.5 * 100.0 + 0.5 * 200.0 * (14.0 / 27.0)
        assert abs(dw_ext.loc[pd.Timestamp("2027-05-02")] - exp_27_0) < 1e-12
        assert abs(dw_ext.loc[pd.Timestamp("2027-05-09")] - exp_27_1) < 1e-12

    print("  6. Fix 1 (seasonal_drinking_water): byte-for-byte unchanged on frozen v5 & v4; "
          "frozen denominators preserved with post_freeze (partial year + new year verified)")


# ---------------------------------------------------------------------------
# 6. Real-data integration check (4 synthetic weeks appended via merge_post_freeze)
# ---------------------------------------------------------------------------

def _snapshot_tree(root: Path) -> dict[str, tuple[int, int]]:
    snap: dict[str, tuple[int, int]] = {}
    if not root.is_dir():
        return snap
    for p in sorted(root.rglob("*")):
        if p.is_file():
            st = p.stat()
            snap[p.relative_to(root).as_posix()] = (st.st_size, st.st_mtime_ns)
    return snap


def _make_synthetic_candidate(base_dir: Path, cand_dir: Path, target_end: pd.Timestamp) -> None:
    """Copy ``base_dir`` to ``cand_dir`` and append shifted copies of each table's last complete week."""
    shutil.copytree(base_dir, cand_dir)
    for stem in ("heads_weekly", "forcing_weekly", "rivers_weekly", "pumping_weekly", "canal_basins_weekly"):
        path = cand_dir / f"{stem}.parquet"
        if not path.is_file():
            continue
        df = pd.read_parquet(path)
        df["week"] = pd.to_datetime(df["week"])
        tbl_max = df["week"].max()
        if tbl_max >= target_end:
            continue
        first_new = tbl_max + pd.Timedelta(days=7)
        if "n_days" in df.columns:
            max_days = df.groupby("week")["n_days"].max()
            complete_wks = max_days[max_days >= 7].index
            src_week = pd.Timestamp(complete_wks.max()) if len(complete_wks) else tbl_max
            if src_week < tbl_max:
                # The last week was partial at the freeze (v5's rivers: 2 days of 2026-11-29); by the pull it
                # is complete, so the candidate carries a full row for it (and a value unlike the frozen one).
                df = df[df["week"] <= src_week]
                first_new = src_week + pd.Timedelta(days=7)
        else:
            src_week = tbl_max
        template = df[df["week"] == src_week].copy()
        extra_weeks = pd.date_range(first_new, target_end, freq="W-SUN")
        if len(extra_weeks):
            merged = pd.concat([df, *[template.assign(week=w) for w in extra_weeks]], ignore_index=True)
            merged.to_parquet(path, index=False)


def _run_seed0_replay(
    *,
    base: str,
    ds_dir: Path,
    run_dir: Path,
    base_last_week: str,
    scratch_res: Path,
    tol: float,
    window_start: str | None = None,
    window_end: str | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PFE_DATASET"] = PF_BUILD.CODE_VERSION_OF.get(base, base)
    env["PFE_DATASET_DIR"] = str(ds_dir)
    env["PFE_RESULTS"] = str(scratch_res)
    env["PYTHONIOENCODING"] = "utf-8"
    code = (
        "import json; from pathlib import Path; "
        "from src.analysis.post_freeze import replay_model_in_process; "
        f"win_df, _, summary = replay_model_in_process(Path({str(run_dir)!r}), {base_last_week!r}, "
        f"{window_start!r}, {window_end!r}, tol={tol!r}, seeds=[0]); "
        "summary['window_rows'] = int(len(win_df)); "
        "summary['window_weeks'] = int(win_df['week'].nunique()) if len(win_df) else 0; "
        "summary['window_all_finite'] = bool(win_df['pred'].notna().all()) if len(win_df) else False; "
        "print(json.dumps(summary))"
    )
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)


def test_real_post_freeze_integration(bases=("v5c", "v5", "v4")):
    pull_date = "2026-12-20"
    target_end = pd.Timestamp(pull_date)
    checks = [
        # the final model: land cover K(t) must reach the appended weeks
        ("v5c", PROCESSED / "dataset_v5c", ROOT / "results" / "v5c" / "p5_H_D_cover_r1", "2026-11-22",
         {"forcing_weekly": "2026-11-22", "pumping_weekly": "2026-11-22", "rivers_weekly": "2026-11-22"}),
        ("v5", PROCESSED / "dataset_v5", ROOT / "results" / "v5" / "p5_M2_D_r1", "2026-11-22",
         {"forcing_weekly": "2026-11-22", "pumping_weekly": "2026-11-22", "rivers_weekly": "2026-11-22"}),
        ("v4", PROCESSED / "dataset_v4", ROOT / "results" / "v4" / "p4_B2_D_r1", "2026-10-04",
         {"forcing_weekly": "2026-10-11", "pumping_weekly": "2026-10-11", "rivers_weekly": "2026-10-04"}),
    ]
    for base, ds_dir, run_dir, base_last_week, exp_frozen_weeks in (c for c in checks if c[0] in bases):
        assert ds_dir.is_dir(), f"Missing {ds_dir}"
        assert (run_dir / "seed_0.pt").is_file(), f"Missing {run_dir / 'seed_0.pt'}"

        results_base = ROOT / "results" / base
        before = _snapshot_tree(results_base)
        t0 = time.perf_counter()

        with tempfile.TemporaryDirectory(prefix=f"pfe_test_{base}_pf_") as tmp:
            tmp_path = Path(tmp)
            base_copy = tmp_path / f"dataset_{base}_frozen"
            cand_dir = tmp_path / f"dataset_{base}_cand"
            pf_dir = tmp_path / f"dataset_{base}_post_{pull_date}"
            shutil.copytree(ds_dir, base_copy)
            _make_synthetic_candidate(base_copy, cand_dir, target_end)

            pf_meta = PF_BUILD.merge_post_freeze(
                base_copy, cand_dir, pf_dir, base=base, pull_date=pull_date
            )
            pf = pf_meta["post_freeze"]
            assert pf["new_last_week"] == pull_date, pf
            for stem, exp_wk in exp_frozen_weeks.items():
                assert pf["frozen_last_weeks"][stem] == exp_wk, (base, stem, pf["frozen_last_weeks"])
            # The partial river weeks past the base's last week come from the (synthetic) pull.
            replaced_weeks = pf["frozen_rows_replaced"]["rivers_weekly"]["weeks"]
            exp_replaced = ["2026-11-29"] if base != "v4" else ["2026-10-11", "2026-10-18"]
            assert replaced_weeks == exp_replaced, (base, pf["frozen_rows_replaced"])
            riv_pf = pd.read_parquet(pf_dir / "rivers_weekly.parquet")
            assert not riv_pf.duplicated(["code_station", "week"]).any()
            if base != "v4":  # the first scored week now holds the pull's full week, not the frozen 2-day mean
                wk29 = riv_pf[pd.to_datetime(riv_pf["week"]) == pd.Timestamp("2026-11-29")]
                assert len(wk29) and (wk29["n_days"] == 7).all(), wk29

            # (a) Without Fix 1 (strip post_freeze record from a copy of pf_dir -> legacy sums over all rows):
            # replay MUST fail the 1e-4 m integrity check.
            pf_no_fix = tmp_path / f"dataset_{base}_no_fix"
            shutil.copytree(pf_dir, pf_no_fix)
            meta_stripped = json.loads((pf_no_fix / "meta.json").read_text(encoding="utf-8"))
            meta_stripped.pop("post_freeze", None)
            (pf_no_fix / "meta.json").write_text(json.dumps(meta_stripped, indent=1), encoding="utf-8")

            proc_fail = _run_seed0_replay(
                base=base,
                ds_dir=pf_no_fix,
                run_dir=run_dir,
                base_last_week=base_last_week,
                scratch_res=tmp_path / "scratch_no_fix",
                tol=1e-4,
            )
            assert proc_fail.returncode != 0, f"{base}: replay without Fix 1 unexpectedly passed!"
            assert "Integrity check FAILED" in proc_fail.stderr, proc_fail.stderr

            # (b) With Fix 1 (post_freeze record from merge_post_freeze intact):
            # every week up to base_last_week replays within 1e-4 m, and 4 post-freeze weeks are finite.
            scratch_ok = tmp_path / "scratch_with_fix"
            proc_ok = _run_seed0_replay(
                base=base,
                ds_dir=pf_dir,
                run_dir=run_dir,
                base_last_week=base_last_week,
                scratch_res=scratch_ok,
                tol=1e-4,
                window_start="2026-11-29",
                window_end=pull_date,
            )
            assert proc_ok.returncode == 0, f"{base}: replay with Fix 1 failed:\n{proc_ok.stderr}"
            summary = json.loads(proc_ok.stdout)
            assert summary["max_abs_head_m"] <= 1e-4, summary
            assert summary["window_weeks"] == 4 and summary["window_all_finite"], summary
            assert (scratch_ok / "_cache" / "panel.parquet").is_file(), (
                "cache must land in scratch PFE_RESULTS"
            )

        after = _snapshot_tree(results_base)
        assert before == after, f"replay modified files under results/{base}/"
        fail_line = proc_fail.stderr.strip().splitlines()[-1]
        print(f"  7 ({base}). Real-data post-freeze integration ({run_dir.name} seed 0, extended to {pull_date} "
              f"via merge_post_freeze): WITHOUT Fix 1 failed as expected ({fail_line}); "
              f"WITH Fix 1 max |Δhead| = {summary['max_abs_head_m']:.3e} m <= 1e-4 m, "
              f"4 window weeks finite ({time.perf_counter() - t0:.1f}s); "
              f"results/{base}/ unchanged ({len(after)} files verified)")


def test_quick():
    test_config_override()
    test_safran_snapshot()
    test_candidate_config_and_dry_run()
    test_post_freeze_merge()
    test_scoring_guards_and_maths()
    test_seasonal_drinking_water_post_freeze()


if __name__ == "__main__":
    # `quick`, `v5c`, `v5` and `v4` are independent; without a name they run in four processes, three at a time
    parts = sys.argv[1:]
    if not parts:
        with ThreadPoolExecutor(3) as pool:
            done = list(pool.map(lambda p: subprocess.run([sys.executable, "-m", "tests.test_post_freeze", p], cwd=ROOT),
                                 ("quick", "v5c", "v5", "v4")))
        if any(r.returncode for r in done):
            sys.exit("test_post_freeze: a part failed")
    for part in parts:
        test_quick() if part == "quick" else test_real_post_freeze_integration((part,))
    print(f"test_post_freeze: {' '.join(parts) or 'all'} checks passed")
