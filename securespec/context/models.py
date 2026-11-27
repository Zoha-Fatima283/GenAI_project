"""Records produced by the context retriever (F2).

Kept out of schemas.py on purpose: that file is the team's shared interface.
Everything here is JSON-serialisable so a run can be stored in PostgreSQL.
Source code is NOT stored in these records, only locations and reasons
(privacy rule: no full source code is kept after a run).
"""
from typing import List, Optional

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


class Unresolved(BaseModel):
    """Something the code relies on that the retriever could not read.

    The verification agent should turn these into Insufficient Evidence
    with a missing-context entry, never into Satisfied.
    """
    name: str
    file: str
    line: int
    reason: str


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
    context_bytes: int = 0
    context_truncated: bool = False
