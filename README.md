# LULC-Water: an ontology and a model of groundwater levels in the Roussillon plain

Master's thesis of Assil Bouzaine (Data Science and Information Retrieval, ISAMM, Université de la Manouba), within the SAVE Water project (PRIMA).

The project links land use, pumping, rivers, canals and aquifers in one ontology and one knowledge graph. A model that simulates the weekly level of 65 wells takes its links and the direction of each effect from that graph. We then test whether the model is
right for the right reasons, and explain its answers in the words of the ontology.

## What we found

- **Accuracy:** no comparison shows that the knowledge makes the simulation more accurate ([final comparison](docs/results_final_arms_v5c.md), [weeks nobody had seen](docs/results_post_freeze.md)).
- **Reasons:** on synthetic aquifers where the truth is known, links from the graph recover the effect of pumping better than links by distance in 30 worlds of 30 ([twin](docs/results_twin_v5.md)). Rules on the direction of an effect cost no accuracy that we can measure; without them, the model often gets a direction wrong ([signs](docs/rq2_signs_v5.md)).
- **Explanations:** they follow the model's own computation, and they exposed a shortcut where the ontology left a direction open ([benchmark](docs/xai_benchmark_v5.md), [case studies](docs/case_studies_v5/README.md)).
- **Questions of the plain:** [zones](docs/results_zones.md), [less thirsty crops](docs/results_crop_change.md), [farms and competing uses](docs/results_farms_and_uses.md), [nitrates](docs/results_nitrates.md),
  [olive grove to greenhouse](docs/results_greenhouse.md), [a drought warning sheet](docs/warning_sheet/README.md).

For a guided tour in plain words, open `docs/explainer/index.html` in a browser.

## What is where

| Folder | Content |
|---|---|
| `ontology/` | the ontology `lulcw:` in modules and country profiles, its alignments, SHACL shapes and rules ([pages](docs/ontology/index.html), [design](docs/ontology_design.md)) |
| `src/` | downloads (`ingest`), weekly dataset (`dataset`), knowledge graph (`kg`), models (`models`), explanations (`explain`), dashboard, reports (`analysis`) |
| `tests/` | one module per part; `tests/cq/` holds the SPARQL query of every competency question |
| `docs/` | plans written before the results, reports, [journal](docs/journal.md), one [note](docs/notes/README.md) per step |
| `paper/` | the manuscript (a draft on an older version of the data) |
| `configs/` | settings, and the figures read from documents, each with its page and a quote |

## Run it

Python 3.12; Java 17 and [ROBOT](https://robot.obolibrary.org/) (`tools/robot.jar`) for the reasoner tests.

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
export PYTHONIOENCODING=utf-8 PFE_DATASET=v5
.venv/bin/python -m src.dataset.build                      # the weekly dataset v5, from the downloads
.venv/bin/python -m src.dataset.corrected                  # v5c, the dataset of record: v5 with three faults corrected
bash scripts/rebuild_release.sh v5 results/logs/rebuild    # the knowledge graph: facts, rules, checks, exports (about 25 minutes)
bash scripts/clean_copy_tests.sh /tmp/clean-copy           # every test, on a clean copy of the last commit (about 45 minutes)
.venv/bin/python scripts/regenerate_reports.py             # every final report again, compared with the committed one
.venv/bin/streamlit run src/dashboard/app.py               # the dashboard
```

The data are not in the repository. `data/README.md` logs every download: source, address, parameters, date and size; the scripts of `src/ingest/` fetch them again. The saved model runs are not here either, so the last three commands need them: the models were
fitted on Kaggle and Colab ([how](docs/gpu_howto.md)).

## Status

The final model is frozen (tag `final-model-frozen`, 27 December 2026). What is left is in [the final plan](docs/final_plan.md). The ontology is under CC BY 4.0. The code has no licence yet.
