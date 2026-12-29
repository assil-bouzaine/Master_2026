# Step 17 — the subject's missing outputs (Phase 3 of `docs/final_plan.md`)

## The olive grove that becomes a greenhouse, irrigation methods, artificial recharge (Gate 3, 2026-12-29)

**What was done.** Assil decided at Gate 3 to treat the subject's own example in a small version. Rule first (`e087702`, plan v3 §9 item 23), then the computation (`9812c1e`). `src/ingest/greenhouses.py` (IGN map), `src/dataset/greenhouse.py` (balance of one
hectare, nitrogen, greenhouses by commune), `src/analysis/greenhouse_report.py` → `docs/results_greenhouse.md` and `reports/figures/greenhouse.png`. Ontology 0.16.0: 70 new terms, the rule of order 84, ten shapes, seven queries (CQ19 to CQ21) and an
AGROVOC alignment written by hand (13 rows). Tests: `tests/test_greenhouse.py`, `tests/test_greenhouse_kg.py`.

**What it shows**
- **Recharge depends on the water source and on the roof.** With a well and the roof water led away, one hectare costs groundwater 4,300 to 11,600 m³ a year. With a canal and the roof water let into the ground, it gives 4,000 to 7,500 m³ more than the grove.
- **Nitrate is the worst effect.** 172 to 614 kg of nitrogen a year go down under a greenhouse, 47 at most under a grove. Diluting that takes the recharge of 12 to 43 hectares of olives, or 21 to 75 with Météo-France's lower recharge. Reusing the drainage cuts it by 85 %.
- **It has happened here:** at Pia, BRGM found 1,955 mg/L of nitrate in the water leaving a soilless greenhouse, and the same nitrate in the shallow aquifer beside it.
- **For a small farmer** one hectare of greenhouse weighs as much as 14 hectares of olives in the region's rule, and its bare structure costs 2.5 to 6 years of a small farm's whole output.
- **The change itself is not seen in the plain.** Olive land grows (407 to 562 ha since 2015). At most two olive parcels have held a greenhouse, none since 2020.
- The subject calls the water use "TrèsElevée". By our rule this is true of a soilless greenhouse only. A greenhouse with crops in the soil takes about as much water as an orchard or a field of vegetables.

**What to consider**
- Water and nitrogen of the greenhouses come from Almería and from trade figures. Nobody measured a farm of the Roussillon.
- Nitrate does not follow the greenhouses within 1 km of the measured points (the radius chosen beforehand). At 3 km it does, but such a circle holds a whole market-gardening district. We report both and claim nothing.
- Our soil lets through 126 mm a year under olives, Météo-France's 73. We knew this bias from the zone maps, so the report gives both figures. No verdict changes.
- The first version of one sentence said that the water reaching the shallow aquifer "changes little". The mean does, the range does not (from nothing at all to more than double), so the sentence was changed.
- The checklist had said that no source existed on artificial recharge. The water plan, already on our disk, describes two tests. Searching our own documents first would have found it.

**In plain words.** A greenhouse on an olive grove is not bad for the aquifer because it is a roof. It is bad if it drinks from a well, and above all because of the fertiliser that leaks from it. Both can be reduced: use canal water, let the roof water
into the ground, and reuse the drainage.

## The zones, the farms and the crop results in the graph (steps 7, 8 and 11, 2026-12-29)

**What was done.** Ontology 0.15.0: 56 new terms. The four zones are **defined** classes: "intensive abstraction zone" means "a place whose assessment has the role intensive abstraction". Facts: `src/kg/zones.py` (984 squares, 83 communes,
their balances, declared volumes and census records, 156 crop results). Rules of orders 80 to 83 write the assessments; fifteen new shapes check them. Five queries: `cq16_where` (the subject's own dashboard question), `cq17_zones`, `cq17_status`,
`cq18_farms`, `cq18_status`. Tests: `tests/test_zones_kg.py`.

**Why OWL and rules together.** OWL can say what a zone *is*, but it cannot add volumes or compare them with a recharge. So the rules do the sums and write an assessment with its confidence and its evidence, and OWL concludes from the assessment that
the place belongs to the class. We checked that a reasoner (HermiT) reaches the same members from the assessments alone.

**What to consider**
- The drainage class exists and is empty. The concept carries the reason, and a shape refuses any member that has no map as its source: nobody can fill it by guessing.
- A missing census figure means "unknown". The rule leaves the answer out instead of writing "no".
- These facts are for reading. The model does not see them, and its links did not move (compared with the archived release).
- The crop results come from a water balance, not from the groundwater model. They have their own classes, so that nobody mixes them with a simulated level.

**In plain words.** The map of step 7 was a picture. Now the computer can answer "why is Bompas a zone of intensive pumping?" with the numbers, the rule and the confidence behind it.

## The warning sheet (step 9, 2026-12-29)

**What was done.** Rule first (`ce5e840`, plan v3 §9 item 22), then the forecast alone (`4db3212`), then the sheets. `src/explain/warning_forecast.py` runs the frozen Chronos-2 from the week of 2026-12-20 to 2027-03-14 for 33 wells;
`src/explain/warning_sheet.py` replays the frozen model on the newest weeks (largest difference with the stored run: 0.03 mm), asks it why and what if, and collects the facts; `src/explain/warning_page.py` turns the facts into a page. Tests:
`tests/test_warning_sheet.py` (8).

**What it shows**
- 18 of 31 wells are forecast low or very low in March 2027, against 11 in December.
- **Bompas:** the level is 26 cm under the usual one. Nearly half is old: against the years 2005 to 2019 it is 14 cm low (the usual December level fell by 30 cm, then by 32 cm). The model puts 6 cm down to the dry autumn. No measure we can test closes the gap: +3 cm for 15 % less drinking water.
- **Millas:** the rule picked a well where the model is wrong by 70 cm today. The sheet says so and gives no cause.

**What to consider**
- Our test of "the model explains this well" (validation NSE at least 0) was too weak. The second test (does it also find today's level low?) was added after the first explanation was seen, and is labelled so.
- The stored restriction history said "none" for Bompas. The official state of the day said vigilance. Anything "in force" must be read on the day.
- S107 has had no measurement for 80 weeks; the forecast still gave it a number. The 26-week rule of the benchmark now removes such wells.
- 11 core wells are low in December and the model also finds 4 of them low. At the other 7, a sheet could not give a cause.

**In plain words.** We made a real prediction about the future, locked it, and wrote on the page when to trust it and when not to. In March we will see if it was right.

## Restrictions, farms and competing uses (step 11, 2026-12-29)

**What was done.** Rule committed first (`5e8a712`, plan v3 §9 item 21). `src/analysis/farms_and_uses.py` → `docs/results_farms_and_uses.md`, `reports/figures/farms_and_uses.png`; tests
`tests/test_farms_and_uses.py`. Data: VigiEau's daily history by commune, the farm census of 2020 by commune, the volumes of step 7.

**What it shows**
- Groundwater has been under restriction every year since 2016 at the median commune, and at crisis level for the whole of 2024. The communes share the same groundwater restrictions, so a map of restriction days would say nothing.
- In 8 communes drinking water and farming each take at least a fifth of a groundwater that is pumped faster than rain refills it; Bompas is the clearest.
- **Small farms and irrigated land are not in the same communes.** The communes where step 8 would save most water have large fruit and vegetable farms (111,000 to 376,000 € of output per farm).
- Vines instead of fruit trees cost about 8,700 € of output per hectare a year and 14 jobs per 100 ha. If the trees were watered from a well, that is 1.5 € per m³ left in the aquifer. If the change is made everywhere without looking at the
  water source, 3 to 9 €.

**What to consider**
- "Fragile" is three public signs, shown one by one. The first map counted them, which the rule forbids; it was redrawn.
- Standard output is a potential at average prices, not an income. No figure on incomes exists by commune.

**In plain words.** The drought rules hit everybody. The farms that use the most water are not the small ones. Saving water by changing crops costs farmers real money, so it should be done where the water comes from the aquifer.

## Where would less thirsty crops help most? (step 8, 2026-12-29)

**What was done**
- Official evidence first: the groundwater plan (farm pumping per management unit and aquifer in 2010), its management plan of 2019 (wells registered in 2018), the irrigation profile and the irrigated
  hectares of the 2020 census. All stored with checksums (`src/ingest/documents.py`, `ra2020_irrigation.py`). The borders of the six units exist only as a drawing, so they were read from the map
  (`src/ingest/management_units.py`): the areas come out within 7 % of the published ones.
- The rule was committed before any effect was computed (`e435247`, plan v3 §9 item 20). Code `src/dataset/crop_change.py` (a water balance, nothing fitted) and
  `src/explain/crop_change_heads.py` (the frozen model run forward), tests `tests/test_crop_change.py`, report `docs/results_crop_change.md`, figure `reports/figures/crop_change.png`.

**What it shows**
- **The water source decides, not the crop alone.** Turning a well-watered orchard into vines leaves about 5,600 m³ per hectare a year in the pumped aquifer. The same orchard watered by a canal gives the aquifer below little or
  nothing, and may cost it a little, because part of the canal water leaked down.
- The range is wide because pumping is badly known: farms declare 18 Mm³ a year, the official study estimates 33. Against the need of the crops that is 30 % and 54 % of the irrigation water; the census, which
  counts hectares, says 31 % to 58 %.
- The largest gains for the Pliocene are in the Têt valley, but the two units above their official farm share are Agly-Salanque and Aspres-Réart. "Where the most water is" and "where it is most
  needed" are two different answers, and the report gives both.
- The frozen model: +0.4 cm at the median well, more than 5 cm at 5 of 33, almost all from pumping less.

**What to consider**
- **Our graph must not be used to place farm wells.** It gives the Pliocene 3.8 Mm³ of farm pumping in 2018, the registration of that year 9.6. The rule behind it was measured on recorded boreholes, few of them farm
  wells. The links were "possible" only, outside the main model, so no result changes. This is the first outside test of that part of the graph.
- A first version said that a canal-watered field "changes almost nothing". It rested on vines evaporating very little in winter, a value FAO itself calls too low for soils often wetted by rain. A second calculation was added
  and the sentence changed. The same low values are in the land cover of the frozen model: recharge under crops is probably too high there.
- An official file (the DRAAF profile) gives twice the irrigated hectares of the census. Only its percentages are used.

**In plain words.** Planting vines instead of fruit trees helps an aquifer only if the trees were drinking from it. In the Têt valley many do, so that is where the most water would be saved. We give a range, not one number, because
about half of the estimated farm pumping is not declared.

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
