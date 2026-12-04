| Metric | Value | Target |
|---|---|---|
| Recall@10 (all gold requirements) | 0.330 | >= 0.90 |
| Recall@20 (all gold requirements) | 0.454 |  |
| Mandatory precision (micro) | 0.703 |  |
| Mandatory recall (micro) | 0.487 |  |
| Mandatory F1 (micro) | 0.576 | >= 0.80 |
| Mandatory F1 (mean per description) | 0.544 |  |
| Mandatory vs Recommended accuracy | 0.960 |  |
| Valid-ID rate | 1.000 | 100% |
| Citation correctness | 0.996 | >= 0.90 |

50 descriptions, rerank=False, top-20. Model for capabilities and judge: gemini-3.5-flash-lite. Gold lists were written by an AI assistant (no human labellers).

**Failed judge calls: 2** (drv-07: judge batch 2 failed: LLMError; drv-44: judge batch 1 failed: LLMError); requirements left unjudged by them: 16 (the classifier treats these as Recommended, so they can only lower Mandatory recall).

## Which parts of these numbers depend on an LLM

The **applicability judge is an LLM** (it is not a matcher against the gold list). For each of the top-20 candidate requirements it answers `applies` yes/no, gives a reason and quotes a trigger phrase from the description. Deterministic code then drops unknown or duplicate IDs and checks that the quoted phrase appears verbatim in the description; the classifier (no LLM) assigns Mandatory/Recommended/Not applicable from level, verifiability, capability overlap and a cap of 12 Mandatory. The comparison with the gold list is plain set arithmetic.

| Metric | Depends on |
|---|---|
| Recall@10, Recall@20 | capability extraction (LLM, sets the tag filter) and the retriever (deterministic); **not** the judge |
| Mandatory precision, recall, F1 (micro and per description) | the judge's `applies` and quoted phrase (LLM) plus the deterministic classifier |
| Mandatory vs Recommended accuracy | the same as above |
| Valid-ID rate | the judge's output, checked by code: measures whether the LLM invents IDs |
| Citation correctness | the judge's quoted phrase, checked by code: it only shows that the quote exists in the description, **not** that it justifies the requirement |

Not done: no sample of judge decisions has been rated by a human. The gold lists are AI-written, so these numbers compare one AI output with another; only a human rating of a sample of `applies` decisions and trigger phrases would be independent.

---

## Attempt 2 (2026-12-04, one retry of the 2 failed judge batches; attempt 1 above is unchanged)

Command: `python -m scripts.eval_derivation --pause 15 --retry-failed-judge --write docs/results_derivation_attempt2.md`. Only the batches that failed in attempt 1 (drv-07 batch 2, drv-44 batch 1) were sent again, with the same prompt, same candidates and same model; everything else comes from the cache of attempt 1 (kept as `benchmark/derivation/cache_attempt1.json`).

**Both retried batches were answered** (failed judge calls now 0; requirements left unjudged 0, was 16). The 16 newly judged requirements include 3 with `applies = true` (drv-07: `v5.0.0-8.1.1`; drv-44: `v5.0.0-13.1.3`, `v5.0.0-4.2.5`), all with a valid quote. **All nine metrics are identical to attempt 1 to three decimals** (Recall@10 0.330, Recall@20 0.454, Mandatory precision 0.703, recall 0.487, F1 0.576, per-description F1 0.544, class accuracy 0.960, valid-ID 1.000, citation 0.996), so the two failed batches did not change the result as printed. Result file: `docs/results_derivation_attempt2.md`.
The rating sample (`docs/human_rating/`, seed 4009) was drawn from the attempt-1 cache and does not contain any of the 16 newly judged requirements.

---

## Rating of 30 judge decisions by two AI raters

AI raters used instead of human raters with teacher's approval; agreement between AIs only (not human or inter-annotator agreement). e1 = Claude (claude-sonnet-5-5), e2 = Gemini (gemini-3.1-flash-lite); judge = gemini-3.5-flash-lite. Details, counts per class, disagreements and failed calls: `docs/human_rating/results_rating.md`.

| | percent agreement | Cohen's kappa |
|---|---|---|
| e1 vs e2, "applies?" (30 items) | 0.767 | 0.557 |
| e1 vs judge | 0.833 | 0.667 |
| e2 vs judge | 0.867 | 0.733 |
| e1 vs e2, "quote supports?" (15 items) | 0.733 | 0.189 |

Failed rating calls: e1 0 (no API calls), e2 0 of 45 (an earlier partial attempt with another Gemini model failed 18 of 40 calls on a daily quota and is kept separately).
