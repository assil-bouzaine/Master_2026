"""The river shortcut found in R5's reading, as reproducible tables (step 16 note, 2026-12-17; plan v3 §9 item 12).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.analysis.r5_river_shortcut --allow-test-period \\
        [--runs p5_M2_D_r1 p5_S1_D_structure_r1]

Why this module exists
----------------------
Reading the pre-registered case studies (plan v3 §9 item 7) showed that the main model reproduces the 2023 local rises of
the deep Pliocene (several wells rose in the drought's worst summer, which the BRGM puts down to reduced abstraction) but
credits them mainly to the river channel, through river responses that are negative (less discharge, higher head) on links
whose sign the ontology leaves open. No hydraulic path allows that direction, so it is a likely shortcut. The post-hoc
sensitivity ``p5_S1_D_structure_r1`` (plan v3 §9 item 12) refits the main model with every river and canal response
non-decreasing. This module computes, for each run named, the numbers behind that reading, so they rest on a script and
not on commands typed in a session:

1. observed and simulated summer (June–September) changes of the Pliocene core wells, 2023 against 2022 and 2024 against
   2023, over the weeks observed in both (suspect placeholder weeks masked): their correlation and the rises above 0.1 m;
2. the same changes decomposed by report group (``src.explain.contributions.decompose`` with the earlier summer as the
   reference window);
3. the learned river gains of every well with a river edge in arm D's export: median, smallest and largest over the seeds,
   the link's association types and whether the export constrains its sign; negative in every seed, positive in every
   seed, or mixed;
4. the summer and annual discharge of the gauges on those links.

Exploratory: test-period windows, and v5 was designed after seeing v4's test scores (plan v3 §0 point 2). The test windows
open only with ``--allow-test-period`` (Gate R4 passed on 2026-12-14).
Outputs: ``docs/r5_river_shortcut_v5.md`` and ``results/v5/_diag/r5_river_shortcut/*.csv``.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src import config
from src.config import PROCESSED, ROOT
from src.explain import contributions as C

DATASET = "v5"
RUNS = ("p5_M2_D_r1", "p5_S1_D_structure_r1")
GROUP = "Pliocene multilayer"
CASES = {"2023_vs_2022": ((2023, "2023-06-01", "2023-09-30"), (2022, "2022-06-01", "2022-09-30")),
         "2024_vs_2023": ((2024, "2024-06-01", "2024-09-30"), (2023, "2023-06-01", "2023-09-30"))}
RISE_M = 0.1
GROUPS = ("recharge", "pumping_attributed", "pumping_unattributed", "river", "canal")
# PFE_DATASET_DIR and PFE_RESULTS select a corrected copy of v5 (dataset v5c); its outputs get their own names.
DS = config.DATASET_DIR if config.DATASET == DATASET else PROCESSED / f"dataset_{DATASET}"
RESULTS = config.RESULTS_DIR if config.DATASET == DATASET else ROOT / "results" / DATASET
EDGES_D = PROCESSED / "kg" / f"export_{DATASET}_main" / "edges_D.parquet"
OUT_DIR = RESULTS / "_diag" / "r5_river_shortcut"
OUT_MD = ROOT / "docs" / f"r5_river_shortcut_{DS.name.removeprefix('dataset_')}.md"


def run_dir(run: str) -> Path:
    return RESULTS / run


def run_exists(run: str) -> bool:
    return (run_dir(run) / "predictions.parquet").is_file() and any(run_dir(run).glob("params_seed_*.csv"))


def pliocene_core_wells() -> list[str]:
    wells = pd.read_parquet(DS / "wells.parquet")
    core = wells["core"].astype(str).str.lower().isin(("true", "1"))
    return sorted(wells.loc[core & (wells["group"] == GROUP), "code_bss"].astype(str))


def observed_heads() -> pd.DataFrame:
    """Weekly observed heads with the suspect placeholder weeks masked (the v4/v5 scoring rule)."""
    heads = pd.read_parquet(DS / "heads_weekly.parquet", columns=["code_bss", "week", "head"])
    heads["week"] = pd.to_datetime(heads["week"])
    ph = pd.read_parquet(DS / "placeholder_weeks.parquet")
    ph["week"] = pd.to_datetime(ph["week"])
    heads = heads.merge(ph.assign(_ph=True), on=["code_bss", "week"], how="left")
    return heads[heads["_ph"].isna()].drop(columns="_ph").dropna(subset=["head"])


def summer_changes(run: str, wells: list[str], heads: pd.DataFrame) -> pd.DataFrame:
    """Observed and simulated summer-mean changes per well, on the weeks observed in each summer."""
    pred = pd.read_parquet(run_dir(run) / "predictions.parquet", columns=["code_bss", "week", "pred", "task"])
    pred = pred[pred["task"] == "simulation"].drop(columns="task")
    pred["week"] = pd.to_datetime(pred["week"])
    both = heads[heads["code_bss"].isin(wells)].merge(pred, on=["code_bss", "week"], how="inner")
    rows = []
    for code, g in both.groupby("code_bss"):
        row = {"code_bss": code}
        for case, ((y1, a1, b1), (y0, a0, b0)) in CASES.items():
            s1 = g[(g["week"] >= a1) & (g["week"] <= b1)]
            s0 = g[(g["week"] >= a0) & (g["week"] <= b0)]
            ok = len(s1) > 0 and len(s0) > 0
            row[f"obs_{case}"] = s1["head"].mean() - s0["head"].mean() if ok else np.nan
            row[f"sim_{case}"] = s1["pred"].mean() - s0["pred"].mean() if ok else np.nan
        rows.append(row)
    return pd.DataFrame(rows).set_index("code_bss").reindex(wells)


def decomposition(run: str, wells: list[str]) -> pd.DataFrame:
    """Report-group contributions of each case's change (seed means), one row per (case, well)."""
    parts = []
    for case, ((_, a1, b1), (_, a0, b0)) in CASES.items():
        res = C.decompose(run_dir(run), target=f"{a1}:{b1}", reference=f"{a0}:{b0}", wells=wells, dataset=DATASET)
        t = res["by_report_group"].pivot(index="code_bss", columns="report_group", values="mean_m")
        t = t.reindex(columns=[g for g in GROUPS if g in t.columns]).fillna(0.0)
        t["total"] = t.sum(axis=1)
        parts.append(t.assign(case=case).reset_index())
    return pd.concat(parts, ignore_index=True)


def river_gains(run: str) -> pd.DataFrame:
    """Learned river gains of every well with a river edge in arm D's export, with the link's attributes."""
    params = pd.concat([pd.read_csv(f, usecols=["code_bss", "gain_river"]) for f in sorted(run_dir(run).glob("params_seed_*.csv"))])
    g = params.groupby("code_bss")["gain_river"].agg(median="median", smallest="min", largest="max", n_seeds="count")
    edges = pd.read_parquet(EDGES_D)
    rv = edges[edges["relation"] == "river"].copy()
    rv["association"] = rv["association_types"].map(
        lambda a: ",".join(sorted(map(str, a))) if isinstance(a, (list, tuple, np.ndarray)) else str(a))
    links = rv.groupby("dst").agg(gauges=("src", lambda s: ",".join(sorted(set(s)))),
                                  association=("association", lambda s: ",".join(sorted(set(s)))),
                                  constrained=("constrained", "any"))
    wells = pd.read_parquet(DS / "wells.parquet", columns=["code_bss", "group", "core"]).set_index("code_bss")
    t = links.join(g, how="left").join(wells, how="left")
    t["direction"] = np.select([t["median"].isna(), t["largest"] < 0, t["smallest"] > 0],
                               ["not a well of the run", "negative in every seed", "positive in every seed"], "mixed")
    return t.rename_axis("code_bss").reset_index()


def gauge_summers(gauges: list[str]) -> pd.DataFrame:
    """Mean discharge per gauge: June–September of 2017–2025, the 2005–2019 summer mean, and annual 2021–2024."""
    r = pd.read_parquet(DS / "rivers_weekly.parquet", columns=["code_station", "week", "q_m3s"])
    r["week"] = pd.to_datetime(r["week"])
    rows = []
    for st in gauges:
        s = r[r["code_station"] == st].set_index("week")["q_m3s"]
        summer = s[s.index.month.isin([6, 7, 8, 9])]
        row = {"gauge": st, "summer_2005_2019": summer["2005":"2019"].mean()}
        for y in range(2017, 2026):
            row[f"summer_{y}"] = summer[str(y)].mean() if len(summer[str(y)]) else np.nan
        for y in range(2021, 2025):
            row[f"annual_{y}"] = s[str(y)].mean() if len(s[str(y)]) else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def fmt(x, digits=2) -> str:
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{digits}f}"


def run_tables(run: str, wells: list[str], heads: pd.DataFrame) -> dict:
    ch = summer_changes(run, wells, heads)
    dec = decomposition(run, wells)
    gains = river_gains(run)
    stats = {}
    for case in CASES:
        o, s = ch[f"obs_{case}"], ch[f"sim_{case}"]
        ok = o.notna() & s.notna()
        stats[case] = {"n": int(ok.sum()), "r": float(np.corrcoef(o[ok], s[ok])[0, 1]) if ok.sum() > 2 else np.nan,
                       "obs_rises": sorted(ch.index[ok & (o > RISE_M)]),
                       "sim_rises": sorted(ch.index[ok & (s > RISE_M)]),
                       "median_obs": float(o[ok].median()), "median_sim": float(s[ok].median())}
    return {"changes": ch, "decomposition": dec, "gains": gains, "stats": stats}


def markdown(results: dict, wells: list[str], gauges: pd.DataFrame, missing: list[str]) -> str:
    lines = ["# The river shortcut of R5's reading (`v5`)", "",
             "> **Exploratory:** test-period windows; v5 was designed after seeing v4's test scores (plan v3 §0 point 2).",
             "", "Generated by `PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.analysis.r5_river_shortcut "
             "--allow-test-period` (module docstring: why). Reading: `docs/notes/step16_v5.md` (2026-12-17). Changes are "
             "June–September means over the weeks observed in both summers (suspect placeholder weeks masked); "
             f"contributions are seed means in metres; a rise is a change above {RISE_M} m.", "",
             f"Wells: the {len(wells)} core wells of the Pliocene multilayer.", ""]
    if missing:
        lines += [f"Not computed (no finished run): {', '.join(f'`{m}`' for m in missing)}.", ""]
    lines += ["## 1. Observed and simulated changes", "",
              "| Run | Case | Wells | Correlation obs/sim | Median observed (m) | Median simulated (m) | Observed rises | Simulated rises |",
              "|---|---|---:|---:|---:|---:|---|---|"]
    for run, res in results.items():
        for case, st in res["stats"].items():
            short = lambda xs: ", ".join(x.split("/")[1] for x in xs) or "none"  # noqa: E731
            lines.append(f"| `{run}` | {case.replace('_', ' ')} | {st['n']} | {st['r']:.2f} | {fmt(st['median_obs'])} | "
                         f"{fmt(st['median_sim'])} | {short(st['obs_rises'])} | {short(st['sim_rises'])} |")
    for run, res in results.items():
        for case in CASES:
            d = res["decomposition"]
            d = d[d["case"] == case].set_index("code_bss")
            ch = res["changes"]
            lines += ["", f"## 2. `{run}`: {case.replace('_', ' ')} by report group (m)", "",
                      "| Well | Observed | Simulated | " + " | ".join(g for g in GROUPS if g in d.columns) + " | Total |",
                      "|---|---:|---:|" + "---:|" * (sum(g in d.columns for g in GROUPS) + 1)]
            for code in d.sort_values("total").index:
                vals = " | ".join(fmt(d.at[code, g]) for g in GROUPS if g in d.columns)
                lines.append(f"| `{code}` | {fmt(ch.at[code, f'obs_{case}'])} | {fmt(ch.at[code, f'sim_{case}'])} | "
                             f"{vals} | {fmt(d.at[code, 'total'])} |")
    for run, res in results.items():
        g = res["gains"]
        counts = g["direction"].value_counts()
        lines += ["", f"## 3. `{run}`: learned river gains (wells with a river edge in arm D's export)", "",
                  f"{len(g)} wells; " + "; ".join(f"{k}: {v}" for k, v in counts.items())
                  + f"; the export constrains the sign at {int(g['constrained'].sum())} wells.", "",
                  "| Well | Group | Gauges | Association | Constrained | Median gain | Smallest | Largest | Direction |",
                  "|---|---|---|---|---|---:|---:|---:|---|"]
        for _, r in g.sort_values(["direction", "median"]).iterrows():
            lines.append(f"| `{r['code_bss']}` | {r['group']} | {r['gauges']} | {r['association']} | "
                         f"{'yes' if r['constrained'] else 'no'} | {r['median']:.3f} | {r['smallest']:.3f} | "
                         f"{r['largest']:.3f} | {r['direction']} |")
    lines += ["", "## 4. The gauges' discharge (m³/s)", "",
              "| Gauge | 2005–2019 summer | " + " | ".join(f"summer {y}" for y in range(2017, 2026))
              + " | " + " | ".join(f"year {y}" for y in range(2021, 2025)) + " |",
              "|---|---:|" + "---:|" * 13]
    for _, r in gauges.iterrows():
        cells = [r["summer_2005_2019"], *[r[f"summer_{y}"] for y in range(2017, 2026)],
                 *[r[f"annual_{y}"] for y in range(2021, 2025)]]
        lines.append(f"| `{r['gauge']}` | " + " | ".join("—" if np.isnan(c) else f"{c:.2f}" for c in cells) + " |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", nargs="+", default=list(RUNS))
    ap.add_argument("--allow-test-period", action="store_true",
                    help="open the 2022-2024 summers (test period); allowed after Gate R4")
    args = ap.parse_args(argv)
    if not args.allow_test_period:
        print("Refusing: the summers read here are in the test period; pass --allow-test-period (after Gate R4).",
              file=sys.stderr)
        return 1
    wells, heads = pliocene_core_wells(), observed_heads()
    present = [r for r in args.runs if run_exists(r)]
    missing = [r for r in args.runs if r not in present]
    if not present:
        print(f"No finished run among {args.runs}", file=sys.stderr)
        return 1
    results = {run: run_tables(run, wells, heads) for run in present}
    gauges = sorted({s for res in results.values() for gs in res["gains"]["gauges"] for s in gs.split(",")})
    gq = gauge_summers(gauges)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for run, res in results.items():
        res["changes"].to_csv(OUT_DIR / f"{run}_changes.csv")
        res["decomposition"].to_csv(OUT_DIR / f"{run}_decomposition.csv", index=False)
        res["gains"].to_csv(OUT_DIR / f"{run}_river_gains.csv", index=False)
    gq.to_csv(OUT_DIR / "gauges.csv", index=False)
    OUT_MD.write_text(markdown(results, wells, gq, missing), encoding="utf-8")
    print(f"wrote {OUT_MD.relative_to(ROOT)} ({', '.join(present)}); tables in {OUT_DIR.relative_to(ROOT)}")
    for run, res in results.items():
        for case, st in res["stats"].items():
            print(f"  {run} {case}: r={st['r']:.2f}, observed rises {len(st['obs_rises'])}, simulated rises "
                  f"{len(st['sim_rises'])}")
        print(f"  {run} river gains: {res['gains']['direction'].value_counts().to_dict()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
