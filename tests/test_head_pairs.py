"""Unit and data-oracle checks for CQ13 comparable well pairs (src/kg/head_pairs.py).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_head_pairs

Implements the CQ13 computation checks (docs/competency_questions.md §4, CQ13):
1. Synthetic pair with weekly differences +1, -1, +1, -1 gives 50 % positive, 50 % negative,
   0 % near-zero, median 0, fractions summing to 1 (no head-ordering axiom).
2. Near-zero tolerance boundary (0.05 m): differences inside [-0.05, +0.05] count as near-zero;
   strictly outside count as positive or negative; fractions sum to 1 within 1e-12.
3. Non-overlapping series and under-minimum series (< 26 matched weeks) return exact matched /
   single-well counts and no statistics (all six summary statistics NaN).
4. Placeholder masking excludes suspect placeholder weeks from both counts and statistics.
5. Real v5 data oracle: independently recomputes every pair and training window (train, f25, f50;
   never the test period) directly from bdlisa_vertical_pairs.csv (metadata only),
   heads_weekly.parquet and placeholder_weeks.parquet, and verifies exact agreement with
   src.kg.head_pairs.summaries() and data/interim/head_pairs_v5.parquet.
"""
import numpy as np
import pandas as pd

from src.config import DATASET, DATASET_DIR, INTERIM
from src.kg import head_pairs as HP
from src.kg import pressure


def test_synthetic_alternating():
    """Contract acceptance case: differences +1, -1, +1, -1 give 50% positive, 50% negative."""
    weeks4 = pd.date_range("2018-01-07", periods=4, freq="W-SUN")
    deep4 = pd.Series([10.0, 10.0, 10.0, 10.0], index=weeks4)
    shallow4 = pd.Series([11.0, 9.0, 11.0, 9.0], index=weeks4)

    st4 = HP.pair_window_stats(shallow4, deep4, tol_m=0.05, min_weeks=4)
    assert st4["matched_weeks"] == 4 and st4["shallow_only_weeks"] == 0 and st4["deep_only_weeks"] == 0
    assert np.isclose(st4["frac_positive"], 0.5, atol=1e-12)
    assert np.isclose(st4["frac_negative"], 0.5, atol=1e-12)
    assert np.isclose(st4["frac_near_zero"], 0.0, atol=1e-12)
    assert np.isclose(st4["median_diff_m"], 0.0, atol=1e-12)
    assert np.isclose(st4["frac_positive"] + st4["frac_negative"] + st4["frac_near_zero"], 1.0, atol=1e-12)

    # Repeat +1, -1 to 28 weeks so it passes the default min_weeks=26 threshold as well.
    weeks28 = pd.date_range("2018-01-07", periods=28, freq="W-SUN")
    deep28 = pd.Series(np.full(28, 20.0), index=weeks28)
    shallow28 = pd.Series([21.0 if i % 2 == 0 else 19.0 for i in range(28)], index=weeks28)
    st28 = HP.pair_window_stats(shallow28, deep28)
    assert st28["matched_weeks"] == 28
    assert np.isclose(st28["frac_positive"], 0.5, atol=1e-12)
    assert np.isclose(st28["frac_negative"], 0.5, atol=1e-12)
    assert np.isclose(st28["frac_near_zero"], 0.0, atol=1e-12)
    print("  1. synthetic +1/-1/+1/-1 pair: 50% positive, 50% negative, 0% near-zero (at min_weeks=4 and 26)")


def test_tolerance_and_boundaries():
    """Near-zero tolerance boundary (0.05 m): |d| <= 0.05 -> near-zero; fractions sum to 1."""
    diffs = np.array([0.0, 0.05, -0.05, 0.051, -0.051, 0.5, -0.5, 0.02, -0.02, 0.0])
    weeks = pd.date_range("2018-01-07", periods=len(diffs), freq="W-SUN")
    deep = pd.Series(np.zeros(len(diffs)), index=weeks)
    shallow = pd.Series(diffs, index=weeks)
    st = HP.pair_window_stats(shallow, deep, tol_m=0.05, min_weeks=10)
    assert st["matched_weeks"] == 10
    assert np.isclose(st["frac_positive"], 2 / 10, atol=1e-12)
    assert np.isclose(st["frac_negative"], 2 / 10, atol=1e-12)
    assert np.isclose(st["frac_near_zero"], 6 / 10, atol=1e-12)
    assert np.isclose(st["frac_positive"] + st["frac_negative"] + st["frac_near_zero"], 1.0, atol=1e-12)
    assert st["p10_diff_m"] <= st["median_diff_m"] <= st["p90_diff_m"]
    print("  2. tolerance boundary (0.05 m): near-zero/positive/negative split exact and sums to 1")


def test_non_overlapping_and_under_minimum():
    """Non-overlapping series and < 26 matched weeks give counts only and NaN statistics."""
    w1 = pd.date_range("2015-01-04", periods=30, freq="W-SUN")
    w2 = pd.date_range("2017-01-01", periods=35, freq="W-SUN")
    st_none = HP.pair_window_stats(pd.Series(10.0, index=w1), pd.Series(8.0, index=w2))
    assert (st_none["matched_weeks"], st_none["shallow_only_weeks"], st_none["deep_only_weeks"]) == (0, 30, 35)
    stat_cols = ("median_diff_m", "p10_diff_m", "p90_diff_m", "frac_positive", "frac_negative", "frac_near_zero")
    assert all(pd.isna(st_none[c]) for c in stat_cols), st_none

    w_short = pd.date_range("2018-01-07", periods=25, freq="W-SUN")
    w_extra = pd.date_range("2018-07-01", periods=5, freq="W-SUN")
    st_short = HP.pair_window_stats(
        pd.Series(12.0, index=w_short.append(w_extra)),
        pd.Series(10.0, index=w_short),
        min_weeks=26,
    )
    assert (st_short["matched_weeks"], st_short["shallow_only_weeks"], st_short["deep_only_weeks"]) == (25, 5, 0)
    assert all(pd.isna(st_short[c]) for c in stat_cols), st_short
    print("  3. non-overlapping (0 matched) and under-minimum (25 < 26): counts exact, all stats NaN")


def test_placeholder_masking(tmp_path=None):
    """Suspect placeholder weeks are masked out before pairing."""
    import tempfile
    from pathlib import Path

    weeks = pd.date_range("2018-01-07", periods=30, freq="W-SUN")
    heads = pd.concat([
        pd.DataFrame({"code_bss": "S", "week": weeks, "head": 11.0}),
        pd.DataFrame({"code_bss": "D", "week": weeks, "head": 10.0}),
    ], ignore_index=True)
    # Mark 5 weeks of S as suspect placeholders -> only 25 matched weeks remain (< 26)
    placeholders = pd.DataFrame({"code_bss": "S", "week": weeks[:5]})
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        heads.to_parquet(p / "heads_weekly.parquet", index=False)
        placeholders.to_parquet(p / "placeholder_weeks.parquet", index=False)
        masked = HP.load_masked_heads(p)
    assert len(masked) == 55
    s_ser = masked[masked["code_bss"] == "S"].set_index("week")["head"]
    d_ser = masked[masked["code_bss"] == "D"].set_index("week")["head"]
    st = HP.pair_window_stats(s_ser, d_ser, min_weeks=26)
    assert (st["matched_weeks"], st["shallow_only_weeks"], st["deep_only_weeks"]) == (25, 0, 5)
    assert pd.isna(st["median_diff_m"])
    print("  4. placeholder masking removes flagged weeks before pairing (30 -> 25 matched, stats NaN)")


def test_real_data_oracle():
    """Independent pandas recomputation for all 17 pairs and all 3 training windows on dataset v5."""
    pairs_csv = pd.read_csv(INTERIM / "bdlisa_vertical_pairs.csv")
    heads = pd.read_parquet(DATASET_DIR / "heads_weekly.parquet", columns=["code_bss", "week", "head"])
    heads["week"] = pd.to_datetime(heads["week"])
    ph = pd.read_parquet(DATASET_DIR / "placeholder_weeks.parquet", columns=["code_bss", "week"])
    ph["week"] = pd.to_datetime(ph["week"])
    ph_set = set(zip(ph["code_bss"], ph["week"]))
    heads = heads[~heads.apply(lambda r: (r["code_bss"], r["week"]) in ph_set, axis=1)].dropna(subset=["head"])

    got = HP.summaries()
    pq = HP.out_path()
    assert pq.exists(), f"{pq} not generated yet (run python -m src.kg.head_pairs)"
    saved = pd.read_parquet(pq)
    pd.testing.assert_frame_equal(got, saved)

    wins = pressure.windows()
    assert set(got["window"].unique()) == set(wins)
    assert (got["end"] <= pd.Timestamp("2019-12-31")).all(), "test period leaked into head_pairs!"
    assert len(got) == len(pairs_csv) * len(wins)

    # Check pair types: <= 100 m -> SameSiteCandidate, > 100 m -> NearbyComparison, never DocumentedSameSite
    uniq = got.drop_duplicates(["shallow", "deep"])
    assert (uniq["pair_type"] != "DocumentedSameSite").all()
    assert ((uniq["distance_m"] <= 100.0) == (uniq["pair_type"] == "SameSiteCandidate")).all()
    assert int((uniq["pair_type"] == "SameSiteCandidate").sum()) == 2
    assert int((uniq["pair_type"] == "NearbyComparison").sum()) == 15

    # Independent pandas check for every pair and every window
    checked = 0
    for wname, (t0, t1) in wins.items():
        h_win = heads[(heads["week"] >= t0) & (heads["week"] <= t1)]
        piv = h_win.pivot(index="week", columns="code_bss", values="head")
        for _, pr in pairs_csv.iterrows():
            row = got[(got["shallow"] == pr["shallow"]) & (got["deep"] == pr["deep"]) & (got["window"] == wname)]
            assert len(row) == 1
            row = row.iloc[0]
            s_ok = piv[pr["shallow"]].notna() if pr["shallow"] in piv.columns else pd.Series(False, index=piv.index)
            d_ok = piv[pr["deep"]].notna() if pr["deep"] in piv.columns else pd.Series(False, index=piv.index)
            both = s_ok & d_ok
            n_match = int(both.sum())
            n_s_only = int((s_ok & ~d_ok).sum())
            n_d_only = int((~s_ok & d_ok).sum())
            assert (row["matched_weeks"], row["shallow_only_weeks"], row["deep_only_weeks"]) == (
                n_match, n_s_only, n_d_only
            ), (wname, pr["shallow"], pr["deep"])
            if n_match >= 26:
                diff = (piv.loc[both, pr["shallow"]] - piv.loc[both, pr["deep"]]).to_numpy()
                assert np.isclose(row["median_diff_m"], np.median(diff), atol=1e-12)
                assert np.isclose(row["p10_diff_m"], np.quantile(diff, 0.10), atol=1e-12)
                assert np.isclose(row["p90_diff_m"], np.quantile(diff, 0.90), atol=1e-12)
                fp = float((diff > 0.05).mean())
                fn = float((diff < -0.05).mean())
                fz = float((np.abs(diff) <= 0.05).mean())
                assert np.isclose(row["frac_positive"], fp, atol=1e-12)
                assert np.isclose(row["frac_negative"], fn, atol=1e-12)
                assert np.isclose(row["frac_near_zero"], fz, atol=1e-12)
                assert abs((row["frac_positive"] + row["frac_negative"] + row["frac_near_zero"]) - 1.0) <= 1e-12
            else:
                assert pd.isna(row["median_diff_m"])
            checked += 1

    print(
        f"  5. real data ({DATASET}): {checked} pair-window rows (17 pairs x 3 windows, train <= 2019-12-31) "
        f"reproduce independent pandas oracle exactly; types: 2 SameSiteCandidate, 15 NearbyComparison, "
        f"0 DocumentedSameSite"
    )


def main():
    test_synthetic_alternating()
    test_tolerance_and_boundaries()
    test_non_overlapping_and_under_minimum()
    test_placeholder_masking()
    test_real_data_oracle()
    print("test_head_pairs: all checks passed")


if __name__ == "__main__":
    main()
