"""Compare saved v4 and v5 group medians without fitting or statistical tests.

Implements v5 plan R4.4 and analysis plan v3 section 0 point 2. The designs
and scored weeks differ, so differences are descriptive, not paired effects.
Missing runs stay pending while remote jobs finish.

    PFE_DATASET=v5 python -m src.analysis.v4_v5_table
    -> docs/results_v4_v5.md
"""
import os
from pathlib import Path

import pandas as pd

from src.config import RESULTS_DIR, ROOT


def _shown(path):
    """A path as written in the report: relative to the repository when inside it (no home folder in a public doc)."""
    path = Path(os.path.abspath(path))      # absolute, without following links: the data may be linked from another disk
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)

EXPLORATORY = "exploratory: design informed by v4's test scores"
PAIRS = (
    ("A", "baseline inputs, no graph", "p4_B1_A_r1", "p5_M1_A_r1"),
    ("B", "knowledge-graph facts, no graph", "p4_B1_B_r1", "p5_M1_B_r1"),
    ("C", "facts + distance graph", "p4_B2_C_r1", "p5_M2_C_r1"),
    ("D", "facts + knowledge graph (main model)", "p4_B2_D_r1", "p5_M2_D_r1"),
)
GROUPS = ("all core", "Pliocene multilayer", "recent alluvium",
          "ancient alluvium", "Corbières karst", "other")
SPLITS = (("validation", "Validation"), ("test_drought", "Drought"),
          ("test_recovery", "Recovery"))
METRICS = ("NSE", "skill", "KGE", "RMSE", "n_wells", "n_weeks")
LADDER = (("Data change", "v4", "p4_B2_D_r1", "v5", "p5_L1_r1", "v4 D", "v5 L1"),
          ("Model change", "v5", "p5_L1_r1", "v5", "p5_M2_D_r1", "v5 L1", "v5 D"))


def read_run(results, run):
    """Read one summary, retaining only the requested simulation medians.

    A missing folder or summary is normal while jobs are being pulled. Reject
    ambiguous rows rather than silently choosing a horizon or re-averaging.
    """
    folder = Path(results) / run
    if not folder.is_dir():
        return None, "run missing"
    path = folder / "metrics_summary.csv"
    if not path.is_file():
        return None, "no metrics_summary.csv yet"
    table = pd.read_csv(path)
    required = {"task", "variant", "split", "group", *METRICS}
    missing = required - set(table.columns)
    if missing:
        raise ValueError(f"{path}: missing columns {sorted(missing)}")
    table = table.loc[table["task"].eq("simulation") & table["variant"].eq("all")
                      & table["split"].isin(dict(SPLITS)) & table["group"].isin(GROUPS)]
    if table.duplicated(["split", "group"]).any():
        raise ValueError(f"{path}: multiple simulation/all rows for a split and group")
    return table.set_index(["split", "group"]), None


def fmt(value, count=False):
    """Keep unavailable scores distinct from zero; counts are stored totals."""
    if value is None or pd.isna(value):
        return "—"
    return str(int(value)) if count else f"{value:.3f}"


def score_row(table, split, group):
    if table is None or (split, group) not in table.index:
        return None
    return table.loc[(split, group)]


def comparison_table(comparisons, split, loaded, labels=("v4", "v5"), both_only=False):
    """Render saved values side by side, subtracting only the two NSE medians."""
    left, right = labels
    columns = ["Arm", "Group", f"{left} NSE", f"{right} NSE", "Δ NSE (right − left)",
               f"{left} skill", f"{right} skill", f"{left} KGE''", f"{right} KGE''",
               f"{left} RMSE (m)", f"{right} RMSE (m)",
               f"{left} n_wells", f"{right} n_wells", f"{left} n_weeks", f"{right} n_weeks"]
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    n_rows = 0
    for arm, key_a, key_b in comparisons:
        for group in GROUPS:
            a, b = (score_row(loaded[key], split, group) for key in (key_a, key_b))
            if both_only and (a is None or b is None):
                continue
            values = [arm, group]
            values += [fmt(row["NSE"] if row is not None else None) for row in (a, b)]
            values.append(fmt(b["NSE"] - a["NSE"] if a is not None and b is not None else None))
            for metric in METRICS[1:]:
                values += [fmt(row[metric] if row is not None else None,
                               count=metric in ("n_wells", "n_weeks")) for row in (a, b)]
            lines.append("| " + " | ".join(values) + " |")
            n_rows += 1
    if not n_rows:
        lines.extend(["", "No rows with both sides available yet."])
    return lines


def split_title(split, title):
    return title + (f" — {EXPLORATORY}" if split == "test_drought" else "")


def main(output=None, v4_results=None, v5_results=None):
    """Write a report from separate roots so tests never touch real results."""
    roots = {"v4": Path(v4_results) if v4_results is not None else ROOT / "results" / "v4",
             "v5": Path(v5_results) if v5_results is not None else RESULTS_DIR}
    output = Path(output) if output is not None else ROOT / "docs" / "results_v4_v5.md"
    regimes = {"R1 (reconstruction 1)": "", "R2 (leave-wells-out, reconstruction 1)": "_lwo"}
    loaded, reasons = {}, {}
    for suffix in regimes.values():
        for _, _, run4, run5 in PAIRS:
            for version, run in (("v4", run4 + suffix), ("v5", run5 + suffix)):
                loaded[version, run], reasons[version, run] = read_run(roots[version], run)
    loaded["v5", "p5_L1_r1"], reasons["v5", "p5_L1_r1"] = read_run(roots["v5"], "p5_L1_r1")

    lines = ["# v4 → v5: descriptive comparison", "",
             "Frozen v4 **Hybrid v1** is compared with v5 **Hybrid-GNN v2** for arms A–D, "
             "by aquifer group. Values are the saved medians over the group's core wells "
             "(`task=simulation`, `variant=all`); they are not recomputed.", "",
             f"Every drought number is labelled **{EXPLORATORY}** (analysis plan v3 §0 point 2). "
             "v5 was designed after reading v4's test scores. This report is descriptive only; "
             "it performs no statistical test and reports no p-value.", "",
             "The v4 and v5 scored weeks differ. v5 re-downloaded the heads on 2026-11-25; "
             "many 2024–2025 values had since been validated. Its last week is 2026-11-22, "
             "against v4's 2026-10-04. The comparison is not paired. `n_weeks` is the sum of "
             "scored well-weeks across the group, as stored, not the number of calendar weeks. "
             "`n_wells` and `n_weeks` are shown for each side.", "",
             "Δ NSE is the right median minus the left median, not a median of paired differences. "
             "KGE'' is the datum-free KGE stored in the `KGE` column. RMSE is in metres. "
             "— means an unavailable run, split/group row or metric; it never means zero.", "",
             f"Sources: v4 `{_shown(roots['v4'])}`; v5 `{_shown(roots['v5'])}`.", "",
             "| Arm | Inputs | v4 run (R1) | v5 run (R1) |", "|---|---|---|---|"]
    lines += [f"| {arm} | {description} | `{run4}` | `{run5}` |"
              for arm, description, run4, run5 in PAIRS]
    lines += ["", "R2 uses the same run names with `_lwo` appended. "
              "Its tables include only split/group rows available on both sides."]
    pending = []
    for regime, suffix in regimes.items():
        lines.extend(["", f"## {regime}"])
        comparisons = [(arm, ("v4", run4 + suffix), ("v5", run5 + suffix))
                       for arm, _, run4, run5 in PAIRS]
        for arm, key_a, key_b in comparisons:
            _add_pending(pending, f"{regime}, arm {arm}", key_a, key_b, loaded, reasons)
        for split, title in SPLITS:
            lines.extend(["", f"### {split_title(split, title)}", ""])
            lines.extend(comparison_table(comparisons, split, loaded, both_only=bool(suffix)))

    lines.extend(["", "## Ladder: separating the data and model changes", "",
                  "The data-change block compares `p4_B2_D_r1` with `p5_L1_r1`: "
                  "the v4 response model on v4 data → v5 data. The model-change block compares "
                  "`p5_L1_r1` with `p5_M2_D_r1`: v5 data, v4 model → v5 model.", "",
                  "The ladder crosses machines (Kaggle for L1, Colab for M2 D), so it is descriptive. "
                  "The brief's planned Colab TPU was replaced by a high-mem CPU runtime in "
                  "analysis plan v3 §9 item 6; the summaries do not establish the actual hardware."])
    for name, va, ra, vb, rb, left, right in LADDER:
        key_a, key_b = (va, ra), (vb, rb)
        _add_pending(pending, f"Ladder, {name.lower()}", key_a, key_b, loaded, reasons)
        lines.extend(["", f"### {name}: `{ra}` → `{rb}`"])
        for split, title in SPLITS:
            lines.extend(["", f"#### {split_title(split, title)}", ""])
            lines.extend(comparison_table([(name, key_a, key_b)], split, loaded, labels=(left, right)))

    lines.extend(["", "## Pending pairs and rows", ""])
    lines.extend(pending or ["All requested pairs and split/group rows are available."])
    available = sum(table is not None for table in loaded.values())
    lines.extend(["", f"Read {available}/{len(loaded)} run summaries; "
                  f"{len(pending)} pairs have missing runs or requested rows."])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {output}; read {available}/{len(loaded)} summaries; {len(pending)} pairs pending")
    return output


def _add_pending(pending, label, key_a, key_b, loaded, reasons):
    """Name missing files and rows, including v4, rather than inventing scores."""
    missing = []
    for key in (key_a, key_b):
        version, run = key
        if reasons[key]:
            missing.append(f"{version} `{run}`: {reasons[key]}")
            continue
        absent = [f"{split}/{group}" for split, _ in SPLITS for group in GROUPS
                  if (split, group) not in loaded[key].index]
        if absent:
            missing.append(f"{version} `{run}`: missing rows " + ", ".join(absent))
    if missing:
        pending.append(f"- {label}, `{key_a[1]}` → `{key_b[1]}`: " + "; ".join(missing) + ".")


if __name__ == "__main__":
    main()
