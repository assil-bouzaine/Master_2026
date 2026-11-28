#!/usr/bin/env bash
# Prepare v5 inputs, tune or time Hybrid-GNN v2, run the twin v2 on Colab (analysis plan v3, sections 3 and 7.1).
# The default only builds inputs. Run hgnn_smoke, hgnn_tune, hgnn_diag, twin_v2 and twin_v2_slices on remote compute,
# never the laptop.
set -u
cd "$(dirname "$0")/.."
export PFE_DATASET=v5 PYTHONIOENCODING=utf-8
# CPU fits only. A Colab TPU runtime ships the torch_tpu plugin; torch loads it on import and
# torch.manual_seed then seeds the TPU too, which one process at a time may hold. Disable
# the plugin so CPU fits can run together without trying to claim the TPU.
export TORCH_DEVICE_BACKEND_AUTOLOAD=0
PY=${PY:-.venv/bin/python}
mkdir -p results/v5
STEPS=${STEPS:-"prepare_check"}

hgnn_smoke() {
  local arm threads started rc=0
  local epochs=${HGNN_EPOCHS:-5} epochs_b=${HGNN_EPOCHS_B:-3}
  threads=${PFE_THREADS:-$(nproc)}
  nproc || return 1
  "$PY" -c 'import torch, torch_geometric; print("torch", torch.__version__, "torch_geometric", torch_geometric.__version__)' || return 1
  for arm in C D; do
    started=$(date +%s)
    PFE_ALLOW_TRAIN=1 PFE_NO_SCORE=1 PFE_THREADS=$threads "$PY" -m src.models.hybrid_gnn \
      --arm "$arm" --stage B --epochs "$epochs" --epochs-b "$epochs_b" --seeds 0 \
      --run "_smoke/hgnn_$arm" || rc=1
    echo "hgnn_smoke arm $arm: $(( $(date +%s) - started )) s for $((epochs + epochs_b)) epochs"
  done
  started=$(date +%s)
  PFE_ALLOW_TRAIN=1 PFE_NO_SCORE=1 PFE_THREADS=1 "$PY" -m src.models.hybrid_gnn \
    --arm D --stage B --epochs "$epochs" --epochs-b "$epochs_b" --seeds 0 \
    --run _smoke/hgnn_D_1thread || rc=1
  echo "hgnn_smoke arm D (1 thread): $(( $(date +%s) - started )) s for $((epochs + epochs_b)) epochs"
  return "$rc"
}

hgnn_tune() {
  # Remote only: single-thread fits run side by side, and each main arm gets its own budget.
  local arm pid rc=0
  local -a pids=() arms=()
  for arm in ${HGNN_TUNE_ARMS:-A B C D}; do
    PFE_ALLOW_TRAIN=1 PFE_THREADS=1 "$PY" -m src.models.tune_hgnn \
      --arm "$arm" --workers "${HGNN_TUNE_WORKERS:-6}" &
    pids+=("$!")
    arms+=("$arm")
  done
  for pid in "${!pids[@]}"; do
    if wait "${pids[$pid]}"; then
      echo "hgnn_tune arm ${arms[$pid]}: passed"
    else
      echo "hgnn_tune arm ${arms[$pid]}: failed"
      rc=1
    fi
  done
  return "$rc"
}

twin_v2_cells() {
  # Twin v2 (analysis plan v3 §7.1), remote only: one process per world, one thread each, at most
  # TWIN_V2_PARALLEL at once (default: every CPU); resumable (finished worlds are skipped).
  # Arguments: run name, first world, last world, then extra arguments (--slices). TWIN_V2_SETTINGS=<path>
  # (results/v5: the hgnn_<arm>_tuning/best.json of the tuning) is required for a real run; without
  # it every output is marked as a pilot (code defaults).
  local run=$1 first=$2 last=$3 w n=0 rc=0
  shift 3
  local -a extra=("$@")
  if [[ -n ${TWIN_V2_SETTINGS:-} ]]; then
    extra+=(--settings "$TWIN_V2_SETTINGS")
  fi
  local jobs=${TWIN_V2_PARALLEL:-$(nproc)}
  for w in $(seq "$first" "$last"); do
    if (( n >= jobs )); then
      wait -n || rc=1
      n=$((n - 1))
    fi
    PFE_ALLOW_TRAIN=1 PFE_THREADS=1 "$PY" -m src.models.twin_v2 --run "$run" --worlds "$w" "${extra[@]}" &
    n=$((n + 1))
  done
  while (( n > 0 )); do
    wait -n || rc=1
    n=$((n - 1))
  done
  return "$rc"
}

failed=()
if [[ -n ${STATUS_FILE:-} ]]; then
  : > "$STATUS_FILE" || exit 1
fi
for step in $STEPS; do
  echo "== $step"
  started=$(date +%s)
  case $step in
    prepare_check)
      "$PY" - <<'PY'
from src.models import hybrid_gnn

for arm in ("A", "B", "C", "D"):
    prep = hybrid_gnn.prepare(hybrid_gnn.build_parser().parse_args(["--arm", arm]))
    print(f"arm {arm}: pumping_record_start={prep['routed']['pumping_record_start']}", flush=True)
PY
      ;;
    hgnn_smoke) hgnn_smoke ;;
    hgnn_tune) hgnn_tune ;;
    hgnn_diag) PFE_ALLOW_TRAIN=1 PFE_THREADS=1 "$PY" -m src.models.hgnn_diag --workers "${HGNN_DIAG_WORKERS:-$(nproc)}" ;;
    twin_v2) twin_v2_cells "${TWIN_V2_RUN:-twin_v2}" "${TWIN_V2_START:-0}" "${TWIN_V2_END:-29}" ;;
    twin_v2_slices) twin_v2_cells "${TWIN_V2_RUN:-twin_v2_slices}" "${TWIN_V2_SLICES_START:-0}" \
                      "${TWIN_V2_SLICES_END:-9}" --slices ;;
    *) echo "unknown step $step"; false ;;
  esac || {
    echo "!! step $step failed, continuing"
    failed+=("$step")
    if [[ -n ${STATUS_FILE:-} ]]; then
      printf '%s\n' "$step" >> "$STATUS_FILE" || exit 1
    fi
  }
  echo "== $step: $(( $(date +%s) - started )) s"
done
if (( ${#failed[@]} )); then
  echo "== failed steps: ${failed[*]}"
  exit 1
fi
exit 0
