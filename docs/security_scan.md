# Security scan of the repository history

Counts and file names only. No secret value is printed here or stored in the repository.

## Secret scan (gitleaks 8.30.1)

Command: `gitleaks git . --redact` over all refs (154 commits on 2026-12-04, repeated at 155 commits). Config: `.gitleaksignore` in the repository root, 20 entries, each with a one-line reason above it.

| file | findings | commits | what it is |
|---|---|---|---|
| `benchmark/verification/test.manifest.json` | 12 | 038ef1f0, 8bfc7cc5 | content hashes of the frozen benchmark item files |
| `benchmark/verification/authoring/tasks_other.py` | 3 | 2eb2b0e7 | made-up API key in the benchmark's example web app (the "key in the query string" task) |
| `tests/test_hardening.py` | 4 | ecbe6c24 | made-up secret-shaped strings that the log-redaction test must hide |
| `tests/test_ui.py` | 1 | 97f13a55 | a Streamlit widget key, not a credential |
| **total** | **20** | | all fixtures; **0 real credentials** |

- **Without** `.gitleaksignore`: 20 findings (same files and counts in two scans). **With** it: **0 findings**.
- **The ignore file does not hide new findings:** the ignore entries are exact `commit:file:rule:line` fingerprints. A control scan of a scratch repository holding this ignore file plus one new random token-shaped string still reported it (exit code 1). A new finding anywhere else, or on another line, is not covered and must be examined.

## Checks that do not depend on patterns

- Every non-empty secret in the local `.env` (`GEMINI_API_KEY`, `SERVICE_API_KEY`, `GITHUB_WEBHOOK_SECRET`, `GITHUB_PRIVATE_KEY_PATH`, `GITHUB_INSTALLATION_ID`) was searched in the whole history (`git log --all -S`) with inline comments and quotes stripped: **0 commits** each. `GITHUB_TOKEN` is empty (the GitHub App is used), so there was nothing to search.
- Sensitive file names ever committed (`.env`, `*.pem`, `*.key`, `judge_key*`, `id_rsa`, `credentials*`; `.env.example` excluded): **none**. `docs/human_rating/judge_key.csv` is gitignored.
- A first version of this value check read the trailing `# comment` of the empty `GITHUB_TOKEN=` line as if it were a token and briefly reported one commit. That was a parsing mistake, found and corrected in the same run; the check was repeated correctly with 0 matches. The value check that was run before an earlier push had the same weakness and was repeated here.

## Limits

gitleaks matches patterns, and the value check can only find secrets that are in the local `.env` now; a key that was revoked and removed from `.env` would be caught only by the patterns. The history is on GitHub, so anything committed there would already be public: this scan found nothing that needs rotating. Re-run: `gitleaks git . --redact` (needs `.gitleaksignore`; expect exit code 0).
