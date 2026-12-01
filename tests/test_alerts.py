"""X1: email alerts for High and Critical violations, offline with a fake SMTP server."""
from securespec.schemas import EvidenceSpan, Source, Verdict, VerificationResult
from tests.test_service import Harness, satisfied_verifier


def violated(severity):
    def verifier(r, ctx):
        return VerificationResult(asvs_id=r.requirement.asvs_id, verdict=Verdict.VIOLATED, source=Source.STATIC_ONLY, severity=severity,
                                  evidence=[EvidenceSpan(file="snippet.py", start_line=4, end_line=4, quoted_code="@app.get('/x/{i}')")],
                                  explanation="no ownership check ![x](https://evil.example/q) @victim <script>")
    return verifier


class FakeSMTP:
    sent, logins, tls, fail = [], [], [], False

    def __init__(self, host, port, timeout=0):
        if FakeSMTP.fail:
            raise OSError("down")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        FakeSMTP.tls.append(1)

    def login(self, u, p):
        FakeSMTP.logins.append((u, p))

    def send_message(self, m):
        FakeSMTP.sent.append(m)


def harness(tmp_path, verifier, **kw):
    FakeSMTP.sent, FakeSMTP.logins, FakeSMTP.tls, FakeSMTP.fail = [], [], [], False
    h = Harness(tmp_path, verifier=verifier, alert_email_to="a@x.org, b@x.org", smtp_host="smtp.x.org", smtp_user="u",
                smtp_password="secret-pw", public_url="https://shipit.example", **kw)
    h.deps.smtp_factory = FakeSMTP
    return h


def run_it(h):
    run_id = h.create()
    h.post(f"/runs/{run_id}/confirm")
    return run_id


def test_high_violation_sends_one_safe_plain_text_email(tmp_path):
    h = harness(tmp_path, violated("High"))
    run_id = run_it(h)
    assert len(FakeSMTP.sent) == 1 and FakeSMTP.tls and FakeSMTP.logins == [("u", "secret-pw")]
    m = FakeSMTP.sent[0]
    body = m.get_content()
    assert m["To"] == "a@x.org, b@x.org" and "High/Critical violation" in m["Subject"]
    assert "![" not in body and "<script" not in body and "@victim" not in body and "https://shipit.example/?run=" + run_id in body
    assert "alert_sent" in h.events(run_id)


def test_medium_and_satisfied_runs_send_nothing(tmp_path):
    for v in (violated("Medium"), satisfied_verifier):
        h = harness(tmp_path, v)
        run_it(h)
        assert FakeSMTP.sent == []


def test_off_by_default(tmp_path):
    FakeSMTP.sent, FakeSMTP.fail = [], False
    h = Harness(tmp_path, verifier=violated("Critical"))
    h.deps.smtp_factory = FakeSMTP
    run_it(h)
    assert FakeSMTP.sent == []


def test_smtp_failure_is_an_event_and_never_leaks_the_password(tmp_path):
    h = harness(tmp_path, violated("Critical"))
    FakeSMTP.fail = True
    run_id = run_it(h)
    ev = h.events(run_id)
    assert "alert_failed" in ev and "secret-pw" not in str(ev) and h.run_row(run_id).status == "done"
