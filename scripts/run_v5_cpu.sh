#!/usr/bin/env bash
# Prepare v5 inputs, tune or time Hybrid-GNN v2, run the twin v2 on Colab (analysis plan v3, sections 3 and 7.1).
# The default only builds inputs. Run hgnn_smoke, hgnn_tune, hgnn_diag and twin_v2[_slices|_all] on remote compute,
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

twin_v2_pool() {
  # Twin v2 (analysis plan v3 §7.1), remote only: one process per world of one cell, one thread each, at most
  # TWIN_V2_PARALLEL at once (default: every CPU); resumable (finished worlds are skipped). Each argument is one
  # job, "<run> <world> [extra arguments]". TWIN_V2_SETTINGS=<path> (results/v5: the hgnn_<arm>_tuning/best.json
  # of the tuning) is required for a real run; without it every output is marked as a pilot (code defaults).
  local job n=0 rc=0
  local jobs=${TWIN_V2_PARALLEL:-$(nproc)}
  local -a settings=() a
  if [[ -n ${TWIN_V2_SETTINGS:-} ]]; then
    settings=(--settings "$TWIN_V2_SETTINGS")
  fi
  for job in "$@"; do
    read -r -a a <<< "$job"
    if (( n >= jobs )); then
      wait -n || rc=1
      n=$((n - 1))
    fi
    PFE_ALLOW_TRAIN=1 PFE_THREADS=1 "$PY" -m src.models.twin_v2 --run "${a[0]}" --worlds "${a[1]}" \
      "${a[@]:2}" "${settings[@]}" &
    n=$((n + 1))
  done
  while (( n > 0 )); do
    wait -n || rc=1
    n=$((n - 1))
  done
  return "$rc"
}

twin_v2_base_jobs() {
  local w
  for w in $(seq "${TWIN_V2_START:-0}" "${TWIN_V2_END:-29}"); do
    echo "${TWIN_V2_RUN:-twin_v2} $w"
  done
}

twin_v2_slice_jobs() {
  # Worlds outside, slices inside: an interrupted session leaves every slice with matching worlds.
  local w s
  for w in $(seq "${TWIN_V2_SLICES_START:-0}" "${TWIN_V2_SLICES_END:-9}"); do
    for s in pi0.1 pi0.5 independent G; do
      echo "${TWIN_V2_SLICES_RUN:-twin_v2_slices} $w --slice $s"
    done
  done
}

# ---- R4 (docs/v5_runs.md): Hybrid-GNN v2 real-data fits ----------------------------------------------------
# Locked until Gate R3 (docs/gate_r3_checklist.md) and Assil's scope decision: P5_CONFIRMED=1. P5_DRYRUN=1 prints every
# command (bash printf %q, one per line) instead of running it: scripts/p4_queue.py reads them (PFE_DATASET=v5) and
# runs the fits in parallel. Each arm runs with its own tuned settings (plan v3 §3 point 7; E, F and the ladder use D's).
p5_command() {
  if [[ ${P5_DRYRUN:-0} == 1 ]]; then
    printf '%q' "$1"
    shift
    printf ' %q' "$@"
    printf '\n'
  else
    PFE_ALLOW_TRAIN=1 "$@"
  fi
}

p5_tuned() {
  # The CLI flags of arm $1's tuned settings (${P5_SETTINGS:-results/v5}/hgnn_<arm>_tuning/best.json), one per line.
  "$PY" - "$1" "${P5_SETTINGS:-results/v5}" <<'PY'
import json
import sys
from pathlib import Path

best = json.loads((Path(sys.argv[2]) / f"hgnn_{sys.argv[1]}_tuning" / "best.json").read_text(encoding="utf-8"))
if best.get("config", {}).get("imputed_pumping", "flat") != "flat" or best.get("arm") != sys.argv[1]:
    sys.exit(f"best.json of arm {sys.argv[1]} is not a tuning of the amended model (plan v3 §9 item 1)")
config = best["config"]
for flag, key in (("--epochs", "epochs"), ("--epochs-b", "epochs_b"), ("--lr", "lr"), ("--lam-shape", "lam_shape"),
                  ("--lam-gain", "lam_gain"), ("--lam-delta", "lam_delta")):
    print(flag)
    print(repr(config[key]))
PY
}

p5_load_tuned() {
  # p5_load_tuned VAR ARM: the tuned flags of ARM into the array VAR; fails (never falls back to defaults).
  local -n out=$1
  local text
  text=$(p5_tuned "$2") || { echo "no tuned settings for arm $2" >&2; return 1; }
  mapfile -t out <<< "$text"
  (( ${#out[@]} == 12 )) || { echo "tuned settings of arm $2: ${#out[@]} values, expected 12" >&2; return 1; }
}

p5_regimes() {
  # p5_regimes NAME REGIMES RECONSTRUCTION ARGS...: REGIMES r1 (R1), r1r2 (R1 + the five folds and their assembly)
  # or all (+ R3 f25, f50 and the refit, whose epochs are the tuned ones: no R1 dependency).
  local name=$1 regimes=$2 reconstruction=$3 fold rc=0
  shift 3
  local -a seeds
  read -r -a seeds <<< "${P5_SEEDS:-0 1 2 3 4 5 6 7 8 9}"
  local -a fit=("$PY" -m src.models.hybrid_gnn --pumping-reconstruction "$reconstruction" --seeds "${seeds[@]}" "$@")
  p5_command "${fit[@]}" --regime R1 --run "$name" || rc=1
  if [[ $regimes != r1 ]]; then
    for fold in 0 1 2 3 4; do
      p5_command "${fit[@]}" --regime R2 --fold "$fold" --run "${name}_lwo" || rc=1
    done
    p5_command "$PY" -c 'import sys; from src.models.regimes import assemble_lwo; from src.models.hybrid_gnn import SD_FLOOR; assemble_lwo(sys.argv[1], seeds=list(map(int, sys.argv[2:])), sd_floor=SD_FLOOR)' \
      "${name}_lwo" "${seeds[@]}" || rc=1
  fi
  if [[ $regimes == all ]]; then
    p5_command "${fit[@]}" --regime R3_f25 --run "${name}_f25" || rc=1
    p5_command "${fit[@]}" --regime R3_f50 --run "${name}_f50" || rc=1
    p5_command "${fit[@]}" --regime refit --run "${name}_refit" || rc=1
  fi
  return "$rc"
}

p5_step() (
  # Runs one R4 block in this shell (P5_DRYRUN=1: prints its commands). The blocks are defined once Assil has
  # chosen the scope (docs/v5_runs.md §6); until then only the framework exists.
  if [[ ${P5_CONFIRMED:-0} != 1 ]]; then
    echo "R4 is locked until Gate R3 and Assil's scope decision (docs/v5_runs.md)"
    return 0
  fi
  local block=$1
  local -a tuned_c tuned_d
  case $block in
    p5_M2)    # RQ1 structure, D vs C (plan v3 §5): recon. 1 in every regime; recon. 2 and 3 in R1 (lean plan)
      p5_load_tuned tuned_c C || return 1
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_M2_C_r1 all 1 --arm C "${tuned_c[@]}" || return 1
      p5_regimes p5_M2_D_r1 all 1 --arm D "${tuned_d[@]}" || return 1
      local recon
      for recon in 2 3; do
        p5_regimes "p5_M2_C_r$recon" r1 "$recon" --arm C "${tuned_c[@]}" || return 1
        p5_regimes "p5_M2_D_r$recon" r1 "$recon" --arm D "${tuned_d[@]}" || return 1
      done
      ;;
    *) echo "unknown R4 block $block"; return 1 ;;
  esac
)

failed=()
if [[ -n ${STATUS_FILE:-} ]]; then
  : > "$STATUS_FILE" || exit 1
fi
for step in $STEPS; do
  if [[ ${P5_DRYRUN:-0} == 1 && $step != p5_* ]]; then
    # A dry run must never start a fit: only the R4 blocks print their commands.
    echo "P5_DRYRUN=1 accepts only p5_ steps, not $step" >&2
    exit 1
  fi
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
    twin_v2) mapfile -t twin_jobs < <(twin_v2_base_jobs); twin_v2_pool "${twin_jobs[@]}" ;;
    twin_v2_slices) mapfile -t twin_jobs < <(twin_v2_slice_jobs); twin_v2_pool "${twin_jobs[@]}" ;;
    # The base cell first (Gate R3), then the slices, in one pool: no CPU idles between the two.
    twin_v2_all) mapfile -t twin_jobs < <(twin_v2_base_jobs; twin_v2_slice_jobs); twin_v2_pool "${twin_jobs[@]}" ;;
    p5_*) p5_step "$step" ;;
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
