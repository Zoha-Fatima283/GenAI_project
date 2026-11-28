# Repository context retriever (F2)

Package: `securespec/context/`. Tests: `tests/test_context_*.py` (offline, no API key).

```python
from securespec.context import build_context, ChangedFile, LocalDirSource, DictSource

ctx = build_context(LocalDirSource("path/to/clone"),          # or DictSource({"snippet.py": code})
                    [ChangedFile(path="app/routers/invoices.py")],
                    commit="<sha>", assumptions=run_input.assumptions)
ctx.bundle        # ContextBundle: JSON-serialisable, stores locations and reasons, never source code
ctx.render_code() # changed files + retrieved slices with real line numbers (pass to the model as delimited data)
```

## What it does
1. Applies the Table 14 limits with `limits.select_files` (skipped files are listed as Not analysed).
2. Extracts FastAPI routes: methods, path, parameters, `Depends()` / `Security()` (name, factory, class, lambda,
   `Annotated[...]` aliases), and **inherited** router-level dependencies through `APIRouter(dependencies=)`,
   `include_router(..., dependencies=)` chains and `FastAPI(dependencies=)`.
3. Follows Depends callables, middleware, imported helpers and ORM models to depth 2 and adds code *slices*.
4. Records what it could not read in `bundle.unresolved` and what it searched in `bundle.searched`.

## Budget (Table 14): one shared 80 KB
Changed files come first; retrieved context fills what is left (`ContextBudget.max_total_bytes = limits.MAX_BYTES`).
`bundle.changed_bytes + bundle.context_bytes <= bundle.byte_limit` always holds. When the context does not fit, the
rest is reported as `Unresolved(kind="budget_limit")` and `bundle.context_truncated` is True. Also capped: 15 context
files, 12 KB per item. The agent's own reads (`get_file`, `get_slice`, `resolve_dependency`) are a separate per-requirement
budget (`RepoContext(read_budget=...)`, default 20,000 characters, agreed with ZF while cost per run is measured) and are NOT part of the 80 KB.

## Python version (PENDING: ZF is checking Semgrep on 3.14; proposal and Docker stay unchanged until confirmed)
One version everywhere (Dockerfile, CI, README, proposal). Repositories written for a newer Python than the one running
Ship It? cannot be parsed, so the newest supported version is also the safest. Checked: Semgrep 1.187 requires >=3.10 and
lists 3.14 as its newest; torch, numpy, psycopg-binary and pydantic-core ship 3.14 wheels. All tests pass on 3.12 and 3.14,
and on 3.14 the full-stack-fastapi-template (which needs 3.14 syntax) parses completely.

## Contract for the verification agent
`bundle.unresolved` is a list of `Unresolved`, each a place where a deciding control could live:

| field | meaning |
|---|---|
| `name` | the symbol or expression as written, e.g. `get_current_user`, `Depends(TABLE['x'])` |
| `file`, `line` | where it is WRITTEN (where it is defined is unknown, that is the point) |
| `reason` | human-readable cause |
| `kind` | `external_package` `dynamic_expression` `unparsed_file` `missing_module` `unknown_name` `alias_hidden` `router_not_included` `budget_limit` `symbol_too_large` `other` |
| `referenced_by` | the function that directly refers to it, e.g. `get_user`. For display only: it may be a helper two levels below the route |
| `affects_routes` | every route whose result depends on it, directly or through helpers and dependencies, as `"<file>::<function>"` (matches `RouteInfo.file` + `RouteInfo.function`). **Use this, not `referenced_by`, to decide whether an entry matters for the route being verified** |

- `Unresolved.describe()` gives one line for `VerificationResult.missing_context`; `ctx.missing_context()` returns all of them.
- Rule agreed with ZF: never return Satisfied (and downgrade "control missing" Violated claims) when the route being verified is in an entry's `affects_routes`. Files in `bundle.not_analysed` get the same rule, for the whole run.
- `bundle.not_analysed` (files skipped by the Table 14 limits, non-Python files, syntax errors) can also hold the control and
  should be treated the same way. `kind="symbol_too_large"` entries can be read with `get_slice`.
- `ctx.get_semgrep_findings()` returns `None` when Semgrep did not run. `None` is not "no findings".
- Tools (read-only, raise `ToolError` with a message the model can read): `get_file`, `get_slice`, `list_routes`,
  `resolve_dependency`, `find_definition`, `find_callers`, `search_repo`, `get_semgrep_findings`.
- `ctx.read_lines(path, start, end)` is for the evidence validator: same source the agent saw, not budgeted, not logged.
- `get_file` / `get_slice` refuse key files, real `.env` files and VCS internals.

## Still open
- Third-party calls are not followed (for example `fastapi_users`); a `Depends()` on one is reported as `external_package`.
- Whether the agent read budget should also count toward the 80 KB (ZF to decide; it affects cost per call).
