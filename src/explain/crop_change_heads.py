"""The frozen model run forward with one tenth of the irrigated crops turned into rain-fed vines (plan v3 §9 item 20, last part; CQ16).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c PFE_RESULTS=results/v5c \\
        .venv/bin/python -m src.explain.crop_change_heads [pumping|cover|both ...]     # named scenarios only; the last run joins the parts

Three runs of the same frozen checkpoints, changed from the start of the record: less farm pumping only, other land cover only, both. In
each outcrop, SHARE of the area of every usually irrigated crop takes the evaporation coefficient of vines; each farm well pumps SHARE
less. Nothing is trained, and no input table, export or saved result is written to.

The land-cover change goes through the model's own soil, which receives no irrigation water: it holds the rain part only. The farm wells
reach the model mostly as pumping without a known aquifer. So these are simulations under assumptions, not evidence.

Output: <results>/scenarios/crop_change_heads.parquet (scenario, code_bss, seed, delta_head_m and each driver's part, in metres).
"""
import json
import sys
from contextlib import contextmanager

import numpy as np
import pandas as pd

from src.dataset import crop_change as CC
from src.dataset import land_cover as LC
from src.explain import whatif as W
from src.models import hybrid_gnn as H
from src.models.evaluate import RESULTS

RUN = "p5_H_D_cover_r1"
TARGET = ("2020-01-05", "2024-12-29")
SCENARIOS = {"pumping": "less farm pumping only", "cover": "other land cover only", "both": "both"}
OUT = RESULTS / "scenarios" / "crop_change_heads.parquet"


def changed_kc(shares, kc, share=CC.SHARE):
    """The coefficients of each surface (week x surface) once ``share`` of every irrigated crop on it is under vines."""
    curves = LC.curves(kc.index)
    irrigated = [f"crop:{c}" for c in CC.FARM_TYPE]
    w = shares[shares["cover"].isin(irrigated)].pivot(index="surface", columns="cover", values="share").reindex(kc.columns).fillna(0.0)
    diff = curves[w.columns].rsub(curves[f"crop:{CC.NEW_CROP}"], axis=0)                     # K of vines minus K of the crop
    return kc + share * (diff @ w.T)


@contextmanager
def other_cover(share=CC.SHARE):
    """While open, the model's land-cover step uses the changed coefficients. Sealed ground and the surfaces stay as they are."""
    original = H.with_land_cover

    def wrapped(routed, policy="main", dataset=H.DATASET, draw=None, arm="D"):
        out = original(routed, policy, dataset, draw, arm)
        folder = H._export_dir(policy, dataset)
        _, shares_file, kc_file = H.LAND_COVER_FILES[arm]
        kc = pd.read_parquet(folder / kc_file).reindex(pd.DatetimeIndex(routed["weeks"]))
        kc = changed_kc(pd.read_parquet(folder / shares_file), kc, share)
        for ch, rel in H.RECHARGE_RELATIONS.items():
            t = out["land_cover"]
            t = t[t["relation"] == rel].set_index("dst")["cover_of"].reindex(routed["codes"])
            has = np.asarray(routed[f"has_{ch}"], dtype=bool)
            etp = np.array(routed[f"ETP_{ch}"], dtype=float)
            etp[has] *= kc[t[has]].to_numpy().T
            out[f"ETP_{ch}"] = etp
        return out
    H.with_land_cover = wrapped
    try:
        yield
    finally:
        H.with_land_cover = original


def less_pumping(share=CC.SHARE):
    text = ["One tenth of the farm pumping of every declared groundwater well is saved."]
    return W.validate_scenario({
        "id": "crop_change_10pct", "title_en": "One tenth of the irrigated crops becomes rain-fed vines",
        "title_fr": "Un dixième des cultures irriguées devient de la vigne non irriguée",
        "assumptions": {"en": text, "fr": ["Un dixième des prélèvements agricoles de chaque forage déclaré est économisé."]},
        "changes": [{"stress": "pumping", "selector": {"use": ["irrigation"]}, "factor": 1.0 - share,
                     "period": {"start": "1990-01-01", "end": "2026-12-31"}}]})


def simulate(share=CC.SHARE, seeds="all", scenarios=SCENARIOS):
    args = H.args_from_config(json.loads((RESULTS / RUN / "config.json").read_text()))
    base, scenario = H.prepare(args, verbose=False), less_pumping(share)
    out = []
    for name in scenarios:
        with (W.apply_scenario(scenario) if name != "cover" else _nothing()), (other_cover(share) if name != "pumping" else _nothing()):
            prep = H.prepare(args, verbose=False)
        r = W.run_scenario(RESULTS / RUN, scenario, TARGET, seeds=seeds, allow_test_period=True, baseline_prep=base, scenario_prep=prep)
        assert r["channel_check"]["passed"], r["channel_check"]
        out.append(r["per_seed"].assign(scenario=name))
        print(name, r["n_seeds"], "seeds; seconds:", {k: round(v, 1) for k, v in r["runtime_s"].items() if isinstance(v, (int, float))}, flush=True)
    return pd.concat(out, ignore_index=True)


@contextmanager
def _nothing():
    yield


def main():
    names = sys.argv[1:] or list(SCENARIOS)
    assert set(names) <= set(SCENARIOS), names
    OUT.parent.mkdir(parents=True, exist_ok=True)
    for name in names:                                  # one file each, so that scenarios can run side by side
        simulate(scenarios=(name,)).to_parquet(OUT.with_name(f"{OUT.stem}_{name}.parquet"), index=False)
    parts = [OUT.with_name(f"{OUT.stem}_{name}.parquet") for name in SCENARIOS]
    if not all(p.exists() for p in parts):
        return
    t = pd.concat([pd.read_parquet(p) for p in parts], ignore_index=True)
    t.to_parquet(OUT, index=False)
    print(t.columns.tolist())
    print(t.groupby(["scenario", "code_bss"])["delta_head_m"].median().unstack("scenario").describe().round(4).to_string())


if __name__ == "__main__":
    main()
