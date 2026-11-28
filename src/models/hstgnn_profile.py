"""Where the black box's GPU time goes (2026-11-28): a timing diagnostic, never a result.

    PFE_DATASET=v5 PFE_ALLOW_TRAIN=1 python -m src.models.hstgnn_profile

Analysis plan v3 §9 item 2: the Hetero-STGNN tuning took 50 and 22 minutes for its first two trials on a Colab
L4 (GPU at 100 %), about 35 h and 80 units for arms C and D, so Assil stopped it until a cheaper set-up is found.
This times a few optimiser steps of ``hetero_stgnn``'s training loop (the same forward, loss, clipping and
AdamW step as ``train_seed``) for arms C and D at the heaviest and a typical setting, in variants:

- ``base``: as ``train_seed`` runs today;
- ``crop``: the weeks before the first training week minus (receptive field - 1) dropped. The TCN is causal
  with a finite receptive field and every other layer acts week by week, so the predictions of every scored
  week are unchanged (checked here at initialisation: ``crop_max_abs_diff``); v5 starts its inputs in 1990,
  its first training week is in 2005;
- ``bf16``: forward and loss under ``torch.autocast(bfloat16)`` (changes the numerics: reported with the loss
  after the timed steps beside fp32's);
- ``nockpt``: no gradient checkpointing of the facility chunks (faster if the memory allows; an
  out-of-memory error is recorded, not raised).

Writes ``results/<dataset>/_diag/hstgnn_profile/<gpu>.json``: seconds per step (after warm-up), peak memory,
and the checks above. No validation or test score is computed.
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import torch
from torch import nn

from src.config import RESULTS_DIR
from src.models import hetero_stgnn as S

OUT = RESULTS_DIR / "_diag" / "hstgnn_profile"
SETTINGS = {"heavy": {"hidden": 64, "receptive_field": 156}, "typical": {"hidden": 32, "receptive_field": 104}}
VARIANTS = {
    "base": dict(crop=False, amp=False, ckpt=True),
    "crop": dict(crop=True, amp=False, ckpt=True),
    "crop_bf16": dict(crop=True, amp=True, ckpt=True),
    "crop_nockpt": dict(crop=True, amp=False, ckpt=False),
    "crop_bf16_nockpt": dict(crop=True, amp=True, ckpt=False),
}


def first_needed_week(prep, receptive_field):
    """Index of the first week any scored or trained output needs, minus the receptive field."""
    data = prep["data"]
    used = np.isfinite(data["head"]) & np.isin(data["split"], ("train", "validation", "test"))
    first = int(np.flatnonzero(used.any(axis=0))[0])
    return max(0, first - (int(receptive_field) - 1)), first


def loss_arrays(prep, start):
    data = prep["data"]
    head, mu, sd = data["head"][:, start:], data["mu"][:, start:], data["sd"][:, start:]
    sd_safe = np.maximum(sd, S.SD_FLOOR)
    train = np.asarray(prep["train_mask"], dtype=bool)[:, start:]
    obs = np.isfinite(head) & train & np.asarray(prep["keep_wells"], dtype=bool)[:, None]
    ph = data.get("placeholder_mask")
    if ph is not None:
        obs &= ~np.asarray(ph, dtype=bool)[:, start:]
    z = np.where(obs, (head - mu) / sd_safe, 0.0).astype(np.float32)
    counts = obs.sum(axis=1, keepdims=True)
    wgt = (obs / np.maximum(counts, 1) / max(int((counts > 0).sum()), 1)).astype(np.float32)
    return z, wgt


def build_net(prep, setting, ckpt, dev, seed=0):
    torch.manual_seed(seed)
    dims = {nt: int(a.shape[-1]) for nt, a in prep["data"]["x_dyn"].items()}
    chunk = S.TCN_NODE_CHUNK if ckpt else 10 ** 9
    return S.HeteroSTGNN.from_heterodata(prep["graph_data"], dynamic_dims=dims,
                                         well_graph_idx=prep["well_graph_idx"], hidden=setting["hidden"],
                                         receptive_field=setting["receptive_field"], dropout=0.1,
                                         chunk_size=chunk).to(dev)


def time_variant(prep, setting, variant, dev, warmup, steps):
    start = first_needed_week(prep, setting["receptive_field"])[0] if variant["crop"] else 0
    x_dyn = {nt: torch.from_numpy(np.ascontiguousarray(a[:, start:])).to(dev)
             for nt, a in prep["data"]["x_dyn"].items()}
    z, wgt = (torch.from_numpy(a).to(dev) for a in loss_arrays(prep, start))
    gd = prep["graph_data"].to(dev)
    net = build_net(prep, setting, variant["ckpt"], dev)
    opt = torch.optim.AdamW(S._optimiser_groups(net, 1e-4), lr=3e-3)
    net.train()
    torch.cuda.reset_peak_memory_stats(dev)
    times, losses = [], []
    for i in range(warmup + steps):
        torch.cuda.synchronize(dev)
        t0 = time.perf_counter()
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=variant["amp"]):
            y_hat = net(x_dyn, gd)
            loss = (wgt * (y_hat.float() - z) ** 2).sum()
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        torch.cuda.synchronize(dev)
        if i >= warmup:
            times.append(time.perf_counter() - t0)
        losses.append(float(loss.detach().cpu()))
    return {"s_per_step": float(np.median(times)), "weeks": int(z.shape[1]), "crop_start": int(start),
            "peak_gb": round(torch.cuda.max_memory_allocated(dev) / 1e9, 2), "loss_last": losses[-1],
            "loss_first": losses[0]}


def crop_exactness(prep, setting, dev):
    """Max |difference| on the needed weeks between full and cropped inputs, at initialisation (eval mode)."""
    start, first = first_needed_week(prep, setting["receptive_field"])
    net = build_net(prep, setting, True, dev)
    net.eval()
    gd = prep["graph_data"].to(dev)
    full = {nt: torch.from_numpy(a).to(dev) for nt, a in prep["data"]["x_dyn"].items()}
    crop = {nt: torch.from_numpy(np.ascontiguousarray(a[:, start:])).to(dev) for nt, a in prep["data"]["x_dyn"].items()}
    with torch.no_grad():
        y_full = net(full, gd)[:, first:]
        y_crop = net(crop, gd)[:, first - start:]
    return float((y_full - y_crop).abs().max())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--arms", nargs="+", default=["C", "D"])
    ap.add_argument("--warmup", type=int, default=3)
    ap.add_argument("--steps", type=int, default=8)
    args = ap.parse_args(argv)
    S._require_train_guard()
    if not torch.cuda.is_available():
        raise SystemExit("hstgnn_profile times GPU steps: no CUDA device")
    dev = torch.device("cuda")
    gpu = torch.cuda.get_device_name(dev)
    record = {"gpu": gpu, "torch": torch.__version__, "warmup": args.warmup, "steps": args.steps, "runs": []}
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{gpu.replace(' ', '_')}.json"
    for arm in args.arms:
        for sname, setting in SETTINGS.items():
            argv_s = ["--arm", arm, "--hidden", str(setting["hidden"]),
                      "--receptive-field", str(setting["receptive_field"])]
            prep = S.prepare(S.build_parser().parse_args(argv_s), verbose=False)
            diff = crop_exactness(prep, setting, dev)
            print(f"arm {arm} {sname}: crop max |diff| on the needed weeks {diff:.2e}", flush=True)
            for vname, variant in VARIANTS.items():
                entry = {"arm": arm, "setting": sname, **setting, "variant": vname, **variant,
                         "crop_max_abs_diff": diff}
                try:
                    entry |= time_variant(prep, setting, variant, dev, args.warmup, args.steps)
                except torch.cuda.OutOfMemoryError:
                    entry["oom"] = True
                torch.cuda.empty_cache()
                record["runs"].append(entry)
                print(f"arm {arm} {sname} {vname}: " + (
                    "out of memory" if entry.get("oom") else
                    f"{entry['s_per_step']:.3f} s/step, {entry['weeks']} weeks, peak {entry['peak_gb']} GB, "
                    f"loss {entry['loss_first']:.4f} -> {entry['loss_last']:.4f}"), flush=True)
                path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
