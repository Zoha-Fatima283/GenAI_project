"""RepoContext: what the verification agent and the evidence validator read through.

All tools are read-only. Each call is recorded in bundle.searched, so every report can list
the files read and the places searched. Tools raise ToolError for bad input or exhausted
budgets; the agent loop should pass the message back to the model as the tool result.
"""
import copy
import posixpath
import threading
from collections.abc import Callable
from typing import Any

from securespec.context.code_search import CodeIndex
from securespec.context.models import ContextBundle, FileRead, SearchRecord
from securespec.context.repo_index import RepoIndex
from securespec.context.sources import FileSource, PathError, norm_path
from securespec.textlines import split_lines

AGENT_READ_BUDGET = 20_000      # characters the agent may pull in through get_file / get_slice / resolve_dependency
MAX_SLICE_LINES = 200
MAX_FILE_CHARS = 20_000
MAX_LOG = 500
_TEXT_EXT = {".py", ".toml", ".ini", ".cfg", ".yaml", ".yml", ".json", ".txt", ".md", ".rst"}
_ALLOWED_NAMES = {".env.example", ".env.sample", ".env.template", "dockerfile"}
_SECRET_EXT = (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore")
_SECRET_PREFIX = ("id_rsa", "id_ed25519", "id_ecdsa", "credentials")


class ToolError(ValueError):
    pass


def is_readable_path(path: str) -> bool:
    """The model never receives credentials: key files, real .env files and VCS internals are blocked."""
    parts = path.lower().split("/")
    name = parts[-1]
    if any(p.startswith(".git") for p in parts) or name.endswith(_SECRET_EXT) or name.startswith(_SECRET_PREFIX):
        return False
    if name in _ALLOWED_NAMES:
        return True
    if name.startswith(".env"):
        return False
    return posixpath.splitext(name)[1] in _TEXT_EXT


def number_lines(lines: list[str], start: int = 1) -> str:
    return "\n".join(f"{n:>4}| {t}" for n, t in enumerate(lines, start=start))


class RepoContext:
    def __init__(self, bundle: ContextBundle, index: RepoIndex, source: FileSource, *,
                 embedder=None, cache_dir=None,
                 semgrep_hook: Callable[[str], list[dict]] | None = None,
                 read_budget: int = AGENT_READ_BUDGET):
        self.bundle = bundle
        self.index = index
        self.source = source
        self.semgrep_hook = semgrep_hook
        self.static: Any = None                      # securespec.verify StaticAnalysis, set once per run (None = not run)
        self._embedder, self._cache_dir = embedder, cache_dir
        self._read_budget = read_budget
        self._budget_left = read_budget
        self._shared = {"code_index": None, "lock": threading.Lock()}     # shared by forks

    def fork(self) -> "RepoContext":
        """A view for ONE requirement: same bundle, index and search index (so every read and search is
        still recorded in bundle.searched), but its own read budget, so parallel requirements do not
        spend each other's budget."""
        other = copy.copy(self)
        other._budget_left = self._read_budget
        return other

    # ------------------------------------------------------------ internals
    def _log(self, action: str, target: str, outcome: str) -> None:
        if len(self.bundle.searched) < MAX_LOG:
            self.bundle.searched.append(SearchRecord(action=action, target=target, outcome=outcome))

    def _text(self, path: str) -> str | None:
        t = self.index.texts.get(path)
        return t if t is not None else self.source.read(path)

    def _checked_path(self, path: str) -> str:
        try:
            p = norm_path(path)
        except PathError as e:
            raise ToolError(str(e))
        if not is_readable_path(p):
            raise ToolError(f"{p} cannot be read: only source and plain configuration files are available")
        return p

    def _spend(self, n_chars: int) -> None:
        if n_chars > self._budget_left:
            raise ToolError("read budget for this requirement is used up; decide from what was already read "
                            "and list the missing context")
        self._budget_left -= n_chars

    def _numbered_symbol(self, file: str, start: int, end: int, cap: int = 120) -> str:
        lines = split_lines(self._text(file) or "")[start - 1:end]
        return number_lines(lines[:cap], start)

    def missing_context(self) -> list[str]:
        """One line per place the retriever could not read, ready for VerificationResult.missing_context.
        Files skipped by the Table 14 limits (bundle.not_analysed) can also hold the deciding control."""
        return [u.describe() for u in self.bundle.unresolved]

    # ------------------------------------------------------------ for the evidence validator (not budgeted, not logged)
    def read_lines(self, path: str, start: int, end: int) -> str | None:
        """Raw text of lines start..end (1-based, inclusive), or None if the file or range is not there."""
        try:
            p = norm_path(path)
        except PathError:
            return None
        text = self._text(p)
        if text is None or start < 1 or end < start:
            return None
        lines = split_lines(text)
        if end > len(lines):
            return None
        return "\n".join(lines[start - 1:end])

    def render_code(self) -> str:
        """Changed files in full, then the retrieved context items, with real line numbers.
        Pass this to the model as delimited data, never as instructions."""
        out: list[str] = []
        for p in self.bundle.analysed:
            out.append(f"### CHANGED FILE {p}")
            out.append(number_lines(split_lines(self._text(p) or "")))
        for it in self.bundle.items:
            out.append(f"### CONTEXT {it.file}:{it.start_line}-{it.end_line} {it.symbol} "
                       f"[{it.kind}, depth {it.depth}] ({it.reason})")
            out.append(self._numbered_symbol(it.file, it.start_line, it.end_line, cap=10_000))
        return "\n".join(out)

    # ------------------------------------------------------------ agent tools (Table 7)
    def get_file(self, path: str) -> str:
        p = self._checked_path(path)
        text = self._text(p)
        if text is None:
            self._log("get_file", p, "not found")
            raise ToolError(f"{p} was not found at this commit")
        if len(text) > MAX_FILE_CHARS:
            self._log("get_file", p, f"refused: {len(text)} characters, use get_slice")
            raise ToolError(f"{p} has {len(text)} characters; read it with get_slice (at most {MAX_SLICE_LINES} lines)")
        self._spend(len(text))
        lines = split_lines(text)
        self._log("get_file", p, f"read {len(lines)} lines")
        self.bundle.files_read.append(FileRead(path=p, reason="agent:get_file", lines=len(lines), bytes_sent=len(text),
                                               start_line=1, end_line=len(lines)))
        return number_lines(lines)

    def get_slice(self, path: str, start_line: int, end_line: int) -> str:
        p = self._checked_path(path)
        if not (isinstance(start_line, int) and isinstance(end_line, int)) or start_line < 1 or end_line < start_line:
            raise ToolError("start_line must be >= 1 and end_line >= start_line")
        if end_line - start_line + 1 > MAX_SLICE_LINES:
            raise ToolError(f"at most {MAX_SLICE_LINES} lines per slice")
        text = self._text(p)
        if text is None:
            self._log("get_slice", f"{p}:{start_line}-{end_line}", "not found")
            raise ToolError(f"{p} was not found at this commit")
        lines = split_lines(text)
        if start_line > len(lines):
            raise ToolError(f"{p} has only {len(lines)} lines")
        chunk = lines[start_line - 1:end_line]
        self._spend(sum(len(x) + 1 for x in chunk))
        self._log("get_slice", f"{p}:{start_line}-{start_line + len(chunk) - 1}", f"read {len(chunk)} lines")
        self.bundle.files_read.append(FileRead(path=p, reason=f"agent:get_slice {start_line}-{start_line + len(chunk) - 1}",
                                               lines=len(chunk), bytes_sent=sum(len(x) + 1 for x in chunk),
                                               start_line=start_line, end_line=start_line + len(chunk) - 1))
        return number_lines(chunk, start_line)

    def list_routes(self, file: str | None = None) -> list[dict[str, Any]]:
        """AST facts about FastAPI routes (parameters, Depends, inherited router-level dependencies)."""
        if file is None:
            routes = self.bundle.routes
        else:
            try:
                routes = self.index.routes_in(norm_path(file))
            except PathError as e:
                raise ToolError(str(e))
        self._log("list_routes", file or "<changed files>", f"{len(routes)} route(s)")
        return [r.model_dump() for r in routes]

    def resolve_dependency(self, name: str, from_file: str | None = None) -> dict[str, Any]:
        """Find where a Depends() callable (or any name) is defined and return its source.
        `from_file` should be the `file` of the DependencyRef (the file in which the expression is written).
        Without it every definition with that name is returned."""
        if not name or not isinstance(name, str):
            raise ToolError("name is required")
        note = ""
        if from_file:
            try:
                from_file = norm_path(from_file)
            except PathError as e:
                raise ToolError(str(e))
            res = self.index.resolve_name(from_file, name)
            if res.status == "repo" and res.file and res.qualname:
                targets = [(res.file, self.index.modules[res.file].defs[res.qualname])]
            elif res.status == "unknown":
                # Not visible from this file (for example the route only uses an Annotated alias).
                # Match by name across the repository and say so. External packages and missing
                # repository modules do NOT fall back: they stay unresolved.
                targets = self.index.definitions(name, limit=5)
                note = f"'{name}' is not imported in {from_file}; matched by name elsewhere in the repository"
            else:
                self._log("resolve_dependency", f"{name} from {from_file}", f"{res.status}: {res.note}")
                return {"name": name, "status": res.status, "note": res.note, "definitions": []}
        else:
            targets = self.index.definitions(name, limit=5)
        defs = []
        for f, d in targets:
            src = self._numbered_symbol(f, d.start, d.end)
            self._spend(len(src))
            self.bundle.files_read.append(FileRead(path=f, reason=f"agent:resolve_dependency {d.qualname}", lines=d.end - d.start + 1,
                                                   bytes_sent=len(src), start_line=d.start, end_line=d.end))
            entry: dict[str, Any] = {"file": f, "symbol": d.qualname, "kind": d.kind,
                                     "start_line": d.start, "end_line": d.end, "source": src}
            if d.kind == "function":
                entry["depends_on"] = [x.symbol or x.expr for x in self.index.function_dependencies(f, d.qualname)]
            defs.append(entry)
        self._log("resolve_dependency", name + (f" from {from_file}" if from_file else ""),
                  f"{len(defs)} definition(s)" if defs else "not found in the repository")
        return {"name": name, "status": "repo" if defs else "missing",
                "note": note if defs else "no definition found in the indexed repository", "definitions": defs}

    def find_definition(self, symbol: str) -> list[dict[str, Any]]:
        out = [{"file": f, "symbol": d.qualname, "kind": d.kind, "start_line": d.start, "end_line": d.end}
               for f, d in self.index.definitions(symbol)]
        self._log("find_definition", symbol, f"{len(out)} definition(s)")
        return out

    def find_callers(self, symbol: str) -> list[dict[str, Any]]:
        out = [{"file": f, "line": c.line, "enclosing": c.enclosing, "callee": c.callee}
               for f, c in self.index.callers(symbol)]
        self._log("find_callers", symbol, f"{len(out)} call site(s)")
        return out

    def search_repo(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        with self._shared["lock"]:
            if self._shared["code_index"] is None:
                self._shared["code_index"] = CodeIndex(self.index, self._embedder, self._cache_dir, self.bundle.commit)
            code_index = self._shared["code_index"]
        hits = code_index.search(query, k=min(max(int(k), 1), 10))
        out = []
        for chunk, score in hits:
            lines = split_lines(self._text(chunk.file) or "")[chunk.start - 1:chunk.end]
            out.append({"file": chunk.file, "symbol": chunk.symbol, "start_line": chunk.start,
                        "end_line": chunk.end, "score": round(score, 4), "snippet": number_lines(lines[:12], chunk.start)})
        self._log("search_repo", query, f"{len(out)} hit(s)")
        return out

    def get_semgrep_findings(self, requirement_id: str) -> list[dict] | None:
        """Findings mapped to the requirement. None means Semgrep did not run, which is NOT the
        same as 'no findings': callers must never read None as a clean result."""
        if self.semgrep_hook is None:
            self._log("get_semgrep_findings", requirement_id, "Semgrep not available")
            return None
        findings = self.semgrep_hook(requirement_id)
        self._log("get_semgrep_findings", requirement_id, f"{len(findings)} finding(s)")
        return findings
