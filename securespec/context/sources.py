"""Where repository files come from. The retriever only sees this small interface,
so the same code runs on a pasted snippet, a local clone, or (later) GitHub at the PR head commit."""
import os
import posixpath
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

MAX_SOURCE_FILES = 2000
MAX_READ_BYTES = 1_000_000
_SKIP_DIRS = {".git", ".hg", ".venv", "venv", "env", "node_modules", "__pycache__",
              "site-packages", ".tox", ".mypy_cache", ".pytest_cache", "build", "dist"}


class PathError(ValueError):
    """Raised for absolute paths, '..' segments or other unsafe paths."""


def norm_path(path: str) -> str:
    """Normalise to a repo-relative POSIX path; refuse anything that could leave the repo."""
    if not isinstance(path, str) or not path.strip() or "\x00" in path:
        raise PathError("empty or invalid path")
    p = path.strip().replace("\\", "/")
    if p.startswith("/") or (len(p) > 1 and p[1] == ":"):
        raise PathError(f"absolute paths are not allowed: {path!r}")
    p = posixpath.normpath(p)
    if p == ".." or p.startswith("../") or p == ".":
        raise PathError(f"path escapes the repository: {path!r}")
    return p


class FileSource(Protocol):
    def list_python_files(self) -> list[str]: ...
    def read(self, path: str) -> str | None: ...


class DictSource:
    """In-memory files. Used for snippet mode and tests."""

    def __init__(self, files: Mapping[str, str]):
        self._files = {norm_path(k): v for k, v in files.items()}

    def list_python_files(self) -> list[str]:
        return sorted(p for p in self._files if p.endswith(".py"))

    def read(self, path: str) -> str | None:
        return self._files.get(norm_path(path))


class LocalDirSource:
    """A directory on disk (a clone of the repository). Reads never leave the root."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise NotADirectoryError(str(self.root))

    def list_python_files(self) -> list[str]:
        out: list[str] = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
            for name in sorted(filenames):
                if name.endswith(".py"):
                    rel = Path(dirpath, name).relative_to(self.root).as_posix()
                    out.append(rel)
                    if len(out) >= MAX_SOURCE_FILES:
                        return out
        return out

    def read(self, path: str) -> str | None:
        target = (self.root / norm_path(path)).resolve()
        if not target.is_relative_to(self.root) or not target.is_file():   # also blocks symlink escapes
            return None
        try:
            if target.stat().st_size > MAX_READ_BYTES:
                return None
            return target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
