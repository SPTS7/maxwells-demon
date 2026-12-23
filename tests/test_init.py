import subprocess

import pytest
from typer.testing import CliRunner

from maxwells_demon import __version__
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
    assert cfg.toolkit_version == __version__
    assert cfg.setup == "pending"
    from maxwells_demon.migrations import latest
    assert cfg.layout == latest() >= 1
    msg = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=root,
                         capture_output=True, text=True, check=True).stdout
    assert f"Demon-Init: {__version__}" in msg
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
    assert __version__ in r.output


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


def test_init_writes_agents_md_with_block_and_project_section(tmp_path):
    from maxwells_demon.managed import END, START, render_block
    from maxwells_demon.resources import load_skills
    p = init_project(tmp_path / "p", "p")
    text = (p.root / "AGENTS.md").read_text()
    assert text.startswith("# p\n")
    block = render_block(list(load_skills()), None)  # claude-code lists skills itself
    assert f"{START}\n{block}\n{END}" in text
    assert text.index(END) < text.index("## This project")
    assert text.rstrip().endswith("Not set up yet: follow setup.md of the demon skill.")


def test_claude_md_imports_agents(tmp_path):
    p = init_project(tmp_path / "p", "p")
    assert (p.root / "CLAUDE.md").read_text() == "@AGENTS.md\n"


def test_state_template_has_fixed_sections(tmp_path, monkeypatch):
    import re
    from maxwells_demon import state
    p = init_project(tmp_path / "p", "p")
    heads = lambda: re.findall(r"^## (.+)$", (p.root / "STATE.md").read_text(), re.M)  # noqa: E731
    want = [*state.AUTO, *state.MANUAL]
    assert heads() == want
    state.save_state(p)
    state.save_state(p)
    assert heads() == want


def test_plan_table_is_last(tmp_path):
    p = init_project(tmp_path / "p", "p")
    lines = (p.root / "PLAN.md").read_text().rstrip("\n").splitlines()
    assert lines[-2].startswith("| ID | question | status | studies |")
    assert lines[-1].startswith("|----")
    assert "## Questions" in lines


def test_init_prints_setup_hint(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init", "demo"])
    assert "Next: cd demo && claude   (the session opens the setup conversation)" in r.output
    assert ("Other harnesses: ask the agent to follow setup.md of the demon skill (see AGENTS.md)."
            in r.output)


def test_init_warns_without_pdftotext(tmp_path, monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init", "demo"])
    assert r.exit_code == 0
    assert ("warning: pdftotext not found (install poppler-utils); "
            "paper summaries will need it") in r.output


def _setup_done(project):
    import os
    old = os.getcwd()
    os.chdir(project.root)
    try:
        return CliRunner().invoke(app, ["setup", "done"])
    finally:
        os.chdir(old)


def test_setup_done_refused_with_placeholder(project):
    r = _setup_done(project)  # fixture adds Q-01 but AGENTS.md is still the placeholder
    assert r.exit_code == 1
    assert "setup.md" in r.output
    assert "setup: pending" in (project.root / ".demon/config.yaml").read_text()


def test_setup_done_refused_without_question(tmp_path, monkeypatch):
    p = init_project(tmp_path / "p", "p")
    agents = p.root / "AGENTS.md"
    agents.write_text(agents.read_text().replace(
        "Not set up yet: follow setup.md of the demon skill.", "Muon g-2 analysis."))
    monkeypatch.chdir(p.root)
    r = CliRunner().invoke(app, ["setup", "done"])
    assert r.exit_code == 1 and "Q-" in r.output


def test_setup_done_commits_trailer(project, monkeypatch):
    agents = project.root / "AGENTS.md"
    agents.write_text(agents.read_text().replace(
        "Not set up yet: follow setup.md of the demon skill.", "Muon g-2 analysis."))
    r = _setup_done(project)
    assert r.exit_code == 0, r.output
    assert "setup: done" in (project.root / ".demon/config.yaml").read_text()
    msg = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=project.root,
                         capture_output=True, text=True, check=True).stdout
    assert msg.startswith("chore: setup done") and "Demon-Setup: done" in msg


def test_init_commit_contains_harness_files(tmp_path):
    p = init_project(tmp_path / "p", "p")
    log = subprocess.run(["git", "log", "--format=%s"], cwd=p.root, capture_output=True,
                         text=True, check=True).stdout.splitlines()
    assert log == ["chore: demon init"]
    stat = subprocess.run(["git", "show", "--stat=200", "--format=%B", "HEAD"], cwd=p.root,
                          capture_output=True, text=True, check=True).stdout
    for path in (".claude/settings.json", ".demon/generated.json",
                 ".github/workflows/demon-check.yml", ".claude/agents/reviewer.md"):
        assert path in stat
    assert f"Demon-Init: {__version__}" in stat
    assert subprocess.run(["git", "status", "--porcelain"], cwd=p.root, capture_output=True,
                          text=True, check=True).stdout == ""


def test_fresh_project_has_no_findings_after_init(tmp_path):
    from maxwells_demon.checks import run_checks
    p = init_project(tmp_path / "p", "p")
    assert [f for f in run_checks(p) if f.rule == "sync-current"] == []
    assert [f for f in run_checks(p) if f.level == "error"] == []


def test_init_sync_failure_removes_everything(tmp_path, monkeypatch):
    from maxwells_demon import sync

    def failing(*a, **k):
        raise sync.SyncError("simulated")

    monkeypatch.setattr(sync, "build_plan", failing)
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init", "demo"])
    assert r.exit_code == 1 and "simulated" in r.output
    assert not (tmp_path / "demo").exists()


def test_new_project_checks_clean(tmp_path):
    from maxwells_demon.checks import run_checks
    p = init_project(tmp_path / "p", "p")
    assert [f for f in run_checks(p) if f.level == "error"] == []


def _fill_agents(project):
    agents = project.root / "AGENTS.md"
    agents.write_text(agents.read_text(encoding="utf-8").replace(
        "Not set up yet: follow setup.md of the demon skill.", "Muon g-2 analysis."), encoding="utf-8")


def test_setup_done_skips_hook_after_preflight(project):
    _fill_agents(project)
    hook = project.root / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    r = _setup_done(project)
    assert r.exit_code == 0, r.output
    assert "setup: done" in (project.root / ".demon/config.yaml").read_text()


def test_setup_done_preflight_failure_restores_config(project):
    _fill_agents(project)
    skill = project.root / ".demon" / "skills" / "extra" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: extra\ndescription: Use when testing.\n---\nBody.\n",
                     encoding="utf-8")  # harness files now stale: sync-current fails
    cfg = project.root / ".demon/config.yaml"
    before = cfg.read_bytes()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=project.root,
                          capture_output=True, text=True, check=True).stdout
    r = _setup_done(project)
    assert r.exit_code == 1 and "sync-current" in r.output
    assert cfg.read_bytes() == before
    assert subprocess.run(["git", "rev-parse", "HEAD"], cwd=project.root,
                          capture_output=True, text=True, check=True).stdout == head


def test_setup_done_commit_failure_restores_config(project, monkeypatch):
    from maxwells_demon import gitutil
    _fill_agents(project)
    cfg = project.root / ".demon/config.yaml"
    before = cfg.read_bytes()

    def boom(*a, **k):
        raise gitutil.GitError("simulated commit failure")

    monkeypatch.setattr(gitutil, "commit", boom)
    r = _setup_done(project)
    assert r.exit_code == 1 and "simulated commit failure" in r.output
    assert "Traceback" not in r.output
    assert cfg.read_bytes() == before
    status = subprocess.run(["git", "status", "--porcelain", "--", ".demon/config.yaml"],
                            cwd=project.root, capture_output=True, text=True,
                            check=True).stdout
    assert status == ""


def test_setup_done_twice_is_a_no_op(project):
    _fill_agents(project)
    assert _setup_done(project).exit_code == 0
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=project.root,
                          capture_output=True, text=True, check=True).stdout
    r = _setup_done(project)
    assert r.exit_code == 0 and "setup already done" in r.output
    assert subprocess.run(["git", "rev-parse", "HEAD"], cwd=project.root,
                          capture_output=True, text=True, check=True).stdout == head


def test_setup_done_needs_a_question_table_row(tmp_path, monkeypatch):
    p = init_project(tmp_path / "p", "p")
    agents = p.root / "AGENTS.md"
    agents.write_text(agents.read_text().replace(
        "Not set up yet: follow setup.md of the demon skill.", "Muon g-2 analysis."))
    with (p.root / "PLAN.md").open("a", encoding="utf-8") as f:
        f.write("\nWe will add Q-01 later.\n")
    monkeypatch.chdir(p.root)
    r = CliRunner().invoke(app, ["setup", "done"])
    assert r.exit_code == 1 and "Q-" in r.output


def _git_out(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          check=True).stdout.strip()


def test_f01_init_author_sets_local_identity(tmp_path, monkeypatch):
    # the autouse fixture sets GIT_AUTHOR_*/GIT_COMMITTER_* to t@e.com; --author must win
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init", "demo", "--author", "Ada Lovelace <ada@example.org>"])
    assert r.exit_code == 0, r.output
    root = tmp_path / "demo"
    assert _git_out(root, "log", "-1", "--format=%an <%ae>|%cn <%ce>") == \
        "Ada Lovelace <ada@example.org>|Ada Lovelace <ada@example.org>"
    assert _git_out(root, "config", "--local", "user.email") == "ada@example.org"
    assert _git_out(root, "config", "--local", "user.name") == "Ada Lovelace"
    assert "first commit authored as" not in r.output


@pytest.mark.parametrize("bad", ["Ada", "Ada <>", "<a@b.c>", "Ada <not an email>",
                                 "Ada <a@b.c> extra", "Ada\n <a@b.c>"])
def test_init_author_malformed_refused(tmp_path, monkeypatch, bad):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init", "demo", "--author", bad])
    assert r.exit_code == 1
    assert "--author" in r.output
    assert not (tmp_path / "demo").exists()


def test_f01_init_reports_identity(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init", "demo"])
    assert r.exit_code == 0, r.output
    assert ("first commit authored as T t@e.com (git config); "
            "use --author to choose another identity") in r.output
