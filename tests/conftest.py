import subprocess
import urllib.request

import pytest

from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.project import Project
from maxwells_demon.scaffold import init_project
from messy_repo import Messy, build_messy_repo


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """No test reaches the network; a test file may patch urlopen again on top."""
    def refuse(*a, **k):
        raise AssertionError("network used in a test")
    monkeypatch.setattr(urllib.request, "urlopen", refuse)


def _identity(monkeypatch) -> None:
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Test")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "test@example.com")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Test")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "test@example.com")


@pytest.fixture
def messy(tmp_path, monkeypatch) -> Messy:
    """The synthetic grown research repository (tests/messy_repo.py), HEAD at its base."""
    _identity(monkeypatch)
    return build_messy_repo(tmp_path / "messy")


@pytest.fixture
def project(tmp_path, monkeypatch) -> Project:
    _identity(monkeypatch)
    proj = init_project(tmp_path / "proj", "proj")
    # Tests commit deliberate violations; the hook is exercised in test_hook.py.
    (proj.root / ".git" / "hooks" / "pre-commit").unlink(missing_ok=True)
    # Most tests cover the per-record rules older projects keep; test_lean.py has the default.
    cfg = proj.root / ".demon" / "config.yaml"
    data = read_yaml(cfg)
    data["review"]["policy"] = "each"
    data["review"]["prereg"] = "optional"
    write_yaml(cfg, data)
    proj.config.review.policy = "each"
    proj.config.review.prereg = "optional"
    plan = proj.root / "PLAN.md"
    with plan.open("a", encoding="utf-8", newline="\n") as f:
        f.write("| Q-01 | test question | active | |\n")
    subprocess.run(["git", "add", "-A"], cwd=proj.root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "test: add question"], cwd=proj.root, check=True)
    return proj
