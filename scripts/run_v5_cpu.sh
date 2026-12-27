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

twin_v2_run() {
  # Twin v2 (analysis plan v3 §7.1), remote only: one Python process loads the inputs once and forks one child per
  # (cell, world), at most TWIN_V2_PARALLEL at once (default: every CPU), one thread each; resumable (finished worlds
  # are skipped). Separate processes each loading the inputs (~2 GB apiece) ran a 47 GB runtime out of memory on
  # 2026-12-03. TWIN_V2_SETTINGS=<path> (results/v5: the hgnn_<arm>_tuning/best.json of the tuning) is required for a
  # real run; without it every output is marked as a pilot (code defaults). Arguments: the twin's own options.
  local -a settings=()
  if [[ -n ${TWIN_V2_SETTINGS:-} ]]; then
    settings=(--settings "$TWIN_V2_SETTINGS")
  fi
  PFE_ALLOW_TRAIN=1 PFE_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    "$PY" -m src.models.twin_v2 "$@" --pool "${TWIN_V2_PARALLEL:-$(nproc)}" "${settings[@]}"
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
  read -r -a seeds <<< "${P5_BLOCK_SEEDS:-${P5_SEEDS:-0 1 2 3 4 5 6 7 8 9}}"
  local -a fit=("$PY" -m src.models.hybrid_gnn --pumping-reconstruction "$reconstruction" --seeds "${seeds[@]}" "$@")
  # r2: the five folds only (R1 made by an earlier command of the same block)
  if [[ $regimes != r2 ]]; then
    p5_command "${fit[@]}" --regime R1 --run "$name" || rc=1
  fi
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

p5_soft_choice() {
  # The RQ2 soft strength chosen by v4's rule on the R1 validation runs of p5_M4a (plan v3 §9 item 4).
  "$PY" - <<'PY'
import json
import sys
from pathlib import Path

path = Path("results/v5/p5_M4_choice.json")
if not path.exists():
    sys.exit("p5_M4b needs the soft strength chosen after p5_M4a (step p5_M4_select writes results/v5/p5_M4_choice.json)")
print(json.loads(path.read_text(encoding="utf-8"))["chosen"])
PY
}

p5_step() (
  # Runs one R4 block (P5_DRYRUN=1: prints its commands). The lean matrix of docs/v5_runs.md (plan v3 §9 item 4):
  # M1, M2, M4a, M4b on Colab (primary families); K_ref, M3, M5, M6, L on Kaggle CPU (their own references).
  if [[ ${P5_CONFIRMED:-0} != 1 ]]; then
    echo "R4 is locked until Gate R3 and Assil's scope decision (docs/v5_runs.md)"
    return 0
  fi
  local block=$1 recon lam d best
  local -a tuned_a tuned_b tuned_c tuned_d soft_grid none_flags
  read -r -a soft_grid <<< "${P5_SOFT_GRID:-1 10 100}"
  none_flags=(--signs none --sign-ref gate3)
  case $block in
    p5_M1)    # RQ1 facts, B vs A: recon. 1 in every regime; recon. 2 and 3 in R1
      p5_load_tuned tuned_a A || return 1
      p5_load_tuned tuned_b B || return 1
      p5_regimes p5_M1_A_r1 all 1 --arm A "${tuned_a[@]}" || return 1
      p5_regimes p5_M1_B_r1 all 1 --arm B "${tuned_b[@]}" || return 1
      for recon in 2 3; do
        p5_regimes "p5_M1_A_r$recon" r1 "$recon" --arm A "${tuned_a[@]}" || return 1
        p5_regimes "p5_M1_B_r$recon" r1 "$recon" --arm B "${tuned_b[@]}" || return 1
      done
      ;;
    p5_M2)    # RQ1 structure, D vs C: recon. 1 in every regime; recon. 2 and 3 in R1
      p5_load_tuned tuned_c C || return 1
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_M2_C_r1 all 1 --arm C "${tuned_c[@]}" || return 1
      p5_regimes p5_M2_D_r1 all 1 --arm D "${tuned_d[@]}" || return 1
      for recon in 2 3; do
        p5_regimes "p5_M2_C_r$recon" r1 "$recon" --arm C "${tuned_c[@]}" || return 1
        p5_regimes "p5_M2_D_r$recon" r1 "$recon" --arm D "${tuned_d[@]}" || return 1
      done
      ;;
    p5_M4a)   # RQ2, first phase: none and the soft strengths in R1 (the hard side is M2's D)
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_M4_D_none_r1 r1 1 --arm D "${tuned_d[@]}" "${none_flags[@]}" || return 1
      for lam in "${soft_grid[@]}"; do
        p5_regimes "p5_M4_D_soft${lam}_r1" r1 1 --arm D "${tuned_d[@]}" "${none_flags[@]}" --soft "$lam" || return 1
      done
      ;;
    p5_M4b)   # RQ2, second phase: none and the chosen soft strength in R2; recon. 2 and 3 in R1
      p5_load_tuned tuned_d D || return 1
      best=$(p5_soft_choice) || return 1
      p5_regimes p5_M4_D_none_r1 r1r2 1 --arm D "${tuned_d[@]}" "${none_flags[@]}" || return 1
      p5_regimes "p5_M4_D_soft${best}_r1" r1r2 1 --arm D "${tuned_d[@]}" "${none_flags[@]}" --soft "$best" || return 1
      for recon in 2 3; do
        p5_regimes "p5_M4_D_none_r$recon" r1 "$recon" --arm D "${tuned_d[@]}" "${none_flags[@]}" || return 1
        p5_regimes "p5_M4_D_soft${best}_r$recon" r1 "$recon" --arm D "${tuned_d[@]}" "${none_flags[@]}" \
          --soft "$best" || return 1
      done
      ;;
    p5_K_ref) # Kaggle's own references for M3, M5, M6 and the ladder: D and C in R1 (no contrast crosses machines)
      p5_load_tuned tuned_c C || return 1
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_K_C_r1 r1 1 --arm C "${tuned_c[@]}" || return 1
      p5_regimes p5_K_D_r1 r1 1 --arm D "${tuned_d[@]}" || return 1
      ;;
    p5_M3)    # Is D's gain semantic, local or dense? Control graphs with D's settings, R1, 5 seeds per graph
      p5_load_tuned tuned_d D || return 1
      for d in 0 1 2 3 4; do
        P5_BLOCK_SEEDS="0 1 2 3 4" p5_regimes "p5_M3_Edeg${d}_r1" r1 1 --arm "E_degree:$d" "${tuned_d[@]}" || return 1
        P5_BLOCK_SEEDS="0 1 2 3 4" p5_regimes "p5_M3_Edist${d}_r1" r1 1 --arm "E_distance:$d" "${tuned_d[@]}" || return 1
        P5_BLOCK_SEEDS="0 1 2 3 4" p5_regimes "p5_M3_Frand${d}_r1" r1 1 --arm "F_random:$d" "${tuned_d[@]}" || return 1
      done
      P5_BLOCK_SEEDS="0 1 2 3 4" p5_regimes p5_M3_Fcomp_r1 r1 1 --arm F_complete "${tuned_d[@]}" || return 1
      ;;
    p5_M5)    # Pump-link policies: C and D with the confident-only and all-links exports, R1
      p5_load_tuned tuned_c C || return 1
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_M5_C_conf_r1 r1 1 --arm C --policy confident-only "${tuned_c[@]}" || return 1
      p5_regimes p5_M5_D_conf_r1 r1 1 --arm D --policy confident-only "${tuned_d[@]}" || return 1
      p5_regimes p5_M5_C_all_r1 r1 1 --arm C --policy all-links "${tuned_c[@]}" || return 1
      p5_regimes p5_M5_D_all_r1 r1 1 --arm D --policy all-links "${tuned_d[@]}" || return 1
      ;;
    p5_M6)    # Sensitivity rows on D, R1: Gate 3's free canal sign, the CQ15 irrigated share, the bounded residual
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_M6_D_canalfree_r1 r1 1 --arm D "${tuned_d[@]}" --canal-sign free || return 1
      p5_regimes p5_M6_D_irrig_r1 r1 1 --arm D "${tuned_d[@]}" --irrigated-share || return 1
      p5_regimes p5_M6_D_residual_r1 r1 1 --arm D "${tuned_d[@]}" --residual bounded || return 1
      ;;
    p5_S1)    # Post hoc (plan v3 §9 item 12, Assil 2026-12-17): D, R1, every channel at its physical sign (river and
      # canal non-decreasing too); compared with p5_M2_D_r1 on the same machine type (Colab high-mem AMD EPYC 7B12)
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_S1_D_structure_r1 r1 1 --arm D "${tuned_d[@]}" --signs structure || return 1
      ;;
    p5_G)     # Data-quality sensitivity (docs/data_audit_2026-12-22.md): v5's settings refitted on dataset v5c. R1 of
      # C, D, D without signs, A, B; then leave-wells-out of C and D. Reconstruction 1. Kaggle, --dataset v5c only.
      p5_load_tuned tuned_a A || return 1
      p5_load_tuned tuned_b B || return 1
      p5_load_tuned tuned_c C || return 1
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_G_C_r1 r1 1 --arm C "${tuned_c[@]}" || return 1
      p5_regimes p5_G_D_r1 r1 1 --arm D "${tuned_d[@]}" || return 1
      p5_regimes p5_G_D_none_r1 r1 1 --arm D "${tuned_d[@]}" "${none_flags[@]}" || return 1
      p5_regimes p5_G_B_r1 r1 1 --arm B "${tuned_b[@]}" || return 1
      p5_regimes p5_G_A_r1 r1 1 --arm A "${tuned_a[@]}" || return 1
      p5_regimes p5_G_C_r1 r2 1 --arm C "${tuned_c[@]}" || return 1
      p5_regimes p5_G_D_r1 r2 1 --arm D "${tuned_d[@]}" || return 1
      ;;
    p5_H)     # Land cover inside the recharge (plan v3 §9 item 18), dataset v5c: arm D with the outcrops' own cover and with a
      # shuffled cover (seed s = draw s), R1 and leave-wells-out; compared with p5_G_D_r1. Kaggle, --dataset v5c only.
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_H_D_cover_r1 r1 1 --arm D "${tuned_d[@]}" --land-cover own || return 1
      p5_regimes p5_H_D_shuffled_r1 r1 1 --arm D "${tuned_d[@]}" --land-cover shuffled || return 1
      p5_regimes p5_H_D_cover_r1 r2 1 --arm D "${tuned_d[@]}" --land-cover own || return 1
      p5_regimes p5_H_D_shuffled_r1 r2 1 --arm D "${tuned_d[@]}" --land-cover shuffled || return 1
      ;;
    p5_I)     # The final arms (plan v3 §9 item 18, land cover kept): arm C (R1, leave-wells-out) and D without sign rules (R1), both
      # with land cover, read against p5_H_D_cover_r1. Kaggle, --dataset v5c only.
      p5_load_tuned tuned_c C || return 1
      p5_load_tuned tuned_d D || return 1
      p5_regimes p5_I_C_cover_r1 r1 1 --arm C "${tuned_c[@]}" --land-cover own || return 1
      p5_regimes p5_I_D_none_cover_r1 r1 1 --arm D "${tuned_d[@]}" "${none_flags[@]}" --land-cover own || return 1
      p5_regimes p5_I_C_cover_r1 r2 1 --arm C "${tuned_c[@]}" --land-cover own || return 1
      ;;
    p5_L)     # The ablation ladder (plan v3 §4, §9 item 3), R1, arm D's edges; rung 6 = p5_K_D_r1, rung 7 = M6's residual
      p5_load_tuned tuned_d D || return 1
      local lam_shape
      lam_shape=$("$PY" -c 'import sys; f = sys.argv[1:]; print(f[f.index("--lam-shape") + 1])' "${tuned_d[@]}") || return 1
      local -a seeds
      read -r -a seeds <<< "${P5_SEEDS:-0 1 2 3 4 5 6 7 8 9}"
      # rung 1: v4's response model with its frozen protocol on v5 data, pumping before its record unknown
      p5_command "$PY" -m src.models.response --arm D --mode pooled --lam 0.01 --recharge linear --conv fft \
        --signs gate3 --pre-record mean --seeds "${seeds[@]}" --run p5_L1_r1 || return 1
      local -a v4like=(--encoder none --imputed-pumping asis --lam-gain "$lam_shape")
      p5_regimes p5_L2_r1 r1 1 --arm D "${tuned_d[@]}" "${v4like[@]}" --recharge-channels local --canal-series plain \
        --recharge-model linear --kernels single || return 1
      p5_regimes p5_L3_r1 r1 1 --arm D "${tuned_d[@]}" "${v4like[@]}" --recharge-model linear --kernels single || return 1
      p5_regimes p5_L4_r1 r1 1 --arm D "${tuned_d[@]}" "${v4like[@]}" || return 1
      p5_regimes p5_L5_r1 r1 1 --arm D "${tuned_d[@]}" --encoder none || return 1
      ;;
    *) echo "unknown R4 block $block"; return 1 ;;
  esac
)

failed=()
if [[ -n ${STATUS_FILE:-} ]]; then
  : > "$STATUS_FILE" || exit 1
fi
for step in $STEPS; do
  if [[ ${P5_DRYRUN:-0} == 1 && ( $step != p5_* || $step == p5_queue || $step == p5_queue2 || $step == p5_M4_select ) ]]; then
    # A dry run must never start a fit: only the R4 blocks print their commands.
    echo "P5_DRYRUN=1 accepts only R4 blocks (p5_ steps other than p5_queue, p5_queue2 and p5_M4_select), not $step" >&2
    exit 1
  fi
  echo "== $step"
  started=$(date +%s)
  case $step in
    # R4.1 baselines, remote compute only. The non-p5 dry-run guard above applies here too.
    naive) "$PY" -m src.models.naive ;;
    lgbm_final) "$PY" -m src.models.lgbm --no-clim --final-only ;;
    lgbm_regimes) "$PY" -m src.models.lgbm --no-clim --regimes lwo f25 f50 ;;
    pastas_trainobs) "$PY" -m src.models.pastas_baseline --variant pastas_seasonal_canal \
                      --starts 0 1 2 3 4 5 6 7 8 9 --train-obs --workers "${JOBS:-2}" ;;
    pastas_reference) "$PY" -m src.analysis.pastas_stability --reference-only ;;
    # The LSTM with its frozen settings (lstm_tuning/best.json, no search): the five final seeds, then leave-wells-out.
    # On v5 it ran on a GPU (scripts/run_gpu.sh); on v5c every fit runs on Kaggle's CPU (docs/final_plan.md, Phase 1).
    lstm_final) "$PY" -m src.models.tune --model lstm --final-only ;;
    lstm_lwo) "$PY" -m src.models.regimes --model lstm --only lwo ;;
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
    twin_v2) twin_v2_run --run "${TWIN_V2_RUN:-twin_v2}" --worlds "${TWIN_V2_START:-0}-${TWIN_V2_END:-29}" ;;
    twin_v2_slices) twin_v2_run --run "${TWIN_V2_SLICES_RUN:-twin_v2_slices}" --slices \
                      --worlds "${TWIN_V2_SLICES_START:-0}-${TWIN_V2_SLICES_END:-9}" ;;
    # The base cell first (Gate R3), then the slices, in one pool: no CPU idles between the two.
    twin_v2_all) twin_v2_run --run "${TWIN_V2_RUN:-twin_v2}" --worlds "${TWIN_V2_START:-0}-${TWIN_V2_END:-29}" \
                   --add-slices "${TWIN_V2_SLICES_RUN:-twin_v2_slices}" \
                   --slice-worlds "${TWIN_V2_SLICES_START:-0}-${TWIN_V2_SLICES_END:-9}" ;;
    p5_queue)
      # The R4 blocks named in P5_QUEUE_STEPS, run in parallel by the fit queue (one thread per fit).
      if [[ ${P5_CONFIRMED:-0} != 1 ]]; then
        echo "R4 is locked until Gate R3 and Assil's scope decision (docs/v5_runs.md)"
      else
        PFE_ALLOW_TRAIN=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 $PY -m scripts.p4_queue run           --steps "${P5_QUEUE_STEPS:?P5_QUEUE_STEPS names the R4 blocks}" --jobs "${P5_PARALLEL:-4}"           ${P5_SHARD:+--shard "$P5_SHARD"}
      fi ;;
    p5_queue2)
      # A second queue in the same session (P5_QUEUE2_STEPS), for blocks that need an earlier step's output: p5_M4b
      # after p5_M4_select, on the same runtime as M2's hard side, without a second runtime or a state upload.
      if [[ ${P5_CONFIRMED:-0} != 1 ]]; then
        echo "R4 is locked until Gate R3 and Assil's scope decision (docs/v5_runs.md)"
      else
        PFE_ALLOW_TRAIN=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 $PY -m scripts.p4_queue run           --steps "${P5_QUEUE2_STEPS:?P5_QUEUE2_STEPS names the R4 blocks of the second queue}" --jobs "${P5_PARALLEL:-4}"           ${P5_SHARD:+--shard "$P5_SHARD"}
      fi ;;
    p5_M4_select)
      PFE_DATASET=v5 $PY -m src.analysis.rq2_soft_select ;;
    replay_check)
      # Gate R4 criterion 3 on the machine type that made the checkpoints (plan v3 §9 item 9: within 1e-5 m there,
      # 1e-4 m on another CPU). Inference only: every saved seed is rebuilt from config.json and seed_<k>.pt and
      # compared with its saved predictions; nothing is fitted or written into a run folder. REPLAY_RUNS names the
      # runs (default: every p5_ run restored on this runtime); the CSV lands in results/v5/_diag/replay_check/,
      # which the v5 pulls import. A seed outside the tolerance makes the step fail (exit 1), as on the laptop.
      mkdir -p results/v5/_diag/replay_check
      OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 "$PY" -m scripts.replay_check_v5 ${REPLAY_RUNS:-} \
        --tol "${REPLAY_TOL:-1e-5}" --workers "${REPLAY_WORKERS:-$(nproc)}" \
        --out "results/v5/_diag/replay_check/replay_check_v5_${REPLAY_TAG:-$(hostname)}.csv" ;;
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
