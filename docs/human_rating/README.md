# Rating of the applicability judge's decisions by two AI raters

**e1 = Claude (model name recorded in `rater_e1.json`), e2 = Gemini (model name recorded in `rater_e2.json`); both are AI raters used instead of human raters with the teacher's approval.** The folder is called `human_rating` because that is the planned step it replaces. Nothing here was rated by a person, and the agreement reported here is **agreement between two AI raters, not human or inter-annotator agreement**.

What is rated: 30 decisions of the applicability judge (an LLM, `gemini-3.5-flash-lite`; see `docs/results_derivation.md`), drawn with a fixed seed (`sample_manifest.json`, `scripts/rating_sample.py`).
- Q1: does the requirement apply to the feature described? (all 30)
- Q2: does the judge's quoted phrase support the requirement? (only the items where the judge gave a quote)

Rules both raters followed: same instructions (`instructions_part_a.md`, `instructions_part_b.md`); each works alone and never sees the other's answers; neither sees the judge's answer or the AI-written gold lists; Part B (which contains the judge's quotes, and so reveals that the judge said "applies") is shown only after the rater's Part A answers are saved.

Files (e2 attempt 1, partial, another Gemini model, is in `attempt1_gemini-3.5-flash/`): `ratings_e1.csv`, `ratings_e2.csv` (columns `sample_no, applies, quote_supports, note`); `raw_e2/` (exact prompt and raw model text of every e2 call, error files for failed calls); `rater_e1.json`, `rater_e2.json` (model, date, number of calls and failed calls); `judge_key.csv` (the judge's own decisions; kept local and gitignored, not pushed); `results_rating.md` (output of `python -m scripts.compute_kappa`).

Limits: the same instructions mirror the judge's own criterion; both raters are LLMs and may share blind spots; 30 items is small, so kappa has a wide uncertainty; e1 had read the project's code and documents before rating (it did not see the judge's answers or the gold lists for the sample).
