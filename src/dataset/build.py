"""Build the model-ready weekly dataset that every model reads.

    python -m src.dataset.build                 # version from src.config.DATASET (default v2)
    PFE_DATASET=v1 python -m src.dataset.build  # rebuild v1 exactly as in Phase 2

Versions (VERSIONS below): v1 = plain wells, training from 2012, pumping within
the plain + 3 km. v2 = every usable dept-66 station (core = same 33 wells),
training from 2005, forcings from 2000, pumping over the whole departement with
2005-2011 back-filled from each ouvrage's 2012-2014 mean (flagged imputed).
v3 = v2 + BNPE rules (step 12a). v4 = v3 + quality filter, grouped folds and
per-window artesian shares (step 12b).
v5 adds refreshed observations, weather from 1990, basin canals and CQ15
Sentinel-2 irrigation summaries when their snapshot is available (docs/v5_plan.md R1.5).

Inputs (all produced by src.ingest.* and src.analysis.*):
    piezometer series, station table, BD LISA station stacks, SAFRAN/SIM2,
    Hub'Eau hydrometry, BNPE abstraction.

Design (CLAUDE.md section 3, docs/roadmap.md Phase 1)
- Weekly step, weeks ending on Sunday (pandas "W-SUN").
- Model window from MODEL_START (BNPE starts in 2012); forcings from
  FORCING_START so that baselines like Pastas have a warm-up period.
- Splits by time: train <= 2019, validation 2020-01 .. 2022-04,
  test 2022-05 .. latest (record drought, then recovery); plus 5
  leave-wells-out folds, stratified by aquifer group (from v4, wells closer
  than fold_link_m stay in one fold: nested piezometers and close neighbours
  would otherwise let a held-out well be predicted from its twin; spatial
  grouping as in Roberts et al. 2017, doi:10.1111/ecog.02881).
- Wells: every plain station with >= MIN_WEEKS weekly values in the model
  window (masked loss for gaps); `core` = the 33-station working set, on
  which results are reported.
- Drought concept: monthly SGI (Bloomfield & Marchant 2013,
  doi:10.5194/hess-17-4769-2013), normal scores per calendar month with the
  *training period only* as reference (no leakage), mapped to the 7 BRGM IPS
  classes. The class bounds are the standard-normal quantiles of the
  return periods in the BRGM/DREAL Rhône-Méditerranée bulletin table
  (10/20/40/60/80/90 %).
- Pumping: BNPE annual volumes spread over weeks. Irrigation and canal
  intakes follow the weekly climatic water deficit max(ETP - rain, 0) from
  April to October. Drinking water and industry are uniform. Hydropower is
  dropped (water is returned at once). Years after the last BNPE year are
  filled with the mean of the three last complete years and flagged.
  These are assumptions; the flag lets Phase 2 test their sensitivity.

Outputs (data/processed/dataset_<version>/)
    wells.parquet            static well attributes
    heads_weekly.parquet     well x week: head, n_days, share not validated, SGI, class
    placeholder_weeks.parquet  (v4 on) weeks of suspect placeholder values, masked when
                             scoring (src.dataset.placeholders)
                             (v4: + share of producer-reconstructed values)
    forcing_weekly.parquet   SAFRAN cell x week
    rivers_weekly.parquet    gauge x week (m3/s); gauges.parquet
    pumping_weekly.parquet   ouvrage x usage x week (m3); pumping_points.parquet
    splits.json              time splits + leave-wells-out folds
    meta.json                build date, parameters, row counts
    irrigation_s2_wells.parquet  (v5 with S2 snapshot) CQ15 well x year shares and train mean
    irrigation_s2_rule.json      (v5 with S2 snapshot) frozen CQ15 rule and input hashes
"""
import json
from datetime import date
from statistics import NormalDist

import geopandas as gpd
import numpy as np
import pandas as pd

from src.analysis.bdlisa_profile import group_of
from src.analysis.bnpe_profile import load as load_bnpe
from src.analysis.piezo_profile import PLAIN_BBOX
from scipy.sparse.csgraph import connected_components

from src.config import CRS_L93, CRS_WGS84, DATASET, DATASET_DIR, INTERIM, R3_STARTS, RAW, ROOT
from src.dataset.bnpe_v3 import harmonise, restricted_years
from src.ingest.hubeau_piezo import CHRON as DEFAULT_CHRON, safe_name

OUT = DATASET_DIR
CHRON = DEFAULT_CHRON
WEEK = "W-SUN"
VERSIONS = {
    "v1": {"forcing_start": "2005-01-01", "model_start": "2012-01-01",
           "all_stations": False, "pump_scope": "plain", "backfill": False},
    "v2": {"forcing_start": "2000-01-01", "model_start": "2005-01-01",
           "all_stations": True, "pump_scope": "dept", "backfill": True},
    # ablations that separate the two v2 changes (step 10)
    "v2a": {"forcing_start": "2000-01-01", "model_start": "2005-01-01",   # longer history only
            "all_stations": False, "pump_scope": "plain", "backfill": True},
    "v2b": {"forcing_start": "2005-01-01", "model_start": "2012-01-01",   # more wells only
            "all_stations": True, "pump_scope": "dept", "backfill": False},
    # v3 (step 12a, docs/notes/step12a_dataset_v3.md): v2 + BNPE snapshot of 2026-10-20 (real
    # 2024), the documented BNPE rules of src/dataset/bnpe_v3.py (missing usage codes, 2018
    # reporting break, consolidation lag, unpublished years decided by the surface-water
    # drought orders), irrigation weights summing to 1 in every complete year (no scaling of
    # imputed totals by the climatic deficit), artesian share on the training period only,
    # surface-water restriction levels stored for analysis (not a model input).
    "v3": {"forcing_start": "2000-01-01", "model_start": "2005-01-01",
           "all_stations": True, "pump_scope": "dept", "backfill": True,
           "bnpe_snapshot": "2026-10-20", "bnpe_rules": "v3", "artesian_train_only": True},
    # v4 (step 12b, docs/review_codex_2026-10-23.md, decided by Assil 2026-10-23): v3 +
    # values qualified "Incorrecte" (or not qualifiable) dropped before the weekly mean (v3
    # averaged them into 71 training weeks), the share of producer-reconstructed values per
    # week, leave-wells-out folds that keep wells < fold_link_m apart together (v3 split 8
    # core wells from a core neighbour < 500 m away), artesian shares per R3 window.
    "v4": {"forcing_start": "2000-01-01", "model_start": "2005-01-01",
           "all_stations": True, "pump_scope": "dept", "backfill": True,
           "bnpe_snapshot": "2026-10-20", "bnpe_rules": "v3", "artesian_train_only": True,
           "drop_bad_quality": True, "fold_link_m": 2000, "artesian_windows": True},
    # v5 (docs/v5_plan.md R1.5; branch master_2026_fixes, the Gemini Neon review adopted by Assil
    # 2026-11-25): v4 + weather from 1990 (a 15-year warm-up before the 2005 model start instead
    # of 5 years, longer than the 312-week kernels), the dated Hub'Eau snapshots of 2026-11-25
    # (2024-25 weeks validated since v4; rivers to Nov 2026, still from 2005: obs_elab serves
    # nothing older), and the canal volume split by river basin (src/dataset/canal_basins.py).
    # Same wells as v4 (interim/piezo_stations.parquet is not recomputed), so v4 and v5 compare
    # on identical wells. Pumping before the first BNPE year stays imputed (flag `imputed`).
    "v5": {"forcing_start": "1990-01-01", "model_start": "2005-01-01",
           "all_stations": True, "pump_scope": "dept", "backfill": True,
           "bnpe_snapshot": "2026-10-20", "bnpe_rules": "v3", "artesian_train_only": True,
           "drop_bad_quality": True, "fold_link_m": 2000, "artesian_windows": True,
           "piezo_snapshot": "2026-11-25", "hydro_snapshot": "2026-11-25", "canal_basins": True,
           "end_at_forcing": True},
}
CFG = VERSIONS[DATASET]
# Raw Hub'Eau inputs: a dated snapshot when the version names one (v5), else the default caches,
# which stay exactly as v1-v4 were built from them. Readers outside this module use B.CHRON.
if CFG.get("piezo_snapshot"):
    CHRON = RAW / "hubeau" / "snapshots" / CFG["piezo_snapshot"] / "chroniques"
HYDRO = RAW / "hubeau_hydro"
if CFG.get("hydro_snapshot"):
    HYDRO = HYDRO / "snapshots" / CFG["hydro_snapshot"]
FORCING_START = CFG["forcing_start"]
MODEL_START = CFG["model_start"]
TRAIN_END = "2019-12-31"
VAL_END = "2022-04-30"
# Hub'Eau `qualification` values dropped from v4 on; "Non qualifié" values are kept and
# counted (unqualified is not wrong: most recent data are simply not checked yet)
BAD_QUALITY = ("Incorrecte", "Qualification non définissable")
QUALITY_LOG = {}  # code_bss -> values dropped, model-window weeks changed / emptied
MIN_WEEKS = 104          # at least two years of weekly values in the model window
SGI_MIN_REF_YEARS = 5    # per calendar month, in the training period
N_FOLDS = 5
SEED = 2026
PLAIN_MARGIN_DEG = 0.04  # ~3 km around the plain box for abstraction points

# BRGM IPS classes: (upper bound of z, label); bounds = Phi^-1(0.1, 0.2, 0.4, 0.6, 0.8, 0.9)
_q = NormalDist().inv_cdf
IPS_CLASSES = [(_q(0.1), "très bas"), (_q(0.2), "bas"), (_q(0.4), "modérément bas"),
               (_q(0.6), "autour de la moyenne"), (_q(0.8), "modérément haut"),
               (_q(0.9), "haut"), (np.inf, "très haut")]

SUM_VARS = ["PRELIQ", "PRENEI", "ETP", "EVAP", "PE", "DRAINC", "RUNC"]
MEAN_VARS = ["T", "SWI"]


# --------------------------------------------------------------------- wells
def build_wells():
    t = pd.read_parquet(INTERIM / "piezo_stations.parquet")
    keep = t["n_obs"] > 0  # some stations have no data at all
    if not CFG["all_stations"]:
        keep &= t["ok_plain"]
    t = t[keep].copy()
    stacks = pd.read_csv(INTERIM / "bdlisa_station_stacks.csv")
    # stacks were computed for the core wells; the group comes from the code for all
    t = t.merge(stacks[["code_bss", "stack_str", "pos_in_stack", "pct_days_artesian"]],
                on="code_bss", how="left")
    t["group"] = t["code_bdlisa"].map(group_of)
    t["core"] = t["working_set"]
    if CFG.get("artesian_train_only"):  # v1/v2: share over the whole record (test included)
        t["pct_days_artesian"] = t["code_bss"].map(artesian_share_train)
    if CFG.get("artesian_windows"):  # R3 regimes see only their own window (step 12b)
        for name, start in R3_STARTS.items():
            t[f"pct_days_artesian_{name}"] = t["code_bss"].map(
                lambda c, s=start: artesian_share_train(c, s))
    return t


def artesian_share_train(code, start=None):
    """% of days with the head above ground (depth < 0), from `start` (default: the model
    start) to the end of the training period."""
    f = CHRON / f"{safe_name(code)}.parquet"
    if not f.exists():
        return np.nan
    df = pd.read_parquet(f, columns=["date_mesure", "profondeur_nappe", "qualification"])
    if CFG.get("drop_bad_quality"):
        df = df[~df["qualification"].isin(BAD_QUALITY)]
    df["date_mesure"] = pd.to_datetime(df["date_mesure"])
    df = df[df["date_mesure"].between(start or MODEL_START, TRAIN_END)].dropna(
        subset=["profondeur_nappe"])
    return round(100 * (df["profondeur_nappe"] < 0).mean(), 1) if len(df) else np.nan


def weekly_heads(code):
    df = pd.read_parquet(CHRON / f"{safe_name(code)}.parquet",
                         columns=["date_mesure", "niveau_nappe_eau", "qualification",
                                  "mode_obtention"])
    df["date_mesure"] = pd.to_datetime(df["date_mesure"])
    df = df[df["date_mesure"] >= FORCING_START].set_index("date_mesure")
    if CFG.get("drop_bad_quality"):
        bad = df["qualification"].isin(BAD_QUALITY)
        if bad.any():  # weeks of the model window that change or disappear
            per_week = bad[bad.index >= MODEL_START].resample(WEEK).agg(["sum", "count"])
            touched = per_week[per_week["sum"] > 0]
            QUALITY_LOG[code] = {"values_dropped": int(bad.sum()),
                                 "weeks_changed": int((touched["sum"] < touched["count"]).sum()),
                                 "weeks_emptied": int((touched["sum"] == touched["count"]).sum())}
        df = df[~bad]
    if CFG.get("max_head_offset_m"):  # v5c: a value this far from the station's median is a typing error
        off = (df["niveau_nappe_eau"] - df["niveau_nappe_eau"].median()).abs() > CFG["max_head_offset_m"]
        if off.any():
            QUALITY_LOG.setdefault(code, {"values_dropped": 0, "weeks_changed": 0, "weeks_emptied": 0})[
                "implausible_dropped"] = int(off.sum())
        df = df[~off]
    if CFG.get("series_breaks"):  # v5c: keep only the homogeneous end of a broken series
        cut = pd.read_csv(ROOT / CFG["series_breaks"], dtype=str).set_index("code_bss")["keep_from"]
        if code in cut.index:
            df = df[df.index >= pd.Timestamp(cut[code])]
    df["not_validated"] = (df["qualification"] == "Non qualifié").astype(float)
    df["reconstructed"] = (df["mode_obtention"] == "Valeur reconstituée").astype(float)
    r = df.resample(WEEK)
    w = pd.DataFrame({"head": r["niveau_nappe_eau"].mean(),
                      "n_days": r["niveau_nappe_eau"].count(),
                      "share_not_validated": r["not_validated"].mean()})
    if CFG.get("drop_bad_quality"):
        w["share_reconstructed"] = r["reconstructed"].mean()
    w = w[w["n_days"] > 0]
    w.index.name = "week"
    return w.reset_index().assign(code_bss=code)


def sgi(heads):
    """Monthly SGI per well; returns week-level values. Reference = every monthly mean up to
    the end of training (TRAIN_END), with no lower bound: for long records it reaches back
    before the 2005 start of the training window (docs/analysis_plan.md §12)."""
    h = heads.set_index("week")["head"]
    monthly = h.resample("MS").mean().dropna()
    ref = monthly[monthly.index <= TRAIN_END]
    z = pd.Series(np.nan, index=monthly.index)
    for m in range(1, 13):
        r = np.sort(ref[ref.index.month == m].values)
        if len(r) < SGI_MIN_REF_YEARS:
            continue
        n = len(r)
        vals = monthly[monthly.index.month == m]
        # Weibull plotting position, clipped half a step beyond the reference range
        p = (np.searchsorted(r, vals.values, side="right")) / (n + 1)
        p = np.clip(p, 0.5 / (n + 1), 1 - 0.5 / (n + 1))
        z[vals.index] = [NormalDist().inv_cdf(x) for x in p]
    month_of_week = heads["week"].dt.to_period("M").dt.to_timestamp()
    return month_of_week.map(z).values


def ips_class(z):
    if np.isnan(z):
        return None
    for bound, label in IPS_CLASSES:
        if z < bound:
            return label
    return IPS_CLASSES[-1][1]


# ------------------------------------------------------------------ forcing
def safran_files(safran_snapshot=None):
    """Yearly SAFRAN parquet files for build_forcing().

    With ``safran_snapshot=None`` (v1-v5 default) reads ``data/raw/safran/sim2_66_<year>.parquet``.
    With a dated snapshot (post-freeze candidate), requires ``data/raw/safran/snapshots/<DAY>/``
    with at least one yearly file and overrides those years on top of the frozen base cache so
    pulls made with ``--snapshot DAY --start 2026`` still have the warm-up years.
    """
    base_dir = RAW / "safran"
    if not safran_snapshot:
        return sorted(base_dir.glob("sim2_66_[0-9]*.parquet"))
    snap_dir = base_dir / "snapshots" / safran_snapshot
    if not snap_dir.is_dir():
        raise FileNotFoundError(f"SAFRAN snapshot folder does not exist: {snap_dir}")
    snap_files = sorted(snap_dir.glob("sim2_66_[0-9]*.parquet"))
    if not snap_files:
        raise FileNotFoundError(f"No sim2_66_<year>.parquet files in {snap_dir}")
    by_name = {f.name: f for f in base_dir.glob("sim2_66_[0-9]*.parquet")}
    by_name.update({f.name: f for f in snap_files})
    return [by_name[name] for name in sorted(by_name)]


def build_forcing():
    files = safran_files(CFG.get("safran_snapshot"))
    d = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    d = d[d["date"] >= FORCING_START]
    d["cell_id"] = d["LAMBX"].astype(str) + "_" + d["LAMBY"].astype(str)
    d = d.set_index("date")
    g = d.groupby("cell_id")
    w = pd.concat([g[SUM_VARS].resample(WEEK).sum(min_count=7),
                   g[MEAN_VARS].resample(WEEK).mean()], axis=1)
    w = w.dropna(subset=["PRELIQ"]).reset_index().rename(columns={"date": "week"})
    w["rain"] = w["PRELIQ"] + w["PRENEI"]
    return w


def nearest_cell(points_gdf):
    cells = pd.read_parquet(RAW / "safran" / "grid_cells_66.parquet")
    cg = gpd.GeoDataFrame(cells, geometry=gpd.points_from_xy(cells["lon"], cells["lat"]),
                          crs=CRS_WGS84).to_crs(CRS_L93)
    j = gpd.sjoin_nearest(points_gdf.to_crs(CRS_L93), cg[["cell_id", "geometry"]],
                          distance_col="cell_dist_m")
    return j[~j.index.duplicated()]


# ------------------------------------------------------------------- rivers
def build_rivers():
    gauges = pd.read_parquet(HYDRO / "stations_66.parquet")
    parts = []
    for f in sorted((HYDRO / "qmnj").glob("*.parquet")):
        df = pd.read_parquet(f)
        if df.empty:
            continue
        s = df.set_index("date_obs_elab")["resultat_obs_elab"] / 1000.0  # L/s -> m3/s
        w = s.resample(WEEK).agg(["mean", "count"]).rename(
            columns={"mean": "q_m3s", "count": "n_days"})
        parts.append(w[w["n_days"] > 0].reset_index().rename(
            columns={"date_obs_elab": "week"}).assign(code_station=f.stem))
    rivers = pd.concat(parts, ignore_index=True)
    rivers = rivers[rivers["week"] >= FORCING_START]
    stats = rivers.groupby("code_station").agg(n_weeks=("week", "size"),
                                               first_week=("week", "min"),
                                               last_week=("week", "max"))
    gauges = gauges.merge(stats, left_on="code_station", right_index=True, how="inner")
    return gauges, rivers


# ------------------------------------------------------------------ pumping
def build_pumping(forcing):
    d = load_bnpe(CFG.get("bnpe_snapshot"))
    lon0, lat0, lon1, lat1 = PLAIN_BBOX
    m = PLAIN_MARGIN_DEG
    if CFG["pump_scope"] == "plain":
        d = d[d["longitude"].between(lon0 - m, lon1 + m) & d["latitude"].between(lat0 - m, lat1 + m)]
    if CFG.get("bnpe_rules") != "v3":  # v3 first restores missing usage codes (bnpe_v3 rule 1)
        d = d[~d["usage"].str.startswith("hydropower")]
    pts = (d.groupby("code_ouvrage")
             .agg(nom_ouvrage=("nom_ouvrage", "first"), longitude=("longitude", "first"),
                  latitude=("latitude", "first"), source=("source", "first"))
             .reset_index())
    bnpe_pts = pd.read_parquet(RAW / "hubeau_bnpe" / CFG.get("bnpe_snapshot", "")
                               / "points_prelevement_66.parquet")
    pts = pts.merge(bnpe_pts.groupby("code_ouvrage")["code_bss_point_eau"].first(),
                    on="code_ouvrage", how="left")
    gp = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts["longitude"], pts["latitude"]),
                          crs=CRS_WGS84)
    pts["cell_id"] = nearest_cell(gp)["cell_id"].values

    if CFG.get("bnpe_rules") == "v3":
        return build_pumping_v3(d, pts, forcing)
    annual = d.groupby(["code_ouvrage", "usage", "annee"])["volume"].sum().reset_index()
    last = int(annual["annee"].max())
    end_year = date.today().year
    # mean of the 3 years before the last (the last one is under-reported); a year
    # without a declaration counts as zero, otherwise one-off declarers inflate the fill
    fill = (annual[annual["annee"].between(last - 3, last - 1)]
            .groupby(["code_ouvrage", "usage"])["volume"].sum().div(3).reset_index())
    filled = [fill.assign(annee=y) for y in range(last + 1, end_year + 1)]
    first = int(annual["annee"].min())
    if CFG["backfill"]:  # years before the first BNPE year: 3-year mean, zeros counted
        back = (annual[annual["annee"].between(first, first + 2)]
                .groupby(["code_ouvrage", "usage"])["volume"].sum().div(3).reset_index())
        start_year = int(MODEL_START[:4]) - 2  # cover the sequence models' look-back too
        filled += [back.assign(annee=y) for y in range(start_year, first)]
    annual["imputed"] = False
    annual = pd.concat([annual] + [f.assign(imputed=True) for f in filled], ignore_index=True)

    # weekly weights per cell and year
    f = forcing[["cell_id", "week", "ETP", "rain"]].copy()
    f["year"] = f["week"].dt.year
    f["deficit"] = (f["ETP"] - f["rain"]).clip(lower=0)
    f.loc[~f["week"].dt.month.between(4, 10), "deficit"] = 0.0
    # Reported years keep their declared annual total: irrigation weights sum to 1
    # over the year. Imputed years (after the last BNPE year, incl. the partial
    # current year) are divided by the mean annual deficit of the reported years,
    # so their irrigation scales with that year's climatic demand, and a partial
    # year is not squeezed into fewer weeks. Flat weights are 7/365.25 per week.
    reported = f["year"].between(first, last)
    annual_def = f.groupby(["cell_id", "year"])["deficit"].transform("sum")
    clim_def = (f[reported]
                .groupby(["cell_id", "year"])["deficit"].sum().groupby("cell_id").mean())
    denom = annual_def.where(reported, f["cell_id"].map(clim_def))
    f["w_irr"] = f["deficit"] / denom
    f["w_flat"] = 7 / 365.25

    a = annual.merge(pts[["code_ouvrage", "cell_id"]], on="code_ouvrage")
    out = a.merge(f[["cell_id", "year", "week", "w_irr", "w_flat"]],
                  left_on=["cell_id", "annee"], right_on=["cell_id", "year"])
    seasonal = out["usage"].isin(["irrigation", "canals"])
    out["volume_m3"] = out["volume"] * np.where(seasonal, out["w_irr"], out["w_flat"])
    out = out[["code_ouvrage", "usage", "week", "volume_m3", "imputed"]]
    return pts, out, last


def spread_weights(forcing):
    """Weekly weights of an annual volume by SAFRAN cell (reconstruction 1 of the analysis
    plan §8): w_irr follows the April-October climatic deficit of the year (irrigation,
    canals), w_flat = 7/365.25 (other uses). Columns cell_id, year, week, w_irr, w_flat."""
    f = forcing[["cell_id", "week", "ETP", "rain"]].copy()
    f["year"] = f["week"].dt.year
    f["deficit"] = (f["ETP"] - f["rain"]).clip(lower=0)
    f.loc[~f["week"].dt.month.between(4, 10), "deficit"] = 0.0
    # complete years: irrigation weights sum to 1 (the annual total is kept as declared or
    # imputed); the current, partial year: denominator = deficit observed so far + the mean
    # deficit of the weeks still to come, so the annual total is neither squeezed into the
    # weeks available nor scaled by the year's demand
    last_week = f["week"].max()
    partial = last_week.year if last_week < pd.Timestamp(last_week.year, 12, 24) else None
    annual_def = f.groupby(["cell_id", "year"])["deficit"].transform("sum")
    denom = annual_def.copy()
    if partial is not None:
        woy = f["week"].dt.isocalendar().week.astype(int)
        later = (f["year"] < partial) & (woy > int(last_week.isocalendar().week))
        to_come = f[later].groupby(["cell_id", "year"])["deficit"].sum().groupby("cell_id").mean()
        cur = f["year"] == partial
        denom[cur] = annual_def[cur] + f.loc[cur, "cell_id"].map(to_come).fillna(0)
    f["w_irr"] = f["deficit"] / denom
    f["w_flat"] = 7 / 365.25
    return f[["cell_id", "year", "week", "w_irr", "w_flat"]]


def build_pumping_v3(d, pts, forcing):
    """BNPE rules of src/dataset/bnpe_v3.py; weekly spread with weights summing to 1."""
    lon0, lat0, lon1, lat1 = PLAIN_BBOX
    m = PLAIN_MARGIN_DEG
    plain = pts["longitude"].between(lon0 - m, lon1 + m) & pts["latitude"].between(lat0 - m, lat1 + m)
    pts["zone"] = np.where(plain, "plain", "outside")
    end_year = int(forcing["week"].max().year)
    gap = {}
    if CFG.get("bnpe_gap_rule"):  # v5c: rule 6 of src/dataset/bnpe_v3.py, with positions in metres
        g = gpd.GeoSeries(gpd.points_from_xy(pts["longitude"], pts["latitude"]),
                          crs=CRS_WGS84).to_crs(CRS_L93)
        gap = {"gap_rule": True, "position": dict(zip(pts["code_ouvrage"], zip(g.x, g.y)))}
    annual, log = harmonise(d, restricted_years(), int(MODEL_START[:4]) - 2, end_year,
                            pts.set_index("code_ouvrage")["zone"], **gap)
    for line in log:
        print("  bnpe", line)
    last = int(d["annee"].max())
    pts = pts[pts["code_ouvrage"].isin(annual["code_ouvrage"])].reset_index(drop=True)

    f = spread_weights(forcing)
    a = annual.merge(pts[["code_ouvrage", "cell_id"]], on="code_ouvrage")
    out = a.merge(f[["cell_id", "year", "week", "w_irr", "w_flat"]],
                  left_on=["cell_id", "annee"], right_on=["cell_id", "year"])
    seasonal = out["usage"].isin(["irrigation", "canals"])
    out["volume_m3"] = out["volume"] * np.where(seasonal, out["w_irr"], out["w_flat"])
    out = out[["code_ouvrage", "usage", "week", "volume_m3", "imputed", "imputation"]]
    return pts, out, last


def random_folds(wells):
    """v1-v3: wells shuffled within each aquifer group, dealt round-robin to the folds."""
    rng = np.random.default_rng(SEED)
    folds = {}
    for _, g in wells.groupby(wells["group"].fillna("unknown")):
        codes = list(g["code_bss"])
        rng.shuffle(codes)
        for i, c in enumerate(codes):
            folds[c] = i % N_FOLDS
    return folds


def grouped_folds(wells, link_m=None, w_all=0.25):
    """v4: wells closer than link_m (default: fold_link_m; single linkage, Lambert-93) form
    one block. Blocks are dealt to the folds largest first, each to the fold where it least
    unbalances the
    core wells per aquifer group (results are reported per group on the core wells), then,
    with weight w_all, all wells per group (ties at random, seed SEED). Uses positions and
    groups only, never heads."""
    g = gpd.GeoSeries(gpd.points_from_xy(wells["x"], wells["y"]), crs=CRS_WGS84).to_crs(CRS_L93)
    d = np.hypot(g.x.to_numpy()[:, None] - g.x.to_numpy()[None],
                 g.y.to_numpy()[:, None] - g.y.to_numpy()[None])
    link_m = link_m or CFG["fold_link_m"]
    _, block = connected_components(d < link_m, directed=False)
    comp = pd.DataFrame({"block": block, "group": wells["group"].fillna("unknown").to_numpy(),
                         "core": wells["core"].astype(int).to_numpy()})
    n_all = pd.crosstab(comp["block"], comp["group"])
    n_core = (pd.crosstab(comp["block"], comp["group"], values=comp["core"], aggfunc="sum")
              .fillna(0).reindex(columns=n_all.columns, fill_value=0))
    rng = np.random.default_rng(SEED)
    order = sorted(n_all.index, key=lambda b: (-n_core.loc[b].sum(), -n_all.loc[b].sum(),
                                               rng.random()))
    load_all, load_core = np.zeros((N_FOLDS, n_all.shape[1])), np.zeros((N_FOLDS, n_all.shape[1]))
    fold_of_block = {}
    for b in order:
        va, vc = n_all.loc[b].to_numpy(), n_core.loc[b].to_numpy()
        cost = ((load_core + vc) ** 2).sum(axis=1) + w_all * ((load_all + va) ** 2).sum(axis=1)
        k = int(rng.choice(np.flatnonzero(cost == cost.min())))
        fold_of_block[b] = k
        load_all[k] += va
        load_core[k] += vc
    folds = {c: fold_of_block[b] for c, b in zip(wells["code_bss"], block)}
    other = np.array([folds[c] for c in wells["code_bss"]])
    cross = np.where(other[:, None] != other[None], d, np.inf)
    print(f"grouped folds: {len(n_all)} blocks of wells < {link_m} m apart; "
          f"closest wells in different folds {cross.min():.0f} m apart; wells per fold "
          f"{np.bincount(other, minlength=N_FOLDS).tolist()}")
    return folds


def build_restrictions():
    """Weekly max level (0-4) per SURFACE-water alert zone (VigiEau); analysis only."""
    f = INTERIM / "vigieau_levels_daily_66.parquet"
    if not f.exists():
        return None
    lv = pd.read_parquet(f)
    lv = lv[lv["type"] == "SUP"]
    w = (lv.set_index("day").groupby("zone")["level"].resample(WEEK).max().reset_index()
         .rename(columns={"day": "week"}))
    return w


def build_cq15():
    """Build CQ15 from the frozen S2 snapshot for Gate R1, or explain its absence."""
    from src.dataset import irrigation_s2

    snapshot = RAW / "gee_s2" / irrigation_s2.S2_SNAPSHOT
    source = snapshot.relative_to(ROOT).as_posix()
    if not snapshot.is_dir():
        reason = f"Sentinel-2 snapshot folder does not exist: {source}"
        print(f"CQ15 skipped: {reason}")
        return {"status": "skipped", "s2_snapshot": source, "reason": reason, "outputs": []}
    rule = irrigation_s2.run()
    outputs = [OUT / "irrigation_s2_wells.parquet", OUT / "irrigation_s2_rule.json",
               INTERIM / f"irrigation_s2_parcels_{DATASET}.parquet"]
    return {"status": "built", "s2_snapshot": rule["s2_snapshot"], "TAU": rule["TAU"],
            "outputs": [path.relative_to(ROOT).as_posix() for path in outputs]}


# --------------------------------------------------------------------- main
def build_dataset(version=None, *, cfg=None, out=None, run_cq15=True, enforce_checks=False):
    """Build a dataset version (default: ``DATASET``) into ``out`` (default: ``DATASET_DIR``).

    When ``cfg`` and ``out`` are passed (post-freeze candidate builds in ``src.dataset.post_freeze``),
    every version-name branch (``version == 'v5'``, ``version >= 'v4'``) follows ``version`` (the
    base version) and module globals are restored on exit. Default calls from ``main()`` keep
    v1-v5 behaviour unchanged.

    Every build ends with the automatic checks of ``src.dataset.checks``. Their faults are printed;
    ``enforce_checks`` (dataset v5c on) stops the build on any fault.
    """
    global OUT, CFG, CHRON, HYDRO, FORCING_START, MODEL_START, QUALITY_LOG

    target_version = DATASET if version is None else version
    target_cfg = dict(VERSIONS[target_version]) if cfg is None else dict(cfg)
    target_out = DATASET_DIR if out is None else out
    custom_out = out is not None

    saved = (OUT, CFG, CHRON, HYDRO, FORCING_START, MODEL_START, QUALITY_LOG)
    OUT = target_out
    CFG = target_cfg
    CHRON = (RAW / "hubeau" / "snapshots" / CFG["piezo_snapshot"] / "chroniques"
             if CFG.get("piezo_snapshot") else DEFAULT_CHRON)
    HYDRO = (RAW / "hubeau_hydro" / "snapshots" / CFG["hydro_snapshot"]
             if CFG.get("hydro_snapshot") else RAW / "hubeau_hydro")
    FORCING_START = CFG["forcing_start"]
    MODEL_START = CFG["model_start"]
    QUALITY_LOG = {}

    try:
        OUT.mkdir(parents=True, exist_ok=True)
        wells = build_wells()
        heads = pd.concat([weekly_heads(c) for c in wells["code_bss"]], ignore_index=True)
        in_window = heads[heads["week"] >= MODEL_START].groupby("code_bss").size()
        wells["n_weeks_model"] = wells["code_bss"].map(in_window).fillna(0).astype(int)
        wells = wells[wells["n_weeks_model"] >= MIN_WEEKS].reset_index(drop=True)
        heads = heads[heads["code_bss"].isin(wells["code_bss"])]
        heads["sgi"] = np.concatenate([sgi(g) for _, g in heads.groupby("code_bss", sort=False)])
        heads["ips_class"] = heads["sgi"].map(ips_class)

        gw = gpd.GeoDataFrame(wells, geometry=gpd.points_from_xy(wells["x"], wells["y"]),
                              crs=CRS_WGS84)
        nc = nearest_cell(gw)
        wells["cell_id"] = nc["cell_id"].values
        wells["cell_dist_m"] = nc["cell_dist_m"].round(0).values

        forcing = build_forcing()
        if CFG.get("end_at_forcing"):
            # A model week needs weather, so stop heads at the last complete forcing week.
            heads = heads[heads["week"] <= forcing["week"].max()]
            in_window = heads[heads["week"] >= MODEL_START].groupby("code_bss").size()
            wells["n_weeks_model"] = wells["code_bss"].map(in_window).fillna(0).astype(int)
        gauges, rivers = build_rivers()
        pts, pumping, last_bnpe = build_pumping(forcing)

        # leave-wells-out folds, stratified by aquifer group (v4: nearby wells kept together)
        folds = grouped_folds(wells) if CFG.get("fold_link_m") else random_folds(wells)
        wells["fold"] = wells["code_bss"].map(folds)

        end = heads["week"].max()
        lwo = {"n_folds": N_FOLDS, "seed": SEED, "stratified_by": "BD LISA group"}
        if CFG.get("fold_link_m"):
            lwo["grouped_by"] = f"single-linkage blocks of wells < {CFG['fold_link_m']} m apart"
        splits = {"week_rule": WEEK, "model_start": MODEL_START, "forcing_start": FORCING_START,
                  "train": [MODEL_START, TRAIN_END],
                  "validation": ["2020-01-01", VAL_END],
                  "test": ["2022-05-01", str(end.date())],
                  "leave_wells_out": lwo | {"fold_of_well": folds}}
        if CFG.get("artesian_windows"):
            splits["r3_starts"] = R3_STARTS

        keep_w = ["code_bss", "bss_id", "libelle_pe", "nom_commune", "x", "y", "altitude_station",
                  "profondeur_investigation", "code_bdlisa", "layer", "group", "stack_str",
                  "pos_in_stack", "pct_days_artesian", "record_years", "core", "n_weeks_model",
                  "cell_id", "cell_dist_m", "fold"]
        keep_w += [c for c in wells.columns if c.startswith("pct_days_artesian_")]
        wells[keep_w].to_parquet(OUT / "wells.parquet", index=False)
        heads.to_parquet(OUT / "heads_weekly.parquet", index=False)
        forcing.to_parquet(OUT / "forcing_weekly.parquet", index=False)
        gauges.to_parquet(OUT / "gauges.parquet", index=False)
        rivers.to_parquet(OUT / "rivers_weekly.parquet", index=False)
        pts.to_parquet(OUT / "pumping_points.parquet", index=False)
        pumping.to_parquet(OUT / "pumping_weekly.parquet", index=False)
        if CFG.get("canal_basins"):  # v5: each canal intake's river basin and the weekly volume per basin
            from src.dataset import canal_basins as CB
            intakes, weekly_rows = CB.select_intakes(pw=pumping, pts=pts)
            intakes_basin = CB.assign_basins(intakes, CB.load_river_reaches())
            by_basin = CB.canal_series_by_basin(intakes_basin, weekly_rows=weekly_rows)
            intakes_basin.to_parquet(OUT / "canal_intakes_basin.parquet", index=False)
            by_basin.rename_axis(columns=None).reset_index().melt(
                id_vars="week", var_name="basin", value_name="volume_m3").to_parquet(
                OUT / "canal_basins_weekly.parquet", index=False)
        restr = build_restrictions() if CFG.get("bnpe_rules") == "v3" else None
        if restr is not None:
            restr.to_parquet(OUT / "restrictions_weekly.parquet", index=False)
        (OUT / "splits.json").write_text(json.dumps(splits, indent=1))
        meta = {"version": target_version, "built": date.today().isoformat(), "config": CFG,
                "rows": {"wells": len(wells), "core_wells": int(wells["core"].sum()),
                         "heads_weekly": len(heads), "forcing_weekly": len(forcing),
                         "gauges": len(gauges), "rivers_weekly": len(rivers),
                         "pumping_points": len(pts), "pumping_weekly": len(pumping)},
                "last_week": str(end.date()), "last_bnpe_year": last_bnpe,
                "ips_bounds": [round(b, 3) for b, _ in IPS_CLASSES[:-1]]}
        if CFG.get("drop_bad_quality"):
            kept = {c: v for c, v in QUALITY_LOG.items() if c in set(wells["code_bss"])}
            meta["quality_filter"] = {"dropped": list(BAD_QUALITY), "per_well": kept} | {
                k: sum(v[k] for v in kept.values())
                for k in ("values_dropped", "weeks_changed", "weeks_emptied")}
        if target_version == "v5":
            if run_cq15:
                meta["cq15"] = build_cq15()
            else:
                meta["cq15"] = {"status": "skipped", "reason": "candidate build keeps frozen base CQ15"}
        (OUT / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
        if target_version >= "v4":  # suspect placeholders, masked when scoring (decided 2026-10-24)
            if not custom_out:
                from src.dataset.placeholders import main as flag_placeholders
                flag_placeholders()
            else:
                from src.dataset.placeholders import placeholder_weeks
                mask, _ = placeholder_weeks(wells["code_bss"])
                before_test = mask["week"] < pd.Timestamp(splits["test"][0])
                assert not before_test.any(), (
                    f"a flagged week falls before the test period: the models trained on it\n{mask[before_test]}"
                )
                mask.to_parquet(OUT / "placeholder_weeks.parquet", index=False)

        from src.dataset import checks
        n_faults = checks.report(checks.run(OUT, CFG))
        if n_faults and enforce_checks:
            raise SystemExit(f"{OUT.name}: {n_faults} fault(s) found by src.dataset.checks; the dataset must not be used")

        # ------------------------------------------------------------ report
        print(f"wells: {len(wells)} (core {int(wells['core'].sum())}), by group:")
        print(wells.groupby(["group", "core"], dropna=False).size().unstack(fill_value=0).to_string())
        print(f"\nweekly heads: {len(heads):,} rows, {heads['week'].min().date()} .. {end.date()}")
        hm = heads[heads["week"] >= MODEL_START]
        for name, (a, b) in (("train", (MODEL_START, TRAIN_END)), ("validation", ("2020-01-01", VAL_END)),
                             ("test", ("2022-05-01", str(end.date())))):
            s = hm[hm["week"].between(a, b)]
            core = s[s["code_bss"].isin(wells.loc[wells["core"], "code_bss"])]
            print(f"  {name:<10} {a} .. {b}: {len(s):,} well-weeks ({len(core):,} core), "
                  f"not validated {100 * s['share_not_validated'].mean():.1f}%")
        print(f"  SGI defined for {100 * heads['sgi'].notna().mean():.0f}% of well-weeks")
        if CFG.get("drop_bad_quality"):
            q = meta["quality_filter"]
            print(f"  quality filter: {q['values_dropped']} values dropped; model-window weeks "
                  f"changed {q['weeks_changed']}, emptied {q['weeks_emptied']}")
            core_w = wells.loc[wells["core"], ["code_bss", "fold", "group"]]
            print("  folds (core wells per group):")
            print(core_w.groupby(["fold", "group"]).size().unstack(fill_value=0).to_string())
        test = hm[hm["week"] >= "2022-05-01"]
        print("  IPS classes in the test period (% of well-weeks):")
        print((100 * test["ips_class"].value_counts(normalize=True)).round(1)
              .reindex([l for _, l in IPS_CLASSES]).to_string())
        print(f"\nforcing: {forcing['cell_id'].nunique()} cells, {len(forcing):,} cell-weeks; "
              f"wells' nearest cell within {wells['cell_dist_m'].max():.0f} m")
        print(f"rivers: {len(gauges)} gauges with data ({int(gauges['is_canal'].sum())} canals), "
              f"{len(rivers):,} gauge-weeks")
        print(f"pumping: {len(pts)} ouvrages near the plain, last BNPE year {last_bnpe} "
              f"(later years imputed), {len(pumping):,} rows")
        yearly = (pumping.assign(y=pumping["week"].dt.year)
                  .merge(pts[["code_ouvrage", "source"]], on="code_ouvrage")
                  .groupby(["y", "source"])["volume_m3"].sum().div(1e6).unstack().round(1))
        print(yearly.loc[2012:].to_string())
        print(f"\n-> {OUT}")
        return meta
    finally:
        OUT, CFG, CHRON, HYDRO, FORCING_START, MODEL_START, QUALITY_LOG = saved


def main():
    build_dataset()


if __name__ == "__main__":
    main()
