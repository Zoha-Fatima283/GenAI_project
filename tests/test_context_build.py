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
    assert [u.name for u in ctx.bundle.unresolved] == ["user"] and "could not be parsed" in ctx.bundle.unresolved[0].reason
