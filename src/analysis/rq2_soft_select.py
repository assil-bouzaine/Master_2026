"""Choose v5's RQ2 soft strength on validation only (plan v3 §9 item 4).

    PFE_DATASET=v5 python -m src.analysis.rq2_soft_select

Require the complete R1 grid and the none run before writing the choice used
by p5_M4b. Rebuild validation ensembles from seeds; saved test scores are never
read. The same rule remains available to the contrast report.
"""
import json

import numpy as np

from src.analysis import arms_report as arms
from src.config import DATASET, ROOT
from src.models.evaluate import RESULTS
from src.models.manifest import code_version

CONFIG = ROOT / "configs" / "phase5_contrasts.json"


def select(config, runs):
    """Return a complete choice or refuse before any output file is opened."""
    missing = set()
    none_run = "p5_M4_D_none_r1"
    none = runs.metrics(none_run, "")
    if none is None or not np.isfinite(arms.ladder.per_well(none, split="validation").median()):
        missing.add(none_run)
    chosen, reason, entries = arms._select_soft(
        runs, "p5_M4_D_soft{best}_r1", 1, config["soft_candidates"], missing)
    if missing or chosen is None:
        raise ValueError("RQ2 choice requires complete validation runs: " + ", ".join(sorted(missing)))
    return {"chosen": chosen, "reason": reason, "entries": entries,
            "rule": "arms_report._select_soft (plan v3 §9 item 4)", "code_version": code_version()}


def main():
    if DATASET != "v5":
        raise SystemExit("rq2_soft_select requires PFE_DATASET=v5")
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    runs = arms.SavedRuns(RESULTS, planned_seeds=config.get("planned_seeds"), validation_only=True)
    try:
        choice = select(config, runs)
    except (ValueError, FileNotFoundError) as error:
        raise SystemExit(str(error)) from error
    output = RESULTS / "p5_M4_choice.json"
    output.write_text(json.dumps(choice, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"-> {output} (λ = {choice['chosen']}: {choice['reason']})")


if __name__ == "__main__":
    main()
