"""Records produced by the context retriever (F2).

Kept out of schemas.py on purpose: that file is the team's shared interface.
Everything here is JSON-serialisable so a run can be stored in PostgreSQL.
Source code is NOT stored in these records, only locations and reasons
(privacy rule: no full source code is kept after a run).
"""
from typing import List, Literal, Optional

from pydantic import BaseModel


class ChangedFile(BaseModel):
    path: str
    changed_lines: Optional[int] = None      # None -> counted from the file content


class DependencyRef(BaseModel):
    """One Depends()/Security() usage, wherever it was written."""
    expr: str                       # source text, e.g. "Depends(get_current_user)"
    symbol: Optional[str] = None    # dotted name to resolve; None when inline or dynamic
    form: str = "name"              # name | factory | class-annotation | inline | dynamic
    where: str                      # param:<name> | decorator | router:<var> | include_router:<var> | alias:<name>
    file: str                       # file in which the expression is written (names resolve there)
    line: int
    security: bool = False          # Security() rather than Depends()


class ParamInfo(BaseModel):
    name: str
    annotation: Optional[str] = None
    default: Optional[str] = None


class RouteInfo(BaseModel):
    file: str
    function: str
    methods: List[str]
    path: Optional[str] = None
    path_params: List[str] = []
    router: Optional[str] = None            # variable the route is registered on
    start_line: int                         # includes decorators
    end_line: int
    is_async: bool = False
    params: List[ParamInfo] = []
    dependencies: List[DependencyRef] = []            # on the route itself (params, decorator, aliases)
    inherited_dependencies: List[DependencyRef] = []  # router / include_router / app level
    calls: List[str] = []
    response_model: Optional[str] = None


class ContextItem(BaseModel):
    """A piece of repository code added to the analysed context (a slice, not a whole file)."""
    file: str
    symbol: str
    kind: str                       # function | class | variable | entrypoint
    start_line: int
    end_line: int
    reason: str
    depth: int                      # 1 = referenced by changed code, 2 = referenced by a depth-1 item


class FileRead(BaseModel):
    path: str
    reason: str
    lines: int
    bytes_sent: int


class NotAnalysed(BaseModel):
    path: str
    reason: str


UnresolvedKind = Literal[
    "external_package",      # logic lives in a third-party or standard-library package, not in the repository
    "dynamic_expression",    # a Depends() argument that cannot be resolved statically
    "unparsed_file",         # a repository file exists but could not be parsed
    "missing_module",        # looks like repository code, but the module or symbol was not found
    "unknown_name",          # the name is not defined or imported where it is written
    "alias_hidden",          # a parameter type that may hide an Annotated[..., Depends()] alias
    "router_not_included",   # router never included in an app in the indexed code: router-level deps unknown
    "budget_limit",          # context file / byte limit reached before this was read
    "symbol_too_large",      # found, but too large for the context; readable with get_slice
    "other",
]


class Unresolved(BaseModel):
    """Something the code relies on that the retriever could not read.

    Every entry is a place where a deciding control (authentication, ownership check, validation)
    could live. The verification agent must put it in missing_context and must not return
    Satisfied when the deciding control could be inside it. To decide whether an entry matters for
    the route being verified, test membership in `affects_routes`, NOT `referenced_by` (that is only
    the immediate referrer, which may be a helper two levels below the route).
    """
    name: str                       # the symbol or expression as written, e.g. "get_current_user"
    file: str                       # file in which it is WRITTEN (where it is defined is, by definition, unknown)
    line: int
    reason: str                     # human-readable cause
    kind: UnresolvedKind = "other"  # machine-readable cause
    referenced_by: Optional[str] = None   # the function that directly refers to it, e.g. "get_user"
    affects_routes: List[str] = []        # every route whose result depends on it, directly or through helpers and
                                          # dependencies, as "<file>::<function>" (same as RouteInfo.file + function)

    def describe(self) -> str:
        """One line for VerificationResult.missing_context."""
        by = f", used by {self.referenced_by}" if self.referenced_by else ""
        return f"{self.name} (written in {self.file}:{self.line}{by}): {self.reason}"


class SearchRecord(BaseModel):
    action: str                     # resolve | get_file | get_slice | search_repo | ...
    target: str
    outcome: str


class ContextBundle(BaseModel):
    commit: Optional[str] = None
    analysed: List[str] = []
    not_analysed: List[NotAnalysed] = []
    routes: List[RouteInfo] = []
    items: List[ContextItem] = []
    files_read: List[FileRead] = []
    unresolved: List[Unresolved] = []
    searched: List[SearchRecord] = []
    assumptions: List[str] = []
    notes: List[str] = []
    changed_bytes: int = 0          # bytes of changed code sent
    context_bytes: int = 0          # bytes of retrieved context; changed + context <= byte_limit
    byte_limit: int = 0             # shared Table 14 limit (80 KB)
    context_truncated: bool = False
