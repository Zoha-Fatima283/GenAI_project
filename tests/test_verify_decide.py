import itertools

import pytest

from securespec.context import ChangedFile, DictSource, build_context
from securespec.schemas import AsvsRequirement, DerivedRequirement, EvidenceSpan, ReqClass, Source, Verdict
from securespec.verify.decide import decide
from securespec.verify.evidence import blockers, executable_lines, validate_span, validate_spans
from securespec.verify.types import AgentClaim, StaticFinding, StaticResult

CODE = '''from fastapi import FastAPI, Depends

app = FastAPI()


def get_user():
    return None


@app.get("/invoices/{invoice_id}")
def read_invoice(invoice_id: int, user=Depends(get_user)):
    # TODO: check the owner
    doc = """
    return secret
    """
    return db.get(invoice_id)
'''
ROUTE = "snippet.py::read_invoice"
REQ = DerivedRequirement(requirement=AsvsRequirement(asvs_id="v5.0.0-8.2.2", chapter="c", section="s", text="t", level=1),
                         cls=ReqClass.MANDATORY, reason="r", trigger_phrase="p", confirmed=True)


def mkctx(code=CODE, files=None):
    src = {"snippet.py": code, **(files or {})}
    return build_context(DictSource(src), [ChangedFile(path="snippet.py")])


def span(start, end, text=None, file="snippet.py", code=CODE):
    lines = code.splitlines()
    return EvidenceSpan(file=file, start_line=start, end_line=end, quoted_code=text if text is not None else "\n".join(lines[start - 1:end]))


def lineno(needle):
    return next(i for i, l in enumerate(CODE.splitlines(), 1) if needle in l)


STATIC_OK = StaticResult(ran=True, covered_files=["snippet.py"])
FINDING = StaticFinding(rule_id="shipit.idor", file="snippet.py", start_line=lineno("return db.get"), end_line=lineno("return db.get"),
                        message="no owner check", severity="High")
STATIC_HIT = StaticResult(ran=True, covered_files=["snippet.py"], findings=[FINDING])


def claim(verdict, kind="presence", ev=None, agrees=True, samples=2, **kw):
    return AgentClaim(verdict=verdict, kind=kind, route=ROUTE, evidence=ev if ev is not None else [span(lineno("return db.get"), lineno("return db.get"))],
                      verifier_agrees=agrees, agreeing_samples=samples, explanation="because", **kw)


# ----------------------------------------------------------------- evidence validation
def test_valid_span_passes():
    n = lineno("return db.get")
    assert validate_span(mkctx(), span(n, n)) is None


@pytest.mark.parametrize("make,reason", [
    (lambda: span(lineno("return db.get"), lineno("return db.get"), "return other()"), "quote_mismatch"),
    (lambda: span(1, 99, "x"), "span_too_long"),
    (lambda: span(500, 500, "x"), "lines_not_found"),
    (lambda: span(5, 4, "x"), "end_before_start"),
    (lambda: span(1, 1, "   "), "empty_quote"),
    (lambda: span(1, 1, file="other.py"), "outside_analysed_code"),
    (lambda: span(lineno("# TODO"), lineno("# TODO")), "not_executable_code"),
    (lambda: span(lineno("return secret"), lineno("return secret")), "not_executable_code"),   # inside a string literal
    (lambda: span(lineno("def get_user"), lineno("def get_user")), "no_logic_in_span"),            # a definition proves nothing
])
def test_invalid_spans_are_rejected(make, reason):
    assert validate_span(mkctx(), make()) == reason


def test_trailing_whitespace_and_crlf_differences_are_tolerated():
    n = lineno("return db.get")
    s = EvidenceSpan(file="snippet.py", start_line=n, end_line=n, quoted_code="    return db.get(invoice_id)   \r\n")
    assert validate_span(mkctx(), s) is None


def test_span_limits():
    ctx = mkctx("\n".join(f"x{i} = f({i})" for i in range(300)))
    ok = EvidenceSpan(file="snippet.py", start_line=1, end_line=40, quoted_code="\n".join(f"x{i} = f({i})" for i in range(40)))
    assert validate_span(ctx, ok) is None
    five = [EvidenceSpan(file="snippet.py", start_line=i, end_line=i, quoted_code=f"x{i-1} = f({i-1})") for i in range(1, 6)]
    assert validate_spans(ctx, five)[1] == "too_many_spans"
    assert validate_spans(ctx, [])[1] == "no_evidence"


def test_untokenisable_file_fails_closed():
    assert executable_lines("x = (\n") is None


def test_context_item_range_counts_as_analysed():
    ctx = mkctx(CODE, {"auth.py": "def check():\n    return verify(1)\n"})
    ctx.bundle.items.append(__import__("securespec.context.models", fromlist=["ContextItem"]).ContextItem(
        file="auth.py", symbol="check", kind="function", start_line=1, end_line=2, reason="r", depth=1))
    s = EvidenceSpan(file="auth.py", start_line=2, end_line=2, quoted_code="    return verify(1)")
    assert validate_span(ctx, s) is None
    assert validate_span(ctx, EvidenceSpan(file="auth.py", start_line=1, end_line=1, quoted_code="def check():")) == "no_logic_in_span"


# ----------------------------------------------------------------- Table 8
def test_rule1_static_finding_confirmed_by_model():
    r = decide(REQ, claim(Verdict.VIOLATED, "defect"), STATIC_HIT, mkctx())
    assert (r.verdict, r.source) == (Verdict.VIOLATED, Source.STATIC_CONFIRMED) and r.evidence and r.severity


def test_rule2_conflict_is_insufficient_with_both_views():
    r = decide(REQ, claim(Verdict.SATISFIED), STATIC_HIT, mkctx())
    assert r.verdict == Verdict.INSUFFICIENT and "conflict:static_vs_llm" in r.flags
    assert "no owner check" in r.explanation and "because" in r.explanation


def test_rule3_static_only_when_model_has_no_valid_claim():
    for c in (None, claim(Verdict.INSUFFICIENT, ev=[]), claim(Verdict.VIOLATED, ev=[span(1, 1, "bogus")])):
        r = decide(REQ, c, STATIC_HIT, mkctx())
        assert (r.verdict, r.source) == (Verdict.VIOLATED, Source.STATIC_ONLY) and "unconfirmed" in r.flags and r.evidence


def test_rule3_static_finding_outside_analysed_code_is_insufficient():
    bad = StaticResult(ran=True, covered_files=["snippet.py"], findings=[FINDING.model_copy(update={"file": "ghost.py"})])
    assert decide(REQ, None, bad, mkctx()).verdict == Verdict.INSUFFICIENT


def test_rule4_semantic_violation():
    r = decide(REQ, claim(Verdict.VIOLATED, "defect"), STATIC_OK, mkctx())
    assert (r.verdict, r.source) == (Verdict.VIOLATED, Source.SEMANTIC_ONLY)


@pytest.mark.parametrize("c", [
    claim(Verdict.VIOLATED, "defect", agrees=False),
    claim(Verdict.VIOLATED, "defect", samples=1),
    claim(Verdict.VIOLATED, "defect", ev=[span(1, 1, "forged")]),
    claim(Verdict.VIOLATED, "defect", ev=[]),
])
def test_rule5_unvalidated_violation_is_insufficient_and_logged(c):
    r = decide(REQ, c, STATIC_OK, mkctx())
    assert r.verdict == Verdict.INSUFFICIENT and any(f.startswith("logged:violated_claim_rejected") for f in r.flags)


def test_rule6_satisfied_needs_positive_evidence_and_agreement():
    n = lineno("user=Depends")
    ok = claim(Verdict.SATISFIED, ev=[span(n, n)])
    r = decide(REQ, ok, STATIC_OK, mkctx())
    assert (r.verdict, r.source) == (Verdict.SATISFIED, Source.SEMANTIC_ONLY)
    assert decide(REQ, claim(Verdict.SATISFIED, ev=[span(n, n)], agrees=False), STATIC_OK, mkctx()).verdict == Verdict.INSUFFICIENT


def test_rule7_nothing_found_is_insufficient():
    r = decide(REQ, claim(Verdict.INSUFFICIENT, ev=[]), STATIC_OK, mkctx())
    assert r.verdict == Verdict.INSUFFICIENT and r.source == Source.NONE


# ----------------------------------------------------------------- safety rules S1-S3
def test_s1_satisfied_is_never_returned_when_semgrep_did_not_run_or_did_not_cover():
    n = lineno("user=Depends")
    c = claim(Verdict.SATISFIED, ev=[span(n, n)])
    for st in (StaticResult(ran=False), StaticResult(ran=True, covered_files=[])):
        r = decide(REQ, c, st, mkctx())
        assert r.verdict == Verdict.INSUFFICIENT


def test_s1_satisfied_is_blocked_by_unresolved_code_on_the_route():
    code = CODE.replace("def get_user", "from missing import dep\n\ndef get_user").replace("Depends(get_user)", "Depends(dep)")
    ctx = build_context(DictSource({"snippet.py": code}), [ChangedFile(path="snippet.py")])
    assert blockers(ctx, ROUTE), "the unresolved dependency must be a blocker"
    n = next(i for i, l in enumerate(code.splitlines(), 1) if "Depends(dep)" in l)
    ev = [EvidenceSpan(file="snippet.py", start_line=n, end_line=n, quoted_code=code.splitlines()[n - 1])]
    r = decide(REQ, claim(Verdict.SATISFIED, ev=ev), STATIC_OK, ctx)
    assert r.verdict == Verdict.INSUFFICIENT and "satisfied_blocked_by_unread_code" in r.flags and r.missing_context


def test_s1_satisfied_is_blocked_by_any_not_analysed_file():
    ctx = build_context(DictSource({"snippet.py": CODE, "data.txt": "x"}), [ChangedFile(path="snippet.py"), ChangedFile(path="data.txt")])
    assert ctx.bundle.not_analysed
    n = lineno("user=Depends")
    assert decide(REQ, claim(Verdict.SATISFIED, ev=[span(n, n)]), STATIC_OK, ctx).verdict == Verdict.INSUFFICIENT


def test_s2_absence_violation_is_not_believed_when_code_is_unread():
    code = CODE.replace("def get_user", "from missing import dep\n\ndef get_user").replace("Depends(get_user)", "Depends(dep)")
    ctx = build_context(DictSource({"snippet.py": code}), [ChangedFile(path="snippet.py")])
    n = next(i for i, l in enumerate(code.splitlines(), 1) if "return db.get" in l)
    ev = [EvidenceSpan(file="snippet.py", start_line=n, end_line=n, quoted_code=code.splitlines()[n - 1])]
    assert decide(REQ, claim(Verdict.VIOLATED, "absence", ev=ev), STATIC_OK, ctx).verdict == Verdict.INSUFFICIENT
    assert decide(REQ, claim(Verdict.VIOLATED, "defect", ev=ev), STATIC_OK, ctx).verdict == Verdict.VIOLATED   # visible defect still counts


def test_s2_absence_violation_on_complete_code_is_allowed_and_flagged():
    r = decide(REQ, claim(Verdict.VIOLATED, "absence"), STATIC_OK, mkctx())
    assert r.verdict == Verdict.VIOLATED and "claim:absence" in r.flags


def test_a_claim_on_an_unknown_route_uses_every_blocker():
    code = CODE.replace("def get_user", "from missing import dep\n\ndef get_user").replace("Depends(get_user)", "Depends(dep)")
    ctx = build_context(DictSource({"snippet.py": code}), [ChangedFile(path="snippet.py")])
    assert blockers(ctx, "snippet.py::nonexistent")


def test_severity_and_cwe_are_sanitised():
    r = decide(REQ, claim(Verdict.VIOLATED, "defect", severity="Catastrophic", cwe="CWE-639"), STATIC_OK, mkctx())
    assert r.severity == "Medium" and r.cwe == "CWE-639"


# ----------------------------------------------------------------- exhaustive: a false assurance is impossible
def test_no_combination_of_inputs_returns_satisfied_unless_every_condition_holds():
    n = lineno("user=Depends")
    ctx_clean = mkctx()
    code_blocked = CODE.replace("def get_user", "from missing import dep\n\ndef get_user").replace("Depends(get_user)", "Depends(dep)")
    ctx_blocked = build_context(DictSource({"snippet.py": code_blocked}), [ChangedFile(path="snippet.py")])
    for verdict, ev_ok, agrees, ran, covered, blocked, hit in itertools.product(
            list(Verdict), (True, False), (True, False), (True, False), (True, False), (True, False), (True, False)):
        ctx = ctx_blocked if blocked else ctx_clean
        ev = [span(n, n)] if ev_ok else [span(1, 1, "forged")]
        if blocked and ev_ok:
            ev = [EvidenceSpan(file="snippet.py", start_line=1, end_line=1, quoted_code=code_blocked.splitlines()[0])]
        st = StaticResult(ran=ran, covered_files=["snippet.py"] if covered else [], findings=[FINDING] if hit else [])
        r = decide(REQ, claim(verdict, ev=ev, agrees=agrees), st, ctx)
        if r.verdict == Verdict.SATISFIED:
            assert verdict == Verdict.SATISFIED and ev_ok and agrees and ran and covered and not blocked and not hit
            assert r.evidence
        if r.verdict == Verdict.VIOLATED:
            assert r.evidence
