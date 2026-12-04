# Answerable-only metrics (52 items): re-scored subset of existing runs, NOT new runs

No API call was made. Each row takes the saved confusion matrix of an existing 60-item run (`results_verification_test_<run>.json`) and removes the 8 rows whose true label is Insufficient Evidence (the incomplete items), then recomputes the metrics with the same function as the original run. The prediction for every remaining item is exactly the one the original run gave; nothing was re-run, re-judged or tuned. Single runs; test items and labels were drafted and labelled by an AI assistant and confirmed by exploit tests (no independent human labellers).

Method check: re-scoring B1's 60-item JSON gives the same numbers as B1's direct `--answerable-only` run: **yes** (all eight metrics in the table).

| run | items | accuracy | macro-F1 | violation precision | violation recall | false assurance | unsafe-Satisfied | abstention |
|---|---|---|---|---|---|---|---|---|
| B2: 60 items (original) | 60 | 0.883 | 0.793 | 0.893 | 0.962 | 0.038 | 0.138 | 0.050 |
| B2: 52 answerable (re-scored) | 52 | 0.962 | 0.962 | 0.962 | 0.962 | 0.038 | 0.038 | 0.000 |
| S run 2 (decision v1, catalog requirement text): 60 items (original) | 60 | 0.767 | 0.692 | 0.917 | 0.846 | 0.000 | 0.130 | 0.217 |
| S run 2 (decision v1, catalog requirement text): 52 answerable (re-scored) | 52 | 0.808 | 0.884 | 0.957 | 0.846 | 0.000 | 0.000 | 0.173 |
| S run 1 (decision v1, requirement text = bare ASVS id: harness defect): 60 items (original) | 60 | 0.700 | 0.637 | 0.840 | 0.808 | 0.038 | 0.190 | 0.233 |
| S run 1 (decision v1, requirement text = bare ASVS id: harness defect): 52 answerable (re-scored) | 52 | 0.731 | 0.806 | 0.875 | 0.808 | 0.038 | 0.056 | 0.192 |

False assurance = Violated items answered Satisfied (count in the original JSON: B2 1, S run 2 0, S run 1 1); it does not change when incomplete items are removed.
