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

**Failed judge calls: 0** (none); requirements left unjudged by them: 0 (the classifier treats these as Recommended, so they can only lower Mandatory recall). Batches that failed in attempt 1 and were answered in attempt 2: 2 (drv-07: judge batch 2: attempt 1 failed, attempt 2 answered; drv-44: judge batch 1: attempt 1 failed, attempt 2 answered).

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
