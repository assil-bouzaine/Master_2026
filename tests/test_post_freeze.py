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
   snapshot keys; `--dry-run` writes nothing; synthetic merge keeps frozen rows byte-for-byte,
   appends candidate's later complete-forcing weeks with zero duplicates and base entities only,
   and records the full `post_freeze` audit block in `meta.json`.
4. Part D (`src.analysis.post_freeze`): refuses without `--confirmed`, enforces >= 4 window
   weeks and >= half-observed qualifying core wells (excluding placeholders), matches exact
   hand-computed climatology (week 53 -> 52), RMSE, bias, skill, NSE, SGI agreement and
   `arms_report` cluster-bootstrap log(RMSE) comparisons, and renders the descriptive report.
5. Real-data replay check (no post-freeze rows): with `PFE_DATASET_DIR` pointing to a scratch
   copy of `dataset_v5` and `PFE_RESULTS` pointing to a scratch cache, seed 0 of `p5_M2_D_r1`
   replays its saved predictions within 1e-4 m and changes no file under `results/v5/`.
"""
from __future__ import annotations

import datetime as dt
import gzip
import io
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
from src.ingest import safran as SAF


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
    for base in ("v5", "v4"):
        orig = dict(B.VERSIONS[base])
        cand = PF_BUILD.candidate_config(base, "2026-12-20")
        # Candidate differs from base in the three snapshot keys only.
        non_snap_orig = {k: v for k, v in orig.items() if k not in PF_BUILD.SNAPSHOT_KEYS}
        non_snap_cand = {k: v for k, v in cand.items() if k not in PF_BUILD.SNAPSHOT_KEYS}
        assert non_snap_orig == non_snap_cand, (base, non_snap_orig, non_snap_cand)
        for key in PF_BUILD.SNAPSHOT_KEYS:
            assert cand[key] == "2026-12-20"
        # Original VERSIONS entry stays untouched.
        assert B.VERSIONS[base] == orig

    with tempfile.TemporaryDirectory(prefix="pfe_test_dry_") as tmp:
        proc = Path(tmp) / "processed"
        raw = Path(tmp) / "raw"
        (proc / "dataset_v5").mkdir(parents=True)
        (proc / "dataset_v5" / "meta.json").write_text(json.dumps({"version": "v5", "last_week": "2026-11-22"}))
        res = PF_BUILD.build_post_freeze("v5", "2026-12-20", dry_run=True, processed_root=proc, raw_root=raw)
        assert res is None
        assert not (proc / "dataset_v5_post_2026-12-20").exists()

    print("  3. Part C config & dry-run: candidate config differs from v4/v5 in snapshot keys only; "
          "--dry-run writes nothing")


def _write_synthetic_dataset(folder: Path, *, weeks: list[str], head_shift: float = 0.0,
                             extra_well: bool = False, partial_river_week: str | None = None,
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
    for wi, w in enumerate(wk_ts):
        for cid in ("C1", "C2"):
            forcing_rows.append({
                "cell_id": cid, "week": w, "PRELIQ": 5.0 + wi, "PRENEI": 0.0,
                "ETP": 2.0, "EVAP": 1.0, "PE": 3.0 + wi, "DRAINC": 0.5,
                "RUNC": 0.1, "T": 10.0, "SWI": 0.5, "rain": 5.0 + wi,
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
    for wi, w in enumerate(wk_ts):
        pump_rows.append({"code_ouvrage": "F1", "usage": "drinking water", "week": w,
                          "volume_m3": 100.0 + wi, "imputed": True, "imputation": "fill"})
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
            placeholder_weeks_list=[("W1", "2026-11-08"), ("W2", "2026-12-06")],
        )

        meta = PF_BUILD.merge_post_freeze(base_dir, cand_dir, out_dir, base="v5", pull_date="2026-12-20")
        pf = meta["post_freeze"]

        # Static files copied byte-for-byte unchanged.
        for static_name in ("wells.parquet", "gauges.parquet", "pumping_points.parquet",
                            "irrigation_s2_wells.parquet", "splits.json"):
            assert (out_dir / static_name).read_bytes() == (base_dir / static_name).read_bytes(), static_name

        # Check post_freeze record.
        assert pf["pull_date"] == "2026-12-20"
        assert pf["snapshots"] == {
            "piezo_snapshot": "2026-12-20",
            "hydro_snapshot": "2026-12-20",
            "safran_snapshot": "2026-12-20",
        }
        assert pf["base_last_week"] == "2026-11-22"
        assert pf["new_last_week"] == "2026-12-20"  # 2026-12-27 ignored because C2 was missing
        assert pf["appended_weeks"] == 4
        assert abs(pf["shared_max_diff"]["heads_weekly"]["per_column"]["head"] - 0.25) < 1e-12

        # Check every weekly table: frozen rows byte-for-byte identical, appended rows exact, no duplicates.
        base_last = pd.Timestamp("2026-11-22")
        for stem, keys, _ in PF_BUILD.WEEKLY_TABLES:
            b = pd.read_parquet(base_dir / f"{stem}.parquet")
            c = pd.read_parquet(cand_dir / f"{stem}.parquet")
            m = pd.read_parquet(out_dir / f"{stem}.parquet")

            assert not m.duplicated(list(keys)).any(), f"duplicated keys in {stem}"

            b_frozen = b[b["week"] <= base_last].reset_index(drop=True)
            m_frozen = m[m["week"] <= base_last].reset_index(drop=True)
            pd.testing.assert_frame_equal(m_frozen, b_frozen, check_exact=True)

            m_app = m[m["week"] > base_last].reset_index(drop=True)
            assert len(m_app) == pf["rows_appended"][stem], stem
            c_exp = c[(c["week"] > base_last) & (c["week"] <= pd.Timestamp("2026-12-20"))]
            if "code_bss" in c_exp.columns:
                c_exp = c_exp[c_exp["code_bss"].isin(["W1", "W2", "W3"])]
            c_exp = c_exp[list(b.columns)].reset_index(drop=True)
            pd.testing.assert_frame_equal(m_app, c_exp, check_exact=True)

        # Verify partial 2026-11-29 river row (q_m3s=99.0, 2 days) was replaced by candidate's full 7-day row.
        riv = pd.read_parquet(out_dir / "rivers_weekly.parquet")
        r29 = riv[(riv["week"] == pd.Timestamp("2026-11-29")) & (riv["code_station"] == "G1")]
        assert len(r29) == 1 and int(r29["n_days"].iloc[0]) == 7 and abs(r29["q_m3s"].iloc[0] - 2.8) < 1e-12

    print("  4. Part C synthetic merge: frozen rows byte-for-byte unchanged, appended rows exact, "
          "no duplicates, incomplete forcing & extra well excluded, post_freeze record verified")


# ---------------------------------------------------------------------------
# 4. Part D: guards, window/well rules, and hand-made scoring maths
# ---------------------------------------------------------------------------

def test_scoring_guards_and_maths():
    # Refusal without --confirmed
    rc = PF_SCORE.main(["score", "--pull-date", "2026-12-20"])
    assert rc != 0, "score must refuse without --confirmed"

    # Window rule: < 4 weeks refused, >= 4 weeks accepted
    try:
        PF_SCORE.post_freeze_window("2026-11-22", "2026-12-13")
    except ValueError as exc:
        assert "4" in str(exc)
    else:
        raise AssertionError("Window of 3 weeks must be refused")

    win = PF_SCORE.post_freeze_window("2026-11-22", "2026-12-20")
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
    base_heads = pd.DataFrame(tr_rows)
    clim = PF_SCORE.training_climatology(base_heads, "2014-01-01", "2019-12-31")
    # Check week 53 folded into week 52: 2016-01-03 has ISO week 53.
    assert int(pd.Timestamp("2016-01-03").isocalendar().week) == 53
    for ci, (code, _, _, _) in enumerate(well_specs[:6]):
        # Verify exact mean of observed training heads in ISO week 48 (2026-11-29) and 51 (2026-12-20).
        for w in win:
            woy = min(int(w.isocalendar().week), 52)
            sub = base_heads[(base_heads["code_bss"] == code)
                             & (base_heads["week"].dt.isocalendar().week.clip(upper=52) == woy)]
            assert abs(clim.at[code, woy] - sub["head"].mean()) < 1e-12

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
          "and placeholders; exact climatology (W53->W52), RMSE, bias, skill, NSE, SGI, integrity "
          "diff and arms_report log-ratio bootstrap match")


# ---------------------------------------------------------------------------
# 5. Real-data check (no post-freeze rows): copy of dataset_v5 + seed 0 replay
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


def test_real_copy_replays():
    checks = [
        ("v5", PROCESSED / "dataset_v5", ROOT / "results" / "v5" / "p5_M2_D_r1", "2026-11-22"),
        ("v4", PROCESSED / "dataset_v4", ROOT / "results" / "v4" / "p4_B2_D_r1", "2026-10-04"),
    ]
    for base, ds_dir, run_dir, base_last_week in checks:
        assert ds_dir.is_dir(), f"Missing {ds_dir}"
        assert (run_dir / "seed_0.pt").is_file(), f"Missing {run_dir / 'seed_0.pt'}"

        results_base = ROOT / "results" / base
        before = _snapshot_tree(results_base)
        t0 = time.perf_counter()

        with tempfile.TemporaryDirectory(prefix=f"pfe_test_{base}_copy_") as tmp:
            tmp_path = Path(tmp)
            ds_copy = tmp_path / f"dataset_{base}_copy"
            scratch_res = tmp_path / "scratch_results"
            shutil.copytree(ds_dir, ds_copy)

            env = os.environ.copy()
            env["PFE_DATASET"] = base
            env["PFE_DATASET_DIR"] = str(ds_copy)
            env["PFE_RESULTS"] = str(scratch_res)
            env["PYTHONIOENCODING"] = "utf-8"

            code = (
                "import json; from pathlib import Path; "
                "from src.analysis.post_freeze import replay_model_in_process; "
                f"_, int_df, summary = replay_model_in_process(Path({str(run_dir)!r}), {base_last_week!r}, "
                "tol=1e-4, seeds=[0]); "
                "print(json.dumps(summary))"
            )
            out = subprocess.check_output([sys.executable, "-c", code], cwd=ROOT, env=env, text=True)
            summary = json.loads(out)
            assert summary["max_abs_head_m"] <= 1e-4, summary
            assert (scratch_res / "_cache" / "panel.parquet").is_file(), (
                "cache must land in scratch PFE_RESULTS"
            )

        after = _snapshot_tree(results_base)
        assert before == after, f"replay modified files under results/{base}/"
        print(f"  6 ({base}). Real-data copy replay ({run_dir.name} seed 0 on copy of dataset_{base}, "
              f"no rows appended): max |Δhead| = {summary['max_abs_head_m']:.3e} m <= 1e-4 m "
              f"({time.perf_counter() - t0:.1f}s); results/{base}/ unchanged ({len(after)} files verified)")


if __name__ == "__main__":
    test_config_override()
    test_safran_snapshot()
    test_candidate_config_and_dry_run()
    test_post_freeze_merge()
    test_scoring_guards_and_maths()
    test_real_copy_replays()
    print("test_post_freeze: all checks passed")
