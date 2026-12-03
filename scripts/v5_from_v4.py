"""Stage the five frozen legacy selections for the v5 baselines (v5 plan R4.1).

    PFE_DATASET=v5 .venv/bin/python -m scripts.v5_from_v4 --check
    PFE_DATASET=v5 .venv/bin/python -m scripts.v5_from_v4

Copy best.json only, never fitted models or predictions. The immediate source is v4;
source_provenance keeps v4's original v3 copy record. Check every source and destination
before writing, so a conflict cannot leave a partly staged set. Identical JSON is kept.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELECTIONS = ("lgbm_noclim_tuned", "lstm_tuning", "ealstm_tuning", "stgnn_tuning",
              "taccari_tuning")


def stage(results, *, check=False):
    """Validate the whole set, then copy absent files unless this is a check."""
    pending = []
    for name in SELECTIONS:
        source = results / "v4" / name / "best.json"
        destination = results / "v5" / name / "best.json"
        if not source.is_file():
            raise FileNotFoundError(f"missing frozen selection: {source}")
        best = json.loads(source.read_text(encoding="utf-8"))
        best["source_provenance"] = {key: best[key] for key in
                                     ("copied_from", "copied_on", "reason") if key in best}
        best["copied_from"] = f"results/v4/{name}/best.json"
        if destination.exists():
            if json.loads(destination.read_text(encoding="utf-8")) != best:
                raise ValueError(f"refusing to overwrite a different selection: {destination}")
            print(f"{name}: identical v5 selection, kept")
        else:
            pending.append((destination, best))
    for destination, best in pending:
        if check:
            print(f"{destination.parent.name}: would copy {best['copied_from']}")
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(best, indent=1) + "\n")
            print(f"{destination.parent.name}: copied {best['copied_from']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="report without writing")
    ap.add_argument("--results-root", type=Path, default=ROOT / "results",
                    help="results tree (default: this repository's results)")
    args = ap.parse_args(argv)
    try:
        stage(args.results_root, check=args.check)
    except (OSError, ValueError) as error:
        ap.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
