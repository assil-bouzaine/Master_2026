# Gate R6 checklist (R6 → R7; written 2026-12-17, before any criterion is judged)

Gate R6 closes R6 (`docs/v5_plan.md`): R7's post-freeze check (plan v3 §9 item 13) is not pulled or scored before it
passes. Criteria from `gemini_neon_review.md` (Phase R6, "Gate R6"), with the tool that gives the evidence. R6 is judged
after Gate R5 (`docs/gate_r5_checklist.md`). Started 2026-12-17 (Claude).

| # | Criterion (review, Phase R6) | Evidence (tool) | Status |
|---|---|---|---|
| 1 | All four tabs run smoothly locally: map, explanation explorer, query console, what-if simulator; SPARQL under 1 s; live CQ16 scenario updates reproducible | `PYTHONIOENCODING=utf-8 PFE_DATASET=v5 .venv/bin/python -m tests.test_dashboard` (15 checks: the 40 active console queries timed twice, the second run under 1,000 ms each; CQ10 provenance under 1 s (T116: 61 ms); the what-if engine's channel sum and scenario determinism; the test-window switch both ways) | ✅ 2026-12-18 (after Gate R5): `tests.test_dashboard` passes, 15 checks in 293 s (the 40 active console queries under 1 s on the second run; CQ10 provenance bounded; what-if channel sums and stored scenarios exact; the test-window switch both ways) |
| 2 | The offline HTML backup opens cleanly with the network disabled | `PFE_DATASET=v5 .venv/bin/python -m src.dashboard.offline` → `reports/dashboard_offline/index.html` with the main model's explanations, the R5 case studies and the explanation benchmark (T132); `tests/test_dashboard_offline.py` (no network URL in any `src`, `href` or CSS `url(`; two builds byte-identical); then one manual opening with the network off | 🔄 2026-12-18: rebuilt after Gate R5 with the black-box rows (18,257,852 bytes; 65 wells, 377 outcrop polygons, 4 explanations, 42 case studies); `tests.test_dashboard_offline` passes (6 checks, 208 s: no network URL, two builds byte-identical, the benchmark's 4 tables with the black-box rows and its 2 figures); **the manual opening with the network off (Assil) ⬜** |

Also recorded at the gate (not pass/fail): the explainer's v4 → v5 story (R6.2; `docs/explainer/index.html`, updated
2026-12-17 with R5's reading); the Manouba site on the map (review R6.1, tab 1) is **blocked** until the aquifer's outline
exists (Ferchichi et al. 2017 and Saidi et al. 2017, expected from the professor; `SESSION_HANDOFF.md`, "Waiting for
Assil"); without it the map shows the Roussillon only and the thesis gives the transfer recipe instead of the demo
(CLAUDE.md §2: the Manouba demo only if its data arrive by the end of February).
