"""What the repository held at the start commit, and whether the tree still matches it."""

from __future__ import annotations

import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from maxwells_demon import gitutil
from maxwells_demon.adopt import _root
from maxwells_demon.model.adopt import AdoptState

LARGE_BYTES = 100_000
_SPECIAL = {"120000": "symlink", "160000": "submodule"}


@dataclass(frozen=True)
class Item:
    path: str  # posix, relative to the repository root
    mode: str
    size: int
    sha: str

    @property
    def special(self) -> str | None:
        return _SPECIAL.get(self.mode)


def _out(root: Path, *args: str) -> list[str]:
    """NUL-separated records of a git command, decoded without loss."""
    proc = subprocess.run(["git", *args], cwd=root, capture_output=True)
    if proc.returncode != 0:
        raise gitutil.GitError(
            f"git {args[0]} failed: {proc.stderr.decode(errors='replace').strip()}")
    text = proc.stdout.decode("utf-8", errors="surrogateescape")
    return [r for r in text.split("\0") if r]


def inventory(root: Path, commit: str) -> list[Item]:
    """Every file tracked at `commit`, sorted by path. NUL-separated, so any name is exact."""
    items: list[Item] = []
    for rec in _out(root, "ls-tree", "-r", "-z", "-l", commit):
        meta, path = rec.split("\t", 1)
        mode, _type, sha, size = meta.split()
        items.append(Item(path, mode, 0 if size == "-" else int(size), sha))
    items.sort(key=lambda i: i.path)
    return items


def summary(items: list[Item], depth: int = 2, limit: int = 80) -> str:
    """A short map of the repository: totals, large and special files, top-level files,
    then folders."""
    head = f"{len(items)} files, {sum(i.size for i in items)} bytes"
    flagged: list[str] = []
    dirs: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for it in items:
        if it.special:
            flagged.append(f"{it.path}  {it.special}")
        elif it.size >= LARGE_BYTES:
            flagged.append(f"{it.path}  {it.size} bytes  large: outline it, do not read it")
        parts = it.path.split("/")[:-1]
        for n in range(1, min(depth, len(parts)) + 1):
            d = dirs["/".join(parts[:n])]
            d[0] += 1
            d[1] += it.size
    ordered = sorted(dirs.items(), key=lambda kv: (-kv[1][1], kv[0]))
    # Top-level files (monoliths live here), largest first, at most half the limit.
    top = sorted((i for i in items if "/" not in i.path), key=lambda i: (-i.size, i.path))
    cap = max(limit // 2, 1)
    files = [f"{i.path}  {i.size} bytes" for i in top[:cap]]
    if len(top) > cap:
        files.append(f"… {len(top) - cap} more top-level files; list them with git ls-files")
    lines = [head, *flagged, *files, *(f"{d}/  {c} files  {b}" for d, (c, b) in ordered)]
    if len(lines) > limit:
        k = len(lines) - limit
        lines = [*lines[:limit],
                 f"… {k} more; raise --depth or list a folder with git ls-files"]
    return "\n".join(lines)


def drift(project, state: AdoptState) -> list[str]:
    """Paths outside .demon/ that differ between the start commit and the working tree:
    committed since, modified, added, deleted or untracked (not ignored). Empty means the
    tree is what the mapping was written for."""
    root = _root(project)
    changed = set(_out(root, "diff", "--name-only", "-z", "--no-renames", state.base, "HEAD"))
    changed |= set(gitutil.porcelain_paths(root, "--no-renames"))
    return sorted(p for p in changed if p != ".demon" and not p.startswith(".demon/"))


def reader(root: Path, base: str):
    """`path -> text` of a file at the start commit; None when absent or not UTF-8."""
    from maxwells_demon.adopt import split

    def read(path: str) -> str | None:
        data = gitutil.show_bytes(root, base, path)
        if data is None:
            return None
        try:
            return split.decode(data, path)
        except split.SplitError:
            return None
    return read
