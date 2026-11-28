# RPG → AGROVOC matchers, run blind (R2.3, SO1)

Record written 2026-11-28 by Claude, **before any gold label exists**, so that the matchers' answers can be shown
to come before Assil's answer key (`configs/lu_agrovoc_gold.csv`). Scoring waits for the labels; the matchers are
never re-run or tuned after the labels are seen (protocol: `src/kg/agrovoc_gold.py` docstring; dev codes only for
any choice).

**State of the gold set at the time of the runs:** `configs/lu_agrovoc_gold.csv` 198 rows, 0 with a relation or a
concept (last commit `ac5b531`, 2026-10-27); Assil's worksheet `data/interim/agrovoc_gold_worksheet.xlsx` 0 of 198
rows labelled (unchanged since its creation, 2026-11-26 18:53). Assil was told the same day not to open
`results/v5/alignment/agrovoc_*` before his labels are finished.

**Run:** Colab L4 (12 vCPU, NVIDIA L4), session `agv`, 2026-11-28 12:46–13:03 UTC, one GPU job
`align:fuzzy align:retrieval align:llm` with `ALIGN_TARGET=agrovoc` (`scripts/run_gpu.sh`), bundle MD5
`b546d15853ab23ce8f3449598f4270cf`, code at commit `3692ccb` plus a worker's uncommitted ontology edits (T91), none
of them read by `src/kg/align_match.py` (it imports `src.config`, `src.kg.align_eval`, `src.kg.extract_llm` only).
Cost ≈ 0.7 compute units. Pulled to `results/v5/alignment/` and the session stopped.

**Frozen inputs** (T97): `data/interim/align_inputs_agrovoc.json` SHA-256 `29c7e2ffc9fb74ec8a152de7d4b3f338ed87d759056e2dc32e2b858e3cb761ed`
(198 RPG codes, 42,081 non-deprecated concepts of the AGROVOC snapshot of 2026-10-26); prompt
`configs/align_prompt_agrovoc.md` SHA-256 `ca38b290f6cad409b211c57bd56adadb1b4da8af8bd2721cec786483d8966869`.

| Run | Predictions | Models (pinned commit) | Parse failures | `predictions.csv` SHA-256 |
|---|---:|---|---:|---|
| `agrovoc_fuzzy` | 198 | none | 0 | `4ed98104f4d13e2c8d58451e5daf1b87cd8c3fc01a7a7852412c536fa532a20c` |
| `agrovoc_retrieval` | 1,980 (top 10 per code) | BAAI/bge-m3 `5617a9f61b028005a4858fdac845db406aefb181` | 0 | `d9d6f672b96823d4d8c470dbabdbc993f9f2fa64ac3ed5701b68a1e2b173f5a2` |
| `agrovoc_llm` | 198 | BAAI/bge-m3 (candidates) + Qwen/Qwen3-8B `b968826d9c46dd6066d109eabc6255188de91218` | 1 | `6af6c4a24eab9db17e675e83b795f441c1f25e11ab63b004aba17e492214659a` |

Other files of each run (SHA-256): fuzzy `config.json` `3274cab7266c4e20b11029e95a94057285395406bccbb34f50ea1125c48b6576`,
`run.json` `2770960983924152b90475262b13c5437a62e38e3423c6a1a6a096928ff4d35d`; retrieval `config.json`
`bb2dcb3f9719d0db02b1ac202bdb5630b35156120acc94f447f46c3207d9b442`, `run.json`
`d1632a705c9eb22165c22dc9d6d9a77c37b24cd0435e480256750fd533109d4c`; LLM `config.json`
`78218d59562f8e52e447c584d6d0d2cc910cc613a11c52f62800607e4ebb23c5`, `run.json`
`861ea061cc7229b615ce0b612d70f905a18929beb577ee701993073d143f84ab`.

Nobody has read the predictions yet (Claude checked only the counts and hashes above). Before scoring, the scorer
must find these exact hashes; a run whose hashes differ is not this blind run.
