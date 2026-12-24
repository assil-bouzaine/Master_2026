"""Dataset v5c: dataset v5 with the three faults of the 2026-12-22 data audit corrected.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.dataset.corrected

v5c is the dataset of record since 2026-12-22 (docs/final_plan.md); v5 stays frozen, with its results. The
conclusions drawn on v5 survive the corrections (docs/data_audit_2026-12-22.md §5). The build stops if
src/dataset/checks.py finds a fault. Same sources, snapshots, wells, folds, splits and weeks as v5; only
these change:

1. BNPE reporting gaps (rule 6 of src/dataset/bnpe_v3.py): a facility that declares before and
   after at most two undeclared years is interpolated and flagged imputed, not read as zero.
2. Broken head series (configs/series_breaks_v5c.csv): 10912X0024/F keeps only the part
   measured on its current reference elevation.
3. Implausible heads: a value more than 500 m from its station's median is dropped
   (BSS004PRUL/X, -1,397,742 m NGF on 2025-04-10, qualified "Correcte").

Models read it as version v5 through the existing overrides:
    PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c PFE_RESULTS=results/v5c
"""
import json
import shutil

import pandas as pd

from src.config import PROCESSED
from src.dataset import build

CORRECTIONS = {"bnpe_gap_rule": True, "series_breaks": "configs/series_breaks_v5c.csv",
               "max_head_offset_m": 500.0}
BASE = PROCESSED / "dataset_v5"
OUT = PROCESSED / "dataset_v5c"


def main():
    build.build_dataset("v5", cfg=build.VERSIONS["v5"] | CORRECTIONS, out=OUT, run_cq15=False,
                        enforce_checks=True)
    for name in ("irrigation_s2_wells.parquet", "irrigation_s2_rule.json"):   # untouched by the corrections
        shutil.copy2(BASE / name, OUT / name)
    a, b = (json.loads((d / "splits.json").read_text()) for d in (BASE, OUT))
    if a != b:
        raise SystemExit("v5c's splits or folds differ from v5's")
    for name in ("forcing_weekly", "rivers_weekly", "gauges", "restrictions_weekly", "placeholder_weeks"):
        if not pd.read_parquet(BASE / f"{name}.parquet").equals(pd.read_parquet(OUT / f"{name}.parquet")):
            raise SystemExit(f"v5c's {name} differs from v5's: only heads and pumping may change")


if __name__ == "__main__":
    main()
