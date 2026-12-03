"""Shared feature panel for the machine-learning baselines (one row per well x week).

Every ML model reads the same panel, so differences come from the model, not
from the inputs. Built from dataset_v1 with the *seasonal* drinking-water
profile (the better assumption, see docs/notes/step09_baselines.md).

    from src.models.features import build_panel
    P = build_panel()          # cached in results/_cache/panel.parquet

Columns
    keys        code_bss, week, split, fold, core, group
    target      head (m NGF); z = per-well z-score with *training* mean/sd
    dynamic     weekly forcings + rolling means over ROLL_WEEKS (groundwater
                remembers: 1 month to 2 years), climatic deficit, local
                groundwater pumping (3 km), plain-wide canal volume, season
    static      altitude, investigation depth, x, y, aquifer group code, artesian share
    rivers      (dataset v3 on) log discharge of the Têt in the plain, the Agly, the Tech
                and of the main-stem gauge nearest to the well, plus 13/52-week means
For the forecast task, `lagged_panel(P, h)` shifts every input to the issue
week t-h and adds the observed head anomaly known at t-h. This is a hindcast,
not an operational forecast: the observed heads are causal, but the inputs are
the reconstructed series, and some use information from after t-h (weekly
pumping spreads an annual total with weights normalised over the whole year,
river gaps are interpolated between both ends, imputed years use later means).
See docs/analysis_plan.md (information availability).

Regime R3 (less data), from dataset v4: `build_panel(train_start=...)` computes
the per-well statistics (mu, sd, the climatology, the artesian share) from
[train_start, end of training] only, so a run trained on the last 25 % of the
period does not inherit them from the earlier years. v1-v3 runs only masked
the loss (kept as they were, for reproducibility).

Pre-record volumes, from dataset v5 (docs/analysis_plan_v3.md §3 point 6, §9 item 3):
weeks before the first pumping week (for `pump_gw`) and before the first canal week
(for `canal`, from `routing.volume_record_starts`) are unknown, not zero. They are
marked NaN and filled with each well's training-window mean (the same window as mu/sd)
before the rolling means are computed, while missing volumes inside a record keep
their zero fill. Datasets v1-v4 stay unchanged.
"""
import hashlib
import json

import geopandas as gpd
import numpy as np
import pandas as pd

from src.config import CRS_L93, CRS_WGS84, DATASET, INTERIM, R3_STARTS
from src.dataset.load import FORCING_VARS, _pumping_near_wells
from src.dataset.pumping import canal_series, seasonal_drinking_water
from src.models.evaluate import DS, RESULTS
from src.models.manifest import dataset_hashes

ROLL_WEEKS = (4, 13, 26, 52, 104)
ROLL_VARS = ("rain", "ETP", "PE", "DRAINC", "deficit")
GROUP_CODE = {"recent alluvium": 0, "ancient alluvium": 1, "Pliocene multilayer": 2,
              "Corbières karst": 3, "other": 4}
STATIC = ["altitude_station", "profondeur_investigation", "x", "y", "group_code",
          "pct_days_artesian"]
CACHE = RESULTS / "_cache" / "panel.parquet"
# River inputs from dataset v3 (v1/v2 panels stay as they were). Main-stem gauges with a
# full 2005-2026 record (dataset gauges.parquet): the Têt in the plain at Perpignan
# Pont-Joffre, the Agly at Estagel, the Tech at Argelès Pont d'Elne; plus Têt at Rodès and
# Tech at Le Boulou as candidates for the nearest gauge.
WITH_RIVERS = DATASET >= "v3"
R3_WINDOW_STATS = DATASET >= "v4"
PRERECORD_TRAIN_MEAN = DATASET >= "v5"
PRERECORD_RULE = "train_mean"
RIVERS = {"river_tet": "Y047403001", "river_agly": "Y066404001", "river_tech": "Y028406001"}
NEAR_CANDIDATES = ["Y047403001", "Y046403001", "Y066404001", "Y027401001", "Y028406001"]


def _split_labels(weeks, splits):
    lab = pd.Series("warmup", index=weeks)
    for name in ("train", "validation", "test"):
        a, b = splits[name]
        lab[(weeks >= a) & (weeks <= b)] = name
    return lab


def _fill_prerecord(series, record_start, train_weeks):
    """Mark weeks before `record_start` as unknown (NaN), then fill with the training-window mean.

    Weeks from `record_start` onward keep their values (including zeros where nothing was pumped).
    A well with no pumping in the training window has a training mean of 0, so pre-record weeks stay 0.
    """
    before = series.index < pd.Timestamp(record_start)
    if not before.any():
        return series
    out = series.astype(float).copy()
    out.loc[before] = np.nan
    mean = out.loc[train_weeks].mean()
    return out.fillna(0.0 if pd.isna(mean) else float(mean))


RIVER_RULES = ("legacy", "declared")
MAX_RIVER_GAP = 8      # weeks: a shorter internal gap is interpolated between both ends (§7b)


def _short_gaps_interpolated(v, max_gap=MAX_RIVER_GAP):
    """Linear interpolation of the internal runs of missing values of at most `max_gap` weeks only
    (both ends observed); longer runs and runs at either end stay missing."""
    v = v.copy()
    miss = np.isnan(v)
    i, n = 0, len(v)
    while i < n:
        if not miss[i]:
            i += 1
            continue
        j = i
        while j < n and miss[j]:
            j += 1
        if i > 0 and j < n and j - i <= max_gap:
            v[i:j] = np.interp(np.arange(i, j), [i - 1, j], [v[i - 1], v[j]])
        i = j
    return v


def river_series(weeks, train_end, rule="declared", train_start=None):
    """log(1 + weekly mean discharge) per candidate gauge, with the gap rule of analysis plan §7b.

    rule "declared" (from 2026-11-20, astra review point 2): an internal gap of at most 8 weeks is
    interpolated between both ends; every other missing week (longer gaps, the ends of a record) gets
    the gauge's median for that week of the year over the weeks *observed* in the training window
    [train_start, train_end] (default: the dataset's training split, 2005-2019).
    rule "legacy" (the code until 2026-11-20): pandas' interpolate(limit=8) also filled the first 8
    weeks of a longer gap, toward its far end: Y047403001 (the Têt at Perpignan) misses 59 weeks from
    2021-09-12 to 2022-10-23, so its first 8 validation weeks leaned on a test-period observation;
    Y046403001 misses 11 weeks in 2005. Its median also counted the warm-up years (2000-2004) and
    interpolated values. Kept for what was built with it: the cached panels of the baselines of
    record (`build_panel`) and the twin, which pins it so that its worlds keep one input."""
    if rule not in RIVER_RULES:
        raise ValueError(f"unknown river gap rule {rule!r}: {RIVER_RULES}")
    r = pd.read_parquet(DS / "rivers_weekly.parquet")
    weeks = pd.DatetimeIndex(weeks)
    woy = pd.Series(weeks.isocalendar().week.clip(upper=52).to_numpy(), index=weeks)
    if rule == "declared" and train_start is None:
        train_start = json.loads((DS / "splits.json").read_text())["train"][0]
    out = {}
    for code in sorted(set(NEAR_CANDIDATES) | set(RIVERS.values())):
        s = np.log1p(r[r["code_station"] == code].set_index("week")["q_m3s"]).reindex(weeks)
        out[code] = fill_river_gaps(s, woy, train_end, rule, train_start)
    return pd.DataFrame(out, index=weeks)


def fill_river_gaps(s, woy, train_end, rule="declared", train_start=None):
    """One gauge's weekly series (missing weeks NaN) filled by `rule` (see river_series)."""
    weeks = s.index
    if rule == "legacy":
        s = s.interpolate(limit=8, limit_area="inside")
        clim = s[weeks <= train_end].groupby(woy[weeks <= train_end]).median()
        return s.fillna(woy.map(clim))
    window = s.notna() & (weeks >= pd.Timestamp(train_start)) & (weeks <= pd.Timestamp(train_end))
    clim = s[window].groupby(woy[window]).median()
    filled = pd.Series(_short_gaps_interpolated(s.to_numpy(dtype=float)), index=weeks)
    return filled.fillna(woy.map(clim))


def nearest_gauge(wells):
    g = pd.read_parquet(DS / "gauges.parquet").set_index("code_station").loc[NEAR_CANDIDATES]
    gx = gpd.GeoSeries(gpd.points_from_xy(g["longitude_station"], g["latitude_station"]),
                       crs=CRS_WGS84).to_crs(CRS_L93)
    wx = gpd.GeoSeries(gpd.points_from_xy(wells["x"], wells["y"]), crs=CRS_WGS84).to_crs(CRS_L93)
    d = np.hypot(wx.x.to_numpy()[:, None] - gx.x.to_numpy()[None],
                 wx.y.to_numpy()[:, None] - gx.y.to_numpy()[None])
    return dict(zip(wells["code_bss"], np.array(NEAR_CANDIDATES)[d.argmin(axis=1)]))


LAND_USE = {"on": "demand_main_m3", "placebo": "demand_main_placebo_m3", "wide": "demand_wide_m3",
            "frozen": "demand_main_frozen_m3"}
LU_COLS = ["crop_demand", "crop_demand_m4", "crop_demand_m13", "crop_demand_m52"]


def land_use_content_sha(P):
    """sha256 (16 hex) of the land-use columns of a panel, independent of row order."""
    d = P[["code_bss", "week"] + LU_COLS].sort_values(["code_bss", "week"])
    h = hashlib.sha256()
    h.update("\n".join(d["code_bss"].astype(str)).encode())
    h.update(d["week"].to_numpy().astype("datetime64[ns]").astype("int64").tobytes())
    h.update(np.ascontiguousarray(d[LU_COLS].to_numpy(dtype="float64")).tobytes())
    return h.hexdigest()[:16]


def _sha16(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()[:16]


def lu_cache_path(land_use, train_start=None):
    window = {v: k for k, v in R3_STARTS.items()}.get(train_start) if train_start else None
    stem = f"panel_{window}" if window else "panel"
    return CACHE.with_name(f"{stem}_lu_{land_use}.parquet")


def land_use_identity(land_use, train_start=None):
    """The identity record of a land-use panel (<cache>.json): variant, hash of its land-use
    columns and where they came from. The hash is recomputed from the cached panel and must
    match, so a run never records one input and trains on another (second Codex review of
    2026-10-25, P1). Runners put content_sha256_16 into their fingerprint and manifest."""
    cache = lu_cache_path(land_use, train_start)
    rec = json.loads(cache.with_suffix(".json").read_text())
    got = land_use_content_sha(pd.read_parquet(cache, columns=["code_bss", "week"] + LU_COLS))
    if got != rec["content_sha256_16"]:
        raise RuntimeError(f"{cache.name}: land-use columns {got} differ from their record "
                           f"{rec['content_sha256_16']}; rebuild the panel")
    return rec


def with_land_use(P, land_use, cache, base_cache):
    """P plus the crop-demand index of src.dataset.crop_demand (analysis plan §14 item 13):
    `crop_demand` (thousand m3/week, like pump_gw) and its 4/13/52-week means. "on" is the
    main index (classes usually irrigated), "placebo" the main index computed with another
    well's crop areas, "wide" the sensitivity that adds the partly irrigated classes, "frozen"
    the main index with the 2019 crop areas in every year; all under the same column names.
    The cache and its identity record (<cache>.json) are rebuilt when the index or the base
    panel is newer, or the record is missing; where the index file is absent (the Kaggle
    bundle ships the caches and records only), the cache is used as it is."""
    src = INTERIM / f"crop_demand_weekly_{DATASET}.parquet"
    record = cache.with_suffix(".json")
    if cache.exists() and (record.exists() or not src.exists()):
        stale = src.exists() and any(p.exists() and p.stat().st_mtime > cache.stat().st_mtime
                                     for p in (src, base_cache))
        if not stale:
            return pd.read_parquet(cache)
    d = pd.read_parquet(src, columns=["code_bss", "week", LAND_USE[land_use]])
    d = d.rename(columns={LAND_USE[land_use]: "crop_demand"}).sort_values(["code_bss", "week"])
    d["crop_demand"] = d["crop_demand"] / 1e3
    for k in (4, 13, 52):
        d[f"crop_demand_m{k}"] = (d.groupby("code_bss")["crop_demand"]
                                  .transform(lambda s: s.rolling(k, min_periods=1).mean()))
    P = P.merge(d, on=["code_bss", "week"], how="left")
    if P["crop_demand"].isna().any():
        raise RuntimeError(f"weeks of the panel without a crop-demand value: rebuild {src.name}")
    P.to_parquet(cache, index=False)
    from src.dataset.crop_demand import AREA_META, CLASSES, FROZEN_EDITION, PLACEBO_SEED
    area = json.loads(AREA_META.read_text()) if AREA_META.exists() else {}
    record.write_text(json.dumps({
        "variant": land_use, "source_column": LAND_USE[land_use],
        "content_sha256_16": land_use_content_sha(P),
        "source": {"file": src.name, "sha256_16": _sha16(src)},
        "crop_classes": {"file": CLASSES.name, "sha256_16": _sha16(CLASSES)},
        "rpg_editions": sorted(int(y) for y in area.get("inputs", {})),
        "area_calc_version": area.get("calc_version"),
        "frozen_edition": FROZEN_EDITION, "placebo_seed": PLACEBO_SEED,
        "base_panel": {"file": base_cache.name, "sha256_16": _sha16(base_cache)},
    }, indent=1))
    return P


def build_panel(refresh=False, train_start=None, land_use=None):
    """The panel; with train_start (regime R3, dataset v4 on) the per-well statistics come
    from [train_start, end of training] only. Ignored before v4. land_use ("on",
    "placebo", "wide" or "frozen", dataset v4 on) adds the crop-demand inputs, with its own
    cache file and identity record; the default panel is unchanged."""
    if land_use:
        if land_use not in LAND_USE or DATASET < "v4":
            raise ValueError(f"land_use must be one of {list(LAND_USE)} on dataset v4 or later")
        base = build_panel(refresh, train_start)
        cache = lu_cache_path(land_use, train_start)
        if refresh and cache.exists():
            cache.unlink()
        return with_land_use(base, land_use, cache, cache.with_name(cache.name.split("_lu_")[0] + ".parquet"))
    if not R3_WINDOW_STATS:
        train_start = None
    window = None
    if train_start:
        window = {v: k for k, v in R3_STARTS.items()}.get(train_start)
        if window is None:
            raise ValueError(f"train_start {train_start} is not an R3 window {R3_STARTS}")
    cache = CACHE.with_name(f"panel_{window}.parquet") if window else CACHE
    if cache.exists() and not refresh:
        check_panel_cache(cache)
        return pd.read_parquet(cache)
    splits = json.loads((DS / "splits.json").read_text())
    wells = pd.read_parquet(DS / "wells.parquet")
    if window:  # the artesian share of the window (src.dataset.build, v4)
        wells["pct_days_artesian"] = wells[f"pct_days_artesian_{window}"]
    heads = pd.read_parquet(DS / "heads_weekly.parquet")
    forcing = pd.read_parquet(DS / "forcing_weekly.parquet")
    pw = pd.read_parquet(DS / "pumping_weekly.parquet")
    pts = pd.read_parquet(DS / "pumping_points.parquet")
    weeks = pd.date_range(forcing["week"].min(), heads["week"].max(), freq=splits["week_rule"])

    # forcings per cell, with rolling means
    f = forcing.set_index(["cell_id", "week"])[FORCING_VARS].copy()
    f["deficit"] = f["ETP"] - f["rain"]
    cells = {}
    for cell, g in f.groupby(level=0):
        g = g.droplevel(0).reindex(weeks)
        for v in ROLL_VARS:
            for w in ROLL_WEEKS:
                g[f"{v}_m{w}"] = g[v].rolling(w, min_periods=max(1, w // 2)).mean()
        cells[cell] = g

    # pumping: local groundwater (3 km, seasonal drinking water) + plain-wide canals
    near = _pumping_near_wells(wells, seasonal_drinking_water(pw, pts)).fillna(0.0)
    gcols = [c for c in near.columns if c.startswith("pump_gr_")]
    canal_raw = canal_series(pw, pts)
    canal = canal_raw.reindex(weeks).fillna(0.0) / 1e6  # Mm3/week
    if PRERECORD_TRAIN_MEAN:
        from src.models.routing import volume_record_starts

        pumping_start, canal_start = volume_record_starts(pw, canal_raw)
        train_weeks = _split_labels(weeks, splits) == "train"
        if window:
            train_weeks = train_weeks & (weeks >= pd.Timestamp(train_start))
        canal = _fill_prerecord(canal, canal_start, train_weeks)

    if WITH_RIVERS:
        riv = river_series(weeks, splits["train"][1], rule="legacy")   # the baselines' panels (see river_series)
        near_of = nearest_gauge(wells)
    parts = []
    for _, w in wells.iterrows():
        g = cells[w["cell_id"]].copy()
        if WITH_RIVERS:
            for name, code in RIVERS.items():
                g[name] = riv[code]
            g["river_near"] = riv[near_of[w["code_bss"]]]
            for k in (13, 52):
                g[f"river_near_m{k}"] = g["river_near"].rolling(k, min_periods=1).mean()
        if w["code_bss"] in near.index.get_level_values(0):
            gw = near.loc[w["code_bss"]][gcols].sum(axis=1).reindex(weeks).fillna(0.0) / 1e3
        else:
            gw = pd.Series(0.0, index=weeks)
        if PRERECORD_TRAIN_MEAN:
            gw = _fill_prerecord(gw, pumping_start, train_weeks)
        g["pump_gw"] = gw                                       # thousand m3/week
        g["canal"] = canal
        for v in ("pump_gw", "canal"):
            for k in (4, 13, 52):
                g[f"{v}_m{k}"] = g[v].rolling(k, min_periods=1).mean()
        g["code_bss"] = w["code_bss"]
        parts.append(g)
    P = pd.concat(parts).rename_axis("week").reset_index()

    doy = P["week"].dt.dayofyear / 365.25 * 2 * np.pi
    P["season_sin"], P["season_cos"] = np.sin(doy), np.cos(doy)
    w = wells.copy()
    w["group_code"] = w["group"].map(GROUP_CODE).fillna(4)
    for c in STATIC:  # some come from the API as text (e.g. altitude_station)
        w[c] = pd.to_numeric(w[c], errors="coerce")
    P = P.merge(w[["code_bss", "core", "group", "fold"] + [c for c in STATIC if c != "group_code"]
                  + ["group_code"]], on="code_bss")
    P = P.merge(heads[["code_bss", "week", "head", "share_not_validated"]],
                on=["code_bss", "week"], how="left")
    P["split"] = _split_labels(pd.DatetimeIndex(P["week"]), splits).values

    def stats_rows(P):  # the weeks the per-well statistics may use
        rows = P["split"] == "train"
        return rows & (P["week"] >= pd.Timestamp(train_start)) if window else rows

    tr = P[stats_rows(P)].groupby("code_bss")["head"].agg(["mean", "std"])
    P = P.merge(tr.rename(columns={"mean": "mu", "std": "sd"}), on="code_bss", how="left")
    P["z"] = (P["head"] - P["mu"]) / P["sd"]
    # keep the warm-up weeks (2005-2011): sequence models need them as input;
    # they are labelled "warmup", never trained on and never scored
    P = P.reset_index(drop=True)
    # training climatology of z per well and week of year (smoothed over 5 weeks);
    # calendar information, so it may be used at any time without leakage
    P["woy"] = P["week"].dt.isocalendar().week.clip(upper=52).astype(int)
    c = (P[stats_rows(P)].groupby(["code_bss", "woy"])["z"].mean().unstack()
         .reindex(columns=range(1, 53)))
    c = c.T.interpolate(limit_direction="both").T
    c = pd.concat([c.iloc[:, -2:], c, c.iloc[:, :2]], axis=1).T.rolling(5, center=True).mean().T
    c = c.iloc[:, 2:-2].set_axis(range(1, 53), axis=1)
    clim = c.rename_axis(index="code_bss", columns="woy").stack().rename("clim_z").reset_index()
    P = P.merge(clim, on=["code_bss", "woy"], how="left").drop(columns="woy")
    P["anom"] = P["z"] - P["clim_z"]
    cache.parent.mkdir(parents=True, exist_ok=True)
    P.to_parquet(cache, index=False)
    record = {
        "dataset": DATASET, "train_start": train_start,
        "dataset_files_sha256_16": dataset_hashes(),
    }
    if PRERECORD_TRAIN_MEAN:
        record["prerecord"] = PRERECORD_RULE
    cache.with_suffix(".json").write_text(json.dumps(record, indent=1))
    return P


def check_panel_cache(cache):
    """A base panel cache is read only if the dataset files it was built from are unchanged
    (its record <cache>.json, written from 2026-10-27; Codex review of 2026-10-26 §8): a dataset
    rebuilt for the confirmation weeks must never meet an old panel. On dataset v5, the record
    must also carry prerecord="train_mean" (docs/analysis_plan_v3.md §3 point 6), so an old
    zero-filled v5 cache cannot be reused. A cache without a record predates the check and is
    read as it is."""
    rec = cache.with_suffix(".json")
    if not rec.exists():
        return
    meta = json.loads(rec.read_text())
    want, got = meta["dataset_files_sha256_16"], dataset_hashes()
    diff = sorted(k for k in set(want) | set(got) if want.get(k) != got.get(k))
    if diff:
        raise RuntimeError(f"{cache.name} was built from other dataset files ({', '.join(diff)}): "
                           "rebuild it with build_panel(refresh=True)")
    if PRERECORD_TRAIN_MEAN and meta.get("prerecord") != PRERECORD_RULE:
        raise RuntimeError(
            f"{cache.name} was built with prerecord={meta.get('prerecord')!r}, "
            f"expected {PRERECORD_RULE!r}: rebuild it with build_panel(refresh=True)"
        )


def input_columns(P):
    skip = {"code_bss", "week", "core", "group", "fold", "head", "share_not_validated",
            "split", "mu", "sd", "z", "anom"}
    return [c for c in P.columns if c not in skip]


def lagged_panel(P, h):
    """Forecast setup: inputs taken at issue week t-h, target at week t."""
    cols = [c for c in input_columns(P) if c not in STATIC and not c.startswith("season_")
            and c != "clim_z"]
    out = []
    for code, g in P.groupby("code_bss", sort=False):
        g = g.sort_values("week").copy()
        lag = g[cols].shift(h)
        lag.columns = [f"{c}_issue" for c in cols]
        za = g["z"].ffill(limit=26)  # last observed level known at each week
        aa = g["anom"].ffill(limit=26)
        feats = pd.DataFrame({"z_issue": za.shift(h), "z_issue_m4": za.rolling(4, min_periods=1)
                              .mean().shift(h), "z_issue_d4": (za - za.shift(4)).shift(h),
                              "anom_issue": aa.shift(h),
                              "anom_issue_m4": aa.rolling(4, min_periods=1).mean().shift(h)})
        out.append(pd.concat([g[["code_bss", "week", "split", "fold", "core", "group", "head",
                                 "share_not_validated", "mu", "sd", "z", "anom", "clim_z",
                                 "season_sin", "season_cos"] + [c for c in STATIC]], lag, feats],
                             axis=1))
    return pd.concat(out, ignore_index=True)
