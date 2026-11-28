# AI card: Ship It?

**Purpose.** Derive OWASP ASVS 5.0.0 requirements from a feature description and check Python/FastAPI code against them. A review aid, not a penetration test.
**Models.** Gemini (`gemini-3.5-flash-lite` for derivation, `gemini-3.6-flash` for the agent and the verifier); names are configuration. Static analysis: Semgrep with 19 original rules.
**Inputs.** A feature description and either one pasted file (<= 200 lines) or a GitHub pull request. Code leaves the user's machine to the hosted model; the UI says so before use.
**Outputs.** Per requirement: Satisfied / Violated / Insufficient Evidence, evidence lines, missing context, suggested fix (unverified). The tool never changes code; the GitHub App posts COMMENT reviews only.
**Retention.** Pasted code is deleted when the run ends; findings, short evidence, context locations and a code hash stay until the run is deleted.
**What it is bad at.** Authorisation logic spread across files not in the snapshot (it says Insufficient Evidence instead of guessing); anything outside Python/FastAPI; business-logic flaws; requirements that are process or configuration.
**Worst error and its defences.** A false assurance (vulnerable code reported Satisfied). Defences: validated executable evidence, independent verifier, completeness blockers, Semgrep coverage, job-layer backstop, 17 injection tests. Residual risk is described in `docs/verification.md`.
**Evaluation status.** Offline tests only. Live benchmark results: none yet (see README, "What is NOT done").
**Misuse.** Do not submit code you may not share with a third-party model. Findings can be wrong in both directions: a person decides.
