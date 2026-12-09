import subprocess

import pytest
from typer.testing import CliRunner

from maxwells_demon import migrations
from maxwells_demon.cli import app

runner = CliRunner()


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def _head(root):
    return _git(root, "rev-parse", "HEAD").strip()


@pytest.fixture
def old(project, monkeypatch):
    cfg = project.root / ".demon/config.yaml"
    lines = [ln for ln in cfg.read_text(encoding="utf-8").splitlines()
             if not ln.startswith("layout:")]
    cfg.write_text("\n".join(lines + ["layout: 0"]) + "\n", encoding="utf-8", newline="\n")
    _git(project.root, "add", "-A")
    _git(project.root, "commit", "-q", "-m", "test: layout 0")
    monkeypatch.chdir(project.root)
    return project


def test_dry_run_prints_plan(old):
    before = _head(old.root)
    r = runner.invoke(app, ["migrate", "--dry-run"])
    assert r.exit_code == 0, r.output
    assert migrations.all_migrations()[0].title in r.output
    assert "dry run; nothing changed" in r.output
    assert _head(old.root) == before
    assert _git(old.root, "status", "--porcelain") == ""


def test_yes_applies(old):
    before = _head(old.root)
    r = runner.invoke(app, ["migrate", "--yes"])
    assert r.exit_code == 0, r.output
    assert "migrated (" in r.output and r.output.strip().endswith("run demon check")
    assert _head(old.root) != before
    assert "Demon-Migrate:" in _git(old.root, "log", "-1", "--format=%B")


def test_no_tty_without_yes_refused(old):
    before = _head(old.root)
    r = runner.invoke(app, ["migrate"])
    assert r.exit_code == 1
    assert "error: not a terminal; pass --yes to apply" in r.output
    assert _head(old.root) == before and _git(old.root, "status", "--porcelain") == ""


def test_declined_prints_not_applied(old, monkeypatch):
    monkeypatch.setattr("maxwells_demon.commands.migrate._is_tty", lambda: True)
    before = _head(old.root)
    r = runner.invoke(app, ["migrate"], input="n\n")
    assert r.exit_code == 0, r.output
    assert "Apply? [y/N] " in r.output and r.output.strip().endswith("not applied")
    assert _head(old.root) == before and _git(old.root, "status", "--porcelain") == ""


def test_already_up_to_date(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = runner.invoke(app, ["migrate", "--yes"])
    assert r.exit_code == 0, r.output
    assert "already up to date" in r.output


def test_error_exit_code_and_message(old):
    (old.root / "scratch.txt").write_text("x", encoding="utf-8")
    r = runner.invoke(app, ["migrate", "--yes"])
    assert r.exit_code == 1
    assert "error:" in r.output and "scratch.txt" in r.output


def test_up_to_date_without_tty_or_yes(project, monkeypatch):
    monkeypatch.chdir(project.root)
    monkeypatch.setattr("maxwells_demon.commands.migrate._is_tty", lambda: False)
    r = runner.invoke(app, ["migrate"])
    assert r.exit_code == 0 and "already up to date" in r.output
