#!/usr/bin/env bash
# Run the slow baselines on a GPU machine (Camber JupyterLab node, Colab, Kaggle).
# Resumable: finished seeds / wells are saved, re-running continues where it stopped.
#   cd <bundle folder> && nohup bash scripts/run_gpu.sh > results/gpu_run.log 2>&1 &
#
# Keeps the machine's own CUDA PyTorch: our exact pins (everything except torch) are
# installed --no-deps, so pip never replaces torch (a ~2 GB download), into a venv with
# --system-site-packages (it sees the system torch) or, with PIN_TARGET=<folder> (Kaggle),
# into that folder, placed first on PYTHONPATH.
# The venv lives on local disk (/tmp), not in the project folder: on Camber the
# project folder is the synced Stash and must not receive hundreds of MB of packages.
set -uo pipefail   # no -e: one failed step must not stop the sweep
VENV=${VENV:-/tmp/venv_gpu}
cd "$(dirname "$0")/.."
mkdir -p results
echo "== $(date -u) start on $(hostname)"
python3 -c "import torch; print('system torch', torch.__version__, '| CUDA available:', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else '')"
# (re)install the pins every start: fast when already satisfied, repairs a broken install
# (SKIP_PIP=1: the pins are known to be ready, e.g. two sweeps started in parallel)
EXCL='^(torch|nvidia-|triton)'
# if the system torch was built for numpy 1.x, keep the system numpy
if python3 -c "import numpy, sys; sys.exit(0 if numpy.__version__.startswith('1.') else 1)"; then
  EXCL='^(torch|nvidia-|triton|numpy==)'
  echo "system numpy is 1.x: keeping it"
fi
if [ -n "${PIN_TARGET:-}" ]; then
  # Kaggle's Python 3.13 image: a venv there has no pip and does not see the image's
  # packages, so the pins go to a folder placed before them on PYTHONPATH instead
  [ -n "${SKIP_PIP:-}" ] || {
    mkdir -p "$PIN_TARGET"
    grep -v -E "$EXCL" requirements.txt > "$PIN_TARGET.req.txt"
    python3 -m pip install -q --no-deps --upgrade --target "$PIN_TARGET" -r "$PIN_TARGET.req.txt" \
      || echo "!! pinned packages not installed"
  }
  export PYTHONPATH="$PIN_TARGET${PYTHONPATH:+:$PYTHONPATH}"
  PY=${PY:-python3}
else
  if [ ! -x "$VENV/bin/python" ]; then
    python3 -m venv --system-site-packages "$VENV"
  fi
  [ -n "${SKIP_PIP:-}" ] || {
    grep -v -E "$EXCL" requirements.txt > "$VENV/req_gpu.txt"
    "$VENV/bin/python" -m pip install -q --upgrade pip
    "$VENV/bin/python" -m pip install -q --no-deps -r "$VENV/req_gpu.txt"
  }
  PY=${PY:-"$VENV/bin/python"}
  # Some images ship torchaudio/torchvision built for another torch; transformers
  # imports them if present and crashes. Shadow them with versions matching the
  # system torch (installed --no-deps into the venv; torch itself is untouched).
  TV=$(python3 -c "import torch; print(torch.__version__.split('+')[0])")
  TMINOR=$(echo "$TV" | cut -d. -f2)
  if ! $PY -c "import torchaudio" 2>/dev/null; then
    echo "torchaudio broken or missing: installing torchaudio==$TV in the venv"
    $PY -m pip install -q --no-deps "torchaudio==$TV" || true
  fi
  if ! $PY -c "import torchvision" 2>/dev/null; then
    echo "torchvision broken or missing: installing torchvision==0.$((TMINOR + 15)).0 in the venv"
    $PY -m pip install -q --no-deps "torchvision==0.$((TMINOR + 15)).0" || true
  fi
fi
$PY -c "import torch, pandas, numpy, optuna; print('run with: torch', torch.__version__, 'cuda', torch.cuda.is_available(), '| pandas', pandas.__version__, '| numpy', numpy.__version__, '| optuna', optuna.__version__)"
export PYTHONIOENCODING=utf-8
export PFE_DATASET=${PFE_DATASET:-v3}
echo "dataset: $PFE_DATASET"
# Uploaded folders are read-only for Camber jobs: write to a fresh results folder and copy
# the cached feature panel into it (docs/gpu_howto.md).
if [ -n "${PFE_RESULTS:-}" ] && [ ! -f "$PFE_RESULTS/_cache/panel.parquet" ]; then
  mkdir -p "$PFE_RESULTS/_cache"
  cp results/"$PFE_DATASET"/_cache/panel*.parquet "$PFE_RESULTS/_cache/"
  # their identity records, where bundled (features.check_panel_cache verifies the cache against the dataset)
  for f in results/"$PFE_DATASET"/_cache/panel*.json; do [ -f "$f" ] && cp "$f" "$PFE_RESULTS/_cache/"; done
fi
# Bring bundled tuning choices and the final seeds' refit epoch records next to the results.
# Keep files that are already there, including records from a resumed run.
if [ -n "${PFE_RESULTS:-}" ]; then
  for f in results/"$PFE_DATASET"/*_tuning/best.json results/"$PFE_DATASET"/*_tuned/best.json \
           results/"$PFE_DATASET"/*_tuned/seed_*.json; do
    [ -f "$f" ] || continue
    t="$PFE_RESULTS/${f#results/$PFE_DATASET/}"
    [ -f "$t" ] || { mkdir -p "$(dirname "$t")"; cp -n "$f" "$t"; }
  done
fi
# v3 default sweep (docs/analysis_plan.md): default models for comparability, equal-budget
# tuning (24 Optuna trials) of every neural model, the RQ1 regimes of the tuned models, and
# the three Chronos-2 variants. Every step is resumable.
STEPS=${STEPS:-"lstm stgnn taccari chronos2 chronos2_xl chronos2_ft tune:lstm tune:stgnn tune:taccari regimes:lstm regimes:stgnn regimes:taccari tune:ealstm regimes:ealstm"}
for s in $STEPS; do
  echo "== $(date -u) step $s"
  case $s in
    setup)       ;;                                           # venv and pins only
    stgnn)       $PY -m src.models.stgnn ;;                   # distance-graph ST-GNN, 5 seeds
    taccari)     $PY -m src.models.taccari ;;                 # Taccari-graph ST-GNN, 5 seeds
    taccari_D|taccari_ctl)                                   # Gate 3 point 21, R1, 5 default seeds
      # taccari_D: the black box on arm D's edges. taccari_ctl: the same tuned model on its own
      # distance edges, fitted in the same session, so D vs distance is a same-machine contrast
      # (analysis plan §14 item 18: one machine type per contrast; the taccari_tuned final ran on
      # a T4 in October). Use the same four tuning flags as src.models.regimes, from the bundled
      # selection.
      if [[ $s == taccari_D ]]; then edges=D run=taccari_D; else edges=distance run=taccari_tuned_ctl; fi
      python3 -c '
import json
import os
import sys
from pathlib import Path

python, best, edges, run = sys.argv[1:]
params = json.loads(Path(best).read_text())["params"]
cmd = [python, "-m", "src.models.taccari", "--edges", edges, "--run", run]
for name in ("lookback", "hidden", "dropout", "lr"):
    cmd.extend(["--" + name, str(params[name])])
os.execvp(python, cmd)
' "$PY" "results/$PFE_DATASET/taccari_tuning/best.json" "$edges" "$run"
      ;;
    lstm)        $PY -m src.models.lstm ;;                    # default LSTM, 5 seeds
    ealstm)      $PY -m src.models.lstm --arch ealstm --run ealstm ;;
    chronos2)    $PY -m src.models.chronos2 ;;                # zero-shot
    chronos2_xl) $PY -m src.models.chronos2 --mode xl ;;      # zero-shot, cross-learning
    chronos2_ft) $PY -m src.models.chronos2 --mode ft ;;      # fine-tuned on train
    tune_lstm)   $PY -m src.models.tune_lstm --trials 24 ;;   # v2 tuner (kept for v2 reruns)
    tune:*)      $PY -m src.models.tune --model "${s#tune:}" --trials 24 ;;
    final:*)     $PY -m src.models.tune --model "${s#final:}" --final-only ;;   # v4: v3 choice
    regimes:*:*) m=${s#regimes:}                               # one regime: regimes:<model>:<lwo|f25|f50|refit>
                 $PY -m src.models.regimes --model "${m%%:*}" --only "${m#*:}" ;;
    regimes:*)   $PY -m src.models.regimes --model "${s#regimes:}" ;;
    align:*)     # R2.3: align:<fuzzy|retrieval|llm>, several in one job (STEPS="align:fuzzy align:retrieval
                 # align:llm"); output alignment/<ALIGN_TARGET>_<matcher>; install only in this GPU session.
                 # bitsandbytes (an OntoAligner dependency, needed only by its 8-bit LLM loader, which align_match
                 # does not use) is removed: once imported, its Adam/Adagrad clash with torch's in the optimizer
                 # registry pykeen builds when OntoAligner is imported (Colab, 2026-11-27: RegistrationNameConflict).
                 m=${s#align:}
                 $PY -m pip install -q ontoaligner==1.9.4 && $PY -m pip uninstall -y -q bitsandbytes \
                   && $PY -m src.kg.align_match run --matcher "$m" \
                   --target "${ALIGN_TARGET:-hcat}" \
                   --out "${PFE_RESULTS:-results/$PFE_DATASET}/alignment/${ALIGN_TARGET:-hcat}_$m" ;;
    align)       # R2.3: install only in this GPU session, never in the laptop environment.
                 align_args=(
                   -m src.kg.align_match run
                   --matcher "${ALIGN_MATCHER:?set ALIGN_MATCHER}"
                   --target "${ALIGN_TARGET:-hcat}"
                   --out "${PFE_RESULTS:-results/$PFE_DATASET}/alignment/${ALIGN_RUN:?set ALIGN_RUN}"
                 )
                 $PY -m pip install ontoaligner==1.9.4 && $PY -m pip uninstall -y -q bitsandbytes \
                   && $PY "${align_args[@]}" ;;       # bitsandbytes: see align:* above
    extract)     extract_args=(
                   -m src.kg.extract_llm run
                   --track "${EXTRACT_TRACK:-2}"
                   --model "${EXTRACT_MODEL:?set EXTRACT_MODEL}"
                   --split "${EXTRACT_SPLIT:-dev}"
                   --out "${PFE_RESULTS:-results/$PFE_DATASET}/extraction/${EXTRACT_RUN:?set EXTRACT_RUN}"
                 )
                 [ -n "${EXTRACT_REVISION:-}" ] && extract_args+=(--revision "$EXTRACT_REVISION")
                 [ -n "${EXTRACT_DTYPE:-}" ] && extract_args+=(--dtype "$EXTRACT_DTYPE")
                 [ -n "${EXTRACT_MAX_NEW_TOKENS:-}" ] && extract_args+=(--max-new-tokens "$EXTRACT_MAX_NEW_TOKENS")
                 [ -n "${EXTRACT_TEMPLATE_KWARGS:-}" ] && extract_args+=(--chat-template-kwargs "$EXTRACT_TEMPLATE_KWARGS")
                 $PY "${extract_args[@]}" ;;
    hstgnn_tune:*)
                 # R3.2 (plan v3 §6): equal-budget validation-only tuning of Hetero-STGNN (C or D).
                 # HSTGNN_AMP selects mixed precision (none or bf16, default none); crop and chunk keep tuner defaults.
                 hstgnn_amp=${HSTGNN_AMP:-none}
                 case "$hstgnn_amp" in
                   none|bf16)
                     # torch_geometric starts with "torch" so EXCL above skips it; install --no-deps if absent.
                     $PY -c "import torch_geometric" 2>/dev/null || {
                       if [ -n "${PIN_TARGET:-}" ]; then
                         $PY -m pip install -q --no-deps --target "$PIN_TARGET" torch_geometric==2.8.1
                       else
                         $PY -m pip install -q --no-deps torch_geometric==2.8.1
                       fi
                     }
                     PFE_ALLOW_TRAIN=1 $PY -m src.models.tune_hstgnn \
                       --arm "${s#hstgnn_tune:}" --trials "${HSTGNN_TRIALS:-24}" \
                       --policy "${HSTGNN_POLICY:-main}" --amp "$hstgnn_amp"
                     ;;
                   *)
                     echo "Invalid HSTGNN_AMP=$hstgnn_amp for $s (allowed: none, bf16)" >&2
                     false
                     ;;
                 esac ;;
    hstgnn_profile)
                 # Plan v3 §9 item 2: seconds per step of the black box in variants (crop, bf16, no
                 # checkpointing); a timing diagnostic, never a result (src/models/hstgnn_profile.py).
                 $PY -c "import torch_geometric" 2>/dev/null || {
                   if [ -n "${PIN_TARGET:-}" ]; then
                     $PY -m pip install -q --no-deps --target "$PIN_TARGET" torch_geometric==2.8.1
                   else
                     $PY -m pip install -q --no-deps torch_geometric==2.8.1
                   fi
                 }
                 # HSTGNN_PROFILE_ARGS: extra options, e.g. "--grid crop" for the cost model of a tuning budget.
                 PFE_ALLOW_TRAIN=1 $PY -m src.models.hstgnn_profile ${HSTGNN_PROFILE_ARGS:-} ;;
    hstgnn:*)    # R3.2 (plan v3 §6): hstgnn:<arm>[:<regime>], seeds from HSTGNN_SEEDS or HSTGNN_N_SEEDS (default 10).
                 $PY -c "import torch_geometric" 2>/dev/null || {
                   if [ -n "${PIN_TARGET:-}" ]; then
                     $PY -m pip install -q --no-deps --target "$PIN_TARGET" torch_geometric==2.8.1
                   else
                     $PY -m pip install -q --no-deps torch_geometric==2.8.1
                   fi
                 }
                 PFE_ALLOW_TRAIN=1 python3 -c '
import json
import os
import subprocess
import sys
from pathlib import Path

python, spec, dataset = sys.argv[1:]
results_root = Path(os.environ.get("PFE_RESULTS") or f"results/{dataset}")
policy = os.environ.get("HSTGNN_POLICY", "main")
regime_aliases = {
    "R1": "R1", "R2": "R2", "lwo": "R2",
    "R3_f25": "R3_f25", "f25": "R3_f25",
    "R3_f50": "R3_f50", "f50": "R3_f50",
    "refit": "refit",
}
parts = spec.split(":")
if len(parts) >= 2 and parts[-1] in regime_aliases:
    arm = ":".join(parts[:-1])
    regime = regime_aliases[parts[-1]]
else:
    arm = spec
    regime = "R1"

tune_arm = "C" if arm == "C" else "D"
best_candidates = [
    results_root / f"hstgnn_{tune_arm}_tuning" / "best.json",
    Path(f"results/{dataset}") / f"hstgnn_{tune_arm}_tuning" / "best.json",
]
best_path = next((p for p in best_candidates if p.is_file()), None)
if best_path is None:
    raise SystemExit(f"Missing tuning selection for arm {tune_arm}: checked {best_candidates}")
best_data = json.loads(best_path.read_text(encoding="utf-8"))
params = best_data["params"]
required_cfg = ("crop_weeks", "amp", "tcn_chunk")
config = best_data.get("config")
if not isinstance(config, dict):
    req_str = ", ".join(required_cfg)
    raise SystemExit(f"{best_path}: missing config section (required keys: {req_str})")
missing_cfg = [k for k in required_cfg if k not in config or config[k] is None]
if missing_cfg:
    miss_str = ", ".join(missing_cfg)
    raise SystemExit(f"{best_path}: config is missing required key(s): {miss_str}")
crop_weeks = config["crop_weeks"]
amp = config["amp"]
tcn_chunk = config["tcn_chunk"]
if not isinstance(crop_weeks, bool):
    raise SystemExit(f"{best_path}: config.crop_weeks must be a boolean, got {crop_weeks!r}")
if amp not in ("none", "bf16"):
    raise SystemExit(f"{best_path}: config.amp must be none or bf16, got {amp!r}")
if isinstance(tcn_chunk, bool) or not isinstance(tcn_chunk, int) or tcn_chunk < 0:
    raise SystemExit(f"{best_path}: config.tcn_chunk must be an integer >= 0, got {tcn_chunk!r}")
amp_env = os.environ.get("HSTGNN_AMP", "").strip()
if amp_env and amp_env != amp:
    raise SystemExit(
        f"HSTGNN_AMP={amp_env!r} disagrees with tuning precision amp={amp!r} in {best_path}; "
        "final fits must use the tuning precision"
    )

seeds_env = os.environ.get("HSTGNN_SEEDS", "").strip()
if seeds_env:
    seeds = [str(int(tok)) for tok in seeds_env.split()]
else:
    n_seeds = int(os.environ.get("HSTGNN_N_SEEDS", "10"))
    seeds = [str(i) for i in range(n_seeds)]

slug = arm.replace(":", "_")
suffix = {"R1": "", "R2": "_lwo", "R3_f25": "_f25", "R3_f50": "_f50", "refit": "_refit"}[regime]
run = f"hstgnn_{slug}{suffix}"

base_cmd = [
    python, "-m", "src.models.hetero_stgnn",
    "--arm", arm, "--policy", policy, "--regime", regime, "--run", run,
    "--hidden", str(params["hidden"]),
    "--receptive-field", str(params["receptive_field"]),
    "--lr", str(params["lr"]),
    "--weight-decay", str(params["weight_decay"]),
    "--dropout", str(params["dropout"]),
    "--epochs", str(params["epochs"]),
    "--crop-weeks" if crop_weeks else "--no-crop-weeks",
    "--amp", amp,
    "--tcn-chunk", str(tcn_chunk),
    "--seeds", *seeds,
]
if regime == "R2":
    for fold in range(5):
        subprocess.run(base_cmd + ["--fold", str(fold)], check=True)
    subprocess.run(
        [python, "-c",
         "import sys; from src.models.hetero_stgnn import assemble_lwo; "
         "assemble_lwo(sys.argv[1], [int(s) for s in sys.argv[2:]])",
         run, *seeds],
        check=True,
    )
else:
    subprocess.run(base_cmd, check=True)
' "$PY" "${s#hstgnn:}" "$PFE_DATASET" ;;
    r5_xai_bb)   # R5.3 (plan v3 §9 item 11): black-box half of Gate R5's explanation benchmark on GPU.
                 # torch_geometric starts with "torch", so EXCL skips its pin; captum is pinned in requirements.txt and installed
                 # here only if the runtime still lacks it.
                 $PY -c "import torch_geometric" 2>/dev/null || {
                   if [ -n "${PIN_TARGET:-}" ]; then
                     $PY -m pip install -q --no-deps --target "$PIN_TARGET" torch_geometric==2.8.1
                   else
                     $PY -m pip install -q --no-deps torch_geometric==2.8.1
                   fi
                 }
                 $PY -c "import captum" 2>/dev/null || {
                   if [ -n "${PIN_TARGET:-}" ]; then
                     $PY -m pip install -q --no-deps --target "$PIN_TARGET" captum==0.9.0
                   else
                     $PY -m pip install -q --no-deps captum==0.9.0
                   fi
                 }
                 $PY -m src.explain.r5_xai blackbox --window both --allow-test-period --device cuda ;;
    *)           echo "unknown step $s" ;;
  esac || echo "!! step $s failed, continuing"
done
echo "== $(date -u) done"
