#!/usr/bin/env bash
# Start a Colab CLI job when its runtime becomes available, then watch it (2026-12-07: the TPU v5e1 answered
# HTTP 503, no capacity, at R4's launch). Every INTERVAL seconds, at most TRIES times: `colab_cli up`; once a
# session is up, `colab_cli push-cpu` (or push-gpu) with the given arguments, then the watcher
# (scripts/colab_watch.sh), which pulls every WATCH_INTERVAL seconds and stops the session after the final pull.
# Start it detached and keep the laptop awake:
#   systemd-run --user --unit=colab-launch-NAME systemd-inhibit --what=sleep:idle:handle-lid-switch \
#     --why="Colab job NAME" bash scripts/colab_launch_retry.sh NAME RUNTIME CPU_MODEL INTERVAL TRIES WATCH_H \
#     push-cpu --dataset v5 --steps ... --env ...
# CPU_MODEL "-" accepts any CPU model; WATCH_INTERVAL (seconds, default 900) sets the watcher's pull interval.
# Log: results/_colab_cli/NAME/launch.log.
set -u
name=${1:?session name}; runtime=${2:?runtime}; model=${3:?cpu model or -}; interval=${4:?seconds}
tries=${5:?tries}; watch_h=${6:?watcher hours}; push=${7:?push-cpu or push-gpu}
shift 7
cd "$(dirname "$0")/.." || exit 1
py=.venv/bin/python; stage=results/_colab_cli/$name; log=$stage/launch.log
mkdir -p "$stage"
export PYTHONIOENCODING=utf-8
say() { echo "$(date -u +%FT%TZ) $*" >> "$log"; }
up_args=(up "$name" --runtime "$runtime")
[[ $model != - ]] && up_args+=(--require-cpu-model "$model")
say "launching $name on $runtime (cpu model: $model), every ${interval}s, at most $tries tries"
for (( i = 1; i <= tries; i++ )); do
  if $py -m scripts.colab_cli "${up_args[@]}" >> "$log" 2>&1; then
    say "up after $i tries; pushing"
    if $py -m scripts.colab_cli "$push" "$name" "$@" >> "$log" 2>&1; then
      say "push done; handing over to the watcher"
      exec bash scripts/colab_watch.sh "$name" "${WATCH_INTERVAL:-900}" "$watch_h"
    fi
    # A failed push (e.g. an upload that timed out four times) started nothing: release the session and try again
    # (2026-12-07: 77 MB uploads fail now and then).
    say "push failed: stopping $name (nothing was started); counts as try $i"
    $py -m scripts.colab_cli stop "$name" --force >> "$log" 2>&1
    say "stop exit $?"
    (( i < tries )) && sleep "$interval"
    continue
  fi
  say "try $i: no session"
  (( i < tries )) && sleep "$interval"
done
say "gave up after $tries tries"
exit 1
