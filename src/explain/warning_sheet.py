"""The warning sheet: a real forecast, its causes and what could be done, for one well chosen by rule (plan v3 §9 item 22).

    export PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c_post_2026-12-27 PFE_RESULTS=results/_warning_v5c
    .venv/bin/python -m src.explain.warning_sheet replay       # the frozen model on the newest weeks, about 1 min
    .venv/bin/python -m src.explain.warning_sheet measures     # what the model answers to each measure, about 1 min 20 s
    .venv/bin/python -m src.explain.warning_sheet causes       # what the model credits, with the project's rules, about 40 s
    .venv/bin/python -m src.explain.warning_sheet write        # the facts (JSON) and the pages (French, English), about 15 s

Run src.explain.warning_forecast first (its own environment is in its docstring). The frozen run is only read: PFE_RESULTS holds a copy of
its settings and checkpoints with contributions that reach the issue week. Every sentence is a template filled with stored numbers.
"""
import json
import shutil
import sys

import numpy as np
import pandas as pd

from src.config import DATASET, DATASET_DIR, INTERIM, ROOT
from src.models.evaluate import RESULTS

FROZEN = ROOT / "results" / "v5c" / "p5_H_D_cover_r1"
RUN = RESULTS / FROZEN.name
OUT = ROOT / "docs" / "warning_sheet"
LAST_FROZEN_WEEK = pd.Timestamp("2026-11-22")
REPLAY_TOL_M = 1e-4                      # plan v3 §9 items 9, 10 and 13
WEEKS = 12
MIN_NSE = 0.0
CUT = 0.15
PUMP_YEAR = 2024                         # last year published by BNPE
CHART_START = "2025-01-01"


def issue_week():
    """The issue week of the stored forecast."""
    files = sorted(OUT.glob("forecast_*.csv"))
    assert files, "run src.explain.warning_forecast first"
    return pd.Timestamp(files[-1].stem.removeprefix("forecast_"))


def bulletin(issue):
    b = pd.read_csv(OUT / f"bulletin_{issue:%Y-%m-%d}.csv", index_col=0)
    m = pd.read_csv(FROZEN / "metrics_per_well.csv").query("split == 'validation' and variant == 'all'")
    return b.join(m.set_index(m.columns[0])["NSE"].rename("validation_nse"))


def chosen(b):
    """The well of the sheet: item 22's rule. None when no core well is forecast low."""
    low = b[b["class_march"].isin([0, 1])]
    for pool in (low[low["group"] == "Pliocene multilayer"], low):
        ok = pool[pool["validation_nse"] >= MIN_NSE].sort_values(["sgi_march", "below_limit_sd"], ascending=[True, False])
        if len(ok):
            return ok.index[0]
    return None


def replay():
    """The frozen checkpoints on the newest weeks: saved predictions reproduced, then contributions up to the issue week."""
    import torch

    from src.models import hybrid_gnn as H
    from src.models.lstm import save_seed
    assert RUN != FROZEN, "set PFE_RESULTS to a folder of its own (see the docstring)"
    torch.set_num_threads(2)
    RUN.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((FROZEN / "config.json").read_text())
    shutil.copy2(FROZEN / "config.json", RUN / "config.json")
    prep = H.prepare(H.args_from_config(cfg), verbose=False)
    data = prep["data"]
    sd, mu = np.maximum(np.asarray(data["sd"])[:, 0], H.SD_FLOOR), np.asarray(data["mu"])[:, 0]      # stored per well and week, constant in time
    weeks, codes, runs, worst = pd.DatetimeIndex(data["weeks"]), list(data["codes"]), [], 0.0
    for s in cfg["seeds"]:
        shutil.copy2(FROZEN / f"seed_{s}.pt", RUN / f"seed_{s}.pt")
        net, d, graph = H.replay(RUN, s, prep=prep)
        pz, contrib, params = H.seed_outputs(net, d, graph)
        saved = pd.read_parquet(FROZEN / f"seed_{s}.parquet").pivot(index="code_bss", columns="week", values="z").reindex(index=codes)
        saved = saved[[w for w in saved.columns if w <= LAST_FROZEN_WEEK]]
        now = pd.DataFrame(pz.reshape(len(codes), -1), index=codes, columns=weeks)[saved.columns]
        worst = max(worst, float(np.nanmax(np.abs(now.to_numpy() - saved.to_numpy()) * sd[:, None])))
        contrib.to_parquet(RUN / f"contrib_seed_{s}.parquet", index=False)
        params.to_csv(RUN / f"params_seed_{s}.csv", index=False)
        save_seed(RUN / f"seed_{s}.parquet", pz, codes, weeks, None, None, "replay on the newest weeks")
        runs.append(mu[:, None] + sd[:, None] * pz.reshape(len(codes), -1))
    assert worst <= REPLAY_TOL_M, f"the replay differs from the frozen predictions by {worst:.1e} m"
    frame = lambda a, name: pd.DataFrame(a, index=pd.Index(codes, name="code_bss"), columns=weeks).stack().rename(name)  # noqa: E731
    p = pd.concat([frame(np.mean(runs, axis=0), "pred"), frame(np.std(runs, axis=0), "pred_seed_sd")], axis=1).rename_axis(["code_bss", "week"]).reset_index()
    p.assign(task="simulation", horizon=0).to_parquet(RUN / "predictions.parquet", index=False)
    print(f"{len(cfg['seeds'])} seeds replayed to {weeks.max():%Y-%m-%d}; largest difference with the frozen run {worst:.1e} m")


def less_drinking_water(start, end):
    """15 % less drinking-water pumping. The model links a well to pumps within 5 km only, so cutting everywhere gives each well the answer
    to a cut within 5 km of it."""
    from src.explain import whatif as W
    en, fr = "Every declared drinking-water well pumps 15 % less.", "Chaque forage d'eau potable déclaré prélève 15 % de moins."
    return W.validate_scenario({"id": "drinking_water_less_15", "title_en": "15 % less drinking-water pumping", "title_fr": "15 % d'eau potable prélevée en moins", "assumptions": {"en": [en], "fr": [fr]},
                                "changes": [{"stress": "pumping", "selector": {"use": ["drinking water"]}, "factor": 1 - CUT, "period": {"start": start, "end": end}}]})


def measures():
    """The frozen model's answer to 15 % less drinking-water pumping: after WEEKS weeks at the issue date, and once established."""
    from src.explain import whatif as W
    from src.models import hybrid_gnn as H
    issue = issue_week()
    prep = H.prepare(H.args_from_config(json.loads((RUN / "config.json").read_text())), verbose=False)
    first = issue - pd.Timedelta(weeks=WEEKS) + pd.Timedelta(days=1)
    out = []
    for name, period, target in (("after 12 weeks", (f"{first:%Y-%m-%d}", f"{issue:%Y-%m-%d}"), (f"{issue - pd.Timedelta(days=6):%Y-%m-%d}", f"{issue:%Y-%m-%d}")),
                                 ("established", ("1990-01-01", "2026-12-31"), ("2020-01-05", "2024-12-29"))):
        r = W.run_scenario(RUN, less_drinking_water(*period), target, allow_test_period=True, baseline_prep=prep)
        assert r["channel_check"]["passed"], r["channel_check"]
        out.append(r["per_seed"][["seed", "code_bss", "connected", "delta_head_m"]].assign(when=name))
        print(name, target, r["n_seeds"], "seeds", flush=True)
    pd.concat(out, ignore_index=True).to_parquet(RUN.parent / "measures.parquet", index=False)


def causes():
    """What the model credits over the last WEEKS weeks, against an average year, with the project's own rules (src.explain.statements)."""
    from src.explain import contributions as C, statements as T
    issue = issue_week()
    d = C.decompose(RUN, (f"{issue - pd.Timedelta(weeks=WEEKS - 1):%Y-%m-%d}", f"{issue:%Y-%m-%d}"))
    assert d["n_target_weeks"] == WEEKS
    rows = [{"code_bss": c, **{k: r[k] for k in ("report_group", "mean_m", "sd_m", "sign_agreement", "status")}, "reasons": ",".join(r["reasons"])} for c in bulletin(issue).index for r in T.statements(d, c)]
    pd.DataFrame(rows).to_parquet(RUN.parent / "causes.parquet", index=False)
    print(f"{len(rows)} statements judged; stated: {sum(r['status'] != 'withheld' for r in rows)}")


# --- the numbers of a sheet ---------------------------------------------------------------------------------------------------------

def class_of(values, code, month, refs):
    from src.analysis import hydro_errors as HE
    return int(HE.classify(HE.to_sgi(code, [month], [values], refs))[0])


def reliability(heads, refs, core):
    """Share of the low months that the 12-week forecasts announced, and share of the announcements that were wrong (core wells)."""
    from src.analysis import hydro_errors as HE
    p = pd.read_parquet(ROOT / "results" / "v5" / "chronos2_ft" / "predictions.parquet")
    p = p[(p["horizon"] == WEEKS) & p["code_bss"].isin(core)].merge(heads[["code_bss", "week", "head"]], on=["code_bss", "week"]).dropna()
    g = p.assign(month=p["week"].dt.to_period("M").dt.to_timestamp()).groupby(["code_bss", "month"])[["head", "pred"]].mean().reset_index()
    for c in ("head", "pred"):
        g[c] = np.concatenate([HE.to_sgi(k, x["month"].dt.month.to_numpy(), x[c].to_numpy(), refs) for k, x in g.groupby("code_bss")]) < HE.LOW
    out = {}
    for name, x in (("all", g), ("recovery", g[g["month"] >= "2025-12-01"])):
        both = (x["head"] & x["pred"]).sum()
        out[name] = {"caught": both / x["head"].sum(), "wrong": 1 - both / x["pred"].sum(), "months": len(x)}
    return out


def recent(series, issue, years=(2005, 2019), how="mean"):
    """The last WEEKS weeks of a weekly series against the same weeks of the reference years: (now, usual)."""
    def window(end):
        x = series[(series.index > end - pd.Timedelta(weeks=WEEKS)) & (series.index <= end)]
        return getattr(x, how)() if len(x) >= WEEKS - 1 else np.nan
    past = [window(pd.Timestamp(year=y, month=issue.month, day=issue.day)) for y in range(years[0], years[1] + 1)]
    return {"now": float(window(issue)), "usual": float(np.nanmedian(past))}


def pumps_near(edges):
    """Declared pumping of PUMP_YEAR within 5 km, by use and by what the graph knows: {use: {same, unknown: {wells, m3}}}."""
    links = edges[edges["relation"].isin(["pumping", "pumping_unattributed"])]
    assert links["distance_m"].max() <= 5000
    v = pd.read_parquet(DATASET_DIR / "pumping_weekly.parquet", columns=["code_ouvrage", "usage", "week", "volume_m3"])
    v = v[(v["week"].dt.year == PUMP_YEAR) & v["code_ouvrage"].isin(links["src"])]
    y = v.groupby(["code_ouvrage", "usage"])["volume_m3"].sum().reset_index().merge(links[["src", "relation"]], left_on="code_ouvrage", right_on="src")
    y = y[y["volume_m3"] > 0]
    out = {}
    for use, key in (("drinking water", "drinking"), ("irrigation", "farm")):
        x = y[y["usage"] == use].groupby("relation")["volume_m3"].agg(["size", "sum"])
        out[key] = {name: {"wells": int(x["size"].get(r, 0)), "m3": float(x["sum"].get(r, 0.0))} for r, name in (("pumping", "same"), ("pumping_unattributed", "unknown"))}
    return out


def odds(code, heads, level, limit):
    """Share of the well's own past 12-week forecast errors that would end under the low limit: since 2020, and since the recovery began."""
    p = pd.read_parquet(ROOT / "results" / "v5" / "chronos2_ft" / "predictions.parquet").query("code_bss == @code and horizon == @WEEKS")
    e = p.merge(heads[["code_bss", "week", "head"]], on=["code_bss", "week"]).dropna()
    under = level + (e["head"] - e["pred"]) < limit
    return {"all": float(under.mean()), "recovery": float(under[e["week"] >= "2025-12-01"].mean()), "n": len(e)}


def restrictions(insee):
    """The state of the last day fetched (today when none was)."""
    from src.config import RAW
    from src.ingest.vigieau_now import state
    days = sorted(f.parent.name for f in (RAW / "vigieau" / "now").glob(f"*/{insee}.json"))
    return state(insee, days[-1] if days else None)


def facts(code, issue):
    """Everything one sheet says, as numbers and names."""
    import geopandas as gpd

    from src.analysis import hydro_errors as HE
    tag = f"{issue:%Y-%m-%d}"
    w = pd.read_parquet(DATASET_DIR / "wells.parquet").set_index("code_bss")
    raw = pd.read_parquet(DATASET_DIR / "heads_weekly.parquet")
    heads = HE.masked_heads(raw)
    refs, core = HE.references(heads), set(w.index[w["core"]])
    b, fc = bulletin(issue).loc[code], pd.read_csv(OUT / f"forecast_{tag}.csv", parse_dates=["week"]).query("code_bss == @code").set_index("horizon")
    s = heads[heads["code_bss"] == code].set_index("week")["head"].sort_index().dropna()
    last, m, now_m = fc["week"].iloc[-1], int(fc["week"].iloc[-1].month), issue.month
    of_month = lambda k: s[s.index.month == k].groupby(s.index[s.index.month == k].year).mean()  # noqa: E731
    decembers, marches = of_month(now_m), of_month(m)
    r, d = refs[code, m], refs[code, now_m]
    assert np.allclose(np.sort(marches[marches.index <= 2019]), r), "the reference months are those of the reports"
    before, since = decembers[decembers.index <= issue.year - 5], decembers[decembers.index > issue.year - 5]
    periods = [(int(decembers.index.min()), 2004), (2005, 2019), (2020, issue.year - 1)]
    sim = pd.read_parquet(RUN / "predictions.parquet").query("code_bss == @code").set_index("week")["pred"]
    month = s.index[(s.index.year == issue.year) & (s.index.month == now_m)]
    model_class = class_of(sim[month].mean(), code, now_m, refs)
    edges = pd.read_parquet(ROOT / "data" / "processed" / "kg" / f"export_{DATASET}_main" / "edges_D.parquet").query("dst == @code")
    gauges = pd.read_parquet(DATASET_DIR / "gauges.parquet").set_index("code_station")
    q = pd.read_parquet(DATASET_DIR / "rivers_weekly.parquet")
    rivers = [{"river": gauges.loc[g, "libelle_cours_eau"], "station": gauges.loc[g, "libelle_station"], **recent(q[q["code_station"] == g].set_index("week")["q_m3s"].sort_index(), issue)}
              for g in edges.loc[edges["relation"] == "river", "src"]]
    f = pd.read_parquet(DATASET_DIR / "forcing_weekly.parquet", columns=["cell_id", "week", "rain"])
    cells = edges[edges["relation"] == "recharge_unitwide"].set_index("src")["weight"]
    rain = f[f["cell_id"].isin(cells.index)].pivot(index="week", columns="cell_id", values="rain")
    assert set(cells.index) == set(rain.columns) and cells.sum() > 0.99, "the weather cells of the recharge area do not match the forcing table"
    me = pd.read_parquet(RUN.parent / "measures.parquet").query("code_bss == @code").groupby("when")["delta_head_m"].median()
    land = pd.read_parquet(ROOT / "results" / "v5c" / "scenarios" / "crop_change_heads_both.parquet").query("code_bss == @code")["delta_head_m"].median()
    town = str(b["nom_commune"])
    zone = gpd.read_parquet(INTERIM / "functional_zones_communes.parquet").set_index("name").loc[town]
    crops = pd.read_parquet(INTERIM / "crop_change_communes.parquet").query("aquifer == 'Pliocene'")
    crop = crops[crops["name"] == town].iloc[0]
    recent_weeks = raw[(raw["code_bss"] == code) & (raw["week"] > issue - pd.Timedelta(weeks=WEEKS)) & (raw["week"] <= issue)]
    scores = pd.read_csv(FROZEN / "metrics_per_well.csv").query("split == 'test_drought' and variant == 'all'")
    medians = {k: float(np.median(refs[code, k])) for k in range(1, 13)}
    return {
        "code": code, "name": str(w.loc[code, "libelle_pe"]).split()[-1], "town": town, "insee": str(zone["insee"]), "issue": tag, "last_week": f"{last:%Y-%m-%d}", "group": str(w.loc[code, "group"]),
        "depth_m": float(w.loc[code, "profondeur_investigation"]), "level_now": float(s.loc[issue]), "usual_now": float(np.median(d)), "class_now": int(b["class_now"]),
        "forecast": float(b["level_march"]), "low": float(fc["low"].iloc[-1]), "high": float(fc["high"].iloc[-1]), "class_forecast": int(b["class_march"]),
        "usual_then": medians[m], "low_limit": float(np.quantile(r, 0.2)), "years": len(r), "years_lower": int((r < b["level_march"]).sum()), "first_year": int(marches.index.min()),
        "drought": [float(marches[[2023, 2024, 2025]].min()), float(marches[[2023, 2024, 2025]].max())], "highest_month": max(medians, key=medians.get),
        "history": [{"from": a, "to": z, "level": float(decembers[(decembers.index >= a) & (decembers.index <= z)].median())} for a, z in periods],
        "recent_lowest": bool(since.max() < before.min()), "recent_years": [int(since.index.min()), int(since.index.max())], "before_years": [int(before.index.min()), int(before.index.max())],
        "model_now": float(sim[month].mean()), "observed_month": float(s[month].mean()), "model_class": model_class, "explained": model_class <= 1,
        "causes": pd.read_parquet(RUN.parent / "causes.parquet").query("code_bss == @code").drop(columns="code_bss").set_index("report_group").to_dict("index"),
        "model_error": float(scores.set_index(scores.columns[0]).loc[code, "RMSE"]), "rain": recent(rain @ (cells.reindex(rain.columns) / cells.sum()), issue, how="sum"), "rivers": rivers,
        "pumps": pumps_near(edges), "pump_year": PUMP_YEAR, "canal": bool((edges["relation"] == "canal").any()),
        "measure_quick": float(me["after 12 weeks"]), "measure_lasting": float(me["established"]), "land_lasting": float(land),
        "crop_m3": [float(crop["low"]), float(crop["high"])], "crop_best": sorted(crops.loc[crops["robust"], "name"]),
        "town_pumped": float(zone["pumped"]), "town_rain": sorted([float(zone["recharge_m3_sim2"]), float(zone["recharge_m3_100"])]), "restrictions": restrictions(str(zone["insee"])),
        "reliability": reliability(heads, refs, core), "core_wells": len(core), "odds": odds(code, heads, float(b["level_march"]), float(np.quantile(r, 0.2))),
        "validated": float(1 - recent_weeks["share_not_validated"].mean()),
        "series": [[f"{x:%Y-%m-%d}", round(float(v), 3)] for x, v in s[s.index >= CHART_START].items()],
        "band": {str(k): [float(np.quantile(refs[code, k], z)) for z in (0.2, 0.5, 0.8)] for k in range(1, 13)},
        "path": [[f"{x:%Y-%m-%d}", float(v)] for x, v in zip(fc["week"], fc["level"])], "at_4": [f"{fc.loc[4, 'week']:%Y-%m-%d}", float(fc.loc[4, "low"]), float(fc.loc[4, "high"])]}


def wells_of_the_sheets(issue):
    """The rule's well, then the first one down the same list whose low level the model also simulates in the month of issue (added after
    the first explanation was seen: at the rule's well the model expects an average level)."""
    from src.analysis import hydro_errors as HE
    b = bulletin(issue)
    rule = chosen(b)
    heads = HE.masked_heads(pd.read_parquet(DATASET_DIR / "heads_weekly.parquet"))
    refs = HE.references(heads)
    sim = pd.read_parquet(RUN / "predictions.parquet")
    sim = sim[(sim["week"].dt.year == issue.year) & (sim["week"].dt.month == issue.month) & (sim["week"] <= issue)].groupby("code_bss")["pred"].mean()
    low = b[b["class_march"].isin([0, 1]) & (b["group"] == b.loc[rule, "group"]) & (b["validation_nse"] >= MIN_NSE)].sort_values(["sgi_march", "below_limit_sd"], ascending=[True, False])
    ok = [c for c in low.index if class_of(sim[c], c, issue.month, refs) <= 1]
    return list(dict.fromkeys([rule, *ok[:1]]))


def stored(issue):
    """The day the forecast was committed: nothing about it can change after that."""
    import subprocess
    day = subprocess.run(["git", "log", "--diff-filter=A", "--format=%ad", "--date=short", "--", f"docs/warning_sheet/forecast_{issue:%Y-%m-%d}.csv"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    assert day, "commit the forecast before writing a sheet about it"
    return day[-1]


def slug(x):
    import unicodedata
    plain = unicodedata.normalize("NFKD", x["town"]).encode("ascii", "ignore").decode().lower()
    return f"{x['issue']}_{plain.replace(' ', '-').replace(chr(39), '-')}"


def write():
    """facts_<sheet>.json, and <sheet>_fr.html and <sheet>_en.html for each well."""
    from src.explain.warning_page import page
    issue = issue_week()
    for code in wells_of_the_sheets(issue):
        x = facts(code, issue) | {"stored": stored(issue)}
        name = slug(x)
        (OUT / f"facts_{name}.json").write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        for lang, other in (("fr", "en"), ("en", "fr")):
            (OUT / f"{name}_{lang}.html").write_text(page(x, lang, f"{name}_{other}.html"), encoding="utf-8")
        print(f"{name}: {code}, {'causes given' if x['explained'] else 'the model gives no cause'}")


if __name__ == "__main__":
    {"replay": replay, "measures": measures, "causes": causes, "write": write}[sys.argv[1]]()
