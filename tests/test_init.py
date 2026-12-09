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
