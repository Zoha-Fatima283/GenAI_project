# AI tool declaration

Facts only. Where git does not record something, this file says so instead of guessing. Counts come from `git log` on all refs of this repository at the time of writing (155 commits).

## AI tools used to build the project

| tool | used for | where it shows |
|---|---|---|
| **Claude** (Anthropic), through Claude Code (command line and VS Code extension). Model of the most recent sessions: `claude-sonnet-5-5`; the model of the sessions on 2026-12-01 is **not recorded** in git | writing and changing code, tests, benchmark items and their labels, documentation, evaluation scripts; running evaluations; committing and pushing at the repository owner's request | see "Commits" below |
| **Gemini** models (Google), through the Gemini API | components of the product (`gemini-3.5-flash-lite` agent, applicability judge and capability extraction; `gemini-3.1-flash-lite` independent verifier), the baselines B2 and B3, and the second AI rater e2 (`gemini-3.1-flash-lite`; an earlier partial attempt used a model served as `gemini-3.6-flash`) | `docs/results_index.md`, `docs/human_rating/` |

## Commits

- **12 commits are authored "Claude" (`claude@example.invalid`).** All are dated 2026-12-01 and all were **committed by the repository owner's identity (Zoha-Fatima283)**; they are in the history of `feature/final-stretch`. They touch the verification benchmark items and their documentation, evaluation and benchmark scripts, the verification engine (decision v2, cost defaults), the API schema docs, derivation gold lists, and several documents (architecture, PRD, user guide, results index, error analysis, usability protocol). Subjects include "data: AI-labelled gold lists for the 50 derivation descriptions" and "feat(security): reject inert evidence (decision v2)". None of these 12 has a `Co-Authored-By` line.
- **One commit has a `Co-Authored-By` line for Claude:** `cde3af6` (2026-12-02), trailer `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Three other commits (`4f6c7c0`, `181339e`, `37b5644`) have `Co-authored-by: dependabot[bot]` lines; those come from the Dependabot bot, not from a language model.
- **All other commits made with Claude Code from 2026-12-02 on carry the owner's git identity and no trailer** (the trailer was dropped at the owner's request after `cde3af6`). The range `feature/benchmark-drafts..feature/final-stretch` holds 45 commits at the time of writing, 12 authored "Claude" and 33 authored Zoha-Fatima283; many of the 33 were written by Claude Code at the owner's request, but **git metadata alone cannot tell which of them, because they carry the owner's identity**. Do not read the author field of a commit as "written by a person".
- The commit `2eb2b0e` ("draft the 60 verification test items", 2026-11-30) is authored Zoha-Fatima283. The project's own documents (`benchmark/verification/README.md`, `docs/ai_card.md`) state that the 60 test items and their truth labels were drafted and labelled by an AI assistant; which assistant is not recorded in the commit.
- `.mailmap` only merges two display names of the owner for `git shortlog`; no history was rewritten.

## AI in the data and the evaluation

- **Test items and labels (60 frozen test items, 20 dev items):** drafted and labelled by an AI assistant and confirmed by exploit tests (a runnable request that succeeds on the vulnerable variant and fails on the fixed one). **No independent human labeller; no inter-annotator agreement.**
- **Derivation gold lists (50 descriptions):** written by an AI assistant (`docs/results_derivation.md`).
- **Rating of 30 decisions of the applicability judge:** two AI raters, e1 = Claude (`claude-sonnet-5-5`), e2 = Gemini (`gemini-3.1-flash-lite`), used instead of human raters with the teacher's approval; agreement between AIs only (`docs/human_rating/results_rating.md`).
- **Results, error analyses, comparison tables and the product-evaluation report:** computed by scripts from result files; the surrounding text was written by Claude Code.
- Not recorded anywhere in the repository: which parts of the AI-written text and code were read and checked by a person, and how closely. The tests and CI (`pytest`, `ruff`) and the exploit tests are the checks that exist in the repository.

## Where else AI use is stated

`README.md` (limitations), `docs/ai_card.md` (what is an LLM and what is code; evaluation status), `docs/results_index.md`, `docs/security_scan.md` (secret scan of the history).
