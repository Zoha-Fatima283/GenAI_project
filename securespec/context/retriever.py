"""F2 - repository context retrieval.

1. Apply the Table 14 limits to the changed files (limits.select_files; skipped files are listed
   as Not analysed, never as Satisfied).
2. Parse the changed files and extract FastAPI routes, their Depends(), and router-level
   dependencies inherited through include_router chains.
3. Follow Depends() callables, middleware, imported helpers and ORM models to a depth of two,
   adding the relevant code slices under a separate context budget.
4. Record everything that could not be read (Unresolved) and everything searched.
"""
from collections.abc import Sequence
from dataclasses import dataclass

from securespec.context.models import (
    ChangedFile,
    ContextBundle,
    ContextItem,
    DependencyRef,
    FileRead,
    NotAnalysed,
    SearchRecord,
    Unresolved,
)
from securespec.context.repo_index import RepoIndex
from securespec.context.sources import FileSource, PathError, norm_path
from securespec.context.tools import RepoContext
from securespec.limits import MAX_BYTES, select_files
from securespec.textlines import count_lines, split_lines


@dataclass(frozen=True)
class ContextBudget:
    """Table 14: at most 80 KB of code is sent per run, shared by the changed files and the retrieved
    context. Changed files come first; context fills what is left. Every call to the model carries
    this context, so the limit also bounds cost."""
    max_depth: int = 2
    max_total_bytes: int = MAX_BYTES                 # changed files + context
    max_context_bytes: int | None = None          # optional extra cap on context alone (tuning, tests)
    max_context_files: int = 15
    max_item_bytes: int = 12 * 1024


@dataclass
class _Ref:
    name: str
    file: str            # file in which the name is written (it is resolved there)
    line: int
    kind: str            # dependency | middleware | helper | model
    origin: str
    depth: int
    owner: tuple[str, str] = ("", "")   # (file, function) that refers to it

    @property
    def by(self) -> str:
        return self.owner[1]


_RANK = {"dependency": 0, "middleware": 1, "helper": 2, "model": 3}


class _Expander:
    def __init__(self, index: RepoIndex, analysed: Sequence[str], budget: ContextBudget, cap: int):
        self.index, self.analysed, self.budget, self.cap = index, set(analysed), budget, cap
        self.items: dict[tuple[str, str], ContextItem] = {}
        self.visited: set[tuple[str, str]] = set()
        self.unresolved: list[Unresolved] = []
        self._owners: list[set[tuple[str, str]]] = []      # referrers of each unresolved entry
        self.edges: dict[tuple[str, str], set[tuple[str, str]]] = {}   # referrer -> symbols it leads to
        self.log: list[SearchRecord] = []
        self.bytes = 0
        self.truncated = False
        self._ctx_files: set[str] = set()
        self._seen_unres: dict[tuple, int] = {}
        self._seen_log: set[tuple] = set()

    # -------------------------------------------------- bookkeeping
    def unres(self, name: str, file: str, line: int, reason: str, kind: str,
              owner: tuple[str, str] = ("", "")) -> None:
        key = (name, file, reason)
        if key not in self._seen_unres:
            self._seen_unres[key] = len(self.unresolved)
            self.unresolved.append(Unresolved(name=name, file=file, line=line, reason=reason, kind=kind,
                                              referenced_by=owner[1] or None))
            self._owners.append(set())
        if owner[1]:
            self._owners[self._seen_unres[key]].add(owner)

    def attribute_routes(self, routes) -> None:
        """affects_routes: every route from which the entry is reachable through resolved symbols."""
        for r in routes:
            start = (r.file, r.function)
            reach, stack = {start}, [start]
            while stack:
                for nxt in self.edges.get(stack.pop(), ()):
                    if nxt not in reach:
                        reach.add(nxt)
                        stack.append(nxt)
            for u, owners in zip(self.unresolved, self._owners):
                if owners & reach and f"{r.file}::{r.function}" not in u.affects_routes:
                    u.affects_routes.append(f"{r.file}::{r.function}")

    def note(self, ref: _Ref, outcome: str) -> None:
        key = (ref.name, ref.file, outcome)
        if key not in self._seen_log:
            self._seen_log.add(key)
            self.log.append(SearchRecord(action="resolve", target=f"{ref.name} (written in {ref.file}:{ref.line}, {ref.origin})",
                                         outcome=outcome))

    def _size(self, file: str, start: int, end: int) -> int:
        lines = split_lines(self.index.texts[file])[start - 1:end]
        return len("\n".join(lines).encode("utf-8"))

    def add(self, file: str, qual: str, kind: str, start: int, end: int, reason: str, depth: int, ref: _Ref) -> bool:
        """True when the code is available to the agent (added now, added earlier, or part of the changed files)."""
        key = (file, qual)
        if key in self.items or file in self.analysed:
            return True
        size = self._size(file, start, end)
        if size > self.budget.max_item_bytes:
            self.unres(qual, ref.file, ref.line, f"{qual} in {file} is too large to include ({size} bytes); use get_slice",
                       "symbol_too_large", ref.owner)
            self.note(ref, f"found {file}:{start}-{end} but too large to include")
            return False
        if file not in self._ctx_files and len(self._ctx_files) >= self.budget.max_context_files:
            self.truncated = True
            self.unres(qual, ref.file, ref.line, f"context file limit reached; {file} was not included", "budget_limit", ref.owner)
            self.note(ref, "skipped: context file limit reached")
            return False
        if self.bytes + size > self.cap:
            self.truncated = True
            self.unres(qual, ref.file, ref.line, f"context size limit reached ({self.budget.max_total_bytes} bytes shared "
                       f"with the changed files); {file} was not included", "budget_limit", ref.owner)
            self.note(ref, "skipped: context size limit reached")
            return False
        self.items[key] = ContextItem(file=file, symbol=qual, kind=kind, start_line=start, end_line=end,
                                      reason=reason, depth=depth)
        self.bytes += size
        self._ctx_files.add(file)
        return True

    # -------------------------------------------------- reference collection
    def dep_ref(self, dep: DependencyRef, origin: str, depth: int, owner: tuple[str, str] = ("", "")) -> _Ref | None:
        if dep.form == "inline":                      # lambda: the code is visible where it is written
            return None
        if dep.symbol is None:
            self.unres(dep.expr, dep.file, dep.line, "dependency expression is dynamic and cannot be resolved statically",
                       "dynamic_expression", owner)
            return None
        return _Ref(dep.symbol, dep.file, dep.line, "dependency", origin, depth, owner)

    def check_aliases(self, file: str, qual: str) -> None:
        """A parameter type we cannot resolve might be an Annotated[..., Depends()] alias that is
        hidden from us. Say so for repository code; never drop it silently."""
        facts = self.index.facts(file, qual)
        for _, name in (facts.alias_params if facts else []):
            res = self.index.resolve_name(file, name)
            if res.status in ("missing", "unparsed"):
                self.unres(name, file, facts.start, f"parameter type could hide a Depends() alias: {res.note}", "alias_hidden", (file, qual))

    def refs_from_symbol(self, file: str, qual: str, depth: int) -> list[_Ref]:
        mod = self.index.modules[file]
        d = mod.defs[qual]
        quals = [qual] if d.kind == "function" else [f"{qual}.__init__", f"{qual}.__call__"]
        out: list[_Ref] = []
        for q in quals:
            facts = mod.funcs.get(q)
            if not facts:
                continue
            self.check_aliases(file, q)
            for dep in self.index.function_dependencies(file, q):
                r = self.dep_ref(dep, f"{qual} {dep.where}", depth, (file, qual))
                if r:
                    out.append(r)
            out += [_Ref(c, file, facts.start, "helper", f"called by {qual}", depth, (file, qual)) for c in facts.calls]
            out += [_Ref(n, file, facts.start, "model", f"used by {qual}", depth, (file, qual)) for n in sorted(facts.names_used)]
        return out

    # -------------------------------------------------- resolution
    def process(self, ref: _Ref) -> list[_Ref]:
        res = self.index.resolve_name(ref.file, ref.name)
        if res.status == "repo" and res.file and res.qualname and res.kind in ("function", "class", "variable"):
            if ref.kind == "model" and not self.index.is_orm_class(res.file, res.qualname):
                return []
            d = self.index.modules[res.file].defs[res.qualname]
            reason = {"dependency": f"Depends() callable ({ref.origin})", "middleware": "application middleware",
                      "helper": f"helper {ref.origin}", "model": f"ORM model {ref.origin}"}[ref.kind]
            ok = self.add(res.file, res.qualname, d.kind, d.start, d.end, reason, ref.depth, ref)
            if ok:
                self.note(ref, f"found {res.file}:{d.start}-{d.end} ({d.kind})")
            key = (res.file, res.qualname)
            if ref.owner[1]:
                self.edges.setdefault(ref.owner, set()).add(key)          # referrer -> what it leads to
            if ok and d.kind in ("function", "class") and key not in self.visited and ref.depth < self.budget.max_depth:
                self.visited.add(key)
                return self.refs_from_symbol(res.file, res.qualname, ref.depth + 1)
            return []
        if res.status == "repo":                       # a module object, not a symbol
            return []
        kind = {"external": "external_package", "stdlib": "external_package", "missing": "missing_module",
                "unparsed": "unparsed_file"}.get(res.status, "unknown_name")
        if ref.kind in ("dependency", "middleware"):
            self.unres(ref.name, ref.file, ref.line, res.note or res.status, kind, ref.owner)
            self.note(ref, f"not read: {res.note or res.status}")
        elif ref.kind in ("helper", "model") and res.status in ("missing", "unparsed"):
            # a NAME imported from repository code that was not found (settings, a config object, a validator table):
            # the value that decides the control may live there
            self.unres(ref.name, ref.file, ref.line, res.note, kind, ref.owner)
            self.note(ref, f"not read: {res.note}")
        return []                                      # calls into third-party / stdlib code are not followed

    def run(self, seeds: list[_Ref]) -> None:
        frontier = seeds
        for _ in range(self.budget.max_depth):
            nxt: list[_Ref] = []
            for ref in sorted(frontier, key=lambda r: _RANK[r.kind]):
                nxt += self.process(ref)
            frontier = nxt
            if not frontier:
                break


def _add_global_blockers(ex: "_Expander", index: RepoIndex, routes, analysed: set[str]) -> None:
    """Repository code that could not be read might hold a global control (middleware, an app-wide dependency).
    It is not tied to one route, so it is recorded as unresolved for EVERY changed route. Notes alone are free
    text that no verdict rule can read."""
    every_route = [f"{r.file}::{r.function}" for r in routes]
    for path, mod in sorted(index.modules.items()):
        if mod.error and path not in analysed:
            ex.unresolved.append(Unresolved(
                name=path, file=path, line=1, reason=f"could not be parsed ({mod.error}); it may hold a global control",
                kind="unparsed_file", affects_routes=list(every_route)))
    for path, reason in index.not_indexed:
        ex.unresolved.append(Unresolved(name=path, file=path, line=1, reason=reason, kind="not_indexed",
                                        affects_routes=list(every_route)))


def build_context(source: FileSource, changed: Sequence[ChangedFile], *, commit: str | None = None,
                  assumptions: Sequence[str] = (), budget: ContextBudget | None = None,
                  embedder=None, cache_dir=None, semgrep_hook=None) -> RepoContext:
    budget = budget or ContextBudget()
    index = RepoIndex(source)
    not_analysed: list[NotAnalysed] = []
    tuples = []
    for cf in changed:
        try:
            path = norm_path(cf.path)
        except PathError as e:
            not_analysed.append(NotAnalysed(path=cf.path, reason=str(e)))
            continue
        if not path.endswith(".py"):          # decided before any read: no API call, and a changed .env is never fetched
            not_analysed.append(NotAnalysed(path=path, reason="not a Python file"))
            continue
        text = source.read(path)
        if text is None:
            not_analysed.append(NotAnalysed(path=path, reason="file not found at this commit"))
            continue
        n_lines = cf.changed_lines if cf.changed_lines is not None else max(1, count_lines(text))
        tuples.append((path, n_lines, len(text.encode("utf-8"))))
        index.ensure(path)

    sel = select_files(tuples)                                    # Table 14 limits, shared with the rest of the pipeline
    not_analysed += [NotAnalysed(path=p, reason=r) for p, r in sel.not_analysed]
    analysed: list[str] = []
    for p in sel.analysed:
        mod = index.modules.get(p)
        if mod is None:
            not_analysed.append(NotAnalysed(path=p, reason="could not be read for analysis"))
        elif mod.error:
            not_analysed.append(NotAnalysed(path=p, reason=mod.error))
        else:
            analysed.append(p)

    routes = [r for p in analysed for r in index.routes_in(p)]
    changed_bytes = sum(len(index.texts[p].encode("utf-8")) for p in analysed)
    remaining = max(0, budget.max_total_bytes - changed_bytes)          # changed files first, context fills the rest
    cap = remaining if budget.max_context_bytes is None else min(remaining, budget.max_context_bytes)
    ex = _Expander(index, analysed, budget, cap)
    seeds: list[_Ref] = []
    seen_routers: set[tuple[str, str]] = set()
    for r in routes:
        for dep in r.dependencies + r.inherited_dependencies:
            ref = ex.dep_ref(dep, f"{r.function} {dep.where}", 1, (r.file, r.function))
            if ref:
                seeds.append(ref)
        seeds += [_Ref(c, r.file, r.start_line, "helper", f"called by {r.function}", 1, (r.file, r.function)) for c in r.calls]
        facts = index.facts(r.file, r.function)
        ex.check_aliases(r.file, r.function)
        if facts:
            seeds += [_Ref(n, r.file, r.start_line, "model", f"used by {r.function}", 1, (r.file, r.function)) for n in sorted(facts.names_used)]

        key = (r.file, r.router or "")
        if r.router and key not in seen_routers and r.router in index.modules[r.file].routers:
            seen_routers.add(key)
            _, nodes, incs = index.router_chain(r.file, r.router)
            decl = index.modules[r.file].routers[r.router]
            if decl.kind == "APIRouter" and len(nodes) == 1:
                ex.unres(r.router, r.file, decl.line,
                         "router is not included in any app in the indexed code; router-level dependencies "
                         "and middleware cannot be known", "router_not_included", (r.file, r.function))
            for inc in incs:
                ref = _Ref(f"{inc.parent[1]}.include_router", inc.file, inc.line, "helper", f"includes router '{r.router}' of {r.file}", 1, (r.file, r.function))
                ex.add(inc.file, f"include_router@{inc.line}", "entrypoint", inc.line, inc.end_line,
                       f"includes router '{r.router}' of {r.file} into '{inc.parent[1]}'", 1, ref)
            for nfile, nvar in nodes:
                ndecl = index.modules[nfile].routers.get(nvar)
                if ndecl and ndecl.kind == "FastAPI":
                    ref = _Ref(nvar, nfile, ndecl.line, "helper", "application object", 1, (r.file, r.function))
                    ex.add(nfile, f"{nvar}@{ndecl.line}", "entrypoint", ndecl.line, ndecl.end_line, "application object", 1, ref)
                    for mw in index.modules[nfile].middleware:
                        if mw.target == nvar:
                            mref = _Ref(mw.expr, nfile, mw.line, "middleware", f"{mw.how} on {nvar}", 1, (r.file, r.function))
                            ex.add(nfile, f"middleware@{mw.line}", "entrypoint", mw.line, mw.end_line,
                                   "application middleware registration", 1, mref)
                            seeds.append(mref)
    ex.run(seeds)
    ex.attribute_routes(routes)
    _add_global_blockers(ex, index, routes, set(analysed))

    items = sorted(ex.items.values(), key=lambda i: (i.depth, i.file, i.start_line))
    files_read = [FileRead(path=p, reason="changed file", lines=count_lines(index.texts[p]),
                           bytes_sent=len(index.texts[p].encode("utf-8"))) for p in analysed]
    by_file: dict[str, list[ContextItem]] = {}
    for it in items:
        by_file.setdefault(it.file, []).append(it)
    for f, its in by_file.items():
        files_read.append(FileRead(path=f, reason="context: " + "; ".join(sorted({i.reason for i in its}))[:300],
                                   lines=sum(i.end_line - i.start_line + 1 for i in its),
                                   bytes_sent=sum(ex._size(f, i.start_line, i.end_line) for i in its)))
    notes = list(index.notes) + [
        "calls into third-party and standard-library code are not followed",
        f"context is followed to a depth of {budget.max_depth} from the changed code",
    ]
    bad = sorted(p for p, m in index.modules.items() if m.error)
    if bad:
        notes.append(f"{len(bad)} repository file(s) could not be parsed and are treated as unknown, not empty: "
                     + ", ".join(bad[:5]))
    for path, line, expr in index.unresolved_includes[:5]:
        notes.append(f"include_router({expr}) at {path}:{line} could not be matched to a router in the repository")
    bundle = ContextBundle(commit=commit, analysed=analysed, not_analysed=not_analysed, routes=routes, items=items,
                           files_read=files_read, unresolved=ex.unresolved, searched=ex.log,
                           assumptions=list(assumptions), notes=notes, changed_bytes=changed_bytes,
                           context_bytes=ex.bytes, byte_limit=budget.max_total_bytes,
                           context_truncated=ex.truncated)
    return RepoContext(bundle, index, source, embedder=embedder, cache_dir=cache_dir, semgrep_hook=semgrep_hook)
