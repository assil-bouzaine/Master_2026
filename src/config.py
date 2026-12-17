"""Project-wide paths and constants. Import from here instead of hard-coding paths."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DATA = ROOT / "data"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
FIGURES = ROOT / "reports" / "figures"

DEPARTEMENT = "66"  # Pyrénées-Orientales
CRS_WGS84 = "EPSG:4326"
CRS_L93 = "EPSG:2154"  # Lambert-93, metres: use for distances and areas

# Common analysis window (CLAUDE.md section 7, Step 4)
WINDOW_START = "2016-01-01"
WINDOW_END = "2025-12-31"

# Sub-periods of the test split, fixed from OBSERVED levels before any new run
# (docs/analysis_plan.md): the recovery starts on the first month after the drought
# trough from which the median SGI of the 33 core wells stays >= -0.5 for three
# months (December 2025, same month for the v1 and v2 SGI references).
TEST_PERIODS = {"test_drought": ("2022-05-01", "2025-11-30"),
                "test_recovery": ("2025-12-01", None)}

# Regime R3 "less data" (docs/analysis_plan.md section 4): starts of the most recent 25 %
# and 50 % of the training period, which ends on 2019-12-31 in every regime
R3_STARTS = {"f25": "2016-04-01", "f50": "2012-07-01"}

# Model-ready dataset version and its results folder (CLAUDE.md section 7, step 10).
# v1: plain wells, training from 2012 (Phase 2). v2: all dept-66 wells, training
# from 2005, pumping over the whole departement. Select with PFE_DATASET=v1|v2.
DATASET = os.environ.get("PFE_DATASET", "v2")
# PFE_DATASET_DIR overrides the processed dataset folder (absolute, or relative to the
# repo root) while keeping DATASET as the version name (e.g. post-freeze replay,
# docs/analysis_plan_v3.md §9 item 13).
DATASET_DIR = (ROOT / os.environ["PFE_DATASET_DIR"]) if os.environ.get("PFE_DATASET_DIR") \
    else PROCESSED / f"dataset_{DATASET}"
# PFE_RESULTS overrides the results folder (relative to the repo root or absolute);
# used on Camber, where folders uploaded from the laptop are read-only for the job.
RESULTS_DIR = (ROOT / os.environ["PFE_RESULTS"]) if os.environ.get("PFE_RESULTS") \
    else ROOT / "results" / DATASET
