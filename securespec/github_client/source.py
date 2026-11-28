"""GitHubSource: a FileSource (see securespec.context.sources) for a repository at one commit.

RepoIndex reads many files per run, so the repository is downloaded once as a zip and read from
memory instead of making one API call per file. Only Python files are kept; limits guard against
very large or hostile archives."""
import io
import zipfile
from typing import Dict, List, Optional, Tuple

from securespec.context.sources import MAX_SOURCE_FILES, _SKIP_DIRS, PathError, norm_path

MAX_PY_FILE_BYTES = 200_000
MAX_PY_TOTAL_BYTES = 40 * 1024 * 1024


def extract_python_files(data: bytes, max_files: int = MAX_SOURCE_FILES, max_file_bytes: int = MAX_PY_FILE_BYTES,
                         max_total_bytes: int = MAX_PY_TOTAL_BYTES) -> Tuple[Dict[str, str], List[Tuple[str, str]]]:
    """(files, skipped). Paths are repo-relative; GitHub's leading '<owner>-<repo>-<sha>/' folder is removed."""
    files: Dict[str, str] = {}
    skipped: List[Tuple[str, str]] = []
    total = 0
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("the repository archive is not a valid zip file")
    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = info.filename.split("/")[1:]
            rel = "/".join(parts)
            if not rel.endswith(".py") or any(p in _SKIP_DIRS for p in parts[:-1]):
                continue
            try:
                rel = norm_path(rel)
            except PathError:
                skipped.append((rel, "unsafe path"))
                continue
            if len(files) >= max_files:
                skipped.append((rel, "file count limit reached"))
                continue
            if info.file_size > max_file_bytes or total + info.file_size > max_total_bytes:
                skipped.append((rel, "too large to read"))
                continue
            with zf.open(info) as fh:
                raw = fh.read(max_file_bytes + 1)              # the header can lie; cap the real read
            if len(raw) > max_file_bytes:
                skipped.append((rel, "too large to read"))
                continue
            total += len(raw)
            files[rel] = raw.decode("utf-8", errors="replace")
    return files, skipped


class GitHubSource:
    def __init__(self, client, owner: str, repo: str, ref: str):
        self._client, self._owner, self._repo, self._ref = client, owner, repo, ref
        self._py: Optional[Dict[str, str]] = None
        self.skipped: List[Tuple[str, str]] = []
        self._other: Dict[str, Optional[str]] = {}

    def _load(self) -> Dict[str, str]:
        if self._py is None:
            self._py, self.skipped = extract_python_files(self._client.download_archive(self._owner, self._repo, self._ref))
        return self._py

    def list_python_files(self) -> List[str]:
        return sorted(self._load())

    def read(self, path: str) -> Optional[str]:
        p = norm_path(path)
        files = self._load()
        if p in files:
            return files[p]
        if p.endswith(".py"):
            return None                                        # not in the archive, or skipped (see .skipped)
        if p not in self._other:                               # non-Python files (config) on demand, cached
            self._other[p] = self._client.get_file(self._owner, self._repo, p, self._ref)
        return self._other[p]
