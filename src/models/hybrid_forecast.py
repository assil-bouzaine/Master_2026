"""Forecasts from the frozen Hybrid-GNN v2 checkpoints, 4 and 12 weeks ahead (plan v3 §9 item 16).

    PFE_DATASET=v5 python -m src.models.hybrid_forecast p5_M2_D_r1 p5_M2_C_r1

The hybrid simulates: it never sees an observed head. A warning system needs the opposite, a level in
h weeks from what is known today. Nothing is trained here. For issue week t0:

    forecast(t0 + h) = simulation(t0 + h | stresses after t0 replaced by what is expected)
                       + rho^(h + age) * (observed - simulated) at the last observed week

What is expected after t0: the training-period mean of the week of the year, for every stress. For
recharge, either the soil bucket run on from its state at t0 with mean rain and ETP ("bucket") or the
training mean of the simulated recharge ("mean"). rho and that choice are made on validation, per run
and horizon, by the median NSE of the core wells. The information set is the one of Chronos-2
(src/models/chronos2.py): heads and reconstructed forcings up to t0, only the calendar after it.

Only the last h weeks of each response differ from the simulation, so the forecast is the simulation
minus sum over leads l = 1..h of gain * k[h - l] * (real stress - expected stress) at week t0 + l.

Outputs, scored by src.models.evaluate, issue weeks in validation and test only:
    results/<v>/forecast_<run>/         the forecast
    results/<v>/forecast_<run>_known/   the same with the real forcing after t0 (an upper bound)
    each with choices.json: the validation score of every candidate
"""
import argparse
import json

import numpy as np
import pandas as pd
import torch

from src.explain.contributions import _padded_weeks
from src.models import bucket as BK
from src.models import hybrid_gnn as H
from src.models.evaluate import RESULTS, evaluate_run

HORIZONS = (4, 12)
RHOS = (0.0, 0.8, 0.9, 0.95, 0.97, 0.98, 0.99, 1.0)
MAX_AGE = 26            # weeks: as the naive persistence
NR = H.N_RECHARGE


def week_of_year(weeks):
    return np.asarray(pd.DatetimeIndex(weeks).isocalendar().week.clip(upper=52), dtype=int)


def seasonal_mean(S, woy, train):
    """Mean of S (..., L) per week of the year over the training weeks, smoothed over 5 weeks (circular),
    as src.models.naive.climatology; returns (..., 53), indexed by the week number."""
    m = np.stack([S[..., train & (woy == w)].mean(-1) for w in range(1, 53)], -1)
    m = sum(np.roll(m, k, -1) for k in range(-2, 3)) / 5
    return np.concatenate([m[..., -1:], m], -1)


def bucket_states(P, ETP, params, smooth):
    """Soil storage after every week (N, C, L), and the recharge, from the model's own bucket."""
    s, states, out = None, [], []
    for t in range(P.shape[-1]):
        r, s = BK.bucket(P[..., t:t + 1], ETP[..., t:t + 1], params.s_max, params.kappa, params.beta,
                         s0=s, smooth=smooth)
        states.append(s)
        out.append(r[..., 0])
    return torch.stack(states, -1), torch.stack(out, -1)


def expected_recharge(P, ETP, params, smooth, woy, train, lmax):
    """Recharge (mm) at leads 1..lmax after every week, (N, C, L, lmax), with mean rain and ETP."""
    states, _ = bucket_states(P, ETP, params, smooth)
    N, C, L = P.shape
    ahead = woy_index(woy, L, lmax).reshape(-1)
    mean = [torch.from_numpy(seasonal_mean(x.numpy(), woy, train)[..., ahead]).float().reshape(N, C * L, lmax)
            for x in (P, ETP)]
    rep = lambda x: x[:, :, None].expand(N, C, L).reshape(N, C * L)
    r, _ = BK.bucket(*mean, rep(params.s_max), rep(params.kappa), rep(params.beta),
                     s0=states.reshape(N, C * L), smooth=smooth)
    return r.reshape(N, C, L, lmax)


def woy_index(woy, L, lmax):
    """Week of the year of week t + l, (L, lmax): beyond the record, the calendar goes on."""
    last = woy[-1]
    ext = np.r_[woy, [(last + k - 1) % 52 + 1 for k in range(1, lmax + 1)]]
    return np.stack([ext[l:l + L] for l in range(1, lmax + 1)], -1)


def corrections(net, X, graph, woy, train, horizons=HORIZONS):
    """{(mode, h): (N, T)} metres to subtract from the simulation at week t for issue week t - h."""
    lmax = max(horizons)
    with torch.no_grad():
        p = net.parameters_physical(graph)
        S = net.stresses(X, p)
        k, gain = net.kernels(p), p.gain
        N, R, L = S.shape
        ahead = woy_index(woy, L, lmax)
        mean = torch.from_numpy(seasonal_mean(S.numpy(), woy, train)[..., ahead]).float()     # (N, R, L, lmax)
        bucket = mean.clone()
        P, E = (torch.stack([X[f"{v}_{ch}"] for ch in H.RECHARGE_CHANNELS], 1) for v in ("rain", "ETP"))
        r = expected_recharge(P, E, p, net.bucket_smooth, woy, train, lmax)
        bucket[:, :NR] = r / H.RECHARGE_SCALE * net.channel_mask[:, :NR, None, None].float()
        out = {}
        for mode, F in (("bucket", bucket), ("mean", mean)):
            for h in horizons:
                c = torch.zeros(N, L)
                for l in range(1, h + 1):               # stress week t - h + l, lag h - l at target week t
                    d = S[:, :, l:L - h + l] - F[:, :, :L - h, l - 1]
                    c[:, h:] += (gain[:, :, None] * k[:, :, h - l, None] * d).sum(1)
                out[mode, h] = c[:, net.K - 1:].numpy()
    return out


def last_error(err, h):
    """(value, age) of the last known error at issue week t - h, for every target week t."""
    e = pd.DataFrame(err.T)
    pos = pd.DataFrame(np.where(e.notna(), np.arange(len(e))[:, None], np.nan))
    age = np.arange(len(e))[:, None] - pos.ffill(limit=MAX_AGE)
    return e.ffill(limit=MAX_AGE).shift(h).to_numpy().T, age.shift(h).to_numpy().T


def median_nse(pred, head, mask, core):
    v = []
    for i in np.flatnonzero(core):
        m = mask[i] & np.isfinite(head[i]) & np.isfinite(pred[i])
        if m.sum() >= 26:
            o = head[i, m]
            v.append(1 - ((pred[i, m] - o) ** 2).sum() / ((o - o.mean()) ** 2).sum())
    return float(np.median(v))


def forecast(run, seeds=None):
    folder = RESULTS / run
    prep = H.prepare(H.args_from_config(json.loads((folder / "config.json").read_text())), verbose=False)
    data, seeds = prep["data"], seeds or sorted(int(f.stem[5:]) for f in folder.glob("seed_*.pt"))
    weeks = pd.DatetimeIndex(data["weeks"])
    X = {k: torch.from_numpy(np.asarray(v, dtype=np.float32)) for k, v in data["X"].items()}
    sim, corr = 0.0, {}
    for s in seeds:
        net, _, graph = H.replay(folder, s, prep=prep)
        padded = _padded_weeks(weeks, net.K)
        train = np.asarray((padded >= weeks[(data["split"] == "train").any(0)][0])
                           & (padded <= weeks[(data["split"] == "train").any(0)][-1]))
        with torch.no_grad():
            sim = sim + net(X, graph).numpy() / len(seeds)
        for key, c in corrections(net, X, graph, week_of_year(padded), train).items():
            corr[key] = corr.get(key, 0.0) + c / len(seeds)
        print(f"  {run} seed {s}", flush=True)
    mu, head, split = data["mu"], data["head"], data["split"]
    sim = sim + mu                                       # m NGF
    scored = np.isin(split, ["validation", "test"])
    for name, modes in ((f"forecast_{run}", ("bucket", "mean")), (f"forecast_{run}_known", ("known",))):
        rows, choices = [], {}
        for h in HORIZONS:
            e, age = last_error(head - sim, h)
            issued = np.zeros_like(scored)
            issued[:, h:] = scored[:, :-h]
            cand = {}
            for mode in modes:
                base = sim - (0.0 if mode == "known" else corr[mode, h])
                for rho in RHOS:
                    pred = base + np.nan_to_num(rho ** (h + age) * e)
                    cand[mode, rho] = pred, median_nse(pred, head, issued & (split == "validation"), data["core"].any(1))
            best = max(cand, key=lambda k: cand[k][1])
            choices[h] = {"mode": best[0], "rho": best[1],
                          "validation_median_NSE": {f"{m} rho={r}": round(v, 4) for (m, r), (_, v) in cand.items()}}
            i, t = np.nonzero(issued)
            rows.append(pd.DataFrame({"code_bss": np.asarray(data["codes"])[i], "week": weeks[t],
                                      "pred": cand[best][0][i, t], "task": "forecast", "horizon": h}))
        out = RESULTS / name
        out.mkdir(exist_ok=True)
        (out / "choices.json").write_text(json.dumps({"source_run": run, "seeds": seeds, "horizons": choices}, indent=1))
        pd.concat(rows, ignore_index=True).to_parquet(out / "predictions.parquet", index=False)
        print(name, {h: (c["mode"], c["rho"], c["validation_median_NSE"][f"{c['mode']} rho={c['rho']}"])
                     for h, c in choices.items()}, flush=True)
    return sim


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--no-score", action="store_true", help="write the forecasts, leave the scores unread")
    args = ap.parse_args()
    for run in args.runs:
        forecast(run)
        if not args.no_score:
            for name in (f"forecast_{run}", f"forecast_{run}_known"):
                evaluate_run(name)


if __name__ == "__main__":
    main()
