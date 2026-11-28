"""Comparable vertical well pairs and training-window head-difference summaries (CQ13).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.kg.head_pairs

Implements CQ13 (docs/competency_questions.md §4, CQ13; CLAUDE.md §3 no-head-ordering finding):
computes window-specific statistical summaries of weekly observed groundwater head differences
(shallow well minus deep well, in m NGF) outside OWL/SHACL, then exposes them in the knowledge
graph via ``add()`` (called from ``src.kg.build_kg`` for v5).

Inputs (read-only):
  - ``data/interim/bdlisa_vertical_pairs.csv``: the 17 candidate shallow/deep pairs (<= 5 km,
    superposed BD LISA entities). Only the pair identity, entities, investigation depths, distance
    and ``local_superposition`` are read; its full-record summary columns are never used.
    Its ``nested`` flag is only ``distance <= 100 m``, never documentation of a same-site pair.
  - ``data/processed/dataset_<dataset>/heads_weekly.parquet`` and ``placeholder_weeks.parquet``:
    the quality-filtered weekly heads (m NGF, values qualified 'Incorrecte' or 'Qualification non
    définissable' dropped) with suspect placeholder weeks masked out.
  - Training windows from ``src.kg.pressure.windows()``: ``train``, ``f25`` and ``f50`` (all ending
    at ``TRAIN_END = 2019-12-31``). The test period is never used.

What the statistics mean, and what they do not:
  - A head difference between two wells is NOT a vertical hydraulic gradient: screened intervals
    are unknown (only investigation depths are recorded), and pairs kilometres apart also include
    the horizontal slope of the water table.
  - One observed period never establishes a permanent flow direction or a head-ordering rule
    (CLAUDE.md §3: in the Step 6b check, shallow head exceeded deep head in only 50.5 % of
    pair-weeks).
  - A pair within 100 m is classified ``SameSiteCandidate`` (geometric proximity only), never
    ``DocumentedSameSite`` unless supported by a stored document passage naming both wells (or the
    site) and both roles. A search of ``data/raw/documents/`` found no such passage, so 0 real
    pairs receive ``DocumentedSameSite``.
  - Any window with fewer than ``MIN_MATCHED_WEEKS`` (26) matched weeks reports counts only and
    no statistics (all summary statistics left NaN / unbound).

Output:
  - ``data/interim/head_pairs_<dataset>.parquet``
"""
import argparse

import geopandas as gpd
import numpy as np
import pandas as pd
from rdflib import Literal
from rdflib.namespace import RDFS, XSD

from src.config import CRS_L93, CRS_WGS84, DATASET, DATASET_DIR, INTERIM, ROOT
from src.kg import pressure

WINDOWS = pressure.WINDOWS
MIN_MATCHED_WEEKS = 26
NEAR_ZERO_TOL_M = 0.05
SAME_SITE_MAX_M = 100.0
PAIRS_CSV = INTERIM / "bdlisa_vertical_pairs.csv"
VERTICAL_DATUM = "NGF-IGN69"

# Only metadata columns are read from bdlisa_vertical_pairs.csv; full-record summaries are ignored.
PAIR_META_COLS = [
    "shallow",
    "deep",
    "shallow_entity",
    "deep_entity",
    "shallow_depth_m",
    "deep_depth_m",
    "distance_km",
    "local_superposition",
    "nested",
]


def windows():
    """Training windows (name -> (start, end)), identical to src.kg.pressure.windows()."""
    return pressure.windows()


def load_pairs(path=PAIRS_CSV, wells_df=None):
    """Load candidate pairs without their full-record summaries, compute exact Lambert-93 distance
    in metres when `wells_df` is given, and assign pair_type (SameSiteCandidate vs NearbyComparison).
    """
    df = pd.read_csv(path, usecols=PAIR_META_COLS).copy()
    df["local_superposition"] = df["local_superposition"].astype(bool)
    df["nested"] = df["nested"].astype(bool)
    if wells_df is not None:
        pts = gpd.GeoSeries(
            gpd.points_from_xy(wells_df["x"], wells_df["y"]), crs=CRS_WGS84
        ).to_crs(CRS_L93)
        xy = dict(zip(wells_df["code_bss"], zip(pts.x, pts.y)))
        dists = []
        for r in df.itertuples(index=False):
            x1, y1 = xy[r.shallow]
            x2, y2 = xy[r.deep]
            dists.append(float(np.hypot(x1 - x2, y1 - y2)))
        df["distance_m"] = dists
    else:
        df["distance_m"] = df["distance_km"].astype(float) * 1000.0
    # Proximity <= 100 m is only a SameSiteCandidate, never DocumentedSameSite.
    df["pair_type"] = np.where(
        df["distance_m"] <= SAME_SITE_MAX_M, "SameSiteCandidate", "NearbyComparison"
    )
    return df


def load_masked_heads(dataset_dir=DATASET_DIR):
    """Load quality-filtered weekly heads (m NGF) with suspect placeholder weeks masked out."""
    heads = pd.read_parquet(
        dataset_dir / "heads_weekly.parquet",
        columns=["code_bss", "week", "head"],
    ).copy()
    heads["week"] = pd.to_datetime(heads["week"])
    ph_path = dataset_dir / "placeholder_weeks.parquet"
    if ph_path.exists():
        ph = pd.read_parquet(ph_path, columns=["code_bss", "week"])
        if not ph.empty:
            ph_keys = pd.MultiIndex.from_arrays(
                [ph["code_bss"], pd.to_datetime(ph["week"])]
            )
            h_keys = pd.MultiIndex.from_arrays([heads["code_bss"], heads["week"]])
            heads = heads[~h_keys.isin(ph_keys)].copy()
    return heads.dropna(subset=["head"])


def pair_window_stats(shallow_series, deep_series, tol_m=NEAR_ZERO_TOL_M, min_weeks=MIN_MATCHED_WEEKS):
    """Compute matched/single-well counts and (when matched >= min_weeks) shallow-minus-deep
    head-difference statistics for two weekly head Series indexed by week Timestamp.
    """
    s = shallow_series.dropna()
    d = deep_series.dropna()
    s_idx = set(s.index)
    d_idx = set(d.index)
    both_idx = sorted(s_idx & d_idx)
    matched = len(both_idx)
    shallow_only = len(s_idx - d_idx)
    deep_only = len(d_idx - s_idx)

    out = {
        "matched_weeks": int(matched),
        "shallow_only_weeks": int(shallow_only),
        "deep_only_weeks": int(deep_only),
        "near_zero_tol_m": float(tol_m),
        "min_matched_weeks": int(min_weeks),
        "median_diff_m": np.nan,
        "p10_diff_m": np.nan,
        "p90_diff_m": np.nan,
        "frac_positive": np.nan,
        "frac_negative": np.nan,
        "frac_near_zero": np.nan,
    }
    if matched < min_weeks:
        return out

    diff = (s.loc[both_idx].to_numpy(dtype=float) - d.loc[both_idx].to_numpy(dtype=float))
    n = float(matched)
    n_pos = int(np.sum(diff > tol_m))
    n_neg = int(np.sum(diff < -tol_m))
    n_zero = matched - n_pos - n_neg
    out.update({
        "median_diff_m": float(np.median(diff)),
        "p10_diff_m": float(np.quantile(diff, 0.10)),
        "p90_diff_m": float(np.quantile(diff, 0.90)),
        "frac_positive": n_pos / n,
        "frac_negative": n_neg / n,
        "frac_near_zero": n_zero / n,
    })
    return out


def summaries(
    pairs_df=None,
    heads_df=None,
    wells_df=None,
    tol_m=NEAR_ZERO_TOL_M,
    min_weeks=MIN_MATCHED_WEEKS,
    window_map=None,
):
    """One row per candidate vertical pair and training window (train, f25, f50)."""
    if wells_df is None:
        wells_df = pd.read_parquet(DATASET_DIR / "wells.parquet")
    if pairs_df is None:
        pairs_df = load_pairs(PAIRS_CSV, wells_df=wells_df)
    if heads_df is None:
        heads_df = load_masked_heads(DATASET_DIR)
    if window_map is None:
        window_map = windows()

    rows = []
    for wname, (start, end) in window_map.items():
        sub = heads_df[heads_df["week"].between(start, end)]
        by_well = {
            code: grp.set_index("week")["head"]
            for code, grp in sub.groupby("code_bss")
        }
        empty = pd.Series(dtype=float)
        for p in pairs_df.itertuples(index=False):
            stats = pair_window_stats(
                by_well.get(p.shallow, empty),
                by_well.get(p.deep, empty),
                tol_m=tol_m,
                min_weeks=min_weeks,
            )
            rows.append({
                "shallow": p.shallow,
                "deep": p.deep,
                "shallow_entity": p.shallow_entity,
                "deep_entity": p.deep_entity,
                "shallow_depth_m": p.shallow_depth_m,
                "deep_depth_m": p.deep_depth_m,
                "distance_m": float(p.distance_m),
                "local_superposition": bool(p.local_superposition),
                "pair_type": p.pair_type,
                "window": wname,
                "start": start,
                "end": end,
                **stats,
            })
    return pd.DataFrame(rows)


def out_path(dataset=DATASET):
    return INTERIM / f"head_pairs_{dataset}.parquet"


def add(kg, rel, wells, versions, table=None):
    """Add CQ13 comparable well pairs and training-window head-difference summaries to the KG
    (called from src.kg.build_kg for v5 only); returns summary counts.
    """
    from src.kg.build_kg import L, PROV, SOSA, TIME, dbl, file_date, iri, producing_commit

    before = len(kg.g)
    pq_path = out_path()
    if table is None:
        if pq_path.exists():
            table = pd.read_parquet(pq_path)
        else:
            table = summaries(wells_df=wells)

    r_pairs = kg.node(
        iri("release", f"head-pairs-{DATASET}"),
        L.DataRelease,
        f"CQ13 comparable well pairs and training-window head-difference summaries (dataset {DATASET})",
        "en",
    )
    rel_day = file_date(pq_path) if pq_path.exists() else file_date(DATASET_DIR / "meta.json")
    kg.add(r_pairs, L.releaseDate, Literal(rel_day, datatype=XSD.date))
    kg.add(r_pairs, RDFS.comment, Literal(
        f"Training-window summaries (train, f25, f50; never test) of quality-filtered weekly heads "
        f"(m NGF, placeholder weeks masked) stored in {pq_path.relative_to(ROOT)}.",
        lang="en",
    ))
    rel["head-pairs"] = r_pairs

    code_ver = producing_commit(pq_path, "src/kg/head_pairs.py") if pq_path.exists() else versions["kg"]
    exe = kg.node(
        iri("execution", f"head-pairs-{DATASET}"),
        L.RuleExecution,
        f"CQ13 training-window head-difference summary computation ({DATASET})",
        "en",
    )
    kg.add(exe, L.codeVersion, Literal(code_ver))
    kg.add(exe, PROV.used, rel[f"dataset-{DATASET}"])
    kg.add(exe, PROV.used, rel["bdlisa-v3-occ"])
    kg.add(r_pairs, PROV.wasGeneratedBy, exe)

    # Reuse the exact training-window intervals built by pressure_states (or create them if absent).
    intervals = {}
    for wname, (start, end) in windows().items():
        iv = kg.node(iri("interval", "training-window", wname), TIME.ProperInterval)
        stop = (end + pd.Timedelta(days=1)).date().isoformat()
        for pred, day in ((TIME.hasBeginning, start.date().isoformat()), (TIME.hasEnd, stop)):
            inst = kg.node(iri("instant", day), TIME.Instant)
            kg.add(inst, TIME.inXSDDate, Literal(day, datatype=XSD.date))
            kg.add(iv, pred, inst)
        intervals[wname] = iv

    key_of = {
        w.code_bss: (w.bss_id if isinstance(w.bss_id, str) and w.bss_id else w.code_bss)
        for w in wells.itertuples(index=False)
    }
    pair_type_iri = {
        "NearbyComparison": L.NearbyComparison,
        "SameSiteCandidate": L.SameSiteCandidate,
        "DocumentedSameSite": L.DocumentedSameSite,
    }

    # Emit one WellPair per unique (shallow, deep) pair
    pair_nodes = {}
    by_type = {}
    unique_pairs = table.drop_duplicates(["shallow", "deep"])
    for p in unique_pairs.itertuples(index=False):
        sk, dk = key_of[p.shallow], key_of[p.deep]
        pn = kg.node(
            iri("well-pair", sk, dk),
            L.WellPair,
            f"{p.shallow} ({p.shallow_entity}) over {p.deep} ({p.deep_entity})",
            "en",
        )
        kg.add(pn, L.shallowWell, iri("piezometer", sk))
        kg.add(pn, L.deepWell, iri("piezometer", dk))
        kg.add(pn, L.shallowUnit, iri("unit", p.shallow_entity))
        kg.add(pn, L.deepUnit, iri("unit", p.deep_entity))
        kg.add(pn, L.horizontalDistanceM, dbl(float(p.distance_m), 1))
        if pd.notna(p.shallow_depth_m):
            kg.add(pn, L.shallowInvestigationDepthM, dbl(float(p.shallow_depth_m)))
        if pd.notna(p.deep_depth_m):
            kg.add(pn, L.deepInvestigationDepthM, dbl(float(p.deep_depth_m)))
        kg.add(pn, L.localSuperposition, Literal(bool(p.local_superposition), datatype=XSD.boolean))
        kg.add(pn, L.pairType, pair_type_iri[p.pair_type])
        kg.add(pn, L.inRelease, r_pairs)
        kg.add(pn, PROV.wasGeneratedBy, exe)
        note = (
            "Same-site proximity candidate (<= 100 m horizontally), not documented as a nested "
            "site in any stored passage; screened intervals are unknown."
            if p.pair_type == "SameSiteCandidate"
            else "Nearby vertical comparison (<= 5 km) across superposed BD LISA units: includes "
            "horizontal water-table variation; screened intervals are unknown."
        )
        kg.add(pn, RDFS.comment, Literal(note, lang="en"))
        pair_nodes[(p.shallow, p.deep)] = pn
        by_type[p.pair_type] = by_type.get(p.pair_type, 0) + 1

    # Emit one HeadDifferenceSummary per pair x training window
    n_summaries = 0
    n_with_stats = 0
    for r in table.itertuples(index=False):
        sk, dk = key_of[r.shallow], key_of[r.deep]
        obs = kg.node(iri("head-diff", sk, dk, r.window), L.HeadDifferenceSummary)
        kg.add(obs, SOSA.hasFeatureOfInterest, pair_nodes[(r.shallow, r.deep)])
        kg.add(obs, SOSA.observedProperty, L.ShallowMinusDeepHeadDifference)
        kg.add(obs, SOSA.usedProcedure, L.WeeklyHeadDifferenceSummaryProcedure)
        kg.add(obs, SOSA.phenomenonTime, intervals[r.window])
        kg.add(obs, L.assessmentWindow, Literal(str(r.window)))
        kg.add(obs, L.verticalDatum, Literal(VERTICAL_DATUM))
        kg.add(obs, L.matchedWeeks, Literal(int(r.matched_weeks), datatype=XSD.integer))
        kg.add(obs, L.shallowOnlyWeeks, Literal(int(r.shallow_only_weeks), datatype=XSD.integer))
        kg.add(obs, L.deepOnlyWeeks, Literal(int(r.deep_only_weeks), datatype=XSD.integer))
        kg.add(obs, L.minMatchedWeeks, Literal(int(r.min_matched_weeks), datatype=XSD.integer))
        kg.add(obs, L.nearZeroToleranceM, dbl(float(r.near_zero_tol_m)))
        if int(r.matched_weeks) >= int(r.min_matched_weeks):
            kg.add(obs, L.medianHeadDifferenceM, dbl(float(r.median_diff_m)))
            kg.add(obs, L.p10HeadDifferenceM, dbl(float(r.p10_diff_m)))
            kg.add(obs, L.p90HeadDifferenceM, dbl(float(r.p90_diff_m)))
            kg.add(obs, L.fractionPositive, dbl(float(r.frac_positive)))
            kg.add(obs, L.fractionNegative, dbl(float(r.frac_negative)))
            kg.add(obs, L.fractionNearZero, dbl(float(r.frac_near_zero)))
            n_with_stats += 1
        kg.add(obs, L.inRelease, r_pairs)
        kg.add(obs, PROV.wasGeneratedBy, exe)
        n_summaries += 1

    triples_added = len(kg.g) - before
    print(
        f"head_pairs (CQ13): added {triples_added} triples "
        f"({len(pair_nodes)} pairs {by_type}, {n_summaries} window summaries, "
        f"{n_with_stats} with statistics)"
    )
    return {
        "pairs": len(pair_nodes),
        "pairs_by_type": by_type,
        "documented_same_site_pairs": by_type.get("DocumentedSameSite", 0),
        "window_summaries": n_summaries,
        "summaries_with_statistics": n_with_stats,
        "min_matched_weeks": MIN_MATCHED_WEEKS,
        "near_zero_tolerance_m": NEAR_ZERO_TOL_M,
        "triples_added": triples_added,
    }


def main():
    argparse.ArgumentParser(description=__doc__.split("\n\n")[0]).parse_args()
    t = summaries()
    dest = out_path()
    dest.parent.mkdir(parents=True, exist_ok=True)
    t.to_parquet(dest, index=False)
    types = t.drop_duplicates(["shallow", "deep"])["pair_type"].value_counts().to_dict()
    with_stats = int(t["median_diff_m"].notna().sum())
    print(
        f"{len(t)} pair-window rows ({t.drop_duplicates(['shallow', 'deep']).shape[0]} pairs: {types}; "
        f"{with_stats}/{len(t)} with statistics at min_weeks={MIN_MATCHED_WEEKS}, "
        f"tol={NEAR_ZERO_TOL_M} m)"
    )
    print(f"-> {dest}")


if __name__ == "__main__":
    main()
