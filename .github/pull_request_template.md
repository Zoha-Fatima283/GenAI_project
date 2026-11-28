## What changed and why

## How it was checked
- [ ] `pytest -q` passes offline (no API key)
- [ ] `ruff check securespec tests` is clean
- [ ] New behaviour has a test; a bug fix has a test that failed before the fix

## Safety checklist (delete lines that do not apply)
- [ ] No API key, token or private repository content is logged, returned or stored
- [ ] A verdict can still never be Satisfied when the deciding code is unresolved or not analysed
- [ ] `schemas.py` and `verify_requirement(req, ctx)` are unchanged, or the change is called out here
