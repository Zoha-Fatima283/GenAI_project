"""Index of a repository's Python files: name resolution across imports, the router
inclusion graph (include_router chains), Annotated dependency aliases, definitions and callers."""
import sys
from collections import defaultdict
from dataclasses import dataclass

from securespec.context.astinfo import CallSite, FuncFacts, ModuleInfo, parse_module
from securespec.context.models import DependencyRef, RouteInfo
from securespec.context.sources import FileSource

MAX_INDEX_FILES = 500
MAX_INDEX_FILE_BYTES = 200_000
MAX_HOPS = 5                    # re-export chains followed
_ORM_BASES = {"Base", "DeclarativeBase", "DeclarativeBaseNoMeta", "SQLModel", "Model", "Document", "Table"}


@dataclass
class Resolution:
    status: str                         # repo | stdlib | external | missing | unparsed | unknown
    file: str | None = None
    qualname: str | None = None
    kind: str | None = None          # function | class | variable | module
    note: str = ""


@dataclass
class Inclusion:
    parent: tuple[str, str]             # (file, variable) the router is included into
    deps: list[DependencyRef]
    file: str                           # file containing the include_router call
    line: int
    end_line: int


class RepoIndex:
    def __init__(self, source: FileSource, max_files: int | None = None,
                 max_file_bytes: int | None = None):
        max_files = MAX_INDEX_FILES if max_files is None else max_files
        max_file_bytes = MAX_INDEX_FILE_BYTES if max_file_bytes is None else max_file_bytes
        self.source = source
        self.not_indexed: list[tuple[str, str]] = []      # (path or summary, reason): repository code nobody read
        self.texts: dict[str, str] = {}
        self.modules: dict[str, ModuleInfo] = {}
        self.notes: list[str] = []
        paths = sorted(source.list_python_files())
        if len(paths) > max_files:
            self.notes.append(f"repository has {len(paths)} Python files; only the first {max_files} were indexed")
            self.not_indexed.append((f"{len(paths) - max_files} Python files beyond the first {max_files}",
                                     f"repository has {len(paths)} Python files; only the first {max_files} were indexed"))
        for p in paths[:max_files]:
            text = source.read(p)
            if text is None:
                continue
            if len(text.encode("utf-8", "ignore")) > max_file_bytes:
                self.notes.append(f"{p} was not indexed: larger than {max_file_bytes} bytes")
                self.not_indexed.append((p, f"larger than {max_file_bytes} bytes, not read"))
                continue
            self.texts[p] = text
            self.modules[p] = parse_module(p, text)
        self._build()

    # ------------------------------------------------------------ building
    def ensure(self, path: str) -> ModuleInfo | None:
        """Index a file that was not in the listing (for example a changed file)."""
        if path not in self.modules and path.endswith(".py"):
            text = self.source.read(path)
            if text is not None:
                self.texts[path] = text
                self.modules[path] = parse_module(path, text)
                self._build()
        return self.modules.get(path)

    def _build(self) -> None:
        self._by_module: dict[str, list[str]] = defaultdict(list)
        self._top_names = set()
        for p in self.modules:
            parts = p[:-3].split("/")
            self._top_names.update(parts)
            if parts[-1] == "__init__":
                parts = parts[:-1]
            for i in range(len(parts)):
                self._by_module[".".join(parts[i:])].append(p)
        for cands in self._by_module.values():
            cands.sort(key=lambda c: (len(c), c))
        self.inclusions: dict[tuple[str, str], list[Inclusion]] = defaultdict(list)
        self.unresolved_includes: list[tuple[str, int, str]] = []
        for path, mod in self.modules.items():
            for inc in mod.includes:
                res = self.resolve_name(path, inc.router_expr)
                if res.status == "repo" and res.kind == "variable" and res.file in self.modules \
                        and res.qualname in self.modules[res.file].routers:
                    self.inclusions[(res.file, res.qualname)].append(
                        Inclusion((path, inc.target), inc.deps, path, inc.line, inc.end_line))
                else:
                    self.unresolved_includes.append((path, inc.line, inc.router_expr))

    # ------------------------------------------------------------ module / name resolution
    def _file_for(self, parts: list[str]) -> str | None:
        base = "/".join(parts)
        for cand in (base + ".py", base + "/__init__.py"):
            if cand in self.modules:
                return cand
        return None

    def resolve_module(self, module: str, level: int, from_path: str) -> str | None:
        if level > 0:
            base = from_path.split("/")[:-1]
            if level - 1 > len(base):
                return None
            base = base[:len(base) - (level - 1)]
            return self._file_for(base + (module.split(".") if module else []))
        cands = self._by_module.get(module)
        return cands[0] if cands else None

    def _classify_missing(self, module: str, level: int) -> Resolution:
        top = module.split(".")[0] if module else ""
        if top in sys.stdlib_module_names:
            return Resolution("stdlib", note=f"standard library module '{top}'")
        if level > 0 or top in self._top_names:
            return Resolution("missing", note=f"module '{module or '.'}' looks like repository code but was not found")
        return Resolution("external", note=f"third-party package '{top}' (not in the repository)")

    def _unparsed(self, mp: str) -> Resolution | None:
        """A file that failed to parse must never look like a file that defines nothing."""
        err = self.modules[mp].error
        if err:
            return Resolution("unparsed", mp, note=f"{mp} could not be parsed ({err}); what it defines is unknown")
        return None

    @staticmethod
    def _lookup_def(mod: ModuleInfo, parts: list[str]):
        q = ".".join(parts)
        if q in mod.defs:
            return mod.defs[q]
        head = mod.defs.get(parts[0])
        if head and head.kind in ("class", "variable"):      # attribute of a class or object
            return head
        return None

    def _submodule(self, package_file: str, name: str) -> str | None:
        return self._file_for(package_file.split("/")[:-1] + [name])

    def _in_module(self, mp: str, rest: list[str], hops: int) -> Resolution:
        if not rest:
            return Resolution("repo", mp, None, "module")
        bad = self._unparsed(mp)
        if bad:
            return bad
        mod = self.modules[mp]
        d = self._lookup_def(mod, rest)
        if d:
            return Resolution("repo", mp, d.qualname, d.kind)
        if rest[0] in mod.imports:
            return self.resolve_name(mp, ".".join(rest), hops + 1)
        sub = self._submodule(mp, rest[0]) if mp.endswith("__init__.py") else None
        if sub:
            return self._in_module(sub, rest[1:], hops + 1)
        return Resolution("missing", mp, note=f"'{'.'.join(rest)}' not found in {mp}")

    def resolve_name(self, path: str, dotted_name: str, _hops: int = 0) -> Resolution:
        """Resolve a (possibly dotted) name as written in `path` to a definition in the repository."""
        mod = self.modules.get(path)
        if mod is None or _hops > MAX_HOPS:
            return Resolution("unknown", note="no module information" if mod is None else "import chain too long")
        parts = dotted_name.split(".")
        d = self._lookup_def(mod, parts)
        if d:
            return Resolution("repo", path, d.qualname, d.kind)
        imp = mod.imports.get(parts[0])
        if imp is None:
            return Resolution("unknown", note=f"'{parts[0]}' is not defined or imported in {path}")
        if imp.name is None:                                  # import a.b [as z]
            full = imp.module.split(".") + parts[1:]
            for k in range(len(full), 0, -1):
                mp = self.resolve_module(".".join(full[:k]), 0, path)
                if mp:
                    return self._in_module(mp, full[k:], _hops)
            return self._classify_missing(imp.module, 0)
        qual = [imp.name] + parts[1:]                         # from m import n [as z]
        mp = self.resolve_module(imp.module, imp.level, path) if (imp.module or imp.level) else None
        if mp:
            bad = self._unparsed(mp)
            if bad:
                return bad
            m2 = self.modules[mp]
            dd = self._lookup_def(m2, qual)
            if dd:
                return Resolution("repo", mp, dd.qualname, dd.kind)
            if imp.name in m2.imports:
                return self.resolve_name(mp, ".".join(qual), _hops + 1)
            sub = self._submodule(mp, imp.name) if mp.endswith("__init__.py") else None
            if sub:
                return self._in_module(sub, parts[1:], _hops + 1)
        subname = f"{imp.module}.{imp.name}" if imp.module else imp.name     # package without __init__.py
        sp = self.resolve_module(subname, imp.level, path)
        if sp:
            return self._in_module(sp, parts[1:], _hops + 1)
        if mp:
            return Resolution("missing", mp, note=f"'{imp.name}' not found in {mp}")
        return self._classify_missing(imp.module, imp.level)

    # ------------------------------------------------------------ dependencies and routes
    def alias_dependencies(self, path: str, alias: str) -> list[DependencyRef]:
        mod = self.modules.get(path)
        if mod and alias in mod.aliases:
            return mod.aliases[alias]
        res = self.resolve_name(path, alias)
        if res.status == "repo" and res.kind == "variable" and res.file in self.modules:
            return self.modules[res.file].aliases.get(res.qualname or "", [])
        return []

    def function_dependencies(self, path: str, qualname: str) -> list[DependencyRef]:
        """Depends() of a function: direct ones plus those hidden behind Annotated aliases."""
        mod = self.modules.get(path)
        facts = mod.funcs.get(qualname) if mod else None
        if not facts:
            return []
        out = list(facts.deps)
        for param, alias in facts.alias_params:
            for d in self.alias_dependencies(path, alias):
                out.append(d.model_copy(update={"where": f"param:{param}"}))
        return out

    def router_chain(self, file: str, var: str):
        """Everything above a router: dependencies set on the router, on each include_router
        call and on parent routers / the app; the inclusion sites; the app nodes."""
        deps: list[DependencyRef] = []
        nodes: list[tuple[str, str]] = []
        incs: list[Inclusion] = []
        seen, queue = set(), [(file, var)]
        while queue:
            key = queue.pop(0)
            if key in seen or key[0] not in self.modules:
                continue
            seen.add(key)
            nodes.append(key)
            decl = self.modules[key[0]].routers.get(key[1])
            if decl:
                deps += decl.deps
            for inc in self.inclusions.get(key, []):
                deps += inc.deps
                incs.append(inc)
                queue.append(inc.parent)
        uniq, keys = [], set()
        for d in deps:
            k = (d.file, d.line, d.expr, d.where)
            if k not in keys:
                keys.add(k)
                uniq.append(d)
        return uniq, nodes, incs

    def routes_in(self, path: str) -> list[RouteInfo]:
        mod = self.modules.get(path)
        if not mod:
            return []
        out = []
        for r in mod.routes:
            own = list(r.dependencies)
            for param, alias in (mod.funcs[r.function].alias_params if r.function in mod.funcs else []):
                own += [d.model_copy(update={"where": f"param:{param}"}) for d in self.alias_dependencies(path, alias)]
            inherited: list[DependencyRef] = []
            if r.router and r.router in mod.routers:
                inherited = self.router_chain(path, r.router)[0]
            out.append(r.model_copy(update={"dependencies": own, "inherited_dependencies": inherited}))
        return out

    # ------------------------------------------------------------ classes, definitions, callers
    def is_orm_class(self, file: str, qualname: str, depth: int = 0) -> bool:
        d = self.modules.get(file, ModuleInfo(file)).defs.get(qualname)
        if not d or d.kind != "class" or depth > 3:
            return False
        for b in d.bases:
            last = b.split(".")[-1]
            if last in _ORM_BASES or (last.endswith("Base") and last != "BaseModel"):
                return True
            r = self.resolve_name(file, b)
            if r.status == "repo" and r.kind == "class" and r.qualname \
                    and self.is_orm_class(r.file, r.qualname, depth + 1):
                return True
        return False

    def definitions(self, symbol: str, limit: int = 20):
        out = []
        for path in sorted(self.modules):
            for q, d in self.modules[path].defs.items():
                if q == symbol or q.endswith("." + symbol):
                    out.append((path, d))
                    if len(out) >= limit:
                        return out
        return out

    def callers(self, symbol: str, limit: int = 50):
        out: list[tuple[str, CallSite]] = []
        for path in sorted(self.modules):
            for c in self.modules[path].callsites:
                if c.callee == symbol or c.callee.endswith("." + symbol):
                    out.append((path, c))
                    if len(out) >= limit:
                        return out
        return out

    def facts(self, path: str, qualname: str) -> FuncFacts | None:
        mod = self.modules.get(path)
        return mod.funcs.get(qualname) if mod else None
