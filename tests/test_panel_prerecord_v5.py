"""Checks for the v5 pre-record training-mean fill in the feature panel and Taccari nodes.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_panel_prerecord_v5
    PYTHONIOENCODING=utf-8 PFE_DATASET=v4 .venv/bin/python -m tests.test_panel_prerecord_v5

Implements the checks for T109 (docs/analysis_plan_v3.md §3 point 6 and §9 item 3):
- Helper checks: separate pumping/canal record starts, internal zeros preserved, zero-pumping
  wells stay 0, and R3 sub-window means.
- Cache record checks: an old v5 record without `prerecord="train_mean"` is refused (forcing
  `build_panel(refresh=True)`), while a v4 record without `prerecord` is still accepted.
- Dataset v5: pre-record weeks of `pump_gw`, `canal`, and their 4/13/52-week rolling means
  equal each well's training-window mean; raw columns from the record start onward equal the
  unmasked zero-filled series bit for bit; R3 `f25` and `f50` use their own training windows;
  Taccari's pumping fields and plain canal node follow the same rule before `pumping_features`.
- Dataset v4: a fresh rebuild in a temporary cache directory matches the frozen v4 panels
  bit for bit, and Taccari's nodes keep their exact pre-record zero fill.

No model is fitted, and no file under `data/` or `results/` is modified by this test.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.config import DATASET, DATASET_DIR, R3_STARTS
from src.dataset.load import _pumping_near_wells
from src.dataset.pumping import canal_series, seasonal_drinking_water
from src.models import features as F
from src.models import lstm, routing, taccari
from src.models.manifest import dataset_hashes


def assert_bits(left, right, label=""):
    left_arr = np.asarray(left)
    right_arr = np.asarray(right)
    assert left_arr.shape == right_arr.shape and left_arr.dtype == right_arr.dtype, (
        label, left_arr.shape, right_arr.shape, left_arr.dtype, right_arr.dtype
    )
    if left_arr.dtype == object:
        assert np.array_equal(left_arr, right_arr), label
    else:
        assert left_arr.tobytes() == right_arr.tobytes(), label


def test_helper_rules():
    """Pre-record NaN -> training mean; internal zeros kept; zero-training nodes stay 0."""
    weeks = pd.date_range("2002-12-15", periods=8, freq="W-SUN")
    # Record starts at index 2 (2002-12-29); index 4 is an internal zero; training is indices 3..7.
    start = weeks[2]
    train_mask = pd.Series([False, False, False, True, True, True, True, True], index=weeks)
    f25_mask = pd.Series([False, False, False, False, False, True, True, True], index=weeks)
    raw = pd.Series([0.0, 0.0, 10.0, 2.0, 0.0, 6.0, 8.0, 4.0], index=weeks)

    filled_full = F._fill_prerecord(raw, start, train_mask)
    expected_full = raw.loc[train_mask].mean()  # (2 + 0 + 6 + 8 + 4) / 5 = 4.0
    assert np.allclose(filled_full.iloc[:2], expected_full)
    assert filled_full.iloc[4] == 0.0  # internal zero inside record stays zero
    assert_bits(filled_full.iloc[2:], raw.iloc[2:], "helper post-record")

    filled_f25 = F._fill_prerecord(raw, start, f25_mask)
    expected_f25 = raw.loc[f25_mask].mean()  # (6 + 8 + 4) / 3 = 6.0
    assert np.allclose(filled_f25.iloc[:2], expected_f25)
    assert expected_f25 != expected_full

    # Zero pumping in training window -> pre-record stays 0.0.
    zero_raw = pd.Series(0.0, index=weeks)
    filled_zero = F._fill_prerecord(zero_raw, start, train_mask)
    assert (filled_zero == 0.0).all()

    # Taccari numpy helper agrees on the same series and sub-window.
    t_full = taccari._fill_prerecord(raw.to_numpy(), weeks, start, np.flatnonzero(train_mask))
    t_f25 = taccari._fill_prerecord(raw.to_numpy(), weeks, start, np.flatnonzero(f25_mask))
    t_zero = taccari._fill_prerecord(zero_raw.to_numpy(), weeks, start, np.flatnonzero(train_mask))
    assert_bits(t_full, filled_full.to_numpy(), "taccari helper full")
    assert_bits(t_f25, filled_f25.to_numpy(), "taccari helper f25")
    assert (t_zero == 0.0).all()

    # Separate canal start later than pumping start must not inherit pumping's boundary.
    later_canal = taccari._fill_prerecord(raw.to_numpy(), weeks, weeks[4], np.flatnonzero(train_mask))
    expected_later = raw.iloc[4:].mean()  # (0 + 6 + 8 + 4) / 4 = 4.5 (index 3 is before canal start!)
    assert np.allclose(later_canal[:4], expected_later)
    assert_bits(later_canal[4:], raw.to_numpy()[4:], "later canal post-record")
    print("  helper rules: full mean, R3 sub-window, internal zero, zero-train and separate start pass")


def test_cache_record():
    """An old v5 record (missing prerecord) forces a rebuild; a v4 record does not."""
    hashes = dataset_hashes()
    with TemporaryDirectory(prefix="T109_cache_", dir="/tmp") as tmp:
        cache = Path(tmp) / "panel.parquet"
        pd.DataFrame({"code_bss": ["W1"], "week": [pd.Timestamp("2010-01-03")]}).to_parquet(
            cache, index=False
        )
        old_record = {"dataset": DATASET, "train_start": None, "dataset_files_sha256_16": hashes}
        cache.with_suffix(".json").write_text(json.dumps(old_record, indent=1))

        if DATASET >= "v5":
            # Missing prerecord field must fail check_panel_cache and build_panel(refresh=False).
            for bad_rec in (old_record, old_record | {"prerecord": "zero"}):
                cache.with_suffix(".json").write_text(json.dumps(bad_rec, indent=1))
                try:
                    F.check_panel_cache(cache)
                except RuntimeError as exc:
                    assert "prerecord" in str(exc) and "build_panel(refresh=True)" in str(exc)
                else:
                    raise AssertionError(f"Old v5 record was accepted: {bad_rec}")
                with patch.object(F, "CACHE", cache):
                    try:
                        F.build_panel(refresh=False)
                    except RuntimeError as exc:
                        assert "prerecord" in str(exc)
                    else:
                        raise AssertionError("build_panel(refresh=False) accepted old v5 cache")

            # Valid v5 record with prerecord="train_mean" passes and reads the cached parquet.
            good_rec = old_record | {"prerecord": F.PRERECORD_RULE}
            cache.with_suffix(".json").write_text(json.dumps(good_rec, indent=1))
            F.check_panel_cache(cache)
            with patch.object(F, "CACHE", cache):
                got = F.build_panel(refresh=False)
            assert list(got["code_bss"]) == ["W1"]

            # Real rebuilt v5 caches carry prerecord="train_mean" and pass check_panel_cache.
            for stem in ("panel", "panel_f25", "panel_f50"):
                real_cache = F.CACHE.with_name(f"{stem}.parquet")
                assert real_cache.is_file(), f"missing rebuilt v5 cache {real_cache}"
                meta = json.loads(real_cache.with_suffix(".json").read_text())
                assert meta.get("prerecord") == F.PRERECORD_RULE, (stem, meta)
                F.check_panel_cache(real_cache)
            print("  v5 cache record: old/zero records rejected; train_mean accepted; real caches valid")
        else:
            # v4 record without prerecord field passes and reads cache without rebuilding.
            F.check_panel_cache(cache)
            with patch.object(F, "CACHE", cache):
                got = F.build_panel(refresh=False)
            assert list(got["code_bss"]) == ["W1"]

            # Dataset file hash mismatch still fails on v4.
            bad_hash = dict(hashes)
            first_key = next(iter(bad_hash))
            bad_hash[first_key] = "0" * 16
            cache.with_suffix(".json").write_text(
                json.dumps(old_record | {"dataset_files_sha256_16": bad_hash}, indent=1)
            )
            try:
                F.check_panel_cache(cache)
            except RuntimeError as exc:
                assert first_key in str(exc)
            else:
                raise AssertionError("Mismatched dataset hash was accepted on v4")

            # Real v4 cache passes check_panel_cache (predates .json record).
            F.check_panel_cache(F.CACHE)
            print("  v4 cache record: record without prerecord accepted; hash mismatch still rejected")


def _raw_zero_panel_volumes(wells, weeks):
    """Unmasked zero-filled pump_gw (thousand m3/week) and canal (Mm3/week) per well."""
    pw = pd.read_parquet(DATASET_DIR / "pumping_weekly.parquet")
    pts = pd.read_parquet(DATASET_DIR / "pumping_points.parquet")
    near = _pumping_near_wells(wells, seasonal_drinking_water(pw, pts)).fillna(0.0)
    gcols = [c for c in near.columns if c.startswith("pump_gr_")]
    canal_raw = canal_series(pw, pts)
    canal_zero = canal_raw.reindex(weeks).fillna(0.0) / 1e6
    gw_by_well = {}
    idx0 = set(near.index.get_level_values(0))
    for code in wells["code_bss"]:
        if code in idx0:
            gw_by_well[code] = near.loc[code][gcols].sum(axis=1).reindex(weeks).fillna(0.0) / 1e3
        else:
            gw_by_well[code] = pd.Series(0.0, index=weeks)
    return gw_by_well, canal_zero, pw, pts, canal_raw


def test_v5_panel():
    """Verify v5 full, f25 and f50 panels against training-window means and raw post-record values."""
    splits = json.loads((DATASET_DIR / "splits.json").read_text())
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    P_full = F.build_panel()
    P_f25 = F.build_panel(train_start=R3_STARTS["f25"])
    P_f50 = F.build_panel(train_start=R3_STARTS["f50"])

    weeks = pd.DatetimeIndex(sorted(P_full["week"].unique()))
    gw_zero, canal_zero, pw, pts, canal_raw = _raw_zero_panel_volumes(wells, weeks)
    pumping_start, canal_start = routing.volume_record_starts(pw, canal_raw)
    assert pumping_start == pd.Timestamp("2003-01-05") and canal_start == pd.Timestamp("2003-01-05")

    pre_p_mask = weeks < pumping_start
    pre_c_mask = weeks < canal_start
    assert pre_p_mask.sum() == 678 and pre_c_mask.sum() == 678

    for label, P, start_str in (
        ("full", P_full, None),
        ("f25", P_f25, R3_STARTS["f25"]),
        ("f50", P_f50, R3_STARTS["f50"]),
    ):
        train_w = (weeks >= pd.Timestamp(start_str or splits["train"][0])) & (
            weeks <= pd.Timestamp(splits["train"][1])
        )
        want_canal_mean = float(canal_zero.loc[train_w].mean())
        zero_wells = 0
        for code, g in P.groupby("code_bss", sort=False):
            g = g.sort_values("week")
            raw_gw = gw_zero[code]
            want_gw_mean = float(raw_gw.loc[train_w].mean())
            if want_gw_mean == 0.0:
                zero_wells += 1

            # Pre-record weeks equal the well's training-window mean in raw AND rolling columns.
            for col in ("pump_gw", "pump_gw_m4", "pump_gw_m13", "pump_gw_m52"):
                vals = g[col].to_numpy()
                assert np.isfinite(vals).all(), (label, code, col)
                np.testing.assert_allclose(vals[pre_p_mask], want_gw_mean, rtol=1e-12, atol=1e-12)
            for col in ("canal", "canal_m4", "canal_m13", "canal_m52"):
                vals = g[col].to_numpy()
                assert np.isfinite(vals).all(), (label, code, col)
                np.testing.assert_allclose(vals[pre_c_mask], want_canal_mean, rtol=1e-12, atol=1e-12)

            # Raw columns from the record start onward are bit-for-bit identical to zero-filled source.
            assert_bits(g["pump_gw"].to_numpy()[~pre_p_mask], raw_gw.to_numpy()[~pre_p_mask],
                        f"{label} {code} pump_gw post")
            assert_bits(g["canal"].to_numpy()[~pre_c_mask], canal_zero.to_numpy()[~pre_c_mask],
                        f"{label} {code} canal post")

            # Rolling columns match rolling(k, min_periods=1).mean() of the filled raw series everywhere.
            for base in ("pump_gw", "canal"):
                s = g[base]
                for k in (4, 13, 52):
                    expected_roll = s.rolling(k, min_periods=1).mean().to_numpy()
                    assert_bits(g[f"{base}_m{k}"].to_numpy(), expected_roll, f"{label} {code} {base}_m{k}")
        print(f"  v5 panel [{label}]: 65 wells checked, {zero_wells} zero-train pump_gw wells, "
              f"pre-record canal={want_canal_mean:.4f} Mm3/wk")

    # R3 f25 pre-record values must reflect f25's own window, distinct from full training window.
    pre_full = P_full[P_full["week"] < pumping_start].sort_values(["code_bss", "week"])
    pre_f25 = P_f25[P_f25["week"] < pumping_start].sort_values(["code_bss", "week"])
    assert not np.allclose(pre_full["canal"].to_numpy(), pre_f25["canal"].to_numpy())
    assert not np.allclose(pre_full["pump_gw"].to_numpy(), pre_f25["pump_gw"].to_numpy())
    assert not np.allclose(pre_full["pump_gw_m52"].to_numpy(), pre_f25["pump_gw_m52"].to_numpy())
    print("  v5 panel R3: f25 pre-record means differ from full training window as expected")


def test_v5_taccari():
    """Verify Taccari's pumping fields and plain canal node on v5 (full and R3 f25)."""
    P = F.build_panel()
    Pm = P[P["mu"].notna()]
    data = lstm.arrays(Pm)
    codes, weeks = data[0], pd.DatetimeIndex(data[1])
    train_cols = np.flatnonzero(data[4][0] == "train")
    f25_cols = np.flatnonzero((data[4][0] == "train") & (weeks >= pd.Timestamp(R3_STARTS["f25"])))

    nodes_full = taccari.exogenous_nodes(Pm, codes, weeks, train_cols)
    nodes_f25 = taccari.exogenous_nodes(Pm, codes, weeks, train_cols, fill_cols=f25_cols)

    # Independent unmasked raw reference for pumping fields and canal.
    pw = pd.read_parquet(DATASET_DIR / "pumping_weekly.parquet")
    pts = pd.read_parquet(DATASET_DIR / "pumping_points.parquet")
    canal_raw = canal_series(pw, pts)
    pumping_start, canal_start = routing.volume_record_starts(pw, canal_raw)
    pre_p = np.asarray(weeks < pumping_start)
    pre_c = np.asarray(weeks < canal_start)

    gpts = pts[pts["source"] == "groundwater"].copy()
    gxy = taccari._xy(gpts["longitude"], gpts["latitude"])
    k = taccari.FIELD_KM * 1000
    gpts["field"] = [f"field:{int(x // k)}_{int(y // k)}" for x, y in gxy]
    sp = seasonal_drinking_water(pw, pts).merge(gpts[["code_ouvrage", "field"]], on="code_ouvrage")
    vol = sp.groupby(["field", "week"])["volume_m3"].sum().unstack("field").reindex(weeks).fillna(0)
    canal_zero = canal_raw.reindex(weeks).fillna(0).to_numpy() / 1e6

    for label, nodes, wcols in (("full", nodes_full, train_cols), ("f25", nodes_f25, f25_cols)):
        by_name = {name: (typ, feats) for name, typ, _, _, feats in nodes}
        p_names = [n for n, (t, _) in by_name.items() if t == "pumping"]
        assert len(p_names) > 0
        zero_fields = 0
        for fld in p_names:
            feats = by_name[fld][1]
            raw_v = vol[fld].to_numpy() / 1e3
            want_mean = float(raw_v[wcols].mean())
            if want_mean == 0.0:
                zero_fields += 1
            want_log = np.log1p(want_mean)
            # Pre-record: logvol and logvol_m52 equal log1p(training-window mean of raw volume).
            np.testing.assert_allclose(feats["logvol"][pre_p], want_log, rtol=1e-12, atol=1e-12)
            np.testing.assert_allclose(feats["logvol_m52"][pre_p], want_log, rtol=1e-12, atol=1e-12)
            # Post-record raw logvol identical bit for bit to unmasked zero-filled series.
            assert_bits(feats["logvol"][~pre_p], np.log1p(raw_v)[~pre_p], f"taccari {label} {fld} post")
            # Rolling 52-week mean matches filled logvol everywhere.
            want_m52 = pd.Series(feats["logvol"]).rolling(52, min_periods=1).mean().to_numpy()
            assert_bits(feats["logvol_m52"], want_m52, f"taccari {label} {fld} m52")

        # Plain canal node.
        canal_vals = by_name["canal:plain"][1]["canal"]
        want_c_mean = float(canal_zero[wcols].mean())
        np.testing.assert_allclose(canal_vals[pre_c], want_c_mean, rtol=1e-12, atol=1e-12)
        assert_bits(canal_vals[~pre_c], canal_zero[~pre_c], f"taccari {label} canal post")
        print(f"  v5 taccari [{label}]: {len(p_names)} pumping fields ({zero_fields} zero-train) + "
              f"canal:plain (pre-record={want_c_mean:.4f} Mm3/wk) pass")

    # Full prepare() finite and R3 train_start changes pre-record exogenous inputs.
    td_full = taccari.prepare(Pm, data)
    P_f25 = F.build_panel(train_start=R3_STARTS["f25"])
    Pm_f25 = P_f25[P_f25["mu"].notna()]
    td_f25 = taccari.prepare(Pm_f25, lstm.arrays(Pm_f25), train_start=R3_STARTS["f25"])
    assert np.isfinite(td_full[2]).all() and np.isfinite(td_f25[2]).all()
    canal_idx_full = td_full[0].index("canal:plain")
    canal_idx_f25 = td_f25[0].index("canal:plain")
    assert not np.allclose(td_full[2][canal_idx_full, pre_c], td_f25[2][canal_idx_f25, pre_c])
    print(f"  v5 taccari prepare: X {td_full[2].shape} finite; R3 f25 train_start verified")


def test_v4_unchanged():
    """Verify v4 panel rebuild and Taccari nodes match the frozen v4 outputs bit for bit."""
    assert not F.PRERECORD_TRAIN_MEAN and not taccari.PRERECORD_TRAIN_MEAN
    # 1. Rebuild v4 panel and panel_f25 in a temp dir and compare bit for bit to frozen v4 caches.
    with TemporaryDirectory(prefix="T109_v4_", dir="/tmp") as tmp:
        tmp_cache = Path(tmp) / "panel.parquet"
        for stem, start in (("panel", None), ("panel_f25", R3_STARTS["f25"])):
            frozen = pd.read_parquet(F.CACHE.with_name(f"{stem}.parquet"))
            with patch.object(F, "CACHE", tmp_cache):
                rebuilt = F.build_panel(refresh=True, train_start=start)
                rec = json.loads(
                    (tmp_cache.with_name(f"{stem}.json")).read_text()
                )
            assert "prerecord" not in rec, f"v4 record should not write prerecord: {rec}"
            assert list(rebuilt.columns) == list(frozen.columns)
            assert len(rebuilt) == len(frozen)
            for col in frozen.columns:
                assert_bits(rebuilt[col].to_numpy(), frozen[col].to_numpy(), f"v4 {stem} {col}")
            print(f"  v4 {stem}: fresh rebuild matches frozen cache bit for bit ({rebuilt.shape})")

    # 2. Taccari exogenous nodes on v4 keep exact pre-record zero fill.
    P = F.build_panel()
    Pm = P[P["mu"].notna()]
    data = lstm.arrays(Pm)
    codes, weeks = data[0], pd.DatetimeIndex(data[1])
    train_cols = np.flatnonzero(data[4][0] == "train")
    nodes = taccari.exogenous_nodes(Pm, codes, weeks, train_cols)
    td = taccari.prepare(Pm, data)
    assert np.isfinite(td[2]).all()

    pw = pd.read_parquet(DATASET_DIR / "pumping_weekly.parquet")
    pts = pd.read_parquet(DATASET_DIR / "pumping_points.parquet")
    canal_raw = canal_series(pw, pts)
    pumping_start, canal_start = routing.volume_record_starts(pw, canal_raw)
    pre_p = np.asarray(weeks < pumping_start)
    pre_c = np.asarray(weeks < canal_start)
    assert pre_p.any() and pre_c.any()

    by_name = {name: (typ, feats) for name, typ, _, _, feats in nodes}
    for name, (typ, feats) in by_name.items():
        if typ == "pumping":
            assert (feats["logvol"][pre_p] == 0.0).all(), name
            assert (feats["logvol_m52"][pre_p] == 0.0).all(), name
        elif typ == "canal":
            assert (feats["canal"][pre_c] == 0.0).all(), name
            assert_bits(feats["canal"], canal_raw.reindex(weeks).fillna(0).to_numpy() / 1e6, "v4 canal")
    print(f"  v4 taccari: {len(nodes)} exogenous nodes keep exact pre-record zeros; X {td[2].shape} finite")


if __name__ == "__main__":
    started = time.perf_counter()
    checks = [test_helper_rules, test_cache_record]
    if DATASET == "v5":
        checks += [test_v5_panel, test_v5_taccari]
    else:
        assert DATASET == "v4", f"run with PFE_DATASET=v4 or v5 (got {DATASET!r})"
        checks += [test_v4_unchanged]
    for check in checks:
        began = time.perf_counter()
        check()
        print(f"  {check.__name__}: passed ({time.perf_counter() - began:.2f}s)", flush=True)
    print(f"test_panel_prerecord_v5 ({DATASET}): all checks passed ({time.perf_counter() - started:.2f}s)")
