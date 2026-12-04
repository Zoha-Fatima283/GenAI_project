# Requirement derivation gold set (50 descriptions)

Used to evaluate F3 (Table 13 of the proposal). The 26 benchmark tasks plus 24 more descriptions.

## File format

`descriptions.json` is a list of items:

```json
[
  {
    "id": "drv-01",
    "description": "Feature text exactly as a developer would write it.",
    "target_level": 1,
    "gold_mandatory": ["v5.0.0-8.2.2", "v5.0.0-8.3.1"],
    "gold_recommended": ["v5.0.0-8.3.3"]
  }
]
```

- IDs use the versioned form in `data/asvs_v5.jsonl` (check with `python -m scripts.show_asvs <id>`).
- `target_level` is optional (default 1).
- A requirement is in at most one of the two lists. Requirements that do not apply are simply left out.

## Labelling rules

1. **Mandatory**: applies to this feature, can be checked by reading the code (not process or
   infrastructure only), and is at or below the target level.
2. **Recommended**: applies but is above the target level, or can only be checked from
   configuration, or applies only weakly.
3. Do not choose a requirement just because it sounds security-relevant. Ask whether this feature
   would be wrong or unsafe without it.
4. Find candidates with `python -m scripts.search_asvs <keyword>`. Do not look at the system's output
   while labelling.

## Procedure (proposal, Section 7)

1. Two members label all 50 items independently: `labels_a.json`, `labels_b.json`.
2. `python -m scripts.label_agreement benchmark/derivation/labels_a.json benchmark/derivation/labels_b.json`
   prints Cohen's kappa and every disagreement.
3. The third member resolves each disagreement and writes `descriptions.json`.
4. Report the kappa in the results.

## Rules for using it

- Do not tune prompts on these items after seeing their results. Tune on `benchmark/dev/` only,
  or split off a small tuning part of this file and say so in the report.
- The 17 dev descriptions were used to build the pipeline. If any are reused here, say so.
## Status of the gold lists (2026-12-01): AI-labelled, not human-labelled

`descriptions.json` was filled in by an **AI assistant (Claude)** following the rules above, **before any system output was seen**. No human labelled these 50 items, so **there is no inter-annotator agreement and no kappa**; do not report one. Each item carries a `labelled_by` field saying so. Consequences to state wherever the numbers are used:

- Mandatory is nearly determined by the ASVS data (`level`, `verifiability == "code"`) plus the assistant's judgement of "applies". The system's classifier uses the same two fields, so Mandatory agreement partly measures that both follow the same rule, not independent human judgement.
- 160 Mandatory and 131 Recommended requirements in total. Level-2 targets (drv-17, 18, 19, 26, 29, 35, 38, 42, 46) allow Level 2 code-verifiable requirements as Mandatory.
- A human reviewer should at least read the Recommended lists and the borderline Mandatory ones (for example drv-27, 33, 34, 38, 46) before the numbers go into a final report.

`python -m scripts.eval_derivation` has **not been run** on this file (it needs a Gemini key). See `docs/results_derivation.md`.
