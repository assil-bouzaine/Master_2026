# R4 run plan: what the v5 real-data runs will cost, and what to cut (2026-12-03; scope decided by Assil the same day)

The v5 counterpart of `docs/phase4_runs.md` (v4's Phase 4). It counts the fits that plan v3 §4–5 asks for, prices
them with the fit time measured in the Hybrid-GNN v2 tuning, and proposes a leaner matrix, because v5's fits cost
about 20 times more than v4's. **Nothing here runs before Gate R3** (plan v3 §7; `docs/v5_plan.md` R4). The scope
is Assil's decision (end of this file); until then this is a proposal. Numbers marked *provisional* are refreshed
when the re-tune of arms A–D is pulled (their winners fix the epochs, hence the time per fit).

## 1. Fixed for every run (plan v3)

- **Model:** Hybrid-GNN v2 (`src/models/hybrid_gnn.py`), stage B, imputed pumping flat (§9 item 1), signs `gate3`
  with the v5 canal decision (hard ≥ 0 on the eligible canal edges, §2), policy `main`, reconstruction 1 unless a
  block says otherwise.
- **Settings:** each main arm (A, B, C, D) its own tuned settings; E, F and the twin's T use D's (§3 point 7).
- **Seeds:** 10 per run of a primary arm (§3 point 9); replay to < 1e-5 m.
- **Regimes:** R1; R2 (5 leave-wells-out folds, assembled); R3 f25 and f50; the refit on training + validation:
  **9 fits of 10 seeds per arm and setting** when a block runs "all regimes".
- **Machine:** one machine type for both sides of every contrast (v2 §5, item 18).
- **Measure and tests:** as v2 (per-well drought log RMSE ratio, cluster-bootstrap interval, cluster sign-flip test
  over the 14 clusters, Holm within each family); every drought result labelled exploratory (§0 point 2).

## 2. The cost of one fit (measured)

From the 94 finished trials of the re-tune (TPU v5e1, AMD EPYC 7B13, 24 single-thread fits at once; durations
from the Optuna journals, `results/_colab_cli/dg/state/`): a seed fit costs **0.65–0.90 s per epoch** (least
squares on epochs of each stage, R² 0.91–0.96). With the best single-seed settings so far (*provisional*):

| Arm | Epochs (stage A + B) | Minutes per seed fit |
|---|---|---|
| A | 579 + 268 | ≈ 10 |
| B | 1,235 + 273 | ≈ 17 |
| C | 435 + 347 | ≈ 11 |
| D (also E, F) | 486 + 296 | ≈ 11 |

One TPU v5e1 runtime-hour (24 vCPUs, 3.43 units/h on 2026-12-03) therefore gives about **130 seed fits**, about
**0.026 units per seed fit**. A Kaggle CPU session (4 CPUs, 12 h, free) gives about 260. (v4's response model: 20–35 s
per start.)

## 3. The blocks: the full matrix and the proposed lean matrix

Blocks keep v4's questions (plan v3 §5) with new names (M for the matrix, L for the ladder). Counts in seed fits.

| Block | Question | Arms / settings | Full (v4-like) | Lean (proposed) |
|---|---|---|---|---|
| M1 | RQ1, facts (B vs A) | A, B | 9 regimes × 3 recon. → 540 | recon. 1: 9 regimes; recon. 2, 3: R1 only → **220** |
| M2 | RQ1, structure (D vs C) | C, D | 9 regimes × 3 recon. → 540 | as M1 → **220** |
| M3 | is a gain semantic, local or dense? | E_degree, E_distance, F_random (5 draws each), F_complete | 16 graphs × R1 + R2 × 10 seeds → 960 | 16 graphs × R1 × **5 seeds** (draws replicate) → **80** |
| M4 | RQ2, sign constraints (soft, none vs hard) | D: none; soft λ_s ∈ {1, 10, 100} | 4 settings × R1 + R2 × 3 recon. → 720 | none and the three soft strengths in R1 (10 seeds each: 40), λ_s chosen on validation by v4's rule (the strongest within one same-arm band of the best); then none and that soft setting in R2 (100) + recon. 2, 3 on R1 (40) → **180** |
| M5 | pump-link policy | C, D × `confident-only`, `all-links` | R1 + R2 → 240 | R1 → **40** |
| M6 | sensitivities | D: canal sign free (Gate 3's rule); D + CQ15 irrigated share (the with/without row, §1); D + bounded residual (= ladder rung 7) | R1 → 30 | R1 → **30** |
| L | the ladder, rungs 1–5 (§4; rung 6 = M2's D, rung 7 = M6's residual) | rung 1 = v4's `response.py` on v5 data (cheap); rungs 2–5 = Hybrid-GNN v2 with features off | R1 → 40 + rung 1 | R1 → **40** + rung 1 |
| | | | **≈ 3,070** | **≈ 810** |

What the lean matrix gives up, and why it is acceptable:
- **Reconstructions 2 and 3 only in R1.** The rule "a conclusion must hold under all three" (CLAUDE.md §3) is about
  the main contrasts, whose primary endpoint is R1's drought; the other regimes stay under reconstruction 1, as
  v4's controls and sensitivities were.
- **Controls on R1 with 5 seeds.** The five random draws per control already replicate the graph; v4 used them on
  R1 and R2. Their question (semantic, local or dense?) is exploratory.
- **One soft λ instead of three in the full runs.** v4's own rule chose one λ on validation; the lean plan applies
  the rule before the expensive runs instead of after them.
- **Policies on R1 only:** exploratory, as in v4.

## 4. Cost and where it runs

| Plan | Seed fits | CPU-hours (≈ 11.5 min each) | Colab TPU v5e1 only | Split |
|---|---|---|---|---|
| Full | ≈ 3,070 | ≈ 590 | ≈ 25 runtime-hours, **≈ 85 units** | not affordable beside the GPU work |
| Lean | ≈ 800 | ≈ 155 | ≈ 6.5 runtime-hours, **≈ 22–26 units** | primary families M1, M2, M4 on Colab v5e1 (≈ 610 fits, ≈ 17–20 units); M3, M5, M6 and the ladder on Kaggle CPU (≈ 190 fits + their own D and C references on R1, 20 fits: ≈ 1 free session) |

The balance was 144.91 units on 2026-12-03, before the re-tune (≈ 2–3), the twin v2 and its slices (≈ 8), the black
box (to be priced after T100's speed-ups), the v5 GPU baselines and the Track 1 extraction.

## 5. Code still missing before the R4 runs (to brief after the tuning is pulled)

1. **Ladder rungs 2–5** in `hybrid_gnn.py` as options whose defaults keep the main model bit for bit (plan v3 §9 item 3;
   T103): `--encoder none`, `--recharge-channels local`, `--canal-series plain`, `--recharge-model linear`, `--kernels
   single`, `--imputed-pumping asis`; centring and sd gains stay on (they are rung 2's addition: the free intercept and
   raw gains belong to rung 1, v4's `response.py` on v5 data with `--pre-record mean`, T104).
2. **The CQ15 with/without row:** the irrigated share as an extra well fact (set B), off by default.
3. **The free canal sign** (Gate 3's rule) as an option: every canal edge in the free slot.
4. **v5 blocks in `scripts/run_v5_cpu.sh`** with a dry run (`P5_DRYRUN=1`), locked until `P5_CONFIRMED=1`, and the
   queue (`scripts/p4_queue.py` reads `run_v4_cpu.sh` today): parse the v5 runner's Hybrid-GNN commands, the same
   dependencies (refit after R1; the fold assembly after its 5 folds), shards by contrast.
5. **Leave-wells-out assembly** of Hybrid-GNN runs (`src/models/regimes.assemble_lwo` serves v4's response model and
   the GPU baselines: check it accepts Hybrid-GNN fold folders, or add the equivalent).
6. **`configs/phase5_contrasts.json`** (the v5 families, controls and exploratory rows) for `arms_report`.
7. **R4.1 baselines on v5** (Pastas reference, LSTM, distance ST-GNN, Chronos-2; the black box Hetero-STGNN): steps
   for v5 in the CPU and GPU runners, settings from their v3/v4 tuning (not re-tuned).

## 6. Decisions for Assil (before any R4 run)

1. Full or lean matrix (recommended: **lean**, ≈ 22–26 units).
2. Seeds of the controls (recommended: **5 per draw**, 5 draws, R1).
3. Where it runs (recommended: primary families on Colab v5e1, the rest on Kaggle CPU with their own D and C
   references, so no contrast crosses machines).

### Decided by Assil on 2026-12-03 (AskUserQuestion, recommendation first; each the recommended option)

1. **The lean matrix** (≈ 800 seed fits, ≈ 22–26 units): §3's "Lean" column.
2. **Machines:** the primary families M1, M2, M4 on a Colab TPU v5e1 runtime; M3, M5, M6 and the ladder on free Kaggle CPU
   (one 12-hour background session), with their own D and C reference fits on R1 so no contrast crosses machine types.
3. **Camber:** Assil logs in again (`camber login`), so the black box's GPU work can use Camber's free L4 allowance; its
   cost estimate comes to him before any black-box training.

## 7. Launch sheet: what to run once Gate R3 passes (written 2026-12-05, before any R4 run)

Fit counts from the runner's dry run (`P5_DRYRUN=1 P5_CONFIRMED=1 STEPS=<block> PFE_DATASET=v5 bash
scripts/run_v5_cpu.sh`, 2026-12-05): M1 220 seed fits (22 commands), M2 220 (22), M4a 40 (4), M4b ≈ 140 (its R1 fits exist
after M4a and are skipped); K_ref 20, M3 80, M5 40, M6 30, L 50. Colab total ≈ 620 fits ≈ 4.8 v5e1-hours ≈ 17 units;
Kaggle total 220 fits ≈ 10.5 h on 4 CPUs: one 11-hour session may not finish them (the queue resumes: push again).
Every Colab session gets the detached watcher (`scripts/colab_watch.sh`, memory of the lost twin, 2026-12-03); `colab_cli`
serialises its own `colab` calls (global lock, 2026-12-05), so several sessions and watchers may run together.

1. **Colab, primary families** (one TPU v5e1 for both sides of every contrast):
   ```bash
   .venv/bin/python -m scripts.colab_cli up r4a --runtime v5e1 --require-cpu-model "AMD EPYC 7B13"
   .venv/bin/python -m scripts.colab_cli push-cpu r4a --dataset v5 --steps p5_queue --budget 7 \
       --env P5_CONFIRMED=1 'P5_QUEUE_STEPS=p5_M1 p5_M2 p5_M4a' P5_PARALLEL=24
   systemd-run --user --unit=colab-watch-r4a systemd-inhibit --what=sleep:idle:handle-lid-switch \
       --why="Colab R4 (r4a)" bash "$PWD/scripts/colab_watch.sh" r4a 900 10
   ```
   Then `PFE_DATASET=v5 .venv/bin/python -m src.analysis.rq2_soft_select` on the pulled M4a runs (it writes
   `results/v5/p5_M4_choice.json`, validation only), and a second push to a fresh `r4a` session (same name, so its state
   is restored) with `P5_QUEUE_STEPS=p5_M4b`.
2. **Kaggle CPU, the rest** (with its own D and C references, so no contrast crosses machine types): after the first real
   preflight (`prepare_check`, 2026-12-05) passed,
   ```bash
   PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m scripts.kaggle_cpu push --dataset v5 --steps p5_queue \
       --budget 11 --env P5_CONFIRMED=1 --env 'P5_QUEUE_STEPS=p5_K_ref p5_M3 p5_M5 p5_M6 p5_L' --env P5_PARALLEL=4
   ```
   `status`, then `pull --dataset v5`; push again while blocks remain (never while an output is still to pull). Note:
   `kaggle_cpu --env` takes one KEY=VALUE per flag; `colab_cli --env` takes several after one flag.
3. **CPU baselines** (naive, LightGBM finals and regimes, the Pastas reference): on the Colab session of step 1, after
   its queue (`--steps "naive lgbm_final lgbm_regimes pastas_trainobs pastas_reference"`, ≈ 0.5 h).
4. **GPU baselines** (frozen legacy settings: LSTM, distance ST-GNN, Taccari finals and regimes, Chronos-2 ×3):
   `PFE_DATASET=v5 .venv/bin/python scripts/make_gpu_bundle.py`, `colab_cli up r4g --runtime l4`, `push-gpu r4g
   --dataset v5` (the default step list is `colab_run.V5_STEPS`), its own watcher.
5. **Black box:** Assil chooses the full or the reduced search space at Gate R3 (plan v3 §9 item 2b), then its tuning
   on an L4 (≈ 34 or ≈ 23 units).
6. Reports: `arms_report` on the `p5_` runs (`configs/phase5_contrasts.json`), the baseline reports, Gate R4.

**Amended 2026-12-07 (plan v3 §9 item 6, Assil):** step 1 ran on three Colab high-mem CPU sessions instead of one TPU v5e1
(no TPU capacity at launch): `r4m1` M1; `r4m2` M2, then the CPU baselines of step 3; `r4m4` M4a → `p5_M4_select` → M4b in
one session (`p5_queue2`). Every session requires CPU model AMD EPYC 7B12, so the primary families share one machine
type. Launched with `scripts/colab_launch_retry.sh` (retries while Colab has no capacity, then watches). Steps 2 and 4 ran
as written (Kaggle version 3; L4 `r4g` from a bundle pinned at `091fccf`).
