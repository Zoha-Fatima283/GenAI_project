# Security policy

Ship It? analyses code that other people wrote, so it is built to be treated as hostile input.

## Reporting a vulnerability
Open a private security advisory on the GitHub repository, or email the maintainers listed in the course project page. Please do not open a public issue for a vulnerability. Include steps to reproduce and, if you can, the run id. Never include a real API key or private code.

## What counts as a vulnerability here
- A verdict of **Satisfied** for code that violates the requirement, or when the deciding code was not analysed (a *false assurance*). Treat this as the highest severity.
- Prompt injection that changes a verdict, makes the tool call something other than its read-only tools, or leaks a secret.
- A way to read another user's run, report or private repository content.
- A key, token or private source line appearing in a log, error, report or PR comment.

## Design rules that back this up
- The model proposes; deterministic code decides (`securespec/verify/decide.py`, re-checked by `invariants.py`).
- The tool never changes a repository. PR reviews are comment-only.
- Keys are read from the environment, redacted from logs, and refused at start-up in production if missing or placeholder.
- See `docs/verification.md` for the full list of safety rules and known weaknesses.
