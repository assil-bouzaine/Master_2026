"""Why the detached imputed pumping blew the Hybrid-GNN v2 tuning up: a data-only check (no fit).

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m src.analysis.detached_pumping_check A C D

Analysis plan v3 §9 item 1 (2026-11-28). In the "hidden" mode of §3.6 (the design of 2026-11-26), the
training gradient of a pumping gain g, for one well, channel and kernel, sees only the declared part D of the
convolved stress: the imputed part I and every week before the well's first declared week are detached.
Gradient descent then seeks the g at which the residual is orthogonal to the centred declared regressor,
    g* = sum w (y - o)(D - Dbar) / sum w (D - Dbar)(D - Dbar + I - Ibar),
over the loss weeks after the first declared week, with centres over all training weeks. When
cov(D, I) / var(D) <= -1 the denominator is <= 0: no finite target, or one of the wrong sign. This prints,
per arm, channel and kernel (raw kernel parameters -2, 0, +2 = short, mid, long memory), how many active
wells have the ratio <= -1 and in (-1, -0.8], and the imputed share of the stress. Inputs: the v5 export
and dataset through ``hybrid_gnn.prepare`` (no training, no fitted parameter).
"""
import sys
import numpy as np
import pandas as pd
import torch

from src.models import hybrid_gnn as H
from src.models import kernels as KN

arms = sys.argv[1:] or ["A", "C", "D"]
kern_raw = {"mid": 0.0, "short": -2.0, "long": 2.0}
for arm in arms:
    prep = H.prepare(H.build_parser().parse_args(["--arm", arm]), verbose=False)
    data = prep["data"]
    X, head = data["X"], data["head"]
    N, T = head.shape
    K = next(iter(X.values())).shape[1] - T + 1
    train_mask, keep = prep["train_mask"], prep["keep_wells"]
    time_mask = train_mask[np.argmax(keep)]
    obs_c = np.isfinite(head) & time_mask[None, :]
    obs_l = np.isfinite(head) & train_mask & keep[:, None]
    rel = np.asarray(pd.DatetimeIndex(data["weeks"]) >= pd.Timestamp(H.RELIABLE_PUMPING_FROM))
    rel_full = np.concatenate([np.zeros(K - 1, bool), rel])
    cmask = np.asarray(data["channel_mask"])
    for ch in H.PUMPING_CHANNELS:
        name = H.NON_RECHARGE_INPUT[ch]
        S = np.asarray(X[name], dtype=np.float64)
        decl = np.asarray(X[H.DECLARED_INPUT[ch]], dtype=np.float64) * rel_full[None, :]
        imp = S - decl
        active = cmask[:, H.CHANNELS.index(ch)].astype(bool)
        seen = (np.cumsum(decl != 0, axis=1) > 0)[:, K - 1:]
        share_imp = np.abs(imp).sum() / max(np.abs(S).sum(), 1e-12)
        for kname, r in kern_raw.items():
            raw = torch.full((N, 1, 5), r, dtype=torch.float64)
            k = KN.mixture_weights(*KN.raw_to_kernel_params(raw), K=K)          # (N, 1, K)
            D = KN.causal_conv(torch.from_numpy(decl)[:, None], k, method="fft")[:, 0].numpy()
            I = KN.causal_conv(torch.from_numpy(imp)[:, None], k, method="fft")[:, 0].numpy()
            ratios = []
            for i in np.flatnonzero(active):
                c = obs_c[i]
                if c.sum() == 0:
                    continue
                Dc = D[i] - D[i, c].mean()
                Ic = I[i] - I[i, c].mean()
                w = obs_l[i] & seen[i]
                var = (Dc[w] ** 2).sum()
                if var <= 0:
                    continue
                ratios.append((Dc[w] * Ic[w]).sum() / var)
            ratios = np.array(ratios)
            if ratios.size == 0:
                print(f"arm {arm} {ch:22s} kernel {kname:5s}: no active well with declared variance")
                continue
            print(f"arm {arm} {ch:22s} kernel {kname:5s}: active {active.sum():2d}, with var {ratios.size:2d}, "
                  f"ratio <= -1: {(ratios <= -1).sum():2d}, in (-1,-0.8]: {((ratios > -1) & (ratios <= -0.8)).sum():2d}, "
                  f"median {np.median(ratios):+.2f}, min {ratios.min():+.2f}; imputed share of |stress| {share_imp:.2f}")
