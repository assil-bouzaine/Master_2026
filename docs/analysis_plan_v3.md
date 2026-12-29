# Analysis plan, version 3 (dataset v5, Hybrid-GNN v2)

**Status: binding from the git tag `analysis-plan-v3` (2026-11-28)**, drafted from 2026-11-25 (Claude, branch
`master_2026_fixes`). The tag was set **before any v5 real-data run was scored**: before the tuning on the validation
period (step R3.1 of `docs/v5_plan.md`), after Gate R1 and the Roussillon part of Gate R2 (§8 points 8 and 10). Changes
after the tag are dated amendments at the end, as in version 2 (`docs/analysis_plan.md` §14). Everything not changed here keeps version 2's rules
(`docs/analysis_plan.md`, tag `analysis-plan-v2`): endpoints, periods, the cluster sign-flip test with Holm,
the same-arm bands, the claim wording, the inputs that are never allowed.

## 0. Why a version 3, and what it may claim

Version 2's Phase 4 (dataset v4, the hybrid "v1") is complete and frozen (tag `phase4-v1-frozen`). An
external review (`gemini_neon_review.md`, adopted by Assil on 2026-11-25) read v4's **drought-period (test)**
scores and proposed changes: the leave-wells-out intercept, the weather-blind wells, a nonlinear recharge,
the canal split, the imputed pumping years, a parameter encoder that is a real graph network. Those changes
were chosen **after seeing the test weeks**. Hence:
1. v4 / Phase 4 v1 stays the **pre-specified** result of the thesis, reported as it is.
2. Every v5 result on the 2022–25 drought is labelled **"exploratory: design informed by v4's test
   scores"**. The v4 → v5 comparison is descriptive.
3. v5's **independent** evidence is limited to: (a) the twin v2 (known truth); (b) leave-wells-out transfer
   (R2), whose held-out wells were never fitted; (c) model selection on the validation period only; (d) the
   **post-freeze weeks**: observations recorded after dataset v5 is frozen (2026-11-25 snapshot), scored by
   the saved frozen v5 models (and the frozen v4 ones) in R7.1, never used to select anything.
4. The review's expectations are **not** hypotheses of this plan. In particular, the "train from 2012"
   result (f50) is weak evidence (`docs/v5_plan.md` §1 C3): the pumping-reliability rule (§3.6) is adopted
   on principle and its effect is measured, not assumed.

## 1. Data (dataset v5)

`PFE_DATASET=v5`, built by `src/dataset/build.py` (entry `v5`): v4's wells (65, 33 core) and rules, plus
- weather (SAFRAN-SIM2) from **1990** (15-year warm-up before the 2005 model start);
- the dated Hub'Eau snapshots of **2026-11-25** (piezometers: 2024–25 weeks re-qualified since v4; river
  flows to November 2026, from 2005 as the API serves nothing older);
- the canal volume **per river basin** (`canal_basins_weekly.parquet`; Têt, Agly, Tech, other, unknown);
- pumping before the first BNPE year stays imputed and flagged (`imputed`);
- no BRGM BSS evidence in the pump attribution: T62 measured that it adds nothing usable (only 240 BNPE points
  carry a BSS code; `docs/bss_evidence.md`), so v5 keeps the attribution of task 12.3;
- the Sentinel-2 `ProbablyIrrigatedParcel` shares per well (CQ15, built in R1.4/R2.2: decided by Assil on
  2026-11-26), as a static fact in one with/without row (§5), checked against the Agreste census or labelled a
  heuristic.
Splits, folds, regimes and masks as v4 (train ≤ 2019, validation 2020-01 → 2022-04, test from 2022-05
scored as drought and recovery). Météo-France republished SIM2 from 2023 after v4 was built (`data/README.md`):
v5's 2023+ weather may differ from v4's; the ladder's first rung (§4) separates data from model changes.

## 2. Knowledge graph and export (v5)

Arm D's edges come from the released v5 graph through `src/kg/export.py`, with the equivalence test against
pandas rules (unchanged principle). New relations:
- **recharge, three channels**, each its own stress: `local` (cells over the outcrop of the well's unit in its
  5 km zone: v4's main relation), `regional` (cells over that unit's outcrop across the forcing extent: v4's
  unit-wide sensitivity), `leakage` (cells over the outcrop, in the 5 km zone, of the unit lying directly above
  the well's unit in the well's own BD LISA stack: `lulcw:OverlyingLeakageInfluence`, a new SHACL-AF rule).
  Sign non-decreasing for all three (for leakage: Darcy flux through the confining layer grows with the upper
  head whatever its direction). **Gate R2 requires 0 of 33 core wells without any recharge path**, or a
  named, justified exception (e.g. a well outside BD LISA).
- **canal by basin:** a well with a canal edge receives its own basin's series (the basin of its nearest main
  river, `canal_basins.canal_edge_well_basins`), not the plain's sum. The canal sign stays free (Gate 3), except on
  the **eligible** canal edges, those with a measured or traced return into the well's own unit: hard ≥ 0 there
  (decided by Assil on 2026-11-26). Today that is the two wells on the Têt's recent alluvium (718BP02): MILLAS C2-1
  (geochemical mixing at the well: 45 % ± 8 of its water from canal irrigation, BRGM/RP-71486-FR p. 24) and
  10915X0395/PZ (canal losses into the unit by differential gauging, 1.2–1.7 m³/s, p. 29). It is a v5 constraint
  decision on the graph (`CanalReturnFlow` approved for eligible edges), so the export marks those edges
  constrained; Gate 3's free canal sign is kept as a sensitivity row.
- arms C, E, F rebuilt from the v5 export as in v2 §10 (same controls, same draws).

## 3. The main model: Hybrid-GNN v2 (`src/models/hybrid_gnn.py`)

Head anomaly of well i at week t (metres above its training mean μ_i):

    ŷ_i(t) = Σ_r [ c_ir(t) − m_ir ] + ρ_i(t),     c_ir = G_ir · (k_ir ∗ s_ir)

1. **Centring (fixes the LWO intercept):** m_ir = mean of c_ir over the well's observed training weeks (the
   weeks that define μ_i), computed from the **observed** forcing and then **held fixed**: it is a parameter
   estimated in closed form, not a function of the inputs. (Recomputing it from a counterfactual forcing
   would let extra rain inside the training period raise m and lower the anomaly at earlier weeks, breaking
   the sign rule; with m fixed, ŷ is monotone in every driver at every week, and the finite-difference test
   perturbs the inputs with m fixed.) No free per-well intercept. A held-out well gets its m from its own
   observed training weeks, which the design already gives it (μ_i). Unit test: the mean of ŷ_i over those
   weeks is 0 under the observed forcing. Expectation (T61, `docs/lwo_centring_v4.md`): centring alone is a
   minor part of the leave-wells-out failure (median offset ≈ 0.3 m; drought NSE did not improve), so R2
   transfer depends on the encoder (point 5) describing held-out wells' dynamics, not on the intercept.
2. **Gains in sd units, hard signs:** G_ir = σ_r · softplus(g_ir) · sd_i with σ_r ∈ {+1, −1} from the
   ontology (recharge channels +, pumping and unattributed pumping −, river + where eligible, canal + only
   where measured, else free).
3. **Nonlinear recharge, monotone by construction:** one weekly soil bucket per well and recharge channel,
   driven by the channel's weighted rain P and ETP:
   S⁺ = S + P; E = S⁺ (1 − exp(−ETP / S_max)); S⁺⁺ = S⁺ − E; O = max(S⁺⁺ − S_max, 0); S⁺⁺⁺ = min(S⁺⁺, S_max);
   Q = κ S⁺⁺⁺; S_next = S⁺⁺⁺ − Q; recharge R = (1 − β)(O + Q) + β P.
   Every step is non-decreasing in S and in P, so R is non-decreasing in rain at every week (and
   non-increasing in ETP); β is a fast bypass (karst conduits). Parameters S_max > 0, κ ∈ (0, 1), β ∈ [0, 1).
   The finite-difference test of v2 §10 is extended through the bucket. Reference for the design family:
   Pastas' FlexModel (Collenteur et al., to cite only after its DOI is checked).
4. **Kernels:** for each stress a mixture of a fast and a slow scaled-Gamma kernel (weights on a simplex,
   slow mean ≤ 104 weeks), causal FFT convolution (as `response.py --conv fft`), kernel length 416 weeks
   (`src/models/kernels.py`, T64). The slow component's shape is bounded below at n ≥ 1: with n = 0.5 and a
   104-week mean the 416-week truncation removes about 22 weeks of mean lag (T64's measurement).
5. **Parameter encoder (the graph network):** raw parameters θ_i = θ_g(i) + f_GNN(Z, graph)_i + δ_i, where
   f_GNN is a 2-layer heterogeneous graph network (PyG `HeteroConv` with `GATv2Conv`, hidden 32, 2 heads,
   dropout 0.1) over the export's node and relation types (well, aquifer unit, facility, weather cell, gauge,
   basin canal; monitors, overlies, same-unit-near, pumping, recharge channels, river, canal). Node features
   are **static facts only**, each computed inside the regime's training window and standardised
   (`src/models/hetero_graph.py`, `src/models/statics.py`; list fixed 2026-11-26):
   - wells, fact set B (14): log investigation depth and its missing flag, altitude, position in the BD LISA stack
     and its missing flag, the training-window artesian share (CQ14), the share and log volume of the attributed
     pumping and a no-pumping flag, the number of recharge cells, the river association (on outcrop, over cover,
     documented lateral) and a canal flag; arm A uses only the first six (set A);
   - facilities (6): log annual declared volume, the dominant use (drinking water, irrigation, industry, other),
     groundwater source;
   - weather cells (3): mean rain, ETP and effective rain;
   - gauges (1): log mean discharge;
   - basin canals (1): log mean canal volume;
   - aquifer units (5): the unit class (alluvial aquifer, confining unit, karst aquifer, multilayer system, other);
   - edge attributes: weight, log distance, sign, eligibility, constraint (with missing-value flags).

   The CQ15 irrigated share enters only its with/without row (§5). f never sees a stress, so the signs hold on the
   whole path. Arms A and B (§5) use a graph of wells only, so f reads each well's own facts (no message
   passing).
   **Two stages:** A, δ = 0 (well differences must come from facts and neighbours); B, δ with a ridge
   penalty (refinement on training wells only; held-out wells keep δ = 0).
6. **Pumping reliability** (revised 2026-11-26: the bug audit, `docs/v5_plan.md` §1b, and Assil's decision of the
   same day): invented pumping never calibrates a pumping response. "Invented" is decided **per facility and
   year** by the dataset's `imputed` flag, not by a date: before 2012 every volume is imputed, and from 2012 the
   back-filled facility-years (BNPE's 2018 reporting break: ≈ 15 % of the 2012–2017 groundwater volume, mostly
   irrigation boreholes in the unattributed input) are imputed too. Each pumping stress is split into its
   declared and imputed parts; the imputed part's response uses detached gains and kernels, at every week (its
   own weeks, the training-mean centre, and the kernel's memory of it later). On the weeks before the first
   declared week (2012) the whole pumping anomaly enters the loss as a fixed value. Values are unchanged; weather
   and the other drivers still learn from 2005–2011. Pumping weeks before the pumping record (1990–2002) are
   unknown, not zero: the well's training mean, like the canal series and the kernel's warm-up.
   **Amended 2026-11-28 (§9 item 1, Assil): the detached imputed part is replaced.** For training, every imputed
   facility-year is spread flat over its weeks (its annual level kept, no within-year shape), and the model
   trains with ordinary gradients (`--imputed-pumping flat`, the default; `hybrid_gnn.flat_imputed_pumping`).
   Predictions, centres and every saved output keep the dataset's values. The detached design above stays in the
   code as `--imputed-pumping hidden`, for the record only.
7. **Regularisation and convergence:** a strong penalty on the kernel and bucket parameters' spread around
   the group (λ_shape), a weak one on the gains (λ_gain < λ_shape); AdamW with cosine-annealed learning rate
   for a fixed number of epochs (no early stopping on test-like data; the epoch count and the λs are tuned on
   the **validation** period with the equal budget of v2 §5: 24 Optuna trials, re-selection over 3 seeds).
   One model serves accuracy and explanations (no B2 / B2conv split). **Tuning (Assil, 2026-11-26):** each main
   arm (A, B, C, D) gets its own budget, so no arm inherits another's tuning; E and F reuse D's settings (they
   test D's edges, not a tuning). The search covers six settings, the network's size staying as point 5 fixes
   it: stage-A epochs 300–1500, stage-B epochs 0–400, learning rate 0.003–0.03 (log), λ_shape 0.001–1 (log),
   λ_gain = r · λ_shape with r 0.01–0.5 (log; so λ_gain < λ_shape), λ_δ 0.001–1 (log). Objective: the median
   validation NSE of the core wells (v2 §5). The settings tuned in R1 serve every regime (R2, R3, refit). Cost
   (Colab smoke run, 2026-11-26): ≈ 0.4 s per epoch on one thread, a full fit ≈ 5 min, ≈ 280 fits per hour on
   a 24-vCPU runtime.
8. **Residual row (sensitivity only):** ρ_i(t) bounded (|ρ| ≤ 0.20 sd_i), seeing the day of year and static
   facts only; off in the main model.
9. **Seeds:** 10 per primary arm; replay of every checkpoint to < 1e-5 m.

## 4. The ablation ladder (R4.2; descriptive, on v5, same machine type, 10 seeds each)

1. the v4 hybrid (`response.py`, as frozen) on v5 data → 2. + centring and sd gains → 3. + three recharge
channels and basin canals → 4. + bucket and two-component kernels → 5. + pumping reliability and split
regularisation → 6. + the graph-network encoder (**the main model**) → 7. + bounded residual (sensitivity).
Each rung against the previous one: per-well drought log RMSE ratio, cluster-bootstrap interval, same-arm
band; no p-values (descriptive). Rung 1 vs frozen v4 separates the data change from the model changes.

## 5. Contrasts (R4.3)

The families of v2 §10, on v5 with the main model: RQ1 (B vs A: facts; D vs C: structure), RQ2 (soft and
hard vs none), in R1, R2 (LWO), R3 (25 %, 50 %), refit; the controls E_degree, E_distance, F_random,
F_complete; reconstructions 1–3 ("holds under all three"); pump-link policies; and, if CQ15 exists, a
with/without row for the irrigated share. Primary measure, tests and Holm families as v2 (cluster sign-flip
over the 14 clusters). Label of every drought result: §0 point 2.

## 6. The black-box competitor and the explanations

A heterogeneous spatio-temporal network on the same HeteroData (PyG `HeteroConv` + gated temporal
convolution or GRU), tuned with the same budget, edges C vs D. Explanations (R5): exact contributions for the
hybrid; Integrated Gradients and GNNExplainer for the black box, aggregated by node and relation type;
fidelity+/− and deletion curves; a randomisation sanity check (trained D vs weight-shuffled D vs rewired E).

## 7. Gate R3 (before any v5 real-data contrast is scored)

- finite-difference sign test: 0 violations over random parameters and stresses, through the bucket, the
  kernels and the residual row;
- replay of saved checkpoints to < 1e-5 m;
- centring unit test on held-out wells; no head value of a held-out well beyond μ_i, sd_i enters;
- twin v2 (nonlinear recharge, leakage, basin canals, imputed pumping), criterion fixed before the twin runs
  (Assil, 2026-11-26): the main model's pumping-contribution error is lower than arm C's in a majority of worlds,
  by a sign test over worlds at 5 %; the seed spread of that error is reported beside it.

### 7.1 Twin v2: design (written 2026-11-27, before any twin v2 world; R3.3)

Twin v1 (`src/models/twin.py`, plan v2 §14 items 19 and 23) is kept as it is; twin v2 reuses its machinery (truth
graph, dials, random streams per world and purpose, AR(1) noise, scores) on **v5** inputs and with **Hybrid-GNN v2**
as the learner. What a world keeps from reality: the 65 wells, the v5 weeks, weather, facility volumes (with their
`imputed` flags), river and basin-canal series, which weeks have a head, the splits.

1. **Truth graph:** arm D's v5 edges of the main policy (three recharge channels, pumping, river, basin canals), with
   v1's dials: ε, the share of D's attributed pumping pairs that are false, and u, the share of a well's true pumping
   carried by pairs D does not attribute (v1's construction, nested across cells). Arms C and D are the export's
   tables, unchanged (v1 amendment of 2026-11-16 point 2). Slice G: the truth's recharge, river and canal edges are
   arm C's.
2. **Truth contributions** (metres; each well's training-period variance shared out as in v1):
   - recharge, for each channel the well has in the truth: rain and ETP of the channel's cells through the learner's
     own bucket family (§3.3; S_max 20–200 mm, κ 0.05–0.5, β 0–0.3, log-uniform for S_max and κ, per well and
     channel), then a fast + slow Gamma mixture (fast mean lag 2–12 weeks, slow 20–104, slow weight 0.2–0.8); the
     channels share the recharge variance equally;
   - pumping: the truth graph's facility volumes through one Gamma kernel (mean lag 2–12 weeks, as v1); **imputed
     facility-years carry hidden year-to-year variation** (v1's variant I, always on in twin v2): the learner sees the
     dataset's imputed values, the truth does not follow them;
   - river (the truth's river edges) and canal (the well's basin series), one Gamma kernel each (4–20 weeks), as v1;
   - shares of the training variance: pumping π, river 0.1, canal 0.1, recharge the rest (at least 0.2); AR(1) noise
     with variance ν × the clean signal's, φ 0.8–0.97 per well.
3. **Base cell:** ε 0.1, u 0.3, π 0.3, ν 0.25, reconstructed timing (v1's base). **30 worlds** (seeds 0–29).
   Descriptive slices, 10 worlds each: π 0.1, π 0.5, independent timing, G.
4. **Learner:** Hybrid-GNN v2, regime R1, stage B, signs as the main model, arms **C**, **D** and **T** (the truth's
   own edges: the oracle), **3 seeds** each, with C's and D's settings tuned on the real validation period (§3.7);
   T, which exists only in the twin, uses D's settings (it differs from D only in its edges, as E and F do). A
   run before the tuning exists is a **pilot** (code defaults of `hybrid_gnn.build_parser`), reported as such and never
   used for the criterion.
5. **Primary score (the Gate R3 criterion, decided 2026-11-26):** per world and arm, the pumping-contribution error =
   per core well with true pumping, the RMSE between the fitted pumping contribution (mean of the 3 seeds; centred on
   the training weeks) and the true one, over the drought weeks, divided by the sd of the well's clean training head;
   then the median over those wells. **Criterion:** D's error < C's in a majority of the 30 base worlds, one-sided
   sign test at 5 % (that is, at least 20 of 30). Reported beside it: the seed spread (per well, the sd over seeds of
   that error, median over wells), T's error (what routing could gain at most), the drought log RMSE ratios D/C and
   T/C, the sign-violation rate (0 by construction: a non-zero value is a bug), and v1's intervention score (−20 %
   pumping on the true facilities in the drought) for D and C.
6. **Cost:** 30 worlds × 3 arms × 3 seeds × ≈ 5 min on one thread ≈ 22 CPU-hours: about one hour on a 24-vCPU Colab
   runtime (≈ 3–4 units), plus the slices (≈ 1.5 hours).
7. **Generator details fixed in the code (`src/models/twin_v2.py`, T98; written here on 2026-11-28, before any
   world):** a well's recharge share (the remainder after pumping, river and canal, at least 0.2) is split equally
   across its active recharge channels, and their sum is scaled so that the summed recharge contribution has that
   share of the training variance (correlated rain channels would otherwise inflate it); the hidden variation of an
   imputed facility-year is a mean-preserving log-normal factor whose CV is the facility's own CV over its declared
   training years (at most 1), or the median CV of the facilities with at least 2 declared training years when it
   has fewer (755 of 2,137 groundwater facilities); the learner's static facts are the real wells' facts (as for
   every real input of the twin), never statistics of the synthetic heads except μ_i and sd_i, which come from the
   synthetic training heads.

## 8. Decisions taken before the tag

Decided by Assil on 2026-11-26 (AskUserQuestion, recommendation first; each the recommended option):
1. **Canal sign:** hard ≥ 0 on the eligible canal edges (a measured or traced return into the well's own unit:
   C2-1 and 10915X0395/PZ today), free elsewhere; Gate 3's free sign as a sensitivity row (§2).
2. **Pumping reliability:** declared facility-years only, by the `imputed` flag (§3.6).
3. **Twin v2 criterion:** D's pumping-contribution error below C's in a majority of worlds, sign test at 5 % (§7).
4. **CQ15:** built (R1.4, R2.2) and used as a static fact in one with/without row (§1, §5); Gate R1 waits for it.
Settled by the data: no BSS evidence in v5 (§1; T62).

5. **Tuning** (after the Colab smoke run): each main arm its own budget, E and F reuse D's; six settings,
   ranges in §3 point 7.
6. **Node features:** the list in §3 point 5 (fixed from the code, 2026-11-26).
7. **Manouba transfer** (Assil, 2026-11-26): free data only (Sentinel-2, ESA WorldCover, ERA5-Land, published
   aquifer maps; no local data); qualitative, outside these contrasts.

Decided by Assil on 2026-11-28 (AskUserQuestion):
8. **Gate R2 split** (the recommended option): this plan's tuning, the twin v2 and the black box start once the
   Roussillon criteria of Gate R2 pass; the Manouba graph, the AGROVOC scores and Track 1 finish in parallel and
   change none of this plan's inputs (`docs/gate_r2_checklist.md`, "Decisions").
9. **Country-neutral rules and queries: not done** (Assil kept them as they are; the recommendation was to make them
   neutral): no effect on this plan's contrasts; the France → Tunisia reuse numbers are reported as measured.
10. **OOPS! deferred** (the recommended option): the scanner's service has been down since 2026-11-27 (HTTP 503);
    the tuning starts without it, on the last scan (2026-11-16, no critical pitfall) and the reasoner, ledger and SHACL
    gates of 2026-11-28; the rescan runs when the service is back (`docs/gate_r2_checklist.md`, "Decisions").

## 9. Amendments after the tag (dated; each before any v5 contrast, twin world or test-period score)

The tag `analysis-plan-v3` binds §1–8. An amendment below is written before the runs it governs, with its reason,
and the superseded runs are kept (never scored).

Decided by Assil on 2026-11-28, evening (AskUserQuestion, recommendation first; each the recommended option):

1. **The Hybrid-GNN v2 tuning is re-run after a fix of §3.6** ("find the cause, fix, re-tune all 4"; "flatten
   invented years, train normally").
   - *What happened.* The first tuning (2026-11-28, 14:51–16:17 UTC, TPU v5e1, imputed pumping detached) ended
     12, 12, 22 and 21 of the 24 trials of arms A, B, C and D with a validation median NSE below zero, many below
     −1,000 (training losses up to 1e6 against about 0.5 for a converged fit). The rule of §3 point 7 still picked
     a winner per arm (3-seed validation median NSE: A 0.447, B 0.492, C 0.198, D 0.558), but C's winner held
     on one seed in three (0.04, 0.40, 0.16), so D could beat C in the twin by C's failures, not by knowledge.
   - *Cause* (data only, no fit; `docs/notes/step16_v5.md`, 2026-11-28 evening). 72–75 % of the pumping stress is
     imputed (the 2005–2011 back-fill and the 2018-break back-fill, both constant facility levels). After 2012,
     the declared part convolved with a long kernel ramps up while the memory of the imputed years ramps down:
     the two ramps are complementary (cov/var of the centred convolved parts over the loss weeks: median −0.75
     to −0.88 per arm and channel; ≤ −1 for 8–13 wells per arm and channel). The detached gradient sees only the
     declared ramp, so the gain it converges to, Σw(y − o)(D − D̄) / Σw(D − D̄)(D − D̄ + I − Ī), has a denominator
     near or below zero: no finite target.
   - *Fix* (§3 point 6, amended). Each imputed facility-year is flat over its weeks for training, the
     model trains with ordinary gradients, and predictions keep the dataset's values. An invented volume then
     keeps only a level copied from declared years (constant from year to year over the training period) and
     carries no timing or year-to-year signal that could calibrate a pumping response, which is the rule's
     purpose. The routing weights are constant in time, so flattening each well's imputed part per calendar
     year equals flattening every facility-year before routing.
   - *Check before the re-tune:* `src.models.hgnn_diag` re-runs 14 trial-seeds of the first tuning (its
     blow-ups, arm C's top three, arm D's winner as the control) in both modes. **Result (2026-11-28, 20:57–21:13
     UTC, `docs/hgnn_diag_2026-11-28.md`):** "hidden" reproduced the tuning's 14 values exactly and 9 blew up
     (pumping gains up to 7.6e5 sd units); "flat" blew up in none, with validation median NSE 0.50–0.62 and final
     training losses 0.28–0.40; arm C's former winner gave 0.565 / 0.526 / 0.528 on its three seeds (was
     0.04 / 0.40 / 0.16). Validation period only. The re-tune started at 21:17 UTC.
   - *Re-tune:* the same budget and rule (24 trials, 3-seed re-selection), all four arms. The first tuning is
     kept, never used (`results/v5/_superseded/hidden_2026-11-28/`); the twin refuses settings tuned before
     this amendment (`twin_v2.load_settings`).
   - *Re-tune result (2026-12-03; validation period only):* stopped on 2026-11-28 after 94 of 96 trials and resumed on
     2026-12-03 (Colab TPU v5e1, 11:22–11:48 UTC; the interrupted trials and the re-selection fits ran in parallel, same
     rule). **0 of 96 trials blew up** (worst seed-0 validation median NSE 0.382). Winners, 3-seed validation median
     NSE (seeds 0, 1, 2): **A** trial 21, 0.591 (0.593, 0.584, 0.595); **B** trial 23, 0.632 (0.654, 0.628, 0.615);
     **C** trial 20, 0.641 (0.653, 0.628, 0.642); **D** trial 22, 0.640 (0.651, 0.644, 0.625)
     (`docs/hgnn_tuning_v5.md`, source hash `36bcaac4b8a307ae`). One re-checked candidate stayed unstable on a single
     seed (arm D, trial 9: 0.635, 0.023, 0.576), which the 3-seed rule rejected. No setting of a winner lies at the edge
     of its search range except arm B's gain ratio r (0.011, range 0.01–0.5).
2. **The black-box (Hetero-STGNN) tuning is stopped until a cheaper set-up is found** ("stop it, find a cheaper
   way"). Measured on the L4 (2026-11-28): 50 and 22 min for its first two trials, so about 35 h and about 80
   units for C and D's 24-trial budgets, before any 10-seed fit. Its session was lost on Colab during the wait
   (the two trials with it). Next: measure where the time goes, try mixed precision and smaller settings, and
   bring Assil a full cost estimate before it restarts; §6 is unchanged until then.

2b. **Decided by Assil on 2026-12-05** (cost estimate of item 2 delivered: about 12.5 L4-hours, about 34 units, for the full plan with widths 16/32/64; about 8.6 h, about 23 units, without width 64): **the black-box tuning waits for Gate R3** (the twin v2 verdict). The search space of §6 and T95 is unchanged; the choice between the full space and the reduced one is taken then, before any black-box trial.

2c. **Decided by Assil on 2026-12-05, after Gate R3 passed** (AskUserQuestion, recommendation first): the black box is tuned on the **full search space** of §6 and T95 (widths 16/32/64, receptive fields 52/104/156, 24 trials, 3-seed re-selection; about 12.5 L4-hours, about 34 units), after R4's Colab part; R4 itself starts on 2026-12-06 in the morning.

Written on 2026-12-03 (Claude, before any ladder fit; §4 does not fix these details):

3. **The ablation ladder's settings and inputs.**
   - Rungs 2–7 route arm D's edges with **arm D's tuned settings** (epochs, learning rate, λs), 10 seeds each. Without
     the graph encoder (rungs 2–5) the per-well deviations δ train from the first epoch, with D's λ_δ, for D's stage-A +
     stage-B epochs in all (v4's pooled idea: there is no stage A without an encoder, or the wells of a group would be
     identical). Rungs 2–4 use one penalty (λ_gain = D's λ_shape), as v4's pooled mode; rung 5 adds the tuned λ_gain
     (split regularisation). Options in `hybrid_gnn.py` whose defaults are the main model (task T103).
   - Rung 1 is v4's response model with v4's frozen protocol (pooled, λ 0.01, early stopping on validation, 10 starts,
     FFT convolution, arm D's routing on the v5 export). On v5 data its pumping and canal weeks **before their record
     are unknown** (the well's training mean, §3 point 6), not zero (`response.py --pre-record mean`, task T104); v4's
     own runs keep their zeros (frozen). Measured on 2026-12-03: without this, `pump_gw`, `pump_un` and `canal` are
     exactly 0 for every week of 1990–2002 (then 0.138, 0.255 and 0.034 in 2003–04, scaled units), and the 312-week
     kernel would carry that false step into the training years, so the rung 1 → 2 step would measure an input
     artefact instead of centring and sd gains.
   - Reason: one tuning per rung would cost 24 trials each, and the ladder is descriptive (§4).

Decided by Assil on 2026-12-03 (AskUserQuestion, recommendation first; before any R4 run):

4. **The R4 scope is the lean matrix of `docs/v5_runs.md`** (≈ 800 seed fits instead of ≈ 3,070; a v5 fit costs 10–17 min
   on a loaded 24-vCPU runtime, about 20 times v4's). §5's families stay; what is cut: pumping reconstructions 2 and 3
   run only in R1 for the RQ1 and RQ2 contrasts (the rule "holds under all three" applies to the primary R1 endpoint);
   the control graphs (E_degree, E_distance, F_random: 5 draws each; F_complete) run in R1 only, with 5 seeds per graph;
   RQ2's soft penalty strength is chosen first, on the validation period, by v4's rule (`arms_report._select_soft`: the
   strongest λ_s whose median core validation NSE is within one same-arm band half-width of the best): none and soft
   λ_s ∈ {1, 10, 100} run in R1 (reconstruction 1, 10 seeds each, since the band needs two halves of the seeds; the
   chosen strength's R1 run is then reused), then none and the chosen soft setting run in R2 (corrected the same day,
   before any run: the first wording said 3 seeds per λ_s, too few for the band); the pump-link policies and the sensitivity rows run in
   R1. The primary families (M1, M2, M4) run on one Colab runtime type; the rest on Kaggle CPU with their own R1
   references of D and C, so no contrast crosses machine types.

Written on 2026-12-03 (Claude, before any v5 baseline run):

5. **The baselines' inputs follow §3 point 6's rule for unknown pumping.** The shared feature panel (LightGBM, LSTM,
   EA-LSTM, the distance ST-GNN, Chronos-2's covariates) and Taccari's exogenous nodes held exact zeros for every
   1990–2002 week of pumping and canal on v5 (the records start on 2003-01-05; found by the readiness audit,
   `docs/r4_baselines_v5.md`). On v5 those weeks are unknown and filled with each well's (or node's) training-window mean
   before any rolling mean (`src/models/features.py`, `src/models/taccari.py`; task T109), as Hybrid-GNN v2 and ladder rung 1
   do; v4's inputs stay frozen. Pastas keeps its own rule (the mean of its first three record years), stated with its
   results. The legacy baselines keep their frozen v3/v4 settings (copied by `scripts/v5_from_v4.py`) and the plain-wide
   canal; Chronos-2's fine-tuning sees v5's longer pre-2005 history. These are reported as the baselines' definitions on
   v5, not as identical inputs to the main model.

Decided by Assil on 2026-12-07, evening (AskUserQuestion, recommendation first; the recommended option), before any R4
result was read:

6. **R4's primary families run on Colab high-mem CPU runtimes instead of a TPU v5e1** (item 4's machine choice amended).
   - *What happened.* At R4's launch (2026-12-07, ≈ 19:05 local) Colab answered HTTP 503 ("capacity temporarily
     unavailable") for the TPU v5e1 and for the L4; a detached launcher retried every 5 minutes. Asked what the main runs
     should use, Assil chose high-mem CPUs: about 6 times cheaper per fit (0.26 units/h for 8 CPUs against 3.43 for 24),
     about 7 units instead of about 25, the results arriving overnight either way.
   - *How.* Three high-mem sessions, each required to have the same CPU model (AMD EPYC 7B12; a session on another model
     is stopped at once and retried): `r4m1` M1; `r4m2` M2, then the CPU baselines; `r4m4` M4a, then the soft strength
     chosen on validation (`p5_M4_select`), then M4b. Both sides of every contrast still share one machine type: B and A
     within `r4m1`, D and C within `r4m2`, M4's none and soft within `r4m4`, and its hard side (M2's D) on the same CPU
     model. The Kaggle blocks (controls, policies, sensitivities, ladder, with Kaggle's own D and C references) are
     unchanged.
   - *The TPU run that was stopped.* The TPU came up at 19:42 local while the question was open and ran M1, M2 and M4a for
     13 minutes (≈ 0.75 units); it was stopped without a pull. Its few finished seeds came from another machine type and are
     not used; nothing of it was scored.

Written on 2026-12-07 (Claude, before any R4 result and before any v5 explanation is read; it fixes what plan §6 and v2
§12 leave open, and carries over v4's rule of `docs/notes/step15_explanations.md`, which was never applied):

7. **R5's case studies and what-if mitigations.**
   - *Model and reference.* The main model's R1 run `p5_M2_D_r1` (10 seeds, reconstruction 1); the statement rules of v2
     §12 (stability across seeds, agreement with reconstructions 2 and 3 through `p5_M2_D_r2` and `p5_M2_D_r3`, size,
     imputation share); the reference is average-year forcing (every input at its 2005–2019 seasonal mean, one forward pass
     per seed), the output-space mean as a sensitivity.
   - *Flagships.* (a) **NYLS-1** (`10964X0119/NYLS-1`), summer 2024 (2024-06-01 to 2024-09-30), against the average year and
     against summer 2023 (reference window 2023-06-01 to 2023-09-30): the local Pliocene rise after reduced abstraction
     (BRGM bulletin, 16 September 2024). (b) **The 2023 drop**: every core well of the Pliocene multilayer and of the
     Corbières karst, summer 2023 against the average year, reported per well and as group medians of the driver-group
     contributions. (c) **MILLAS C2-1** (`10906X0039/C2-1`, recent alluvium on the Têt), summer 2023 against summer 2022:
     the Têt basin's canal intakes fell from 129.2 to 86.5 Mm³ (`docs/canal_basins.md`; 2.6 % imputed in 2023–2024).
   - *Rule-selected sample* (ordinary cases and failures): per aquifer group, the core well at the median and the core well
     with the lowest drought NSE of `p5_M2_D_r1` (ties broken by well code; a group with one core well gives one well),
     each explained for summer 2023 against the average year.
   - *What-if mitigations* (model responses under stated assumptions, with the range over the 10 seeds; never measured
     effects): (i) Pliocene drinking-water pumping within 5 km of NYLS-1 cut by 15 % in summer 2024 (`pliocene_dw_cut15`
     with that window); (ii) the Têt basin's 2023 canal diversions raised to their 2022 level (factor = the basin's 2022
     total over its 2023 total in `canal_basins_weekly.parquet`, ≈ 1.49) for 2023, read at C2-1 and every connected well
     in summer 2023; (iii) the crop change of `millas_orchard_to_vine_20ha` in summer 2023 (CQ16).
   - *Order.* Nothing above is computed before Gate R4 passes (`docs/gate_r4_checklist.md`); then the test windows are
     opened explicitly (`--allow-test-period`), and every case is computed by one script from this list.

Written on 2026-12-07 (Claude; the run settings of item 2c, as costed, before any black-box trial):

8. **The black box's run settings.** The tuning runs in bf16 with gradient checkpointing and cropped weeks
   (`HSTGNN_AMP=bf16`; the cost estimate of item 2b assumed them), and every final fit uses the tuning's crop, precision and
   chunk, read from its `best.json` (T120); R1 with 5 seeds for C and D, as in the approved estimate. One L4 session
   (`r4bb`) from a bundle whose code is exactly commit `ef926c9`, queued on 2026-12-07 to start when R4's Colab sessions
   (`r4m1`, `r4m2`, `r4m4`, `r4g`) have ended and been pulled (item 2c: after R4's Colab part).

Decided by Assil on 2026-12-07, evening (AskUserQuestion, recommendation first; the recommended option), before Gate R4 is
evaluated:

9. **Replay tolerance across machines** (Gate R4 criterion 3; Gate R3 criterion 2's 1 × 10⁻⁵ m stays the aim).
   - *What happened.* The first six real R4 checkpoints (`p5_M2_D_r1_lwo`, folds 0–2, seeds 0–1; Colab high-mem AMD EPYC 7B12),
     rebuilt on the laptop with the same torch (2.14.1+cpu), reproduce their saved predictions within 1.0–1.4 × 10⁻⁵ m: 1–5 × 10⁻⁶
     in model units (float32 rounding on another CPU), multiplied by the well's sd (largest at wells with sd 6–9 m). A real fault
     shows in centimetres or more (the smoke run's canal-slot drift: 0.567 m).
   - *Rule.* A checkpoint rebuilt on the machine type that made it must reproduce its predictions within 1 × 10⁻⁵ m; rebuilt on
     another CPU (the laptop, for every R4 run), within **1 × 10⁻⁴ m** (0.1 mm). The gate reports the largest difference over all
     seeds beside the verdict. Command: `PFE_DATASET=v5 python -m scripts.replay_check_v5 --tol 1e-4 --workers 3`.

Decided by Assil on 2026-12-14 (AskUserQuestion, recommendation first; the recommended option):

10. **Gate R4 criterion 3 is judged on the machine type that made each checkpoint** (item 9's same-machine rule, 1 × 10⁻⁵ m),
    with the cross-CPU replay reported beside it.
    - *What happened.* The full cross-CPU check, run on the project's new desktop (Intel Core i5-10400F, torch 2.14.1+cpu, the
      laptop being retired), replayed 790 R4 seeds: all 190 Kaggle seeds within 8.5 × 10⁻⁶ m, and 590 of the 600 Colab seeds
      (high-mem AMD EPYC 7B12) within item 9's 1 × 10⁻⁴ m; 10 seeds of M1's two refit runs (`p5_M1_A_r1_refit`,
      `p5_M1_B_r1_refit`) differ by 1.1–5.3 × 10⁻⁴ m, each at one well (BSS003FATM/X in arm A, 10963X0090/CARRIE in arm B;
      up to 1.2 × 10⁻⁴ in model units, median over all cells 4 × 10⁻⁷). A replay repeated on one CPU is bit-identical, and the
      larger gaps appear only for checkpoints made on Colab's AMD CPUs (the Kaggle seeds, whose CPU model was not recorded,
      replay here within 8.5 × 10⁻⁶ m): most likely float32 differences between CPU vendors' maths-library code paths,
      sub-millimetre, not a fault (a fault shows in centimetres). By item 9's
      letter criterion 3 fails for those 10 seeds (`results/logs/replay_check_v5_colab.csv`, `..._kaggle.csv`).
    - *Rule.* Every Colab seed (M1, M2, M4: 600) is replayed on a Colab high-mem runtime with CPU model AMD EPYC 7B12, the type
      that made it, against 1 × 10⁻⁵ m (`run_v5_cpu.sh` step `replay_check`); the Kaggle seeds by a Kaggle kernel's
      `replay_check` (Kaggle does not let us choose the CPU model; its model is logged since 2026-12-14). Criterion 3 passes if
      every seed passes on its own machine type; the cross-CPU differences (largest 5.3 × 10⁻⁴ m) are reported beside the verdict
      as a documented deviation from item 9's cross-CPU tolerance. The tolerances themselves are unchanged.

Written on 2026-12-17 (Claude), before any R5.3 number is computed on a test window and before the black box's final fits
exist (§6 names the measures; this item fixes the runs, windows and reading rules):

11. **R5.3: the explanation benchmark's runs, windows and reading rules.**
    - *Runs.* Hybrid: the main model `p5_M2_D_r1` (10 seeds). Rewired graph (arm E): the five degree-preserving draws
      `p5_M3_Edeg0_r1` … `p5_M3_Edeg4_r1` (5 seeds each, refitted on their graphs). Black box: the final R1 fits of arms D and
      C (item 8, 5 seeds each), when they exist; the black box has no arm E run, so its graph comparison is D against C.
    - *Windows and wells.* The 33 core wells; summer 2023 (2023-06-01 to 2023-09-30, flagship (b)'s window) as the primary
      window and summer 2024 (2024-06-01 to 2024-09-30, flagship (a)'s window) beside it; the reference is the average-year
      forcing of item 7. Groups: the five intervenable report groups of `configs/explain_groups.csv` (recharge, attributed
      pumping, unattributed pumping, canal, river); the residual is never intervened on.
    - *Fidelity+/−* (Azzolin et al., arXiv:2406.15156) as `src/explain/faithfulness.py` defines them for the hybrid and
      `src/explain/blackbox.py` for the black box (Integrated Gradients and GNNExplainer aggregated by report group and by
      relation), per well and seed; the table gives medians over wells with the interquartile range, and the hybrid's
      largest superposition error.
    - *Deletion curves.* Each method's own ranking (the hybrid's exact contributions; the black box's Integrated Gradients by
      group and by its 20 largest driver nodes), the removed inputs replaced by the reference, against 20 seeded random
      orders; per well the area under the normalised curve minus the random orders' median area. A ranking is better than
      chance if that difference is positive at more than half of the wells.
    - *Randomisation sanity check* (Adebayo et al. 2018, arXiv:1810.03292). Per-(well, group) attributions compared by the
      Spearman correlation of their absolute values, sign agreement and mean absolute change (m): (i) trained against the same
      seed with its parameter encoder's weights shuffled (hybrid) or every layer's weights shuffled (black box); (ii) the
      hybrid against each rewired draw (seed-averaged attributions); (iii) the reference for how far an explanation moves
      without any randomisation: every pair of two trained seeds of the same run. **The check passes** if the median
      correlation of (i) is below the median between-seed correlation of (iii); (ii) is descriptive (a model refitted on
      another graph sees the same forcing anomaly and is expected to agree in part). Plot: the three distributions per
      model and window.
    - *Order.* The hybrid half runs on the laptop (replay only, no fitting); the black-box half after its final fits, on the
      machine type that made them (Colab L4); Gate R5's table and plot are generated by one script from the saved outputs.

Decided by Assil on 2026-12-17 (AskUserQuestion, recommendation first; the recommended option), after reading R5's test-period
case studies, so exploratory by construction:

12. **A post-hoc sensitivity on the river and canal signs.**
    - *What happened.* R5's reading (step 16 note, 2026-12-17) found that the main model reproduces the 2023 local rises of the
      deep Pliocene but credits them mainly to negative river responses (less discharge, higher head) on links whose sign Gate 3
      left open, the Agly at Estagel having almost dried up in 2023; pumping gets +0.06 to +0.12 m. No hydraulic path lets a
      river's stage lower a head (a losing river feeds the aquifer more, a gaining one drains it less, when its stage is
      higher): what the ontology does not know for those links is whether the connection exists, not its direction.
    - *Run.* `p5_S1_D_structure_r1`: `p5_M2_D_r1`'s command with `--signs structure` (every channel at its physical sign: river
      and canal non-decreasing as well), R1, reconstruction 1, 10 seeds, on a Colab high-mem runtime with CPU model AMD EPYC
      7B12 (M2's machine type), from a bundle whose `src/` is a committed state; block `p5_S1` of `scripts/run_v5_cpu.sh`
      (one command: ≈ 2.5 h, ≈ 0.7 units).
    - *Reading* (descriptive; no Holm family, never replacing the main model): (a) accuracy: per-well drought log RMSE ratio
      against `p5_M2_D_r1` with its cluster-bootstrap interval, beside M2's same-arm band; (b) the explanation: the 2023-against-
      2022 and 2024-against-2023 decompositions of the Pliocene core wells, as in the reading (does the credit for the 2023 rises
      move to the pumping on the graph's links?); (c) the river responses: none negative, by construction.

Written on 2026-12-17 (Claude), before any observation recorded after the v5 freeze has been pulled; the timing decided by
Assil the same day ("don't care about when, just let's finish"):

13. **R7.1, the post-freeze check: the only genuinely unseen data.**
    - *When.* As soon as Gate R6 passes, with the weeks available then; at least 4 post-freeze weeks with complete
      forcing (else the pull waits until there are 4). The pull date and the window are recorded before scoring. A later
      refresh with more weeks is optional and, if made, reported beside the first, never replacing it.
    - *Window.* Every model week after dataset v5's last week (2026-11-22) up to the last week with complete forcing at the
      pull; heads observed in those weeks as Hub'Eau serves them at the pull (values qualified "Incorrecte" excluded and
      placeholder weeks masked by the v4/v5 rules; the validated share reported, since validation lags by months). Wells:
      the 33 core wells with at least half of the window's weeks observed.
    - *Models: the frozen checkpoints only, no refit.* v5 main `p5_M2_D_r1` (10 seeds) and `p5_M2_C_r1`; v4 main
      `p4_B2_D_r1` (Hybrid v1, frozen, tag `phase4-v1-frozen`); the training-period weekly climatology of each well as the
      skill reference.
    - *Inputs for the new weeks.* Appended to the frozen tables with the frozen rules and nothing else: SAFRAN (the
      `latest` file), river discharge (Hub'Eau hydrometry), pumping and canal intakes by the dataset's rules for years not
      yet published; every training statistic, centre, SGI reference and graph export unchanged. **Integrity check:**
      each checkpoint replayed on the extended inputs reproduces its saved predictions for every week up to 2026-11-22
      within the replay tolerance (§9 items 9–10); a failure stops the check.
    - *Measures.* Per well over the window: RMSE, bias and skill against the climatology; the primary comparison is the
      per-well log(RMSE v5 D / RMSE v4 D), median over the wells with its cluster-bootstrap interval (v5 confirmed over v4
      if the interval lies below 0); D vs C the same way; SGI class agreement. NSE over so short a window is reported but
      not read. Descriptive: no Holm family.

Written on 2026-12-17 (Claude), before the black box's final fits exist (§6 names the comparison; this item fixes its form):

14. **The black box's accuracy contrasts** (exploratory, as v4 reported them; no Holm family). R1, drought, the 33 core
    wells, per-well log(RMSE a / RMSE b) with its cluster-bootstrap interval and the same-arm bands, as `arms_report`
    computes them: (i) the knowledge graph's edges against the distance graph's on the black box, `hstgnn_D` vs `hstgnn_C`
    (5 seeds each, same L4 machine type); (ii) the hybrid against the black box on the same edges, `p5_M2_D_r1` vs
    `hstgnn_D` (10 and 5 seeds; CPU and L4: the contrast crosses machine types by nature, said beside it). Wired into
    `configs/phase5_contrasts.json` once the final fits exist and their saved predictions are checked to have the format
    `arms_report` reads.

Written on 2026-12-22 (Claude), after v5's test scores were known and before any refit or forecast of these items exists:

15. **Dataset v5c, a data-quality sensitivity** (exploratory). An audit of the raw records found three faults in v5
    (`docs/data_audit_2026-12-22.md`): BNPE reporting gaps read as declared zero pumping, a broken head series at
    10912X0024/F, and one impossible value at a non-core well. v5 stays the dataset of record. Block `p5_G` refits A, B, C,
    D and D without sign rules in R1, and C and D on left-out wells, on v5c with v5's tuned settings, 10 seeds,
    reconstruction 1, on Kaggle CPU. The reading rules are §4 of the audit note. The scores of 10912X0024/F were seen before
    its rule was written; the pumping rule was written from the declarations alone. v5's fits ran on Colab CPUs and v5c's
    run on Kaggle's, so a v5c-against-v5 difference also contains the machine effect: contrasts are read within v5c.

16. **A forecast mode for the hybrid** (exploratory, nothing is trained). The subject asks for warnings of the form "a
    critical fall of the level of aquifer X in Y months"; until now only Chronos-2 forecast. The frozen checkpoints
    `p5_M2_D_r1` (the main row) and `p5_M2_C_r1` are used, 10 seeds averaged.
    - *Forecast.* For issue week t0 and horizon h (4 and 12 weeks), the simulation is recomputed with every stress after
      t0 replaced by its training-period mean for that week of the year, and the last known error of the simulation is added,
      damped: rho^(h + age) × (observed − simulated) at the last observed week, at most 26 weeks old. This is Chronos-2's
      information set: observed heads and reconstructed forcings up to t0, only the calendar after it.
    - *Two choices, made on validation only,* per run and horizon, by the median NSE of the core wells: rho per week in
      {0, 0.8, 0.9, 0.95, 0.97, 0.98, 0.99, 1}, and the future recharge, either the soil bucket run forward from its state at
      t0 with mean rain and ETP, or the training mean of the simulated recharge.
    - *Upper bound.* The same with the real forcing after t0 ("known forcing"): what a perfect weather and pumping forecast
      would give. Never compared with Chronos-2 as an equal.
    - *Combination.* The plain average of the D forecast and fine-tuned Chronos-2, with no fitted weight.
    - *Reading,* drought, 33 core wells, on the weeks all compared forecasts share: median NSE and skill against anomaly
      persistence, and the per-well log RMSE ratio against anomaly persistence and against fine-tuned Chronos-2 with its
      cluster-bootstrap interval. "Low level" warnings (SGI below the 20 % quantile): detection, false alarms and critical
      success index, beside the same scores of anomaly persistence and Chronos-2. The test period is read once. No Holm
      family; every row is reported, whatever it shows.

Written on 2026-12-22 (Claude), decided by Assil the same day with `docs/final_plan.md`, before any week after 2026-11-22 has
been pulled:

17. **Item 13's timing changes: the post-freeze weeks are pulled only after the final model is frozen** (Gate 2 of
    `docs/final_plan.md`), no longer as soon as Gate R6 passes. One more model round is planned (dataset v5c, land cover in the
    recharge); pulling the new weeks earlier would let them inform it. Item 13's window rule, integrity check and measures stay.
    The final model is scored beside the frozen v5 and v4 checkpoints, on the weeks after its own freeze as well as on the whole
    window.
    - *Fixed on 2026-12-27, before any such week is pulled.* The final model is `p5_H_D_cover_r1`, beside its arm C
      (`p5_I_C_cover_r1`). Three contrasts are added to item 13's two, read the same way (median per-well log RMSE ratio with its
      cluster-bootstrap interval, descriptive): final D vs v4 D, final D vs v5 D, final D vs final C. Heads, climatology and SGI references
      come from v5c; they differ from v5's at 10912X0024/F only. "After its own freeze" means the weeks that start after the day of the tag
      `final-model-frozen`; they get their own report once 4 of them have complete forcing, so not at the first pull. The scoring script
      refuses to run while that tag does not exist (`src/analysis/post_freeze.py`, `--after`).
    - *Pull and window, recorded before scoring.* The tag was set on 2026-12-27 on commit `e22c883` (126 test modules pass, 1 excluded by design), and
      the snapshots were pulled minutes later. Window: the 4 weeks ending 2026-11-29 to 2026-12-20, the minimum of item 13; 32 core wells
      qualify; about 80 % of the values are not validated yet. Before scoring, only the completeness of the new data and the revisions of
      older weather were looked at. All four weeks fall before the day of the tag, so a report on weeks after the model's own freeze comes later.
    - *Outcome* (2026-12-27, `docs/results_post_freeze.md`; all 50 replays pass the integrity check). Final D vs v4 D −0.005 [−0.195, +0.273], vs v5 D
      −0.017 [−0.077, +0.014], vs final C +0.078 [−0.118, +0.470]: no difference shown. Item 13's own rule: v5 is **not confirmed** over v4
      (+0.004 [−0.166, +0.352]). v5 D vs v5 C +0.107 [+0.004, +0.278]: the distance graph is ahead there, the interval only just clear of 0. Seen
      afterwards, so not a test: at the 20 Pliocene wells final D's error is larger than final C's (median +0.51).

Written on 2026-12-24 (Claude), before any model with land cover exists and before Gate 1 of `docs/final_plan.md` is reported. The
maps and the weather were read to write it; no head and no score of a land-cover model was:

18. **Land cover inside the recharge** (Phase 2 of `docs/final_plan.md`; exploratory, no Holm family). Until now every model
    gives the soil the same reference evapotranspiration whatever grows on it. Here the ontology's land cover sets how much rain
    evaporates or runs off before it can recharge the aquifer.
    - *Surface.* Land cover is measured where the graph says the rain enters: for each well and recharge channel (local,
      regional, leakage), the mapped outcrop its recharge influences are derived from, inside the weather cells. Every one of the
      142 surfaces is fully mapped.
    - *Map.* One fixed map: the registered parcels of 2019 (RPG, the last training-period edition), and CORINE 2018 wherever no
      crop parcel is registered. It does not change over the years, on purpose: the yearly maps start in 2015, so a dated map
      would put a false break there; much of the registered growth is new declarations (orchards 2015 to 2025: +876 ha, only 86
      by conversion); and the one large real change, the loss of vines, falls mostly in 2024 and 2025 (LU-1). The test is about
      land cover in space, not about land-use change.
    - *Evaporation factor.* K(t) = area-weighted mean over the classes of the surface. Crops: the FAO-56 calendars already in
      `configs/lu_crop_classes.csv`; off season, an annual crop keeps its initial-stage value (bare soil still evaporates), a change
      from the demand index, where it is 0. CORINE classes: the seasonal values of Nistor 2018, Table 1
      (doi:10.21163/GT_2018.132.08), copied in `configs/lu_clc_factors.csv`, seasons as there (March to May, June to August,
      September and October, November to February); a missing cold-season value takes the initial-season one. Every value is
      capped at 1.30, the upper limit FAO-56 gives for the grass reference (chapter 7).
    - *Sealed share.* F = area-weighted share of impermeable ground: 0.90 in CORINE class 111 and 0.55 in 112 (middles of the
      ranges in CORINE's definitions), 0.75 in 121 and 0.55 in 122 to 124 (assumptions), 0 elsewhere. Without it a town, which
      evaporates little, would look like a good recharge area.
    - *Model.* The soil bucket of §3 point 3 receives (1 − F) × rain and K(t) × ETP instead of rain and ETP. Nothing else
      changes: no new parameter, arm D, v5's tuned settings, dataset v5c, reconstruction 1. More rain still never lowers a head,
      because 1 − F and K do not depend on the weather. The areas, the factors and the rule that joins them live in the
      knowledge graph, and the export carries K and F; a test compares them with the source tables.
    - *Three rows,* 10 seeds each, in R1 and on left-out wells (R2), on Kaggle CPU: with land cover; without (`p5_G_D_r1` and its
      `_lwo`, already fitted); shuffled. *Shuffled:* within each channel, the surfaces' cover is permuted so that every surface gets
      the cover of a different one; for the local and leakage channels the donor well is more than 2 km away. Wells that share a
      surface share the donor. Seed s uses draw s. Weather, outcrops and weights stay the well's own.
    - *Keep or drop.* The measure is the median over the 33 core wells of log(RMSE with / RMSE without), **on the validation weeks
      only** (January 2020 to April 2022), in R1 and on left-out wells. Land cover is **kept if both medians are at most +0.02**, and
      dropped otherwise. The margin is 2 % of RMSE: above arm D's own seed noise there (two sets of ten seeds differ by up to about
      0.005 in R1 and 0.009 in R2) and below the 0.05 this plan calls a meaningful effect.
    - *What may be claimed.* "The model uses the wells' own land cover" only if real cover beats shuffled cover, with a
      cluster-bootstrap interval of log(RMSE real / RMSE shuffled) below 0 on the same weeks, in R1 or R2. If it is kept without
      that, it is kept as a mechanism for explanations and scenarios, and said to bring no measured accuracy. The three rows are
      reported whatever they show. Drought scores are read once, after the decision, and cannot change it.
    - *If kept,* the final model is arm D with land cover, and C and D without sign rules are refitted with it, so that every
      contrast compares arms with the same inputs (C's surface is its whole weather cell, since its edges know no outcrop). If
      dropped, the runs of block `p5_G` stay the final ones. No setting is tuned again.
    - *Size of the lever,* from maps and weather only: around the wells (local channel) K averages 0.28 to 1.02 and F 0 to 0.38. With one same soil
      everywhere (100 mm), land cover moves the simulated recharge of the local surfaces by −21 % to +33 %. The regional channel
      has only 7 different surfaces for the 32 core wells that have it, so there the shuffled control is weak.
    - *Limits.* Irrigated crops evaporate canal and borehole water too, which this soil does not receive, so recharge under them is
      underestimated. Leaks from town pipes are ignored. The coefficients are published averages, not measurements of this plain.
    - *As built* (written on 2026-12-26, after Gate 1 and before any fit). A parcel registered without a crop (class `no_crop`: fallow
      and other uncropped land) counts as not registered, so CORINE covers it. The shares and F come from rule 68 of the graph and K
      from the graph's coefficients (ontology 0.14.0); `tests/test_landcover.py` recomputes all three from the source maps. The leakage
      channel reaches F 0.42. The shuffled control takes, for each channel and draw, a random one-to-one assignment (seed 20261226) that
      forbids a surface's own cover and, in the local and leakage channels, any donor within 2 km. The runs are `p5_H_D_cover_r1` and
      `p5_H_D_shuffled_r1` with their `_lwo` (block `p5_H`, 12 fits), and `src/analysis/land_cover_reading.py` applies the rule above.
    - *Outcome* (2026-12-27, `docs/results_land_cover_v5c.md`). On the validation weeks: +0.002 in R1 and −0.002 on left-out wells against the
      model without land cover, so it is **kept**. Own against shuffled cover: +0.002 and +0.003, no measured difference, so the claim about
      the wells' own land cover is **not** made. The import of the runs prints drought medians, so they were on screen a minute before the
      decision; the rule had been committed before any fit and leaves nothing to choose.
    - *The final arms* (written on 2026-12-27 before any of their fits; block `p5_I`, 7 fits of 10 seeds on Kaggle CPU). The final model is
      `p5_H_D_cover_r1`. Arm C (`p5_I_C_cover_r1`, R1 and left-out wells) and arm D without sign rules (`p5_I_D_none_cover_r1`, R1) are
      refitted with land cover and nothing else changed. **One precision on arm C's surface:** it is the *land part* of the weather cell. Four of
      its 32 cells, which serve 8 of the 33 core wells, are 74 to 80 % sea; rain on the sea recharges no aquifer, and arm D's outcrops stop at
      the coast, so counting the sea would have handicapped arm C. Lagoons stay, as in arm D. C's cover comes from the maps, not from the
      graph, like its edges. `src/analysis/final_arms_reading.py`, written before the fits, asks whether each conclusion of block `p5_G` holds with
      land cover (same class, overlapping intervals); B vs A is not refitted. Nothing it shows can change the final model.
    - *Outcome of the final arms* (2026-12-27, `docs/results_final_arms_v5c.md`). All three refitted conclusions hold; every class stays
      "undecided". Drought: D vs C +0.010 [−0.143, +0.147] in R1 and +0.059 [+0.006, +0.224] on left-out wells (p 0.22; the interval is on arm C's
      side, the test over the 14 clusters does not confirm it), sign rules against none +0.003 [−0.005, +0.063].

Written on 2026-12-29 (Claude), before any zone is computed. Read to write it: the groundwater plan of the plain (SAGE des nappes du
Roussillon, PAGD of 13 February 2020), where the declared pumping points sit, and the list and total area of the official protection zones. No recharge
per place and no pumping-to-recharge ratio had been computed:

19. **Functional water-use zones** (step 7 of `docs/final_plan.md`; the subject's "zone de recharge prioritaire", "zone d'abstraction intensive",
    "zone de drainage agricole"). Descriptive maps from ontology rules. No model reads them, and the frozen model is not touched.
    - *Rain recharge.* A soil-water balance per place: the soil receives (1 − F) × rain and loses K(t) × ETP (weather of the SAFRAN cell, land cover as in item 18), with
      the evaporation formula of the model's bucket; what exceeds the soil's capacity is recharge. No percolation parameter. Capacity 100 mm, and 50
      and 150 mm as the two alternatives. Mean of the 20 years 2005 to 2024. It is only the rain that falls on the spot: rivers, canals, the karst and
      the border hills also feed these aquifers, and the maps say so.
    - *Priority recharge zone.* Squares of 1 km (Lambert-93) of the département inside the plain's box, at least half of which is outcrop of one of the
      four aquifers (recent alluvium, ancient alluvium, Pliocene, Corbières karst; BD LISA, order 1). A square belongs to the aquifer with the most outcrop in it, and
      land cover is measured on that outcrop. **A square is a priority zone of its aquifer if its rain recharge is in the upper third of that aquifer's squares.** Per
      aquifer, because rain on the alluvium does not replace rain on the Pliocene. One third is a choice, the same as for high-demand zones, so the
      number of zones means nothing; where they are does. An aquifer with fewer than 12 squares gets none.
    - *Intensive abstraction zone.* By commune, not finer: most declared points sit at the centre of their commune. Communes with at least half of their
      territory on the outcrop of the four aquifers. **A commune is an intensive abstraction zone if the groundwater declared there (yearly mean 2020 to
      2024, every use, dataset v5c) exceeds the rain recharge of its own aquifer outcrop.** The plain meaning: more is pumped there than the rain puts back,
      so the commune lives on water coming from elsewhere. Undeclared wells are not counted, so a commune that does not pass is "not shown", never "not
      intensive".
    - *Agricultural drainage zone.* Defined in the ontology and left empty, with the reason, unless a public map of drained fields is found in a short search.
    - *Confidence.* Confident if the place passes with the three soils, probable if it passes with 100 mm and one other, possible with 100 mm only.
    - *Outside check, not a validation.* The official protection zones ("zones de sauvegarde", file of 18 March 2024) are compared with the priority zones of the
      same aquifers: share of the protected outcrop that lies in priority squares, against the share of all the outcrop. They were drawn for drinking water, around well fields and
      along rivers, so agreement is not expected everywhere; the result is reported either way and changes no rule.
    - *Two changes after the first run* (2026-12-29, the first maps had been seen). (1) **Lagoons, lakes and marshes are left out** of the outcrop (CORINE classes 4
      and 5). The first map made the coastal lagoons priority recharge zones, which is wrong: rain on a lagoon does not enter the aquifer. (2) **The amounts are
      too high.** This soil lets through 145 to 225 mm a year, Météo-France's own soil model (SIM2 drainage) 71 to 80 mm on the same squares, so the three soils do not cover
      the real uncertainty. The rule stays as written. For the pumping zones the error is on the safe side: a commune that passes with too much recharge
      also passes with less. The communes that pass only with Météo-France's drainage are listed beside, under their own name. For the recharge zones only the order of
      the squares counts, and it follows towns and crops more than rain; the report says so.
    - *In the graph* (2026-12-29, ontology 0.15.0). The same rule as SHACL-AF rules of orders 80 to 82 on stored estimates, and the zones as classes defined by axioms; the tables of this item are the oracle of
      `tests/test_zones_kg.py`. The drainage class is empty, with its reason on the concept. The farm signs of item 21 are the rule of order 83, the crop results of item 20 are facts (CQ16).

Written on 2026-12-29 (Claude), before any effect of a crop change is computed. Read to write it: the plan's volumes and maps, the areas of irrigated crops
per commune, the declared pumping per management unit, and the published coefficients below:

20. **Where would less thirsty crops help each aquifer most?** (step 8 of `docs/final_plan.md`, the subject's own question; CQ16). Descriptive, under stated
    assumptions. No model is trained, and the frozen model is only run forward.
    - *The change.* In every commune, **one tenth of the irrigated land** goes from its present crops to **vines without irrigation**. Present crops: the classes that are usually
      irrigated (orchards, citrus, vegetables, artichokes, maize), in the mix of the parcels registered in 2024. The census says 5 % of the vines are irrigated.
      Everything is proportional, so the effect of another share follows.
    - *Places and aquifers.* The 78 communes of the plan's six management units (`configs/management_units_communes.csv`, read from its map 9). Two aquifers, as in the plan:
      the Pliocene (FRDG243) and the Quaternary (FRDG351, recent and ancient alluvium).
    - *Three effects, always shown apart.*
      1. **Less pumping.** One tenth of the farm pumping from the aquifer. Volumes per unit come from official estimates, never from our graph, whose attribution of farm wells is
         not reliable (below). Pliocene: the 2010 study and the 2018 registration campaign. Quaternary: the 2010 study, and what is declared in 2020 to 2024 minus the 2018
         registration. Inside a unit the volume is shared between communes in two ways: by their declared farm volume, or by their registered irrigated parcels lying where the aquifer exists.
      2. **Less irrigation water leaking down.** Water applied = need / efficiency, with the FAO efficiencies (drip 0.90, sprinkler 0.75, gravity 0.60; Training
         Manual 4, table 8) and the methods of the 2020 census (`configs/irrigation_methods.csv`). Low: only gravity leaks, one minus its efficiency (the plan says drip and
         micro-sprinklers return nothing). High: every loss leaks, and gravity returns 0.53, measured in the Crau (doi:10.1016/j.apgeochem.2017.10.001).
      3. **A different share of the rain.** What percolates under rain-fed vines, minus what the rain percolates under the irrigated crop.
      Effects 2 and 3 go to the aquifer at the surface, on the share of the irrigated parcels lying on its outcrop.
    - *Soil balance,* weekly, 2005 to 2024, land-cover coefficients of item 18. Capacity 100, 150 and 200 mm: fruit trees and vines root 1 to 2 m deep (FAO-56, tables 19 and
      22). The irrigated crop evaporates K × ETP; from April to September irrigation brings the soil back to half its capacity when it would fall below (depletion
      fraction 0.50, FAO-56 chapter 8). A rain-fed soil evaporates less in proportion once under half its capacity (FAO-56), or by the formula of the model's bucket, as
      the alternative. Water above the capacity percolates.
    - *Irrigated land:* the registered parcels, or the irrigated hectares of the 2020 census by farm site (a commune under secrecy takes its registered area times the ratio of its unit).
    - *Range.* Every combination of these alternatives is computed; the lowest, the mean and the highest are reported. "Gain" if the lowest is above 0, "loss" if the highest is
      below 0, otherwise "depends". **Where most:** communes ordered by the mean effect; a commune is a robust first choice if it is in the first ten for each of the four ways to
      place the pumping.
    - *What decides is the water source,* so one more table gives the effect of one converted hectare watered from the Pliocene, from the Quaternary, or by a canal, per crop, and the share of
      groundwater above which the aquifer at the surface gains.
    - *Vines irrigated by drip instead* are a second row: only the difference in need is saved.
    - *The frozen model.* `p5_H_D_cover_r1` run forward with one tenth of the irrigated classes of every outcrop turned into vines and one tenth less farm pumping, from the start of the
      record: mean change of the level over 2020 to 2024 at the 33 core wells, median and range of its 10 seeds, the two causes also apart. The model received the declared volumes only and
      mostly without an aquifer, so this part is a simulation under assumptions, not evidence.
    - *Not counted:* canal leaks (assumed unchanged), leakage from the Quaternary to the Pliocene, runoff, income, soils, markets and water rights. This is not advice to farmers.
    - *Found while preparing it.* Our graph gives the Pliocene 3.8 Mm³ of farm pumping in 2018; the registration campaign of that year counted 9.6, the gap being mostly in the Têt valley
      (1.1 against 4.2). The rule behind it was measured on recorded boreholes, few of them farm wells. Farm links were "possible" only and outside the main policy, so no result
      changes; but they must not be used for the Pliocene.
    - *Outcome* (2026-12-29, `docs/results_crop_change.md`). Pliocene +0.9 to +1.5 Mm³ a year, Quaternary +0.4 to +2.3. Robust first choices: Thuir, Saint-Féliu-d'Avall, Saint-Féliu-d'Amont and Millas for
      the Pliocene; Torreilles, Salses-le-Château, Saint-Féliu-d'Avall and Claira for the Quaternary. The water source decides: a field watered from a well leaves 3,800 to 6,700 m³ per hectare in its
      aquifer, a canal-watered one little or nothing.
    - *Added after the first results.* (1) Vines with the winter evaporation of the crop they replace, because FAO-56 (table 12, note 1) warns that its starting coefficients are too low for soils
      often wetted by rain: the canal-watered field then costs the aquifer below water, the Quaternary total becomes −0.1 to +1.8 and Saint-Féliu-d'Avall is no longer robust there. The same
      low winter values are in the land cover of item 18, so the recharge under crops is probably too high there as well (limit of the frozen model, not changed). (2) The gain per
      hectare by commune divides by the larger of the two areas, because the census counts hectares at the farm's office.

Written on 2026-12-29 (Claude), before the communes are classified. Seen before: the shares of drinking water and farming in the communes flagged by item 19, the
quartiles of the census indicators over the plain, and the restriction days per year:

21. **Restrictions, farms and competing uses, by commune** (step 11 of `docs/final_plan.md`; the subject's "vulnérabilité sociale des petits agriculteurs" and "conflits d'usage"). A small
    description. No model reads it, and restriction orders stay out of every model input.
    - *Restriction days.* VigiEau's history by commune and day, 2012 to 2026-11-26: days per year at alert or above and at crisis, for surface water and for groundwater; the median and the range
      of the 78 communes of the plan. They differ little inside the plain, so a timeline is shown, not a map.
    - *Signs of fragile farming,* from the census of 2020, for communes with at least 10 farms. Three yes-or-no signs, never added into a score: **small** (mean standard output under 100,000 € per farm, the
      census's upper limit of a small farm), **dependent on irrigation** (at least half of the farmland irrigated), **ageing** (at least half of the managers are 55 or older). A figure under statistical secrecy makes the
      sign "unknown", never "no".
    - *Competing uses.* Drinking water and farming each take at least one fifth of the groundwater declared in the commune (mean 2020 to 2024), and the commune is an intensive abstraction zone of item 19
      (confident or probable; "possible" if only with Météo-France's recharge). It says that two uses draw on the same short resource, not that people are in conflict.
    - *What the change of item 20 would cost farmers.* Standard output and jobs per hectare of irrigating farms specialised in fruit, in vegetables and in vines (`configs/farm_types_2020.csv`): the
      difference per hectare, per cubic metre saved, and for one tenth of the irrigated land. Standard output is a potential production at average prices, not an income.
    - *About places, not people:* communes, no farm singled out, no ranking of farmers.
    - *Outcome* (2026-12-29, `docs/results_farms_and_uses.md`). Groundwater restricted at the median commune every year since 2016, at crisis level all through 2024. Eight communes with competing uses (1 confident, 3
      probable, 4 possible). No commune is known to have both small farms and half of its land irrigated. Fruit trees replaced by vines: −8,700 € of standard output per hectare, 1.5 € per m³ left in the
      pumped aquifer. The first figure coloured the communes by their number of signs, which this rule forbids; it was redrawn.

Written on 2026-12-29 (Claude), before the forecast below is run:

22. **One warning sheet, on a real forecast** (step 9 of `docs/final_plan.md`; the subject's "baisse critique du niveau de la nappe X dans Y mois", with its causes and what could be done). In French and in English.
    - *Forecast.* Chronos-2 fine-tuned (`results/v5/chronos2_ft`, frozen on 2026-12-07, dataset v5) from the last complete week of the pull of 2026-12-27, the week ending **2026-12-20**, 12 weeks ahead: to
      the week ending **2027-03-14**. Nobody knows the outcome yet. Nothing is trained or chosen on the new weeks.
    - *Low level.* The mean of the forecast weeks that end in March 2027, ranked against the well's own Marches up to 2019 (SGI, as in every report): "low" is under the 20 % quantile. The interval
      comes from the well's own past 12-week errors since 2020 (10 % and 90 % quantiles), not from the model's own uncertainty, which was never checked.
    - *Bulletin.* The class of December (observed) and of March (forecast) for the 33 core wells.
    - *The well of the sheet* is chosen by rule: among the Pliocene core wells forecast low in March, those the final model explains (validation NSE at least 0), the one with the lowest SGI; a tie goes to the well
      farthest below its 20 % level, in standard deviations. If no Pliocene well qualifies, all core wells; if none is low, the sheet says that no warning is due.
    - *Why.* The final model `p5_H_D_cover_r1`, 10 seeds, over the 12 weeks up to the issue date against an average year, with the existing rules that withhold unstable statements. It explains how the level came to be
      where it is, not the future.
    - *What could be done.* The final model run with (a) 15 % less drinking-water pumping within 5 km, (b) one tenth less farm pumping with the land cover of item 20, (c) for a well with a canal link, canal intakes 20 % higher. Each
      effect after 12 weeks (the measure in force during the 12 weeks before the issue date) and once established (in force from the start of the record, mean of 2020 to 2024). With what the graph says about the place: who pumps, the management
      unit and its official farm share, the restrictions in force. Not advice: the sheet says what the model answers.
    - *Checked in spring,* once: after the week of 2027-03-14, the forecast of the 33 wells against the observed levels (error, against the persistence of the last anomaly; low levels caught and missed). The forecast file is committed now
      (`docs/warning_sheet/`), so it cannot change.
    - *Amendment of 2026-12-29,* written after the forecast (`4db3212`) and the first explanation were seen, before any page was written. (1) The rule picks Millas C2-2, and there the final model simulates an average December
      where a very low one was measured: validation NSE ≥ 0 was too weak a test of "explains". The sheet of that well is kept and says that the model gives no cause. A second sheet is made for the next well down the same list whose low
      level in the month of issue the model also simulates (Bompas F2N3). (2) The chance of a low level is added: the share of the well's own past 12-week errors that would still end under its low limit. (3) The crop
      change is given only once established: crops do not change in 12 weeks. (4) Restrictions are read from VigiEau on the day the sheet is written, because the stored history stops on 2026-11-26 and a new order dates
      from 2026-12-04. (5) The usual level of the month in three periods (up to 2004, 2005–2019, since 2020) is shown: the model starts in 2005 and cannot explain an older decline.
    - *Outcome* (2026-12-29, `docs/warning_sheet/`). 18 of 31 wells forecast low or very low in March 2027 (S107, not measured since June 2025, is not counted: beyond 26 weeks a row is not a 12-week forecast). Bompas F2N3: the usual
      December level fell by 30 cm between 1990–2004 and 2005–2019 and by 32 cm more since; against an average year the model credits 6 cm to the lack of rain this autumn; 15 % less drinking-water pumping gives +1 cm after 12 weeks and +3 cm
      once established, for a gap of about 45 cm. Millas C2-2: no cause given; every December since 2022 is lower than all those before, and the model does not see it. Past warnings at 12 weeks: 79 % of the low months caught, 17 % of the
      warnings wrong, 47 % since the recovery began. The comparator of the spring check (`benchmark_2026-12-20.csv`) and the scoring code were stored the same day.

Written on 2026-12-29 (Claude), after Assil's Gate 3 decision of the same day and before the map of greenhouses is laid over anything or any balance is computed. Known when writing: the published
figures below, the number of greenhouses in the département (2,270), and the results of items 19 to 21:

23. **The olive grove that becomes an intensive greenhouse; irrigation methods; artificial recharge** (Gate 3 of `docs/final_plan.md`; the subject's first question: "Comment la conversion d'une oliveraie traditionnelle en
    serre intensive … impacte-t-elle à la fois la recharge des nappes, la qualité chimique de l'eau (nitrates) et la vulnérabilité sociale des petits agriculteurs ?"; CQ19 to CQ21). Descriptive. Nothing is trained and the
    frozen model is not touched. Every published figure is in `configs/greenhouse_figures.csv` with its document, page and a quote that a test finds again.
    - *One hectare before.* A traditional olive grove: rain-fed. Soil balance of item 20 (three capacities, two evaporation formulas, 2005 to 2024) with the FAO-56 coefficients of olives, in the weather cells of the olive parcels
      registered in 2024 in the 78 communes, weighted by their area. Nitrogen given: from none (assumption) to the regional dose, 30 + 10 × 1.7 t of olives = 47 kg a hectare (regional order of 21 March 2025, annexes 10 and G). What can
      leach is at most what is given.
    - *One hectare after,* counted in roof area. Two kinds, because the département has both (235 farms grow vegetables under glass or plastic, 62 of them heated):
      - **soil-grown:** two crops a year. Each evaporates 170 to 371 mm (doi:10.1016/j.agwat.2004.09.010) and lets 58 to 126 mm drain (Granados et al. and the tomato sequence of Cajamar, Almería). Low: two crops at the lowest values. High: one crop at the
        lowest evaporation and one at the highest, because two long crops do not fit in a year, both with the highest drainage. Nitrate leached: 86 to 203 kg of nitrogen per crop.
      - **soilless:** low, a measured year (pepper then tomato in the same station, July 2004 to July 2005): 842 mm applied, 277 mm drained, 614 kg of nitrogen in the drainage. High, the CTIFL's figure for a heated tomato crop
        that reuses its drainage: 10,000 m³. Nitrate: free drainage 247 (two tomato crops, doi:10.1016/j.scienta.2012.11.018) to 614 kg; with 85 % of the drainage reused, 15 % of that.
    - *Water, three effects, always apart* (m³ a hectare a year). (1) **Rain:** the roof keeps it off the soil. At worst it is led away, at best all of it is kept (let into the ground beside the greenhouse, or stored and used instead of
      pumped water). (2) **Pumping:** the water applied, if it comes from a well; nothing if it comes from a canal. (3) **Drainage** that leaks back to the aquifer at the surface: between none (collected) and all of it. "Loss" if even the highest total
      is below 0, "gain" if even the lowest is above 0, otherwise "depends". Totals for four cases: well or canal, roof water lost or kept.
    - *Nitrate.* Kilograms leached before and after, and how much clean water it takes to bring them to 50 mg/L (88.5 m³ per kg of nitrogen), also counted in hectares of olive grove whose recharge would be needed. Local evidence beside it, not mixed in: at
      Pia, BRGM measured 1,955 mg/L in the water leaving a soilless greenhouse and traced the nitrate of the shallow aquifer there to it (BRGM/RP-52745-FR), while wastewater explains most of the nitrate of that area.
    - *Small farmers:* facts side by side, never a score. The weight of one hectare in the region's official farm-size rule (olives 3.5, greenhouse vegetables 50); the price of the bare structure against the yearly output of a farm at the
      census's limit of a small farm (100,000 €); the share of the registered olive land lying in communes of small farms (sign of item 21); the days of groundwater restriction, which a rain-fed grove does not feel. Jobs only if a figure exists for both.
    - *Greenhouses that exist.* BD TOPO buildings of nature "Serre" in service, in the 78 communes: number, area, by commune, management unit and aquifer at the surface, and the rain recharge they take from it (the recharge of
      item 19 for the 1 km square they stand in). The map does not say whether a greenhouse is cultivated, heated, soilless, covered with solar panels or abandoned, so each is a "greenhouse", never an "intensive greenhouse".
      Has the conversion been seen? Olive parcels registered in any year from 2015 to 2025 that hold at least 500 m² of greenhouse are counted; the map gives no building date, so a count is not a history.
    - *Nitrate near greenhouses.* The points and period of `docs/results_nitrates.md`: Spearman's rank correlation between the mean nitrate and the share of greenhouse area in a circle of 1 km (0.5 and 3 km as sensitivity), with the same
      cluster-bootstrap interval. The alluvium is the reading, the Pliocene the contrast. An interval above 0 is worded "more nitrate where there are more greenhouses", never "greenhouses cause it": they stand among fields and towns.
    - *In the graph* (ontology 0.16.0). `IntensiveGreenhouse` and `TraditionalOliveGrove` are classes with the three properties the subject names (high need of irrigation, use of nitrogen fertiliser, level of water use), given by rules from the figures above, not by hand.
      Water-use level of a land use, against the crops usually irrigated in this plain, whose pumped water is 3,800 to 6,700 m³ a hectare (item 20): *none* if rain-fed; *low* if its highest figure is under theirs; *very high* if its
      lowest figure is above the highest of theirs; otherwise *high*. The subject writes "TrèsElevée"; the rule decides.
      Irrigation methods (drip, micro-sprinkler, sprinkler, gravity) with their efficiency, what they let return to the ground, and their share of the irrigated land in the census. Artificial recharge: the two tests of the plan
      of 2020 (p. 150), with what is not known about them (volumes); the plan says that it is practised "de manière ponctuelle et empirique", so its absence can be named as a gap, never as a measured cause of a low level.
    - *Not counted:* energy, plastic waste, pesticides, landscape, markets, subsidies, water rights. This is not advice to farmers.
    - *Outcome* (2026-12-29, `docs/results_greenhouse.md`). With a well and the roof water led away, −4,300 to −11,600 m³ a hectare a year in every case; with a canal and the roof water kept, +4,000 to +7,500. Nitrogen leached 172 to 614 kg against 47 at most. Soilless
      greenhouse "very high" water use, soil-grown "high", grove none. Two olive parcels at most have held a greenhouse since 2015, none since 2020. Nitrate does not follow the greenhouses within 1 km (rank correlation +0.10, −0.24 to +0.45); it does at 3 km (+0.58, +0.32 to +0.76).
    - *Added after the first results.* (1) Météo-France's drainage at the olive parcels (73 mm against our 126), because item 19 had shown that our soil lets too much through: the hectares needed to dilute the nitrate go from 12–43 to 21–75, and no verdict changes. (2) The sentence that the
      water reaching the shallow aquifer "changes little" was withdrawn: its mean does, its range does not.
