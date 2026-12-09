import subprocess

import pytest
from typer.testing import CliRunner

from maxwells_demon.cli import app
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.project import NotAProject, Project
from maxwells_demon.scaffold import init_project
from maxwells_demon.frontmatter import read_yaml

DIRS = ["decisions", "claims", "studies", "papers", "library", "tests",
        "literature/summaries", "literature/refs", "log", "archive",
        ".demon/agents", ".demon/skills", ".demon/cache"]


@pytest.fixture(autouse=True)
def git_env(monkeypatch):
    for k, v in [("AUTHOR_NAME", "T"), ("AUTHOR_EMAIL", "t@e.com"),
                 ("COMMITTER_NAME", "T"), ("COMMITTER_EMAIL", "t@e.com")]:
        monkeypatch.setenv(f"GIT_{k}", v)


def test_init_creates_tree(tmp_path):
    root = tmp_path / "p"
    init_project(root, "p")
    for d in DIRS:
        assert (root / d).is_dir(), d
    cfg = DemonConfig(**read_yaml(root / ".demon/config.yaml"))
    assert cfg.toolkit_version == "0.1.0"
    assert cfg.setup == "pending"
    msg = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=root,
                         capture_output=True, text=True, check=True).stdout
    assert "Demon-Init: 0.1.0" in msg
    assert "| ID | question | status | studies |" in (root / "PLAN.md").read_text()


def test_find_from_subfolder(tmp_path):
    p = init_project(tmp_path / "p", "p")
    assert Project.find(p.root / "studies").root == p.root


def test_find_outside_project_raises(tmp_path):
    with pytest.raises(NotAProject):
        Project.find(tmp_path)


def test_cli_init(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init", "demo"])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "demo" / ".demon" / "config.yaml").is_file()


def test_cli_version():
    r = CliRunner().invoke(app, ["--version"])
    assert r.exit_code == 0
    assert "0.1.0" in r.output


def test_gitignore_covers_python_caches(tmp_path):
    p = init_project(tmp_path / "p", "p")
    lines = (p.root / ".gitignore").read_text().split()
    for pat in ("__pycache__/", "*.pyc", ".pytest_cache/"):
        assert pat in lines


@pytest.fixture
def no_identity(tmp_path, monkeypatch):
    for k in ("AUTHOR_NAME", "AUTHOR_EMAIL", "COMMITTER_NAME", "COMMITTER_EMAIL"):
        monkeypatch.delenv(f"GIT_{k}", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("EMAIL", raising=False)


def test_init_without_git_identity_creates_nothing(tmp_path, monkeypatch, no_identity):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init", "demo"])
    assert r.exit_code == 1
    assert r.output.strip().splitlines() == [
        "error: git user.name/user.email not set "
        "(git config --global user.name 'Your Name'; "
        "git config --global user.email you@example.com)"]
    assert not (tmp_path / "demo").exists()


def test_init_git_failure_removes_what_was_created(tmp_path, monkeypatch):
    from maxwells_demon import gitutil, scaffold

    def failing(*a, **k):
        raise gitutil.GitError("simulated")

    monkeypatch.setattr(scaffold.gitutil, "commit", failing)
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init", "demo"])
    assert r.exit_code == 1 and "error:" in r.output and "Traceback" not in r.output
    assert not (tmp_path / "demo").exists()
    # an existing empty repo keeps its .git but nothing else
    existing = tmp_path / "repo"
    existing.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=existing, check=True)
    r = CliRunner().invoke(app, ["init", "repo"])
    assert r.exit_code == 1
    assert [p.name for p in existing.iterdir()] == [".git"]
