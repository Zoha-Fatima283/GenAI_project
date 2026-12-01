"""X1: email alert for High and Critical violations. Off unless ALERT_EMAIL_TO and SMTP_HOST are set.

Plain text only. Everything the model wrote is untrusted and goes through safe_text. The alert carries requirement ids,
severity, file and line, and a link to the run, never source code. A failure is a warning event and never fails the run.
"""
import logging
import smtplib
from email.message import EmailMessage

from securespec.report import build_report, safe_text
from securespec.service import db

log = logging.getLogger(__name__)
ALERT_SEVERITIES = {"Critical", "High"}


def alert_findings(report) -> list:
    return [f for f in report.findings if f.verdict == "Violated" and f.severity in ALERT_SEVERITIES]


def build_message(settings, run_id: str, pr_url: str, findings: list) -> EmailMessage:
    link = f"{settings.public_url.rstrip('/')}/?run={run_id}" if settings.public_url else f"run {run_id}"
    lines = [f"Ship It? found {len(findings)} High or Critical violation(s) in {safe_text(pr_url or 'a pasted snippet', 300)}.", ""]
    for f in findings[:20]:
        where = f"{f.evidence[0].file}:{f.evidence[0].start_line}" if f.evidence else "location not available"
        lines.append(f"- {f.severity}: {f.asvs_id} at {safe_text(where, 200)}: {safe_text(f.explanation, 300)}")
    lines += ["", f"Full report: {link}", "", "This is a review aid. A person must confirm each finding."]
    msg = EmailMessage()
    msg["Subject"] = f"[Ship It?] {len(findings)} High/Critical violation(s)"
    msg["From"] = settings.alert_email_from or settings.smtp_user or "shipit@localhost"
    msg["To"] = ", ".join(a.strip() for a in settings.alert_email_to.split(",") if a.strip())
    msg.set_content("\n".join(lines))
    return msg


def send_alerts_for(deps, run_id: str) -> None:
    st = deps.settings
    if not (st.alert_email_to.strip() and st.smtp_host):
        return
    with deps.session_factory() as s:
        run = s.get(db.Run, run_id)
        if run is None or run.status != db.DONE:
            return
        data = {"id": run.id, "status": run.status, "mode": run.mode, "description": run.description,
                "target_level": run.target_level, "pr_url": run.pr_url, "head_sha": run.head_sha,
                "assumptions": list(run.assumptions or []), "derivation": run.derivation, "results": run.results,
                "context": run.context, "warnings": list(run.warnings or []), "error": run.error}
    findings = alert_findings(build_report(data))
    if not findings:
        return
    try:
        msg = build_message(st, run_id, data["pr_url"] or "", findings)
        factory = getattr(deps, "smtp_factory", None) or smtplib.SMTP
        with factory(st.smtp_host, st.smtp_port, timeout=15) as smtp:
            if st.smtp_starttls:
                smtp.starttls()
            if st.smtp_user:
                smtp.login(st.smtp_user, st.smtp_password.get_secret_value())
            smtp.send_message(msg)
        outcome, detail = "alert_sent", f"{len(findings)} finding(s)"
    except Exception as e:                                   # the password must never reach a log or an event
        log.warning("alert email for run %s failed: %s", run_id, type(e).__name__)
        outcome, detail = "alert_failed", type(e).__name__
    with deps.session_factory() as s:
        db.add_event(s, run_id, outcome, detail)
        s.commit()
