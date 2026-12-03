"""Where the black box's GPU time goes (2026-11-28): a timing diagnostic, never a result.

    PFE_DATASET=v5 PFE_ALLOW_TRAIN=1 python -m src.models.hstgnn_profile

Analysis plan v3 §9 item 2: the Hetero-STGNN tuning took 50 and 22 minutes for its first two trials on a Colab
L4 (GPU at 100 %), about 35 h and 80 units for arms C and D, so Assil stopped it until a cheaper set-up is found.
This times a few optimiser steps of ``hetero_stgnn``'s training loop (the same forward, loss, clipping and
AdamW step as ``train_seed``) for arms C and D at the heaviest and a typical setting, in variants:

- ``base``: as the uncropped fp32 checkpointed loop runs;
- ``crop``: the weeks before the first needed week minus (receptive field - 1) dropped (``hetero_stgnn.first_needed_week``).
  The TCN is causal with a finite receptive field and every other layer acts week by week, so the predictions
  of every scored week are unchanged (checked here at initialisation via ``hetero_stgnn.predict_seed``:
  ``crop_max_abs_diff``); v5 starts its inputs in 1990, its first training week is in 2005;
- ``bf16``: forward and loss under ``hetero_stgnn``'s ``amp="bf16"`` (sparse graph product stays float32;
  changes the numerics, reported with the loss after the timed steps beside fp32's);
- ``nockpt``: ``tcn_chunk=0`` (no node chunking or gradient checkpointing; faster if memory allows; any
  out-of-memory error or other ``RuntimeError`` is recorded under ``error`` and the profile continues).

Writes ``results/<dataset>/_diag/hstgnn_profile/<gpu>.json``: seconds per step (after warm-up), peak memory,
and the checks above. No validation or test score is computed.
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import torch

from src.config import RESULTS_DIR
from src.models import hetero_stgnn as S
from src.models.hetero_stgnn import first_needed_week

OUT = RESULTS_DIR / "_diag" / "hstgnn_profile"
SETTINGS = {"heavy": {"hidden": 64, "receptive_field": 156}, "typical": {"hidden": 32, "receptive_field": 104}}
VARIANTS = {
    "base": dict(crop=False, amp=False, ckpt=True),
    "crop": dict(crop=True, amp=False, ckpt=True),
    "crop_bf16": dict(crop=True, amp=True, ckpt=True),
    "crop_nockpt": dict(crop=True, amp=False, ckpt=False),
    "crop_bf16_nockpt": dict(crop=True, amp=True, ckpt=False),
}


def build_net(prep, setting, ckpt, dev, seed=0):
    torch.manual_seed(seed)
    dims = {nt: int(a.shape[-1]) for nt, a in prep["data"]["x_dyn"].items()}
    chunk = S.TCN_NODE_CHUNK if ckpt else 0
    return S.HeteroSTGNN.from_heterodata(
        prep["graph_data"],
        dynamic_dims=dims,
        well_graph_idx=prep["well_graph_idx"],
        hidden=setting["hidden"],
        receptive_field=setting["receptive_field"],
        dropout=0.1,
        chunk_size=chunk,
    ).to(dev)


def time_variant(prep, setting, variant, dev, warmup, steps):
    start = first_needed_week(prep["data"], setting["receptive_field"])[0] if variant["crop"] else 0
    x_dyn = S._to_device_dict(S._crop_x_dyn(prep["data"]["x_dyn"], start), dev)
    z_np, wgt_np = S._training_loss_arrays(prep["data"], prep["train_mask"], prep["keep_wells"], start=start)
    z, wgt = torch.from_numpy(z_np).to(dev), torch.from_numpy(wgt_np).to(dev)
    gd = prep["graph_data"].to(dev)
    net = build_net(prep, setting, variant["ckpt"], dev)
    opt = torch.optim.AdamW(S._optimiser_groups(net, 1e-4), lr=3e-3)
    amp_mode = "bf16" if variant["amp"] else "none"
    net.train()
    torch.cuda.reset_peak_memory_stats(dev)
    times, losses = [], []
    for i in range(warmup + steps):
        torch.cuda.synchronize(dev)
        t0 = time.perf_counter()
        loss_val = S._train_step(net, opt, x_dyn, gd, z, wgt, device=dev, amp=amp_mode)
        torch.cuda.synchronize(dev)
        if i >= warmup:
            times.append(time.perf_counter() - t0)
        losses.append(loss_val)
    return {
        "s_per_step": float(np.median(times)),
        "weeks": int(z.shape[1]),
        "crop_start": int(start),
        "peak_gb": round(torch.cuda.max_memory_allocated(dev) / 1e9, 2),
        "loss_last": losses[-1],
        "loss_first": losses[0],
    }


def crop_exactness(prep, setting, dev):
    """Max |difference| on the needed weeks between full and cropped inputs, at initialisation (eval mode)."""
    _, first = first_needed_week(prep["data"], setting["receptive_field"])
    net = build_net(prep, setting, True, dev)
    y_full = S.predict_seed(net, prep["data"], prep["graph_data"], device=dev, crop_weeks=False)[:, first:]
    y_crop = S.predict_seed(net, prep["data"], prep["graph_data"], device=dev, crop_weeks=True)[:, first:]
    return float(np.abs(y_full - y_crop).max())


def _resolve_settings(requested: list[str]) -> list[str]:
    names = []
    for item in requested:
        for s in (list(SETTINGS) if item == "both" else [item]):
            if s not in names:
                names.append(s)
    return names


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--arms", nargs="+", default=["C", "D"])
    ap.add_argument(
        "--settings",
        nargs="+",
        choices=[*SETTINGS, "both"],
        default=list(SETTINGS),
        help="settings to time: heavy, typical, or both (default: both)",
    )
    ap.add_argument("--warmup", type=int, default=3)
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--grid", nargs="*", default=None, metavar="VARIANT",
                    help="after the settings, time every (hidden, receptive field) pair of the tuner's search space "
                         "(HIDDEN_CHOICES x RECEPTIVE_FIELD_CHOICES) with these variants (default when given empty: crop), "
                         "for the first of --arms: the cost model of a whole tuning budget")
    return ap


def time_grid(arm, variants, dev, warmup, steps, record, path):
    """Seconds per step over the tuner's whole (hidden, receptive field) grid, for a cost estimate."""
    for hidden in S.HIDDEN_CHOICES:
        for rf in S.RECEPTIVE_FIELD_CHOICES:
            setting = {"hidden": int(hidden), "receptive_field": int(rf)}
            prep = S.prepare(S.build_parser().parse_args(
                ["--arm", arm, "--hidden", str(hidden), "--receptive-field", str(rf)]), verbose=False)
            for vname in variants:
                entry = {"arm": arm, "setting": f"grid_h{hidden}_rf{rf}", **setting, "variant": vname,
                         **VARIANTS[vname], "grid": True}
                try:
                    entry |= time_variant(prep, setting, VARIANTS[vname], dev, warmup, steps)
                except torch.cuda.OutOfMemoryError as exc:
                    entry["oom"] = True
                    entry["error"] = f"{type(exc).__name__}: {exc}"
                except RuntimeError as exc:
                    entry["error"] = f"{type(exc).__name__}: {exc}"
                torch.cuda.empty_cache()
                record["runs"].append(entry)
                msg = (f"error ({entry['error']})" if "error" in entry else
                       f"{entry['s_per_step']:.3f} s/step, {entry['weeks']} weeks, peak {entry['peak_gb']} GB")
                print(f"grid arm {arm} hidden {hidden} rf {rf} {vname}: {msg}", flush=True)
                path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")


def main(argv=None):
    args = build_parser().parse_args(argv)
    S._require_train_guard()
    if not torch.cuda.is_available():
        raise SystemExit("hstgnn_profile times GPU steps: no CUDA device")
    dev = torch.device("cuda")
    gpu = torch.cuda.get_device_name(dev)
    selected_settings = _resolve_settings(args.settings)
    record = {"gpu": gpu, "torch": torch.__version__, "warmup": args.warmup, "steps": args.steps, "runs": []}
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{gpu.replace(' ', '_')}.json"
    for arm in args.arms:
        for sname in selected_settings:
            setting = SETTINGS[sname]
            argv_s = [
                "--arm", arm,
                "--hidden", str(setting["hidden"]),
                "--receptive-field", str(setting["receptive_field"]),
            ]
            prep = S.prepare(S.build_parser().parse_args(argv_s), verbose=False)
            diff = crop_exactness(prep, setting, dev)
            print(f"arm {arm} {sname}: crop max |diff| on the needed weeks {diff:.2e}", flush=True)
            for vname, variant in VARIANTS.items():
                entry = {
                    "arm": arm,
                    "setting": sname,
                    **setting,
                    "variant": vname,
                    **variant,
                    "crop_max_abs_diff": diff,
                }
                try:
                    entry |= time_variant(prep, setting, variant, dev, args.warmup, args.steps)
                except torch.cuda.OutOfMemoryError as exc:
                    entry["oom"] = True
                    entry["error"] = f"{type(exc).__name__}: {exc}"
                except RuntimeError as exc:
                    entry["error"] = f"{type(exc).__name__}: {exc}"
                torch.cuda.empty_cache()
                record["runs"].append(entry)
                if "error" in entry:
                    msg = f"error ({entry['error']})"
                else:
                    msg = (
                        f"{entry['s_per_step']:.3f} s/step, {entry['weeks']} weeks, peak {entry['peak_gb']} GB, "
                        f"loss {entry['loss_first']:.4f} -> {entry['loss_last']:.4f}"
                    )
                print(f"arm {arm} {sname} {vname}: {msg}", flush=True)
                path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    if args.grid is not None:
        variants = args.grid or ["crop"]
        unknown = sorted(set(variants) - set(VARIANTS))
        if unknown:
            raise SystemExit(f"--grid: unknown variants {unknown}; choose from {sorted(VARIANTS)}")
        time_grid(args.arms[0], variants, dev, args.warmup, args.steps, record, path)


if __name__ == "__main__":
    main()
