"""Draw whether knowledge makes the simulation of the real aquifer more accurate (paper sections 6.3, 6.4 and 6.7) and write the numbers.

Each row compares two models on the same wells and weeks: the median over the wells of log(RMSE with / RMSE without), its cluster-bootstrap interval, and the share
of wells that gain. The figure shows them as ratios, as the twin's figure does. Three kinds of evidence are kept apart: the first round, specified before its runs;
the later rounds, designed after the first round's scores were known; and the weeks after the freeze. Rows come from the committed reports of rounds 1 and 2 and
from the saved tables of the final round. Nothing is computed again.

    PYTHONIOENCODING=utf-8 .venv/bin/python paper/tools/fig_contrasts.py [--out DIR] [--tables-out DIR]
"""
import argparse
from math import exp
from pathlib import Path
import re
import sys

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config import ROOT

OUT, TABLES_OUT = ROOT / "paper" / "figures", ROOT / "paper" / "tables"
COMMAND = "PYTHONIOENCODING=utf-8 .venv/bin/python paper/tools/fig_contrasts.py"
REPORTS = {"first": ROOT / "docs/results_arms_v4.md", "second": ROOT / "docs/results_arms_v5.md"}
FINAL = ROOT / "results/v5c/_diag/final_arms/contrasts.csv"
UNSEEN = ROOT / "results/v5c/post_freeze_2026-12-27/comparisons.csv"
# where the row comes from, contrast, regime, words on the figure, name in the commands
GROUPS = (
    ("Links from the knowledge graph instead of links by distance", (
        ("first", "D vs C", "R1", "First round, known wells", "LinksFirst"),
        ("final", "D vs C", "R1", "Final model, known wells", "LinksFinal"),
        ("final", "D vs C", "R2", "Final model, left-out wells", "LinksLeftOut"),
        ("unseen", "final D vs final C", "", "Final model, 4 unseen weeks", "LinksUnseen"),
        ("second", "Black box: knowledge-graph edges vs distance graph", "R1", "Black box, known wells", "LinksBlackBox"))),
    ("Facts from the knowledge graph as inputs, against none", (
        ("first", "B vs A", "R1", "First round, known wells", "FactsFirst"),
        ("corrected", "B vs A", "R1", "Corrected data, known wells", "FactsCorrected"))),
    ("Rules on the direction of effects, against none", (
        ("first", "hard vs none", "R1", "First round, known wells", "SignsFirst"),
        ("final", "hard vs none", "R1", "Final model, known wells", "SignsFinal"))),
)
KINDS = {"first": ("o", "#0072b2", "#0072b2", "Specified before the runs"), "later": ("o", "white", "#0072b2", "Designed after the first round's scores (exploratory)"),
         "unseen": ("D", "#ba4d0c", "#ba4d0c", "Weeks after the freeze")}
INK, SOFT = "#263444", "#4c5a66"


def report_row(path, contrast, regime):
    """The one row of a committed report for this contrast, regime and pumping reconstruction 1."""
    found = []
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if len(cells) > 8 and cells[0].startswith(contrast) and cells[1:3] == [regime, "1"]:
            low, high = map(float, re.fullmatch(r"\[(\S+), (\S+)\]", cells[6]).groups())
            found.append((float(cells[5]), low, high, float(cells[7]), cells[3]))
    if len(found) != 1:
        raise ValueError(f"{path.name}: {len(found)} rows for {contrast} {regime}")
    return found[0]


def read():
    final, unseen = pd.read_csv(FINAL), pd.read_csv(UNSEEN)
    rows = []
    for g, (_, entries) in enumerate(GROUPS):
        for source, contrast, regime, words, key in entries:
            if source in REPORTS:
                effect, low, high, share, status = report_row(REPORTS[source], contrast, regime)
                if (status == "confirmatory") != (source == "first"):
                    raise ValueError(f"{contrast}: the report calls it {status}")
                where = f"{REPORTS[source].relative_to(ROOT).as_posix()}: {contrast}, {regime}, reconstruction 1"
            elif source == "unseen":
                r = unseen[unseen["contrast"] == contrast].iloc[0]
                effect, low, high, share = r["median_log_rmse_ratio"], r["ci_lo"], r["ci_hi"], r["share_a_better"]
                where = f"{UNSEEN.relative_to(ROOT).as_posix()}: {contrast}"
            else:
                runs = {"final": "v5c with land cover", "corrected": "v5c"}[source]
                r = final[(final["contrast"] == contrast) & (final["regime"] == regime) & (final["runs"] == runs)]
                if len(r) != 1:
                    raise ValueError(f"{contrast} {regime} {runs}: {len(r)} rows")
                effect, low, high, share = r.iloc[0][["effect", "lo", "hi", "share_a_better"]]
                where = f"{FINAL.relative_to(ROOT).as_posix()}: {contrast}, {regime}, {runs}"
            rows.append({"group": g, "key": key, "words": words, "kind": source if source in ("first", "unseen") else "later", "effect": float(effect), "low": float(low),
                         "high": float(high), "share": float(share), "where": where})
    return pd.DataFrame(rows)


def percent(x):
    v = 100 * (exp(x) - 1)
    return f"{v:+.0f}".replace("-", "\u2212").replace("+0", "0").replace("\u22120", "0")


def draw(rows, out):
    n = len(rows) + len(GROUPS)
    fig, ax = plt.subplots(figsize=(190 / 25.4, 96 / 25.4), facecolor="white")
    fig.subplots_adjust(left=0.25, right=0.735, bottom=0.135, top=0.885)
    ax.axvline(1, color="#58636c", linewidth=0.8, zorder=1)
    y, ticks = 0, []
    for g, (title, _) in enumerate(GROUPS):
        ax.text(-0.485, y, title, transform=ax.get_yaxis_transform(), fontsize=8, fontweight="bold", color=INK, va="center", zorder=5,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5})
        if g:
            ax.axhline(y - 0.62, color="#9aa5ae", linewidth=0.5, xmin=-0.49, xmax=1.51, clip_on=False)
        y += 1
        for r in rows[rows["group"] == g].itertuples():
            marker, face, edge, _ = KINDS[r.kind]
            ax.plot([exp(r.low), exp(r.high)], [y, y], color=edge, linewidth=1.5, zorder=2, solid_capstyle="round")
            ax.plot(exp(r.effect), y, marker, markersize=6 if marker == "o" else 5.2, markerfacecolor=face, markeredgecolor=edge, markeredgewidth=1.3, zorder=3)
            ax.text(1.035, y, f"{percent(r.effect)} %  [{percent(r.low)}, {percent(r.high)}]", transform=ax.get_yaxis_transform(), fontsize=7.6, color=INK, va="center")
            ax.text(1.51, y, f"{100 * r.share:.0f} % of wells", transform=ax.get_yaxis_transform(), fontsize=7.6, color=INK, va="center", ha="right")
            ticks.append((y, r.words))
            y += 1
    ax.text(1.035, -1.0, "Change in error [95 %]", transform=ax.get_yaxis_transform(), fontsize=7.2, color=SOFT, va="center")
    ax.text(1.51, -1.0, "Better at", transform=ax.get_yaxis_transform(), fontsize=7.2, color=SOFT, va="center", ha="right")
    ax.set(ylim=(n - 0.4, -0.6), xlim=(0.80, 1.65), xticks=[0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6])
    ax.set_yticks([t for t, _ in ticks], [w for _, w in ticks])
    ax.tick_params(length=2.5, width=0.6, labelsize=7.6, colors=INK, pad=3)
    ax.tick_params(axis="y", length=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set(color="#596777", linewidth=0.65)
    ax.grid(axis="x", color="#e3e8ec", linewidth=0.5)
    ax.set_axisbelow(True)
    ax.set_xlabel("Error divided by the error of the model it is compared with (below 1: better)", fontsize=7.8, color=INK, labelpad=5)
    if not (rows["low"].map(exp) >= 0.8).all() or not (rows["high"].map(exp) <= 1.65).all():
        raise ValueError("an interval falls outside the axis")
    for i, (marker, face, edge, words) in enumerate(KINDS.values()):
        ax.plot([], [], marker, markersize=6 if marker == "o" else 5.2, markerfacecolor=face, markeredgecolor=edge, markeredgewidth=1.3, label=words)
    fig.legend(loc="upper left", bbox_to_anchor=(0.0, 1.005), ncol=3, frameon=False, fontsize=7.4, labelcolor=INK, handletextpad=0.2, columnspacing=1.4)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"pdf.fonttype": 42}):
        fig.savefig(out / "contrasts.pdf", metadata={"Title": "Does knowledge make the simulation more accurate?", "CreationDate": None})
        fig.savefig(out / "contrasts.png", dpi=200)
    plt.close(fig)


def numbers(rows):
    lines = [f"% Generated by {COMMAND}; log(RMSE with / RMSE without), median over the wells, cluster-bootstrap interval"]
    for r in rows.itertuples():
        for name, value in (("Effect", f"{r.effect:+.3f}"), ("Low", f"{r.low:+.3f}"), ("High", f"{r.high:+.3f}"), ("WellsPercent", f"{100 * r.share:.0f}")):
            lines.append(rf"\newcommand{{\contrast{r.key}{name}}}{{\num{{{value}}}}} % {r.where}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT, help="directory for the PDF and PNG")
    parser.add_argument("--tables-out", type=Path, default=TABLES_OUT, help="directory for contrasts_numbers.tex")
    args = parser.parse_args(argv)
    rows = read()
    draw(rows, args.out)
    args.tables_out.mkdir(parents=True, exist_ok=True)
    (args.tables_out / "contrasts_numbers.tex").write_text(numbers(rows), encoding="utf-8", newline="\n")
    print(f"{len(rows)} contrasts; wrote contrasts.pdf, contrasts.png and contrasts_numbers.tex")


if __name__ == "__main__":
    main()
