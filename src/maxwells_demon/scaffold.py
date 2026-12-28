import contextlib
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

from maxwells_demon import __version__, gitutil, migrations, state, sync
from maxwells_demon.managed import render_block
from maxwells_demon.resources import data_dir
from maxwells_demon.frontmatter import write_yaml
from maxwells_demon.model.config import DemonConfig, ReviewPolicy
from maxwells_demon.project import Project
from maxwells_demon.versioning import VersionError

DIRS = ["decisions", "claims", "studies", "papers", "library", "tests",
        "literature/summaries", "literature/refs", "log", "archive",
        ".demon/agents", ".demon/skills", ".demon/cache"]

# Run outputs are evidence: their bytes must be exactly what the run produced.
GITATTRIBUTES = "* text=auto eol=lf\nstudies/*/runs/** -text\nexplore/** -text\n"

HOOK_MARKER = "# maxwells-demon pre-commit hook"
HOOK = f"""#!/bin/sh
{HOOK_MARKER}
hook_dir=${{0%/*}}
if [ -x "$hook_dir/pre-commit.local" ]; then
    "$hook_dir/pre-commit.local" "$@" || exit $?
fi
# git runs hooks from the work-tree root; $PWD is the fallback if git is not on PATH
top=$(git rev-parse --show-toplevel 2>/dev/null) || top=$PWD
[ -f "$top/.demon/config.yaml" ] || exit 0
if ! command -v demon >/dev/null 2>&1; then
    echo "warning: demon not found on PATH; skipping demon check (CI is the backstop)" >&2
    exit 0
fi
exec demon check --fast
"""


class InitError(RuntimeError):
    """init_project refused to touch the target directory."""


GITIGNORE = (".demon/store/\n.demon/cache/\nliterature/refs/\n.venv/\n"
             "__pycache__/\n*.pyc\n.pytest_cache/\n")

IDENTITY_ERROR = ("git user.name/user.email not set (git config --global user.name "
                  "'Your Name'; git config --global user.email you@example.com)")


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def _abs(project: Project, p: str) -> Path:
    path = Path(p)
    return (path if path.is_absolute() else project.root / path).resolve()


def _install_git_hook(project: Project) -> str | None:
    """Install the hook; return None on success, else why nothing was installed."""
    hooks = _abs(project, gitutil.git(project.root, "rev-parse", "--git-path", "hooks"))
    git_dir = _abs(project, gitutil.git(project.root, "rev-parse", "--git-common-dir"))
    if not hooks.is_relative_to(git_dir):
        # core.hooksPath points elsewhere (often a global dir shared by every repo).
        return f"hooks directory {hooks} is outside this repository's git directory"
    hooks.mkdir(parents=True, exist_ok=True)
    hook, local = hooks / "pre-commit", hooks / "pre-commit.local"
    if hook.exists():
        if HOOK_MARKER not in hook.read_text(encoding="utf-8", errors="replace"):
            if local.exists():
                return f"a foreign pre-commit hook exists and {local} is already taken"
            hook.rename(local)
    _write(hook, HOOK)
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return None


def install_git_hook(project: Project) -> bool:
    """Install the pre-commit hook. An existing foreign hook is kept as pre-commit.local
    and run first. Idempotent. Returns False (touching nothing) if a foreign hook exists
    and pre-commit.local is already taken, or if the hooks directory lies outside the
    repository's git directory (a shared core.hooksPath)."""
    return _install_git_hook(project) is None


def _has_identity(cwd: Path) -> bool:
    """Both author and committer identity resolve from config or environment
    (no guessing from the host name)."""
    for var in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        proc = subprocess.run(["git", "-c", "user.useConfigOnly=true", "var", var],
                              cwd=cwd, capture_output=True)
        if proc.returncode != 0:
            return False
    return True


def pdftotext_warning() -> str | None:
    if shutil.which("pdftotext") is None:
        return "pdftotext not found (install poppler-utils); paper summaries will need it"
    return None


_AUTHOR = re.compile(r"^([^<>\n]*[^<>\s\n])\s*<([^<>\s@]+@[^<>\s@]+)>$")


def parse_author(author: str) -> tuple[str, str]:
    """Split "Name <email>" into (name, email), or raise InitError."""
    m = _AUTHOR.match(author.strip()) if "\n" not in author else None
    if not m:
        raise InitError(f"--author must look like 'Name <email>', got {author!r}")
    return m.group(1).strip(), m.group(2)


@contextlib.contextmanager
def _identity_env(identity: tuple[str, str] | None):
    """Git prefers GIT_AUTHOR_*/GIT_COMMITTER_* over config, so for the first commit
    --author must override them as well as being written to the local config."""
    if identity is None:
        yield
        return
    keys = {"GIT_AUTHOR_NAME": identity[0], "GIT_AUTHOR_EMAIL": identity[1],
            "GIT_COMMITTER_NAME": identity[0], "GIT_COMMITTER_EMAIL": identity[1]}
    saved = {k: os.environ.get(k) for k in keys}
    os.environ.update(keys)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def init_project(path: Path, name: str, author: str | None = None) -> Project:
    identity = parse_author(author) if author is not None else None
    root = Path(path)
    if (root / ".demon").exists():
        raise InitError(f"{root} already contains .demon/; refusing to re-initialise")
    if root.exists() and any(p.name != ".git" for p in root.iterdir()):
        raise InitError(f"{root} is not empty; run init in a new or empty directory")
    probe = root if root.is_dir() else next(p for p in root.parents if p.is_dir())
    if identity is None and not _has_identity(probe):
        raise InitError(IDENTITY_ERROR)
    root_existed, git_existed = root.exists(), (root / ".git").exists()
    try:
        return _scaffold(root, name, identity)
    except (gitutil.GitError, subprocess.CalledProcessError, OSError,
            sync.SyncError, VersionError) as e:
        # Leave things as they were: drop the folder we made, or everything but a prior .git.
        if not root_existed:
            shutil.rmtree(root, ignore_errors=True)
        elif root.is_dir():
            for p in root.iterdir():
                if p.name == ".git" and git_existed:
                    continue
                if p.is_dir() and not p.is_symlink():
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    p.unlink(missing_ok=True)
        detail = e.stderr.decode(errors="replace").strip() if isinstance(
            e, subprocess.CalledProcessError) and e.stderr else str(e)
        raise InitError(f"init failed, nothing was created: {detail}") from e


def template_files(name: str) -> dict[str, str]:
    """The texts init writes for AGENTS.md, CLAUDE.md, STATE.md and PLAN.md."""
    tpl = data_dir() / "templates" / "project"
    values = {"name": name, "block": render_block([], None),
              "sections": "\n".join(f"## {h}\n" for h in (*state.AUTO, *state.MANUAL))}
    out: dict[str, str] = {}
    for fname in ("AGENTS.md", "CLAUDE.md", "STATE.md", "PLAN.md"):
        text = (tpl / fname).read_text(encoding="utf-8")
        for k, v in values.items():
            text = text.replace("{" + k + "}", v)
        out[fname] = text
    return out


def new_config() -> DemonConfig:
    """The config a new project gets."""
    return DemonConfig(toolkit_version=__version__, layout=migrations.latest(),
                       review=ReviewPolicy(policy="paper", prereg="required"))


def _scaffold(root: Path, name: str, identity: tuple[str, str] | None = None) -> Project:
    root.mkdir(parents=True, exist_ok=True)
    for d in DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)
        if not any((root / d).iterdir()):
            _write(root / d / ".gitkeep", "")
    for fname, text in template_files(name).items():
        _write(root / fname, text)
    _write(root / ".gitignore", GITIGNORE)
    _write(root / ".gitattributes", GITATTRIBUTES)
    config = new_config()
    write_yaml(root / ".demon" / "config.yaml", config.model_dump())
    if not (root / ".git").exists():
        _git(root, "init", "-b", "main")
    project = Project(root.resolve(), config)
    # Harness files, generated.json, CI and the full managed block go in the init commit.
    sync.apply(project, sync.build_plan(project), commit=False)
    # Stage only what init created (everything except .git), never `add -A`.
    created = sorted(p for p in root.iterdir() if p.name != ".git")
    if identity is not None:  # before the first commit, so every commit uses it
        _git(root, "config", "--local", "user.name", identity[0])
        _git(root, "config", "--local", "user.email", identity[1])
    with _identity_env(identity):
        gitutil.commit(root, created, "chore: demon init", {"Demon-Init": __version__},
                       verify=False)  # the scaffold must not trip a pre-existing user hook
    project.first_author = gitutil.git(root, "log", "-1", "--format=%an %ae")
    project.hook_warning = _install_git_hook(project)
    return project
