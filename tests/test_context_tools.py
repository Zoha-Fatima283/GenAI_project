from pathlib import Path

import numpy as np
import pytest

from securespec.context import ChangedFile, LocalDirSource, ToolError, build_context
from securespec.context.tools import is_readable_path

FIXTURE = Path(__file__).parent / "fixtures" / "idor_app"


@pytest.fixture
def ctx():
    return build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")], commit="abc123")


class FakeEmbedder:
    """Deterministic bag-of-hashed-words vectors, so dense search runs offline."""
    calls = 0

    def encode(self, texts, is_query=False):
        FakeEmbedder.calls += 1
        out = np.zeros((len(texts), 32), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in t.lower().replace("_", " ").split():
                out[i, hash(w) % 32] += 1
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def test_get_file_numbers_lines_and_logs(ctx):
    out = ctx.get_file("app/helpers.py")
    assert out.splitlines()[0] == "   1| def is_owner(invoice, user) -> bool:"
    assert ctx.bundle.searched[-1].action == "get_file"
    assert ctx.bundle.files_read[-1].reason == "agent:get_file"


@pytest.mark.parametrize("path", ["../secret.py", "/etc/passwd", "app/../../x.py", "C:/x.py", ""])
def test_unsafe_paths_are_refused(ctx, path):
    with pytest.raises(ToolError):
        ctx.get_file(path)


@pytest.mark.parametrize("path,ok", [("app/a.py", True), ("pyproject.toml", True), (".env.example", True),
                                     (".env", False), ("cfg/.env.production", False), ("certs/server.pem", False),
                                     ("a/id_rsa", False), (".git/config", False), ("logo.png", False),
                                     ("aws/credentials", False)])
def test_secret_and_binary_files_are_not_readable(path, ok):
    assert is_readable_path(path) is ok


def test_secret_file_is_refused_even_if_present(tmp_path):
    (tmp_path / ".env").write_text("SECRET=1")
    (tmp_path / "a.py").write_text("x = 1\n")
    c = build_context(LocalDirSource(tmp_path), [ChangedFile(path="a.py")])
    with pytest.raises(ToolError, match="cannot be read"):
        c.get_file(".env")


def test_get_file_not_found_and_too_large(ctx, tmp_path):
    with pytest.raises(ToolError, match="not found"):
        ctx.get_file("app/nope.py")
    (tmp_path / "big.py").write_text("x = 1\n" * 5000)
    c = build_context(LocalDirSource(tmp_path), [ChangedFile(path="big.py")])
    with pytest.raises(ToolError, match="get_slice"):
        c.get_file("big.py")


def test_get_slice_bounds(ctx):
    assert ctx.get_slice("app/helpers.py", 2, 2).strip().startswith("2|")
    assert ctx.get_slice("app/helpers.py", 1, 99).count("\n") == 1          # clamped to the file length
    for bad in [(0, 3), (5, 2), (1, 500)]:
        with pytest.raises(ToolError):
            ctx.get_slice("app/helpers.py", *bad)
    with pytest.raises(ToolError, match="only 2 lines"):
        ctx.get_slice("app/helpers.py", 10, 12)


def test_read_budget_is_enforced():
    c = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")], )
    c._budget_left = 100
    with pytest.raises(ToolError, match="budget"):
        c.get_file("app/deps.py")


def test_list_routes(ctx):
    r = ctx.list_routes()
    assert {x["function"] for x in r} == {"read_invoice", "read_my_invoice"}
    admin = ctx.list_routes("app/routers/admin.py")
    assert admin[0]["inherited_dependencies"][0]["symbol"] == "require_admin"


def test_resolve_dependency_returns_source_and_its_own_dependencies(ctx):
    r = ctx.resolve_dependency("get_current_user", from_file="app/deps.py")      # DependencyRef.file
    d = r["definitions"][0]
    assert r["status"] == "repo" and d["file"] == "app/deps.py" and "decode_token(token)" in d["source"]
    assert set(d["depends_on"]) == {"oauth2_scheme", "get_db"}


def test_resolve_dependency_falls_back_by_name_only_when_unknown_in_that_file(ctx):
    r = ctx.resolve_dependency("get_current_user", from_file="app/routers/invoices.py")   # only the alias is imported there
    assert r["definitions"][0]["file"] == "app/deps.py" and "matched by name" in r["note"]


def test_resolve_dependency_reports_external_and_missing(ctx):
    r = ctx.resolve_dependency("HTTPException", from_file="app/routers/invoices.py")
    assert r["status"] == "external" and r["definitions"] == []
    assert ctx.resolve_dependency("nonexistent_name")["status"] == "missing"
    assert ctx.resolve_dependency("is_owner")["definitions"][0]["file"] == "app/helpers.py"       # no from_file


def test_find_definition_and_callers(ctx):
    assert ctx.find_definition("Invoice")[0]["file"] == "app/models.py"
    assert ctx.find_callers("decode_token")[0]["enclosing"] == "get_current_user"
    assert ctx.find_callers("does_not_exist") == []


def test_search_repo_bm25_finds_the_ownership_helper(ctx):
    hits = ctx.search_repo("check invoice owner id equals user id")
    assert hits[0]["symbol"] == "is_owner" and "owner_id" in hits[0]["snippet"]
    assert ctx.search_repo("") == []


def test_search_repo_camel_case_identifiers():
    from securespec.context import DictSource
    c = build_context(DictSource({"a.py": "def getCurrentUser(): ...\ndef other(): ...\n"}), [ChangedFile(path="a.py")])
    assert c.search_repo("current user")[0]["symbol"] == "getCurrentUser"


def test_search_repo_dense_and_cache(tmp_path):
    c = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")], commit="deadbeef",
                      embedder=FakeEmbedder(), cache_dir=tmp_path)
    assert c.search_repo("owner of the invoice")
    assert (tmp_path / "code_deadbeef.npz").exists()
    before = FakeEmbedder.calls
    c2 = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")], commit="deadbeef",
                       embedder=FakeEmbedder(), cache_dir=tmp_path)
    c2.search_repo("owner of the invoice")
    assert FakeEmbedder.calls == before + 1          # only the query was embedded; documents came from the cache


def test_cache_key_cannot_escape_cache_dir(tmp_path):
    c = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")], commit="../../evil",
                      embedder=FakeEmbedder(), cache_dir=tmp_path / "cache")
    c.search_repo("owner")
    assert all(p.is_relative_to(tmp_path / "cache") for p in tmp_path.rglob("*.npz"))


def test_semgrep_none_means_not_run_not_clean(ctx):
    assert ctx.get_semgrep_findings("v5.0.0-8.2.1") is None
    ctx.semgrep_hook = lambda rid: []
    assert ctx.get_semgrep_findings("v5.0.0-8.2.1") == []


def test_read_lines_for_the_evidence_validator(ctx):
    assert ctx.read_lines("app/helpers.py", 2, 2).strip() == "return invoice is not None and invoice.owner_id == user.id"
    assert ctx.read_lines("app/helpers.py", 2, 9) is None          # range outside the file
    assert ctx.read_lines("../x", 1, 1) is None and ctx.read_lines("app/nope.py", 1, 1) is None
    before = len(ctx.bundle.searched)
    ctx.read_lines("app/helpers.py", 1, 1)
    assert len(ctx.bundle.searched) == before                      # validator reads are not agent reads


def test_render_code_has_headers_and_real_line_numbers(ctx):
    out = ctx.render_code()
    assert "### CHANGED FILE app/routers/invoices.py" in out
    assert "### CONTEXT app/deps.py:21-26 get_current_user" in out
    assert "  21| def get_current_user(" in out


def test_agent_read_budget_is_20k_and_per_context(tmp_path):
    from securespec.context.tools import AGENT_READ_BUDGET
    assert AGENT_READ_BUDGET == 20_000
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "f1.py").write_text("y = 1\n" * 2000)       # 12,000 characters
    (tmp_path / "f2.py").write_text("z = 1\n" * 2000)
    c = build_context(LocalDirSource(tmp_path), [ChangedFile(path="a.py")])
    c.get_file("f1.py")
    with pytest.raises(ToolError, match="budget"):
        c.get_file("f2.py")                                  # 12,000 + 12,000 > 20,000
    c2 = build_context(LocalDirSource(tmp_path), [ChangedFile(path="a.py")])
    assert c2.get_file("f2.py")                              # a fresh context has a fresh budget


def test_fork_has_its_own_read_budget_but_shares_the_record(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "f1.py").write_text("y = 1\n" * 2000)       # 12,000 characters
    c = build_context(LocalDirSource(tmp_path), [ChangedFile(path="a.py")])
    f1, f2 = c.fork(), c.fork()
    f1.get_file("f1.py")
    with pytest.raises(ToolError, match="budget"):
        f1.get_file("f1.py")                                 # f1's budget is spent
    assert f2.get_file("f1.py")                              # f2 is unaffected
    assert c.get_file("f1.py")                               # and so is the parent
    assert [r.action for r in c.bundle.searched].count("get_file") == 3     # one shared record
    assert f1.bundle is c.bundle and f1.index is c.index


def test_forks_share_one_search_index():
    c = build_context(LocalDirSource(FIXTURE), [ChangedFile(path="app/routers/invoices.py")])
    f1, f2 = c.fork(), c.fork()
    f1.search_repo("owner")
    f2.search_repo("owner")
    assert c._shared["code_index"] is not None and f1._shared is f2._shared is c._shared
