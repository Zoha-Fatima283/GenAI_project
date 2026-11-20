from securespec.limits import select_files, priority
from securespec.taxonomy import validate_tags

def test_limits_priority_and_skips():
    files = [("app/models.py", 50, 2000), ("app/routes/invoices.py", 80, 3000),
             ("README.md", 5, 100)] + [(f"app/misc{i}.py", 10, 500) for i in range(12)]
    s = select_files(files)
    assert s.analysed[0] == "app/routes/invoices.py"          # routes first
    assert len(s.analysed) == 10
    assert ("README.md", "not a Python file") in s.not_analysed
    assert any(r == "file limit reached" for _, r in s.not_analysed)

def test_line_limit():
    s = select_files([("a/routes.py", 500, 100), ("b/auth.py", 200, 100)])
    assert s.analysed == ["a/routes.py"] and s.not_analysed[0][1] == "line limit reached"

def test_taxonomy_rejects_unknown():
    ok, bad = validate_tags(["authentication", "make_coffee"])
    assert ok == ["authentication"] and bad == ["make_coffee"]

def test_downgrade_rule():            # needs pydantic installed
    from securespec.schemas import VerificationResult, Verdict
    r = VerificationResult(asvs_id="v5.0.0-1.1.1", verdict=Verdict.SATISFIED)
    assert r.downgraded_if_unsupported().verdict == Verdict.INSUFFICIENT
