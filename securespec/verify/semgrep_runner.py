"""Run Semgrep once per run on the files that were analysed, and turn the output into typed findings.

Security notes
- Semgrep runs in its own virtualenv (SEMGREP_BIN), only with OUR rules (--config <dir>), with metrics, version check and
  the network off. Rules and target files are written to a fresh temporary directory that is deleted afterwards.
- The target code is hostile: Semgrep only parses it. A hard timeout, a per-file size cap and a memory cap bound the run.
- 'ran=False' or a file missing from `covered_files` means UNKNOWN, never 'clean'. The decision code relies on that.
- Coverage means "the file was handed to Semgrep and Semgrep listed it as scanned". Semgrep does NOT report syntax it cannot
  parse (verified: a file with a syntax error is still listed as scanned, with no error), so we only hand it files Python's
  own parser accepted (bundle.analysed). A clean Semgrep result is therefore weak evidence, and decide() never uses it
  alone: Satisfied also needs validated positive evidence from the code and an independent verifier.
- Semgrep's own 'lines' field is ignored (it needs a login); evidence is always re-read from the analysed code.
"""
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel, Field

from securespec.context.tools import PathError, norm_path
from securespec.verify.types import StaticFinding, StaticResult

log = logging.getLogger(__name__)
RULES_DIR = Path(__file__).parent / "rules"
SEV = {"ERROR": "High", "WARNING": "Medium", "INFO": "Low"}
MAX_TARGET_BYTES = 200_000
MAX_FINDINGS = 200


class RawFinding(StaticFinding):
    asvs: list[str] = Field(default_factory=list)


class StaticAnalysis(BaseModel):
    ran: bool = False
    covered_files: list[str] = Field(default_factory=list)
    findings: list[RawFinding] = Field(default_factory=list)
    error: str | None = None

    def for_requirement(self, asvs_id: str) -> StaticResult:
        return StaticResult(ran=self.ran, covered_files=list(self.covered_files), error=self.error,
                            findings=[StaticFinding(**f.model_dump(exclude={"asvs"})) for f in self.findings if asvs_id in f.asvs])


def semgrep_binary() -> str | None:
    return os.environ.get("SEMGREP_BIN") or shutil.which("semgrep")


# Windows needs these system variables or its networking layer cannot start (Winsock error 10106 -> "socketpair" crash in Semgrep).
# They are not secrets. Everything else (API keys, tokens) is deliberately NOT passed to the child process.
_WINDOWS_SYSTEM_VARS = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "OS")


def child_env(tmp: str, environ: dict[str, str] | None = None) -> dict[str, str]:
    src = os.environ if environ is None else environ
    env = {"PATH": src.get("PATH", ""), "HOME": tmp, "SEMGREP_SEND_METRICS": "off",
           "SEMGREP_ENABLE_VERSION_CHECK": "0", "LANG": "C.UTF-8", "PYTHONUTF8": "1"}
    for name in _WINDOWS_SYSTEM_VARS:
        upper = {k.upper(): v for k, v in src.items()}
        if name in upper:
            env[name] = upper[name]
    env.update({"USERPROFILE": tmp, "TEMP": tmp, "TMP": tmp, "APPDATA": tmp, "LOCALAPPDATA": tmp})
    return env


def unavailable(why: str) -> StaticAnalysis:
    return StaticAnalysis(ran=False, error=why)


def run_semgrep(files: dict[str, str], *, binary: str | None = None, rules_dir: Path = RULES_DIR,
                timeout_s: float = 60.0) -> StaticAnalysis:
    binary = binary or semgrep_binary()
    if not binary or not Path(binary).exists():
        return unavailable("Semgrep is not installed")
    with tempfile.TemporaryDirectory(prefix="shipit-semgrep-") as tmp:
        root = Path(tmp) / "target"
        root.mkdir()
        written: list[str] = []
        for name, text in files.items():
            try:
                rel = norm_path(name)
            except PathError:
                continue
            if not rel.endswith(".py"):
                continue
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8", errors="replace")
            written.append(rel)
        if not written:
            return StaticAnalysis(ran=True, covered_files=[])
        (root / ".semgrepignore").write_text("")                      # scan everything we wrote, including tests/ dirs
        out = Path(tmp) / "out.json"
        cmd = [binary, "--json", "-o", str(out), "--quiet", "--metrics=off", "--disable-version-check", "--no-git-ignore",
               "--no-rewrite-rule-ids", "--max-target-bytes", str(MAX_TARGET_BYTES), "--timeout", "10",
               "--max-memory", "1500", "--config", str(rules_dir), "."]
        env = child_env(tmp)
        try:
            proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout_s, check=False)
        except subprocess.TimeoutExpired:
            return unavailable("Semgrep timed out")
        except OSError as e:
            return unavailable(f"Semgrep could not be started ({type(e).__name__})")
        if proc.returncode not in (0, 1) or not out.exists():
            log.warning("semgrep exited with %s: %s", proc.returncode, proc.stderr[-300:])
            return unavailable(f"Semgrep failed (exit code {proc.returncode})")
        try:
            data = json.loads(out.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return unavailable("Semgrep output could not be read")
    return parse_output(data, set(written))


def _posix(path) -> str:
    """Semgrep on Windows reports 'app\\main.py'; every path we hold is 'app/main.py'. Without this, nothing in a folder counts as covered."""
    return str(path).replace("\\", "/")


def parse_output(data: dict, expected: set[str]) -> StaticAnalysis:
    """Coverage = files Semgrep says it scanned. Anything it skipped, or errored on, is simply not covered."""
    scanned = {q for q in (_posix(p) for p in (data.get("paths") or {}).get("scanned", [])) if q in expected}
    errors = data.get("errors") or []
    failed = {_posix(e.get("path")) for e in errors if isinstance(e, dict) and e.get("level") == "error"}
    covered = sorted(scanned - failed)
    findings: list[RawFinding] = []
    for r in (data.get("results") or [])[:MAX_FINDINGS]:
        try:
            extra, meta = r["extra"], r["extra"].get("metadata") or {}
            asvs = meta.get("asvs") or []
            findings.append(RawFinding(
                rule_id=str(r["check_id"]).rsplit(".", 1)[-1], file=_posix(r["path"]), start_line=int(r["start"]["line"]),
                end_line=int(r["end"]["line"]), message=str(extra.get("message", ""))[:500],
                severity=SEV.get(str(extra.get("severity")), "Medium"), cwe=(str(meta["cwe"]) if meta.get("cwe") else None),
                asvs=[str(a) for a in asvs if isinstance(a, str)]))
        except (KeyError, TypeError, ValueError):
            continue
    note = None
    if errors:
        note = f"Semgrep reported {len(errors)} problem(s); affected files are treated as not covered"
    return StaticAnalysis(ran=True, covered_files=covered, findings=findings, error=note)


def analyse_context(ctx, binary: str | None = None, timeout_s: float = 60.0) -> StaticAnalysis:
    """Run Semgrep on exactly the files the context analysed. Never raises."""
    try:
        files = {p: (ctx._text(p) or "") for p in ctx.bundle.analysed}
        return run_semgrep(files, binary=binary, timeout_s=timeout_s)
    except Exception as e:                                        # a tool failure must never fail the run
        log.warning("semgrep step failed: %r", e)
        return unavailable(f"Semgrep step failed ({type(e).__name__})")
