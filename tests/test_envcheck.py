import pytest

from securespec.service.envcheck import FAIL, OK, WARN, exit_code, inspect_env

GOOD_KEY = "AIza" + "x" * 35
GOOD = dict(environment="development", gemini_key=GOOD_KEY, service_key="s" * 24, webhook_secret="", allowed_repos="",
            database_url="postgresql+psycopg://u:pw@db/x", semgrep_binary="/opt/semgrep/bin/semgrep", daily_cap=10.0, run_cap=1.0)


def status(checks, name):
    return next(c.status for c in checks if c.name == name)


def run(**over):
    return inspect_env(**{**GOOD, **over})


def test_a_good_development_setup_has_no_failures_or_warnings():
    cs = run()
    assert exit_code(cs) == 0 and {c.status for c in cs} == {OK}


@pytest.mark.parametrize("key,expected", [("", FAIL), ("your-key-here", FAIL), ("changeme", FAIL), ("short", WARN)])
def test_gemini_key_states(key, expected):
    assert status(run(gemini_key=key), "GEMINI_API_KEY") == expected


def test_missing_service_key_is_a_warning_in_development_and_a_failure_in_production():
    assert status(run(service_key=""), "SERVICE_API_KEY") == WARN
    cs = run(service_key="", environment="production")
    assert status(cs, "SERVICE_API_KEY") == FAIL and exit_code(cs) == 1


def test_short_service_key_is_rejected_in_production():
    assert status(run(service_key="short", environment="production"), "SERVICE_API_KEY") == FAIL


def test_sqlite_is_refused_only_in_production():
    assert status(run(database_url="sqlite:///x.db"), "DATABASE_URL") == OK
    assert status(run(database_url="sqlite:///x.db", environment="production"), "DATABASE_URL") == FAIL


def test_missing_semgrep_warns_that_satisfied_is_impossible():
    cs = run(semgrep_binary=None)
    assert status(cs, "SEMGREP_BIN") == WARN
    assert "Satisfied" in next(c.note for c in cs if c.name == "SEMGREP_BIN")


def test_webhook_secret_without_allowed_repos_warns():
    assert status(run(webhook_secret="s" * 20), "GITHUB_WEBHOOK_SECRET") == WARN
    assert status(run(webhook_secret="s" * 20, allowed_repos="acme/shop"), "GITHUB_WEBHOOK_SECRET") == OK


def test_cost_caps_must_be_positive():
    assert status(run(daily_cap=0), "COST_CAPS") == WARN


def test_the_report_never_contains_a_secret_value():
    secret_key = "AIzaSECRETVALUE" + "q" * 30
    text = " ".join(f"{c.name} {c.note}" for c in run(gemini_key=secret_key, service_key="TOPSECRETSERVICEKEY123",
                                                       webhook_secret="WEBHOOKSECRETVALUE1", database_url="postgresql://u:hunter2@h/x"))
    for needle in ("SECRETVALUE", "TOPSECRET", "WEBHOOKSECRET", "hunter2"):
        assert needle not in text
