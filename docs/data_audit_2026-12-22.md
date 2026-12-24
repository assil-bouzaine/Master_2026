# Independent data audit (2026-12-22) and dataset v5c

Asked by Assil: "did we use the data correctly, did we clean it right". The audit read the raw records and dataset v5
directly, not our own reports. Sections 1 to 4 were written before any model was refitted on the corrected data.

## 1. Verdict

The cleaning is sound in general: no duplicate week, no missing forcing, the water balance of the forcing closes
(PE = rain − EVAP within rounding), quality codes are applied, and training statistics never use the test period. Three
faults were missed by every earlier review. The first one matters for the main story.

| # | Fault | Size | Who it touches |
|---|---|---|---|
| 1 | **BNPE reporting gaps read as zero pumping.** In 2014, drinking-water boreholes that declare in 2013 and 2015 have no row at all (La Négade: 1.28 Mm³ in 2013, nothing in 2014, 1.43 in 2015). | 7.3 Mm³ of drinking water from groundwater in the plain, against 35.7 Mm³ counted that year; also 243 small irrigation boreholes in 2020 (2.2 Mm³) and canal intakes in 2014 and 2018–2023 | Core wells with a false 2014 cut on their knowledge-graph links: SABIRO and LAFAR −100 %, PONT −69 %, PD5 −67 %, NYLS-1 −31 %, FE1 −11 % |
| 2 | **A broken head series.** 10912X0024/F: the reference elevation goes from 4.04 to 3.28 m NGF across a 269-day gap in 2013. | The mean level falls 1.54 m; the four Pliocene neighbours within 6 km fall 0.13 to 0.47 m | 1 of the 33 core wells (drought NSE: D −10.4, C −3.6, Pastas −6.5) |
| 3 | **An impossible value qualified "Correcte".** BSS004PRUL/X: −1,397,742 m NGF on 2025-04-10. | one day | A non-core well, in the test period: no effect on training or on any core score |

### Why fault 1 matters

- Hybrid-GNN v2 learns its pumping response from *declared* facility-years only. A gap was not flagged as imputed, so it
  counted as a declared zero and trained the response directly.
- We claim pumping effects only from differences between years. Training holds eight declared years (2012–2019), and one
  of them carried a cut that did not happen.
- At NYLS-1 the false cut of 2014 (−31 %) is larger than the real one of 2023 (−12 %).
- A cut followed by no rise teaches a model that pumping does not matter. So the statement "the data do not carry the
  pumping information" (`docs/paper_v5_plan.md` §2) is **not safe** until the refit below is read.

### Checked and left alone

- Twelve other core wells change reference elevation since 1990. For ten of them the producer handled it well: the depth
  jumps and the head stays continuous. NYLS-1 has a single day off by 0.37 m (2015-07-15), which moves one weekly mean by
  0.05 m.
- 10912X0061/F3N4 rises 0.8 m across a 31-day gap (November to December 2013) with a change of reference. It was climbing
  about 0.02 m a day just after the gap, so a real rise explains most of it, and it stays.
- 10911X0219/HIPPO2 has a 718-day gap (2016–2018) with a change of reference. Its level rises 0.44 m; the two nearest
  wells of its group, 26 km away, rise 0.42 and 0.59 m. Nothing shows a break, so it stays.
- A step test against the best-correlated wells flags slow drifts at TOR3, F3, NYLS-1 and MEDALU. None coincides with a
  gap or a change of reference, so they may be real and are not corrected.

## 2. Corrections (dataset v5c)

`src/dataset/corrected.py` builds `data/processed/dataset_v5c` from v5's own sources, snapshots, wells, folds and splits.

1. **Rule 6 of `src/dataset/bnpe_v3.py`.** A facility that declares a use before and after a run of at most two
   undeclared years is interpolated between its two neighbours and flagged imputed. A declared zero stays zero. A run is
   left alone when another facility within 50 m declares in it but in neither neighbour year (a change of code).
2. **`configs/series_breaks_v5c.csv`.** 10912X0024/F keeps only its weeks from 2013-12-12, measured on the current
   reference. No offset is estimated.
3. **A plausibility limit.** A head more than 500 m from its station's median is dropped.

`tests/test_bnpe_gaps.py` checks the rule and that no declared volume changed. With the new options off, v5 rebuilds byte
for byte.

v5 stayed the dataset of record until Assil decided otherwise. **He did on 2026-12-22: v5c is the dataset of record**
(`docs/final_plan.md`).

## 3. The refit (block `p5_G`, Kaggle CPU)

- The arms A, B, C, D and D without sign rules in R1, then C and D on left-out wells.
- Ten seeds each, reconstruction 1, v5's tuned settings unchanged: only the data differ.
- Results go to `results/v5c`.

## 4. Reading rules, fixed before the refit

All of this is exploratory: the audit was made after v5's test scores were known. The faults were found in the raw
records, not by searching for a better score.

1. **Do the conclusions survive?** D vs C (R1, left-out wells), B vs A and none vs hard signs are read with the rules of
   `docs/results_arms_v5.md`. A conclusion survives if its class is the same and the two intervals overlap.
2. **Did the gaps hide pumping?** For arm D, per core well with an exact-unit pumping link: the pumping gain on v5c
   divided by the gain on v5 (seed mean). Expected if they did: a ratio above 1 at the six affected wells, and closer
   to 1 at the others.
3. **Signs.** In the arm without sign rules, the share of well × seed pairs with a wrong-signed pumping response, v5c
   against v5. Expected if the gaps confused the model: lower on v5c, mostly at the affected wells.
4. **The 2023 rises of the deep Pliocene.** The pumping and river contributions of arm D for the same wells and dates as
   `docs/r5_river_shortcut_v5.md`. The paper's sentence on pumping information is kept, softened or withdrawn accordingly.

If none of the expected changes appears, the faults were real but harmless, and that is reported.

## 5. The result (read on 2026-12-24)

Tables: `docs/results_v5c.md` (`python -m src.analysis.v5c_reading --allow-test-period`). All 17 fits of the block ended
without error, ten seeds each.

1. **The conclusions survive, all four.** Same class ("undecided") and overlapping intervals: D vs C +0.015 [−0.130, +0.099]
   (v5 +0.028), D vs C on left-out wells +0.071 [+0.010, +0.215] (v5 +0.150), B vs A +0.145 [+0.065, +0.316] (v5 +0.123),
   hard signs vs none +0.000 [−0.011, +0.052] (v5 +0.006).
2. **The gaps did hide pumping, clearly at two wells.** The pumping response is 8.5 times larger at PD5 and 6.6 times at
   PONT, and there no seed of one dataset overlaps the other's. It is 2.6 times larger at SABIRO and 1.3 at LAFAR, but with
   overlapping seeds. It does not grow at FE1 (0.90) and NYLS-1 (0.54). The other 16 wells hardly move (median 1.06). The
   machine type is not the cause: v5's arm D refitted on Kaggle gives the same gains as on Colab.
3. **The wrong signs did not become rarer.** Without sign rules, 21 % of the pumping responses are wrong-signed, against
   18 % on v5; at the affected wells 27 % against 30 %. Only the unattributed pumping of the affected wells improves
   (32 % to 13 %). The ontology's sign rules are as necessary as before.
4. **The credit for the 2023 rises did not move.** At the eight Pliocene wells that rose, the river still gets a median
   +0.31 m and the pumping +0.07 m. None of the eight is one of the six affected wells, so the correction could change
   little there: this question was a weaker test than it looked.

**The paper's sentence is softened, not kept and not dropped.** "The data do not carry the pumping information" is too
strong: where a false cut was removed, the model learned a much larger pumping response. What the evidence supports: *at the
wells that rose in 2023, the declared yearly volumes do not let the model credit the cut in pumping, even after correction;
and gaps in the declarations, read as zeros, can hide most of a well's pumping response.*

Limits: two clear wells are few, the refit is exploratory, and a larger response is not proof of a true one, because the
real pumping effect at these wells is unknown.
