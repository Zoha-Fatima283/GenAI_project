# How a verdict is decided

Principle: **the model proposes, deterministic code decides.** Nothing a model writes can turn into a verdict without being
re-checked against the real code.

```
requirement -> agent (<= 8 read-only tool calls, ends in ONE submit_finding)
            -> evidence filled from the REAL code (the model gives file + line numbers, never code)
            -> independent verifier prompt (own verdict first, then "do the cited lines support the claim?")
            -> Violated only: a second independent agent sample must agree
            -> decide(): Table 8 + safety rules   -> VerificationResult
            -> job layer enforce(): evidence re-validated again, Satisfied refused over unread code
```

## Evidence must be (verify/evidence.py)
inside the analysed code (changed files, retrieved context, or code the agent read) · lines exist · at most 40 lines per
span, 4 spans, 120 lines · contains executable tokens (not only comments or strings) · contains logic (a call, comparison,
raise, assert, boolean operation or await, so `ok = True` or `checked = "owner verified"` is not proof).

## Table 8 and the safety rules (verify/decide.py)
1 Semgrep finding + model confirms -> Violated (static-confirmed) · 2 Semgrep finding + model shows a valid control ->
**Insufficient Evidence (conflict), both views shown** · 3 Semgrep finding, model silent/invalid -> Violated (static-only,
flagged unconfirmed) · 4 no finding, valid Violated evidence, verifier and 2 samples agree -> Violated (semantic-only) ·
5 no finding, Violated claim fails validation -> Insufficient (logged) · 6 no finding, valid positive evidence, verifier agrees -> Satisfied ·
7 anything else -> Insufficient with the places searched.

Extra rules, all failing towards Insufficient: **S1** Satisfied needs a Semgrep run that covered every analysed file and
NO blocker for the route (unresolved dependency, name imported from a missing repository module, unparsed or not-indexed
file, file not analysed). **S2** an "absence" Violated claim is not believed when code is unread. **S3** Violated needs
verifier agreement and two samples unless Semgrep confirms it.

## Known limits (be honest in the report and the demo)
- Semgrep does not report syntax it cannot parse, so "covered" means "handed to Semgrep". A clean Semgrep run is weak evidence; Satisfied never rests on it alone.
- An executable line with a call can still look like a control (`verified = check_owner(x)` where `check_owner` does nothing visible). The independent verifier is the defence; unresolved helpers are blockers; the benchmark measures how often this fails.
- Rules are pattern-based and deliberately high-precision: a rule hit becomes Violated even if the model is silent (rule 3).
- Prompt-injection resistance is tested with a fully obedient scripted model (17 attacks, `tests/test_verify_agent.py`), not with a live model.
