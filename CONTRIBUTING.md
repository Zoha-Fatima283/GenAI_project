# Contributing

## Branches and commits
- Work on a `feature/...` branch, never directly on `main`.
- One logical change per commit, with a prefix: `feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`, `data:`.
- A bug fix lands with a test that fails without it.

## Local checks (PowerShell, from the repository root)
```powershell
.\scripts\dev.ps1 test      # offline tests, no API key needed
.\scripts\dev.ps1 lint      # ruff on securespec and tests
.\scripts\dev.ps1 semgrep   # rule fixtures (needs SEMGREP_BIN)
```
Tests never call a real model: use the fakes in `tests/`. Do not paste a key into code, tests, issues or chat; keep it in `.env`, which is git-ignored.

## Things that need a heads-up first
- `securespec/schemas.py` and the signature `verify_requirement(req, ctx)` are shared with teammates.
- Anything that can turn Violated or Insufficient Evidence into Satisfied. Add the case to the no-false-assurance matrix in `tests/test_verify_decide.py`.
- Benchmark labels: an item is frozen only after a second person labels it (`scripts/label_agreement.py`).
