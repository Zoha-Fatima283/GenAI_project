"""One definition of 'a line' for the whole product: the one Python's tokenizer and GitHub use."""
import ast

import pytest

from securespec.context import ChangedFile, DictSource, build_context
from securespec.textlines import count_lines, split_lines


@pytest.mark.parametrize("sep", ["\x0c", " ", " ", "\x85", "\x1c", "\x1d", "\x1e", "\x0b"])
def test_exotic_separators_do_not_split_lines(sep):
    assert split_lines(f"a{sep}b\nc\n") == [f"a{sep}b", "c"]


def test_matches_python_for_all_real_newline_styles():
    assert split_lines("a\nb\r\nc\rd") == ["a", "b", "c", "d"]
    assert split_lines("a\n") == ["a"]            # trailing newline does not add a line
    assert split_lines("") == []
    assert split_lines("\n") == [""]


def test_count_lines_agrees_with_split_lines():
    for text in ["", "x", "x\n", "x\n\ny", "a\r\nb\rc"]:
        assert count_lines(text) == len(split_lines(text))


@pytest.mark.parametrize("sep", ["\x0c", " ", "\x85"])
def test_model_view_and_evidence_reader_use_ast_line_numbers(sep):
    code = ("from fastapi import FastAPI\napp = FastAPI()\n"
            f"# marker {sep} still one physical line\n"
            "@app.get('/invoices/{invoice_id}')\n"
            "def get_invoice(invoice_id: int):\n"
            "    return {'id': invoice_id}\n")
    ast_line = next(n.lineno for n in ast.walk(ast.parse(code)) if isinstance(n, ast.FunctionDef))
    ctx = build_context(DictSource({"snippet.py": code}), [ChangedFile(path="snippet.py")])
    shown = next(x for x in ctx.render_code().splitlines() if "def get_invoice" in x)
    assert int(shown.split("|")[0]) == ast_line
    assert ctx.read_lines("snippet.py", ast_line, ast_line) == "def get_invoice(invoice_id: int):"
