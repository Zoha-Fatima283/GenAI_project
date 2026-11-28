"""One definition of "a line" for the whole product.

Python's tokenizer (and therefore ``ast`` line numbers) and GitHub count a new line only at ``\\n``,
``\\r\\n`` or ``\\r``. ``str.splitlines()`` also splits at form feed, U+001C-U+001E, U+0085, U+2028 and U+2029,
so a single such character in hostile (or just old) source shifts every later line number. Everything that
shows, cites or checks a line number must use these helpers instead.
"""
import re

_NEWLINE = re.compile(r"\r\n|\r|\n")


def split_lines(text: str) -> list[str]:
    """Lines of ``text`` without terminators. A trailing newline does not create an extra empty line."""
    if not text:
        return []
    parts = _NEWLINE.split(text)
    if parts and parts[-1] == "":
        parts.pop()
    return parts


def count_lines(text: str) -> int:
    return len(split_lines(text))
