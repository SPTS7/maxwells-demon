"""`demon migrate`: bring a project made by an older demon to the current layout.

Runs only on a clean working tree (untracked files included), so a failure or a declined
plan can be rolled back completely with `git reset --hard` + `git clean -fd`. Files git
ignores are not covered by that, so a migration may never write over an existing file
that is not tracked, and a move or delete of an ignored file is undone by hand."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Callable

import maxwells_demon
from maxwells_demon import gitutil, migrations, sync, versioning
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.migrations import Delete, Migration, Move, Op, Write
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.project import Project

CONFIG = ".demon/config.yaml"
TRAILER = "Demon-Migrate"
SHOW_SYNCED = 10

last_plan: str = ""  # the plan text of the last run that got as far as applying


class MigrateError(Exception):
    pass


def pending(project: Project) -> list[Migration]:
    return [m for m in migrations.all_migrations() if m.number > project.config.layout]


@dataclass
class Applied:
    steps: list[tuple[Migration, list[Op]]] = field(default_factory=list)
    synced: list[str] = field(default_factory=list)
    from_layout: int = 0
    to_layout: int = 0
    from_version: str = ""
    to_version: str = ""

    def render(self) -> str:
        out = [f"layout {self.from_layout} -> {self.to_layout}, "
               f"toolkit {self.from_version} -> {self.to_version}"]
        for m, ops in self.steps:
            out.append(f"{m.number:04d} {m.title}")
            if not ops:
                out.append("  (nothing to do)")
            for op in ops:
                if isinstance(op, Move):
                    out.append(f"  mv {op.src} -> {op.dst}")
                elif isinstance(op, Write):
                    out.append(f"  write {op.path}")
                else:
                    out.append(f"  rm {op.path}")
        out.append(f"sync: {len(self.synced)} generated files")
        out.extend(f"  {p}" for p in self.synced[:SHOW_SYNCED])
        if len(self.synced) > SHOW_SYNCED:
            out.append(f"  … and {len(self.synced) - SHOW_SYNCED} more")
        return "\n".join(out) + "\n"


class _Undo:
    """Changes to untracked (ignored) files, which a git reset cannot restore. Run before
    the reset and clean, so a file moved to a place git does not ignore is back home
    before `git clean` could remove it."""

    def __init__(self):
        self.actions: list[tuple[str, Callable[[], object]]] = []

    def add(self, what: str, fn: Callable[[], object]) -> None:
        self.actions.append((what, fn))

    def run(self) -> list[str]:
        """Undo in reverse order; return what could not be undone."""
        problems: list[str] = []
        for what, fn in reversed(self.actions):
            try:
                fn()
            except OSError as e:
                problems.append(f"{what}: {e}")
        return problems


def _bad(m: Migration, path: str, why: str) -> MigrateError:
    return MigrateError(f"migration {m.number:04d}: {path} {why}")


def _resolve(project: Project, m: Migration, rel: str) -> Path:
    if (not isinstance(rel, str) or not rel or "\\" in rel or ":" in rel
            or PurePosixPath(rel).is_absolute() or PureWindowsPath(rel).is_absolute()
            or ".." in PurePosixPath(rel).parts):
        raise _bad(m, str(rel), "is not a relative path inside the project")
    root = project.root.resolve()
    p = root / Path(*PurePosixPath(rel).parts)
    try:
        p.resolve().relative_to(root)
    except ValueError:
        raise _bad(m, rel, "is outside the project") from None
    if PurePosixPath(rel).parts[0].lower() == ".git":
        raise _bad(m, rel, "is inside .git")
    return p


def _tracked(project: Project, rel: str) -> bool:
    return bool(gitutil.git(project.root, "ls-files", "-z", "--", rel))


def _exists(p: Path) -> bool:
    return p.exists() or p.is_symlink()


def _execute(project: Project, m: Migration, op: Op, undo: _Undo) -> None:
    if isinstance(op, Move):
        src, dst = _resolve(project, m, op.src), _resolve(project, m, op.dst)
        if not _exists(src):
            raise _bad(m, op.src, "does not exist (already moved?)")
        if _exists(dst):
            raise _bad(m, op.dst, "already exists")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if _tracked(project, op.src):
            gitutil.git(project.root, "mv", "--", op.src, op.dst)
        else:
            os.rename(src, dst)
            undo.add(f"could not move {op.dst} back to {op.src}",
                     lambda: (src.parent.mkdir(parents=True, exist_ok=True),
                              os.rename(dst, src)))
    elif isinstance(op, Write):
        p = _resolve(project, m, op.path)
        if _exists(p) and not (p.is_file() and _tracked(project, op.path)):
            raise _bad(m, op.path, "exists and is not a tracked file; not overwritten")
        if not _exists(p):  # a new file, maybe where git ignores it: remove on roll-back
            undo.add(f"could not remove {op.path}", lambda: p.unlink(missing_ok=True))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(op.text.replace("\r\n", "\n").encode("utf-8"))
    elif isinstance(op, Delete):
        p = _resolve(project, m, op.path)
        if not _exists(p):
            raise _bad(m, op.path, "does not exist")
        if _tracked(project, op.path):
            gitutil.git(project.root, "rm", "-q", "-r", "--", op.path)
            if p.is_dir() and not any(p.iterdir()):
                p.rmdir()
        elif p.is_dir() and not p.is_symlink():
            raise _bad(m, op.path, "is an untracked folder; not removed")
        else:
            data = p.read_bytes()
            p.unlink()
            undo.add(f"could not restore deleted {op.path}",
                     lambda: (p.parent.mkdir(parents=True, exist_ok=True),
                              p.write_bytes(data)))
    else:
        raise _bad(m, repr(op), "is not a migration operation")


def _write_config(project: Project, layout: int, version: str) -> None:
    path = project.root / CONFIG
    data = read_yaml(path)  # round-trip: comments and key order are kept
    data["toolkit_version"] = version
    if "layout" in data:
        data["layout"] = layout
    else:  # where a new project has it: right after `setup`
        keys = list(data)
        pos = keys.index("setup") + 1 if "setup" in keys else len(keys)
        data.insert(pos, "layout", layout)
    write_yaml(path, data)


def _rollback(project: Project, undo: _Undo) -> list[str]:
    """Undo ignored-file changes, then reset tracked files and remove new untracked ones
    (safe: the tree was clean before). Returns what could not be restored; when anything
    could not, `git clean` is skipped so no user file is removed."""
    problems = undo.run()
    try:
        gitutil.git(project.root, "reset", "-q", "--hard", "HEAD")
        if not problems:
            gitutil.git(project.root, "clean", "-qfd")
        else:
            problems.append("untracked files were left in place (git clean skipped)")
    except Exception as e:
        problems.append(str(e))
    return problems


def _incomplete(problems: list[str]) -> str:
    return "; roll-back incomplete: " + "; ".join(problems)


def _changed_paths(project: Project) -> list[str]:
    """Every path that differs from HEAD, a moved file's old and new names both."""
    gitutil.git(project.root, "reset", "-q")  # unstage: renames show as delete + new
    return sorted(set(gitutil.porcelain_paths(project.root)))


def run(project: Project, *, dry_run: bool = False,
        confirm: Callable[[str], bool]) -> str | None:
    """Apply pending migrations, then sync; show the plan; commit if confirmed.
    Returns the commit hash, or None when nothing was committed."""
    global last_plan
    last_plan = ""
    versioning.require_not_older(project)
    top = migrations.latest()  # a layout above it was refused by require_not_older
    todo = pending(project)
    version = maxwells_demon.__version__
    if not todo and project.config.toolkit_version == version:
        return None
    dirty = gitutil.porcelain_paths(project.root)
    if dirty:
        raise MigrateError("the working tree is not clean; commit or remove first: "
                           + ", ".join(sorted(set(dirty))))
    applied = Applied(from_layout=project.config.layout, to_layout=top,
                      from_version=project.config.toolkit_version, to_version=version)
    undo = _Undo()
    try:
        for m in todo:
            ops = list(m.plan(project))
            applied.steps.append((m, ops))
            for op in ops:
                _execute(project, m, op, undo)
        _write_config(project, top, version)
        project = Project(project.root, DemonConfig(**read_yaml(project.root / CONFIG)))
        plan = sync.build_plan(project)
        applied.synced = sorted(set(plan.write) | set(plan.delete))
        sync.apply(project, plan, commit=False)
        last_plan = applied.render()
        if not dry_run and confirm(last_plan):
            paths = _changed_paths(project)
            return gitutil.commit(project.root, [Path(p) for p in paths],
                                  f"chore: demon migrate layout {applied.from_layout} -> {top}",
                                  {TRAILER: str(top)}, verify=False)
    except BaseException as e:
        problems = _rollback(project, undo)
        if not isinstance(e, Exception):
            raise
        msg = str(e) if isinstance(e, MigrateError) else f"migrate failed: {e}"
        if problems:
            raise MigrateError(msg + _incomplete(problems)) from e
        if isinstance(e, MigrateError):
            raise
        raise MigrateError(msg + " (rolled back)") from e
    problems = _rollback(project, undo)  # dry run, or declined
    if problems:
        raise MigrateError("nothing committed" + _incomplete(problems))
    return None
