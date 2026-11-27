# Repository context retriever (F2)

Owner: FtZ. Package: `securespec/context/`. Tests: `tests/test_context_*.py` (offline, no API key).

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
3. Follows Depends callables, middleware, imported helpers and ORM models to depth 2 and adds code *slices*
   under a separate budget (`ContextBudget`: 15 files / 48 KB, 12 KB per item).
4. Records what it could not read in `bundle.unresolved` and what it searched in `bundle.searched`.

## Contract for the verification agent (ZF)
- `bundle.unresolved` entries are decisive-logic gaps: external package, dynamic expression, file that failed
  to parse, router never included, budget reached. They must become **Insufficient Evidence + missing_context**,
  never Satisfied.
- `ctx.get_semgrep_findings()` returns `None` when Semgrep did not run. `None` is not "no findings".
- Tools (all read-only, raise `ToolError` with a message the model can read): `get_file`, `get_slice`,
  `list_routes`, `resolve_dependency`, `find_definition`, `find_callers`, `search_repo`, `get_semgrep_findings`.
- `ctx.read_lines(path, start, end)` is for the evidence validator: same source the agent saw, not budgeted, not logged.
- `get_file` / `get_slice` refuse key files, real `.env` files and VCS internals (the model never receives credentials).

## Decisions the team should confirm
- **Context budget.** `limits.py` caps only changed files (80 KB). Context is extra, so a run can send up to ~128 KB.
- **Python version.** Repositories written for a newer Python than the one running Shipit cannot be parsed
  (example: `except A, B:` from 3.14). Such files are reported as unparsed, not skipped. Run the worker on a recent Python.
- **Third-party calls are not followed** (for example `fastapi_users`); a `Depends()` on one is reported as unresolved.

## Not done yet
GitHub file source (comes with the GitHub client), dense `search_repo` is wired but the BGE model is only used if an embedder is passed.
