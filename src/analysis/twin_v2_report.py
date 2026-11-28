"""Report of the semi-synthetic twin v2 (src/models/twin_v2.py) -> docs/results_twin_<dataset>.md.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.analysis.twin_v2_report
    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.analysis.twin_v2_report twin_v2 twin_v2_slices

Implements the reporting contract of ``docs/analysis_plan_v3.md`` §7 and §7.1:
- Base cell (ε 0.1, u 0.3, π 0.3, ν 0.25, reconstructed timing; 30 worlds): counts of worlds
  where arm D's pumping-contribution error is below arm C's, exact one-sided sign test at 5 %
  (at least 20 of 30 when no ties), seed spread beside it, oracle arm T's error, drought log
  RMSE ratios D/C and T/C, sign-violation rate (0 by construction), and the −20 % drought
  intervention score for C and D.
- Descriptive slices (π 0.1, π 0.5, independent timing, G; 10 worlds each): reported separately
  as descriptive evidence (never part of the Gate R3 test).
- Pilot label: any run produced without tuned arm settings (``--settings`` omitted; using
  ``hybrid_gnn.build_parser`` defaults) is explicitly labelled **pilot** and never used for the
  Gate R3 criterion.

Synthetic heads only: these numbers describe Hybrid-GNN v2's behaviour under the twin's
generators, not what is true in the Roussillon aquifer.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from src.config import DATASET, ROOT
from src.models import twin as TWIN
from src.models import twin_v2 as TV2
from src.models.evaluate import RESULTS

OUT = ROOT / "docs" / f"results_twin_{DATASET}.md"
ARMS = TV2.ARMS
BASE_CELL = TWIN.cell_tag(TV2.BASE)
BASE_WORLDS = TV2.BASE_WORLDS
ALPHA = 0.05


def sign_test_one_sided(k, n):
    """Exact one-sided sign-test p-value: P(X >= k) for X ~ Binomial(n, 0.5).

    For the Gate R3 base cell (n = 30, no ties): k = 20 gives p = 0.0494 (< 0.05),
    k = 19 gives p = 0.1002 (>= 0.05). Returns NaN when n == 0.
    """
    k, n = int(k), int(n)
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"sign_test_one_sided requires 0 <= k <= n, got k={k}, n={n}")
    if n == 0:
        return float("nan")
    return math.fsum(math.comb(n, j) for j in range(k, n + 1)) / (2 ** n)


def load(runs=None, results_dir=None):
    """Load all twin v2 world JSON files under ``results_dir``, checking cell identity."""
    root = RESULTS if results_dir is None else Path(results_dir)
    rows, seen = [], {}
    for f in sorted(root.glob("*/*/world_*.json")):
        run = f.parent.parent.name
        if (run not in runs) if runs else run.startswith("_"):
            continue
        rec = json.loads(f.read_text(encoding="utf-8"))
        if rec.get("twin_version") != TV2.TWIN_VERSION:
            continue
        config = rec.get("config", {})
        key = (run, f.parent.name)
        for other in seen.setdefault(key, []):
            diff = TV2.identity_diff(other, config)
            if diff:
                raise SystemExit(
                    f"{f}: its settings differ from the other worlds of {run}/{f.parent.name} "
                    f"({', '.join(diff)}; src.models.twin_v2.identity); a cell must not mix experiments"
                )
        if not any(c == config for c in seen[key]):
            seen[key].append(config)

        pilot = bool(rec.get("pilot", config.get("pilot", True)))
        row = {
            "run": run,
            "cell": f.parent.name,
            "world": int(rec["world"]),
            "pilot": pilot,
            "scores_version": int(rec.get("scores_version", 1)),
            **{f"dial_{k}": v for k, v in rec["dials"].items()},
            **{f"real_{k}": v for k, v in rec.get("realised", {}).items()},
        }
        for k, v in rec.get("scores", {}).items():
            if isinstance(v, list):
                row[k] = float(np.median(v)) if len(v) else np.nan
            else:
                row[k] = np.nan if v is None else v
        rows.append(row)
    return pd.DataFrame(rows)


def summary(x, *, fmt=".3f"):
    """Median [range] over worlds (min–max under 10 worlds, else 2.5–97.5 %)."""
    s = pd.to_numeric(x, errors="coerce").dropna()
    if not len(s):
        return "—"
    lo, hi = (s.quantile(0.025), s.quantile(0.975)) if len(s) >= 10 else (s.min(), s.max())
    return f"{format(float(s.median()), fmt)} [{format(float(lo), fmt)}, {format(float(hi), fmt)}]"


def base_cell_verdict(g):
    """Evaluate the Gate R3 primary criterion on a base-cell DataFrame."""
    pair = g[["pumping_error_D", "pumping_error_C"]].apply(pd.to_numeric, errors="coerce").dropna()
    n_worlds = int(g["world"].nunique())
    n_scored = int(len(pair))
    wins_d = int((pair["pumping_error_D"] < pair["pumping_error_C"]).sum())
    wins_c = int((pair["pumping_error_D"] > pair["pumping_error_C"]).sum())
    ties = int((pair["pumping_error_D"] == pair["pumping_error_C"]).sum())
    n_eff = wins_d + wins_c
    p_val = sign_test_one_sided(wins_d, n_eff)
    is_pilot = bool(g["pilot"].astype(bool).any())
    if is_pilot:
        verdict = "PILOT (code defaults; not used for Gate R3)"
    elif n_scored < BASE_WORLDS:
        verdict = f"PENDING ({n_scored} of {BASE_WORLDS} base worlds)"
    elif np.isfinite(p_val) and p_val < ALPHA and wins_d > wins_c:
        verdict = "PASS"
    else:
        verdict = "FAIL"
    return {
        "n_worlds": n_worlds,
        "n_scored": n_scored,
        "wins_d": wins_d,
        "wins_c": wins_c,
        "ties": ties,
        "n_eff": n_eff,
        "p_value": p_val,
        "pilot": is_pilot,
        "verdict": verdict,
    }


def _mode_label(g):
    return "**pilot**" if bool(g["pilot"].astype(bool).any()) else "tuned"


def _table(df, cols, names, *, fmt=".3f"):
    out = [
        "| run | cell | mode | worlds | " + " | ".join(names) + " |",
        "|---|---|---|---:|" + "---:|" * len(names),
    ]
    for (run, cell), g in df.groupby(["run", "cell"], sort=True):
        vals = [summary(g[c], fmt=fmt) if c in g else "—" for c in cols]
        out.append(f"| {run} | {cell} | {_mode_label(g)} | {g['world'].nunique()} | " + " | ".join(vals) + " |")
    return "\n".join(out)


def _d_lt_c_counts(g):
    pair = g[["pumping_error_D", "pumping_error_C"]].apply(pd.to_numeric, errors="coerce").dropna()
    if not len(pair):
        return "—"
    w_d = int((pair["pumping_error_D"] < pair["pumping_error_C"]).sum())
    ties = int((pair["pumping_error_D"] == pair["pumping_error_C"]).sum())
    n = len(pair)
    tie_note = f" ({ties} ties)" if ties else ""
    return f"{w_d} of {n} ({w_d / n:.0%}){tie_note}"


def render(df):
    """Render the full twin v2 Markdown report from a loaded DataFrame."""
    any_pilot = bool(df["pilot"].astype(bool).any())
    pilot_banner = (
        "\n\n> **PILOT OUTPUT:** at least one run below used the code defaults of "
        "`hybrid_gnn.build_parser` (`--settings` omitted). By `docs/analysis_plan_v3.md` §7.1 "
        "point 4, pilot outputs are diagnostic only and are **never** used for the Gate R3 criterion."
        if any_pilot
        else ""
    )

    parts = [
        f"# Semi-synthetic twin v2: scores (generated)\n\n"
        f"Generated by `python -m src.analysis.twin_v2_report` (dataset **{DATASET}**); do not edit "
        f"by hand. Design: `docs/analysis_plan_v3.md` §7 and §7.1 (Hybrid-GNN v2, regime R1, stage B, "
        f"main signs, seeds 0–2). **Synthetic heads only**: these numbers describe how Hybrid-GNN v2 "
        f"behaves under the twin's generators, not what is true in the aquifer. Cell values show the "
        f"median over worlds [min–max under 10 worlds, else 2.5–97.5 %].{pilot_banner}"
    ]

    # 1. Gate R3 primary criterion on the base cell.
    base_df = df[df["cell"] == BASE_CELL]
    gate_lines = [
        "## Gate R3 criterion: base cell (pumping-contribution error, D vs C)\n",
        "Primary score (§7.1 point 5): per world and arm, the RMSE over drought weeks between the "
        "3-seed mean fitted pumping contribution (centred on training weeks) and the true one, "
        "divided by the sd of the well's clean training head, median over core wells with true pumping. "
        f"Criterion: D's error < C's in a majority of the {BASE_WORLDS} base worlds, one-sided sign "
        "test at 5 % (at least 20 of 30 when there are no ties).",
    ]
    if base_df.empty:
        gate_lines.append(f"\nNo base-cell worlds (`{BASE_CELL}`) found in the selected runs.")
    else:
        rows = [
            "| run | mode | worlds | D < C | C < D | ties | one-sided sign test p | "
            "pumping err C | pumping err D | pumping err T | seed spread C | seed spread D | seed spread T | verdict |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
        for run, g in base_df.groupby("run", sort=True):
            v = base_cell_verdict(g)
            p_str = f"{v['p_value']:.4f}" if np.isfinite(v["p_value"]) else "—"
            rows.append(
                f"| {run} | {_mode_label(g)} | {v['n_worlds']} | {v['wins_d']} | {v['wins_c']} | "
                f"{v['ties']} | {p_str} | "
                f"{summary(g['pumping_error_C'])} | {summary(g['pumping_error_D'])} | "
                f"{summary(g['pumping_error_T'])} | "
                f"{summary(g['seed_spread_C'])} | {summary(g['seed_spread_D'])} | "
                f"{summary(g['seed_spread_T'])} | {v['verdict']} |"
            )
        gate_lines.append("\n" + "\n".join(rows))
    parts.append("\n".join(gate_lines))

    # 2. Realised dials.
    parts.append(
        "## Realised dials\n\n"
        + _table(
            df,
            [
                "real_u_median_core",
                "real_eps",
                "real_pi_explained_median_core",
                "real_core_with_true_pumping",
                "real_core_with_recharge",
            ],
            ["u (core)", "ε", "π explained", "core w/ true pumping", "core w/ recharge"],
        )
    )

    # 3. Accuracy (drought log RMSE ratios, drought NSE) & sign violations.
    any_viol = any(
        (pd.to_numeric(df[c], errors="coerce").dropna() > 0).any()
        for c in (f"violation_rate_{a}" for a in ARMS)
        if c in df
    )
    viol_note = (
        "\n\n> **BUG ALERT:** a non-zero sign-violation rate was recorded under hard signs."
        if any_viol
        else ""
    )
    parts.append(
        "## Drought accuracy and sign violations\n\n"
        "Log RMSE ratios against arm C (negative = lower drought RMSE than C). "
        f"Sign-violation rate is 0 by construction under hard signs (a non-zero value is a bug).{viol_note}\n\n"
        + _table(
            df,
            [
                "log_rmse_D_over_C",
                "log_rmse_T_over_C",
                "log_rmse_D_over_T",
                "nse_drought_C",
                "nse_drought_D",
                "nse_drought_T",
                "violation_rate_C",
                "violation_rate_D",
                "violation_rate_T",
            ],
            [
                "log RMSE D/C",
                "log RMSE T/C",
                "log RMSE D/T",
                "NSE C",
                "NSE D",
                "NSE T",
                "viol. C",
                "viol. D",
                "viol. T",
            ],
        )
    )

    # 4. Intervention score (−20 % pumping on each well's true facilities in the drought).
    parts.append(
        "## Intervention score (−20 % on true pumping facilities in the drought, per-well cut)\n\n"
        "Relative error of the fitted drought head change against the true head change, and share "
        "of core wells with the right response sign (for C and D, plus oracle T for reference).\n\n"
        + _table(
            df,
            [
                "intervention_well_rel_error_C",
                "intervention_well_rel_error_D",
                "intervention_well_rel_error_T",
                "intervention_well_sign_C",
                "intervention_well_sign_D",
                "intervention_well_sign_T",
            ],
            ["rel. err C", "rel. err D", "rel. err T", "right sign C", "right sign D", "right sign T"],
        )
    )

    # 5. Descriptive slices (every cell other than the base cell).
    slices_df = df[df["cell"] != BASE_CELL]
    if not slices_df.empty:
        sl_rows = [
            "| run | cell | mode | worlds | D < C (descriptive) | pumping err C | pumping err D | "
            "pumping err T | seed spread D | log RMSE D/C | log RMSE T/C | int. err D |",
            "|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for (run, cell), g in slices_df.groupby(["run", "cell"], sort=True):
            sl_rows.append(
                f"| {run} | {cell} | {_mode_label(g)} | {g['world'].nunique()} | {_d_lt_c_counts(g)} | "
                f"{summary(g['pumping_error_C'])} | {summary(g['pumping_error_D'])} | "
                f"{summary(g['pumping_error_T'])} | {summary(g['seed_spread_D'])} | "
                f"{summary(g['log_rmse_D_over_C'])} | {summary(g['log_rmse_T_over_C'])} | "
                f"{summary(g['intervention_well_rel_error_D'])} |"
            )
        parts.append(
            "## Descriptive slices (π 0.1, π 0.5, independent timing, G)\n\n"
            "Descriptive only (10 worlds each; not part of the Gate R3 sign test).\n\n"
            + "\n".join(sl_rows)
        )

    # 6. Run time.
    parts.append(
        "## Run time (seconds per arm, 3 seeds)\n\n"
        + _table(df, [f"seconds_{a}" for a in ARMS], [f"s {a}" for a in ARMS], fmt=".1f")
    )

    return "\n\n".join(parts) + "\n"


def main(argv=None):
    runs = (sys.argv[1:] if argv is None else list(argv)) or None
    df = load(runs)
    if df.empty:
        sys.exit("no twin v2 world found")
    text = render(df)
    OUT.write_text(text, encoding="utf-8")
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
