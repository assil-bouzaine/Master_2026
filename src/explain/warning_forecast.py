"""The forecast behind the warning sheet: 12 weeks ahead of the newest data, 33 core wells (plan v3 §9 item 22).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5_post_2026-12-27 PFE_RESULTS=results/_warning \
        .venv/bin/python -m src.explain.warning_forecast

PFE_RESULTS keeps the panel of the new weeks apart from the frozen caches of results/v5, which are only read.

Chronos-2 fine-tuned on the training years (results/v5/chronos2_ft, frozen) reads the last 260 weeks of each well and writes the 12 next ones. Nothing is trained.
The interval comes from the well's own past errors at 4 and 12 weeks since 2020. Classes: the monthly SGI against the well's months up to 2019.

Output: docs/warning_sheet/forecast_<issue week>.csv (one row per core well and week) and bulletin_<issue week>.csv (classes of December and of March), both committed.
"""
import numpy as np
import pandas as pd
import torch

from src.analysis import hydro_errors as HE
from src.config import DATASET_DIR, ROOT
from src.models import chronos2 as C2
from src.models.evaluate import RESULTS
from src.models.features import build_panel

RUN = ROOT / "results" / "v5" / "chronos2_ft"          # frozen, read only
OUT = ROOT / "docs" / "warning_sheet"
STEPS = max(C2.HORIZONS)
QUANTILES = (0.10, 0.90)


def forecast(panel, wells):
    """Level of each well for the STEPS weeks after the last week of the panel (m NGF)."""
    from chronos import Chronos2Pipeline
    torch.set_num_threads(4)
    pipe = Chronos2Pipeline.from_pretrained(str(RUN / "ckpt" / "finetuned-ckpt"), device_map="cpu")
    past, groups = C2.past_cols(panel), {}
    for code, g in panel[panel["code_bss"].isin(wells)].groupby("code_bss"):
        groups[code] = g.reset_index(drop=True)
    inputs = [C2.task_input(g, len(g) - 1, STEPS, past) for g in groups.values()]
    _, mean = pipe.predict_quantiles(inputs, prediction_length=STEPS, batch_size=64)
    rows = []
    for (code, g), m in zip(groups.items(), mean):
        weeks = pd.date_range(g["week"].iloc[-1], periods=STEPS + 1, freq="7D")[1:]
        rows.append(pd.DataFrame({"code_bss": code, "issue": g["week"].iloc[-1], "week": weeks, "horizon": range(1, STEPS + 1),
                                  "level": g["mu"].iloc[0] + g["sd"].iloc[0] * m.numpy().reshape(-1)}))
    return pd.concat(rows, ignore_index=True)


def past_errors(heads):
    """10 % and 90 % quantiles of observed minus forecast at each stored horizon, per well (hindcasts from 2020 on)."""
    p = pd.read_parquet(RUN / "predictions.parquet").merge(heads[["code_bss", "week", "head"]], on=["code_bss", "week"]).dropna()
    e = (p["head"] - p["pred"]).groupby([p["code_bss"], p["horizon"]])
    return pd.DataFrame({"low": e.quantile(QUANTILES[0]), "high": e.quantile(QUANTILES[1]), "n": e.size()})


def march(fc, refs):
    """SGI and class of the forecast weeks of the last month of the horizon."""
    month = fc["week"].dt.to_period("M")
    last = fc[month == month.max()].groupby("code_bss")["level"].mean()
    m = int(fc["week"].max().month)
    z = np.array([HE.to_sgi(c, [m], [v], refs)[0] for c, v in last.items()])
    limit = pd.Series({c: np.quantile(refs[c, m], 0.2) if (c, m) in refs else np.nan for c in last.index})
    return pd.DataFrame({"level_march": last, "sgi_march": z, "class_march": HE.classify(z), "low_limit_march": limit})


def main():
    assert RESULTS != RUN.parent, "set PFE_RESULTS to a folder of its own (see the docstring)"
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    core = wells.loc[wells["core"], "code_bss"]
    heads = HE.masked_heads(pd.read_parquet(DATASET_DIR / "heads_weekly.parquet"))
    panel = build_panel()
    panel = panel[panel["mu"].notna()].sort_values(["code_bss", "week"])
    fc = forecast(panel, set(core))
    issue = fc["issue"].iloc[0]
    assert fc["issue"].nunique() == 1 and issue == heads["week"].max(), "every forecast starts from the last week of the data"
    err = past_errors(heads)
    for h in C2.HORIZONS:
        for side in ("low", "high"):
            fc.loc[fc["horizon"] == h, side] = fc["level"] + fc["code_bss"].map(err[side].xs(h, level="horizon"))
    refs = HE.references(heads)
    now = heads[heads["code_bss"].isin(set(core)) & (heads["week"].dt.to_period("M") == issue.to_period("M"))].dropna(subset=["head"]).groupby("code_bss")["head"].agg(["mean", "size", "last"])
    z = np.array([HE.to_sgi(c, [issue.month], [v], refs)[0] for c, v in now["mean"].items()])
    b = march(fc, refs).join(pd.DataFrame({"level_now": now["last"], "weeks_now": now["size"], "sgi_now": z, "class_now": HE.classify(z)}, index=now.index))
    b = b.join(wells.set_index("code_bss")[["nom_commune", "group"]])
    mu_sd = panel.drop_duplicates("code_bss").set_index("code_bss")["sd"]
    b["below_limit_sd"] = (b["low_limit_march"] - b["level_march"]) / mu_sd.reindex(b.index)
    tag = f"{issue:%Y-%m-%d}"
    OUT.mkdir(parents=True, exist_ok=True)
    fc.round(3).to_csv(OUT / f"forecast_{tag}.csv", index=False)
    b.sort_values("sgi_march").round(3).to_csv(OUT / f"bulletin_{tag}.csv")
    print(f"issue week {tag}, {fc['code_bss'].nunique()} core wells, to {fc['week'].max():%Y-%m-%d}")
    names = pd.Series(HE.CLASSES)
    print(b.assign(now=b["class_now"].map(names), march=b["class_march"].map(names)).sort_values(["sgi_march", "below_limit_sd"], ascending=[True, False])[
        ["nom_commune", "group", "level_now", "now", "level_march", "march", "sgi_march", "below_limit_sd"]].round(2).to_string())


if __name__ == "__main__":
    main()
