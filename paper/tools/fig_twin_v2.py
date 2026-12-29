"""Draw the final twin's result (paper section 6.1) and write its numbers.

Seventy synthetic aquifers with known truth (analysis plan v3 section 7): the main case (30, the criterion fixed before the runs) and four variants (10 each,
descriptive). For each aquifer, the error of the model with the knowledge graph (arm D) and with the true links (arm T), divided by the error with the distance
graph (arm C), for two things: the simulated level in the drought, and the effect of pumping that the model attributes. Below 1 is better than the distance graph.

    PYTHONIOENCODING=utf-8 .venv/bin/python paper/tools/fig_twin_v2.py [--out DIR] [--tables-out DIR]
"""
import argparse
import json
from math import comb
from pathlib import Path
import sys

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config import ROOT

RUNS = ROOT / "results" / "v5"
OUT, TABLES_OUT = ROOT / "paper" / "figures", ROOT / "paper" / "tables"
COMMAND = "PYTHONIOENCODING=utf-8 .venv/bin/python paper/tools/fig_twin_v2.py"
# run / cell, number of aquifers, words on the figure, name in the commands
CASES = (("twin_v2/e0.1_u0.3_p0.3_n0.25_rec_base", 30, "Main case", "Main"),
         ("twin_v2_slices/e0.1_u0.3_p0.1_n0.25_rec_base", 10, "Weak pumping signal", "Weak"),
         ("twin_v2_slices/e0.1_u0.3_p0.5_n0.25_rec_base", 10, "Strong pumping signal", "Strong"),
         ("twin_v2_slices/e0.1_u0.3_p0.3_n0.25_ind_base", 10, "Pumping not timed\nby the weather", "Independent"),
         ("twin_v2_slices/e0.1_u0.3_p0.3_n0.25_rec_G", 10, "Rain, river and canal\nlinks wrong in the graph", "OtherLinks"))
MEASURES = (("level", "Error of the simulated level"), ("pumping", "Error of the pumping effect"))
INK, BLUE, GREY = "#263444", "#0072b2", "#76828c"


def worlds():
    """One row per aquifer: errors relative to the distance graph, and the errors of the pumping effect themselves."""
    rows = []
    for folder, n, _, key in CASES:
        files = sorted((RUNS / folder).glob("world_*.json"), key=lambda f: int(f.stem.split("_")[1]))
        if len(files) != n:
            raise ValueError(f"{folder}: {len(files)} aquifers, expected {n}")
        for f in files:
            s = json.loads(f.read_text(encoding="utf-8"))["scores"]
            rows.append({"case": key, "world": int(f.stem.split("_")[1]),
                         **{f"level_{a}": float(np.exp(s[f"log_rmse_{a}_over_C"])) for a in "DT"},
                         **{f"pumping_{a}": s[f"pumping_error_{a}"] / s["pumping_error_C"] for a in "DT"},
                         **{f"error_{a}": s[f"pumping_error_{a}"] for a in "CDT"},
                         **{f"cut_{a}": s[f"intervention_well_rel_error_{a}"] for a in "CDT"}})
    return pd.DataFrame(rows)


def draw(w, out):
    fig, axes = plt.subplots(1, 2, sharey=True, sharex=True, figsize=(190 / 25.4, 92 / 25.4), facecolor="white")
    fig.subplots_adjust(left=0.215, right=0.985, bottom=0.145, top=0.80, wspace=0.07)
    for ax, (measure, title), letter in zip(axes, MEASURES, "ab"):
        ax.axvline(1, color="#58636c", linewidth=0.8, zorder=1)
        for i, (_, n, _, key) in enumerate(CASES):
            g = w[w["case"] == key]
            spread = np.linspace(-0.13, 0.13, n)[np.argsort(np.argsort(g["world"].to_numpy()))]
            for arm, shift, style in (("D", -0.17, {"marker": "o", "s": 17, "facecolor": BLUE, "edgecolor": "white", "linewidth": 0.4}),
                                      ("T", 0.19, {"marker": "D", "s": 11, "facecolor": "white", "edgecolor": GREY, "linewidth": 0.7})):
                x = g[f"{measure}_{arm}"].to_numpy()
                ax.scatter(x, i + shift + spread, zorder=3, label={"D": "Knowledge graph", "T": "True links (reference)"}[arm] if i == 0 else None, **style)
                ax.plot([np.median(x)] * 2, [i + shift - 0.17, i + shift + 0.17], color=INK if arm == "D" else GREY, linewidth=1.8 if arm == "D" else 1.2, zorder=4, solid_capstyle="butt")
            better = int((g[f"{measure}_D"] < 1).sum())
            ax.text(1.235, i - 0.17, f"{better} of {n}", ha="right", va="center", fontsize=7.4, color=INK, fontweight="bold" if i == 0 else "normal")
        ax.set_title(f"({letter}) {title}", loc="left", fontsize=8.4, color=INK, pad=7, fontweight="bold")
        ax.set(xlim=(0.43, 1.24), ylim=(len(CASES) - 0.45, -0.55), xticks=[0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1])
        ax.tick_params(length=2.5, width=0.6, labelsize=7.4, colors=INK, pad=2.5)
        ax.tick_params(axis="y", length=0)
        for spine in ("top", "right", "left"):
            ax.spines[spine].set_visible(False)
        ax.spines["bottom"].set(color="#596777", linewidth=0.65)
        ax.grid(axis="x", color="#e3e8ec", linewidth=0.5, zorder=0)
        ax.set_axisbelow(True)
        for y in range(1, len(CASES)):
            ax.axhline(y - 0.5, color="#d5dbe0" if y > 1 else "#9aa5ae", linewidth=0.5)
    axes[0].set_yticks(range(len(CASES)), [f"{words}\n({n} aquifers)" for _, n, words, _ in CASES])
    fig.supxlabel("Error divided by the error with the distance graph (below 1: better)", x=0.6, y=0.02, fontsize=7.8, color=INK)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.205, 1.0), ncol=2, frameon=False, fontsize=7.6, labelcolor=INK, handletextpad=0.3, columnspacing=1.8)
    fig.text(0.215, 0.895, "Vertical ticks: medians. Counts: aquifers where the knowledge graph is better than the distance graph.", fontsize=7.2, color="#4c5a66")
    low, high = axes[0].get_xlim()
    if not w[[f"{m}_{a}" for m, _ in MEASURES for a in "DT"]].stack().between(low, high).all():
        raise ValueError("a point falls outside the axes")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"pdf.fonttype": 42}):
        fig.savefig(out / "twin_v2.pdf", metadata={"Title": "Synthetic aquifers: level and pumping effect", "CreationDate": None})
        fig.savefig(out / "twin_v2.png", dpi=200)
    plt.close(fig)


def numbers(w):
    """LaTeX commands, each with its source beside it."""
    lines = [f"% Generated by {COMMAND}; sources: results/v5/twin_v2, results/v5/twin_v2_slices (scores of each world_<n>.json)"]

    def put(name, value, source):
        lines.append(rf"\newcommand{{\twinTwo{name}}}{{\num{{{value}}}}} % {source}")
    for folder, n, _, key in CASES:
        g = w[w["case"] == key]
        put(f"{key}Worlds", n, f"{folder}: files")
        put(f"{key}PumpingBetter", int((g["pumping_D"] < 1).sum()), f"{folder}: worlds with pumping_error_D < pumping_error_C")
        put(f"{key}LevelBetter", int((g["level_D"] < 1).sum()), f"{folder}: worlds with log_rmse_D_over_C < 0")
        for a in "CDT":
            put(f"{key}PumpingError{a}", f"{g[f'error_{a}'].median():.2f}", f"{folder}: median pumping_error_{a}")
        for m in ("pumping", "level"):
            put(f"{key}{m.capitalize()}Percent", f"{100 * (g[f'{m}_D'].median() - 1):.0f}", f"{folder}: 100 * (median ratio D/C - 1), {m}")
    g = w[w["case"] == "Main"]
    k, n = int((g["pumping_D"] < 1).sum()), len(g)
    p = sum(comb(n, j) for j in range(k, n + 1)) / 2 ** n
    put("SignP", f"{p:.1e}", "exact one-sided sign test of the main case")
    for a in "CDT":
        put(f"MainCutError{a}", f"{g[f'cut_{a}'].median():.2f}", f"{CASES[0][0]}: median intervention_well_rel_error_{a}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT, help="directory for the PDF and PNG")
    parser.add_argument("--tables-out", type=Path, default=TABLES_OUT, help="directory for twin_v2_numbers.tex")
    args = parser.parse_args(argv)
    w = worlds()
    draw(w, args.out)
    args.tables_out.mkdir(parents=True, exist_ok=True)
    (args.tables_out / "twin_v2_numbers.tex").write_text(numbers(w), encoding="utf-8", newline="\n")
    print(f"{len(w)} aquifers; wrote twin_v2.pdf, twin_v2.png and twin_v2_numbers.tex")


if __name__ == "__main__":
    main()
