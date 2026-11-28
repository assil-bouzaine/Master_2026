"""Why Hybrid-GNN v2 tuning trials blew up (2026-11-28): a diagnostic, never a result.

    PFE_DATASET=v5 PFE_ALLOW_TRAIN=1 PFE_THREADS=1 python -m src.models.hgnn_diag --workers 24

The tuning of 2026-11-28 (``results/v5/hgnn_{A,B,C,D}_tuning``, imputed pumping "hidden") ended
12, 12, 22 and 21 of each arm's 24 trials with a validation median NSE below zero, many below
-1,000, with a training loss up to 1e6 against about 0.5 for a converged fit. Suspected cause, from
the data alone (no fit): with a long pumping kernel, the declared and the imputed parts of a
pumping stress are complementary ramps after 2012 (cov/var <= -1 for 8-13 wells per arm and
channel), and the "hidden" gradient, which sees only the declared ramp, chases an unbounded gain.
Assil chose the fix the same day (plan v3 §3.6 amended: "flat", ``hybrid_gnn.flat_imputed_pumping``).

Each case re-runs one tuning trial and seed with both modes, with the tuner's settings and
threads, and records the loss at every step and, every ``--every`` steps, the largest gain of each
channel over the wells where it is active, the largest raw deviation of the gains and of the shape
parameters, and the largest delta. Outputs ``results/<dataset>/_diag/hgnn_2026-11-28/<case>.json``,
skipped when present. The validation median NSE of the core wells is the tuner's score; no
prediction is written and nothing here is ever scored on the test period.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import time

import numpy as np
import torch

from src.config import RESULTS_DIR
from src.models import hybrid_gnn as H

OUT = RESULTS_DIR / "_diag" / "hgnn_2026-11-28"

# Trials of the tuning of 2026-11-28 (study journals in results/v5/hgnn_<arm>_tuning/study.log): the most
# negative ones of arms A and B, arm C's top three (16, 17 = the selection, 20) on the seeds re-selection
# ran, and arm D's selection (13, the control: 0.553) beside three of its blow-ups.
TRIALS = {
    ("A", 0): {"epochs": 426, "epochs_b": 165, "lr": 0.028428682479315532, "lam_shape": 0.001847979141495415,
               "r": 0.06520773196562224, "lam_delta": 0.9175959387265484},
    ("A", 5): {"epochs": 1235, "epochs_b": 273, "lr": 0.009940491954719754, "lam_shape": 0.025177736005472295,
               "r": 0.02737259039695737, "lam_delta": 0.0334260333461205},
    ("B", 0): {"epochs": 426, "epochs_b": 165, "lr": 0.028428682479315532, "lam_shape": 0.001847979141495415,
               "r": 0.06520773196562224, "lam_delta": 0.9175959387265484},
    ("C", 16): {"epochs": 313, "epochs_b": 185, "lr": 0.022738833745103427, "lam_shape": 0.0022838024718615617,
                "r": 0.11174702783455878, "lam_delta": 0.39715992519222854},
    ("C", 17): {"epochs": 305, "epochs_b": 126, "lr": 0.028921578931725887, "lam_shape": 0.009534811299174986,
                "r": 0.061003536911045014, "lam_delta": 0.6038821714882128},
    ("C", 20): {"epochs": 322, "epochs_b": 126, "lr": 0.02879822707530984, "lam_shape": 0.005373983757778694,
                "r": 0.05376354016188007, "lam_delta": 0.6849255822176596},
    ("D", 13): {"epochs": 1122, "epochs_b": 301, "lr": 0.005706421149411025, "lam_shape": 0.3690261544359959,
                "r": 0.18094483449905907, "lam_delta": 0.5579332405794266},
    ("D", 21): {"epochs": 500, "epochs_b": 73, "lr": 0.005270417206642172, "lam_shape": 0.11373474302619108,
                "r": 0.12295309834358863, "lam_delta": 0.017881251750720358},
    ("D", 23): {"epochs": 696, "epochs_b": 18, "lr": 0.007606263722777738, "lam_shape": 0.15683467332059225,
                "r": 0.15446112961977493, "lam_delta": 0.0010417139175578404},
    ("D", 10): {"epochs": 887, "epochs_b": 239, "lr": 0.011604570577820245, "lam_shape": 0.0019519519727979045,
                "r": 0.4949371718410305, "lam_delta": 0.08160051969037628},
}
# (arm, trial, seed) -> the validation median NSE the tuning recorded ("hidden").
CASES = {
    ("A", 0, 0): -170.802, ("A", 5, 0): -58.049, ("B", 0, 0): -99.763,
    ("C", 16, 0): 0.430, ("C", 16, 1): -294353.042, ("C", 16, 2): -20261573.671,
    ("C", 17, 0): 0.037, ("C", 17, 1): 0.400, ("C", 17, 2): 0.158, ("C", 20, 2): -2010419.168,
    ("D", 13, 0): 0.553, ("D", 21, 0): -23213.474, ("D", 23, 0): -7946.869, ("D", 10, 0): -34420.669,
}
MODES = ("hidden", "flat")


def case_name(arm, trial, seed, mode):
    return f"{arm}_t{trial:02d}_s{seed}_{mode}"


def snapshot(net, step, phase, loss, active):
    """Largest gain per channel (active wells only) and largest raw deviations, without RNG draws."""
    was_training = net.training
    net.eval()                              # no dropout: the snapshot draws no random number
    with torch.no_grad():
        theta, dev, eff_delta = net.raw_components()
        gain = net.parameters_physical(theta=theta).gain.abs().cpu().numpy()
        dev = dev.abs().cpu().numpy()
    net.train(was_training)
    gains = {ch: (float(gain[active[:, k], k].max()) if active[:, k].any() else None)
             for k, ch in enumerate(H.CHANNELS)}
    return {"step": step, "phase": phase, "loss": loss, "gain_absmax": gains,
            "dev_gain_absmax": float(dev[:, :H.N_CHANNELS].max()),
            "dev_shape_absmax": float(dev[:, H.N_CHANNELS:].max()),
            "delta_absmax": (None if eff_delta is None else float(eff_delta.abs().max()))}


def run_case(task):
    arm, trial, seed, mode, every = task
    path = OUT / f"{case_name(arm, trial, seed, mode)}.json"
    if path.exists():
        return path.name, "skipped"
    defaults = H.build_parser().parse_args(["--arm", arm])
    prep = H.prepare(defaults, verbose=False)
    params = dict(TRIALS[(arm, trial)])
    params["lam_gain"] = params.pop("r") * params["lam_shape"]
    active = np.asarray(prep["data"]["channel_mask"], dtype=bool)
    snaps = []

    def monitor(phase, step, loss, net):
        if step % every == 0 or not np.isfinite(loss):
            snaps.append(snapshot(net, step, phase, loss, active))

    t0 = time.time()
    net, val, n_ep, losses = H.train_seed(
        seed=seed, data=prep["data"], graph_data=prep["graph_data"], well_graph_idx=prep["well_graph_idx"],
        epochs=params["epochs"], epochs_b=params["epochs_b"], lr=params["lr"],
        weight_decay=defaults.weight_decay, lam_shape=params["lam_shape"], lam_gain=params["lam_gain"],
        lam_delta=params["lam_delta"], lam_res=defaults.lam_res, kernel_weeks=defaults.kernel_weeks,
        hidden=defaults.hidden, heads=defaults.heads, dropout=defaults.dropout, n_layers=defaults.n_layers,
        bucket_smooth=defaults.bucket_smooth, stage=prep["stage"], signs=prep["signs"],
        sign_ref=prep["sign_ref"], soft=prep["soft"], soft_stresses=prep["soft_stresses"],
        residual=prep["residual"], train_mask=prep["train_mask"], keep_wells=prep["keep_wells"],
        imputed_pumping=mode, device="cpu", verbose=False, monitor=monitor)
    final = snapshot(net, len(losses), "end", losses[-1] if losses else None, active)
    record = {"arm": arm, "trial": trial, "seed": seed, "mode": mode, "params": params,
              "tuning_value_hidden": CASES[(arm, trial, seed)], "val_median_nse": float(val),
              "epochs": int(n_ep), "seconds": round(time.time() - t0, 1), "loss": losses,
              "snapshots": snaps, "final": final}
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, allow_nan=True) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path.name, f"val {val:.3f} (tuning {CASES[(arm, trial, seed)]:.3f}), {record['seconds']} s"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--every", type=int, default=25, help="snapshot interval in optimiser steps")
    args = ap.parse_args(argv)
    H._require_train_guard()
    # The longest fits first, so the pool ends together.
    tasks = sorted(((arm, trial, seed, mode, args.every) for (arm, trial, seed) in CASES for mode in MODES),
                   key=lambda t: -(TRIALS[(t[0], t[1])]["epochs"] + TRIALS[(t[0], t[1])]["epochs_b"]))
    with mp.get_context("spawn").Pool(args.workers) as pool:
        for name, status in pool.imap_unordered(run_case, tasks):
            print(f"{name}: {status}", flush=True)


if __name__ == "__main__":
    main()
