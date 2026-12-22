"""The hybrid's forecast mode (src/models/hybrid_forecast.py, plan v3 §9 item 16).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_hybrid_forecast

1. last_error: the error known at the issue week, its age, the 26-week limit, nothing later.
2. On a saved checkpoint: simulation - correction equals the model run on inputs whose weeks after t0
   are replaced by their training means (both recharge modes), at several issue weeks and both horizons.
"""
import json

import numpy as np
import pandas as pd
import torch

from src.explain.contributions import _padded_weeks
from src.models import hybrid_forecast as F
from src.models import hybrid_gnn as H
from src.models.evaluate import RESULTS

RUN = "p5_M2_D_r1"


def test_last_error():
    e = np.full((1, 60), np.nan)
    e[0, [3, 5]] = 1.0, 2.0
    v, age = F.last_error(e, 4)
    assert np.isnan(v[0, :7]).all() and v[0, 7] == 1 and age[0, 7] == 0
    assert v[0, 8] == 1 and age[0, 8] == 1 and v[0, 9] == 2 and age[0, 9] == 0
    assert v[0, 5 + 4 + 26] == 2 and age[0, 35] == 26 and np.isnan(v[0, 36])
    later = e.copy()
    later[0, 20:] = 99
    assert np.array_equal(F.last_error(later, 4)[0][0, :24], v[0, :24], equal_nan=True), "a later head leaks in"


def test_against_model():
    folder = RESULTS / RUN
    if not (folder / "seed_0.pt").exists():
        print("  (no checkpoint: skipped)")
        return
    prep = H.prepare(H.args_from_config(json.loads((folder / "config.json").read_text())), verbose=False)
    net, data, graph = H.replay(folder, 0, prep=prep)
    X = {k: torch.from_numpy(np.asarray(v, dtype=np.float32)) for k, v in data["X"].items()}
    weeks = pd.DatetimeIndex(data["weeks"])
    padded = _padded_weeks(weeks, net.K)
    tr = weeks[(data["split"] == "train").any(0)]
    train, woy = np.asarray((padded >= tr[0]) & (padded <= tr[-1])), F.week_of_year(padded)
    corr = F.corrections(net, X, graph, woy, train)
    mean_x = {k: F.seasonal_mean(v.numpy(), woy, train) for k, v in X.items()}
    with torch.no_grad():
        p = net.parameters_physical(graph)
        S = net.stresses(X, p)
        mean_s = F.seasonal_mean(S.numpy(), woy, train)
        sim, k = net(X, graph).numpy(), net.kernels(p)
        states, r = F.bucket_states(*(torch.stack([X[f"{v}_{c}"] for c in H.RECHARGE_CHANNELS], 1) for v in ("rain", "ETP")),
                                    p, net.bucket_smooth)
        full = r / H.RECHARGE_SCALE * net.channel_mask[:, :F.NR, None].float()
        assert torch.allclose(full, S[:, :F.NR], atol=1e-5), "the bucket run week by week differs from the model's"
        for t0 in (900, 1500, len(weeks) - 13):
            c = net.K - 1 + t0 + 1                       # first unknown week on the padded axis
            Xf = {n: v.clone() for n, v in X.items()}
            for n in Xf:
                Xf[n][..., c:] = torch.from_numpy(mean_x[n][..., woy[c:]]).float()
            a = net(Xf, graph).numpy()
            Sm = S.clone()
            Sm[..., c:] = torch.from_numpy(mean_s[..., woy[c:]]).float()
            b = sim - (p.gain[..., None] * H.KN.causal_conv(S - Sm, k)).sum(1).numpy()
            for h in F.HORIZONS:
                for mode, want in (("bucket", a), ("mean", b)):
                    got = sim[:, t0 + h] - corr[mode, h][:, t0 + h]
                    gap = np.abs(got - want[:, t0 + h]).max()
                    assert gap < 2e-3, (t0, h, mode, gap)
    print("  largest gap below 2 mm at 3 issue weeks, 2 horizons, 2 recharge modes")


if __name__ == "__main__":
    for f in (test_last_error, test_against_model):
        f()
        print("ok", f.__name__)
