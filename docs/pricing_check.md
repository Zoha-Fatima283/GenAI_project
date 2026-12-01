# Price check (task 9) — 2026-12-01

| Model (role) | Input / 1M tokens | Output / 1M (incl. thinking) | Cached input / 1M | Source |
|---|---|---|---|---|
| `gemini-3.1-flash-lite` (verifier) | $0.25 | $1.50 | $0.025 | Google's pricing page, https://ai.google.dev/gemini-api/docs/pricing (paid tier, standard) |
| `gemini-3.5-flash-lite` (agent) | $0.30 | $2.50 | about $0.03 (10%) | Input: Google DeepMind's Flash-Lite page. Output and cache: third-party price trackers (artificialanalysis.ai, llm-stats.com, developersdigest.tech). **I could not read this model's row on Google's own pricing page in my fetch**, so confirm it there before quoting it. |

Free tier: free of charge, but Google's page says free-tier prompts are **used to improve Google's products** (paid tier: not). The project's measured runs used the free tier, so the benchmark code was sent under those terms. A deployment that processes other people's code must use a billing-enabled key.

## What changed

- `securespec/verify/budget.py`, `securespec/service/settings.py`, `.env.example`: defaults 0.50 / 3.00 → **0.30 / 2.50** USD per million tokens. One pair prices agent and verifier calls together, so it uses the dearer model; estimates run a little high (cost-cap errs on the safe side).
- Cached input was billed at 25% of the input price; Google's rate is 10%. Now `cached_input_factor = 0.10`.
- Check: 100,000 input + 20,000 output tokens = $0.08 under the new defaults.

## What did not change

Cost figures already written in `docs/results_verification_test_*.md` (S run 1: "about 0.14 USD") were computed with the **old** prices, and 49 of 60 rows have no cost at all (recovered from a console log), so that number is understated twice over. It is left as measured. Do not quote it as the cost of a full run.
