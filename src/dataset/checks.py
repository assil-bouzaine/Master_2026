"""Automatic checks of a built dataset against the raw records (docs/final_plan.md, Phase 1 step 3).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.dataset.checks [--dataset-dir data/processed/dataset_v5c]

The audit of 2026-12-22 found three faults that every earlier review had missed. Each check compares the finished tables
with the raw files, so it catches the fault whatever rule was meant to prevent it:

1. missing pumping reports: a facility that declares a use before and after at most two undeclared years must have a
   volume in those years (a recoded borehole is exempt, as in rule 6 of src/dataset/bnpe_v3.py);
2. changed reference heights: when the reference elevation (level + depth) of a well changes across a gap of at least
   GAP_DAYS days, nobody can see whether the series continues. Each such change needs a verdict in
   configs/reference_changes.csv, and a series judged broken may not keep weeks from before the break;
3. impossible values: heads more than MAX_HEAD_OFFSET_M from the well's median, negative rain, ETP, discharge or volumes,
   missing pumping volumes, duplicate rows.

`src.dataset.build` prints the faults after every build. The frozen versions v1 to v5 keep theirs, so they only warn;
from v5c on (src/dataset/corrected.py) a fault stops the build.
"""
import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from src.config import CRS_L93, CRS_WGS84, DATASET_DIR, RAW, ROOT

REVIEWED = ROOT / "configs" / "reference_changes.csv"
GAP_DAYS = 30
MIN_REF_CHANGE_M = 0.05
MAX_HEAD_OFFSET_M = 500.0
KEYS = {"heads_weekly": ["code_bss", "week"], "forcing_weekly": ["cell_id", "week"],
        "rivers_weekly": ["code_station", "week"], "pumping_weekly": ["code_ouvrage", "usage", "week"]}


def pumping_gaps(declared, weekly, position=None):
    """Undeclared years between declared ones that the weekly table leaves without a volume.
    declared: rows code_ouvrage, source, usage, annee, volume. weekly: code_ouvrage, usage, week, volume_m3."""
    from src.dataset.bnpe_v3 import fill_internal_gaps
    d = declared.dropna(subset=["usage"])
    d = d[~d["usage"].astype(str).str.startswith("hydropower")]
    vol = d.groupby(["source", "usage", "code_ouvrage", "annee"])["volume"].sum().unstack("annee")
    filled, mask = fill_internal_gaps(vol, position)
    gaps = filled.where(mask).stack().rename("expected_m3").reset_index()
    if gaps.empty:
        return gaps
    have = weekly.assign(annee=weekly["week"].dt.year).groupby(["code_ouvrage", "usage", "annee"])["volume_m3"].sum()
    got = have.reindex(pd.MultiIndex.from_frame(gaps[["code_ouvrage", "usage", "annee"]])).fillna(0).to_numpy()
    return gaps[(got == 0) & (gaps["expected_m3"] > 0)].reset_index(drop=True)


def reference_changes(raw):
    """Changes of reference elevation across a gap of at least GAP_DAYS days, for one well's raw daily records."""
    d = raw.dropna(subset=["niveau_nappe_eau", "profondeur_nappe"])
    d = d[(d["niveau_nappe_eau"] - d["niveau_nappe_eau"].median()).abs() <= MAX_HEAD_OFFSET_M]
    ref = (d["niveau_nappe_eau"] + d["profondeur_nappe"]).groupby(pd.to_datetime(d["date_mesure"])).median().sort_index()
    days = ref.index.to_series().diff().dt.days
    t = pd.DataFrame({"gap_days": days, "before": ref.shift(), "after": ref})
    t = t[(t["gap_days"] >= GAP_DAYS) & ((t["after"] - t["before"]).abs() > MIN_REF_CHANGE_M)]
    return t.rename_axis("date").reset_index()


def reference_faults(changes, heads, reviewed):
    """changes: code_bss, date, gap_days, before, after. heads: code_bss, week. reviewed: code_bss, date, verdict."""
    faults = []
    verdicts = {(r.code_bss, pd.Timestamp(r.date)): r.verdict for r in reviewed.itertuples()}
    if not set(verdicts.values()) <= {"kept", "cut"}:
        raise ValueError(f"{REVIEWED.name}: a verdict is 'kept' or 'cut'")
    for r in changes.itertuples():
        verdict = verdicts.get((r.code_bss, r.date))
        weeks = heads.loc[heads["code_bss"].eq(r.code_bss), "week"]
        # a week is labelled by its last day, so the week that holds the first new measurement ends on or after it
        earlier = int((weeks < r.date).sum())
        text = f"{r.code_bss}: reference {r.before:.2f} -> {r.after:.2f} m NGF on {r.date.date()} after {r.gap_days:.0f} days"
        if verdict is None and earlier:
            faults.append(f"{text}, not reviewed in configs/{REVIEWED.name}")
        elif verdict == "cut" and earlier:
            faults.append(f"{text}, judged a break, but {earlier} earlier weeks are still in the dataset")
    return faults


def value_faults(tables):
    faults = []
    for name, keys in KEYS.items():
        n = int(tables[name].duplicated(keys).sum())
        if n:
            faults.append(f"{name}: {n} duplicate rows")
    h = tables["heads_weekly"]
    off = (h["head"] - h.groupby("code_bss")["head"].transform("median")).abs() > MAX_HEAD_OFFSET_M
    faults += [f"{r.code_bss}: head {r.head:.0f} m NGF in the week of {r.week.date()}" for r in h[off].itertuples()]
    for name, columns in (("forcing_weekly", ("rain", "ETP")), ("rivers_weekly", ("q_m3s",)),
                          ("pumping_weekly", ("volume_m3",))):
        for c in columns:
            n = int((tables[name][c] < 0).sum())
            if n:
                faults.append(f"{name}: {n} negative values of {c}")
    n = int(tables["pumping_weekly"]["volume_m3"].isna().sum())
    if n:
        faults.append(f"pumping_weekly: {n} missing volumes")
    return faults


def run(folder, config=None):
    """Every fault of the dataset in `folder`, as {check: [text]}. config: its build configuration (default: meta.json)."""
    from src.analysis.bnpe_profile import load as load_bnpe
    from src.dataset.build import BAD_QUALITY
    from src.ingest.hubeau_piezo import safe_name
    folder = Path(folder)
    config = config or json.loads((folder / "meta.json").read_text())["config"]
    tables = {name: pd.read_parquet(folder / f"{name}.parquet") for name in KEYS}

    d = load_bnpe(config.get("bnpe_snapshot"))
    first = d.groupby("code_ouvrage")[["longitude", "latitude"]].first()
    g = gpd.GeoSeries(gpd.points_from_xy(first["longitude"], first["latitude"]), crs=CRS_WGS84).to_crs(CRS_L93)
    gaps = pumping_gaps(d, tables["pumping_weekly"], dict(zip(first.index, zip(g.x, g.y))))
    pumping = [f"{source} {usage} {int(year)}: {len(t)} facilities read as zero, {t['expected_m3'].sum() / 1e6:.2f} Mm3"
               for (source, usage, year), t in gaps.groupby(["source", "usage", "annee"])]

    root = RAW / "hubeau"
    chron = (root / "snapshots" / config["piezo_snapshot"] if config.get("piezo_snapshot") else root) / "chroniques"
    parts = []
    for code in tables["heads_weekly"]["code_bss"].unique():
        raw = pd.read_parquet(chron / f"{safe_name(code)}.parquet",
                              columns=["date_mesure", "niveau_nappe_eau", "profondeur_nappe", "qualification"])
        raw = raw[(raw["date_mesure"] >= config["forcing_start"]) & ~raw["qualification"].isin(BAD_QUALITY)]
        parts.append(reference_changes(raw).assign(code_bss=code))
    reference = reference_faults(pd.concat(parts, ignore_index=True), tables["heads_weekly"],
                                 pd.read_csv(REVIEWED, dtype=str))
    return {"missing pumping reports": pumping, "changed reference heights": reference,
            "impossible values": value_faults(tables)}


def report(faults):
    for check, found in faults.items():
        print(f"  check, {check}: " + ("ok" if not found else f"{len(found)} fault(s)"))
        for text in found:
            print(f"    !! {text}")
    return sum(map(len, faults.values()))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    a = ap.parse_args(argv)
    print(a.dataset_dir)
    return int(report(run(a.dataset_dir)) > 0)


if __name__ == "__main__":
    sys.exit(main())
