#!/usr/bin/env bash
# Watch a Colab CLI job independently of any Claude session (2026-12-05: twin v2 finished on
# 2026-12-03 but was never pulled; the runtime was deleted with its results).
# Every INTERVAL seconds: pull (an interim pull keeps a local copy of what is finished; a pull after
# the dispatcher has ended is final and ends the launcher's keep-alive). After a final pull: stop the
# session and exit. After MAX_H hours: one last pull, then a forced stop (no runtime bills forever).
# Start it detached and keep the laptop awake:
#   systemd-run --user --unit=colab-watch-NAME systemd-inhibit --what=sleep:idle \
#     --why="Colab job NAME" bash scripts/colab_watch.sh NAME
set -u
name=${1:?session name}; interval=${2:-900}; max_h=${3:-10}
cd "$(dirname "$0")/.." || exit 1
py=.venv/bin/python; stage=results/_colab_cli/$name; log=$stage/watch.log
export PYTHONIOENCODING=utf-8
say() { echo "$(date -u +%FT%TZ) $*" >> "$log"; }
final() { $py -c "import json,sys; sys.exit(0 if json.load(open('$stage/job.json')).get('pull_after_exit') else 1)"; }
deadline=$(( $(date +%s) + max_h * 3600 ))
say "watching $name every ${interval}s, at most ${max_h} h"
while :; do
  sleep "$interval"
  # Snapshots while the job runs leave out the per-seed contributions (rebuilt by replay, ~65 % of an R4 run's
  # bytes); the final pull after the job has ended takes everything (colab_cli pull --interim-exclude).
  $py -m scripts.colab_cli pull "$name" --interim-exclude 'contrib_seed_*.parquet' >> "$log" 2>&1
  say "pull exit $?"
  if final; then
    say "final pull done, stopping $name"
    $py -m scripts.colab_cli stop "$name" >> "$log" 2>&1; say "stop exit $?"
    exit 0
  fi
  if (( $(date +%s) > deadline )); then
    say "deadline reached: forced stop of $name after a last pull"
    $py -m scripts.colab_cli stop "$name" --force >> "$log" 2>&1; say "stop exit $?"
    exit 1
  fi
done
