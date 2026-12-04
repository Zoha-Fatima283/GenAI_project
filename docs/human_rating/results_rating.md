# Agreement between two AI raters on the applicability judge's decisions

e1 = Claude (claude-sonnet-5-5), e2 = Gemini (gemini-3.1-flash-lite); both are AI raters used instead of human raters with the teacher's approval. This is agreement between two AI raters, not human or inter-annotator agreement. AI raters used instead of human raters with teacher's approval; agreement between AIs only.

Questions: Q1 = does the requirement apply to the feature? Q2 = does the judge's quoted phrase support the requirement? Sample: fixed seed, see `sample_manifest.json`; raters worked alone with the same instructions and never saw each other's answers, the judge's answers or the gold lists. The judge is `gemini-3.5-flash-lite`; e2 is a different Gemini model.

| question | items | percent agreement e1-e2 | Cohen's kappa e1-e2 |
|---|---|---|---|
| Q1 applies? | 30 | 0.767 | 0.557 |
| Q2 quote supports? | 15 | 0.733 | 0.189 |

## Agreement of each rater with the judge itself (Q1 only)

The judge gives no answer to Q2: its quotes are only checked by code for being verbatim in the description.

| rater | items | percent agreement with the judge | Cohen's kappa with the judge |
|---|---|---|---|
| e1 | 30 | 0.833 | 0.667 |
| e2 | 30 | 0.867 | 0.733 |

## Counts per class

| | Q1 applies? (30 items) | Q2 supports? (15 items) |
|---|---|---|
| e1 (Claude) | 12 true / 18 false | 11 true / 4 false |
| e2 (Gemini) | 19 true / 11 false | 13 true / 2 false |
| judge | 15 true / 15 false | (no answer) |

2x2 tables for Q1 (rows = first rater, columns = second rater):

| pair | both true | first true, second false | first false, second true | both false |
|---|---|---|---|---|
| e1 vs e2 | 12 | 0 | 7 | 11 |
| e1 vs judge | 11 | 1 | 4 | 14 |
| e2 vs judge | 15 | 4 | 0 | 11 |

Q2 2x2 (e1 vs e2): both true 10, e1 true / e2 false 1, e1 false / e2 true 3, both false 1.


Judge quotes rated in Q2: 15; of these the quote is verbatim in the description (deterministic check): 15.

## Q1 disagreements e1 vs e2

| item | description | requirement | e1 | e2 | judge |
|---|---|---|---|---|---|
| 2 | drv-29 | v5.0.0-6.3.3 | False | True | False |
| 14 | drv-46 | v5.0.0-7.2.3 | False | True | True |
| 18 | drv-09 | v5.0.0-10.5.4 | False | True | False |
| 22 | drv-10 | v5.0.0-10.5.2 | False | True | False |
| 25 | drv-16 | v5.0.0-16.3.3 | False | True | True |
| 26 | drv-01 | v5.0.0-10.3.3 | False | True | True |
| 29 | drv-03 | v5.0.0-10.3.2 | False | True | True |

## Q1 disagreements e1 vs the judge

| item | description | requirement | e1 | judge | e1's note |
|---|---|---|---|---|---|
| 14 | drv-46 | v5.0.0-7.2.3 | False | True | The description does not say reference tokens are used, and the requirement is conditional on that. | Part B: The phrase names refresh token |
| 25 | drv-16 | v5.0.0-16.3.3 | False | True | No security-event logging need follows from the description. | Part B: The phrase describes expression evaluation, only loosely connected to |
| 26 | drv-01 | v5.0.0-10.3.3 | False | True | No access token or claims are mentioned. | Part B: The phrase says the customer is logged in but mentions no access token or claims. |
| 27 | drv-10 | v5.0.0-10.3.1 | True | False | A resource server accepts a JWT, so the audience must be checked. |
| 29 | drv-03 | v5.0.0-10.3.2 | False | True | No access token claims or delegated authorization are mentioned. | Part B: The phrase does not mention token claims or delegated authorizati |

## Q1 disagreements e2 vs the judge

| item | description | requirement | e2 | judge | e2's note |
|---|---|---|---|---|---|
| 2 | drv-29 | v5.0.0-6.3.3 | True | False | The feature involves administrative access to user accounts, which requires strong authentication controls to prevent unauthorized impersona |
| 18 | drv-09 | v5.0.0-10.5.4 | True | False | The endpoint processes a JWT bearer token, which requires audience validation to ensure the token was intended for the specific client. |
| 22 | drv-10 | v5.0.0-10.5.2 | True | False | The endpoint processes a JWT to identify the current user, which requires verifying the unique identifier claim to ensure correct user assoc |
| 27 | drv-10 | v5.0.0-10.3.1 | True | False | The endpoint processes a JWT, which should be validated for the correct audience to ensure the token is intended for this specific service. |

## Q2 disagreements e1 vs e2

| item | description | requirement | e1 | e2 |
|---|---|---|---|---|
| 9 | drv-49 | v5.0.0-15.3.2 | True | False |
| 14 | drv-46 | v5.0.0-7.2.3 | False | True |
| 26 | drv-01 | v5.0.0-10.3.3 | False | True |
| 29 | drv-03 | v5.0.0-10.3.2 | False | True |

## Failed rating calls

e1 (Claude): 0 failed of 0. e2 (Gemini): 0 failed of 45.

## Reading these numbers (what they do and do not show)

- **Only AIs rated.** AI raters used instead of human raters with teacher's approval; agreement between AIs only. It is not human validation of the judge, and not inter-annotator agreement.
- **Different strictness.** e1 (Claude) said "applies" for 12 of 30, e2 (Gemini `gemini-3.1-flash-lite`) for 19, the judge for 15 (the sample was drawn 15/15 by the judge's own answer). In the e1 vs e2 table e1 never says "applies" where e2 says "not": the 7 disagreements all go one way, so most of the disagreement is a difference in threshold, not random noise.
- **Judge vs raters.** The judge agrees with e1 on 25 of 30 and with e2 on 26 of 30. Where e1 says "not" and the judge says "applies" (items 14, 25, 26, 29) e1's reasons are that the description does not mention reference tokens, logging, or token claims; e2 agrees with the judge on all four. Where e2 says "applies" and the judge says "not" (items 2, 18, 22, 27) the cases are the broader JWT and impersonation requirements; e1 agrees with the judge on 3 of those 4 (not on item 27).
- **Q2 is weak.** Kappa 0.189 on 15 items with 11 and 13 "supports" answers: with so few "false" answers, kappa is unstable; percent agreement is 0.733 (11 of 15). All 15 quotes are verbatim in the description (code check), which says nothing about whether they justify the requirement.
- **Limits.** 30 items (15 quotes) is small; both raters are LLMs from the same family of instructions as the judge; the sample is stratified by the judge's answer, so rates in it are not the judge's overall rate; the raters' choice of e2 model was made for quota reasons before any agreement with it was seen (an earlier partial attempt with `gemini-3.6-flash`, 22 of 30 items, is kept in `attempt1_gemini-3.5-flash/`, 18 of 40 calls failed).
- **Failed calls:** e1 0 of 0 (no API calls); e2 attempt 2 (`gemini-3.1-flash-lite`) 0 of 45; e2 attempt 1 18 of 40 (429, daily quota).
