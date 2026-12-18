"""Pumping helpers shared by all models.

seasonal_drinking_water: sensitivity variant of dataset_v1's flat drinking-water
profile. The Pastas baselines (docs/notes/step09_baselines.md) showed the flat
profile cannot explain the Pliocene's summer drawdown; 50 % flat + 50 %
following the April-October climatic deficit fits better. Annual totals are
unchanged. When the active dataset folder's ``meta.json`` carries a
``post_freeze`` record (R7.1, docs/analysis_plan_v3.md §9 item 13), each
calendar year's ``annual`` volume and ``tot`` climatic deficit are summed only
over rows up to that table's frozen last week so appending post-freeze weeks
never shifts frozen past inputs; later rows use the same formula with those
frozen denominators. Without a ``post_freeze`` record the function is
byte-for-byte unchanged. canal_series: plain-wide surface irrigation + canal
intakes.
"""
import json

import pandas as pd

from src.config import DATASET_DIR

DS = DATASET_DIR
SEASONAL_SHARE = 0.5


def _post_freeze_cutoffs(ds_dir):
    """Return ``(forcing_cutoff, pumping_cutoff)`` if ``ds_dir/meta.json`` has ``post_freeze``."""
    meta_path = ds_dir / "meta.json"
    if not meta_path.is_file():
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    pf = meta.get("post_freeze")
    if not pf:
        return None
    frozen = pf.get("frozen_last_weeks") or {}
    fallback = pf.get("base_last_week")
    f_last = frozen.get("forcing_weekly", fallback)
    p_last = frozen.get("pumping_weekly", fallback)
    if f_last is None or p_last is None:
        return None
    return pd.Timestamp(f_last), pd.Timestamp(p_last)


def _frozen_year_sum(df, group_col, value_col, cutoff):
    """Per-(group_col, year) sum over rows up to ``cutoff`` (or all rows in later years).

    For every calendar year up to ``cutoff.year``, sums only rows with ``week <= cutoff`` so
    appending post-freeze weeks never changes frozen denominators, while later rows in that
    same partial year reuse those frozen denominators. For calendar years strictly after
    ``cutoff.year`` (where no frozen rows exist), sums the rows present in that year.
    """
    if df.empty:
        return pd.Series(dtype=float, index=df.index)
    frozen_sums = (
        df.loc[df["week"] <= cutoff]
        .groupby([group_col, "year"])[value_col]
        .sum()
    )
    keys = pd.MultiIndex.from_arrays([df[group_col], df["year"]])
    out = pd.Series(keys.map(frozen_sums), index=df.index, dtype=float)
    after_year = df["year"] > cutoff.year
    if after_year.any():
        later_sums = df.loc[after_year].groupby([group_col, "year"])[value_col].transform("sum")
        out.loc[after_year] = later_sums
    return out.fillna(0.0)


def seasonal_drinking_water(pw, pts):
    """Re-spread drinking-water volumes: SEASONAL_SHARE follows the Apr-Oct deficit."""
    cutoffs = _post_freeze_cutoffs(DS)
    f = pd.read_parquet(DS / "forcing_weekly.parquet", columns=["cell_id", "week", "ETP", "rain"])
    f["year"] = f["week"].dt.year
    f["deficit"] = (f["ETP"] - f["rain"]).clip(lower=0)
    f.loc[~f["week"].dt.month.between(4, 10), "deficit"] = 0.0
    if cutoffs is None:
        tot = f.groupby(["cell_id", "year"])["deficit"].transform("sum")
    else:
        tot = _frozen_year_sum(f, "cell_id", "deficit", cutoffs[0])
    f["w"] = f["deficit"] / tot
    d = pw.merge(pts[["code_ouvrage", "cell_id"]], on="code_ouvrage")
    dw = d["usage"] == "drinking water"
    d["year"] = d["week"].dt.year
    if cutoffs is None:
        annual = d[dw].groupby(["code_ouvrage", "year"])["volume_m3"].transform("sum")
    else:
        annual = _frozen_year_sum(d[dw], "code_ouvrage", "volume_m3", cutoffs[1])
    d = d.merge(f[["cell_id", "week", "w"]], on=["cell_id", "week"], how="left")
    flat = d.loc[dw, "volume_m3"]
    d.loc[dw, "volume_m3"] = ((1 - SEASONAL_SHARE) * flat
                              + SEASONAL_SHARE * annual * d.loc[dw, "w"].fillna(0))
    return d[pw.columns]


def canal_series(pw=None, pts=None):
    """Weekly plain-wide surface-water irrigation + canal-intake volume (m3).

    From dataset v3 the points carry a zone and only the plain's intakes count: v2 took
    the whole département (299 instead of 214 Mm3 in 2019), but mountain canals do not
    recharge the plain."""
    if pw is None:
        pw = pd.read_parquet(DS / "pumping_weekly.parquet")
    if pts is None:
        pts = pd.read_parquet(DS / "pumping_points.parquet")
    if "zone" in pts.columns:
        pts = pts[pts["zone"] == "plain"]
    s = pw.merge(pts[["code_ouvrage", "source"]], on="code_ouvrage")
    s = s[(s["source"] == "surface") & s["usage"].isin(["irrigation", "canals"])]
    return s.groupby("week")["volume_m3"].sum()
