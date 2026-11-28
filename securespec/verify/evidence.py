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
