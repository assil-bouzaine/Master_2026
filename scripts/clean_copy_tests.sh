#!/usr/bin/env bash
# Every test from a clean copy of one commit (step 13 of docs/final_plan.md).
#     bash scripts/clean_copy_tests.sh FOLDER [COMMIT]        FOLDER must not exist yet
# A git worktree holds the committed files only; the ignored folders that hold data, results and tools are linked in. A file that the code
# needs and nobody committed is therefore missing here. Two lanes, never more: the modules that load the graph run one after the other in the
# first, all the others in the second (three lanes ran the laptop out of memory on 2026-12-27). Records: results/_tests/, as run_tests.py writes them.
# On 2026-12-29 two lanes were stopped by the system: they need about 7 GB, so close the browser and Steam first, or run scripts/run_tests.py --jobs 1 instead.
set -euo pipefail
FOLDER=${1:?an empty place for the copy}
COMMIT=${2:-HEAD}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
GRAPH="kg_rules cq kg dashboard dashboard_offline cropscenario result_graph landcover controls modules whatif routing cq14 export inventory hetero_graph zones_kg greenhouse_kg release store
  case_studies explain_chains explain_report warning_sheet pressure country_terms term_usage reuse_report ontology ontology_docs fig_influence kg_tables r5_xai xai_bench"
[ -e "$FOLDER" ] && { echo "$FOLDER exists"; exit 1; }
git -C "$ROOT" worktree add --detach "$FOLDER" "$COMMIT" > /dev/null
cd "$FOLDER"
for d in data/raw data/interim data/processed results tools .venv Articles reports/dashboard_offline; do
  [ -e "$ROOT/$d" ] && ln -s "$ROOT/$d" "$d"
done
export PYTHONIOENCODING=utf-8
unset PFE_DATASET PFE_DATASET_DIR PFE_RESULTS
known=$(for m in $GRAPH; do [ -f "tests/test_$m.py" ] && echo "$m"; done)
P=.venv/bin/python
echo "$(date +%T) commit $(git rev-parse --short HEAD), $(ls tests/test_*.py | wc -l) modules, $(echo "$known" | wc -l) of them read the graph"
$P scripts/run_tests.py --jobs 1 --only $known > "$ROOT/results/_tests/clean_graph.log" 2>&1 &
a=$!
$P scripts/run_tests.py --jobs 1 --skip $known > "$ROOT/results/_tests/clean_other.log" 2>&1 &
b=$!
status=0
wait $a || status=1
wait $b || status=1
echo "$(date +%T) done, exit $status"
grep -h "passed;\|  fail\|timed out  " "$ROOT/results/_tests/clean_graph.log" "$ROOT/results/_tests/clean_other.log" || true
cd "$ROOT"
find "$FOLDER" -maxdepth 3 -type l -delete          # the links first, so that removing the copy can never follow one into the data
git worktree remove --force "$FOLDER"
exit $status
