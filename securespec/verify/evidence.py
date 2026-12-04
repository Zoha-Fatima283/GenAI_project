"""Evidence validation: the quoted code must really be the code at those lines, inside the analysed set, and must be
executable (not a comment or a string). Absence claims need a complete view of the route. Pure functions over a
RepoContext; no model, no network."""
import ast
import io
import tokenize

from securespec.context.models import RouteInfo
from securespec.context.tools import RepoContext
from securespec.schemas import EvidenceSpan
from securespec.textlines import split_lines
from securespec.verify.types import MAX_SPAN_LINES, MAX_SPANS, MAX_TOTAL_LINES

_CODE_TOKENS = {tokenize.NAME, tokenize.OP, tokenize.NUMBER}
_SKIP = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER,
         tokenize.ENCODING}


def executable_lines(text: str) -> set[int] | None:
    """1-based line numbers holding at least one NAME/OP/NUMBER token outside comments and strings.
    None if the file cannot be tokenised (callers must fail closed)."""
    lines: set[int] = set()
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type in _CODE_TOKENS:
                lines.update(range(tok.start[0], tok.end[0] + 1))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    return lines


_LOGIC = (ast.Call, ast.Compare, ast.Raise, ast.Assert, ast.BoolOp, ast.Await)


def has_logic(text: str, start: int, end: int) -> bool:
    """True if some AST node inside the lines is a call, comparison, raise, assert, boolean operation or await.
    A line such as `checked = "owner verified"` or `ok = True` has none, so it cannot pass as proof of a control.
    Fails closed (False) if the file cannot be parsed."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, _LOGIC) and getattr(node, "lineno", 0) and start <= node.lineno <= end:
            return True
    return False


def _in_analysed(ctx: RepoContext, file: str, start: int, end: int) -> bool:
    b = ctx.bundle
    if file in b.analysed:
        return True
    if any(i.file == file and i.start_line <= start and end <= i.end_line for i in b.items):
        return True
    # code the agent itself read through get_file / get_slice / resolve_dependency
    return any(r.path == file and r.start_line is not None and r.end_line is not None
               and r.start_line <= start and end <= r.end_line for r in b.files_read)


def validate_span(ctx: RepoContext, span: EvidenceSpan) -> str | None:
    """None if the span is valid evidence, otherwise a short reason."""
    if span.end_line < span.start_line:
        return "end_before_start"
    if span.end_line - span.start_line + 1 > MAX_SPAN_LINES:
        return "span_too_long"
    if not span.quoted_code.strip():
        return "empty_quote"
    if not _in_analysed(ctx, span.file, span.start_line, span.end_line):
        return "outside_analysed_code"
    actual = ctx.read_lines(span.file, span.start_line, span.end_line)
    if actual is None:
        return "lines_not_found"
    if [x.rstrip() for x in split_lines(actual)] != [x.rstrip() for x in split_lines(span.quoted_code)]:
        return "quote_mismatch"
    full = ctx.read_lines(span.file, 1, max(1, len(split_lines(ctx._text(span.file) or ""))))
    exe = executable_lines(full or "")
    if exe is None:
        return "file_not_tokenisable"
    if not any(n in exe for n in range(span.start_line, span.end_line + 1)):
        return "not_executable_code"
    if not has_logic(full or "", span.start_line, span.end_line):
        return "no_logic_in_span"
    return None


def validate_spans(ctx: RepoContext, spans: list[EvidenceSpan]) -> tuple[list[EvidenceSpan], str | None]:
    """All spans must be valid; at most MAX_SPANS and MAX_TOTAL_LINES lines. Returns (spans, reason)."""
    if not spans:
        return [], "no_evidence"
    if len(spans) > MAX_SPANS:
        return [], "too_many_spans"
    if sum(s.end_line - s.start_line + 1 for s in spans) > MAX_TOTAL_LINES:
        return [], "too_many_lines"
    for s in spans:
        why = validate_span(ctx, s)
        if why:
            return [], why
    return spans, None


def route_by_id(ctx: RepoContext, route_id: str | None) -> RouteInfo | None:
    for r in ctx.bundle.routes:
        if f"{r.file}::{r.function}" == route_id:
            return r
    return None


def blockers(ctx: RepoContext, route_id: str | None) -> list[str]:
    """Reasons the code around a route (or around ALL changed routes when route_id is None or unknown) is incomplete.
    Any entry means the deciding control could sit in code that was not read."""
    b = ctx.bundle
    known = route_id is not None and route_by_id(ctx, route_id) is not None
    out = [f"not analysed: {n.path}: {n.reason}" for n in b.not_analysed]
    for u in b.unresolved:
        if not known or route_id in u.affects_routes:
            out.append(u.describe())
    if not known and not b.routes:
        out.append("no route was found in the changed code, so the scope of the check is unknown")
    return out


# ---------------------------------------------------------------------------------------------------------------
# Inert evidence (decision v2). A Satisfied claim must cite code that can actually run and guard the route. Code that is
# provably dead (`if False:`), unreachable (after `return`/`raise`), a guard whose body does nothing (`if bad: pass`),
# or a module-level function that nothing references is NOT evidence of a control, even though it is real executable code.
# Purely structural and conservative: it only ever turns a Satisfied claim into Insufficient Evidence. It cannot prove that
# live code is *correct* (e.g. a comment claiming a check next to an unrelated call): that stays with the independent verifier.
_TERMINAL = (ast.Return, ast.Raise, ast.Continue, ast.Break)


def _never_true(test: ast.expr) -> bool:
    if isinstance(test, ast.Constant):
        return not test.value
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        return any(_never_true(v) for v in test.values)
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
        return all(_never_true(v) for v in test.values)
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not) and isinstance(test.operand, ast.Constant):
        return bool(test.operand.value)
    return False


def _always_true(test: ast.expr) -> bool:
    return isinstance(test, ast.Constant) and bool(test.value)


def _does_nothing(body: list[ast.stmt]) -> bool:
    return all(isinstance(x, ast.Pass) or (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant)) for x in body)


def _block_of(parent: ast.AST, node: ast.stmt) -> tuple[str, list[ast.stmt]] | None:
    for field in ("body", "orelse", "finalbody"):
        block = getattr(parent, field, None)
        if isinstance(block, list) and any(x is node for x in block):
            return field, block
    return None


def _references(ctx: RepoContext, name: str, own_def: ast.AST) -> bool:
    own = {id(n) for n in ast.walk(own_def)}
    for path in ctx.bundle.analysed:
        text = ctx._text(path)
        if not text:
            return True                                    # cannot read it: cannot prove the function is unused
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return True
        for n in ast.walk(tree):
            if id(n) in own:
                continue
            if (isinstance(n, ast.Name) and n.id == name) or (isinstance(n, ast.Attribute) and n.attr == name):
                return True
            if isinstance(n, ast.alias) and name in (n.name, n.asname):
                return True
    return False


def inert_reason(ctx: RepoContext, span: EvidenceSpan) -> str | None:
    """A short reason if the cited lines are provably inert code, otherwise None. Fails closed on a parse error."""
    text = ctx._text(span.file)
    if text is None:
        return "file_unreadable"
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return "file_not_parseable"
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt):
            continue
        if not (node.lineno <= span.end_line and (node.end_lineno or node.lineno) >= span.start_line):
            continue
        # a statement that merely CONTAINS the span (an enclosing def/if) is judged through its own children
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.If, ast.While, ast.For, ast.With, ast.Try)) \
                and node.lineno < span.start_line and (node.end_lineno or 0) >= span.end_line:
            continue
        child: ast.AST = node
        while child in parents:
            parent = parents[child]
            if isinstance(parent, (ast.If, ast.While)) and isinstance(child, ast.stmt):
                where = _block_of(parent, child)
                if where and where[0] == "body" and _never_true(parent.test):
                    return "dead_branch"
                if where and where[0] == "orelse" and isinstance(parent, ast.If) and _always_true(parent.test):
                    return "dead_branch"
            if isinstance(child, ast.stmt):
                where = _block_of(parent, child)
                if where:
                    idx = next(i for i, x in enumerate(where[1]) if x is child)
                    if any(isinstance(x, _TERMINAL) for x in where[1][:idx]):
                        return "unreachable_code"
            child = parent
        if isinstance(node, ast.If) and _does_nothing(node.body) and not node.orelse and span.start_line <= node.lineno:
            return "guard_does_nothing"
        if isinstance(node, ast.If) and _never_true(node.test) and span.start_line <= node.lineno <= span.end_line:
            return "guard_never_true"
    # the function that holds the cited lines must be reachable from somewhere
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno <= span.start_line <= (node.end_lineno or node.lineno):
            if isinstance(parents.get(node), ast.Module) and not node.decorator_list and not node.name.startswith("__") \
                    and not _references(ctx, node.name, node):
                return "function_never_used"
    return None


def inert_evidence(ctx: RepoContext, spans: list[EvidenceSpan]) -> str | None:
    from securespec.config import settings
    if not settings.inert_evidence_check:                 # decision v1 (the measured S run 1); see config.py
        return None
    for s in spans:
        why = inert_reason(ctx, s)
        if why:
            return why
    return None
