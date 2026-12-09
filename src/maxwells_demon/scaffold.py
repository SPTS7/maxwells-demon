import subprocess
from pathlib import Path

from maxwells_demon import __version__
from maxwells_demon.frontmatter import write_yaml
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.project import Project

DIRS = ["decisions", "claims", "studies", "papers", "library", "tests",
        "literature/summaries", "literature/refs", "log", "archive",
        ".demon/agents", ".demon/skills", ".demon/cache"]

GITIGNORE = ".demon/store/\n.demon/cache/\nliterature/refs/\n.venv/\n"


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def init_project(path: Path, name: str) -> Project:
    root = Path(path)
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
    config = DemonConfig(toolkit_version=__version__)
    write_yaml(root / ".demon" / "config.yaml", config.model_dump())
    if not (root / ".git").exists():
        _git(root, "init", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "chore: demon init",
         "-m", f"Demon-Init: {__version__}")
    return Project(root.resolve(), config)
