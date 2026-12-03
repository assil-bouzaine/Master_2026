# R4.1 baseline readiness on dataset v5

Audit of 2026-12-03 on `master_2026_fixes`. No model was fitted, no checkpoint was downloaded,
and no dataset or result cache was changed. The commands below only loaded inputs or constructed
an unfitted model. R4 still waits for Gate R3 and the scope decision (`docs/v5_runs.md:5`, `:90`).
The requested scope is `docs/v5_plan.md:104` and `docs/v5_runs.md:87`.

In the table, commands beginning `-m` mean `$PY -m ...` inside the named runner. The v4 CPU
runner fixes `PFE_DATASET=v4`; GPU commands require that environment explicitly
(`scripts/run_v4_cpu.sh:11`, `scripts/run_gpu.sh:63`). For v5, set `PFE_DATASET=v5` explicitly.
`RESULTS` means `PFE_RESULTS` when set, otherwise `results/<dataset>` (`src/config.py:39`).
P0–P3 identify the command evidence below. “Loads” establishes input readiness, not numerical
training stability or GPU memory use.

All five legacy tuned selections in v4 contain `copied_from: results/v3/.../best.json` (P0).
The copy operation and its fixed v4 destination are in `scripts/v4_from_v3.py:17`–`:39`.
Their original budget was 24 completed trials and three-seed re-selection; the recorded v3
trial hours are **not v4 final-fit costs** (`docs/tuning_budget_v3.md:3`–`:13`).
The v4 main results exist for the requested legacy models (`docs/results_baselines_v4.md:9`–`:29`).
Its inventory marks the main LightGBM, LSTM, EA-LSTM, distance ST-GNN and Taccari runs as
predictions only, while the Pastas starts keep parameters (`docs/run_inventory_v4.md:9`, `:16`,
`:27`, `:50`–`:62`, `:64`–`:69`). Reusing settings means fitting new v5 runs, not applying those
old prediction files to new data.

| Baseline | 1. v4 command and runner step | 2. Selection: v4 origin → v5 reader | 3. v5 input building as is | 4. v5 runner today / missing | 5. Recorded v4 cost |
|---|---|---|---|---|---|
| Seasonal naive / climatology | CPU `naive`: `-m src.models.naive` (`scripts/run_v4_cpu.sh:215`). Writes `naive_climatology`, `naive_persistence`, `naive_anomaly_persist`; no separate 52-week lag model (`src/models/naive.py:51`–`:57`). | No tuning. Training-head climatology (`src/models/naive.py:24`–`:31`). | Loads: climatology `(64,52)`, head grid `(1143,65)`, 2005-01-02–2026-11-22; v4 grid `(1136,65)` (P1). No pumping/canal input. | No CPU baseline case: add `naive` first, because it supplies skill benchmarks (`scripts/run_v5_cpu.sh:175`–`:196`, `src/models/naive.py:64`). | 4 s for all three runs, including scoring, on Kaggle 4 CPUs; no fit (log `results/_kaggle_cpu/output_kernel_v2_backup/run_kaggle_cpu.log:3`–`:36`). |
| Pastas reference: `pastas_seasonal_canal_trainobs_beststart` | CPU `pastas_trainobs`: `-m src.models.pastas_baseline --variant pastas_seasonal_canal --starts 0 1 2 3 4 5 6 7 8 9 --train-obs --workers $JOBS` (`scripts/run_v4_cpu.sh:223`). Then `-m src.analysis.pastas_stability` chooses the per-well training simulation RMSE minimum (`src/analysis/pastas_stability.py:49`–`:81`). | No copied Optuna settings. Ten seeded starts, fixed RMSE rule; fitted `params.csv` per start / selected run. This is the reference regardless of test score (`CLAUDE.md:288`–`:294`). v5 reads its own starts through `RESULTS` (`src/analysis/pastas_stability.py:28`–`:35`). | Loads and constructs one model; 55 eligible wells. Daily weather `(1900257,2)`, 1990-01-01–2026-11-24; daily stress length 13,477 (P2). Pre-record volumes use the **first three record years' mean**, not zero or the full training mean (`src/models/pastas_baseline.py:92`–`:99`). Plain canal only. | Add CPU `pastas_trainobs` and a best-start assembly step. Bundle daily SAFRAN: currently excluded for v5 even with `--full` (P3). Assembly `main()` first reads the historical full-series base run; use a reference-only path or also provide its prerequisites (`src/analysis/pastas_stability.py:96`–`:107`). | Kaggle: 38 min for both full-series and training-only sets, 2 × 10 starts; no isolated seconds/well (`docs/notes/step12b_review_fixes.md:357`–`:360`). Only the training-only set is needed for the reference. |
| LightGBM `lgbm_noclim_tuned` | CPU `lgbm_final`: `-m src.models.lgbm --no-clim --final-only`; `lgbm_regimes`: `--no-clim --regimes lwo f25 f50` (`scripts/run_v4_cpu.sh:217`–`:218`). | `results/v4/lgbm_noclim_tuned/best.json`, copied from v3 → `RESULTS/lgbm_noclim_tuned/best.json`, missing on v5 (P0; reader `src/models/lgbm.py:272`–`:282`). | Loads: `(123200,56)` design, 64 wells × 1,925 weeks. Has 45,480 non-finite feature cells, including early rolling windows / missing static facts; no fit checked. Pre-2003 raw volume zero-fill remains (P1; `src/models/features.py:274`–`:298`). | Add CPU final/regime steps and copy selection. `run_v4_cpu.sh` cannot be repurposed by setting the environment: it forces v4 (`:11`). CPU bundle also needs baseline selections (P3). | 78 s for five final seeds plus scoring, about 15.6 s/seed as a **wall-time average**, Kaggle 4 CPUs (log above `:76`–`:83`; five seeds `src/models/lgbm.py:145`). |
| LSTM `lstm_tuned` | GPU `final:lstm`: `-m src.models.tune --model lstm --final-only`; `regimes:lstm`: `-m src.models.regimes --model lstm` (`scripts/run_gpu.sh:118`–`:122`). Wrapper runs `src.models.lstm --run lstm_tuned` with four selected flags and `--arch lstm` (`src/models/tune.py:151`–`:159`). | `results/v4/lstm_tuning/best.json`, v3 copy → `RESULTS/lstm_tuning/best.json`, missing (P0). | Loads: `X (64,1925,22)`, target `(64,1925)`, 1990-01-07–2026-11-22; v4 `X (64,1396,22)`, 2000-01-09–2026-10-04. Finite X; volume caveat remains (P1). | Existing GPU `final:lstm regimes:lstm` accept v5. Copy settings first; missing selection sends `--final-only` into re-selection instead of a clean missing-file stop (`src/models/tune.py:129`–`:145`). Explicit steps required (P3). | No isolated v4 fit duration found. Shared Colab session 15:10–17:13 UTC also ran ST-GNN, Taccari and regimes; 123 min cannot be assigned to LSTM (`docs/notes/step12b_review_fixes.md:203`–`:205`). |
| EA-LSTM `ealstm_tuned` | `final:ealstm`, `regimes:ealstm`, same wrappers as LSTM, with `--model ealstm` and final `--arch ealstm`. Also CPU cases (`scripts/run_v4_cpu.sh:349`–`:350`, `src/models/tune.py:157`). v4 ran on Kaggle CPU (`docs/notes/step12b_review_fixes.md:357`). | `results/v4/ealstm_tuning/best.json`, v3 copy → `RESULTS/ealstm_tuning/best.json`, missing (P0). | Same `(64,1925,22)` array builder as LSTM, including static inputs; finite X. Same volume caveat (P1; `src/models/lstm.py:115`–`:138`). | Existing GPU `final:ealstm regimes:ealstm` accept v5 after copy. Add CPU cases if retaining CPU placement; none exist today (P3). | Five final seeds: 2 h 33 min, about 1,836 s/seed as wall-time average, Kaggle CPU, torch 2.11.0+cpu (`docs/notes/step12b_review_fixes.md:357`–`:360`). |
| Distance ST-GNN `stgnn_tuned` | GPU `final:stgnn`: `-m src.models.tune --model stgnn --final-only`; `regimes:stgnn`: `-m src.models.regimes --model stgnn` (`scripts/run_gpu.sh:118`–`:122`). Final module `src.models.stgnn` (`src/models/tune.py:31`). | `results/v4/stgnn_tuning/best.json`, v3 copy → `RESULTS/stgnn_tuning/best.json`, missing (P0). | Same X as LSTM; 3-neighbour adjacency `(64,64)` is finite on both datasets. Same volume caveat (P1; `src/models/stgnn.py:47`–`:61`). | Existing GPU final/regime cases accept v5 after copy. Avoid plain `stgnn`: that uses defaults, not the tuned selection (`scripts/run_gpu.sh:89`, `:118`). | No isolated v4 fit duration found; shares the mixed 123-min session cited for LSTM. |
| Taccari `taccari_tuned` | GPU `final:taccari`: `-m src.models.tune --model taccari --final-only`; `regimes:taccari`: `-m src.models.regimes --model taccari` (`scripts/run_gpu.sh:118`–`:122`). Final module `src.models.taccari` (`src/models/tune.py:32`). | `results/v4/taccari_tuning/best.json`, v3 copy → `RESULTS/taccari_tuning/best.json`, missing (P0). | Loads: `X (208,1925,29)`, adjacency `(208,208)`, finite; v4 `(208,1396,29)`. Uses pumping fields and **one plain canal**, with pre-record zero-fill (`src/models/taccari.py:117`–`:149`; P1). | Existing GPU final/regime cases accept v5 after copy. No graph-building fix needed to load the original distance baseline. Basin canal features would be a change of baseline (same source). | Original final: T4 (`scripts/run_gpu.sh:94`). Later v4 distance control on L4: 911 s for five seeds plus scoring, ≈182 s/seed wall average; separate run `taccari_tuned_ctl`, not the original final (log `results/_colab_cli/bb/pull_20261124T181150500998Z/results_gpu/run_colab.log:1`, `:210`, `:362`). |
| Chronos-2 zero-shot `chronos2` | GPU `chronos2`: `-m src.models.chronos2` (`scripts/run_gpu.sh:112`). | Fixed `amazon/chronos-2`, context 260, horizons 4/12, 10 past drivers + 2 calendar channels; recorded in `results/v4/chronos2/selection.json`. v5 builds its own selection; no Optuna copy (`src/models/chronos2.py:42`–`:48`, `:139`–`:144`). | Loads 64 wells, 360 issue weeks, 2020-01-05–2026-11-22; target/context `(260,)`, 12 past arrays `(260,)`, 2 future arrays `(12,)`. v4: 353 issue weeks. No pipeline loaded; shared panel caveat applies (P1). | Existing GPU `chronos2` accepts v5. Requires the pretrained model available on remote compute; audit made no download (`src/models/chronos2.py:145`–`:151`). | Tesla T4, 495 s for the whole run including model loading/inference/scoring; no fit (log `results/_colab_gpu/session3_pull/results_gpu/run_colab.log:1`, `:24`, `:104`). |
| Chronos-2 cross-learning `chronos2_xl` | GPU `chronos2_xl`: `-m src.models.chronos2 --mode xl` (`scripts/run_gpu.sh:113`). | Same fixed settings, `results/v4/chronos2_xl/selection.json`; v5 writes its own. Joint inference, no training (`src/models/chronos2.py:164`–`:180`). | Same context builder; jointly batches the 64 wells at each issue week. Input-only check passes; pipeline inference untested (P1; same source). | Existing GPU `chronos2_xl` accepts v5; same model prerequisite and panel caveat. | Tesla T4, 484 s for the whole inference/scoring run (same log `:104`, `:127`). |
| Chronos-2 fine-tuned `chronos2_ft` | GPU `chronos2_ft`: `-m src.models.chronos2 --mode ft` (`scripts/run_gpu.sh:114`). | Fixed 1,000 steps, not Optuna; `results/v4/chronos2_ft/selection.json`. v5 trains a new checkpoint at `RESULTS/chronos2_ft/ckpt/finetuned-ckpt`, not the v4 checkpoint (`src/models/chronos2.py:129`, `:155`–`:162`). | Captured inputs only: 51 training series; first length 1,565 versus v4 1,043; first validation series 1,686 versus 1,164. The extra pre-2005 heads become FT targets, because builder includes all weeks ≤ training end (P1; `src/models/chronos2.py:83`–`:100`). | Existing GPU `chronos2_ft` accepts v5. Keep the remote broken-`datasets` guard (`scripts/colab_run.py:195`–`:196`); explicitly record the longer target history. | Tesla T4, 1,408 s for fine-tuning **and** inference/scoring, not isolated fit time (same log `:127`, `:1358`). |
| Hetero-STGNN C / D (v5 only) | No v4 baseline result or selection: introduced for v5 (`docs/v5_plan.md:98`; P0). | New per-arm validation tuning required: `RESULTS/hstgnn_C_tuning/best.json` and `...D...`, both missing. Outputs include `params` and resolved `config` (`src/models/tune_hstgnn.py:219`, `:265`–`:279`). Cannot copy legacy ST-GNN settings. | Both `prepare()` calls pass. Head `(64,1925)`; dynamic tensors: wells `(65,1925,2)`, facilities `(2077,1925,2)`, weather `(75,1925,3)`, gauges `(5,1925,2)`, canals `(4,1925,1)`, all finite. 2,276 graph nodes; C/D 45,698/15,712 directed edges. Four named basin canals (P1). | Existing GPU `hstgnn_tune:C hstgnn_tune:D` (24 trials each), then `hstgnn:C hstgnn:D`; optional `:lwo`, `:f25`, `:f50`, `:refit` (`scripts/run_gpu.sh:154`–`:254`). Finals stop on missing settings. Default 10 seeds; speed settings need consistent forwarding if changed (P3). | No v4 cost. Existing **v5 diagnostic**, L4, heavy C (hidden 64, rf 156): 4.573 s/step full / 3.058 cropped, 14.79 / 9.99 GB (`results/v5/_diag/hstgnn_profile/NVIDIA_L4.json:2`–`:37`). Eight timed steps are not a full fit or D measurement. |

What is missing, in the order to do it:

1. **Resolve the unknown-volume handling before creating final v5 inputs.** Files:
   `src/models/features.py`, `src/models/taccari.py`; invalidate/rebuild only v5 panels through an
   authorised follow-up. P1 finds 43,392 retained well-weeks before 2003 where **both** raw panel
   channels are exactly zero. The record begins 2003-01-05 (P0), so these are unknown volumes.
   Use an explicit v5 policy such as training means, consistent with the v5 model, and preserve
   v4. Rolling volume features and Taccari's separate field/canal nodes also need that policy.
   T104's current `response.py --pre-record mean` marks these gaps for its own routed/panel
   preparation; it does not change the shared panel or Taccari inputs
   (`src/models/response.py:877`–`:899`). Hetero-STGNN already uses per-node training means for
   pre-record facilities/canals and sets the facility imputation flag (`src/models/hetero_stgnn.py:615`–`:628`,
   `:689`–`:696`); its standardised missing-value zeros denote mean inputs, unlike the raw panel
   volume zeros (`:509`–`:541`). Pastas uses a first-three-years mean instead; retain or explicitly
   document that baseline-specific rule (`src/models/pastas_baseline.py:92`–`:99`).
2. **Stage frozen legacy selections and fail clearly if they are absent.** Files:
   `scripts/v4_from_v3.py` (add an explicit v5 destination without changing its v4 behaviour),
   `src/models/tune.py` (fail rather than reselect on missing `--final-only` settings).
   Copy the five P0 JSON selections, with source provenance, without copying predictions or
   checkpoints. Readers already resolve the active dataset; the copier is the hard-coded v4
   part. `src/models/regimes.py:40` also requires each neural selection. Hetero-STGNN is the
   exception: complete its new C/D tuning on remote compute before its finals
   (`src/models/tune_hstgnn.py:214`–`:279`, `scripts/run_gpu.sh:215`–`:217`).
3. **Make the remote bundles contain the inputs their steps need.** Files:
   `scripts/kaggle_cpu.py` (v5 full daily SAFRAN and all five baseline selections),
   `scripts/make_gpu_bundle.py` and `scripts/run_gpu.sh` (include and copy panel identity JSON
   beside parquet). Even `push-cpu
   --dataset v5 --full` cannot include daily SAFRAN today: `daily = [] if slim or dataset == "v5"`
   (`scripts/kaggle_cpu.py:195`). The v5 selection branch only includes `hgnn_*_tuning/best.json`
   (`:209`–`:210`). GPU selections are already included after staging, but the GPU panel copy
   omits the identity JSON (`scripts/make_gpu_bundle.py:51`–`:54`, `scripts/run_gpu.sh:66`–`:78`);
   a missing JSON bypasses the stale-cache check (`src/models/features.py:344`–`:356`).
4. **Add the CPU baseline steps and reference assembly; make the GPU list explicit.** Files:
   `scripts/run_v5_cpu.sh` (naive, LightGBM final/regimes, Pastas starts/assembly, optionally
   EA-LSTM final/regimes), `src/analysis/pastas_stability.py` (reference-only assembly without
   requiring historical full-series rows), `scripts/colab_run.py` (safe explicit v5 baseline
   list, or always pass `--steps`). The GPU final/regime/Chronos cases already exist; they do
   not need duplicate v5 cases. Keep R1 before refit, because `regimes.py:138` reads its epochs.
   Baseline neural defaults are five seeds and 60 maximum epochs (`src/models/lstm.py:345`–`:346`,
   `src/models/stgnn.py:158`–`:159`); Hetero-STGNN defaults to ten (`src/models/hetero_stgnn.py:1120`).
   Pastas assembly currently looks for both historical and training-only starts and reads
   metrics for the historical base first (`src/analysis/pastas_stability.py:96`–`:107`).
5. **Complete remote execution choices and pricing before R4.** Files:
   `scripts/kaggle_cpu.py` (separate v5 hosted kernel/bundle slugs if using Kaggle),
   `scripts/run_gpu.sh` (forward Hetero-STGNN crop/AMP/chunk settings consistently from tuning
   to finals), `docs/v5_runs.md` (machine/seed scope and measured baseline costs).
   Kaggle's CLI explicitly rejects v5 (`scripts/kaggle_cpu.py:384`–`:386`); Colab `push-cpu`
   and `push-gpu --dataset v5 --steps ...` already work as launch interfaces
   (`scripts/colab_cli.py:281`–`:337`, `:464`–`:473`). GPU `--steps` must be explicit: the v5
   default in `colab_run.py:52`–`:53` includes `tune:taccari`, contrary to frozen legacy tuning.
   Hetero-STGNN's tuner records fixed crop/AMP/chunk choices, but the runner's final command
   reads only the six searched `params` (`src/models/tune_hstgnn.py:73`–`:84`,
   `scripts/run_gpu.sh:218`–`:240`). Defaults currently agree; exposing speed options must not
   silently change them between selection and final fits. Use one machine type for both sides
   of each contrast, not v4's old timing as a substitute (`docs/v5_runs.md:18`).
6. **Record the baseline definitions that the data extension changes.** Files:
   `docs/r4_baselines_v5.md` / the eventual run specification, and `src/models/naive.py` only
   if a literal 52-week seasonal lag was intended. The current naive rows are climatology,
   persistence and seasonal-anomaly persistence, not a lag-52 predictor (`src/models/naive.py:5`–`:10`).
   All legacy stress models retain the plain canal by design; Hetero-STGNN alone among these
   builders uses four basin nodes (P1). Chronos fine-tuning includes pre-model-start targets
   (`src/models/chronos2.py:83`–`:100`); v5 extends those to 1990. These choices need a clear run
   description rather than silently being called identical inputs to the v5 hybrid.

Command evidence (local, no network):

**P0 — schema and selection inspection.** Before writing probe logic, both datasets' tables
were read with `pd.read_parquet`, and their columns and first row were printed. The inspected
files were `wells`, `heads_weekly`, `forcing_weekly`, `pumping_weekly`, `pumping_points`,
`rivers_weekly`, `gauges`, `placeholder_weeks`, plus v5 `canal_basins_weekly` and
`canal_intakes_basin`; one raw daily SAFRAN table was inspected too. Output:

```text
v4 heads (55141,8), weather (196977,12), pumping (2308950,6)
v5 heads (59868,8), weather (271425,12), pumping (2321868,6)
v4 head weeks: 2000-01-02 through 2026-10-04
v5 head weeks: 1990-01-07 through 2026-11-22
v5 weather: 1925 weeks, 1990-01-07 through 2026-11-22
v4 weather: 1397 weeks, 2000-01-09 through 2026-10-11
both pumping records start 2003-01-05
v5 basin canals (7482,3): week, basin, volume_m3; v4: absent
v5 basin intakes (181,13); v4: absent
both placeholder tables (60,2)
v4's five legacy selections: present, copied_from results/v3/<same folder>/best.json
v5's five legacy selections and hstgnn_C_tuning / hstgnn_D_tuning selections: missing
```

Heads were also joined on `(code_bss, week)`: 55,126 common keys, 2,280 changed head values
(absolute difference > 1e-9), including 270 in 2005–2019, and 2,112 changed validation-share
values. These counts describe the current files, not an assumption that only dates changed.
The v5 panel hash record matches the current dataset hashes; both cached panels match source
heads on joined rows. The no-training-data well `BSS003IGLM/X` is removed by the models'
`mu.notna()` filter: 65 dataset wells become 64 model wells (`src/models/lstm.py:366`).

**P1 — exact successful input-only probe.** The inspector's `fit` method only prints shapes:
it never calls a model, optimiser or training routine. It allows the existing Chronos
fine-tuning input builder to run without fitting. Existing panels were read, not refreshed.

```sh
for dataset in v4 v5; do
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/matplotlib-208ltxhr TORCH_DEVICE_BACKEND_AUTOLOAD=0 PYTHONIOENCODING=utf-8 PFE_DATASET=$dataset OMP_NUM_THREADS=1 .venv/bin/python - <<'PY'
import time,json,traceback
from pathlib import Path
import pandas as pd
import numpy as np
from src.config import DATASET,DATASET_DIR as DS
from src.models import features as F,lstm,stgnn,taccari,naive,chronos2
started=time.perf_counter(); print('PROBE',DATASET,flush=True)
P=F.build_panel();P=P[P.mu.notna()];data=lstm.arrays(P)
codes,weeks,X,Z,split,core,mu,sd,head=data
print('ARRAYS LSTM/EA/ST',X.shape,'targets',Z.shape,'weeks',weeks[0],weeks[-1],'finiteX',np.isfinite(X).all(),'train_heads',int(np.isfinite(head[split=='train']).sum()),flush=True)
A=stgnn.distance_adjacency(codes,pd.read_parquet(DS/'wells.parquet'))
print('DISTANCE A',tuple(A.shape),'finite',bool(A.isfinite().all()),flush=True)
for c in ('pump_gw','canal'):
 pre=P[P.week<'2003-01-05'][c];print('PRE2003',c,'rows',len(pre),'zero',int(pre.eq(0).sum()),'nan',int(pre.isna().sum()),flush=True)
cols=[c for c in F.input_columns(P) if c!='clim_z']
print('LGBM design',P[cols].shape,'nonfinite feature cells',int((~np.isfinite(P[cols].to_numpy(dtype=float))).sum()),flush=True)
try:
 td=taccari.prepare(P,data); print('TACCARI X',td[2].shape,'A',taccari._GRAPH[tuple(td[0])].shape,'finite',np.isfinite(td[2]).all(),flush=True)
except Exception as e: print('TACCARI ERROR',type(e).__name__,str(e),flush=True)
s=json.loads((DS/'splits.json').read_text()); heads=pd.read_parquet(DS/'heads_weekly.parquet');heads=heads[heads.week>=s['model_start']]
c=naive.climatology(heads,s['train'][1]); nw=pd.date_range(s['model_start'],heads.week.max(),freq=s['week_rule']); grid=heads.pivot(index='week',columns='code_bss',values='head').reindex(nw)
print('NAIVE climate',c.shape,'grid',grid.shape,'weeks',nw[0],nw[-1],flush=True)
g=P[P.code_bss==codes[0]].sort_values('week').reset_index(drop=True); issues=[i for i in g.index[g.split.isin(['validation','test'])] if i>=chronos2.CONTEXT];task=chronos2.task_input(g,issues[0],12,chronos2.past_cols(P));last=chronos2.task_input(g,issues[-1],12,chronos2.past_cols(P))
print('CHRONOS modes shared input','wells',len(codes),'issue weeks',len(issues),'first-last',g.loc[issues[0],'week'],g.loc[issues[-1],'week'],'target',task['target'].shape,'past shapes',sorted(set(v.shape for v in task['past_covariates'].values())),'past count',len(task['past_covariates']),'future',{k:v.shape for k,v in last['future_covariates'].items()},flush=True)
class InputInspector:
 def fit(self,train,**kwargs):
  print('CHRONOS FT inputs only','train series',len(train),'first target',train[0]['target'].shape,'validation first',kwargs['validation_inputs'][0]['target'].shape,'steps',kwargs['num_steps'],flush=True)
chronos2.finetune(InputInspector(),P,chronos2.past_cols(P),Path('/unused'))
if DATASET=='v5':
 try:
  from src.models import hetero_stgnn as H
  for arm in ('C','D'):
   prep=H.prepare(H.build_parser().parse_args(['--arm',arm]))
   print('HSTGNN',arm,'head',prep['data']['head'].shape,'weeks',prep['data']['weeks'][0],prep['data']['weeks'][-1],'x_dyn',{k:v.shape for k,v in prep['data']['x_dyn'].items()},'finite',all(np.isfinite(v).all() for v in prep['data']['x_dyn'].values()),'canals',list(prep['graph_index'].get('canal',{})),flush=True)
 except Exception as e: print('HSTGNN ERROR',type(e).__name__,str(e),flush=True);traceback.print_exc()
print('ELAPSED',round(time.perf_counter()-started,3),flush=True)
PY
done
```

Output is condensed in the table. Additional output: v4/v5 training head entries 29,784/29,790;
pre-2003 zero rows per raw volume channel 9,984/43,392; elapsed body times 12.856/55.540 s.
Hetero-STGNN warned that C's aquifer-unit nodes are isolated; preparation completed for both
arms. An earlier draft of this probe wrongly pre-indexed the well table before calling
`distance_adjacency`, which indexes it itself (`src/models/stgnn.py:48`); that harness error
was corrected in the command above. It was not a v5 model failure.

**P2 — exact Pastas input/model construction probe.** `run_variant` is intercepted before
it can create files or submit fits. Only the first eligible well's unfitted model is built.

```sh
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/matplotlib-208ltxhr NUMBA_DISABLE_JIT=1 PYTHONIOENCODING=utf-8 PFE_DATASET=v5 OMP_NUM_THREADS=1 .venv/bin/python - <<'PY'
import sys,time
from unittest.mock import patch
import numpy as np
import pandas as pd
from src.models import pastas_baseline as B
started=time.perf_counter()
def inspect(variant,wells,heads,forcing,pump_near,canal,splits,end,workers,regional=None,wells_gw=None,start=None,train_obs=False):
 print('PASTAS daily forcing',forcing.shape,'dates',forcing.index.get_level_values('date').min(),forcing.index.get_level_values('date').max(),flush=True)
 print('PASTAS pumping near',pump_near.shape,'canal daily',canal.shape,'range',canal.index.min(),canal.index.max(),'pre2003 zero days',int(canal[canal.index<'2003-01-01'].eq(0).sum()),'pre2003 mean',float(canal[canal.index<'2003-01-01'].mean()),flush=True)
 eligible=[];built=False
 for _,w in wells.iterrows():
  code=w['code_bss'];obs=heads[heads.code_bss==code].set_index('week')['head']
  if train_obs:obs=obs[:splits['train'][1]]
  if obs[splits['model_start']:splits['train'][1]].notna().sum()<B.MIN_TRAIN_WEEKS:continue
  eligible.append(code);f=forcing.loc[w['cell_id']];pump=None
  if code in pump_near.index.get_level_values(0):
   gcols=[c for c in pump_near if c.startswith('pump_gr_')];pump=B.weekly_to_daily(pump_near.loc[code][gcols].sum(axis=1),f.index.min(),f.index.max())
  if not built:
   ml=B.build_model(code,variant,obs,f.prec,f.evap,pump,canal,False)
   print('PASTAS constructed only',code,'obs',obs.shape,'obs range',obs.index.min(),obs.index.max(),'pump',None if pump is None else pump.shape,'pump pre2003 mean',None if pump is None else float(pump[pump.index<'2003-01-01'].mean()),'stressmodels',list(ml.stressmodels),flush=True);built=True
 print('PASTAS eligible',len(eligible),'elapsed',round(time.perf_counter()-started,3),flush=True)
 raise SystemExit(0)
with patch.object(B,'run_variant',side_effect=inspect),patch.object(sys,'argv',['pastas_baseline','--variant','pastas_seasonal_canal','--starts','0','--train-obs']):B.main()
PY
```

Output: 55 eligible wells, 46.059 s; first well `10906X0039/C2-1`, observation length 947,
2000-04-16–2019-12-29, stress models `recharge`, `pumping`, `canal`. Its pre-2003 pump mean
was 30,533.076 m³/day; plain canal pre-2003 mean 0.624482 Mm³/day, not an all-zero history.
Pastas emitted a slash-in-name warning and API deprecation warnings, but construction passed.
The weather loader reads all currently cached years, without a dataset-specific date cutoff
(`src/models/pastas_baseline.py:82`–`:89`): rerunning v4 today would also see the newly added
1990s raw files. The frozen v4 results are not proof of an identical daily warm-up. Weekly
target ranges are in P0/P1; Pastas calibration still starts at `model_start`
(`src/models/pastas_baseline.py:161`–`:168`).

**P3 — runner and packaging evidence.** Source inspection, without invoking installers,
bundlers or dispatchers:

- `scripts/run_v5_cpu.sh:175`–`:196`: preparation, Hybrid-GNN, twin and `p5_*` cases only.
- `scripts/run_gpu.sh:63`, `:118`–`:122`, `:154`–`:254`: environment-selected dataset;
  final/regime cases and Hetero-STGNN tuning/finals already exist.
- `scripts/colab_run.py:49`–`:53`: v4 has a final-only list; v5 falls through to a list
  containing Taccari tuning unless STEPS is supplied.
- `scripts/colab_cli.py:281`–`:337`, `:464`–`:473`: both push interfaces accept v5;
  CPU `--full` controls `slim`, GPU requires an already-built current bundle.
- `scripts/kaggle_cpu.py:195`–`:210`, `:384`–`:386`: no v5 daily SAFRAN, no v5 legacy
  selection inclusion, and no hosted v5 Kaggle resource configuration.
- `scripts/make_gpu_bundle.py:28`–`:37`, `:51`–`:54`: dataset-selected tables, main C/D
  exports and tuning selections are included; panel identity JSON is not.
- `scripts/colab_pull.py:32`, `:93`–`:106` already import v5 completed runs and tuning
  selections. The contrary comment in `scripts/colab_cli.py:419` is stale; it is not a v5
  GPU pull blocker.
