"""Size limits and file prioritisation (Table 14). Pure stdlib so it is easy to test."""
from dataclasses import dataclass, field
from typing import List, Tuple

MAX_FILES, MAX_LINES, MAX_BYTES = 10, 600, 80 * 1024

# lower number = analysed first (routes, dependencies, models, auth)
_PRIORITY = [("route", 0), ("router", 0), ("api", 0), ("depend", 1), ("auth", 1),
             ("security", 1), ("permission", 1), ("model", 2), ("schema", 3), ("service", 3)]

def priority(path: str) -> int:
    p = path.lower()
    for key, rank in _PRIORITY:
        if key in p:
            return rank
    return 5

@dataclass
class Selection:
    analysed: List[str] = field(default_factory=list)
    not_analysed: List[Tuple[str, str]] = field(default_factory=list)  # (path, reason)

def select_files(changed):
    """changed: list of (path, changed_lines, size_bytes). Non-Python files are rejected.
    Skipped files are reported as Not analysed, never as Satisfied."""
    sel, files, lines, size = Selection(), 0, 0, 0
    py = [c for c in changed if c[0].endswith(".py")]
    for path, _, _ in changed:
        if not path.endswith(".py"):
            sel.not_analysed.append((path, "not a Python file"))
    for path, n_lines, n_bytes in sorted(py, key=lambda c: priority(c[0])):
        if files >= MAX_FILES:
            sel.not_analysed.append((path, "file limit reached"))
        elif lines + n_lines > MAX_LINES:
            sel.not_analysed.append((path, "line limit reached"))
        elif size + n_bytes > MAX_BYTES:
            sel.not_analysed.append((path, "size limit reached"))
        else:
            sel.analysed.append(path); files += 1; lines += n_lines; size += n_bytes
    return sel
