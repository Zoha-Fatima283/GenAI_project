"""Find a Semgrep that can really run. A `semgrep` on PATH that exists but cannot start or scan (common on native Windows, where
Semgrep is not supported) must make the tests skip, not fail: the engine already treats it as "static analysis did not run"."""
import functools
import os
import shutil


@functools.lru_cache(maxsize=1)
def usable_semgrep() -> str | None:
    binary = os.environ.get("SEMGREP_BIN") or shutil.which("semgrep")
    if not binary:
        return None
    from securespec.verify import semgrep_runner as sr
    # Probe with the very code path the tests use, so "usable" means exactly "run_semgrep works here".
    probe = sr.run_semgrep({"probe.py": "x = 1\n"}, binary=binary, timeout_s=120)
    return binary if probe.ran and probe.covered_files == ["probe.py"] else None
