# Agreement between two AI raters on the applicability judge's decisions

e1 = Claude (claude-sonnet-5-5), e2 = Gemini (gemini-3.5-flash); both are AI raters used instead of human raters with the teacher's approval. This is agreement between two AI raters, not human or inter-annotator agreement.

Questions: Q1 = does the requirement apply to the feature? Q2 = does the judge's quoted phrase support the requirement? Sample: fixed seed, see `sample_manifest.json`; raters worked alone with the same instructions and never saw each other's answers, the judge's answers or the gold lists. The judge is `gemini-3.5-flash-lite`; e2 is a different Gemini model.

| question | items | percent agreement e1-e2 | Cohen's kappa e1-e2 |
|---|---|---|---|
| Q1 applies? | 22 | 0.909 | 0.820 |
| Q2 quote supports? | 0 | n/a | n/a |

## Agreement of each rater with the judge itself (Q1 only)

The judge gives no answer to Q2: its quotes are only checked by code for being verbatim in the description.

| rater | items | percent agreement with the judge | Cohen's kappa with the judge |
|---|---|---|---|
| e1 | 22 | 0.955 | 0.909 |
| e2 | 22 | 0.955 | 0.909 |

Judge quotes rated in Q2: 0; of these the quote is verbatim in the description (deterministic check): 0.

## Q1 disagreements e1 vs e2

| item | description | requirement | e1 | e2 | judge |
|---|---|---|---|---|---|
| 14 | drv-46 | v5.0.0-7.2.3 | False | True | True |
| 22 | drv-10 | v5.0.0-10.5.2 | False | True | False |

## Q1 disagreements e1 vs the judge

| item | description | requirement | e1 | judge | e1's note |
|---|---|---|---|---|---|
| 14 | drv-46 | v5.0.0-7.2.3 | False | True | The description does not say reference tokens are used, and the requirement is conditional on that. | Part B: The phrase names refresh token |

## Q1 disagreements e2 vs the judge

| item | description | requirement | e2 | judge | e2's note |
|---|---|---|---|---|---|
| 22 | drv-10 | v5.0.0-10.5.2 | True | False | The endpoint identifies and returns the current user based on claims within a JWT, making unique user identification controls applicable. |

## Q2 disagreements e1 vs e2

None.

## Failed rating calls

e1 (Claude): 0 failed of 0. e2 (Gemini): 18 failed of 40.

## Status: PARTIAL (read this first)

- e2 answered **22 of 30** Part A items (8 unanswered: items 20, 21, 24, 25, 26, 27, 28, 29) and **none** of Part B. All numbers above use only the 22 items both raters answered; Q2 has no e2 answers, so there is no Q2 agreement.
- e2 calls: 30 in attempt 1 (10 failed), then one retry of those 10 (8 failed again) = **40 calls, 18 failed**, all `429 RESOURCE_EXHAUSTED`. The error text names the model `gemini-3.6-flash` (what `gemini-3.5-flash` resolves to), the quota `GenerateRequestsPerDayPerProjectPerModel-FreeTier`, **limit 20 requests per day**, retry in about 19h 20m. No further retry was made, and Part B was not started because it would fail on the same quota.
- With 22 items and a rare "applies" class, the kappa values have a very wide uncertainty. They show agreement between two AI raters (approved by the teacher as a substitute for human raters), not human or inter-annotator agreement.
