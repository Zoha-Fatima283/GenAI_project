"""AST facts for one Python module: imports, definitions, FastAPI routers and routes,
Depends() usages and calls. Pure functions over source text; nothing here touches disk."""
import ast
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from securespec.context.models import DependencyRef, ParamInfo, RouteInfo

HTTP_METHODS = {"get", "post", "put", "delete", "patch", "options", "head", "trace"}
ROUTE_ATTRS = HTTP_METHODS | {"api_route", "websocket"}
ROUTER_KINDS = {"APIRouter", "FastAPI"}
DEP_FUNCS = {"Depends", "Security"}
MAX_CALLS = 60
_PATH_PARAM = re.compile(r"\{([^}:]+)(?::[^}]*)?\}")
_IDENT = re.compile(r"[A-Za-z_][\w.]*")


@dataclass
class ImportRef:
    module: str                 # "app.deps"; "" for 'from . import x'
    name: Optional[str]         # imported name for 'from' imports, None for 'import x'
    level: int                  # leading dots of a relative import
    line: int


@dataclass
class DefInfo:
    qualname: str               # "get_user", "Auth.__call__", "router"
    kind: str                   # function | class | variable
    start: int                  # includes decorators
    end: int
    bases: List[str] = field(default_factory=list)


@dataclass
class RouterDecl:
    var: str
    kind: str                   # APIRouter | FastAPI
    deps: List[DependencyRef]
    prefix: Optional[str]
    line: int
    end_line: int


@dataclass
class IncludeDecl:
    target: str                 # variable the router is included into
    router_expr: str            # "invoices.router" / "items_router"
    deps: List[DependencyRef]
    prefix: Optional[str]
    line: int
    end_line: int


@dataclass
class MiddlewareDecl:
    target: str
    expr: str                   # middleware class (add_middleware) or function name (decorator)
    how: str                    # add_middleware | decorator
    line: int
    end_line: int


@dataclass
class CallSite:
    callee: str
    line: int
    enclosing: str


@dataclass
class FuncFacts:
    qualname: str
    start: int
    end: int
    is_async: bool
    params: List[ParamInfo]
    deps: List[DependencyRef]               # Depends() written directly on the parameters
    alias_params: List[Tuple[str, str]]     # (param, annotation name) - may be an Annotated alias
    calls: List[str]
    names_used: Set[str]


@dataclass
class ModuleInfo:
    path: str
    error: Optional[str] = None
    imports: Dict[str, ImportRef] = field(default_factory=dict)
    defs: Dict[str, DefInfo] = field(default_factory=dict)
    funcs: Dict[str, FuncFacts] = field(default_factory=dict)
    routers: Dict[str, RouterDecl] = field(default_factory=dict)
    includes: List[IncludeDecl] = field(default_factory=list)
    middleware: List[MiddlewareDecl] = field(default_factory=list)
    aliases: Dict[str, List[DependencyRef]] = field(default_factory=dict)
    routes: List[RouteInfo] = field(default_factory=list)
    callsites: List[CallSite] = field(default_factory=list)


# ---------------------------------------------------------------- small helpers
def _src(node) -> str:
    try:
        return ast.unparse(node)
    except Exception:
        return "<unparseable>"


def dotted(node) -> Optional[str]:
    """'a.b.c' for a Name/Attribute chain, else None."""
    parts: List[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def _kw(call: ast.Call, name: str):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


def _const_str(node) -> Optional[str]:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _const_strs(node) -> List[str]:
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return []


def _end(node) -> int:
    return getattr(node, "end_lineno", None) or node.lineno


def _start(node) -> int:
    decos = getattr(node, "decorator_list", [])
    return min([node.lineno] + [d.lineno for d in decos])


# ---------------------------------------------------------------- Depends()
def _dep_from_call(node, where: str, file: str, annotation: Optional[str] = None) -> Optional[DependencyRef]:
    if not isinstance(node, ast.Call):
        return None
    fname = dotted(node.func)
    last = fname.split(".")[-1] if fname else ""
    if last not in DEP_FUNCS:
        return None
    arg = node.args[0] if node.args else _kw(node, "dependency")
    common = dict(expr=_src(node), where=where, file=file, line=node.lineno, security=(last == "Security"))
    if arg is None:                                   # Depends(): the annotation is the callable
        sym = annotation if annotation and _IDENT.fullmatch(annotation) else None
        return DependencyRef(symbol=sym, form="class-annotation" if sym else "dynamic", **common)
    if isinstance(arg, ast.Lambda):
        return DependencyRef(symbol=None, form="inline", **common)
    name = dotted(arg)
    if name:
        return DependencyRef(symbol=name, form="name", **common)
    if isinstance(arg, ast.Call) and dotted(arg.func):  # Depends(require_role("admin"))
        return DependencyRef(symbol=dotted(arg.func), form="factory", **common)
    return DependencyRef(symbol=None, form="dynamic", **common)


def _deps_from_annotated(ann, where: str, file: str) -> List[DependencyRef]:
    if isinstance(ann, ast.Subscript) and (dotted(ann.value) or "").split(".")[-1] == "Annotated":
        elts = ann.slice.elts if isinstance(ann.slice, ast.Tuple) else [ann.slice]
        if len(elts) < 2:
            return []
        base = _src(elts[0])
        return [d for e in elts[1:] if (d := _dep_from_call(e, where, file, base))]
    return []


def _deps_from_list(node, where: str, file: str) -> List[DependencyRef]:
    if isinstance(node, (ast.List, ast.Tuple)):
        return [d for e in node.elts if (d := _dep_from_call(e, where, file))]
    return []


# ---------------------------------------------------------------- collectors
def _collect_imports(tree, info: ModuleInfo) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                local = a.asname or a.name.split(".")[0]
                module = a.name if a.asname else a.name.split(".")[0]
                info.imports[local] = ImportRef(module, None, 0, node.lineno)
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                if a.name != "*":
                    info.imports[a.asname or a.name] = ImportRef(node.module or "", a.name, node.level, node.lineno)


def _add_def(node, prefix: str, info: ModuleInfo) -> None:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        q = prefix + node.name
        info.defs[q] = DefInfo(q, "function", _start(node), _end(node))
    elif isinstance(node, ast.ClassDef):
        q = prefix + node.name
        info.defs[q] = DefInfo(q, "class", _start(node), _end(node), [_src(b) for b in node.bases])
        for child in node.body:
            _add_def(child, q + ".", info)
    elif isinstance(node, (ast.Assign, ast.AnnAssign)) and not prefix:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for t in targets:
            if isinstance(t, ast.Name):
                info.defs[t.id] = DefInfo(t.id, "variable", node.lineno, _end(node))
    elif isinstance(node, (ast.If, ast.Try)) and not prefix:      # try/except ImportError, TYPE_CHECKING
        for block in (node.body, node.orelse, getattr(node, "finalbody", [])):
            for child in block:
                _add_def(child, prefix, info)
        for h in getattr(node, "handlers", []):
            for child in h.body:
                _add_def(child, prefix, info)


def _collect_routers(tree, info: ModuleInfo) -> None:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Call):
            kind = (dotted(node.value.func) or "").split(".")[-1]
            if kind in ROUTER_KINDS:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if isinstance(t, ast.Name):
                        info.routers[t.id] = RouterDecl(
                            t.id, kind, _deps_from_list(_kw(node.value, "dependencies"), f"router:{t.id}", info.path),
                            _const_str(_kw(node.value, "prefix")), node.lineno, _end(node))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            target = dotted(node.func.value)
            if not target:
                continue
            if node.func.attr == "include_router":
                arg = node.args[0] if node.args else _kw(node, "router")
                rexpr = dotted(arg) if arg is not None else None
                if rexpr:
                    info.includes.append(IncludeDecl(
                        target, rexpr, _deps_from_list(_kw(node, "dependencies"), f"include_router:{target}", info.path),
                        _const_str(_kw(node, "prefix")), node.lineno, _end(node)))
            elif node.func.attr == "add_middleware":
                arg = node.args[0] if node.args else _kw(node, "middleware_class")
                expr = dotted(arg) if arg is not None else None
                if expr:
                    info.middleware.append(MiddlewareDecl(target, expr, "add_middleware", node.lineno, _end(node)))


def _collect_aliases(tree, info: ModuleInfo) -> None:
    """CurrentUser = Annotated[User, Depends(get_current_user)] at module level."""
    for node in tree.body:
        name = value = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name, value = node.targets[0].id, node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            name, value = node.target.id, node.value
        elif hasattr(ast, "TypeAlias") and isinstance(node, ast.TypeAlias):          # 'type X = ...' (3.12)
            name, value = node.name.id, node.value
        if name and value is not None:
            deps = _deps_from_annotated(value, f"alias:{name}", info.path)
            if deps:
                info.aliases[name] = deps


def _func_facts(node, qualname: str, info: ModuleInfo) -> FuncFacts:
    a = node.args
    pos = a.posonlyargs + a.args
    defaults = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)
    pairs = list(zip(pos, defaults)) + list(zip(a.kwonlyargs, a.kw_defaults))
    params: List[ParamInfo] = []
    deps: List[DependencyRef] = []
    alias_params: List[Tuple[str, str]] = []
    for arg, default in pairs:
        ann = _src(arg.annotation) if arg.annotation is not None else None
        params.append(ParamInfo(name=arg.arg, annotation=ann,
                                default=_src(default) if default is not None else None))
        where = f"param:{arg.arg}"
        if default is not None and (d := _dep_from_call(default, where, info.path, ann)):
            deps.append(d)
        if arg.annotation is not None:
            deps.extend(_deps_from_annotated(arg.annotation, where, info.path))
            name = dotted(arg.annotation)
            if name:
                alias_params.append((arg.arg, name))
    calls: List[str] = []
    names: Set[str] = set()
    for stmt in node.body:
        for n in ast.walk(stmt):
            if isinstance(n, ast.Call):
                c = dotted(n.func)
                if c:
                    info.callsites.append(CallSite(c, n.lineno, qualname))
                    if c not in calls and len(calls) < MAX_CALLS:
                        calls.append(c)
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                names.add(n.id)
    for arg, _ in pairs:                                  # annotations name classes too
        if arg.annotation is not None:
            names.update(n.id for n in ast.walk(arg.annotation) if isinstance(n, ast.Name))
    if node.returns is not None:
        names.update(n.id for n in ast.walk(node.returns) if isinstance(n, ast.Name))
    return FuncFacts(qualname, _start(node), _end(node), isinstance(node, ast.AsyncFunctionDef),
                     params, deps, alias_params, calls, names)


def _route_from_decorators(node, facts: FuncFacts, info: ModuleInfo) -> Optional[RouteInfo]:
    methods: List[str] = []
    path: Optional[str] = None
    router: Optional[str] = None
    deco_deps: List[DependencyRef] = []
    response_model: Optional[str] = None
    found = False
    for deco in node.decorator_list:
        if not (isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute)):
            continue
        attr = deco.func.attr
        base = dotted(deco.func.value)
        if attr == "middleware" and base in info.routers:             # @app.middleware("http")
            info.middleware.append(MiddlewareDecl(base, facts.qualname, "decorator", _start(node), _end(node)))
            continue
        if attr not in ROUTE_ATTRS:
            continue
        p = _const_str(deco.args[0] if deco.args else _kw(deco, "path"))
        if not (base in info.routers or (p is not None and (p == "" or p.startswith("/")))):
            continue                                                  # not a FastAPI route decorator
        found = True
        router = router or base
        path = path if path is not None else p
        if attr == "api_route":
            methods += [m.upper() for m in _const_strs(_kw(deco, "methods"))] or ["*"]
        elif attr == "websocket":
            methods.append("WEBSOCKET")
        else:
            methods.append(attr.upper())
        deco_deps += _deps_from_list(_kw(deco, "dependencies"), "decorator", info.path)
        rm = _kw(deco, "response_model")
        if rm is not None:
            response_model = _src(rm)
    if not found:
        return None
    return RouteInfo(file=info.path, function=facts.qualname, methods=sorted(set(methods)), path=path,
                     path_params=_PATH_PARAM.findall(path or ""), router=router,
                     start_line=facts.start, end_line=facts.end, is_async=facts.is_async,
                     params=facts.params, dependencies=deco_deps + facts.deps, calls=facts.calls,
                     response_model=response_model)


def _walk_funcs(body, prefix: str, info: ModuleInfo) -> None:
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            q = prefix + node.name
            facts = _func_facts(node, q, info)
            info.funcs.setdefault(q, facts)
            route = _route_from_decorators(node, facts, info)
            if route:
                info.routes.append(route)
            _walk_funcs(node.body, "", info)                          # nested defs, e.g. inside create_app()
        elif isinstance(node, ast.ClassDef):
            _walk_funcs(node.body, prefix + node.name + ".", info)
        else:
            for attr in ("body", "orelse", "finalbody"):
                block = getattr(node, attr, None)
                if isinstance(block, list):
                    _walk_funcs(block, prefix, info)
            for h in getattr(node, "handlers", []):
                _walk_funcs(h.body, prefix, info)


def parse_module(path: str, text: str) -> ModuleInfo:
    info = ModuleInfo(path=path)
    try:
        tree = ast.parse(text, filename=path)
    except SyntaxError as e:
        info.error = f"syntax error at line {e.lineno}: {e.msg}"
        return info
    except (ValueError, RecursionError, MemoryError) as e:
        info.error = f"could not be parsed: {type(e).__name__}"
        return info
    _collect_imports(tree, info)
    for node in tree.body:
        _add_def(node, "", info)
    _collect_routers(tree, info)          # before functions: route decorators check known routers
    _collect_aliases(tree, info)
    _walk_funcs(tree.body, "", info)
    seen = set()
    info.callsites = [c for c in info.callsites if not ((k := (c.callee, c.line)) in seen or seen.add(k))]
    return info
