# Secret scan of the full git history (2026-12-04)

Tool: gitleaks 8.30.1 (`gitleaks git . --redact`), all 151 commits on all refs, plus checks by name and by value. No secret value is printed here or stored in this repository; the raw report was kept outside it.

## Result

- **No real secret found.** gitleaks reported 20 findings in 5 places; every one is a test or benchmark fixture, checked by looking at the line (token shape only, never the value):

| file | findings | commit(s) | what it is |
|---|---|---|---|
| `benchmark/verification/test.manifest.json` | 12 | 038ef1f0, 8bfc7cc5 | file name -> content hash pairs of the frozen test items (hashes, not keys) |
| `benchmark/verification/authoring/tasks_other.py` | 3 | 2eb2b0e7 | made-up API key strings inside the benchmark's example web app (the vulnerable "key in query string" task) |
| `tests/test_hardening.py` | 4 | ecbe6c24 | made-up strings that the log-redaction tests must hide (`AIza...`-shaped, `ghp_`, `github_pat_`, passwords) |
| `tests/test_ui.py` | 1 | 97f13a55 | a Streamlit widget key (`fb_wrong_<id>`), not a credential |

- **Values from the local `.env` searched in the whole history** (`git log --all -S<value>`, and in the files of HEAD), comment and quotes stripped from each value: `GEMINI_API_KEY`, `SERVICE_API_KEY`, `GITHUB_WEBHOOK_SECRET`, `GITHUB_PRIVATE_KEY_PATH`, `GITHUB_INSTALLATION_ID`: **0 commits, 0 files each**. `GITHUB_TOKEN` is empty in `.env` (the GitHub App is used), so there was nothing to search.
- **Sensitive file names ever committed** (`.env`, `*.pem`, `*.key`, `judge_key*`, `id_rsa`, `credentials*`; `.env.example` excluded): **none**. `judge_key.csv` is gitignored.

## Limits

gitleaks finds patterns and the value check finds only the secrets that exist in the local `.env` now; a key that was revoked and is no longer in `.env` would be caught by the patterns only. The history is on GitHub, so anything that had been committed would already be public: nothing needs to be rotated on the basis of this scan.

A note on the method: a first version of the value check read the trailing `# comment` of an empty `GITHUB_TOKEN=` line as if it were the token and briefly reported "1 commit"; that was a parsing mistake, found and corrected in the same run (the matched text was a comment in `.env.example`). The check before the previous push had the same parsing weakness; it was repeated correctly here over the whole history, with 0 matches.
