from pathlib import Path

import pytest

from securespec.context import ChangedFile, ContextBudget, DictSource, LocalDirSource, build_context
from securespec.context.models import ContextBundle

FIXTURE = Path(__file__).parent / "fixtures" / "idor_app"


@pytest.fixture(scope="module")
def ctx():
    return build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py"),
                                                   ChangedFile(path="app/routers/admin.py")], commit="abc123")


def _items(ctx):
    return {(i.file, i.symbol): i for i in ctx.bundle.items}


def test_routes_extracted_with_own_and_inherited_dependencies(ctx):
    r = {x.function: x for x in ctx.bundle.routes}
    assert {d.symbol for d in r["read_invoice"].dependencies} == {"get_db", "get_current_user"}
    assert r["read_invoice"].inherited_dependencies == []
    assert [d.symbol for d in r["delete_invoice"].inherited_dependencies] == ["require_admin"]
    assert r["read_invoice"].path_params == ["invoice_id"]


def test_dependency_chain_is_followed_to_depth_two(ctx):
    items = _items(ctx)
    assert items[("app/deps.py", "get_current_user")].depth == 1
    assert items[("app/security.py", "decode_token")].depth == 2        # referenced by get_current_user
    assert items[("app/deps.py", "oauth2_scheme")].depth == 2
    assert ("app/models.py", "Invoice") in items and ("app/helpers.py", "is_owner") in items
    assert max(i.depth for i in ctx.bundle.items) == 2


def test_depth_limit_is_respected():
    ctx = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")],
                        budget=ContextBudget(max_depth=1))
    assert ("app/security.py", "decode_token") not in _items(ctx)


def test_entrypoint_and_middleware_are_included(ctx):
    items = _items(ctx)
    assert ("app/middleware.py", "AuditMiddleware") in items
    assert any(i.kind == "entrypoint" and i.file == "app/main.py" for i in ctx.bundle.items)


def test_only_slices_of_context_files_are_included(ctx):
    deps_item_lines = sum(i.end_line - i.start_line + 1 for i in ctx.bundle.items if i.file == "app/deps.py")
    full = len((FIXTURE / "app/deps.py").read_text().splitlines())
    assert deps_item_lines < full


def test_files_read_lists_changed_and_context_files(ctx):
    reasons = {f.path: f.reason for f in ctx.bundle.files_read}
    assert reasons["app/routers/invoices.py"] == "changed file"
    assert reasons["app/deps.py"].startswith("context:")
    assert ctx.bundle.searched and ctx.bundle.searched[0].action == "resolve"


def test_bundle_is_json_roundtrippable_and_holds_no_function_bodies(ctx):
    raw = ctx.bundle.model_dump_json()
    assert ContextBundle.model_validate_json(raw) == ctx.bundle
    assert "payload[" not in raw and "invoice.owner_id == user.id" not in raw      # code bodies are not stored


def test_limits_are_applied_and_skipped_files_are_listed():
    files = {f"app/m{i}.py": "x = 1\n" for i in range(11)}
    files["README.md"] = "hello"
    ctx = build_context(DictSource(files), [ChangedFile(path=p) for p in files])
    reasons = {n.path: n.reason for n in ctx.bundle.not_analysed}
    assert len(ctx.bundle.analysed) == 10
    assert reasons["README.md"] == "not a Python file"
    assert list(reasons.values()).count("file limit reached") == 1


def test_missing_file_traversal_and_syntax_error_are_not_analysed():
    ctx = build_context(DictSource({"ok.py": "x = 1\n", "bad.py": "def f(:\n"}),
                        [ChangedFile(path=p) for p in ("ok.py", "bad.py", "gone.py", "../etc/passwd")])
    r = {n.path: n.reason for n in ctx.bundle.not_analysed}
    assert ctx.bundle.analysed == ["ok.py"]
    assert "syntax error" in r["bad.py"] and "not found" in r["gone.py"] and "escapes" in r["../etc/passwd"]


def test_snippet_mode_router_that_is_never_included_is_flagged():
    code = ("from fastapi import APIRouter\nrouter = APIRouter()\n\n"
            "@router.get('/x/{i}')\ndef x(i: int): return i\n")
    ctx = build_context(DictSource({"snippet.py": code}), [ChangedFile(path="snippet.py")])
    assert any("not included in any app" in u.reason for u in ctx.bundle.unresolved)


def test_snippet_with_app_has_no_router_warning():
    code = "from fastapi import FastAPI\napp = FastAPI()\n\n@app.get('/x')\ndef x(): ...\n"
    ctx = build_context(DictSource({"snippet.py": code}), [ChangedFile(path="snippet.py")])
    assert ctx.bundle.unresolved == []


def test_external_dependency_is_unresolved_not_silently_ignored():
    code = ("from fastapi import FastAPI, Depends\nfrom fastapi_users import current_user\napp = FastAPI()\n\n"
            "@app.get('/me')\ndef me(u=Depends(current_user)): ...\n")
    ctx = build_context(DictSource({"main.py": code}), [ChangedFile(path="main.py")])
    u = ctx.bundle.unresolved
    assert [x.name for x in u] == ["current_user"] and "third-party package 'fastapi_users'" in u[0].reason


def test_dynamic_dependency_is_unresolved_but_lambda_is_not():
    code = ("from fastapi import FastAPI, Depends\napp = FastAPI()\nTABLE = {}\n\n"
            "@app.get('/a')\ndef a(u=Depends(TABLE['x'])): ...\n"
            "@app.get('/b')\ndef b(u=Depends(lambda: 1)): ...\n")
    ctx = build_context(DictSource({"main.py": code}), [ChangedFile(path="main.py")])
    assert len(ctx.bundle.unresolved) == 1 and "dynamic" in ctx.bundle.unresolved[0].reason


def test_dependency_in_missing_repo_module_is_unresolved():
    files = {"app/__init__.py": "", "app/main.py": ("from fastapi import FastAPI, Depends\nfrom app.auth import user\n"
                                                    "app = FastAPI()\n@app.get('/')\ndef f(u=Depends(user)): ...\n")}
    ctx = build_context(DictSource(files), [ChangedFile(path="app/main.py")])
    assert "looks like repository code" in ctx.bundle.unresolved[0].reason


def test_budget_exhaustion_is_reported_not_hidden():
    ctx = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")],
                        budget=ContextBudget(max_context_bytes=120))
    assert ctx.bundle.context_truncated and ctx.bundle.context_bytes <= 120
    assert any("limit reached" in u.reason for u in ctx.bundle.unresolved)


def test_oversized_symbol_is_reported():
    ctx = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")],
                        budget=ContextBudget(max_item_bytes=30))
    assert any("too large" in u.reason for u in ctx.bundle.unresolved)


def test_assumptions_are_carried_through():
    ctx = build_context(DictSource({"a.py": "x = 1\n"}), [ChangedFile(path="a.py")],
                        assumptions=["authentication is enforced by an API gateway"])
    assert ctx.bundle.assumptions == ["authentication is enforced by an API gateway"]


def test_class_based_dependency_follows_call_method():
    code = ("from fastapi import FastAPI, Depends\nfrom helpers import verify\napp = FastAPI()\n\n"
            "class Auth:\n    def __call__(self, token: str):\n        return verify(token)\n\n"
            "@app.get('/x')\ndef x(a: Auth = Depends()): ...\n")
    ctx = build_context(DictSource({"main.py": code, "helpers.py": "def verify(t): ...\n"}), [ChangedFile(path="main.py")])
    assert ("helpers.py", "verify") in _items(ctx)          # reached through Auth.__call__ at depth 2


def test_unparseable_dependency_module_is_unresolved_not_empty():
    """Regression: a context file that fails to parse used to look like a file with no dependencies."""
    files = {"app/__init__.py": "", "app/deps.py": "def broken(:\n",
             "app/main.py": ("from fastapi import FastAPI\nfrom typing import Annotated\nfrom app.deps import CurrentUser\n"
                             "app = FastAPI()\n@app.get('/me')\ndef me(u: CurrentUser): ...\n")}
    ctx = build_context(DictSource(files), [ChangedFile(path="app/main.py")])
    assert any("could not be parsed" in u.reason and u.name == "CurrentUser" for u in ctx.bundle.unresolved)
    assert any("could not be parsed" in n and "app/deps.py" in n for n in ctx.bundle.notes)


def test_unparseable_depends_target_is_unresolved():
    files = {"app/__init__.py": "", "app/auth.py": "def broken(:\n",
             "app/main.py": ("from fastapi import FastAPI, Depends\nfrom app.auth import user\napp = FastAPI()\n"
                             "@app.get('/')\ndef f(u=Depends(user)): ...\n")}
    ctx = build_context(DictSource(files), [ChangedFile(path="app/main.py")])
    by_name = {u.name: u for u in ctx.bundle.unresolved}
    assert set(by_name) == {"user", "app/auth.py"}                      # the Depends target, and the broken file itself
    assert "could not be parsed" in by_name["user"].reason and by_name["app/auth.py"].kind == "unparsed_file"


def test_non_python_changed_files_are_never_read():
    class Spy(DictSource):
        reads = []

        def read(self, path):
            Spy.reads.append(path)
            return super().read(path)

    ctx = build_context(Spy({"a.py": "x = 1\n", ".env": "SECRET=1", "README.md": "hi"}),
                        [ChangedFile(path=p) for p in ("a.py", ".env", "README.md")])
    assert Spy.reads.count(".env") == 0 and Spy.reads.count("README.md") == 0
    assert {n.path: n.reason for n in ctx.bundle.not_analysed} == {".env": "not a Python file", "README.md": "not a Python file"}


# ---------------------------------------------------------------- shared 80 KB budget (Table 14)
from securespec.limits import MAX_BYTES  # noqa: E402


def test_changed_files_and_context_share_one_80kb_total():
    b = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")]).bundle
    assert b.byte_limit == MAX_BYTES == 80 * 1024
    assert b.changed_bytes == len((FIXTURE / "app/routers/invoices.py").read_text(encoding="utf-8").encode())   # LF-normalised, as on Linux/CI
    assert b.context_bytes > 0 and b.changed_bytes + b.context_bytes <= MAX_BYTES


def test_context_gets_only_what_the_changed_files_leave():
    base = ("from fastapi import FastAPI, Depends\nfrom deps import get_user\napp = FastAPI()\n\n"
            "@app.get('/x')\ndef x(u=Depends(get_user)): ...\n")
    pad = "# " + "p" * 118 + "\n"
    n = (MAX_BYTES - 5 - len(base)) // len(pad)
    last = MAX_BYTES - 5 - len(base) - n * len(pad)
    code = base + pad * n + "#" + "p" * (last - 2) + "\n"
    assert len(code.encode()) == MAX_BYTES - 5
    ctx = build_context(DictSource({"main.py": code, "deps.py": "def get_user():\n    return 1\n"}),
                        [ChangedFile(path="main.py", changed_lines=10)])
    b = ctx.bundle
    assert b.analysed == ["main.py"] and b.context_truncated and b.items == []
    assert b.changed_bytes + b.context_bytes <= MAX_BYTES
    assert [(u.name, u.kind, u.referenced_by) for u in b.unresolved] == [("get_user", "budget_limit", "x")]


def test_a_changed_file_that_alone_exceeds_the_limit_is_not_analysed():
    ctx = build_context(DictSource({"big.py": "x = 1\n" + "# " + "p" * 100 + "\n" * 1 + ("#" + "p" * 200 + "\n") * 420}),
                        [ChangedFile(path="big.py", changed_lines=10)])
    assert ctx.bundle.analysed == [] and ctx.bundle.not_analysed[0].reason == "size limit reached"


# ---------------------------------------------------------------- Unresolved contract for the verification agent
def test_unresolved_has_kind_referenced_by_and_a_missing_context_line():
    code = ("from fastapi import FastAPI, Depends\nfrom fastapi_users import current_user\napp = FastAPI()\nTABLE = {}\n\n"
            "@app.get('/me')\ndef me(u=Depends(current_user), v=Depends(TABLE['x'])): ...\n")
    ctx = build_context(DictSource({"main.py": code}), [ChangedFile(path="main.py")])
    by_kind = {u.kind: u for u in ctx.bundle.unresolved}
    assert set(by_kind) == {"external_package", "dynamic_expression"}
    u = by_kind["external_package"]
    assert (u.name, u.file, u.line, u.referenced_by) == ("current_user", "main.py", 7, "me")
    assert u.describe() == ("current_user (written in main.py:7, used by me): "
                            "third-party package 'fastapi_users' (not in the repository)")
    assert ctx.missing_context() == [x.describe() for x in ctx.bundle.unresolved]


def test_depth_two_unresolved_names_the_function_that_references_it():
    files = {"auth.py": ("from fastapi import Depends\nfrom vendor_sso import check\n\n"
                         "def get_user(token=Depends(check)):\n    return token\n"),
             "main.py": ("from fastapi import FastAPI, Depends\nfrom auth import get_user\napp = FastAPI()\n\n"
                         "@app.get('/x')\ndef x(u=Depends(get_user)): ...\n")}
    ctx = build_context(DictSource(files), [ChangedFile(path="main.py")])
    (u,) = ctx.bundle.unresolved
    assert (u.name, u.file, u.kind, u.referenced_by) == ("check", "auth.py", "external_package", "get_user")


def test_every_unresolved_scenario_has_a_specific_kind():
    scenarios = {
        "router_not_included": ({"s.py": "from fastapi import APIRouter\nrouter = APIRouter()\n@router.get('/x')\ndef x(): ...\n"}, "s.py"),
        "unparsed_file": ({"app/__init__.py": "", "app/auth.py": "def b(:\n",
                           "app/m.py": "from fastapi import FastAPI, Depends\nfrom app.auth import u\napp = FastAPI()\n@app.get('/')\ndef f(a=Depends(u)): ...\n"}, "app/m.py"),
        "missing_module": ({"app/__init__.py": "",
                            "app/m.py": "from fastapi import FastAPI, Depends\nfrom app.auth import u\napp = FastAPI()\n@app.get('/')\ndef f(a=Depends(u)): ...\n"}, "app/m.py"),
        "alias_hidden": ({"app/__init__.py": "", "app/deps.py": "def b(:\n",
                          "app/m.py": "from fastapi import FastAPI\nfrom app.deps import CurrentUser\napp = FastAPI()\n@app.get('/')\ndef f(a: CurrentUser): ...\n"}, "app/m.py"),
        "unknown_name": ({"m.py": "from fastapi import FastAPI, Depends\napp = FastAPI()\n@app.get('/')\ndef f(a=Depends(never_defined)): ...\n"}, "m.py"),
    }
    for expected, (files, changed) in scenarios.items():
        kinds = {u.kind for u in build_context(DictSource(files), [ChangedFile(path=changed)]).bundle.unresolved}
        assert expected in kinds and "other" not in kinds, (expected, kinds)


def test_symbol_too_large_has_its_own_kind():
    ctx = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")],
                        budget=ContextBudget(max_item_bytes=30))
    assert {u.kind for u in ctx.bundle.unresolved} == {"symbol_too_large"}


# ---------------------------------------------------------------- affects_routes (transitive attribution)
_SSO = {"auth.py": ("from fastapi import Depends\nfrom vendor_sso import check\n\n"
                    "def get_user(token=Depends(check)):\n    return token\n"),
        "main.py": ("from fastapi import FastAPI, Depends\nfrom auth import get_user\napp = FastAPI()\n\n"
                    "@app.get('/a')\ndef route_a(u=Depends(get_user)): ...\n"
                    "@app.get('/b')\ndef route_b(u=Depends(get_user)): ...\n"
                    "@app.get('/c')\ndef route_c(): ...\n")}


def test_unresolved_below_a_shared_helper_affects_every_route_that_reaches_it():
    """Regression: referenced_by is only the immediate referrer (get_user); routes A and B must both be flagged."""
    (u,) = build_context(DictSource(_SSO), [ChangedFile(path="main.py")]).bundle.unresolved
    assert u.referenced_by == "get_user"
    assert u.affects_routes == ["main.py::route_a", "main.py::route_b"]          # not route_c


def test_direct_unresolved_affects_only_its_own_route():
    code = ("from fastapi import FastAPI, Depends\nfrom vendor import check\napp = FastAPI()\n\n"
            "@app.get('/a')\ndef a(u=Depends(check)): ...\n@app.get('/b')\ndef b(): ...\n")
    (u,) = build_context(DictSource({"main.py": code}), [ChangedFile(path="main.py")]).bundle.unresolved
    assert u.affects_routes == ["main.py::a"]


def test_same_function_name_in_two_files_is_told_apart_by_file():
    mk = lambda dep: ("from fastapi import APIRouter, FastAPI, Depends\nfrom vendor import check\napp = FastAPI()\n\n"
                      f"@app.get('/x')\ndef read({dep}): ...\n")
    ctx = build_context(DictSource({"one.py": mk("u=Depends(check)"), "two.py": mk("")}),
                        [ChangedFile(path="one.py"), ChangedFile(path="two.py")])
    assert ctx.bundle.unresolved[0].affects_routes == ["one.py::read"]


def test_helper_defined_in_the_changed_file_still_links_routes_to_what_it_leads_to():
    code = ("from fastapi import FastAPI, Depends\nfrom vendor_sso import check\napp = FastAPI()\n\n"
            "def local_user(t=Depends(check)):\n    return t\n\n"
            "@app.get('/a')\ndef a(u=Depends(local_user)): ...\n@app.get('/b')\ndef b(): ...\n")
    (u,) = build_context(DictSource({"main.py": code}), [ChangedFile(path="main.py")]).bundle.unresolved
    assert (u.referenced_by, u.affects_routes) == ("local_user", ["main.py::a"])


def test_class_dependency_chain_is_attributed():
    files = {"helpers.py": "from vendor import verify\n\ndef run(t):\n    return verify(t)\n",
             "main.py": ("from fastapi import FastAPI, Depends\nfrom helpers import run\napp = FastAPI()\n\n"
                         "class Auth:\n    def __call__(self, t: str):\n        return run(t)\n\n"
                         "@app.get('/x')\ndef x(a: Auth = Depends()): ...\n@app.get('/y')\ndef y(): ...\n")}
    ctx = build_context(DictSource(files), [ChangedFile(path="main.py")])
    # 'verify' is an unrelated third-party call (not followed, not reported); the point is the chain resolves
    assert ("helpers.py", "run") in {(i.file, i.symbol) for i in ctx.bundle.items}


def test_router_not_included_affects_only_routes_on_that_router():
    code = ("from fastapi import APIRouter, FastAPI\napp = FastAPI()\nrouter = APIRouter()\n\n"
            "@router.get('/r')\ndef on_router(): ...\n@app.get('/a')\ndef on_app(): ...\n")
    (u,) = build_context(DictSource({"m.py": code}), [ChangedFile(path="m.py")]).bundle.unresolved
    assert u.kind == "router_not_included" and u.affects_routes == ["m.py::on_router"]


def test_every_unresolved_entry_affects_at_least_one_route_in_the_fixture_and_snippets():
    for files, changed in [(_SSO, "main.py")]:
        for u in build_context(DictSource(files), [ChangedFile(path=changed)]).bundle.unresolved:
            assert u.affects_routes


# ---- repository code the retriever could not read must be a machine-readable blocker, not only a note ----
def _routes_repo(extra):
    files = {
        "app/routes.py": ("from fastapi import APIRouter\nrouter = APIRouter()\n@router.get('/invoices/{invoice_id}')\n"
                          "def get_invoice(invoice_id: int):\n    return {'id': invoice_id}\n"),
        "app/main.py": "from fastapi import FastAPI\nfrom app.routes import router\napp = FastAPI()\napp.include_router(router)\n",
    }
    files.update(extra)
    return files


def test_unparseable_repository_file_is_an_unresolved_blocker_for_every_route():
    ctx = build_context(DictSource(_routes_repo({"app/auth_middleware.py": "class A:\n    pass\ndef broken(:\n"})),
                        [ChangedFile(path="app/routes.py")])
    entries = [u for u in ctx.bundle.unresolved if u.kind == "unparsed_file"]
    assert [u.file for u in entries] == ["app/auth_middleware.py"]
    assert entries[0].affects_routes == ["app/routes.py::get_invoice"]
    assert "app/auth_middleware.py" in ctx.missing_context()[0]


def test_repository_files_beyond_the_index_limits_are_blockers(monkeypatch):
    from securespec.context import repo_index
    monkeypatch.setattr(repo_index, "MAX_INDEX_FILES", 2)
    extra = {f"app/extra{i}.py": "x = 1\n" for i in range(5)}
    ctx = build_context(DictSource(_routes_repo(extra)), [ChangedFile(path="app/routes.py")])
    kinds = [u.kind for u in ctx.bundle.unresolved]
    assert "not_indexed" in kinds
    assert all(u.affects_routes == ["app/routes.py::get_invoice"] for u in ctx.bundle.unresolved if u.kind == "not_indexed")


def test_oversized_repository_file_is_a_blocker(monkeypatch):
    from securespec.context import repo_index
    monkeypatch.setattr(repo_index, "MAX_INDEX_FILE_BYTES", 50)
    big = {"app/big.py": "x = 1\n" + "# padding\n" * 20}
    ctx = build_context(DictSource(_routes_repo(big)), [ChangedFile(path="app/routes.py")])
    assert any(u.kind == "not_indexed" and u.file == "app/big.py" for u in ctx.bundle.unresolved)


def test_clean_repository_has_no_global_blockers():
    ctx = build_context(DictSource(_routes_repo({})), [ChangedFile(path="app/routes.py")])
    assert not [u for u in ctx.bundle.unresolved if u.kind in ("unparsed_file", "not_indexed")]


def test_name_imported_from_a_missing_repository_module_is_unresolved():
    """settings.jwt_algs decides the control but app/config.py is not in the snapshot: it must block a Satisfied."""
    from securespec.context import ChangedFile, DictSource, build_context
    code = ("import jwt\nfrom fastapi import FastAPI\nfrom app.config import settings\napp = FastAPI()\n\n\n"
            "@app.get('/me')\ndef me(t: str):\n    return jwt.decode(t, settings.key, algorithms=settings.algs)\n")
    ctx = build_context(DictSource({"app/main.py": code, "app/__init__.py": ""}), [ChangedFile(path="app/main.py")])
    names = {u.name: u for u in ctx.bundle.unresolved}
    assert "settings" in names and names["settings"].kind == "missing_module"
    assert "app/main.py::me" in names["settings"].affects_routes
