import json
import stat
import sys
from pathlib import Path

import pytest
import yaml

from securespec.asvs_index import load_asvs  # noqa: F401  (import check)
from securespec.verify import semgrep_runner as sr
from tests.semgrep_helpers import usable_semgrep

SEMGREP = usable_semgrep()
posix_only = pytest.mark.skipif(sys.platform == "win32", reason="fake semgrep is a /bin/sh script")
needs_semgrep = pytest.mark.skipif(not SEMGREP, reason="Semgrep is not installed (set SEMGREP_BIN)")


def asvs_ids():
    return {json.loads(line)["asvs_id"] for line in open(Path(__file__).parent.parent / "data" / "asvs_tagged.jsonl")}


def all_rules():
    for f in sorted(sr.RULES_DIR.glob("*.yaml")):
        yield from yaml.safe_load(f.read_text())["rules"]


def test_every_rule_maps_to_real_asvs_requirements_with_a_cwe():
    ids = asvs_ids()
    seen = 0
    for r in all_rules():
        seen += 1
        meta = r["metadata"]
        assert meta["asvs"] and all(a in ids for a in meta["asvs"]), r["id"]
        assert meta["cwe"].startswith("CWE-"), r["id"]
        assert r["id"].startswith("shipit-") and r["severity"] in ("ERROR", "WARNING")
    assert seen >= 19


def test_every_rule_has_positive_and_negative_fixture_lines():
    fixtures = "\n".join(p.read_text() for p in sr.RULES_DIR.glob("*.py"))
    for r in all_rules():
        assert f"# ruleid: {r['id']}" in fixtures and f"# ok: {r['id']}" in fixtures, r["id"]


def test_missing_binary_means_not_run_never_clean(tmp_path):
    a = sr.run_semgrep({"a.py": "x = 1"}, binary=str(tmp_path / "nope"))
    assert not a.ran and a.error
    assert not a.for_requirement("v5.0.0-1.2.4").ran


@posix_only
def test_non_python_and_path_escape_files_are_not_scanned(tmp_path):
    fake = tmp_path / "semgrep"
    fake.write_text("#!/bin/sh\nexit 3\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    a = sr.run_semgrep({"notes.txt": "x", "../evil.py": "x = 1"}, binary=str(fake))
    assert a.ran and a.covered_files == []                           # nothing eligible: nothing claimed
    b = sr.run_semgrep({"a.py": "x = 1"}, binary=str(fake))
    assert not b.ran and "exit code 3" in b.error


@posix_only
def test_crash_and_timeout_are_reported_as_not_run(tmp_path):
    slow = tmp_path / "semgrep"
    slow.write_text("#!/bin/sh\nsleep 5\n")
    slow.chmod(slow.stat().st_mode | stat.S_IEXEC)
    a = sr.run_semgrep({"a.py": "x = 1"}, binary=str(slow), timeout_s=0.3)
    assert not a.ran and "timed out" in a.error


def test_parse_output_coverage_and_mapping():
    data = {"paths": {"scanned": ["a.py", "b.py", "ghost.py"]},
            "errors": [{"path": "b.py", "level": "error"}],
            "results": [{"check_id": "x.y.shipit-sql-string-building", "path": "a.py", "start": {"line": 2}, "end": {"line": 2},
                         "extra": {"message": "m", "severity": "ERROR", "metadata": {"asvs": ["v5.0.0-1.2.4"], "cwe": "CWE-89"}}},
                        {"broken": True}]}
    a = sr.parse_output(data, {"a.py", "b.py"})
    assert a.covered_files == ["a.py"] and a.error                   # b.py failed, ghost.py was never ours
    f = a.for_requirement("v5.0.0-1.2.4").findings
    assert len(f) == 1 and f[0].rule_id == "shipit-sql-string-building" and f[0].severity == "High" and f[0].cwe == "CWE-89"
    assert a.for_requirement("v5.0.0-8.2.1").findings == []


@needs_semgrep
def test_real_semgrep_finds_sql_injection_and_covers_the_file():
    code = "def q(db, n):\n    db.execute(f\"SELECT {n}\")\n"
    a = sr.run_semgrep({"snippet.py": code}, binary=SEMGREP)
    assert a.ran and a.covered_files == ["snippet.py"]
    f = a.for_requirement("v5.0.0-1.2.4").findings
    assert [(x.file, x.start_line) for x in f] == [("snippet.py", 2)]


@needs_semgrep
def test_real_semgrep_clean_code_has_no_findings_but_is_covered():
    a = sr.run_semgrep({"snippet.py": "def q(db, n):\n    db.execute('SELECT %s', (n,))\n"}, binary=SEMGREP)
    assert a.ran and a.covered_files == ["snippet.py"] and a.findings == []


@needs_semgrep
def test_analyse_context_only_sends_python_files_the_parser_accepted():
    from securespec.context import ChangedFile, DictSource, build_context
    ctx = build_context(DictSource({"ok.py": "x = 1\n", "bad.py": "def (:\n"}), [ChangedFile(path="ok.py"), ChangedFile(path="bad.py")])
    a = sr.analyse_context(ctx, binary=SEMGREP)
    assert a.ran and a.covered_files == ["ok.py"]                 # the unparseable file is NOT claimed as covered


def test_analyse_context_never_raises():
    class Boom:
        class bundle:
            analysed = ["a.py"]
        def _text(self, p): raise RuntimeError("secret-token-123")
    a = sr.analyse_context(Boom())
    assert not a.ran and "secret-token-123" not in (a.error or "")


def test_child_env_keeps_windows_system_vars_but_never_secrets():
    env = sr.child_env("/tmp/x", {"PATH": "p", "SystemRoot": r"C:\Windows", "COMSPEC": "cmd.exe",
                                  "GEMINI_API_KEY": "secret", "GITHUB_TOKEN": "t", "DATABASE_URL": "u"})
    assert env["SYSTEMROOT"] == r"C:\Windows" and env["COMSPEC"] == "cmd.exe" and env["PATH"] == "p"
    assert env["HOME"] == env["USERPROFILE"] == env["TEMP"] == "/tmp/x"
    assert not any(k in env for k in ("GEMINI_API_KEY", "GITHUB_TOKEN", "DATABASE_URL"))


def test_windows_style_paths_from_semgrep_still_count_as_covered_and_match_findings():
    data = {"paths": {"scanned": ["app\\main.py", "app\\other.py"]}, "errors": [{"path": "app\\other.py", "level": "error"}],
            "results": [{"check_id": "x.y.shipit-sql-string-building", "path": "app\\main.py", "start": {"line": 2}, "end": {"line": 2},
                         "extra": {"message": "m", "severity": "ERROR", "metadata": {"asvs": ["v5.0.0-1.2.4"]}}}]}
    a = sr.parse_output(data, {"app/main.py", "app/other.py"})
    assert a.covered_files == ["app/main.py"]                       # the errored file stays uncovered
    assert [f.file for f in a.findings] == ["app/main.py"]
