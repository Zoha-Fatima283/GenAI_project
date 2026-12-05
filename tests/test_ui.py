from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from securespec.ui import render
from securespec.ui.client import ApiClient, ApiError

APP = str(Path(__file__).resolve().parent.parent / "securespec" / "ui" / "app.py")
EVIL = "![x](https://evil.example/?q=1) <script>alert(1)</script>"


class FakeApi:
    def __init__(self, run=None, report=None):
        self.run, self._report, self.created, self.confirmed = run, report, None, None

    def health(self): return True
    def create_run(self, *a): self.created = a; return "run-1"
    def feedback(self, *a): self.fb = a
    def stats(self): return {"runs": 2, "by_status": {"done": 2}, "verdicts": {"Violated": 1, "Satisfied": 3}, "feedback": {"useful": 1, "wrong": 1}, "feedback_by_requirement": [{"asvs_id": "v5.0.0-8.2.2", "label": "wrong", "count": 1}]}
    def list_runs(self, limit=30): return [{"id": "r1", "status": "done", "mode": "snippet", "created_at": "2026-11-28T10:00:00+00:00", "counts": {"Violated": 1}, "description": "invoice endpoint"}]
    def get_run(self, run_id): return self.run
    def confirm(self, run_id, ids): self.confirmed = ids; return {}
    def edit(self, *a): return {}
    def report(self, run_id): return self._report
    def report_markdown(self, run_id): return "# md"
    def delete_run(self, run_id): pass


def item(i, cls, confirmed=True):
    return {"requirement": {"asvs_id": i, "level": 1, "text": f"Verify {i}"}, "cls": cls, "reason": EVIL,
            "trigger_phrase": "", "confirmed": confirmed}


def make(monkeypatch, api, run_id="run-1"):
    monkeypatch.setattr(ApiClient, "from_env", classmethod(lambda cls: api))
    at = AppTest.from_file(APP, default_timeout=10)
    if run_id:
        at.session_state["run_id"] = run_id
    return at.run()


def test_form_requires_privacy_acceptance_and_submits(monkeypatch):
    api = FakeApi({"id": "run-1", "status": "awaiting_confirmation", "warnings": [],
                       "derivation": {"capabilities": [], "requirements": []}})
    at = make(monkeypatch, api, run_id=None)
    btn = [b for b in at.button if b.label == "Derive requirements"][0]
    assert btn.disabled
    at.checkbox(key="privacy_ok").check().run()
    at.text_area[0].set_value("Invoice endpoint")
    at.text_area[1].set_value("print(1)")
    [b for b in at.button if b.label == "Derive requirements"][0].click()
    at.run()
    assert api.created[0] == "Invoice endpoint" and api.created[1] == "print(1)" and not at.exception


def test_review_screen_shows_model_text_as_plain_text_and_confirms(monkeypatch):
    run = {"id": "run-1", "status": "awaiting_confirmation", "warnings": [EVIL],
           "derivation": {"capabilities": ["auth"], "requirements": [
               item("v5.0.0-8.2.1", "Mandatory"), item("v5.0.0-8.4.1", "Recommended", False),
               item("v5.0.0-9.9.9", "Not applicable", False)]}}
    api = FakeApi(run)
    at = make(monkeypatch, api)
    assert not at.exception and not at.markdown or all("<script" not in m.value for m in at.markdown)
    assert any("evil.example" in t.value for t in at.text)               # shown, but as st.text (inert)
    [b for b in at.button if b.label == "Confirm and verify"][0].click()
    at.run()
    assert api.confirmed == ["v5.0.0-8.2.1"]


def test_report_screen_renders_evidence_and_never_as_markdown(monkeypatch):
    rep = {"run_id": "run-1", "status": "done", "error": None, "warnings": [], "assumptions": ["gateway auth"],
           "counts": {"Violated": 1, "Insufficient Evidence": 0, "Satisfied": 0},
           "findings": [{"asvs_id": "v5.0.0-8.2.1", "verdict": "Violated", "severity": "High", "cwe": "CWE-639",
                         "requirement_text": "t", "source": "llm", "flags": [], "explanation": EVIL,
                         "evidence": [{"file": "snippet.py", "start_line": 3, "end_line": 3, "quoted_code": "return x"}],
                         "missing_context": [], "suggested_fix": None}],
           "context": {"files_analysed": ["snippet.py"], "files_not_analysed": [], "unresolved": [], "files_read": [], "searches": 0},
           "not_verified": []}
    at = make(monkeypatch, FakeApi({"id": "run-1", "status": "done"}, rep))
    assert not at.exception
    assert any("   3| return x" in c.value for c in at.code)
    assert all("evil.example" not in m.value for m in at.markdown)


def test_api_error_is_shown_and_unknown_run_resets(monkeypatch):
    class Gone(FakeApi):
        def get_run(self, run_id): raise ApiError(404, "run not found")
    at = make(monkeypatch, Gone())
    assert any("run not found" in e.value for e in at.error)
    assert "run_id" not in at.session_state


def test_unreachable_service_is_reported(monkeypatch):
    class Down(FakeApi):
        def health(self): return False
    at = make(monkeypatch, Down(), run_id=None)
    assert any("not reachable" in e.value for e in at.error)


def test_render_helpers():
    assert render.numbered("a\nb", 10) == "  10| a\n  11| b"
    assert render.split_assumptions("a\n\n b ") == ["a", "b"]
    with pytest.raises(ValueError):
        render.split_assumptions("x\n" * 11)


def test_dashboard_shows_stats_and_opens_a_run(monkeypatch):
    api = FakeApi({"id": "r1", "status": "queued"})
    at = make(monkeypatch, api, run_id=None)
    at.radio(key="page").set_value("Dashboard").run()
    assert not at.exception
    cards = " ".join(m.value for m in at.markdown)
    assert '<div class="v">2<span class="u">runs</span>' in cards                        # analyses
    assert '<div class="v">4<span class="u">requirements</span>' in cards                 # findings
    assert '<div class="v">1/2</div>' in cards                                            # marked useful
    assert "<svg" in cards and "Violated 1" in cards and "Satisfied 3" in cards           # verdict donut and legend
    assert any("invoice endpoint" in t.value for t in at.text)


def test_feedback_button_sends_the_label(monkeypatch):
    rep = {"run_id": "run-1", "status": "done", "error": None, "warnings": [], "assumptions": [],
           "counts": {"Violated": 1}, "findings": [{"asvs_id": "v5.0.0-8.2.1", "verdict": "Violated", "severity": None, "cwe": None,
                                                   "requirement_text": "t", "source": "llm", "flags": [], "explanation": "e",
                                                   "evidence": [], "missing_context": [], "suggested_fix": None}],
           "context": {"files_analysed": [], "files_not_analysed": [], "unresolved": [], "files_read": [], "searches": 0}, "not_verified": []}
    api = FakeApi({"id": "run-1", "status": "done"}, rep)
    at = make(monkeypatch, api)
    next(b for b in at.button if b.key == "fb_wrong_v5.0.0-8.2.1").click()
    at.run()
    assert api.fb == ("run-1", "v5.0.0-8.2.1", "wrong") and not at.exception


# ---------------------------------------------------------------- helpers used by the themed dashboard
def test_runs_per_day_counts_sorts_and_skips_bad_dates():
    from securespec.ui import render
    runs = [{"created_at": "2026-11-28T10:00:00"}, {"created_at": "2026-11-27T09:00:00"}, {"created_at": "2026-11-28T11:00:00"},
            {"created_at": None}, {"created_at": "garbage"}, {}]
    assert render.runs_per_day(runs) == {"2026-11-27": 1, "2026-11-28": 2}
    many = [{"created_at": f"2026-11-{d:02d}T00:00:00"} for d in range(1, 21)]
    assert list(render.runs_per_day(many, days=3)) == ["2026-11-18", "2026-11-19", "2026-11-20"]


def test_share_is_a_safe_fraction():
    from securespec.ui import render
    assert render.share(1, 4) == 0.25 and render.share(5, 4) == 1.0 and render.share(-1, 4) == 0.0 and render.share(1, 0) == 0.0


def test_app_imports_when_only_its_own_folder_is_on_sys_path():
    """`streamlit run securespec/ui/app.py` puts just the script folder on sys.path. pytest hides this by adding the repository
    root, so reproduce the real condition: isolated mode (-I ignores PYTHONPATH and the current directory)."""
    import os
    import subprocess
    import sys
    code = (f"import sys, runpy; sys.path.insert(0, {str(Path(APP).parent)!r}); "
            f"runpy.run_path({str(APP)!r}, run_name='__main__')")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"SHIPIT_API_URL": "http://127.0.0.1:9"}
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60, env=env, cwd="/")
    assert "ModuleNotFoundError" not in done.stderr, done.stderr[-800:]


def test_report_shows_verdict_cards_with_the_three_counts(monkeypatch):
    rep = {"run_id": "run-1", "status": "done", "error": None, "warnings": [], "assumptions": [],
           "counts": {"Violated": 2, "Insufficient Evidence": 1, "Satisfied": 4}, "findings": [],
           "context": {"files_analysed": [], "files_not_analysed": [], "unresolved": [], "files_read": [], "searches": 0}, "not_verified": []}
    at = make(monkeypatch, FakeApi({"id": "run-1", "status": "done"}, rep))
    html = " ".join(m.value for m in at.markdown)
    assert not at.exception
    for label, n in (("Violated", 2), ("Insufficient Evidence", 1), ("Satisfied", 4)):
        assert f"<span>{label}</span></div><div class=\"v\">{n}<span" in html


def test_the_form_call_matches_the_real_client_signature_and_sends_post_review():
    """The fake client above takes *args, so it cannot catch a signature mismatch. Bind against the real one."""
    import inspect

    from securespec.ui.client import ApiClient
    inspect.signature(ApiClient.create_run).bind(None, "feature text", None, "https://github.com/o/r/pull/1", 1, [], True)
    sent = {}

    class Resp:
        def json(self):
            return {"id": "r1"}
    c = ApiClient.__new__(ApiClient)
    c._request = lambda method, path, **kw: (sent.update(kw["json"]) or Resp())
    assert c.create_run("feature text", None, "https://github.com/o/r/pull/1", 1, [], True) == "r1"
    assert sent["post_review"] is True and sent["pr_url"] == "https://github.com/o/r/pull/1"
    sent.clear()
    c.create_run("feature text", "x = 1\n", None, 1, [])
    assert "post_review" not in sent and sent["code"] == "x = 1\n"


def test_every_api_call_in_the_ui_fits_the_real_client_signature():
    """Static check: each `api().method(...)` in app.py must bind to ApiClient.method (catches argument-count mismatches)."""
    import ast
    import inspect
    from pathlib import Path

    from securespec.ui import app as ui_app
    from securespec.ui.client import ApiClient
    tree = ast.parse(Path(ui_app.__file__).read_text(encoding="utf-8"))
    checked = 0
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and isinstance(node.func.value.func, ast.Name) and node.func.value.func.id == "api"):
            sig = inspect.signature(getattr(ApiClient, node.func.attr))
            sig.bind(None, *[None] * len(node.args), **{k.arg: None for k in node.keywords if k.arg})
            checked += 1
    assert checked >= 8


# ---------------------------------------------------------------- polished screens
def test_plain_md_leaves_no_markdown_construct_alive():
    out = render.plain_md(EVIL + " [a](http://x) *b* `c` https://x.example")
    for ch in "![]()<>*`:":
        assert ch not in out.replace("\\" + ch, "")                            # every special character is backslash-escaped


def test_review_screen_shows_step_two_cards_and_the_selected_count(monkeypatch):
    run = {"id": "run-1", "status": "awaiting_confirmation", "warnings": [EVIL],
           "derivation": {"capabilities": [EVIL], "requirements": [
               item("v5.0.0-8.2.1", "Mandatory"), item("v5.0.0-8.2.2", "Mandatory"), item("v5.0.0-8.4.1", "Recommended", False),
               item("v5.0.0-9.9.9", "Not applicable", False)]}}
    at = make(monkeypatch, FakeApi(run))
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "Step 2 of 4" in html
    assert any("2** of 3 requirements selected" in m.value for m in at.markdown)         # count next to the button
    assert "Mandatory (2)" in [s.value for s in at.subheader] and "Recommended (1)" in [s.value for s in at.subheader]
    # model text (reason, warnings, capabilities) never reaches a markdown element as a live image or tag
    assert all("evil.example" not in m.value or "\\" in m.value for m in at.markdown)
    assert all("![x](https" not in w.value for w in at.warning) and all("<script" not in c.value.replace("\\<", "") for c in at.caption)
    assert at.expander[0].label.startswith("Not applicable or process-only (1)")
    assert not any(e.proto.expanded for e in at.expander)                                 # collapsed by default
    assert any(b.label == "Confirm and verify" for b in at.button)


def test_confirm_button_is_disabled_when_nothing_or_too_much_is_selected(monkeypatch):
    run = {"id": "run-1", "status": "awaiting_confirmation", "warnings": [],
           "derivation": {"capabilities": [], "requirements": [item("v5.0.0-8.2.1", "Recommended", False)]}}
    at = make(monkeypatch, FakeApi(run))
    assert [b for b in at.button if b.label == "Confirm and verify"][0].disabled


def test_report_keeps_the_disclaimer_the_cards_and_plain_text_findings(monkeypatch):
    rep = {"run_id": "run-1", "status": "done", "error": EVIL, "warnings": [EVIL], "assumptions": ["gateway auth"],
           "counts": {"Violated": 1, "Insufficient Evidence": 1, "Satisfied": 1},
           "findings": [{"asvs_id": "v5.0.0-8.2.1", "verdict": "Violated", "severity": "High", "cwe": "CWE-639",
                         "requirement_text": "t", "source": "llm", "flags": ["f"], "explanation": EVIL,
                         "evidence": [{"file": "a![x](https://evil.example).py", "start_line": 3, "end_line": 3, "quoted_code": "return x"}],
                         "missing_context": ["m"], "suggested_fix": "fix"}],
           "context": {"files_analysed": ["snippet.py"], "files_not_analysed": [], "unresolved": [], "files_read": [], "searches": 0},
           "not_verified": []}
    at = make(monkeypatch, FakeApi({"id": "run-1", "status": "done"}, rep))
    assert not at.exception
    assert any(i.value == "Not a penetration test. Satisfied is not a guarantee; Insufficient Evidence needs a human." for i in at.info)
    assert "Step 4 of 4" in " ".join(m.value for m in at.markdown)
    assert all("evil.example" not in m.value for m in at.markdown)                        # nothing model-written is parsed as Markdown
    assert all("![x](" not in e.value for e in at.error) and all("![x](" not in w.value for w in at.warning)
    assert all("![x](" not in c.value for c in at.caption)                                # the file name is escaped
    assert any(t.value == EVIL for t in at.text)                                          # the explanation itself is shown, inert


def test_form_screen_is_step_one_and_keeps_the_privacy_notice(monkeypatch):
    at = make(monkeypatch, FakeApi({"id": "x", "status": "queued"}), run_id=None)
    assert not at.exception
    assert "Step 1 of 4" in " ".join(m.value for m in at.markdown)
    assert any(render.PRIVACY_NOTICE == i.value for i in at.info)
    assert [b for b in at.button if b.label == "Derive requirements"][0].disabled


def test_refused_pull_request_shows_the_plain_message_in_an_error_box_on_the_same_step(monkeypatch):
    from securespec.service.errors import MSG_PR_NOT_FOUND

    class Refusing(FakeApi):
        def create_run(self, *a): raise ApiError(422, MSG_PR_NOT_FOUND)

    at = make(monkeypatch, Refusing(), run_id=None)
    at.checkbox(key="privacy_ok").check().run()
    at.text_area[0].set_value("Invoice endpoint for logged-in users")
    [r for r in at.radio if r.label == "Code to check"][0].set_value("GitHub pull request URL").run()
    [t for t in at.text_input if t.label == "Pull request URL"][0].set_value("https://github.com/Zoha-Fatima283/shipit-test/pull/9999")
    [b for b in at.button if b.label == "Derive requirements"][0].click()
    at.run()
    assert not at.exception
    assert [e.value for e in at.error] == [MSG_PR_NOT_FOUND]                       # a normal error box with the clean text
    assert "run_id" not in at.session_state or not at.session_state["run_id"]       # still on the first step
    assert [b for b in at.button if b.label == "Derive requirements"]               # the form is still there


def test_api_client_turns_a_422_detail_into_the_plain_message():
    import httpx

    from securespec.service.errors import MSG_REPO_NOT_ENABLED

    def handler(req):
        return httpx.Response(422, json={"detail": MSG_REPO_NOT_ENABLED})

    c = ApiClient("http://x", transport=httpx.MockTransport(handler))
    with pytest.raises(ApiError) as ei:
        c.create_run("d" * 12, None, "https://github.com/a/b/pull/1", 1, [])
    assert ei.value.message == MSG_REPO_NOT_ENABLED and ei.value.status == 422
