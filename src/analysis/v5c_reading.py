"""Read the refit on the corrected dataset v5c with the rules fixed before it (docs/data_audit_2026-12-22.md §4).

    PYTHONIOENCODING=utf-8 .venv/bin/python -m src.analysis.v5c_reading --allow-test-period

Block p5_G refitted arms A, B, C, D and D without sign rules on v5c with v5's settings (plan v3 §9 item 15).
The audit note fixed four questions before any fit; this module answers those and nothing else:

1. do the conclusions survive: D vs C (R1, left-out wells), B vs A and hard vs no signs, read as in
   docs/results_arms_v5.md. Holm keeps v5's families (two tests per cell); a test that was not refitted counts as p = 1;
2. did the pumping response grow at the six affected wells: arm D's pumping gain on v5c over its gain on v5, seed means,
   core wells with an exact-unit pumping link. The gain is in metres per 0.1 Mm3/week, a fixed unit in both datasets;
3. are there fewer wrong-signed pumping responses in the arm without sign rules;
4. does the credit for the 2023 rises of the deep Pliocene move from the rivers to the pumping (the wells, dates and
   functions of src.analysis.r5_river_shortcut).

v5's fits ran on Colab CPUs and v5c's on Kaggle's. `p5_K_D_r1` is v5's arm D on Kaggle: the second ratio of question 2
uses it, so that ratio holds the machine type fixed.

Each dataset needs its own environment (PFE_DATASET_DIR, PFE_RESULTS), so the command runs the
independent parts of both datasets as separate processes, three at a time, and writes the report from their saved tables. Nothing is fitted.
Outputs: <results>/_diag/v5c_reading/*.csv and docs/results_v5c.md.
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from src.config import RESULTS_DIR, ROOT

ENV = {"v5": {}, "v5c": {"PFE_DATASET_DIR": "data/processed/dataset_v5c", "PFE_RESULTS": "results/v5c"}}
RUNS = {"v5": {"A": "p5_M1_A_r1", "B": "p5_M1_B_r1", "C": "p5_M2_C_r1", "D": "p5_M2_D_r1", "none": "p5_M4_D_none_r1"},
        "v5c": {"A": "p5_G_A_r1", "B": "p5_G_B_r1", "C": "p5_G_C_r1", "D": "p5_G_D_r1", "none": "p5_G_D_none_r1"}}
KAGGLE_D = "p5_K_D_r1"
CONTRASTS = [("D vs C", "D", "C", ""), ("D vs C", "D", "C", "_lwo"), ("B vs A", "B", "A", ""),
             ("hard vs none", "D", "none", "")]
FAMILY_SIZE = 2
PARTS = ("contrasts", "signs", "rises")
WORKERS = 3      # the laptop has 4 threads
# Core wells whose knowledge-graph pumping carried a false cut in 2014 (audit note §1)
AFFECTED = ("10964X0119/NYLS-1", "10971X0155/PD5", "10971X0198/LAFAR", "10972X0098/FE1", "10972X0137/PONT",
            "10975X0032/SABIRO")
OUT_MD = ROOT / "docs" / "results_v5c.md"


def contrasts(variant):
    from src.analysis import arms_report as A
    from src.analysis import ladder_report as ladder
    from src.analysis import stats
    runs, names, rows = A.SavedRuns(), RUNS[variant], []
    for name, a, b, regime in CONTRASTS:
        missing = set()
        r = A._compare(runs, {"name": name}, names[a] + regime, names[b] + regime, regime, 1, missing, family="v5c")
        if missing:
            raise SystemExit(f"{variant}: missing runs {sorted(missing)}")
        p_holm = min(1.0, FAMILY_SIZE * r["p_cluster"])      # the other test of the family counts as p = 1
        rows.append({"contrast": name, "regime": A.REGIME_NAMES[regime], "effect": r[A.EFFECT], "lo": r["interval"][0],
                     "hi": r["interval"][1], "share_a_better": r["share of wells a better"], "p_cluster": r["p_cluster"],
                     "p_holm": p_holm, "union": r["union"], "mismatch": r["support mismatch"]})
    t = pd.DataFrame(rows)
    both = t.index[(t["regime"] == "R1") & t["contrast"].isin(["D vs C", "B vs A"])]   # RQ1's full family in R1
    t.loc[both, "p_holm"] = stats.holm(list(t.loc[both, "p_cluster"]))
    t["class"] = [A.classify(r.effect, (r.lo, r.hi), r.union, r.p_holm) for r in t.itertuples()]
    t["union"] = ["; ".join(f"[{lo:.3f}, {hi:.3f}]" for lo, hi in u) for u in t["union"]]
    scores = []
    for arm, run in names.items():
        for regime in ("", "_lwo") if arm in ("C", "D") else ("",):
            m = runs.metrics(run + regime, regime)
            row = {"arm": arm, "regime": A.REGIME_NAMES[regime]}
            for split in ("validation", "test_drought", "test_recovery"):
                for metric in ("NSE", "skill"):
                    row[f"{split} {metric}"] = ladder.per_well(m, split=split, metric=metric).median()
            scores.append(row)
    return t, pd.DataFrame(scores)


def gains(variant):
    """Arm D's pumping gain per core well with an exact-unit (eligible) pumping link, one row per run and well."""
    from src.analysis import r5_river_shortcut as R
    edges = pd.read_parquet(R.EDGES_D, columns=["relation", "dst", "eligible"])
    linked = set(edges.loc[edges["relation"].eq("pumping") & edges["eligible"].eq(True), "dst"])
    wells = pd.read_parquet(R.DS / "wells.parquet", columns=["code_bss", "core", "group"])
    wells = wells[wells["core"].eq(True) & wells["code_bss"].isin(linked)]
    parts = []
    for run in [RUNS[variant]["D"]] + ([KAGGLE_D] if variant == "v5" else []):
        files = sorted((R.RESULTS / run).glob("params_seed_*.csv"))
        p = pd.concat([pd.read_csv(f, usecols=["code_bss", "gain_pumping"]) for f in files])
        g = p.groupby("code_bss")["gain_pumping"].agg(gain="mean", smallest="min", largest="max", seeds="count")
        parts.append(wells.merge(g, left_on="code_bss", right_index=True, validate="1:1").assign(run=run))
    return pd.concat(parts, ignore_index=True)


def signs(variant):
    """Active core well x seed pairs of the arm without sign rules, pumping slots only."""
    from src.analysis import rq2_signs_v5 as S
    core, lwo = S.core_inputs(verbose=False)
    params, _, setting = S.load_run(S.RESULTS / RUNS[variant]["none"], core, lwo, verbose=False)
    if setting != "none":
        raise SystemExit(f"{variant}: expected a run without sign rules, found {setting}")
    t = params[params["slot"].isin(S.H.PUMPING_CHANNELS)].copy()
    t["wrong"] = t["gain"] * t["sign"] < 0
    return t


def tables(variant, part):
    from src.analysis import r5_river_shortcut as R
    expected = ROOT / "data" / "processed" / f"dataset_{variant}"
    if R.DS != expected or R.RESULTS != ROOT / "results" / variant:
        raise SystemExit(f"wrong environment for {variant}: {R.DS}, {R.RESULTS}")
    out = RESULTS_DIR / "_diag" / "v5c_reading"
    out.mkdir(parents=True, exist_ok=True)
    if part == "contrasts":
        c, s = contrasts(variant)
        c.to_csv(out / "contrasts.csv", index=False)
        s.to_csv(out / "scores.csv", index=False)
    elif part == "signs":
        gains(variant).to_csv(out / "gains.csv", index=False)
        signs(variant).to_csv(out / "signs.csv", index=False)
    else:
        rises = R.run_tables(RUNS[variant]["D"], R.pliocene_core_wells(), R.observed_heads())
        rises["changes"].to_csv(out / "changes.csv")
        rises["decomposition"].to_csv(out / "decomposition.csv", index=False)
        rises["gains"].to_csv(out / "river_gains.csv", index=False)
    print(f"{variant} {part}: tables in {out.relative_to(ROOT)}", flush=True)


def run_part(job):
    variant, part = job
    env = {k: v for k, v in os.environ.items() if k not in ("PFE_DATASET_DIR", "PFE_RESULTS")}
    env |= {"PFE_DATASET": "v5", "OMP_NUM_THREADS": "1"} | ENV[variant]
    return subprocess.run([sys.executable, "-m", "src.analysis.v5c_reading", "tables", "--variant", variant, "--part",
                           part, "--allow-test-period"], cwd=ROOT, env=env).returncode


def md(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    return lines + ["| " + " | ".join(map(str, r)) + " |" for r in rows]


def short(code):
    return code.split("/")[1]


def report():
    def read(name):
        return {v: pd.read_csv(ROOT / "results" / v / "_diag" / "v5c_reading" / f"{name}.csv") for v in ENV}

    lines = ["# The refit on the corrected dataset v5c", "",
             "> **Exploratory** (plan v3 §9 item 15): the audit was made after v5's test scores were known.", "",
             "Generated by `python -m src.analysis.v5c_reading --allow-test-period`. The four questions and their rules were "
             "fixed in `docs/data_audit_2026-12-22.md` §4 before the refit. Ten seeds per run, reconstruction 1.", "",
             "## 1. Do the conclusions survive?", "",
             "Median drought log(RMSE a / RMSE b) over the core wells; below 0 favours a. A conclusion survives if its class "
             "is the same on both datasets and the two intervals overlap. Holm keeps v5's families of two tests; a test "
             "that was not refitted counts as p = 1.", ""]
    c, rows, survive = read("contrasts"), [], []
    for old, new in zip(c["v5"].itertuples(), c["v5c"].itertuples()):
        assert (old.contrast, old.regime) == (new.contrast, new.regime)
        ok = (c["v5"].at[old.Index, "class"] == c["v5c"].at[new.Index, "class"]
              and max(old.lo, new.lo) <= min(old.hi, new.hi))
        survive.append(bool(ok))
        for v, r in (("v5", old), ("v5c", new)):
            rows.append([r.contrast, r.regime, v, f"{r.effect:+.3f} [{r.lo:+.3f}, {r.hi:+.3f}]", f"{r.share_a_better:.0%}",
                         f"{r.p_cluster:.3f} / {r.p_holm:.3f}", r.union, c[v].at[r.Index, "class"],
                         "" if v == "v5" else ("yes" if ok else "**no**")])
    lines += md(["Contrast", "Regime", "Data", "Effect [95 %]", "a better", "p / Holm p", "Same-arm bands", "Class",
                 "Survives"], rows)
    s, rows = read("scores"), []
    for old, new in zip(s["v5"].to_dict("records"), s["v5c"].to_dict("records")):
        rows.append([old["arm"], old["regime"]] + [f"{old[k]:.3f} → {new[k]:.3f}" for k in list(old)[2:]])
    lines += ["", "Median scores of the core wells, v5 → v5c (the machine type changes too, so this is descriptive):", ""]
    lines += md(["Arm", "Regime"] + list(s["v5"].columns[2:]), rows)

    g = read("gains")
    t = g["v5c"].set_index("code_bss").rename(columns={"gain": "v5c"})
    v5 = g["v5"][g["v5"]["run"] == RUNS["v5"]["D"]].set_index("code_bss")
    t["v5"] = v5["gain"]
    t["v5 on Kaggle"] = g["v5"][g["v5"]["run"] == KAGGLE_D].set_index("code_bss")["gain"]
    t["apart"] = (t["largest"] < v5["smallest"]) | (t["smallest"] > v5["largest"])
    t["seeds v5"] = [f"{a:.2f} to {b:.2f}" for a, b in zip(v5["smallest"].reindex(t.index), v5["largest"].reindex(t.index))]
    t["seeds v5c"] = [f"{a:.2f} to {b:.2f}" for a, b in zip(t["smallest"], t["largest"])]
    t["ratio"], t["ratio (Kaggle)"] = t["v5c"] / t["v5"], t["v5c"] / t["v5 on Kaggle"]
    t["affected"] = t.index.isin(AFFECTED)
    lines += ["", "## 2. Did the gaps hide pumping?", "",
              f"Arm D's pumping gain (m per 0.1 Mm³/week, seed mean) at the {len(t)} core wells with an exact-unit pumping "
              "link. Expected if the gaps hid pumping: a ratio above 1 at the affected wells, closer to 1 elsewhere.", ""]
    lines += md(["Well", "Affected", "Gain v5", "Gain v5 (Kaggle)", "Gain v5c", "v5c / v5", "v5c / v5 (Kaggle)",
                 "Seeds on v5", "Seeds on v5c"],
                [[f"`{k}`", "yes" if r["affected"] else "", f"{r['v5']:.4f}", f"{r['v5 on Kaggle']:.4f}", f"{r['v5c']:.4f}",
                  f"{r['ratio']:.2f}", f"{r['ratio (Kaggle)']:.2f}", r["seeds v5"], r["seeds v5c"]]
                 for k, r in t.sort_values(["affected", "ratio"], ascending=False).iterrows()])
    lines.append("")
    for flag, label in ((True, "Affected"), (False, "Other")):
        q = t[t["affected"] == flag]
        lines.append(f"- {label} wells ({len(q)}): median ratio {q['ratio'].median():.2f} (same machine "
                     f"{q['ratio (Kaggle)'].median():.2f}), above 1 at {(q['ratio'] > 1).sum()} (same machine "
                     f"{(q['ratio (Kaggle)'] > 1).sum()}). The two datasets' seeds do not overlap at: "
                     f"{', '.join(short(w) for w in q.index[q['apart']]) or 'none'}.")
    absent = [short(w) for w in AFFECTED if w not in t.index]
    if absent:
        lines.append(f"- Affected wells without an exact-unit link in arm D: {', '.join(absent)}.")

    w, rows = read("signs"), []
    for slot in ("pumping", "pumping_unattributed"):
        for label, keep in (("all", lambda x: x["sign"].ne(0)),
                            ("affected", lambda x: x["code_bss"].isin(AFFECTED)),
                            ("other", lambda x: ~x["code_bss"].isin(AFFECTED))):
            cells = []
            for v in ENV:
                q = w[v][(w[v]["slot"] == slot) & keep(w[v])]
                cells.append(f"{int(q['wrong'].sum())} / {len(q)} ({q['wrong'].mean():.0%})")
            rows.append([slot, label, *cells])
    lines += ["", "## 3. Wrong-signed pumping responses without sign rules", "",
              "Core well × seed pairs where more pumping raises the head. Expected if the gaps confused the model: lower on "
              "v5c, mostly at the affected wells.", ""]
    lines += md(["Channel", "Wells", "v5", "v5c"], rows)

    d, ch, rg = read("decomposition"), read("changes"), read("river_gains")
    lines += ["", "## 4. The 2023 rises of the deep Pliocene", "",
              "Summer 2023 minus summer 2022 (June–September means, m), arm D, seed means. Expected if the gaps hid pumping: "
              "credit moves from the river to the pumping.", ""]
    case = "2023_vs_2022"
    piv = {v: d[v][d[v]["case"] == case].set_index("code_bss") for v in ENV}
    obs = ch["v5"].set_index("code_bss")[f"obs_{case}"]
    risen = [k for k in obs.sort_values(ascending=False).index if obs[k] > 0.1]
    rows = []
    for k in risen:
        row = [f"`{k}`", f"{obs[k]:+.2f}"]
        for col in ("total", "river", "pumping_attributed", "recharge"):
            row.append(" → ".join(f"{piv[v].at[k, col]:+.2f}" for v in ENV))
        rows.append(row)
    lines += md(["Well that rose", "Observed", "Simulated", "River", "Pumping on the graph", "Recharge"], rows)
    lines.append("")
    for col, label in (("river", "river"), ("pumping_attributed", "pumping on the graph")):
        a, b = (piv[v].loc[risen, col] for v in ENV)
        lines.append(f"- {label}: median {a.median():+.3f} m on v5, {b.median():+.3f} m on v5c; larger on v5c at "
                     f"{int((b > a).sum())} of {len(risen)} wells.")
    for v in ENV:
        lines.append(f"- River responses on {v}: " + "; ".join(
            f"{k} at {n}" for k, n in rg[v]["direction"].value_counts().items()) + ".")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT_MD.relative_to(ROOT)}; survives: {survive}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("step", nargs="?", choices=("all", "tables", "report"), default="all")
    ap.add_argument("--variant", choices=tuple(ENV))
    ap.add_argument("--part", choices=PARTS)
    ap.add_argument("--allow-test-period", action="store_true")
    a = ap.parse_args(argv)
    if not a.allow_test_period:
        ap.error("the reading opens the test period: pass --allow-test-period")
    if a.step == "tables":
        if a.variant is None or a.part is None:
            ap.error("tables needs --variant and --part")
        return tables(a.variant, a.part)
    if a.step == "all":
        jobs = [(v, part) for part in PARTS for v in ENV]      # the slow part first
        with ThreadPoolExecutor(WORKERS) as pool:
            failed = [job for job, code in zip(jobs, pool.map(run_part, jobs)) if code]
        if failed:
            raise SystemExit(f"tables failed: {failed}")
    report()


if __name__ == "__main__":
    main()
