"""Thin git helpers. Git is the source of ordering truth for the demon."""

from __future__ import annotations

import re
import subprocess
from functools import lru_cache
from pathlib import Path


class GitError(RuntimeError):
    """A git command failed."""


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def git(root: Path, *args: str) -> str:
    proc = _run(root, *args)
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def head(root: Path) -> str:
    return git(root, "rev-parse", "HEAD")


def is_clean(root: Path) -> bool:
    return git(root, "status", "--porcelain") == ""


def is_ancestor(root: Path, a: str, b: str) -> bool:
    """True if a is an ancestor of b (a == b counts)."""
    proc = _run(root, "merge-base", "--is-ancestor", a, b)
    if proc.returncode == 0:
        return True
    if proc.returncode == 1:
        return False
    raise GitError(f"git merge-base --is-ancestor failed: {proc.stderr.strip()}")


def show_bytes(root: Path, commit: str, path: str) -> bytes | None:
    """Raw bytes of `path` (posix, relative to root) as stored at `commit`, or None."""
    proc = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=root, capture_output=True)
    return proc.stdout if proc.returncode == 0 else None


def last_commit_touching(root: Path, path: Path) -> str | None:
    out = git(root, "log", "-1", "--format=%H", "--", str(path))
    return out or None


def commits_with_trailer(root: Path, key: str, value: str) -> list[str]:
    out = git(root, "log", f"--format=%H%x00%(trailers:key={key},valueonly)")
    found: list[str] = []
    current: str | None = None
    matched = False
    for line in out.splitlines():
        if "\0" in line:
            if current is not None and matched:
                found.append(current)
            current, first = line.split("\0", 1)
            matched = first.strip() == value
        elif current is not None and line.strip() == value:
            matched = True
    if current is not None and matched:
        found.append(current)
    return found


def changes_no_tree(root: Path, commit_: str) -> bool:
    """True if `commit_` has a first parent and the same tree as it (an empty commit)."""
    out = git(root, "rev-parse", f"{commit_}^{{tree}}")
    proc = _run(root, "rev-parse", "--verify", "-q", f"{commit_}^1^{{tree}}")
    return proc.returncode == 0 and proc.stdout.strip() == out


def signature_ok(root: Path, commit_: str) -> bool:
    """True if git reports a good signature (%G? is G, or U: good, unknown validity)."""
    return git(root, "log", "-1", "--format=%G?", commit_) in ("G", "U")


def commit(
    root: Path,
    paths: list[Path],
    subject: str,
    trailers: dict[str, str | list[str]],
    allow_empty: bool = False,
    sign: bool = False,
    verify: bool = True,
) -> str:
    """Commit only `paths`. With no paths, nothing may already be staged. A trailer value
    that is a list is written as one trailer line per item."""
    lines: list[str] = []
    for k, vs in trailers.items():
        if not isinstance(vs, str) and not vs:
            raise GitError(f"invalid trailer {k!r}: empty list")
        for v in ([vs] if isinstance(vs, str) else vs):
            if "\n" in k or "\n" in v or ":" in k or any(c.isspace() for c in k):
                raise GitError(f"invalid trailer {k!r}: {v!r}")
            lines.append(f"{k}: {v}")
    if paths:
        git(root, "add", "--", *[str(p) for p in paths])
    elif _run(root, "diff", "--cached", "--quiet").returncode != 0:
        raise GitError("refusing path-less commit: changes are already staged")
    args = ["commit", "-q", "-m", subject]
    if lines:
        args += ["-m", "\n".join(lines)]
    if allow_empty:
        args.append("--allow-empty")
    if sign:
        args.append("-S")
    if not verify:
        args.append("--no-verify")
    if paths:
        args += ["--", *[str(p) for p in paths]]
    git(root, *args)
    return head(root)


def porcelain_paths(root: Path, *args: str) -> list[str]:
    """Paths `git status --porcelain -z -uall` reports. Parsed from unstripped NUL-separated
    output: gitutil.git() strips stdout, which eats the leading space of " M <path>"."""
    proc = subprocess.run(["git", "status", "--porcelain", "-z", "-uall", *args], cwd=root,
                          capture_output=True)
    if proc.returncode != 0:
        raise GitError(f"git status failed: {proc.stderr.decode(errors='replace').strip()}")
    fields = proc.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    out: list[str] = []
    i = 0
    while i < len(fields):
        entry = fields[i]
        i += 1
        if len(entry) < 4:
            continue
        out.append(entry[3:])
        if "R" in entry[:2] or "C" in entry[:2]:
            i += 1  # a rename or copy is followed by its source path
    return out


def user_name(root: Path) -> str:
    ident = git(root, "var", "GIT_COMMITTER_IDENT")
    return ident.rsplit(" <", 1)[0]


@lru_cache(maxsize=256)
def _glob_regex(pattern: str) -> re.Pattern:
    """Translate a path glob: `*` and `?` stay within one path segment, `**/` matches
    zero or more whole segments, a trailing `**` matches everything below, `[...]`
    is a character class (`[!...]` negated). Always case-sensitive."""
    out: list[str] = []
    i, n = 0, len(pattern)
    while i < n:
        if pattern.startswith("**/", i):
            out.append("(?:[^/]+/)*")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        elif pattern[i] == "[" and (j := pattern.find("]", i + 2)) != -1:
            body = pattern[i + 1:j]
            neg = body.startswith("!")
            body = body[1:] if neg else body
            out.append(("[^/" if neg else "[") + body.replace("\\", "\\\\") + "]")
            i = j + 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def glob_match(path: str, pattern: str) -> bool:
    """True if posix `path` matches `pattern` (see _glob_regex)."""
    return _glob_regex(pattern).match(path) is not None


def tracked_tree(root: Path, exclude: list[str]) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    proc = _run(root, "ls-files", "-s", "-z")
    if proc.returncode != 0:
        raise GitError(f"git ls-files failed: {proc.stderr.strip()}")
    for rec in proc.stdout.split("\0"):
        if not rec:
            continue
        meta, path = rec.split("\t", 1)
        sha = meta.split()[1]
        if any(glob_match(path, p) for p in exclude):
            continue
        entries.append((path, sha))
    entries.sort()
    return entries
