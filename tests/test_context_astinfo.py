from securespec.context.astinfo import parse_module

SRC = '''
from typing import Annotated
from fastapi import APIRouter, FastAPI, Depends, Security
from app.deps import get_db, CurrentUser, require_role

router = APIRouter(prefix="/x", dependencies=[Depends(get_db)])
app = FastAPI()
CU = Annotated[int, Depends(get_db)]


@router.get("/{item_id}", dependencies=[Depends(require_role("admin"))], response_model=dict)
async def read(item_id: int, user: CurrentUser, db=Depends(get_db), c=Depends(lambda: 1),
               k: Auth = Depends(), s: Annotated[int, Security(get_db)] = 1):
    return helper(item_id)


@router.api_route("/multi", methods=["GET", "POST"])
def multi(): ...


@app.middleware("http")
async def mw(request, call_next):
    return await call_next(request)


app.include_router(router, dependencies=[Depends(require_role)])
app.add_middleware(Audit)


def create_app():
    a = FastAPI()

    @a.post("/n/{id:path}")
    def inner(id): ...
'''


def test_routes_and_dependency_forms():
    m = parse_module("app/x.py", SRC)
    assert m.error is None
    read = next(r for r in m.routes if r.function == "read")
    assert read.methods == ["GET"] and read.path == "/{item_id}" and read.path_params == ["item_id"]
    assert read.is_async and read.response_model == "dict" and read.router == "router"
    deps = {(d.where, d.symbol, d.form) for d in read.dependencies}
    assert ("decorator", "require_role", "factory") in deps          # Depends(require_role("admin"))
    assert ("param:db", "get_db", "name") in deps
    assert ("param:c", None, "inline") in deps                       # lambda
    assert ("param:k", "Auth", "class-annotation") in deps           # Depends() uses the annotation
    assert ("param:s", "get_db", "name") in deps                     # Annotated[..., Security(...)]
    assert any(d.security for d in read.dependencies)
    assert read.calls == ["helper"]


def test_alias_params_are_recorded_not_expanded_here():
    m = parse_module("app/x.py", SRC)
    assert ("user", "CurrentUser") in m.funcs["read"].alias_params
    assert [d.symbol for d in m.aliases["CU"]] == ["get_db"]


def test_other_route_forms():
    m = parse_module("app/x.py", SRC)
    assert next(r for r in m.routes if r.function == "multi").methods == ["GET", "POST"]
    inner = next(r for r in m.routes if r.function == "inner")        # nested in create_app()
    assert inner.methods == ["POST"] and inner.path_params == ["id"]


def test_routers_includes_and_middleware():
    m = parse_module("app/x.py", SRC)
    assert set(m.routers) == {"router", "app", "a"}
    assert [d.symbol for d in m.routers["router"].deps] == ["get_db"]
    inc = m.includes[0]
    assert (inc.target, inc.router_expr, [d.symbol for d in inc.deps]) == ("app", "router", ["require_role"])
    assert {(x.expr, x.how) for x in m.middleware} == {("Audit", "add_middleware"), ("mw", "decorator")}


def test_non_routes_are_not_routes():
    m = parse_module("a.py", "import cache\n@cache.get\ndef f(): ...\n@cache.get('key')\ndef g(): ...\n")
    assert m.routes == []


def test_defs_include_decorators_and_methods():
    m = parse_module("a.py", "@dec\nclass A:\n    def __call__(self): ...\nX = 1\n")
    assert m.defs["A"].start == 1 and m.defs["A.__call__"].kind == "function" and m.defs["X"].kind == "variable"


def test_syntax_error_is_reported_not_raised():
    assert "syntax error" in parse_module("a.py", "def f(:").error
