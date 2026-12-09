import os
import stat
import subprocess
from pathlib import Path

from maxwells_demon import __version__, gitutil
from maxwells_demon.frontmatter import write_yaml
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.project import Project

DIRS = ["decisions", "claims", "studies", "papers", "library", "tests",
        "literature/summaries", "literature/refs", "log", "archive",
        ".demon/agents", ".demon/skills", ".demon/cache"]

GITATTRIBUTES = "* text=auto eol=lf\n"

HOOK_MARKER = "# maxwells-demon pre-commit hook"
HOOK = f"""#!/bin/sh
{HOOK_MARKER}
hook_dir=$(dirname "$0")
if [ -x "$hook_dir/pre-commit.local" ]; then
    "$hook_dir/pre-commit.local" "$@" || exit $?
fi
if ! command -v demon >/dev/null 2>&1; then
    echo "warning: demon not found on PATH; skipping demon check (CI is the backstop)" >&2
    exit 0
fi
exec demon check --fast
"""


class InitError(RuntimeError):
    """init_project refused to touch the target directory."""


GITIGNORE = ".demon/store/\n.demon/cache/\nliterature/refs/\n.venv/\n"


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def install_git_hook(project: Project) -> bool:
    """Install the pre-commit hook. An existing foreign hook is kept as pre-commit.local
    and run first. Idempotent. Returns False (touching nothing) if a foreign hook exists
    and pre-commit.local is already taken."""
    hooks = Path(gitutil.git(project.root, "rev-parse", "--git-path", "hooks"))
    if not hooks.is_absolute():
        hooks = project.root / hooks
    hooks.mkdir(parents=True, exist_ok=True)
    hook, local = hooks / "pre-commit", hooks / "pre-commit.local"
    if hook.exists():
        if HOOK_MARKER not in hook.read_text(encoding="utf-8", errors="replace"):
            if local.exists():
                return False
            hook.rename(local)
    _write(hook, HOOK)
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return True


def init_project(path: Path, name: str) -> Project:
    root = Path(path)
    if (root / ".demon").exists():
        raise InitError(f"{root} already contains .demon/; refusing to re-initialise")
    if root.exists() and any(p.name != ".git" for p in root.iterdir()):
        raise InitError(f"{root} is not empty; run init in a new or empty directory")
    root.mkdir(parents=True, exist_ok=True)
    for d in DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)
        if not any((root / d).iterdir()):
            _write(root / d / ".gitkeep", "")
    _write(root / "STATE.md", f"# State: {name}\n\n")
    _write(root / "PLAN.md",
           f"# Plan: {name}\n\n## Questions\n\n"
           "| ID | question | status | studies |\n|----|----------|--------|---------|\n")
    _write(root / "AGENTS.md", f"# {name}\n\nPlaceholder; filled in by `demon setup`.\n")
    _write(root / ".gitignore", GITIGNORE)
    _write(root / ".gitattributes", GITATTRIBUTES)
    config = DemonConfig(toolkit_version=__version__)
    write_yaml(root / ".demon" / "config.yaml", config.model_dump())
    if not (root / ".git").exists():
        _git(root, "init", "-b", "main")
    # Stage only what init created (everything except .git), never `add -A`.
    created = sorted(p for p in root.iterdir() if p.name != ".git")
    gitutil.commit(root, created, "chore: demon init", {"Demon-Init": __version__},
                   verify=False)  # the scaffold must not trip a pre-existing user hook
    project = Project(root.resolve(), config)
    install_git_hook(project)
    return project
