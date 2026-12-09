"""Original commit of imported text: since when a preregistration, amendment or claim
has stood unchanged in the old history, and whether a recorded commit really holds it."""

from __future__ import annotations

import datetime
import re
import subprocess
from pathlib import Path

from maxwells_demon import gitutil
from maxwells_demon.adopt import AdoptError

_HEADER = re.compile(r"^([0-9a-f]{40}|[0-9a-f]{64}) \d+ \d+(?: \d+)?$")


class ProvenanceError(AdoptError):
    """The original commit of some imported text cannot be determined."""


def _where(path: str, lines: tuple[int, int] | None) -> str:
    return path if lines is None else f"{path}:{lines[0]}-{lines[1]}"


def _blame(root: Path, at: str, path: str, lines: tuple[int, int] | None
           ) -> tuple[list[str], set[str]]:
    """Commits the lines are attributed to (in line order, distinct) and the boundary
    commits among them."""
    args = ["git", "-c", "core.quotepath=false", "blame", "--line-porcelain"]
    if lines is not None:
        if lines[0] < 1 or lines[1] < lines[0]:
            raise ProvenanceError(f"{_where(path, lines)}: not a line range")
        args += ["-L", f"{lines[0]},{lines[1]}"]
    args += [at, "--", path]
    proc = subprocess.run(args, cwd=root, capture_output=True)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()
        raise ProvenanceError(f"{_where(path, lines)}: git blame failed: {err}")
    commits: list[str] = []
    boundary: set[str] = set()
    current: str | None = None
    count = 0
    for raw in proc.stdout.split(b"\n"):
        if raw.startswith(b"\t"):
            continue  # the line's content, which may look like anything
        line = raw.decode("utf-8", "replace").rstrip("\r")
        m = _HEADER.match(line)
        if m:
            current = m.group(1)
            count += 1
            if current not in commits:
                commits.append(current)
        elif line == "boundary" and current is not None:
            boundary.add(current)
    if lines is not None and count != lines[1] - lines[0] + 1:
        raise ProvenanceError(f"{_where(path, lines)}: the file has only "
                              f"{lines[0] + count - 1} lines at {at}")
    return commits, boundary


def _is_root(root: Path, commit: str) -> bool:
    return len(gitutil.git(root, "rev-list", "--parents", "-n", "1", commit).split()) == 1


def original_commit(root: Path, at: str, path: str,
                    lines: tuple[int, int] | None) -> str:
    """The commit since which the text (lines `a..b` of `path` at `at`, or the whole
    file) has stood unchanged: of the commits blame attributes the lines to, the one
    every other is an ancestor of."""
    root = Path(root)
    where = _where(path, lines)
    commits, boundary = _blame(root, at, path, lines)
    if not commits:
        raise ProvenanceError(f"{where}: no lines to attribute")
    # A boundary commit is trusted only when it truly is a root of the history; in a
    # shallow clone the graft commit would claim lines it did not write.
    shallow = bool(boundary) and gitutil.git(
        root, "rev-parse", "--is-shallow-repository") == "true"
    for c in sorted(boundary):
        if shallow or not _is_root(root, c):
            raise ProvenanceError(f"{where}: history is cut at {c[:12]}; "
                                  "fetch the full history first")
    for c in commits:
        if all(o == c or gitutil.is_ancestor(root, o, c) for o in commits):
            return c
    raise ProvenanceError(f"{where}: its lines come from unrelated branches; "
                          "give lock_commit")


def _is_commit(root: Path, commit: str) -> bool:
    proc = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "--end-of-options",
                           f"{commit}^{{commit}}"], cwd=root, capture_output=True)
    return proc.returncode == 0


def in_history(root: Path, commit: str) -> str | None:
    """None when `commit` is a commit and an ancestor of HEAD (or HEAD), else why not."""
    root = Path(root)
    if not commit or not _is_commit(root, commit):
        return f"{commit or '(empty)'} is not a commit in this repository"
    try:
        if not gitutil.is_ancestor(root, commit, "HEAD"):
            return f"commit {commit[:12]} is not in the history of HEAD"
    except gitutil.GitError:
        return f"commit {commit[:12]} is not in the history of HEAD"
    return None


def _contains_block(haystack: str, needle: str) -> bool:
    """`needle` (stripped) appears in `haystack` as whole consecutive lines, except that
    its first line may follow leading blanks and its last may precede trailing ones."""
    want = needle.strip().split("\n")
    have = haystack.split("\n")
    n = len(want)
    for i in range(len(have) - n + 1):
        block = have[i:i + n]
        if n == 1:
            if block[0].strip() == want[0]:
                return True
            continue
        if (block[0].lstrip() == want[0] and block[-1].rstrip() == want[-1]
                and block[1:-1] == want[1:-1]):
            return True
    return False


def verify(root: Path, commit: str, path: str, text: str) -> str | None:
    """None when `commit` exists, is an ancestor of HEAD, and `path` at that commit
    contains `text` (CRLF -> LF on both sides, `text` stripped) as one contiguous block;
    otherwise one sentence saying which of the three failed."""
    root = Path(root)
    problem = in_history(root, commit)
    if problem:
        return problem
    data = gitutil.show_bytes(root, commit, path)
    if data is None:
        return f"{path} does not exist at commit {commit[:12]}, so it does not contain the text"
    file_text = data.decode("utf-8", "replace").removeprefix("\ufeff").replace("\r\n", "\n")
    want = text.removeprefix("\ufeff").replace("\r\n", "\n")
    if not want.strip() or not _contains_block(file_text, want):
        return f"{path} at commit {commit[:12]} does not contain the text"
    return None


def commit_date(root: Path, commit: str) -> datetime.date:
    """The committer date of `commit`, in UTC."""
    ts = int(gitutil.git(Path(root), "show", "-s", "--format=%ct", commit))
    return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).date()
