# The warning sheet

One A4 page per well, in French and in English: a real 12-week forecast, why the level is low, who pumps there, what the model answers to two measures, and how far to trust it.
**Research prototype, not an official warning.** Rule: `docs/analysis_plan_v3.md` §9 item 22, with its amendment.

| File | What it is |
|---|---|
| `2026-12-20_bompas_fr.html`, `_en.html` | Bompas F2N3: the model also finds this level low, so the sheet gives a cause |
| `2026-12-20_millas_fr.html`, `_en.html` | Millas C2-2, the well picked by the rule: the model misses this level, so the sheet gives no cause |
| `facts_….json` | every number of a sheet; the pages are rendered from it and nothing else |
| `forecast_2026-12-20.csv`, `bulletin_2026-12-20.csv` | the forecast for the 33 core wells, stored on 2026-12-29 (`4db3212`) and never written again |
| `benchmark_2026-12-20.csv` | the comparator of the spring check: the last anomaly carried forward |
| `fonts/` | Barlow, SIL Open Font License 1.1 |

Open a page in a browser and print it: it fits one A4 page and needs no network.

**What the forecast says.** 18 of the 31 wells with a recent measurement and a class are forecast low or very low in March 2027 (11 are low in December): all 5 of the Corbières karst, 8 of 20 in the Pliocene. S107 has
not been measured since June 2025 and is left out of every count (the message of commit `4db3212` counted it: 19 of 32).

**Two limits of the reliability figures** (79 % of the low months caught, 17 % of the warnings wrong). The past forecasts saw pumping volumes that were published only later; this one sees estimates for 2026, so it may do a
little worse. And the months from 2020 to April 2022 also served to choose the version of the forecasting model, so they are not a fully independent test; on the months from May 2022 only, the figures are 82 % and 15 %.

**The check, once, after 14 March 2027.** With a new pull whose levels reach that week: `python -m src.explain.warning_forecast check` (environment in its docstring). It gives the error against the benchmark, the share of
levels inside the bars, and the low months caught, missed and wrongly announced. It was written and tested on made-up levels before the outcome was known.
