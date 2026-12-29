"""Make every final report and figure again and compare it with the committed one (step 13 of docs/final_plan.md).

    PYTHONIOENCODING=utf-8 .venv/bin/python scripts/regenerate_reports.py                 # all, two at a time
    PYTHONIOENCODING=utf-8 .venv/bin/python scripts/regenerate_reports.py --only zones greenhouse
    PYTHONIOENCODING=utf-8 .venv/bin/python scripts/regenerate_reports.py --compare        # compare only, run nothing

Nothing is fitted: each command reads saved runs and tables. The reports are written over the committed files, so the working tree must be clean for docs/ and
reports/ before a run, and git then shows what moved. Lines that only carry a date, a commit or a running time do not count. Exit 1 if a command fails or a number
moves. Logs: results/_regenerate/. The reports of the older rounds (v3, v4) are records of those rounds and are not made again.
"""
import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "results" / "_regenerate"
V5 = {"PFE_DATASET": "v5"}
V5C = V5 | {"PFE_DATASET_DIR": "data/processed/dataset_v5c"}
FINAL = V5C | {"PFE_RESULTS": "results/v5c"}
JOBS = {  # name: (settings, command, what it writes)
    "arms_v5": (V5, "src.analysis.arms_report", ["docs/results_arms_v5.md"]),
    "twin_v5": (V5, "src.analysis.twin_v2_report", ["docs/results_twin_v5.md"]),
    "signs_v5": (V5, "src.analysis.rq2_signs_v5", ["docs/rq2_signs_v5.md"]),
    "benchmark_v5": (V5, "src.explain.r5_xai report", ["docs/xai_benchmark_v5.md", "reports/figures/r5_deletion_v5.png", "reports/figures/r5_randomisation_v5.png"]),
    "river_v5": (V5, "src.analysis.r5_river_shortcut --allow-test-period", ["docs/r5_river_shortcut_v5.md"]),
    "forecast_v5": (V5, "src.analysis.forecast_report", ["docs/results_forecast_v5.md"]),
    "baselines_v5": (V5, "src.analysis.baseline_report", ["docs/results_baselines_v5.md"]),
    "hydro_v5": (V5, "src.analysis.hydro_errors", ["docs/results_hydro_v5.md"]),
    "tuning_v5": (V5, "src.analysis.hgnn_tuning_report", ["docs/hgnn_tuning_v5.md"]),
    "alignment": (V5, "src.kg.align_report", ["docs/alignment_hcat_v5.md"]),
    "refit_v5c": ({}, "src.analysis.v5c_reading --allow-test-period", ["docs/results_v5c.md"]),
    "land_cover_v5c": (FINAL, "src.analysis.land_cover_reading --allow-test-period", ["docs/results_land_cover_v5c.md"]),
    "final_arms_v5c": (FINAL, "src.analysis.final_arms_reading --allow-test-period", ["docs/results_final_arms_v5c.md"]),
    "baselines_v5c": (FINAL, "src.analysis.baseline_report", ["docs/results_baselines_v5c.md"]),
    "hydro_v5c": (FINAL, "src.analysis.hydro_errors", ["docs/results_hydro_v5c.md"]),
    "nitrates": ({}, "src.analysis.nitrates", ["docs/results_nitrates.md", "reports/figures/nitrates_plain.png"]),
    "zones": (V5C, "src.analysis.functional_zones_report", ["docs/results_zones.md", "reports/figures/functional_zones.png"]),
    "crop_change": (FINAL, "src.analysis.crop_change_report", ["docs/results_crop_change.md", "reports/figures/crop_change.png"]),
    "farms": (V5C, "src.analysis.farms_and_uses", ["docs/results_farms_and_uses.md", "reports/figures/farms_and_uses.png"]),
    "greenhouse": (V5C, "src.analysis.greenhouse_report", ["docs/results_greenhouse.md", "reports/figures/greenhouse.png"]),
    "reuse": (V5, "src.kg.reuse_report", ["docs/ontology_reuse_tn.md"]),
    "terms": (V5, "src.kg.term_usage", ["docs/ontology_term_usage.md"]),
    "country_terms": (V5, "src.kg.country_terms", ["docs/ontology_country_terms.md"]),
}
PASSING = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:\+\d{2}:\d{2}|Z)?|\b[0-9a-f]{7,12}(?:\+uncommitted-[0-9a-f]{12})?\b|\b\d+(?:\.\d+)? ?(?:s|ms|min)\b|\b20\d\d-\d\d-\d\d\b")


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True)


def moved(path):
    """'same', 'date only', or the first line that differs; figures are compared by their pixels."""
    old, new = git("show", f"HEAD:{path}").stdout, (ROOT / path).read_bytes()
    if old == new:
        return "same"
    if path.endswith(".png"):
        import io
        import numpy as np
        from PIL import Image
        a, b = (np.asarray(Image.open(io.BytesIO(x)).convert("RGB")).astype(int) for x in (old, new))
        return "same picture" if a.shape == b.shape and np.abs(a - b).max() <= 2 else "picture differs"
    a, b = (PASSING.sub("*", x.decode("utf-8")).splitlines() for x in (old, new))
    if a == b:
        return "date only"
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return f"DIFFERS at line {n + 1}: {(b[n] if n < len(b) else '(end)')[:110]}"


def run(name):
    settings, command, _ = JOBS[name]
    env = {k: v for k, v in os.environ.items() if not k.startswith("PFE_")} | {"PYTHONIOENCODING": "utf-8"} | settings
    start = time.time()
    with open(LOGS / f"{name}.log", "w", encoding="utf-8") as log:
        code = subprocess.run([sys.executable, "-m", *command.split()], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    print(f"{time.strftime('%T')} {name}: {'done' if code == 0 else f'FAILED ({code})'} in {time.time() - start:.0f} s", flush=True)
    return code


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", nargs="+", choices=list(JOBS), metavar="NAME", default=list(JOBS))
    ap.add_argument("--compare", action="store_true", help="run nothing")
    ap.add_argument("--lanes", type=int, choices=(1, 2), default=2, help="commands at the same time; 1 beside a graph rebuild or the tests")
    a = ap.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    codes = {}
    if not a.compare:
        dirty = git("status", "--porcelain", "--", *(f for n in a.only for f in JOBS[n][2])).stdout.decode()
        if dirty:
            sys.exit(f"commit or restore these first, or the comparison means nothing:\n{dirty}")
        with ThreadPoolExecutor(a.lanes) as pool:
            codes = dict(zip(a.only, pool.map(run, a.only)))
    bad = [n for n, c in codes.items() if c]
    for n in a.only:
        for f in JOBS[n][2]:
            verdict = moved(f)
            bad += [n] if verdict.startswith(("DIFFERS", "picture differs")) else []
            print(f"{f:<48} {verdict}")
    print("every number and figure is the committed one" if not bad else f"to look at: {', '.join(dict.fromkeys(bad))}")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
