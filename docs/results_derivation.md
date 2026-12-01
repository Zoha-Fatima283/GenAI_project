# Derivation evaluation (50 descriptions)

**NOT RUN.** The gold lists were written on 2026-12-01 (`benchmark/derivation/descriptions.json`, AI-labelled, see `benchmark/derivation/README.md`). `scripts/eval_derivation.py` needs a Gemini key (capability extraction and the applicability judge) and the embedding model, neither of which was available when the lists were written. No Recall@10, F1 or class accuracy exists yet; none is quoted anywhere.

```powershell
python -m scripts.eval_derivation --errors --write docs/results_derivation.md        # first run, writes the cache
python -m scripts.eval_derivation --rerank --errors --write docs/results_derivation_rerank.md
```

Targets from the proposal: Recall@10 ≥ 0.90, Mandatory F1 ≥ 0.80, valid-ID rate 100 %, citation correctness ≥ 0.90. Report whatever is measured; do not edit the gold lists after seeing the output (if one is wrong, change it in a separate, labelled commit and report both runs).
Note: 17 earlier dev descriptions were used to build the pipeline (README, retrieval doc); if any of the 26 task-derived inputs overlap them, say so in the report.
