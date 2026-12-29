# Session handoff (read this first in every new session)

What each session did, where the work stands, and where to start next. **Newest session first.** Claude
keeps it current during the session (after every finished task, not only at the end), because a session
can end abruptly or hit a usage limit. Rule (Assil, 2026-11-25): when Claude's usage reaches ≈ 95 % of its
5-hour or weekly window (`limit-alerts status`, row "Claude"), it stops the task and brings this file up to
date.

- **Branch:** `master_2026_fixes` (all work since 2026-11-25), merged into `main` on 2026-12-22 (Assil). The frozen v4
  milestone is the tag `phase4-v1-frozen`.
- **Plan:** `docs/v5_plan.md` (the review's steps R0–R7 with owner and status; the claim checks).
- **Review being carried out:** `gemini_neon_review.md` (root).
- **Accounts, compute, worker rules:** `.agents/RESOURCES.md` (private, gitignored: it names accounts).
- **Workers:** at the start of every session open `neon` (Gemini 4 Neon high: moderate tasks) and `sol`
  (GPT Sol 6.1 high: easiest tasks) in herdr; stop briefing a worker at 70 % of its 5-hour window.
  Briefs `.agents/briefs/Tnn_*.md`, reports `results/_agents/reports/Tnn.md`.

## Rules for every session (Assil, 2026-11-25)

**Changed on 2026-12-22 (Assil): no workers, Claude works alone; only Kaggle CPU for fits (no Colab), until he brings a GPU.** This replaces the
worker and Colab parts of the rules below.

1. **Start:** read this file, then `docs/v5_plan.md` (phases R0–R7, owner and status per step, the claim checks
   and the honest-reporting rule), then `docs/analysis_plan_v3.md`; open the two herdr workers (`neon` = Gemini 4
   Neon high, moderate tasks; `sol` = GPT Sol 6.1 high, easiest tasks) after checking their 5-hour windows.
2. **Follow the plan in order.** Each phase ends with a gate (`docs/v5_plan.md`, from the review's §6): never run a
   later phase's real-data experiments before the earlier gate passes; code for later phases may be written
   earlier (tests only, no fitting). Tag `analysis-plan-v3` before any v5 real-data result is scored. Record every
   step's status in `docs/v5_plan.md` and every decision Assil takes (AskUserQuestion, recommendation first).
3. **Git:** commit and push only as `assil-bouzaine`; **no `Co-Authored-By` line, no contributor attribution for
   Claude**; push only when Assil says so.
4. **Limits:** workers stop getting tasks at 70 % of their 5-hour window; Claude stops at ≈ 95 % of its own and
   updates this file. No model training on the laptop (Colab, Kaggle, Camber; `.agents/RESOURCES.md`).
5. Keep this file current after every finished task, not only at the end.
6. **Journal (Assil, 2026-12-22):** end every session with a short entry in `docs/journal.md` §10 (done, found, choices and
   why, commit). A choice that changes also goes in its part 4. It is the material for the rapport.

---

## ▶ START HERE (second session of 2026-12-29, stopped at Assil's request: "stop here, update everything uve done so far and push the commits")

Follow `docs/final_plan.md` (status table current).

- **Decided by Assil (Gate 3):** the olive grove that becomes a greenhouse, drip irrigation and artificial recharge, all three small; push and merge; the AGROVOC gold set dropped. Record: `docs/gate3_checklist.md`.
- **Done:** `docs/results_greenhouse.md` (rule `e087702`, computation `9812c1e`), ontology 0.16.0 with CQ19 to CQ21 (`2e65b19`), a hand-made AGROVOC alignment of 13 farm terms, README, redirects for w3id written from the catalog.
- **Graph release with 0.16.0:** 2026-12-29 16:26 UTC, no violation, frozen model's links unchanged (78 tables, largest difference 4e-16). Logs in `results/_kg_rebuild_2026-12-29b/` (`steps.log`, `steps_after.log`).
- **Phase 4, step 13, half done.** Every final report and figure was made again with `scripts/regenerate_reports.py`: 23 reports, all identical to the committed ones. **The full test run is NOT done:** it was stopped by the system for lack of memory after 11 of 137 modules (10 passed;
  `test_align_match` failed because five functions followed linked folders when naming files, corrected in `0df92d8`, and it passes since). Passed on the day, alone: both dashboard tests, the greenhouse facts, the extraction tests, the paper tools, the crop-calendar pumping. **Run only in part since their code changed:** `test_ontology` (new redirect check), `test_kaggle_runner` (new bundle check), `test_routing` and `test_hybrid_gnn` (not at all since `36894cd`). The other modules have not run since the graph was rebuilt.
- **First thing next time:** the full run, **one lane, not two**. Two heavy tests at once (`test_cq` and `test_blackbox_explain`) do not fit beside a browser and Steam. Either close them and use `bash scripts/clean_copy_tests.sh FOLDER`, or run `scripts/run_tests.py --jobs 1` in a clean
  copy (about 90 minutes). Then the tag `thesis-technical-freeze`, only on a commit whose tests all pass.
- **Step 14, the paper:** plan with the final numbers in `docs/paper_v5_plan.md`. The tables of the data and of the graph, the periods and study-area figures now read the final data; two new figures exist (`paper/tools/fig_twin_v2.py`, `fig_contrasts.py`). The text still describes the
  first round. It moves after Assil's answers to §5 points 1 to 3.
- **After the next push:** run the pitfall scan (`python -m src.kg.oops_scan`): it sends the ontology to a public service, so version 0.16.0 must be public first.
- **Warning sheets:** `docs/warning_sheet/README.md`. After 14 March 2027: new pull, then `python -m src.explain.warning_forecast check`, once. The forecast file is never written again.
- **Still true:** the frozen model does not change; second check on unseen weeks in spring 2027; at most two test lanes, graph-heavy modules one at a time; no fits on the laptop.
- **Waiting for Assil:** (1) which model the paper presents (recommended: the final one, the first round reported briefly); (2) what stays in the thesis only (recommended: greenhouse, farms, nitrates, zones, warning sheets, dashboard); (3) two more fits of the final model on Kaggle,
  about an hour and a half, so that the case studies explain the final model and not the previous one (his rule was "no more models"). All in `docs/paper_v5_plan.md` §5. Asked twice on 2026-12-29, **not answered yet**: do not start any of them. Also: the journal's page of rules (it refuses
  scripts), a licence for the code, the review of the 13 AGROVOC rows in `ontology/alignments/ledger.csv`, a GPU, the defence date.
- **Git:** the branch `master_2026_fixes` was pushed on 2026-12-29 on his word. He did not ask for a merge this time, so `main` stays at `692270c`.

## First session of 2026-12-29 (superseded)

Follow `docs/final_plan.md` (status table current). Phase 3: steps 7 to 11 are done. Nothing runs on Kaggle or on the laptop.

**First, ask Assil (Gate 3, `docs/gate3_checklist.md`):**
1. The subject's own example, the olive grove that becomes an intensive greenhouse, was never treated. Small version (greenhouses from BD TOPO, water balance, farm census, published nitrogen doses, one ontology class; needs a graph release) or
   a written limit? Drip irrigation could go in the same release.
2. May the local commits be pushed? The forecast of the warning sheets (`4db3212`) gets its public date only then.
3. His AGROVOC gold set (step 12).

**After his answer:** close Gate 3, then Phase 4: every test from a clean copy (`scripts/run_tests.py`, about 45 minutes), tag, regenerate every number and figure, the paper.

- **Graph:** release of 2026-12-29 (ontology 0.15.0), no violation. The frozen model's links did not move (75 tables compared with `data/processed/kg/archive_v5_release_2026-12-26/`, largest difference 3e-16). Logs in
  `results/_kg_rebuild_2026-12-29/`.
- **Tests after the release (2026-12-29):** the 30 modules that read the graph, the ontology or the dashboards pass (`test_kg` needed one change: the graph now holds 96 communes, of which only the wells' 43 are covered by the
  restriction history). The other modules were not run again since 2026-12-27; the full run is step 13.
- **After a push:** run the pitfall scan (`python -m src.kg.oops_scan`). It sends the ontology to a public service, so it waits until version 0.15.0 is public. The last scan is of 2026-12-03.
- **Warning sheets:** `docs/warning_sheet/README.md`. **After 14 March 2027:** new pull, then `python -m src.explain.warning_forecast check`, once. The forecast file is never written again.
- **Still true:** the frozen model does not change; second check on unseen weeks in spring 2027; at most two test lanes, graph-heavy modules one at a time; no fits on the laptop.
- **Waiting for Assil:** the three questions above; a GPU; the defence date; opening `reports/dashboard_offline/index.html` with the network off.
- **Git:** pushed and merged on his word up to `dfdda3e` (2026-12-29). Later commits are local.

## Session of 2026-12-27 (superseded)

Follow `docs/final_plan.md` (its status table is current). Phase 2: **land cover is kept** (`docs/results_land_cover_v5c.md`); the final model is
`p5_H_D_cover_r1`, whatever the next fits show.

- **Phase 2 is done and Gate 2 passed on 2026-12-27** (`docs/final_plan.md`, "Gate 2"). Nothing runs on Kaggle or on the laptop.
- **Frozen:** tag `final-model-frozen` on `e22c883` (local). No model, setting or dataset changes any more. Hashes: `results/v5c/final_model_frozen.sha256`.
- **Next: Phase 3** (steps 7, 8, 9, 11, 12), once Assil has heard Gate 2. Step 11 (farms by commune, restriction days) needs no model.
- **Second check on unseen weeks,** once at least 4 weeks after 2026-12-27 have complete weather (better: spring 2027, with more validated values): a new
  dated snapshot of the three sources, `src.dataset.post_freeze build` for v5c, v5 and v4, then `src.analysis.post_freeze score --pull-date DAY --confirmed --after 2026-12-27`.
- **Tests:** never more than two lanes at once with a browser open; the graph-heavy modules one at a time (three lanes ran the laptop out of memory).
- **Waiting for Assil:** a GPU; opening `reports/dashboard_offline/index.html` with the network off; the AGROVOC gold set; the defence date; later, the
  paper's two framing questions.
- **Also done on 2026-12-27:** step 10 of the final plan, nitrates (`docs/results_nitrates.md`, `docs/notes/step17_subject_outputs.md`), brought forward while Kaggle ran.
- **Pushed** on Assil's word on 2026-12-27: `master_2026_fixes` up to `4f08756`. Later commits and the tag `final-model-frozen` are local: push only when he says so.

## Session of 2026-12-26 (superseded)

Follow `docs/final_plan.md` (its status table is current). **Phase 1 is done, Gate 1 passed on 2026-12-26.** Phase 2, step 4 (land cover in the
recharge) is built; its 12 fits are next.

- **Graph release rebuilt on 2026-12-26** (ontology 0.14.0, log in `results/_kg_rebuild_2026-12-26/`). The release behind every frozen v5 and v5c run is
  kept in `data/processed/kg/archive_v5_release_2026-11-28/` (graph, exports, controls). Arm D's edges are the same; recharge weights differ by at
  most 1e-16. If `src.kg.release.check` refuses the graph, the rebuild was interrupted: run `src.kg.build_kg`, `src.kg.apply_rules`, then
  `src.kg.export` and `src.kg.controls` for the three policies, all with `PFE_DATASET=v5`.
- **Fits:** `scripts/kaggle_cpu.py push --dataset v5c --steps p5_queue --budget 11 --env P5_CONFIRMED=1 --env P5_QUEUE_STEPS=p5_H --env P5_PARALLEL=4 --state-runs`
  (about 8 h). Whether it was pushed is said in the last line of this list.
- **When COMPLETE:** `pull --dataset v5c`, then `src.analysis.land_cover_reading` (environment in its docstring). It decides on validation weeks only; commit
  `docs/results_land_cover_v5c.md`, and only then run it with `--allow-test-period`.
- **If kept:** arm C needs the land cover of its whole weather cell (not written yet), then C and D without signs are refitted with it. If dropped, block
  `p5_G` is final. Then freeze, and only then pull the weeks after 2026-11-22 (Gate 2).
- **Waiting for Assil:** a GPU; opening `reports/dashboard_offline/index.html` with the network off; the AGROVOC gold set; the defence date; later, the
  paper's two framing questions. Pushed on 2026-12-26 on his word: `master_2026_fixes` up to `dda7d63` (`main` not touched).
- **State of the fits:** Kaggle kernel `pfe-v5c-cpu` version 3, block `p5_H`, started 2026-12-26 16:59 UTC (17:59 local), budget 11 h. It does not need the
  laptop. If the budget cuts it short, pull and push the same command without `--state-runs`: finished seeds are kept.
- **Memory:** the first full test run was stopped by the system because the laptop ran out of memory (two graph-heavy modules at once beside a browser and
  Discord). Run the heavy modules one at a time.
- **Tests, 2026-12-26 evening:** all 125 modules accounted for on the code of `f1a73e5`, in three runs: 124 pass, none failed, 1 excluded by
  design (`test_explain_report`, which reads the v4 graph). `test_kg_rules` now runs its blocks in two processes (≈ 7 min instead of ≈ 24).
  Logs: `results/_tests/suite_2026-12-26_{heavy,light}.txt`; the first 19 modules are in `results/_tests/20261226T165634062085Z_f1a73e5.json`.

## Session of 2026-12-24 (superseded)

Follow `docs/final_plan.md` (its status table is current). Phase 1 is nearly done.

- **Running:** Kaggle kernel `pfe-v5c-cpu` version 2, pushed 2026-12-24 ≈ 18:08 local, budget 11 h: `naive`, LightGBM (final and
  regimes), Pastas (training heads, reference start), LSTM (final and left-out wells) on v5c. It does not need the laptop.
- **When it is COMPLETE:** `scripts/kaggle_cpu.py status --dataset v5c`, then `pull --dataset v5c`; check that the settings equal
  v5's; compare with v5's baselines; then **Gate 1** in plain words to Assil.
- **Decided by Assil (2026-12-24):** the older side experiments are not refitted on v5c; they stay a labelled v5 round, and the
  final arms are refitted once, after the land-cover decision.
- **After Gate 1:** build item 18 of plan v3 §9 (land cover in the recharge): facts and rule in the graph, factors in the export,
  the two inputs of the bucket, the shuffled draws, tests; then 12 fits (≈ 8 h on Kaggle).
- **Careful:** `x` and `y` in `wells.parquet` are longitude and latitude, not metres.
- **Do not pull the weeks after 2026-11-22** before Gate 2 (plan v3 §9 item 17).
- **Waiting for Assil:** a GPU; opening `reports/dashboard_offline/index.html` with the network off; the AGROVOC gold set; the
  defence date; later, the paper's two framing questions.
- **Pushed** to `origin/master_2026_fixes` on 2026-12-24 at Assil's request (`main` not touched).
- **After the push (local commits only):** the quick test suite gave 113 passes and one failure, a test whose mocked build did not
  know the new end-of-build checks; fixed in `45f377b`. The four slow modules (test_cq, test_kg_rules, test_routing, test_twin) were not run.
- Assil may shut the laptop down: the Kaggle kernel does not need it.

## Session of 2026-12-22 (stopped ≈ 20:30 UTC at Assil's request: "write the plan ... then stop, commit and push then ill tell u what to do")

**Read `docs/final_plan.md`.** Assil approved it ("sounds good, let's start"). Its last section, "Next session, in this order",
lists the exact steps and commands. **Wait for Assil's word before starting.**

- **Running:** Kaggle kernel `pfe-v5c-cpu` version 1 (refit on the corrected dataset, block `p5_G`), still running at 20:25 UTC.
  Budget 11 h, so it ends on 2026-12-23 in the early morning (UTC). It needs neither the laptop nor a watcher, and its output
  stays on Kaggle. Nothing else runs.
- **Done today:** the data audit (`docs/data_audit_2026-12-22.md`), dataset v5c, the hybrid's forecast mode
  (`docs/results_forecast_v5.md`: it does not beat Chronos-2), the final plan.
- **On hold:** the paper's sentence that the data lack pumping information, until the refit is read.
- **Do not pull the weeks after 2026-11-22** before Gate 2 of the final plan (plan v3 §9 item 17).
- **Waiting for Assil:** a GPU (he is looking for one); opening `reports/dashboard_offline/index.html` once with the browser's
  network off; the AGROVOC gold set; the defence date; later, the paper's two framing questions.

## Session of 2026-12-18 (from ≈ 16:10 local = 15:10 UTC, "lets continue as usual")

**What happened overnight:** `r4bb`'s watcher reached its 16 h deadline at 09:27 UTC and force-stopped the session 14 min
into arm C's first final seed. D's tuning had settled on width 64 (≈ 30 min a fit), so its trials ended 06:01 UTC and its
re-selection 09:13 UTC. Both tunings are complete (`results/v5/hstgnn_{C,D}_tuning/best.json`): C trial 12 (width 32,
rf 156, 619 epochs; 3-seed validation median NSE 0.527), D trial 17 (width 64, rf 156, 691 epochs; 0.557). Balance 34.90
units (the black box cost ≈ 43, not ≈ 28).

**Pushed 2026-12-19 ≈ 00:50 UTC at Assil's request** (`20d54df..8a6c69f`, 44 commits, all as assil-bouzaine, no attribution trailers, no data; every tag already on GitHub). Gate R6's automated checks passed after Gate R5 (`8a6c69f`); only Assil's offline opening remains.
**State at ≈ 23:40 UTC:** nothing runs on Colab (balance 14.72 units). **R5.3 is complete and Gate R5 PASSED**
(`c2fbe10`; `docs/gate_r5_checklist.md`, verdict; step 16 note, last section): both models pass the deletion and
randomisation checks, but only the hybrid's explanations are exact and stable; the black box's Integrated Gradients do
not add up at some wells and its explanations on the two graphs are uncorrelated (−0.04 / −0.10) at equal accuracy.
**Gate R6 (from ≈ 23:40 UTC):** `tests.test_dashboard` (official run), `src.dashboard.offline` (rebuilt with the black-box
rows) and `tests.test_dashboard_offline` were run on the laptop (logs in the scratchpad: `gate_r6_*.log`); then **Assil
opens `reports/dashboard_offline/index.html` once with the browser in offline mode** (DevTools → Network → Offline) and
says whether every tab and page shows; then Gate R6's verdict in `docs/gate_r6_checklist.md`.
**Assil asked (≈ 23:00 UTC) to understand the results before deciding the paper's framing** (the two questions of
`docs/paper_v5_plan.md` §5); Claude gave him a plain-words overview and answered "so our research is no good?" (no: the
accuracy null is a carefully tested finding; the knowledge gives correct physics at no cost, better attribution in the
twin, and explanations that caught a shortcut). Ask the two questions again only when he says he is ready.
**R7.1** (post-freeze weeks): the 4th week after 2026-11-22 ends 2026-12-20; SAFRAN's lag puts the earliest pull ≈ 22–23
Dec, after Gate R6 (T133 report's commands; T134's rule: a frozen row stays only where a frozen prediction depends on it).

**The black box is done** (`r4bbf`, 15:39–19:30 UTC, ≈ 10 units; step 16 note, last section): validation NSE C 0.497,
D 0.581; drought C 0.222, D 0.062. Item 14 (exploratory): D vs C on the black box +0.101 [+0.049, +0.206], hybrid vs black
box −0.144 [−0.245, +0.126], both undecided. Reports regenerated (`222aecd`).

**Done this session (committed):** T134 reviewed and committed (`9937b89`; open point 3 amended: a frozen row stays only
where a frozen prediction depends on it, so the partial river weeks after each freeze come from the pull; step 16 note);
baseline report lists the black box on v5 (`89a2f05`); `tests.test_dashboard` pre-check passes (15 checks, 209 s; rerun
officially after Gate R5); **`r5bb`'s bundle pinned** (`results/_colab_cli/r5bb/gpu_bundle.zip`, built from clean
`89a2f05`, md5 0a72c258…).

**Also done (≈ 16:00–17:20 UTC, committed `fc0be31`…`f61ab31`):** `docs/paper_v5_plan.md` (the paper's move to v5, with
four points for Assil: how the two rounds appear, what stays in the thesis, the venue's limits, the front matter: **ask him
when he is back**, AskUserQuestion, recommendation first); **R7.2 pre-check** (the test runner had pinned v4 on every
module; now `--dataset`, default v5, with per-module declarations; 4 stale tests fixed, one of which could have written
the real `dataset_v5/meta.json`; ontology docs regenerated for 0.13.0; **119 pass, 1 excluded, 0 fail**; step 16 note,
last section); 28 v5 run folders rescored for their missing drought skill (GPU baselines, Chronos-2, 8 RQ2 runs:
imported before the climatology existed; other metrics identical). Finals so far: C validation 0.492 / 0.554 / 0.447 /
0.408 / 0.388 (Colab's own drought median NSE 0.222, exploratory), D seed 0 0.589; the same seed gives different numbers
than in the tuning (GPU non-determinism, step note). Balance 30.18 units at 17:22 UTC.

**When `r4bbf` ends** (`watch.log`: "final pull done", "stop exit 0"; `results/v5/hstgnn_C/`, `hstgnn_D/` with
`seed_0..4.{pt,parquet}`, `predictions.parquet`, `metrics_summary.csv`):
1. Run `/tmp/claude-1000/s/971967263960/scratchpad/post_finals/check_and_stage.py` if the scratchpad survives (checks the folders and stages r5bb's restore), else do it by hand. Item 14: check the seed files read in `arms_report` (code check done: `seed_<s>.parquet` = `code_bss, week, z`, scaled by
   the same `build_panel` mu/sd), then add to `configs/phase5_contrasts.json`: `planned_seeds` `"hstgnn_": [0,1,2,3,4]` and two
   exploratory rows (`hstgnn_D` vs `hstgnn_C`; `p5_M2_D_r1` vs `hstgnn_D`, regimes `[""]`, reconstructions `[1]`); run
   `arms_report`, `baseline_report`, `hydro_errors` (v5).
2. R5.3's black-box half: restore folder `results/_colab_cli/r5bb/restore/results_gpu/v5/hstgnn_{C,D}/` with `config.json`,
   `seed_0..4.pt`, `seed_0..4.parquet`, `predictions.parquet`; then `systemd-run --user --unit=colab-launch-r5bb
   systemd-inhibit --what=sleep:idle:handle-lid-switch --why="Colab R5.3 black box" bash
   "$PWD/scripts/colab_launch_retry.sh" r5bb l4 - 300 72 6 push-gpu --dataset v5 --steps r5_xai_bb --restore
   "$PWD/results/_colab_cli/r5bb/restore"` (D is width 64: ≈ 2–3.5 L4-hours); after the pull, `src.explain.r5_xai report`
   → Gate R5 criterion 3.

## Earlier START HERE (stop of 2026-12-18 ≈ 01:45 local = 00:45 UTC, at Assil's request: "check where we are and update everything so we continue next session then stop"; the laptop stays on)

**Running at the stop: only the black box `r4bb`** (Colab L4, unit `colab-launch-r4bb3`: the watcher pulls every 15 min and
stops the session after its final pull). No worker runs: neon finished T134 and its terminal (`t5m`) is closed.
- Arm C: tuning done (24 trials, last at 20:10 UTC), re-selection done at 21:22 UTC (`hstgnn_C_tuning/reselect.json`).
- Arm D: tuning since 21:22 UTC, 12 of 24 trials done at 00:02 UTC (≈ 12 min a trial; best validation median NSE so far
  0.552, trial 2).
- Still to come on Colab: D's last 12 trials (≈ until 02:30 UTC), D's re-selection (≈ 1.2 h, like C's), then the finals:
  5 seeds of C, then 5 of D. **Expected end ≈ 05:00–07:00 UTC.**
- One pull timed out at 00:15 UTC (`colab ssh timed out after 60 seconds`); the 00:30 pull worked. The local `colab exec`
  client lost its connection at 18:51 UTC (`exec.log`), as expected: the job runs detached on Colab, and the pulls are
  what matter.
- **The watcher's deadline is 09:20 UTC** (16 h after 17:20 UTC). At that time it pulls once more and force-stops the
  session, finished or not. If the finals are still running near 08:30 UTC:
  - stop the old unit with `systemctl --user stop colab-launch-r4bb3`. That kills only the watcher; the launcher `exec`s
    into it, and the job on Colab is detached.
  - Start a new watcher before 09:20 UTC: `systemd-run --user --unit=colab-watch-r4bb systemd-inhibit
    --what=sleep:idle:handle-lid-switch --why="Colab black box (r4bb)" bash "$PWD/scripts/colab_watch.sh" r4bb 900 6`.
- Colab balance: 74.48 units at 18:56 UTC. At ≈ 2.7 units/h, ≈ 40–45 units should be left when `r4bb` ends.

**T134 is done but not yet reviewed.** Neon wrote its report at 20:42 UTC (`results/_agents/reports/T134.md`). The edits
are **uncommitted** in 4 files: `src/dataset/pumping.py`, `src/dataset/post_freeze.py`, `src/analysis/post_freeze.py`,
`tests/test_post_freeze.py` (+468/−104). What the report claims:
- **Fix 1:** with a `post_freeze` record in `meta.json`, `seasonal_drinking_water` sums each calendar year only up to the
  frozen tables' last weeks. Without the record it is byte-for-byte unchanged (checked on v5 and v4).
- **Fix 2:** `merge_post_freeze` keeps every frozen table whole up to its own last week (`frozen_last_weeks` in the
  record).
- **Fix 3:** the skill reference is `src.models.naive.climatology` on the frozen v5 heads (difference 0.0 against
  `results/v5/naive_climatology`).
- **Real-data check through 2026-12-20:** the replay of the past fails without fix 1 (0.348 m v5, 0.305 m v4) and passes
  with it (1.2e-5 m v5, 6.2e-6 m v4). `test_post_freeze` takes 3 min 12 s, `test_routing` 1 min 23 s; both pass.

Its three open points, to settle in the review:
1. `response.py:panel_arrays` takes winter-month means per calendar year. This matters only for `--pumping split`
   checkpoints, and none of R7.1's models uses one; the file was outside the brief.
2. Sparse frozen tables (`placeholder_weeks`, `restrictions_weekly`) end at max(base last week, their own last week).
3. v5's 2-day river row of 2026-11-29 is kept frozen. So v5 models see a 2-day mean in the window's first week, while v4
   gets the full 7-day row (the size is recorded in `shared_max_diff`).

**Next session, in order:**
1. **Review T134:** diff against `.agents/briefs/T134_post_freeze_fixes.md`, decide the three points above, rerun
   `tests.test_post_freeze`, then commit, naming the worker.
2. **The black box:** follow the "When the black box ends" steps in the 2026-12-17 (≈ 17:45) block below: checks, item
   14's contrasts, the `r5bb` L4 session for the black-box half of R5.3, `r5_xai report`. Then give **Gate R5**'s verdict.
   Build the `r5bb` bundle only after T134 is committed, so the tree is clean. The `r5bb` command there now gives its
   watcher 6 h instead of 4, because the step takes 1–3.5 L4-hours plus setup.
3. **Gate R6:** run `tests.test_dashboard`, regenerate the offline backup with the black-box rows, then Assil opens it
   once in the browser's offline mode.
4. **R7.1** after Gate R6 (≥ 4 post-freeze weeks; the T133 report's commands), then R7.2 (full `scripts/run_tests.py`,
   tag `thesis-technical-freeze`; push only on Assil's word).
5. Then the paper, from v4 to v5.

Nothing is pushed: the branch is ahead of `origin` and waits for Assil's word. `docs/v5_plan.md` R5.3 and R7.1 statuses
were updated at this stop.

## Earlier START HERE (stop of 2026-12-17 ≈ 20:40 local: Claude at ≈ 90 % of its 5-hour window; the laptop stays on overnight, Assil's word)

**Running when Claude stopped:** the black box `r4bb` (Colab L4; trial 19 of arm C done at 19:08 UTC, then D's 24 trials and
the finals; expected end ≈ 02:30–04:00 UTC; its watcher pulls and stops the session), and **T134** (neon, terminal `t5m`:
the three post-freeze fixes; its report `results/_agents/reports/T134.md`; its edits stay **uncommitted until Claude reviews
them**). Colab balance 74.48 units at 18:56 UTC.

**Done this session (all committed):** ladder L3–L5 pulled, replayed (30/30 within 8.5e-6 m) and read; R5's case studies
read (the river shortcut); plan v3 §9 items 11–14; T130 (hybrid benchmark: passes), T131 (black-box benchmark code + GPU
step), T132 (offline backup with R5), T133 (post-freeze code; a cold rebuild of v5 with its builder is byte-identical but
for dates and paths); the post-hoc river-sign run `p5_S1` and its reading (no accuracy cost, the shortcut gone, the right
reason not recovered); `src/analysis/r5_river_shortcut.py`; Gate R5 and R6 checklists; explainer.

**Next session, in order:**
1. **Review T134** (diff against `.agents/briefs/T134_post_freeze_fixes.md`; rerun `tests.test_post_freeze`; commit naming
   the worker). Until it is committed, build any Colab bundle from a clean tree (`git stash` is not for workers' files:
   commit first, or pin a bundle from a `git worktree` of HEAD with `data/` and `results/` linked in).
2. **The black box:** the "When the black box ends" steps below (checks, item 14's contrasts, the `r5bb` L4 session for
   the black-box half of R5.3, `r5_xai report`), then **Gate R5**'s verdict (`docs/gate_r5_checklist.md`).
3. **Gate R6:** `tests.test_dashboard`; regenerate the offline backup after the black-box rows; Assil opens it once in the
   browser's offline mode.
4. **R7.1** (as soon as Gate R6 passes, ≥ 4 post-freeze weeks): the commands at the end of `results/_agents/reports/T133.md`
   (snapshots, two builds, `post_freeze score --confirmed`); then R7.2 (full `scripts/run_tests.py`, tag
   `thesis-technical-freeze`).
5. Then the paper: move `paper/` from v4 to v5 (results, R5's reading, the river shortcut and its sensitivity).

## Earlier START HERE (session of 2026-12-17, from ≈ 17:45 local, on the laptop; R5 under way)

**Machine:** back on the **laptop** (i3-7020U, 4 threads, 11 GB; battery reads 0 %: mains only, never unplug during a job).
**Workers: agy only** (Assil, 2026-12-17: "only agy not codex"); two agy workers in parallel (`neon`, `neon2`) on non-overlapping files, one Gemini 5-hour window between them (stop at 70 %). agy stops at permission prompts: `hc read --lines 60 <terminal>`,
then `hc send --force <terminal> "1"`.

| What | State (2026-12-17 ≈ 18:10 local) | Next |
|---|---|---|
| Black box `r4bb` (L4, bf16, 5 seeds) | **running since 17:27 UTC** (L4 at try 4, 17:18 UTC; the first `colab exec` lost its connection at its setup command, as on 2026-11-28: the stuck client was killed by PID and the job pushed again to the same session; the study `hstgnn_C` reopened from its journal); watcher in unit `colab-launch-r4bb3` (pull every 15 min, stop after the final pull); 2.73 units/h | ≈ 10 h, ≈ 28 units once it starts; the laptop must stay on. If the session must end: stop the watcher, last pull, copy `results/_colab_cli/r4bb/state/.../hstgnn_*_tuning/study.log` into the restore folder, `colab_cli stop r4bb` (as on 12-14) |
| Ladder L3–L5 (Kaggle version 4) | ✅ complete: replay 30/30 within 8.5e-6 m; 0 wrong signs; `docs/results_arms_v5.md` no pending run; reading in the step 16 note | — |
| R5.2 case studies | ✅ read (step 16 note, 2026-12-17): sound reasons where the ontology fixes the sign; a likely **shortcut** through free-signed river links behind the 2023 Pliocene rises (negative river gains, the Agly's 2023 collapse); Gate R5 criteria 1–2 met (`docs/gate_r5_checklist.md`) | Assil chose the post-hoc sensitivity (plan v3 §9 item 12): running, row below |
| R5.3 explanation benchmark | ✅ hybrid half (T130, `d24f1ce`; passes: fidelity exact, deletion better than chance 31/33, randomisation check passes); ✅ **T131** (`f296af5`): the black-box half's code + GPU step `r5_xai_bb` (≈ 1–3.5 L4-hours depending on the black box's chosen width and receptive field) | when `r4bb` ends: a restore folder with `hstgnn_C`/`hstgnn_D`, an L4 session, `push-gpu --steps r5_xai_bb`, then `r5_xai report` → Gate R5 criterion 3 |
| R6.2 offline backup | ✅ T132 (`7c583fd`): the main model's explanations, the 42 case studies EN/FR, the benchmark; `docs/gate_r6_checklist.md` | open `reports/dashboard_offline/index.html` once with the browser in offline mode (DevTools → Network → Offline; not Wi-Fi off while Colab jobs run); regenerate it after the black-box rows land (`python -m src.dashboard.offline`); Gate R6 after Gate R5 |
| R7.1 post-freeze check | plan v3 §9 item 13 committed (`777d695`; Assil: "don't care about when, just let's finish" → pull as soon as Gate R6 passes, ≥ 4 post-freeze weeks); **T133** running (neon, terminal `t5k`, from 2026-12-17 ≈ 18:35 UTC: `PFE_DATASET_DIR`, SAFRAN snapshots, append builder, scorer; no network for the worker) | review T133; the pull and scoring are Claude's, after Gate R6 |
| Post-hoc river-sign sensitivity `p5_S1` (plan v3 §9 item 12) | ✅ done 2026-12-17 (pulled 18:56 UTC, session stopped; replay 10/10 within 1.8e-5 m): no effect of interest on accuracy (+0.008), F and TOR3 repaired, the 2023 rises lose their river credit without it moving to pumping (step 16 note, `docs/r5_river_shortcut_v5.md`) | — |

**When the black box ends (≈ 04:00–06:00 UTC on 2026-12-18; its watcher pulls and stops `r4bb` by itself):**
1. Check `results/_colab_cli/r4bb/watch.log` ("final pull done", "stop exit 0") and `results/v5/hstgnn_C/`, `hstgnn_D/`
   (5 `seed_k.pt` each) plus `hstgnn_C_tuning/best.json`, `hstgnn_D_tuning/best.json`.
2. Plan v3 §9 item 14: check the black box's prediction files have the format `arms_report` reads, then add its two
   contrasts to `configs/phase5_contrasts.json` (`hstgnn_` seeds 0–4 in `planned_seeds`) and run `arms_report`; also
   `src.analysis.baseline_report` and `src.analysis.hydro_errors` (black-box rows).
3. The black-box half of R5.3 (T131's code, once reviewed and committed): a restore folder
   `results/_colab_cli/r5bb/restore/results_gpu/v5/` with the files T131's report lists (`hstgnn_C`, `hstgnn_D`); a GPU
   bundle from a **clean** tree pinned at `results/_colab_cli/r5bb/gpu_bundle.zip` (workers edit `src/`; `push-gpu` uses a
   pinned bundle when one is there); then `systemd-run --user --unit=colab-launch-r5bb systemd-inhibit
   --what=sleep:idle:handle-lid-switch --why="Colab R5.3 black box" bash "$PWD/scripts/colab_launch_retry.sh" r5bb l4 - 300
   72 6 push-gpu --dataset v5 --steps r5_xai_bb --restore "$PWD/results/_colab_cli/r5bb/restore"`; after the pull,
   `src.explain.r5_xai report` → Gate R5 criterion 3 (`docs/gate_r5_checklist.md`).
4. If a `colab exec` client loses its connection at its first setup command (seen 2026-11-28 and 2026-12-17): the
   runtime stays IDLE with no remote runner (`colab_cli status NAME`); kill the stuck client by PID and push the same job
   again to the same session before the watcher's next pull.

## Earlier START HERE (stop of 2026-12-14 ≈ 15:45 local, Assil closes the PC; Gate R4 passed, R5 started)

**Gate R4 PASSED (2026-12-14)** (`docs/gate_r4_checklist.md`, "Verdict"): criterion 1 (`docs/results_arms_v5.md`: 10/10 seeds in
M1, M2, M4, 5/5 per M3 control, 0 support mismatches), criterion 2 (`docs/rq2_signs_v5.md`: 64 runs, 0 wrong hard signs),
criterion 3 in its same-machine form (plan v3 §9 item 10, Assil): all 620 Colab seeds replay at 0.000 m on Colab AMD EPYC 7B12
(`results/v5/_diag/replay_check/replay_check_v5_colab_7B12.csv`), all 190 Kaggle seeds within 8.5e-6 m on the desktop; the
cross-CPU gaps of 10 M1 refit seeds (1.1–5.3e-4 m) reported. **The reading of R4** (exploratory) is in the step 16 note, last
section: no accuracy gain from the knowledge (B vs A slightly worse, D vs C undecided, D not better than control graphs, worse
than C on left-out wells); hard sign rules cost no detectable accuracy while unconstrained runs get 18–53 % of their recharge
and pumping responses wrong-signed; graph arms (D 0.12, C 0.16 drought NSE) within the v5 baselines' range (LSTM 0.22).

**New machine (2026-12-14):** a desktop, Intel Core i5-10400F (12 threads), 15 GB RAM, **NVIDIA RTX 2060 6 GB**; same home
folder and tools. The RTX 2060 cannot take the black box (8.2 GB peak, no bf16) and CPU fits stay on their machine types:
**CUDA PyTorch (~3 GB) not installed; ask Assil again when the black box is trained** (R5.3 explanation benchmark).
**Workers: agy only** (Assil, 2026-12-14). **T129 done** (neon; reviewed and committed `9028ad2`): the dashboard's test
windows are open (`TEST_WINDOWS_OPEN = True`), closed state still tested, main model `p5_M2_D_r1` preselected; neon closed. agy
(`--mode auto --sandbox`) stops at a permission prompt before most shell commands: read the request with `hc read --lines 60
<terminal>`, answer `hc send --force <terminal> "1"` (once); the per-conversation allow ("2") did not stick for `rg`.

**Stop of 2026-12-14 ≈ 15:40 local (Assil closes the PC).** Nothing runs on Colab (balance 78.30 units, 0 sessions).
| What | State | To do next session |
|---|---|---|
| Black box `r4bb` (L4, bf16, 5 seeds) | **stopped on purpose** (its exec client lives on this PC); arm C's journal has **12 complete trials + trial 12 RUNNING** (re-run with its settings on resume), best validation median NSE 0.599; journal copied to `results/_colab_cli/r4bb/restore/results_gpu/v5/hstgnn_C_tuning/study.log` | resume (≈ 10 h, ≈ 28 units; keep the PC on): `systemd-run --user --unit=colab-launch-r4bb3 systemd-inhibit --what=sleep:idle:handle-lid-switch --why="Colab black box (r4bb)" bash "$PWD/scripts/colab_launch_retry.sh" r4bb l4 - 300 72 16 push-gpu --dataset v5 --steps "hstgnn_tune:C hstgnn_tune:D hstgnn:C hstgnn:D" --env HSTGNN_AMP=bf16 HSTGNN_N_SEEDS=5 --restore "$PWD/results/_colab_cli/r4bb/restore"` (uses the bundle pinned in `results/_colab_cli/r4bb/gpu_bundle.zip`; check the first trial line says trial 12) |
| Ladder L3 (2 seeds), L4, L5 | Kaggle `pfe-v5-cpu` version 4, runs on Kaggle (independent of this PC) | `PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m scripts.kaggle_cpu status --dataset v5`, then `pull --dataset v5` (its `replay_check` step fails: bundle built before the fix); then `scripts.replay_check_v5 p5_L3_r1 p5_L4_r1 p5_L5_r1 --tol 1e-4 --out results/logs/replay_check_v5_ladder.csv`, `src.analysis.rq2_signs_v5`, `src.analysis.arms_report` (ladder rows) |

**Next:** read the case studies (flagships b and c, the sample, the mitigations) and write the R5 reading; R5.1 explanations and CQ10
facts of the main runs; the Kaggle pull; the black box's pull and its reports; the explainer (R4 chapter done today).

## Earlier START HERE (stop of 2026-12-08 ≈ 00:50 local at Assil's request, "stop here"; R4 still running overnight)

**State at the stop (23:50 UTC on 12-07):** the R4 runs and their watchers keep going as planned below (not stopped: the
watchers make the final pulls and stop the sessions; stopping them would leave sessions billing or lose results). The
black box `r4bb` is still queued (starts by itself when `r4m1`, `r4m2`, `r4m4` end, ≈ 04:00 UTC; ≈ 12.5 h, ≈ 34 units).
Stopped on the laptop: the Neon worker (closed after it finished T128) and Claude's waiter. Balance 89.82 units at 23:10
UTC. Nothing pushed (local commits since `47ce904`).
- **T128 done by neon, NOT yet reviewed or committed:** the dashboard's what-if tab (R6.1 tab 4). Uncommitted files:
  `src/dashboard/whatif_tab.py` (new), `src/dashboard/app.py`, `src/dashboard/README.md`, `tests/test_dashboard.py`;
  report `results/_agents/reports/T128.md` (13 dashboard checks pass, 144.8 s). Next session: review the diff against
  `.agents/briefs/T128_dashboard_whatif_tab.md`, rerun `PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m
  tests.test_dashboard`, commit naming the worker.
- `docs/rq2_signs_v5.md` (untracked) is the early criterion-2 look on 16 runs; the full run in the morning rewrites it.
- **Early looks at Gate R4 (16 complete runs, step 16 note, last section):** criterion 2: 0 wrong signs on every hard run;
  criterion 3: 280 of 280 seeds replay within 1e-4 m (largest 8.2e-5 m: a narrow margin, see the note).
- **Then the morning list below**, unchanged (pulls, Kaggle, `p5_M4_choice.json`, Gate R4's three checks on every run,
  the reading).

## Earlier START HERE (end of the session of 2026-12-07, ≈ 21:00 local; R4 running overnight)

**Running overnight (everything detached; the laptop must stay on, plugged in and online: the watchers run on it).**
Check with `systemctl --user list-units 'colab-*'`, `timeout 120 colab sessions`, `timeout 60 colab usage`.
| What | Where | Started (UTC) | Expected end (UTC) | Then |
|---|---|---|---|---|
| M2 (D vs C), then CPU baselines (naive, LightGBM, Pastas starts + reference) | Colab high-mem `r4m2` (AMD EPYC 7B12) | 19:01 | ≈ 03:00 | watcher pulls, stops |
| M1 (B vs A) | Colab high-mem `r4m1` | 19:10 | ≈ 04:30 | idem |
| M4a → `p5_M4_select` → M4b | Colab high-mem `r4m4` | 19:19 | ≈ 03:00 | idem |
| GPU baselines (LSTM, ST-GNN, Taccari finals + regimes, Chronos-2 ×3) | Colab L4 `r4g` | 18:36 | ≈ 00:30–01:30 | idem |
| K_ref, M3, M5, M6, L (220 seed fits) | Kaggle `pfe-v5-cpu` version 3 | ≈ 18:05 | ≤ 05:05 (11 h budget) | `kaggle_cpu pull --dataset v5`; push again if blocks remain |
| Black box: `hstgnn_tune:C hstgnn_tune:D hstgnn:C hstgnn:D` (bf16, 5 seeds) | Colab L4 `r4bb`, queued (unit `colab-launch-r4bb`) | when the 4 R4 Colab units end | ≈ +12.5 h | idem |
A seed fit takes ≈ 15 min on the high-mem CPUs (≈ 1.3 × the TPU's). Logs: `results/_colab_cli/<name>/launch.log`, `watch.log`.
Rate tonight ≈ 3.5 units/h; balance 100.08 at 19:20 UTC.

**Tomorrow, in order**
1. Check every R4 session ended and was pulled (`watch.log`: "final pull done", "stop exit 0"); `PYTHONIOENCODING=utf-8
   PFE_DATASET=v5 .venv/bin/python -m scripts.kaggle_cpu status --dataset v5`, then `pull --dataset v5` (push again with the
   same command if its blocks are unfinished).
2. Copy `results/_colab_cli/r4m4/state/results_cpu/v5/p5_M4_choice.json` to `results/v5/` (the importer copies run folders only).
3. **Gate R4** (`docs/gate_r4_checklist.md`): `PFE_DATASET=v5 .venv/bin/python -m src.analysis.arms_report` (criterion 1;
   bootstrap ≈ 25–40 min), `-m src.analysis.rq2_signs_v5` (criterion 2), `-m scripts.replay_check_v5 --tol 1e-4 --workers 3`
   (criterion 3, plan v3 §9 item 9). Then `-m src.analysis.v4_v5_table`, `-m src.analysis.phase4_figures` (v5), the baseline
   reports (`src.analysis.baseline_report`, `src.analysis.hydro_errors`).
4. The reading (step 16 note; tell Assil in plain words); every drought number labelled exploratory (plan v3 §0 point 2).
5. After Gate R4: `PFE_DATASET=v5 .venv/bin/python -m src.explain.case_studies --allow-test-period` (R5's pre-registered
   cases, plan v3 §9 item 7), the result graphs, the dashboard's test windows.

**Decided today by Assil** (plan v3 §9): item 6 R4's primary families on three high-mem CPU sessions (no TPU capacity; ≈ 7
units instead of ≈ 25); item 9 replay tolerance 1e-4 m across CPUs (1e-5 m on the same machine type). **Written by Claude
before any result:** item 7 (R5's case studies and mitigations), item 8 (the black box's run settings, as costed).

**Done today (all committed and pushed on 2026-12-07 ≈ 21:10 local at Assil's request: `a2658ce..dd39839`):** launch fixes (bundle selections, RQ2 config, daily
SAFRAN, `p5_queue2`, interim pulls without contributions, the retrying launcher, split uploads, pinned GPU bundles); workers
T120 (black-box settings), T121 (CQ16 potential), T122 (`rq2_signs_v5`), T123 (`replay_check_v5`), T124 (`v4_v5_table`), T125
+ T127 (`case_studies`), T126 (v5 figures); Gate R4 checklist; explainer. Workers closed (Neon ≈ 20 %, Sol ≈ 10 % of their 5-h
windows).

## Earlier START HERE (end of the session of 2026-12-05, ≈ 23:20 local)

**State at the stop**
- **Gate R3 PASSED** (2026-12-05): twin v2 base cell, D's pumping-contribution error below C's in **30 of 30** worlds
  (one-sided sign test p = 9.3e-10; median error C 0.335, D 0.229, oracle T 0.218; seed spread D 0.007, C 0.017; drought
  log RMSE D/C −0.035, interval across 0). `docs/results_twin_v5.md`, `docs/gate_r3_checklist.md`, step 16 note (last
  section), explainer updated.
- **Twin v2 complete** (base 30 worlds + slices 4 × 10): finished on `dg` at 22:04 UTC; the watcher pulled at 22:10 UTC
  and stopped the session (watch log: "final pull done", "stop exit 0"; unit `colab-watch-dg` inactive). Report
  regenerated with both runs; the slices are read in the step 16 note (last section): D below C in 10 of 10 at π 0.1,
  π 0.5 and with independent timing, 9 of 10 in G with its margin almost gone (the stated limit). **Nothing is running**
  (no Colab session, no Kaggle kernel, no worker, no laptop job).
- **Workers:** stopped at Assil's request after their tasks; T108–T119 all reviewed and committed; none open.
- **Git:** pushed at ≈ 21:20 local (branch and tag `analysis-plan-v3`); the 8 commits since (Gate R3, notes, explainer,
  decisions, the slices, this file) are **local**: push when Assil says so.

**Next session, in order**
1. **R4, the morning of 2026-12-06 (Assil's decision):** follow `docs/v5_runs.md` §7 exactly. Colab TPU `r4a`:
   `push-cpu ... --steps p5_queue --env P5_CONFIRMED=1 'P5_QUEUE_STEPS=p5_M1 p5_M2 p5_M4a' P5_PARALLEL=24`, its own watcher;
   then `rq2_soft_select` and M4b. Kaggle: `kaggle_cpu push --dataset v5 --steps p5_queue --budget 11 --env P5_CONFIRMED=1
   --env 'P5_QUEUE_STEPS=p5_K_ref p5_M3 p5_M5 p5_M6 p5_L' --env P5_PARALLEL=4` (one `--env` per value). CPU baselines on
   `r4a` after its queue; GPU baselines on an L4 `r4g` (`make_gpu_bundle.py`, the default `V5_STEPS`). Open the two
   workers at the start (rules) only if there is work for them.
2. **Black box:** full search space (plan v3 §9 item 2c) on an L4, after R4's Colab part (≈ 34 units).
3. Then R5 on the real runs: explanations (T110), black-box XAI and benchmark (T111, T113), case studies, what-if (T114,
   T118). Open the test windows (`TEST_WINDOWS_OPEN` in the dashboard, `--allow-test-period` in the what-if tools) only
   after R4's runs are scored.

**Open points (small)**
- `cq16_scenario.rq`'s `abstractionChangeM3` is the *potential* change (share × demand), not the applied one after
  clipping or with an empty facility pathway: word it as potential or add the applied value (ontology/query gates).
- CQ12 has no status query (the dashboard says so). The offline backup (`python -m src.dashboard.offline`, ignored by git)
  should be opened once in a browser before the defence. T110's four doubts (session log below).

**Compute:** Colab balance 102.93 units after the twin (118.65 at its start; ≈ 15.7 used). Colab CLI 0.8.1; `colab_cli` serialises its
`colab` calls (global lock); every long job gets `scripts/colab_watch.sh`. Kaggle v5 works (preflight passed; wheel
dataset `pfe-wheels-cp313-v5`).

**Waiting for Assil:** the Manouba papers (from the professor), the Track 1 pilot review, the AGROVOC labels, the
dashboard's French question titles, the defence date.

## Earlier START HERE (session of 2026-12-03; checkpoint ≈ 14:15 local)

**Running:** Colab `dg` (TPU v5e1, 24 vCPU, 3.43 units/h; up since 11:22 UTC): **twin v2** (`twin_v2_all`: the 30 base
worlds, then the 40 slice worlds, one forked child per world, 24 at a time) since **12:13 UTC**, from commit `98b67c5`
(bundle kept as `results/_colab_cli/dg/twin_v2_bundle_2026-12-03c.zip`); expected ≈ 5.2 h (base cell ≈ 3.5 h),
≈ 18 units. **If this session ends:** `.venv/bin/python -m scripts.colab_cli pull dg` (resumable: finished worlds are
kept; a re-push of `twin_v2_all` to `dg` skips them), then `stop dg`. Then `PFE_DATASET=v5 .venv/bin/python -m
src.analysis.twin_v2_report` → `docs/results_twin_v5.md`, Gate R3 criterion 4 in `docs/gate_r3_checklist.md`.
**Since 13:50 local:** T109 (baselines' panel and Taccari inputs: pumping before 2003 = training mean on v5; v5 panel caches rebuilt) and T107 (settings copier, CPU baseline steps, Pastas reference-only, v5 GPU list) committed; plan v3 §9 item 5; neon → T110 (R5.1), sol → T108 (Kaggle v5). **Black-box profile running on Colab `prof` (L4) since 13:03 UTC** (bundle with the committed code: `results/_colab_cli/prof/gpu_bundle_profile_2026-12-03.zip`); a background watcher pulls and stops it when the runner ends; **if this session ends first: `pull prof`, `stop prof`.**
**Since 13:20 local:** T103 (ladder options, CQ15 row, free canal sign; defaults bit-identical) and T106 (`arms_report`
for `p5_` runs, `configs/phase5_contrasts.json`, `rq2_soft_select`) reviewed and committed; neon now on T109, sol on T107.
Black-box re-timing: Colab had no L4 ("Service Unavailable"); a background loop retries every 5 min (session name `prof`,
GPU bundle built at ≈ 13:35 local); **if this session ends with `prof` up: pull it, then `stop prof`.**
Workers and their queue (briefs in `.agents/briefs/`): `neon` → T103 (ladder options, CQ15 row, free canal sign in
`hybrid_gnn.py`) → T109 (baselines' panel: pumping before 2003 unknown on v5) → T110 (R5.1 explanations of v5 runs, CQ10
facts); `sol` → T106 (`arms_report` for `p5_` runs, `configs/phase5_contrasts.json`, `rq2_soft_select`) → T107 (baseline
plumbing: settings copies, CPU steps, Pastas reference) → T108 (Kaggle for v5). **R4 scope decided by Assil**: lean
matrix (`docs/v5_runs.md` §6, plan v3 §9 item 4); blocks ready and locked (`P5_CONFIRMED=1` after Gate R3). Black box:
re-time on an L4 after T103 is committed (`make_gpu_bundle.py`, `colab_cli up prof --runtime l4`, `push-gpu prof
--dataset v5 --steps hstgnn_profile --env HSTGNN_PROFILE_ARGS="--grid crop"`), then the cost estimate for Assil
(Camber login promised by Assil).
**Done today:** the re-tune (winners A 0.591, B 0.632, C 0.641, D 0.640; 0 of 96 blown up; `docs/hgnn_tuning_v5.md`);
OOPS! (no critical pitfall, Gate R2 criterion 2 ✅); T100 black-box speed (crop default, bf16 option, checkpointing
option); T101 tuning report; T102 LWO assembly for Hybrid-GNN runs; T104 rung 1's pre-record fill; R4 plan draft
`docs/v5_runs.md` (decision for Assil); the queue reads the v5 runner; locked R4 framework in `run_v5_cpu.sh`; plan v3 §9
item 3 (ladder settings). **Twin incidents:** 24 separate processes ran the 47 GB runtime out of memory (≈ 2 GB each
before any fit) → one forked pool sharing the inputs; then every job failed on `sign_ref None` from best.json → resolved
in `_extract_setting_dict`. **Next:** Assil's R4 scope decision; black-box L4 re-timing (`hstgnn_profile`, ≈ 0.3 units)
and its cost estimate; T106 (R5.1) brief.

## Previous START HERE (state at the end of the session of 2026-11-28, ≈ 23:10 local time)

**State at the stop (2026-11-28 ≈ 23:10 local, Assil: "let colab runs continue tomorrow, free the resources"):** **nothing runs** (no Colab session, `colab sessions` empty, rate 0.00/h; no watcher, no worker, no laptop job). Balance **144.91 units**. Everything committed (not pushed). The re-tune was stopped on purpose (SIGTERM after a SIGINT that the bash background jobs ignored) and pulled: its journals are in `results/_colab_cli/dg/state/results_cpu/v5/hgnn_<arm>_tuning/study.log` (A, C, D: 24/24 trials; B: 22/24, trials 22–23 RUNNING; **0 of 94 finished trials blown up**, worst 0.38; best single-seed A 0.593, B 0.656, C 0.653, D 0.651; no re-selection fit finished yet). The black-box timing (`prof`) crashed at its first bf16 variant (`addmm_sparse_cuda` has no BFloat16) after timing two variants: arm C heavy 4.57 s/step as now, **3.06 s/step with the 1990–2001 weeks cropped (−33 %; peak 14.8 → 10.0 GB; scored weeks equal to 9e-5, TF32 rounding)** (`results/v5/_diag/hstgnn_profile/NVIDIA_L4.json`).

**Next, tomorrow (plan v3 §9):**
1. **Resume the re-tune under the same name** (the stage's state carries the journals): `.venv/bin/python -m scripts.colab_cli up dg --runtime v5e1 --require-cpu-model "AMD EPYC 7B13"`, then `push-cpu dg --dataset v5 --steps hgnn_tune --budget 3`. B's two RUNNING trials are re-run with their sampled settings, then each arm's re-selection (seeds 1–2 of its top 3, 6 fits run one after the other in the launcher: ≈ 1–1.5 h with 20 of 24 CPUs idle; parallelising `tune_hgnn.reselect` first would cut it to ≈ 15–20 min). **Do not change `hybrid_gnn.build_parser` defaults before the resume** (the study identity includes them and would refuse the journals). Pull (the folders land in `results/v5/hgnn_*_tuning/` once `best.json` exists), stop; check C's 3-seed stability and the four winners; record them in plan v3 §9 and the step note.
2. **Twin v2** (Gate R3): rebuild the CPU bundle (it packs the new `best.json`), `push-cpu NAME --dataset v5 --steps twin_v2 --env TWIN_V2_SETTINGS=results/v5 --env TWIN_V2_PARALLEL=24` (30 worlds), then `twin_v2_slices`, then `src.analysis.twin_v2_report`.
3. **Black box:** make bf16 work (cast to float32 around the sparse mm in `TemporalGraphConv`, or autocast the TCNs only), add the week crop to `hetero_stgnn` with a test (exact on scored weeks), rerun `hstgnn_profile` (≈ 0.3 units on L4; an A100 run too if memory-bound), then bring Assil the full cost estimate before any restart. **GPU watchers:** the GPU runner ends with "== … done" / "files saved", not "steps ended"; the watcher of 2026-11-28 missed it and the L4 idled ≈ 40 min (≈ 1.5 units).
Workers `neon` and `sol` closed (their tasks reviewed and committed). Laptop: see "End-of-session checks" in the
session log below for the last test results. Everything is committed; **not pushed**: the commits of 2026-11-28 (13 ahead of `origin/master_2026_fixes` at the stop) and the tag `analysis-plan-v3` wait for Assil's word.

**Earlier list (2026-11-27; items 1–5 done or decided on 2026-11-28, item 6 in progress: Assil reviews the Track 1 pilot sheet; superseded by "Next, tomorrow" above):**
1. ✅ **Assil's two decisions, taken 2026-11-28 ≈ 13:00** (`docs/gate_r2_checklist.md`, "Decisions"):
   - **A. Gate R2 split** (the recommended option): R3 (tuning, twin v2, black box) starts once the Roussillon criteria
     pass; the Manouba graph, the AGROVOC scores and Track 1 finish in parallel. Order: T91 + rebuild, the two slow
     queries, OOPS!, then the `analysis-plan-v3` tag, then the tuning.
   - **B. Country-neutral rules and queries: declined** (keep them as they are): the reuse numbers (7/17 rule shapes,
     14/40 CQ queries) are reported as measured. Do not ask again.
2. **neon → T91** (CQ9 + CQ13; brief `.agents/briefs/T91_cq09_cq13.md`, still valid at ontology 0.12.0), then
   rebuild (`bash scripts/rebuild_release.sh v5 results/logs/rebuild_<date>`, ≈ 35 min; **keep a copy of the export
   folders before**, to compare contents, not only bytes) and the graph suites.
3. **neon or sol → T98** (twin v2 code; brief ready, design in `docs/analysis_plan_v3.md` §7.1). No twin run before
   Gate R2 (or its Roussillon part, if Assil splits it).
4. **AGROVOC matchers on Colab, blind** (before Assil's labels): rebuild the GPU bundle, then
   `colab_cli up agv --runtime l4`, `push-gpu agv --dataset v5 --steps "align:retrieval align:llm" --env
   ALIGN_TARGET=agrovoc` (outputs `results/v5/alignment/agrovoc_*`); pull, stop. Scoring waits for the labels.
5. **OOPS!** rescan (`python -m src.kg.oops_scan`; the service answered 503 twice on 2026-11-27).
6. Track 1: Assil reviews the pilot sheet; then the main run (28 papers, ≈ 4 h L4). Manouba: when the outline paper
   is downloaded, follow the proposal in `docs/notes/step16_v5.md` (R2.4, Manouba).

**Where we are in `docs/v5_plan.md`:** R0 ✅ · R1 ✅ (Gate R1 passed 2026-11-26) · R2 in progress:
- R2.1: Track 2 ✅ (eval F1 0.113; sample check: implied precision ≈ 0.17). Track 1: pilot ✅ (88 statements from the
  two pilot papers, `results/v5/extraction/track1_qwen3_pilot/`), review sheet for Assil ✅, main run ⬜.
- R2.2: CQ15 ✅ (validation fix and rule speed-up ✅ 2026-11-27); CQ10, CQ16 ✅ (T88, ontology 0.12.0); CQ9, CQ13 (T91) ⬜.
- R2.3: SAREF4WATR, ENVO, deeper SWEET ✅; GEMET ✅, SAREF4AGRI ✅, CLC (crop classes, data level) ✅; HCAT matchers ✅
  (SO1 table `docs/alignment_hcat_v5.md`); AGROVOC labels (Assil) ⬜ then the same matchers on AGROVOC.
- R2.4: pyLODE documentation ✅ (regenerated for 0.12.0); persisted store ✅; CQ timing ✅ (`docs/cq_timing_v5.md`);
  reuse report ✅ (regenerated); release rebuilt ✅ (2026-11-27T15:51:51Z, no violation); Manouba KG ⬜ (outline);
  OOPS! ⬜ (service down).
- R3: twin v2 design ✅ (plan v3 §7.1), code ⬜ (T98); black box ✅ code (T95); tuning ⬜ (after the tag).

**VPN (installed 2026-11-26 ≈ 19:45 at Assil's request):** `openvpn` 2.7.9 + `networkmanager-openvpn` 1.12.5
(pacman), NetworkManager profile **`Univ-Manouba`** imported from the university's `.ovpn` (certificate-based, server
`vpn-21584.cck.rnu.tn:1194`; `data-ciphers-fallback=AES-256-CBC` added for the old server). Connect:
`nmcli connection up Univ-Manouba`; disconnect: `nmcli connection down Univ-Manouba`. Use it only for Assil's
browser downloads (publishers allow IP access for Springer and Wiley; Elsevier/ScienceDirect is **not** subscribed
since 2017, so Chu 2026 and Jeong 2026 stay out of reach). The 23 open-access papers are blocked only for scripts,
not by the network. Never connect it while a Colab job is being pulled. **Test of 2026-11-26 19:47:** the profile loads, but the server (196.203.128.101, UDP 1194) answered "no route to host" from the home network: server down or the port blocked on that network; retry later or from another network, else ask the university's IT. The sudo password Assil gave for this
session is not stored anywhere (`sudo -k` run at the end).

**Waiting for Assil:**
1. **The Track 1 pilot review:** open `data/interim/track1_review_pilot.xlsx` (88 statements from the two pilot
   papers; sheet "Guide" says what to judge), choose `accept` or `reject` (+ a reason) per row, save, then tell Claude
   (it runs `python -m src.kg.track1_review import --worksheet data/interim/track1_review_pilot.xlsx --out
   data/interim/track1_review_pilot.csv` and the score). Worth checking first: statements about exchanges between two
   aquifers (Track 2's main confusion).
2. The AGROVOC labels (`data/interim/agrovoc_gold_worksheet.xlsx`, dev codes first; `import` after each sitting).
3. Papers: **Ferchichi et al. 2017** (Manouba aquifer, needed for R2.4's extent; doi:10.1007/s12517-017-3314-4; not open
   access (Crossref, 2026-11-28: only Springer's text-mining licence), so it needs the VPN); also **Saidi et al. 2017**, *Environmental Earth Sciences*, recharge areas of the same
   aquifer (HAL record hal-01591256; DOI given by a search as 10.1007/s12665-017-6840-1, unverified; HAL blocks
   scripts); Shapoori 2015 (VPN); `docs/papers_to_download.md`.
4. Later: the alignment ledger review; the defence date when known.

---

## Session log

### 2026-12-08 (Claude Opus 5.5, from ≈ 00:05 local = 23:05 UTC on 12-07; "let's continue where we left off")
- **R4 check at 23:07 UTC:** `r4g` (GPU baselines) finished; its watcher made the final pull at 21:59 UTC and stopped the
  session; the importer copied all 18 runs (LSTM, distance ST-GNN, Taccari finals + regimes, Chronos-2 ×3) and the tuning
  folders into `results/v5/`. Kaggle version 3 still RUNNING. Balance 89.82 units, rate 0.78/h (three high-mem sessions).
- **Colab ssh outage ≈ 22:10–23:05 UTC:** every `colab exec` client lost its connection ("Connection was lost": r4m2 at
  19:28 UTC, r4m1 and r4m4 at ≈ 22:29 UTC) and the watchers' pulls failed twice each (exit 255, then 1). Nothing lost: at
  23:08 UTC ssh worked again, all three runtimes still exist, their runners are alive and **their keep-alive cells still
  run** (the kernel process holds the two `launch.out` handles of the launcher cell), so the final-pull logic is intact
  (`pull` decides "final" from the remote runner, not from the local exec client). Progress at 23:09 UTC: M1 11 of 24 jobs
  done (8 running, 5 waiting; B's LWO folds take ≈ 203 min); M2 18 of 24 done (6 running, then the CPU baselines); M4a and
  `p5_M4_select` done, M4b 11 done (6 running, 1 waiting).
- **T128 (neon):** the dashboard's what-if tab (R6.1 tab 4), code only, tested on the smoke run with the test period
  closed; brief `.agents/briefs/T128_dashboard_whatif_tab.md`. Sol not opened (no easy task tonight).

### 2026-12-05 (Claude Opus 5.5, from ≈ 18:00 local; details as written during the session)
**Gate R3 PASSED (2026-12-05 ≈ 21:50 local):** twin v2 base cell, D below C in 30 of 30 worlds (p = 9.3e-10); `docs/results_twin_v5.md`, `docs/gate_r3_checklist.md`, step 16 note. The slices finished at 22:04 UTC (≈ 23:04 local); the watcher pulled at 22:10 UTC and stopped `dg` (balance 102.93 units); `twin_v2_report` rerun with both runs, the slices read in the step 16 note (D below C in 10 of 10 at π 0.1, π 0.5 and independent timing; 9 of 10 in G, margin 0.024) and committed. **Decided by Assil ≈ 21:55 local:** R4 starts **tomorrow morning (2026-12-06)** with the launch sheet (`docs/v5_runs.md` §7: Colab TPU `r4a` for M1, M2, M4a with a watcher; Kaggle for K_ref, M3, M5, M6, L); the black box gets the **full search space** after R4's Colab part (plan v3 §9 item 2c). Nothing more runs tonight except the twin's slices.

**Pushed ≈ 21:20 local at Assil's request:** branch `master_2026_fixes` (79 commits, up to `4f962f1`) and the tag `analysis-plan-v3`; authorship checked (assil-bouzaine only, no attribution lines, no data).

**Running:** twin v2 rerun on Colab `dg` (TPU v5e1, 24 vCPU, 3.43 units/h; balance 118.65 at the start), job
`twin_v2_all` started 2026-12-05 17:37 UTC from HEAD (`a64493d` code; expected ≈ 5.2 h, ≈ 18 units). Watcher
`colab-watch-dg` (systemd user unit, blocks sleep and lid suspend): pulls every 15 min, stops `dg` after the final
pull (log `results/_colab_cli/dg/watch.log`; `systemctl --user status colab-watch-dg`). Then `PFE_DATASET=v5
.venv/bin/python -m src.analysis.twin_v2_report` → `docs/results_twin_v5.md`, Gate R3 criterion 4. Colab CLI updated
to 0.8.1 (0.8.0 got HTTP 403 on ssh); `colab_cli` now serialises every `colab` call (global lock, `ad3a742`).
**Workers:** committed today after review: T111 (black-box XAI code), T112 (dashboard map + console), T113 (black-box
pumping split), T115 (dashboard explanations tab). **Assil ≈ 20:00 UTC: after the running worker tasks finish, stop the workers (no new task) and keep waiting for the Colab twin.** **Workers stopped ≈ 21:10 UTC (Assil's instruction), after T114, T116, T117, T118, T119 were reviewed and committed** (what-if engine, CQ10 < 1 s, in-memory console store, CQ16 crop scenarios, offline backup); nothing open. Earlier: **Running at ≈ 19:30 UTC:** `neon` → T114 (what-if engine,
`src/explain/whatif.py`, `configs/scenarios/`), `sol` → T116 (CQ10 provenance query < 1 s: bounded context copy in
`result_graph.py`). Review both reports when they arrive (`results/_agents/reports/T114.md`, `T116.md`). captum 0.9.0,
streamlit 1.68.0, plotly 7.2.0 pinned (`c781df0`).
**Kaggle v5 ✅:** wheel dataset `pfe-wheels-cp313-v5` (69 wheels); preflight `prepare_check` passed (kernel version 2,
19:03 UTC; version 1 failed on Kaggle dropping "+" from `torch-2.14.1+cpu`, fixed `d15d6b3`).
**Decided by Assil 2026-12-05:** the black-box tuning waits for Gate R3 (plan v3 §9 item 2b). **R4 launch sheet** ready:
`docs/v5_runs.md` §7 (dry-run counts: Colab 620 fits ≈ 17 units, Kaggle 220 fits ≈ 10.5 h).
Gate R3 checklist: criteria 1–3 ✅ (1 rerun after T103 recorded), 4 = the twin. Since 2026-12-03:
- **Twin v2 results LOST.** The `dg` run finished all 70 worlds (`kaggle_cpu_run.py exit 0` at 2026-12-03 16:50 UTC),
  then waited for the final pull; the session that was to pull it had ended, the local `colab exec` lost its
  connection at 17:56 UTC and Colab deleted the runtime (`results/_colab_cli/dg/exec.log`). ≈ 18 units spent for
  nothing. **To rerun** (same bundle `results/_colab_cli/dg/twin_v2_bundle_2026-12-03c.zip` or a fresh one from HEAD:
  T108/T110 do not touch the twin), **with a watcher that outlives the Claude session** (`systemd-run --user`: poll
  `status`, `pull` on end, then `stop`); laptop awake and plugged in. Waiting for Assil's go.
- `prof` (black-box L4 profile) was pulled 2026-12-03 14:22 and stopped; its reading is in commit `11e387e`.
- T108 (sol, Kaggle for v5) and T110 (neon, R5.1 explanations + CQ10 result graph) reviewed, tests rerun
  (`results/logs/review_2026-12-05/`), committed `c7d9339`, `b2db359`. T110's open points (report, "Doubts"):
  `average_forcing` mapped to `lulcw:TrainingSeasonalMean`; `startSdM` 0.0 on 1-seed runs; withheld statements get a
  plain notice; window SGI = mean of monthly SGI; the 26 Nov smoke run predates T74 (C2-1 canal slot drift, 0.567 m).

### 2026-11-28 (Claude Opus 5.5, from ≈ 12:50 local time)
- Assil: "before we continue tell me what do u need from me in easy words and give me instructions one by one and in
  each thing u need tell me why". Claude listed 5 items now (two decisions; the 2 Manouba papers; the Track 1 pilot
  review; the AGROVOC labels, dev first; optional VPN paper) and 3 later (ledger review, defence date, grant number).
  Checked first: Colab CLI, Earth Engine and Camber logins work; both worksheets still empty (0 of 88, 0 of 198).
- Decided by Assil: Gate R2 split (recommended); country-neutral rules and queries declined.
- VPN retried by Assil ≈ 13:32: timeout. OpenVPN log: UDP 1194 answered EHOSTUNREACH; `ping` gets "Destination Host
  Unreachable" **from 196.203.126.129**, a router in the university/CCK address block, so the VPN server itself is
  offline or cut off on the university side (also on 2026-11-26); another home network will not help. Ferchichi 2017 is
  not open access (Crossref: Springer TDM licence only). Colab paused during the attempt (no session), then resumed.
- Colab L4: "Service Unavailable" on assign (no L4 free) from ≈ 13:10; retry loop in the background.
- Assil ≈ 13:55: the Manouba papers (Ferchichi, Saidi) will come as files from his professor; he downloads them then.
  The Manouba graph (Gate R2 criterion 5, parallel part) waits for them. Next for Assil: the Track 1 pilot review.
- T91 (neon: CQ9 + CQ13, ontology 0.13.0) reviewed, quick tests rerun, committed `85f1bc3`. Release rebuilt
  (`results/logs/rebuild_2026-11-28/`): **2026-11-28T13:39:45Z, no violation**; rules 303 s (288,075 triples, as
  before), validation 894 s (690 s yesterday). Exports: contents equal to the pre-rebuild copies
  (`results/logs/rebuild_2026-11-28/before/`) up to 5.3e-16 relative on float weights; nodes and arm C byte-identical.
- **Bug found by the rebuild's CQ timing step:** `test_data_cq09` failed for every well: `cq09_restrictions.rq` read the
  resource and level codes (`skos:notation`) from the ontology, which the release store never holds (the fixture had
  passed because its store added the ontology network). Fixed (uncommitted until test_cq passes): the query carries the
  7 codes in OPTIONAL VALUES blocks; `test_cq09_codes` checks them against `lulcw.ttl`; the CQ9 fixture store is now
  facts-only (the old query fails it: negative control checked).
- cq04_status and cq07_status rewritten with `#bind-parameters` sub-selects (drafts in the scratchpad, copied to
  `results/logs/rebuild_2026-11-28/` when adopted); old-vs-new comparison on every data-check call running.
- T98 (neon: twin v2 code) done; its real-export check rerun after the rebuild (in progress). Gap to fix before any twin
  run: the `twin_v2` steps are in `run_v4_cpu.sh`, but `colab_cli push-cpu --dataset v5` runs `run_v5_cpu.sh`, and the v5
  CPU bundle does not pack `results/v5/*_tuning/best.json` (T98 report, doubt 1).
- Analysis plan v3 edited for the tag (not yet tagged): T uses D's settings; the twin generator's details (§7.1 point
  7); §8 items 8–9 (today's decisions). OOPS! still 503 (13:00, 14:20, 14:55).
- After the rebuild: all graph suites pass (test_release, test_store, test_export, test_inventory, test_controls, test_kg,
  test_kg_rules 1,011 s, test_cq 529 s, test_twin_v2 incl. the real v5 export check). cq04_status / cq07_status rewritten
  (identical answers on 438 / 845 calls; 3.82 s → 0.03 s, 0.61 s → 0.02 s); CQ timing on an idle laptop: 6,106 calls of
  35 files all < 1 s (a run sharing the CPU with two suites put five over 1 s). T98 reviewed; the twin steps moved to
  `run_v5_cpu.sh`, the v5 CPU bundle packs `results/v5/hgnn_*_tuning/best.json`. Commits `f7995b4`, `f13689d`.
- Assil ≈ 15:20: **OOPS! deferred** (go ahead, rescan when the service is back). **Roussillon part of Gate R2 passed.**
  Tag `analysis-plan-v3` set on `b9cb317` (local; push only when Assil says so).
- 16:17 UTC: `hgt` (Hybrid-GNN v2 tuning) ended, 5,151 s. The CPU importer skipped tuning folders; fixed (`kaggle_cpu.pull` copies `*_tuning` with `best.json`/`study.db`, as the GPU importer does; test in `test_kaggle_runner`). Pulled, imported from the archive, stopped.
- **The tuning blew up in about half of the fits** (negative validation NSE in 12/12/22/21 of 24 trials of A/B/C/D, many below −1,000); winners A 0.447, B 0.492, C 0.198 (seeds 0.04/0.40/0.16), D 0.558. Assil (AskUserQuestion): find the cause, fix, re-tune all 4; stop the black-box tuning (≈ 22–50 min per trial on L4, ≈ 35 h and ≈ 80 units for C+D) until a cheaper set-up is found.
- **Cause** (data only, `src/analysis/detached_pumping_check.py`): the detached imputed pumping (plan v3 §3.6) and the declared part form mirror-image ramps after 2012 under a long kernel, so the detached gradient has no finite target (cov/var ≤ −1 for 8–13 wells per arm and channel). Assil: **flatten invented years, train normally** (`--imputed-pumping flat`, default; `hidden` kept for the record). Plan v3 §9 (amendments after the tag) and §3.6 note; step note section "2026-11-28, evening". Tests: `test_hybrid_gnn` (new 3f), `test_tune_hgnn`, `test_twin_v2`, `test_kaggle_runner` pass.
- `src/models/hgnn_diag.py` (+ step `hgnn_diag` in `run_v5_cpu.sh`; importer copies `_diag`): re-runs 14 trial-seeds in both modes with loss and gain snapshots. Pushed to Colab `dg` at 21:55 local.
- Diagnostic done 22:13 local (981 s): **hidden 9 of 14 blown up (the tuning's values to the last digit), flat 0 of 14** (validation 0.50–0.62); C's former winner 0.565/0.526/0.528. Re-tune of A–D pushed on `dg` at 22:17 local.
- Black-box timing (`prof`, L4, 22:21 local): crashed at the first bf16 variant (sparse mm has no BFloat16 on CUDA); crop −33 % measured (above). L4 idle ≈ 40 min until noticed (the watcher's end markers were the CPU runner's).
- Assil asked whether v5 beats the main branch: not known yet: v5 has validation scores only (test scoring waits for Gate R3 by the plan); on validation v5 ≈ v4 (v4 D 0.62 with 10 seeds and early stopping on validation; v5 single seeds 0.38–0.66, fixed epochs). Main-branch drought test: D NSE 0.01 / skill 0.33, C −0.19 / 0.53, ensemble 0.14 / 0.51.
- ≈ 23:00 local, Assil: stop and continue tomorrow. Re-tune stopped and pulled (0 of 94 finished trials blown up), `dg` and `prof` stopped, no session left (144.91 units).

### 2026-11-27 (Claude Opus 5.5, from ≈ 15:10 local time)
- CQ15 validation fix applied and checked end to end (pySHACL with the real shapes file: the 3 planted gaps found at
  300 and 3,000 parcel-seasons in 2.2 s and 9.8 s); committed `c7cf39a` before any worker touched the shapes.
- Workers opened (space `sp9be5d05c0e222699a49c7ecee89e333e`): neon → T88, sol → T92 (GPT-6.1-Sol high checked).
  Sol asked whether it may create `configs/align_prompt_hcat.md` (named in the brief's design, missing from its file
  list): yes.
- Rule profile (`results/logs/diag_profile_rules_2026-11-27.log`): rules 645 s, of which the CQ15 rule 429 s. Cause
  (cProfile + piece-by-piece timing on samples, `scripts/diag_cq15_rule_{cprofile,parts}.py`): the soil-wetness
  OPTIONAL compared fresh variables in a FILTER, so rdflib ran the nested OPTIONAL and the FILTER for each of the 40
  candidate observations per parcel-season (27 ms each). A FILTER-based rewrite was slower (74 s vs 8.5 s on 300);
  the fix folds the cell lookup into the same OPTIONAL and joins on ?cell/?year in the patterns (1.5 s on 300, same
  triples, also for a parcel without a cell).
- T92 reviewed (tests rerun, hashes match) and committed; `align:<matcher>` steps; Colab `hcat` started.
- New lead code: persisted store (`src/kg/store.py`, `tests/test_store.py`: 7 checks pass), `kg_store()` uses it;
  `src/kg/cq_timing.py`.
- sol → T93 (reuse report).
- T93 committed; CLC: guideline pages from the Internet Archive (`land.copernicus.eu` unreachable), `configs/lu_clc.csv`
  decided, T94 (sol) wired it into the graph, committed.
- Colab `hcat`: fuzzy done; retrieval refused by the BGE-M3 commit check (sentence-transformers 5 leaves
  `_commit_hash` empty) → load from a pinned `snapshot_download`; importer copies alignment runs; LLM done; pulled,
  stopped. SO1 table (T96, sol) committed.
- T88 (neon) reviewed and committed (+ the generator's stale descriptions fixed by the lead); neon → T95.
- GEMET and SAREF4AGRI alignments (lead), committed; all ontology gates pass.
- Rebuild started (`scripts/rebuild_release.sh`, committed).
- Assil at ≈ 17:05: "if u finished in this session update handoff and close the workers, commit and push". T95 (neon,
  Hetero-STGNN) and T97 (sol, AGROVOC matcher inputs) reviewed (tests rerun) and committed; workers closed.
- **End-of-session checks:** release rebuilt (2026-11-27T15:51:51Z, no violation; rule outputs = previous release's up to
  8.6e-16 summation differences and version stamps; `edges_D` bytes changed in the three exports, contents checked by
  test_export). Suites passing: test_ontology, test_modules, test_kg (incl. the CLC data check), test_kg_rules,
  test_release, test_store, test_export, test_inventory, test_controls, the CQ data checks (inside the timing run),
  test_align_match, test_align_report, test_hetero_stgnn, test_gpu_steps, test_colab_gpu_v5. pyLODE docs and the reuse
  report regenerated. **Found:** the persisted (RocksDB) store is 2.5–6× slower on heavy CQ queries, so `kg_store()`
  is back to in-memory by default (`persisted=True` for the dashboard); `cq_timing --store memory|disk`. In memory,
  `cq04_status` (max 3.7 s) and `cq07_status` (1.1 s) exceed 1 s: next Gate R2 work (optimise; also time the 9 query
  files the data checks do not call). OOPS! rescan still pending (service 503).


### 2026-11-26 (night, Claude Opus 5.5, from ≈ 22:50 local time)
- T89 (sol) reviewed and committed (`9b6269b`); Track 1 passages rebuilt on the complete 30-paper set (453 passages;
  pilot = orders 1–2, 30 passages; main = 28 papers, 423 passages).
- T85 (neon, CQ15 in the graph, ontology 0.11.0) reviewed: results exact (13,260 LU-6 parcel-seasons = T76's
  statuses) but **graph validation 9 → 82 min**. Cause found (synthetic benchmark + per-shape profiler): rdflib orders a
  `FILTER NOT EXISTS` / `OPTIONAL` block's patterns without knowing the variables bound outside it, so the CQ15
  completeness check scans all 13,260 classifications for each of the 13,260 observations. A runtime-aware pattern
  order does not help (benchmark); the fix is to rewrite that one block (written, to apply first next session).
  T85 committed (`4535474`) after the lead's rerun of all nine graph suites (all pass).
- sol → **T90** (pyLODE HTML docs of the modules and profiles; pyLODE 3.6.1 installed by the lead as an isolated
  `uv tool`, because it would upgrade the pinned httpx2/httpcore2).
- Track 2 sample check done and committed (`e3f6a87`): implied precision ≈ 0.17 instead of 0.069; the main error is
  aquifer–aquifer leakage forced into `RiverExchange` (step16 note).
- CQ9 data: `src/ingest/vigieau_communes.py` → `data/interim/vigieau_communes_66.parquet` (226 communes × 6,054 days,
  SUP/SOU/AEP levels; committed `8f3daaa`). GEMET 4.2.3 and the CLC vocabulary saved from Internet Archive copies
  (`data/raw/vocab/`, logged) for the GEMET/CORINE alignments (lead, after T88/T91: they touch
  `ontology_modules.py`/catalog). OntoAligner 1.9.4 wheel unpacked for reading in `.agents/ref/` (its deps would
  downgrade huggingface-hub and add `datasets`: run it on Colab only).
- Briefs ready: **T88** (neon; updated: no release rebuild, T85 follow-ups, the SPARQL-in-shapes rule), **T91**
  (neon after T88: CQ9 + CQ13).
- Colab `t1pilot` (L4, ≈ 23:11–23:51 local, ≈ 1.5 units): Track 1 pilot done (30 pages, 88 statements, 0 invalid);
  pulled, session stopped; review sheet `data/interim/track1_review_pilot.xlsx` written for Assil.
- T90 + T90b (sol) committed (`4bf4df3`): pyLODE pages of the 7 modules and 3 profiles, 43 terms pyLODE omits listed
  from the source; `src.kg.ontology_docs --check` gate.
- Assil at ≈ 23:40: "once sol finishes update the handoff and stop": workers closed, nothing running, this file
  updated; nothing pushed.

### 2026-11-26 (evening, Claude Opus 5.5, from ≈ 17:50 local time)
- Assil: "before u start doing anything, give me what u need from me and guide me one by one until u don't need
  anything from me". Claude listed 9 items (now: Camber login, 4 quick decisions, the AGROVOC labelling rules;
  e-mails: the professor, SMNPR; homework: the gold set labels, 8 paywalled papers; later: Track 1 review, ledger
  review); retired from his list: the SHOULD/COULD CQ review (all 16 CQs are in the adopted v5 plan).
- Camber CLI login done by Assil (`camber me` works, user `assil0723`).
- Decided by Assil: **push only at the end of this session** (commit locally until then); **Manouba transfer from
  free data only** (no local data: Sentinel-2, WorldCover, ERA5-Land, published aquifer maps); **R1.1c skipped**
  (nitrate stays future work; maybe a dashboard layer in R6); **one gold-set annotator for now**; the **four AGROVOC
  labelling rules** (the plant; one concept covering a mixture; "Autre" → group concept, broadMatch; ignore the
  paperwork part, none only when nothing is said about the land), written in `docs/notes/step12_ontology.md`.
- Assil: **no e-mail to the professor** ("no need to send any email to my professor"); **public or private repository
  decided later, once there is a demo** ("don't bother urself with this kinda questions"): do not ask again (Gate 3
  point 17 and the professor's e-mail are off the waiting list). **No SMNPR e-mail either** ("don't write it, if we
  are not depending on them").
- **Gate R1 passed** (≈ 18:30): v5 rebuilt (new baseline with CQ15 in `meta.json`), then the audit's fresh rebuild:
  15/15 files byte-identical; release check OK; the gate's dataset tests pass (logs `results/logs/gate_r1_*`). The
  v5 panel caches (`results/v5/_cache/panel*.parquet`) had to be refreshed (their identity record holds
  `meta.json`'s hash): content identical. `openpyxl` 3.1.5 installed and pinned (gold-set worksheet, T81).
- Workers opened (space `sp34af9f51e4d6b4cc4d1eee9c657f4623`): `sol` (GPT-6.1-Sol high) → **T81** (the AGROVOC
  gold-set worksheet + import for Assil); `neon` (Gemini 4 Neon high) → **T82** (R2.1 Track 2: passages, prompt,
  dev/eval split fixed by Claude, the LLM runner with a stub, GPU step).
- **R2.3 started (lead):** SAREF4WATR v2.1.1 + ENVO 2026-10-23 alignment modules, deeper SWEET, 32 ledger rows (28
  asserted, 4 rejected), gate 8 extended to every SKOS mapping relation, meta 0.4.0; `test_ontology` passes.
  EuroCrops HCAT3 + French mapping pulled (183/198 codes; the gold of an RPG → HCAT experiment). GEMET and CORINE SKOS:
  Eionet unreachable from this network today (retry). **The graph release is stale** (ontology files changed): rebuild
  after the R2.2 terms (CQ15/CQ16), `PFE_DATASET=v5 .venv/bin/python -m src.kg.apply_rules` (≈ 10–15 min), then the
  exports and controls of the three policies and the graph test suites.
- T81 (worksheet; Assil's file `data/interim/agrovoc_gold_worksheet.xlsx` generated), T82 + T83 (Track 2 runner,
  fixes) and T84 (Colab GPU path for v5) reviewed and committed. R2.1 model-selection rule fixed before any output
  (step16 note: Qwen2.5-7B-Instruct, Qwen3-8B, OLMo-3-7B-Instruct on dev, best statement F1).
- **⚠ Colab session `ext` (L4, 2.33 units/h) RUNNING since ≈ 19:02 local** (job: `extract`, Qwen2.5-7B-Instruct,
  dev). If this session ends: `.venv/bin/python -m scripts.colab_cli pull ext`, then `stop ext` (never leave it
  billing). Then the other two candidates the same way (`EXTRACT_RUN=qwen3_8b_dev` with
  `EXTRACT_TEMPLATE_KWARGS={"enable_thinking": false}`, `EXTRACT_RUN=olmo3_7b_dev`), score each with
  `python -m src.kg.extract_llm score --pred results/v5/extraction/<run>/predictions_dev.json --split dev`.
- Workers now: `neon` → **T85** (CQ15 in the ontology and graph, then the release rebuild); `sol` → **T86** (OpenAlex
  harvest tool for Track 1; Claude runs it).
- ≈ 19:30: T86 committed; the real OpenAlex search ran (30 selected, `configs/track1_papers.csv`); PDF downloads
  running (`results/logs/openalex_download_2026-11-26.log`). Track 2 dev: **Qwen2.5-7B-Instruct statement F1 0.455**
  (P 0.417, R 0.500; commit `a09a354…`, unpinned run but main unchanged since 2025-01); Qwen3-8B (pinned
  `b968826…`) running on `ext`; OLMo-3-7B (`6e5971d…`) next. Track 1 schema and prompt committed (`02f8bf2`).
  Briefs ready: **T87** (sol, alignment scorer; running), **T88** (neon after T85: CQ10 + CQ16 + register codes).
  Eionet (GEMET, CORINE) still unreachable; the Manouba aquifer paper (Ferchichi et al. 2017,
  doi:10.1007/s12517-017-3314-4, open access) blocks scripts: on Assil's paper list.

### 2026-11-26 (Claude Opus 5.5, from ≈ 11:20 local time)
- Assil: "there is a bug fix folder start with that if those are valid bugs then continue the work as planned";
  Codex workers must use GPT Sol 6.1 high (not the global 6.2 default): spawned with `-m gpt-6.1-sol -c
  model_reasoning_effort=high`, status line checked ("GPT-6.1-Sol high"); memory updated.
- The "folder" is the file `docs/v5_bugs_to_fix.md` (audit of `720fb40`). Every item checked against code and data
  (`docs/v5_plan.md` §1b): all real. Item 1 (imputed pumping training the pumping gain): a linear probe loss shows a
  gradient change of 405 when only imputed pumping changes; the audit's fix leaves 273 (the 8-year kernel's memory);
  fixed by splitting each pumping stress into declared and imputed parts (imputed response with detached gain and
  kernel; pumping anomaly fixed in the loss before 2012): change exactly 0, values unchanged. New bug: v5 pumping 0
  for 1990–2002 (pumping table starts 2003, weather 1990) → now the well's training mean. Item 4: stage B = stage-A
  epochs then δ-only refinement (`--epochs-b`); held-out wells equal stage A bit for bit. Item 5.1 kernels bound;
  5.4/5.5 deferred to R2.2. All 7 checks of `tests.test_hybrid_gnn` and `tests.test_kernels` pass.
- Workers: neon → T71 (items 2–3), sol → T72 (BSS note, Gate R1 dataset tests on v5: all pass; committed), then T73.
- T71 (export units/overlies/basin canals, complete controls), T73 (v5 CPU path), T74 (v5 canal decision, ontology
  0.9.1, graph release 2026-11-26T11:26:11Z), T75 (unused-term review) reviewed and committed; lead follow-ups:
  multi-basin canal routing for controls, Taccari ignores v5-only relations.
- Plan v3 §8 decided by Assil (two AskUserQuestion rounds, every recommendation accepted): canal sign, pumping by
  declared facility-year (implemented: `pump_*_decl` arrays), twin criterion, CQ15, tuning budget per arm.
- Colab smoke run (v5e1, 0.12 units): ≈ 0.4 s/epoch on 1 thread; replay of its checkpoints on the laptop < 1e-5 m.
- R1.4: `src/ingest/gee_s2.py` pulled 142,282 parcel-years (8 min); logged in `data/README.md`.
- Arms A/B (facts, no graph) added to Hybrid-GNN v2; canal routing by basin node or plain node.
- Workers now: neon → T76 (CQ15 rule), sol → T77 (tuner). Usage at ≈ 13:45: Claude 5 h ≈ 60 %.
- Afternoon:
  - T76 (CQ15 rule: heuristic verdict) and T77 (tuner) reviewed and committed; plan v3 node features fixed.
  - T79 (CQ15 in the v5 build, deterministic), T80 (Track 2 scorer) and T78 (ontology modules and profiles,
    0.10.0, release rebuilt) reviewed and committed.
- Assil at ≈ 15:10: "after the 2 workers complete review their work and commit and push as assil-bouzaine and
  update where we are and what are the next steps". Done: workers closed, this file updated, branch pushed.
  Claude 5 h ≈ 85 % at the stop.

### 2026-11-25 (evening, Claude Opus 5.5, from ≈ 21:00 local time)
- Read `gemini_neon_review.md` (513 lines: 12 fixes, roadmap R0–R7). Assil: do all of it, in a new branch
  or a folder; Claude chose the branch `master_2026_fixes` (reason in `docs/v5_plan.md`).
- Checked the review's key claims before starting (`docs/v5_plan.md` §1): canal flow gauges ❌ (14 of 15
  stations empty, the 15th has 58 days of 2005); leave-wells-out intercept bug ✅ (`response.py:361`);
  the "train from 2012" proof ⚠️ weak (f25, also all after 2012, gives D −0.069; every model moves ±0.2
  between regimes); 6 weather-blind core wells ✅. Added an honest-reporting rule: v5 was designed after
  seeing v4's test scores, so v5's confirmation must come from the twin, leave-wells-out, validation and
  the post-freeze weeks (`docs/v5_plan.md` §2).
- Compute checked: Colab 165.30 units, no session; Kaggle `assilbouzaine` works (kernel idle); Camber CLI
  token expired (needs `camber login`). Written to `.agents/RESOURCES.md` (private).
- Workers opened in herdr: `sol` (gpt-6.1-sol high) → T59; `neon` (gemini-4-neon-high) → T60.
  `.agents/briefs/RULES.md` updated (new pair, branch rule).
- Started `arms_report` (R0.1) on the laptop.
- Camber checked in the web app (Chrome): account named in .agents/RESOURCES.md,
  Student plan with CPU and a single L4 GPU, 5.19 h used so far (October). Assil: "we also have Google Earth
  Engine": `earthengine-api` 1.7.53 installed and pinned; sign-in and project ID pending.
- T59 (sol) committed: 83 of 413 ontology terms mention a French source, 16 in their name (the France-profile
  candidates), 67 only in definitions (the review said 49).
- T60 (neon) committed: canal intakes by river basin via BD Carthage codes (Têt 72 % of the volume, −33 %
  2022→2023); annual basin totals unrelated to the yearly deficit (r ≈ 0).
- R1 pulls (all logged in `data/README.md`): BRGM BSS points from the open WFS (`src/ingest/brgm_bss.py`,
  6,049 water points with depth and BD LISA entities in dept 66; only 217 BNPE points join by BSS code);
  BNPE 2025 not published (0 records); dated Hub'Eau snapshots of 2026-11-25 for piezometers (6,574 records
  since 2024 now "Correcte") and river flows (to Nov 2026; QmnJ exists from 2005 only); canal stations have
  no flow after 2004 (claim C1 rejected again). Both Hub'Eau ingests got a `--snapshot DAY` mode so v4's
  caches stay untouched.
- `src/dataset/build.py`: a `v5` entry (forcing from 1990, the two snapshots, canal basins written as
  `canal_basins_weekly.parquet`), `CHRON`/`HYDRO` version-aware; `placeholders.py` reads the builder's
  `CHRON`. Not yet built (waits for SAFRAN 1990).
- Sol → T61 (LWO centring diagnostic), Neon → T62 (BSS evidence precision).
- R0 closed: `arms_report` (`docs/results_arms_v4.md`) and the reading in `docs/notes/step14_phase4.md`: facts no
  effect of interest (they act like name tags), structure undecided (intervals ±0.12), hard signs cost no accuracy,
  D beats random graphs but ties distance-preserving rewires; B7 (unit-wide recharge, drainage) no paired gain.
  Tag `phase4-v1-frozen` (pushed with the branch on 2026-11-25; commit IDs changed when the co-author lines and
  an e-mail address were removed from the branch history before its first push).
- T61 (sol): the LWO intercept is a minor part of the transfer failure (`docs/lwo_centring_v4.md`).
- T62 (neon): BSS adds nothing usable for irrigation attribution (`docs/bss_evidence.md`); it found that the paged
  WFS pull skipped ≈ 22 % of features: the ingest now tiles (`raw/brgm_bss/2026-11-25-tiled/`).
- T63 (neon): `src/models/bucket.py`, the monotone soil bucket (0 sign violations, water balance exact).
- SAFRAN 1990–1999 pulled; Météo-France republished 2023+ (0.01–0.17 % changes). Dataset v5 built: same wells,
  core and folds as v4; core test weeks not validated 41.5 % → 23.7 %. v5 crop demand and reconstruction 3 built.
- `docs/analysis_plan_v3.md` drafted (centring held fixed after estimation, so every driver stays monotone).
- torch_geometric 2.8.1 and earthengine-api 1.7.53 installed and pinned.
- Earth Engine: Assil signed in and gave the project; a first sign-in with a non-owner account was refused
  (serviceusage permission); after `earthengine authenticate --force` with the owner account it works; the three
  collections of the review are readable for Roussillon and Manouba.
- T64 (sol) kernels and T66 (neon) HeteroData builder + encoder committed; Sol on T58 (figures); v5 graph release
  validated (no violation), v5 graph test suites running.
- T58 (sol) Phase 4 figures committed (`reports/figures/phase4_*_v4.png`); v5 graph suites pass with the current rules;
  Neon on T65, Sol on T67.
- T65 (neon) committed: overlying-leakage recharge (rule by Claude), ontology 0.9.0, export `recharge_leakage`; v5
  release 2026-11-25T21:44:39Z; the 5 weather-blind Pliocene core wells now get recharge; CARRIE (unit outside
  BD LISA) is the only core well without a recharge path (Gate R2's named exception). Found: v5's last head week has
  no weather (T69 fixes it).
- T67 (sol) committed: RQ2 sign-violation counts reproduced (`docs/rq2_signs_v4.md`).
- Claude stopped briefing new work at ≈ 76 % of its 5-hour window to keep room for reviews and this file.
- T68 (sol) committed: Gate R1 reproducibility (13/13 files identical after a rebuild); the producer revised 2,273
  historical weekly heads (> 1 mm). Sol → T69, Neon → T70 (`hybrid_gnn.py` first assembly). Claude ended its active
  work at ≈ 78 % of its 5-hour window.
- T70 (neon) committed: Hybrid-GNN v2 first assembly. Open design point it raised: plan v3 §2 wants a hard canal sign
  (≥ 0) where a return into the well's own unit was measured (C2-1), but the v5 export marks every canal edge
  unconstrained (Gate 3's canal decision): decide in plan v3 §8 before the tag (the model already has a `canal_c` slot).
  Next for R3: Colab smoke run (`PFE_ALLOW_TRAIN=1`, a few epochs on v5), then tuning on validation, then twin v2.
- T69 (sol) committed: v5 ends at the last weather week (2026-11-22); v5 graph rebuilt (release
  2026-11-25T22:35:50Z); all 8 graph suites pass. Session ended at ≈ 83 % of Claude's 5-hour window.
