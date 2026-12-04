# User guide

## 1. What you get
For one feature you describe and the code that implements it, Ship It? lists the ASVS 5.0.0 requirements that apply and tells you, per requirement, one of:
- **Satisfied**: it found lines that implement the control and nothing contradicts them.
- **Violated**: it found lines that show the control is missing or wrong.
- **Insufficient Evidence**: it could not prove either. **This is not a pass.** Read the "what was not read" list and check the code yourself.
It is a review aid. It can be wrong in both directions; a person decides.

## 2. Before you paste code
Code is sent to a hosted AI model. Do not submit code you may not share with a third party. The page shows this notice and you must tick it. Pasted code is deleted when the run ends; findings and short evidence snippets stay until you delete the run.

## 3. Steps in the app (http://127.0.0.1:8501 locally)
1. **Analyse**: write the feature in a sentence or two (as you would in a ticket), paste one Python file (up to 200 lines) or enter a GitHub pull request URL, choose the target level (1 for most projects). Start.
2. **Review requirements**: the tool proposes Mandatory and Recommended requirements, each with the phrase from your description that triggered it. Promote, demote or remove entries; **Confirm**. Only confirmed requirements are verified.
3. **Report**: findings are sorted Violated first. Open one to see the quoted lines, the explanation, an unverified suggested fix, and what was not read. "Not verified" lists requirements you did not confirm.
4. **Feedback**: mark a finding useful, wrong or unclear. This helps the team measure, it changes nothing in your result.
5. **Delete** the run when you are done (not possible while it is being processed).

## 4. Reading the report
- "Unread code" means a file, import or middleware the tool could not read. A Satisfied is impossible while unread code could hold the control, so expect Insufficient Evidence there.
- "Conflict between static analysis and the model" means a rule fired and the model disagreed; both views are shown.
- A run with API errors is marked; rows that failed count as Insufficient Evidence, never as passes.

## 5. GitHub pull requests (not yet verified end to end)
The GitHub App reads the pull request and posts one **COMMENT** review (never approve, never request changes, never edit code). It only acts for repositories in `GITHUB_ALLOWED_REPOS`. As of this writing the flow is tested against a fake GitHub only; no real pull request has been used.

## 6. Limits
Python/FastAPI only; the snapshot you supply, not the running system; authorisation spread across files that were not supplied; business-logic flaws. Results on a 60-item test set and their weaknesses: `docs/results_index.md`, `docs/error_analysis_test_s_run1.md`.
