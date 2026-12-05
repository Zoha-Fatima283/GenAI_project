"""Ship It? - Streamlit interface.   Run:  streamlit run securespec/ui/app.py

Flow: form (with the privacy notice) -> derivation -> developer confirms the requirements -> verification -> report.
The API is the source of truth for the state of a run, so a page refresh resumes the right screen.
SECURITY: every string written by a model is shown with st.text / st.code (plain text), never as Markdown or HTML.
The only HTML on the page comes from securespec/ui/theme.py, which escapes everything it is given.
"""
import json
import os
import sys
import time
from pathlib import Path

import streamlit as st

# `streamlit run securespec/ui/app.py` puts only this file's folder on sys.path, not the repository root, so the package
# import below failed with ModuleNotFoundError on a real launch (the tests did not show it because pytest adds the root).
_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from securespec.ui import render, theme  # noqa: E402
from securespec.ui.client import ApiClient, ApiError  # noqa: E402

POLL_SECONDS = float(os.environ.get("SHIPIT_POLL_SECONDS", "1.5"))
MAX_WAIT_SECONDS = 900


def api() -> ApiClient:
    if "_api" not in st.session_state:
        st.session_state["_api"] = ApiClient.from_env()
    return st.session_state["_api"]


def reset() -> None:
    for k in [k for k in st.session_state if k not in ("_api", "privacy_ok", "page")]:
        del st.session_state[k]


def fail(e: ApiError) -> None:
    st.error(render.plain_md(e.message))


# ------------------------------------------------------------------ screens
def stage(step: int, title: str, hint: str = "") -> None:
    """Step indicator, page title and one muted line of help. All three are constants of this file, never model or user text."""
    st.markdown(theme.steps(step), unsafe_allow_html=True)
    st.header(title)
    if hint:
        st.caption(hint)


def form() -> None:
    stage(1, "New analysis", "Describe a feature and add its code. Ship It? lists the ASVS security requirements that apply, "
                             "you confirm them, and each one is checked against the code.")
    with st.container(key="si_privacy"):
        st.subheader("Before you start")
        st.info(render.PRIVACY_NOTICE)
        ok = st.checkbox("I understand and accept this", key="privacy_ok")
    with st.container(key="si_describe"):
        st.subheader("1. Describe the feature")
        description = st.text_area("What does the feature do? (plain language)", max_chars=5000, height=120,
                                   placeholder="An endpoint that returns an invoice by its ID to the logged-in user",
                                   help="Say what the feature does and who may use it. Specific descriptions give better requirements.")
    with st.container(key="si_code"):
        st.subheader("2. Add the code")
        mode = st.radio("Code to check", ["Paste a Python/FastAPI file", "GitHub pull request URL"], horizontal=True)
        code = pr_url = None
        if mode.startswith("Paste"):
            code = st.text_area("Python code (one file, up to 200 lines)", height=300)
        else:
            pr_url = st.text_input("Pull request URL", placeholder="https://github.com/owner/repo/pull/12")
    with st.container(key="si_options"):
        st.subheader("3. Options")
        level = st.selectbox("ASVS level to verify against", [1, 2, 3], help="Level 1 is the default.")
        post_review = st.checkbox("Post the result as a comment on the pull request", disabled=mode.startswith("Paste"),
                                  help="One comment-only review. It cannot approve or block the merge.")
        raw = st.text_area("Assumptions (one per line, optional)", height=80,
                           help="Example: authentication is enforced by an API gateway. Assumptions are shown in the "
                                "report but are never treated as evidence and never turn a requirement into Satisfied.")
    if not ok:
        st.caption("Accept the privacy notice above to enable the button.")
    if st.button("Derive requirements", type="primary", disabled=not ok):
        try:
            assumptions = render.split_assumptions(raw)
            run_id = api().create_run(description.strip(), (code or "").strip("\n") or None, (pr_url or "").strip() or None,
                                      level, assumptions, post_review and not mode.startswith("Paste"))
        except (ApiError, ValueError) as e:
            st.error(render.plain_md(e.message if isinstance(e, ApiError) else str(e)))
            return
        st.session_state.update(run_id=run_id, wait_started=time.time())
        st.rerun()


def waiting(run: dict) -> None:
    stage(3 if run["status"] == "verifying" else 1, "Working", "This page updates by itself. You can close it and come back to the same run.")
    with st.container(key="si_working"):
        st.subheader(render.progress_text(run["status"]) + " ...")
        st.text(f"Run {run['id'][:8]}")
    if time.time() - st.session_state.get("wait_started", time.time()) > MAX_WAIT_SECONDS:
        st.error("This is taking longer than expected. Check the service logs.")
        return
    time.sleep(POLL_SECONDS)
    st.rerun()


def review(run: dict) -> None:
    stage(2, "Confirm the requirements to verify",
          "Only the requirements you tick are verified, at most 12 per run. Mandatory ones are ticked for you; "
          "use Demote, Promote or Remove if the list is not right.")
    for w in run.get("warnings", []):
        st.warning(render.plain_md(w))
    d = run["derivation"]
    if d.get("capabilities"):
        st.caption("Detected capabilities: " + render.plain_md(", ".join(d["capabilities"])))
    groups = render.requirement_groups(d)
    ids = []
    for cls, tag, hint in (("Mandatory", "man", "Applies to this feature. Ticked by default."),
                           ("Recommended", "rec", "Useful, but optional. Tick to verify it too.")):
        st.subheader(f"{cls} ({len(groups[cls])})")
        st.caption(hint)
        if not groups[cls]:
            st.caption("None.")
        for item in groups[cls]:
            r, rid = item["requirement"], item["requirement"]["asvs_id"]
            ids.append(rid)
            with st.container(key=f"rq_{tag}_{rid}"):
                cols = st.columns([0.05, 0.75, 0.20])
                cols[0].checkbox("verify", key=f"sel_{rid}", value=item["confirmed"] or cls == "Mandatory",
                                 label_visibility="collapsed")
                with cols[1]:
                    with st.container(key=f"id_{rid}"):
                        st.text(f"{rid}  ·  level {r['level']}")
                    st.text(r["text"])
                    with st.container(key=f"mu_{rid}"):
                        st.text(f"Why: {item['reason']}" + (f"\nTriggered by: \"{item['trigger_phrase']}\"" if item["trigger_phrase"] else ""))
                with cols[2]:
                    action = "demote" if cls == "Mandatory" else "promote"
                    if st.button(action.capitalize(), key=f"{action}_{rid}"):
                        _edit(run["id"], action, rid)
                    if st.button("Remove", key=f"remove_{rid}"):
                        _edit(run["id"], "remove", rid)
    with st.expander(f"Not applicable or process-only ({len(groups['Not applicable'])}): listed, never verified"):
        for item in groups["Not applicable"]:
            st.text(f"{item['requirement']['asvs_id']}: {item['reason']}")
    chosen = [i for i in ids if st.session_state.get(f"sel_{i}")]
    with st.container(key="si_confirmbar"):
        left, right = st.columns([3, 1])
        left.markdown(f"**{len(chosen)}** of {len(ids)} requirements selected (maximum 12)")
        if len(chosen) > 12:
            left.caption("Untick some requirements: at most 12 can be verified in one run.")
        confirm = right.button("Confirm and verify", type="primary", disabled=not chosen or len(chosen) > 12)
    if confirm:
        try:
            api().confirm(run["id"], chosen)
        except ApiError as e:
            fail(e)
            return
        st.session_state["wait_started"] = time.time()
        st.rerun()


def _edit(run_id: str, action: str, asvs_id: str) -> None:
    try:
        api().edit(run_id, action, asvs_id)
    except ApiError as e:
        fail(e)
        return
    st.session_state.pop(f"sel_{asvs_id}", None)
    st.rerun()


def _feedback_buttons(run_id: str, asvs_id: str) -> None:
    cols = st.columns([1, 1, 1, 5])
    for col, (label, text) in zip(cols, [("useful", "👍 Useful"), ("wrong", "👎 Wrong"), ("unclear", "❓ Unclear")], strict=False):
        if col.button(text, key=f"fb_{label}_{asvs_id}"):
            try:
                api().feedback(run_id, asvs_id, label)
                st.toast("Thanks, feedback saved")
            except ApiError as e:
                fail(e)


def dashboard() -> None:
    st.header("Dashboard")
    st.caption("Totals across all analyses on this service.")
    try:
        stats, runs = api().stats(), api().list_runs()
    except ApiError as e:
        fail(e)
        return
    verdicts, fb = stats["verdicts"], stats["feedback"]
    findings, judged, useful = sum(verdicts.values()), sum(fb.values()), fb.get("useful", 0)
    finished = stats["by_status"].get("done", 0)
    one, two, three = st.columns(3)
    one.markdown(theme.stat_card("Analyses", stats["runs"], "runs", f"{finished} finished", "grey", render.share(finished, stats["runs"])),
                 unsafe_allow_html=True)
    two.markdown(theme.stat_card("Findings", findings, "requirements", f"{verdicts.get('Violated', 0)} violated", "mint",
                                 render.share(verdicts.get("Satisfied", 0), findings)), unsafe_allow_html=True)
    three.markdown(theme.stat_card("Marked useful", f"{useful}/{judged}" if judged else "none yet", "", "from developer feedback", "blue",
                                   render.share(useful, judged)), unsafe_allow_html=True)
    left, right = st.columns([2, 1])
    with left, st.container(border=True, key="si_activity"):
        st.markdown("**Analyses per day**")
        per_day = render.runs_per_day(runs)
        if per_day:
            st.area_chart({k[5:]: v for k, v in per_day.items()}, color=theme.ACCENT, height=210)      # "11-28", not the year
        else:
            st.caption("No analyses yet.")
    right.markdown(theme.panel("Verdicts", theme.donut(verdicts, "findings")), unsafe_allow_html=True)
    st.subheader("Feedback by requirement")
    if stats["feedback_by_requirement"]:
        st.table(stats["feedback_by_requirement"])
    else:
        st.caption("No feedback yet. Use the buttons on a finding.")
    st.subheader("Recent runs")
    for r in runs:
        with st.container(border=True, key=f"si_run_{r['id']}"):
            left, right = st.columns([5, 1])
            left.text(f"{r['created_at'][:16].replace('T', ' ')}  {r['status']}  {r['mode']}  {r['counts']}  {r['description']}")
            if right.button("Open", key=f"open_{r['id']}"):
                st.session_state["run_id"] = r["id"]
                st.session_state["page"] = "Analyse"
                st.rerun()


def report(run: dict) -> None:
    try:
        rep = api().report(run["id"])
    except ApiError as e:
        fail(e)
        return
    stage(4, "Report", "One card per verdict, then one section per requirement. Open a finding to see why and which lines.")
    if rep.get("error"):
        st.error("The run failed: " + render.plain_md(rep["error"]))
    for w in rep["warnings"]:
        st.warning(render.plain_md(w))
    c = rep["counts"]
    total = sum(c.values())
    a, b, s = st.columns(3)
    a.markdown(theme.stat_card("Violated", c.get("Violated", 0), "findings", "fix before shipping", "red", render.share(c.get("Violated", 0), total)),
               unsafe_allow_html=True)
    b.markdown(theme.stat_card("Insufficient Evidence", c.get("Insufficient Evidence", 0), "findings", "a person must check", "amber",
                               render.share(c.get("Insufficient Evidence", 0), total)), unsafe_allow_html=True)
    s.markdown(theme.stat_card("Satisfied", c.get("Satisfied", 0), "findings", "evidence found, not a guarantee", "mint",
                               render.share(c.get("Satisfied", 0), total)), unsafe_allow_html=True)
    st.info("Not a penetration test. Satisfied is not a guarantee; Insufficient Evidence needs a human.")
    if rep["assumptions"]:
        with st.expander(f"Developer assumptions ({len(rep['assumptions'])}): never evidence"):
            for x in rep["assumptions"]:
                st.text("- " + x)
    if rep["findings"]:
        st.subheader(f"Findings ({len(rep['findings'])})")
    for f in rep["findings"]:
        sev = f" · {f['severity']}" if f.get("severity") else ""
        with st.expander(f"{render.verdict_label(f['verdict'])} · {f['asvs_id']}{sev}", expanded=f["verdict"] == "Violated"):
            st.caption("Requirement")
            st.text(f["requirement_text"])
            if f["explanation"]:
                st.caption("Explanation")
                st.text(f["explanation"])
            if f["evidence"]:
                st.caption("Evidence")
            for e in f["evidence"]:
                st.caption(f"{render.plain_md(e['file'])} lines {e['start_line']}-{e['end_line']}")
                st.code(render.numbered(e["quoted_code"], e["start_line"]), language=None)
            if f["missing_context"]:
                st.caption("Missing context (a person should check)")
                for m in f["missing_context"]:
                    st.text("- " + m)
            if f.get("suggested_fix"):
                st.caption("Suggested fix (unverified)")
                st.text(f["suggested_fix"])
            with st.container(key=f"mu_basis_{f['asvs_id']}"):
                st.text(f"Basis: {f['source']}" + (f" | {f['cwe']}" if f.get("cwe") else "") +
                        (f" | flags: {', '.join(f['flags'])}" if f["flags"] else ""))
            st.caption("Was this finding useful?")
            _feedback_buttons(run["id"], f["asvs_id"])
    cx = rep["context"]
    with st.expander("What was analysed"):
        st.text("Files analysed: " + (", ".join(cx["files_analysed"]) or "none"))
        for x in cx["files_not_analysed"]:
            st.text("NOT analysed (never counted as Satisfied): " + x)
        for x in cx["unresolved"]:
            st.text("Could not read: " + x)
        st.text(f"Context files read: {len(cx['files_read'])}; searches: {cx['searches']}")
    if rep["not_verified"]:
        with st.expander(f"Not verified ({len(rep['not_verified'])})"):
            for n in rep["not_verified"]:
                st.text(f"{n['asvs_id']} ({n['requirement_class']}): {n['reason']}")
    st.subheader("Export and next steps")
    d1, d2, _spacer = st.columns([1, 1, 2])
    d1.download_button("Download report (Markdown)", api().report_markdown(run["id"]), file_name="shipit-report.md",
                       mime="text/markdown")
    d2.download_button("Download report (JSON)", json.dumps(rep, indent=2), file_name="shipit-report.json",
                       mime="application/json")
    left, right, _more = st.columns([1, 1, 2])
    if left.button("New analysis"):
        reset()
        st.rerun()
    if right.button("Delete this run and its data"):
        try:
            api().delete_run(run["id"])
        except ApiError as e:
            fail(e)
            return
        reset()
        st.rerun()


def main() -> None:
    st.set_page_config(page_title="Ship It?", page_icon="🛡️", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(theme.CSS, unsafe_allow_html=True)
    online = api().health()
    st.markdown(theme.top_bar("Ship It?", "Which security requirements does this feature need, and does the code meet them?", online),
                unsafe_allow_html=True)
    if not online:
        st.error("The analysis service is not reachable.")
        return
    page = st.radio("Page", ["Analyse", "Dashboard"], key="page", horizontal=True, label_visibility="collapsed")
    if page == "Dashboard":
        dashboard()
        return
    if "run_id" not in st.session_state and st.query_params.get("run"):
        st.session_state["run_id"] = str(st.query_params["run"])[:36]            # deep link from a pull-request review
    run_id = st.session_state.get("run_id")
    if not run_id:
        form()
        return
    try:
        run = api().get_run(run_id)
    except ApiError as e:
        fail(e)
        if e.status == 404:
            reset()
        return
    info, action = st.columns([5, 1])
    info.text(f"Run {run_id[:8]}")
    if action.button("New analysis", key="new_analysis_top"):
        reset()
        st.rerun()
    status = run["status"]
    if status in render.IN_PROGRESS:
        waiting(run)
    elif status == "awaiting_confirmation":
        review(run)
    else:
        report(run)


main()
