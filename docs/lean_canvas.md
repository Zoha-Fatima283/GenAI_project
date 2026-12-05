# Lean Canvas: Ship It?

Updated 2026-12-05 to match slide 10 of the investor pitch deck (Ship_It_Investor_Pitch.pptx), after the evaluation. A Lean Canvas is a set of hypotheses. Nothing in the customer, channel and revenue boxes has been tested: **no customer interview, pilot or paid use has taken place**, and the usability study was not run. Numbers marked with a file name are measured in this repository; numbers marked with a link come from the cited outside source.

| Box | Content |
|---|---|
| **1. Problem** | Changes are merged without checking a written security standard. (1) OWASP ASVS 5.0.0 is long (345 requirements in our catalogue), and picking the ones that apply to a feature takes expertise and time. (2) Pattern tools miss meaning: Semgrep alone gave no verdict on 70% of the 60 test items (B1 abstention 0.700, macro-F1 0.354; `docs/results_comparison_test.md`). (3) Chat models sound sure: a plain prompt (B2) answered Satisfied for 1 of 26 truly vulnerable items and for 3 of the 8 items whose decisive code was not supplied. **Existing alternatives:** manual ASVS checklist; Semgrep rules; AI code-review assistants; one LLM prompt (B2: accuracy 0.883, macro-F1 0.793). |
| **2. Customer segments** | Three hypotheses, none validated with interviews: (a) small teams on Python/FastAPI who review for logic, not for a standard; (b) student and startup teams with no dedicated security engineer; (c) teams that must show ASVS evidence to a customer or a course. |
| **3. Unique value proposition** | Evidence-backed verdicts and an honest "Insufficient Evidence" answer: the tool says which requirements your feature needs, checks the code against them, and does not guess. Every Satisfied or Violated verdict carries file, lines and quoted code that deterministic code has checked. |
| **4. Solution** | ASVS requirements derived from a feature description, confirmed by the developer, then verified one by one with validated evidence. An agent with read-only tools checks the code; an independent verifier and a rule-based decision layer accept or downgrade the claim; a GitHub App posts one comment-only review. The tool never changes code. |
| **5. Channels** | Hypothesis: the GitHub App on pull requests (tested once on a synthetic repository, `docs/github_app_review.md`) and the open-source repository. No channel has been tested for reach. |
| **6. Revenue streams** | **Not decided; nothing has been sold; no prices exist.** Proposed models to test: free for open projects, a per-repository team plan for private repositories, and a self-hosted licence where customers use their own model keys. A billing-enabled model key is required for anyone else's private code, because Google's free-tier terms allow free-tier prompts to be used to improve its products (`docs/pricing_check.md`). |
| **7. Cost structure** | Model calls: about USD 0.0049 per verified requirement at list prices (S run 2, 60 requirements, USD 0.2925 in total; estimated from token counts, the key was on the free tier so nothing was billed; `docs/results_product_eval.md`). Not measured: derivation cost, cost per real pull request, hosting. Other costs: hosting and a domain if public, developer time, and human labelling of the benchmark. These are not priced here. |
| **8. Key metrics** | Macro-F1 (target 0.80, **not met**: S run 2 0.692, B2 0.793). False-assurance rate (S run 2: 0 of 26, one run). Abstention rate (S run 2: 0.217 overall, 9 of 52 answerable items). Cost per verified requirement. Time per requirement (median 15.3 s, p95 42.3 s). Usability (SUS): **not measured**. |
| **9. Unfair advantage** | A deterministic decision layer around the model, a benchmark and an error analysis. This is not proven to beat a plain prompt on accuracy, and the design can be copied. |

## What changed since the proposal, and why

| Change | Evidence |
|---|---|
| The claim that the full tool beats a plain LLM prompt is **dropped**. B2 scored higher on accuracy (0.883 vs 0.767) and macro-F1 (0.793 vs 0.692). The full tool's measured advantages are one fewer false assurance (0 vs 1 of 26, one item in one run), more abstention (0.217 vs 0.050) and better detection of incomplete items (0.500 vs 0.375). | `docs/results_comparison_test.md`; single runs, labels drafted by an AI assistant, no independent human labels |
| The macro-F1 target of 0.80 is not met. | `docs/results_index.md` |
| A public deployment depends on a billing-enabled key and on quota; on the free tier, runs hit daily limits and 503 errors. | `docs/results_product_eval.md` |
| Human labelling and human rating were replaced by AI labelling and two AI raters; no inter-annotator agreement is claimed. | `docs/ai_tool_declaration.md`, `docs/human_rating/results_rating.md` |

## Outside facts (vendor reports, read them as such)

- Global average cost of a data breach in 2025: USD 4.44 million (IBM, Cost of a Data Breach Report 2025). https://newsroom.ibm.com/2025-07-30-ibm-report-13-of-organizations-reported-breaches-of-ai-models-or-applications,-97-of-which-reported-lacking-proper-ai-access-controls
- Veracode 2025 GenAI Code Security Report: AI-generated code introduced vulnerabilities in 45% of 80 curated tasks. https://www.veracode.com/press-release/ai-generated-code-poses-major-security-risks-in-nearly-half-of-all-development-tasks-veracode-research-reveals/

No market-size or willingness-to-pay figure is given, because none could be sourced for this product's segments.
