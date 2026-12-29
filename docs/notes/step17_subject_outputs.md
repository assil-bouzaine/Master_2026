# Step 17 — the subject's missing outputs (Phase 3 of `docs/final_plan.md`)

## Zone maps, first half (step 7, 2026-12-29)

**What was done**
- Three downloads, checked against published totals: commune boundaries, the farm census of 2020 by commune, the official drinking-water protection zones
  (`src/ingest/communes.py`, `ra2020_communes.py`, `protection_zones.py`; `data/README.md`).
- Rules committed before any zone was computed (`d22116c`, plan v3 §9 item 19). Code `src/dataset/functional_zones.py`, tests `tests/test_functional_zones.py`,
  report `docs/results_zones.md`, map `reports/figures/functional_zones.png`.

**Why these units.** Pumping is mapped by commune: 1,890 declared groundwater points of the plain sit at only 829 places, mostly commune centres. Recharge is mapped on
1 km squares, because outcrops, crops and towns are known finely.

**What it shows**
- 12 of 71 communes pump more groundwater than the rain puts back on their own ground, 6 of them whatever the soil; 82 % of it is drinking water. 12 more pass with
  Météo-France's lower recharge.
- The recharge map is mostly a map of where the ground is not built over, then of crops.

**What to consider**
- Found on the way: the first map gave the coastal lagoons as priority recharge zones; they are now left out. Our soil lets through about twice what
  Météo-France's does, so only the order of the squares is used, and the list of communes is the safe one. Both changes came after the first run and are dated in the plan.
- The official protection zones hold 43 % of their Quaternary outcrop and 20 % of their Pliocene outcrop in our priority squares, against 33 % by construction. They were
  drawn for well fields and rivers: neither a validation nor a refutation.
- Agricultural drainage: no public map found in a short search, so the class stays empty with the answer "unknown".
- The groundwater plan gives official maximum volumes for the Pliocene (46.3 Mm³ a year) and estimates farm pumping in 2010 at 33.1 Mm³ (11.6 Pliocene, 21.5
  Quaternary). BNPE declares about 19 Mm³ of irrigation from groundwater. This gap gives step 8 its range.

**Left for step 7:** the zones as ontology classes with SHACL-AF rules, in one graph release with steps 8 and 11 (the current release is behind the frozen model: archive it first).

## Nitrates, a small description (step 10, 2026-12-27)

Brought forward while the last fits ran on Kaggle, at Assil's request. It uses water-quality data only and feeds no model, so it cannot
influence the frozen model or the test on unseen weeks. Phase 3 itself still starts after Gate 2.

**What was done**
- `src/ingest/hubeau_nitrates.py`: 7,326 analyses at 543 points of the département (Hub'Eau, ADES).
- `src/analysis/nitrates.py` → `docs/results_nitrates.md` and `reports/figures/nitrates_plain.png`. The rules were written and committed with their tests
  before any concentration was read (`e18badd`).
- The state of a point follows the French guide of September 2012 for the order of 17 December 2008 (§4.2, read at the source on 2026-12-27): *poor* if the
  mean of the annual means is above 50 mg/L, or if more than 20 % of at least five analyses are.

**What it shows** (229 points of the plain, 2020–2025)
- Nitrate is low at most points: median 6 mg/L in the recent alluvium, 12 in the ancient alluvium, 7 in the Pliocene, 3 in the karst. 210 of the
  229 points are under 25 mg/L.
- Five points are in poor state: two in the recent alluvium, one in the ancient, two in the Pliocene. Two of the five rest on one or two analyses.
- **The deep aquifer is not fully protected.** The borehole F4 at Pia (120 m, 86 analyses) has annual means between 38 and 66 mg/L since 1993, and above 50 every year since 2016. It is the borehole BRGM
  studied in 2003 (RP-52745-FR): the nitrate came mostly from domestic wastewater, through a connected shallower layer.
- At Thuir (AVAL, ancient alluvium) the annual means went from 20–45 mg/L in 2008–2019 to 56–125 in 2020–2024. The data do not say why.
- The level did not change at the same points between 2014–2019 and 2020–2025 (median change 0 in the Pliocene, −0.1 in the recent alluvium).
- **By crop, the data cannot answer.** Registered crops cover 13 % of the land within 1 km of the alluvium points; no crop shows a clear link. One link is
  clear in the alluvium: more grass and natural land goes with less nitrate (rank correlation −0.58, interval −0.76 to −0.25; −0.68 and −0.64 with circles of 0.5 and 3 km).

**What to consider**
- Check against the official sheet of the alluvium (FRDG351, 2006–2011): about 40 points and one in poor state there, 48 and one here.
- The points are mostly drinking-water wells, chosen for good water and closed when it turns bad: the picture is probably too good.
- A circle around a well is not the area that feeds it. Nothing here measures the effect of a crop.
- The list of the poor points and the share of registered crops were added after the first results; no rule changed.

**In plain words.** The water of the plain is mostly fine for nitrate, with a few bad spots, and one of them is deep. We can show where, and in which
aquifer. We cannot say which crop causes it: too few parcels are declared around the wells, and towns are part of the cause.
