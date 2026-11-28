from pathlib import Path

import pytest

from securespec.context.repo_index import RepoIndex
from securespec.context.sources import DictSource, LocalDirSource

FIXTURE = Path(__file__).parent / "fixtures" / "idor_app"


@pytest.fixture(scope="module")
def idx():
    return RepoIndex(LocalDirSource(FIXTURE))


def test_resolve_import_chain(idx):
    r = idx.resolve_name("app/routers/invoices.py", "get_db")
    assert (r.status, r.file, r.qualname, r.kind) == ("repo", "app/deps.py", "get_db", "function")


def test_resolve_module_attribute_via_submodule(idx):
    # main.py: 'from app.routers import invoices' (a submodule, not a symbol), then invoices.router
    r = idx.resolve_name("app/main.py", "invoices.router")
    assert (r.file, r.qualname, r.kind) == ("app/routers/invoices.py", "router", "variable")


def test_external_and_stdlib_are_classified(idx):
    assert idx.resolve_name("app/security.py", "jwt.decode").status == "external"
    assert idx.resolve_name("app/deps.py", "HTTPException").status == "external"
    assert RepoIndex(DictSource({"a.py": "import os\nos.path.join"})).resolve_name("a.py", "os.path.join").status == "stdlib"


def test_missing_repo_module_is_not_called_external():
    idx = RepoIndex(DictSource({"app/a.py": "from app.auth import user\n", "app/__init__.py": ""}))
    r = idx.resolve_name("app/a.py", "user")
    assert r.status == "missing" and "repository code" in r.note


def test_relative_imports_and_reexports():
    idx = RepoIndex(DictSource({
        "pkg/__init__.py": "from .core import helper\n",
        "pkg/core.py": "def helper(): ...\n",
        "pkg/sub/mod.py": "from .. import helper\nfrom ..core import helper as h2\n",
    }))
    assert idx.resolve_name("pkg/sub/mod.py", "helper").file == "pkg/core.py"     # via re-export in __init__
    assert idx.resolve_name("pkg/sub/mod.py", "h2").qualname == "helper"


def test_namespace_package_without_init():
    idx = RepoIndex(DictSource({"svc/auth.py": "def check(): ...\n", "svc/main.py": "from svc import auth\nauth.check()\n"}))
    r = idx.resolve_name("svc/main.py", "auth.check")
    assert (r.file, r.qualname) == ("svc/auth.py", "check")


def test_import_cycle_terminates():
    idx = RepoIndex(DictSource({"a.py": "from b import x\n", "b.py": "from a import x\n"}))
    assert idx.resolve_name("a.py", "x").status in {"unknown", "missing"}


def test_suffix_module_matching_for_src_layout():
    idx = RepoIndex(DictSource({"src/app/deps.py": "def f(): ...\n", "src/app/main.py": "from app.deps import f\n"}))
    assert idx.resolve_name("src/app/main.py", "f").file == "src/app/deps.py"


def test_router_chain_inherits_dependencies_from_include_router(idx):
    deps, nodes, incs = idx.router_chain("app/routers/admin.py", "router")
    assert [(d.symbol, d.file) for d in deps] == [("require_admin", "app/main.py")]
    assert nodes == [("app/routers/admin.py", "router"), ("app/main.py", "app")]
    assert incs[0].line == 10
    assert idx.router_chain("app/routers/invoices.py", "router")[0] == []


def test_annotated_alias_is_expanded_across_files(idx):
    route = next(r for r in idx.routes_in("app/routers/invoices.py") if r.function == "read_invoice")
    assert ("get_current_user", "param:user") in [(d.symbol, d.where) for d in route.dependencies]


def test_router_chain_survives_a_cycle():
    src = {"a.py": "from fastapi import APIRouter\nfrom b import rb\nra = APIRouter()\nra.include_router(rb)\n",
           "b.py": "from fastapi import APIRouter\nfrom a import ra\nrb = APIRouter()\nrb.include_router(ra)\n"}
    idx = RepoIndex(DictSource(src))
    assert len(idx.router_chain("a.py", "ra")[1]) == 2


def test_orm_detection_follows_base_chain():
    idx = RepoIndex(DictSource({"m.py": "from sqlalchemy.orm import DeclarativeBase\nclass B(DeclarativeBase): ...\n"
                                        "class T(B): ...\nclass S(BaseModel): ...\n"}))
    assert idx.is_orm_class("m.py", "T") and not idx.is_orm_class("m.py", "S")


def test_definitions_and_callers(idx):
    assert [(f, d.qualname) for f, d in idx.definitions("is_owner")] == [("app/helpers.py", "is_owner")]
    assert [(f, c.enclosing) for f, c in idx.callers("is_owner")] == [("app/routers/invoices.py", "read_my_invoice")]


def test_oversize_files_are_not_indexed():
    idx = RepoIndex(DictSource({"big.py": "x = 1\n" * 100}), max_file_bytes=50)
    assert "big.py" not in idx.modules and any("not indexed" in n for n in idx.notes)
