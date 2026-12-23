import os
import stat
import subprocess

import pytest
from typer.testing import CliRunner

from maxwells_demon.cli import app
from maxwells_demon.scaffold import InitError, init_project, install_git_hook


@pytest.fixture(autouse=True)
def git_env(monkeypatch):
    for k, v in [("AUTHOR_NAME", "T"), ("AUTHOR_EMAIL", "t@e.com"),
                 ("COMMITTER_NAME", "T"), ("COMMITTER_EMAIL", "t@e.com")]:
        monkeypatch.setenv(f"GIT_{k}", v)


@pytest.fixture
def hooked(project):
    install_git_hook(project)
    return project


def _stub_demon(tmp_path, exit_code):
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    stub = bindir / "demon"
    stub.write_text(f'#!/bin/sh\necho "stub demon $*" >> "{tmp_path}/calls"\nexit {exit_code}\n')
    stub.chmod(0o755)
    return bindir


def _run_hook(project, path_prefix):
    env = dict(os.environ)
    env["PATH"] = f"{path_prefix}{os.pathsep}{env['PATH']}"
    hook = project.root / ".git" / "hooks" / "pre-commit"
    return subprocess.run([str(hook)], cwd=project.root, env=env, capture_output=True, text=True)


def _repo_with_hook(tmp_path, body):
    root = tmp_path / "p"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
    hooks = root / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    (hooks / "pre-commit").write_text(body)
    (hooks / "pre-commit").chmod(0o755)
    return root, hooks


def test_init_installs_executable_hook(hooked):
    project = hooked
    hook = project.root / ".git" / "hooks" / "pre-commit"
    assert hook.is_file()
    assert hook.read_text().startswith("#!/bin/sh\n")
    assert hook.stat().st_mode & stat.S_IXUSR
    assert "demon check --fast" in hook.read_text()


def test_init_writes_and_commits_gitattributes(project):
    assert (project.root / ".gitattributes").read_text().splitlines() == [
        "* text=auto eol=lf", "studies/*/runs/** -text", "explore/** -text"]
    tracked = subprocess.run(["git", "ls-files"], cwd=project.root, capture_output=True,
                             text=True, check=True).stdout.split()
    assert ".gitattributes" in tracked


def test_hook_runs_demon_check_fast(hooked, tmp_path):
    project = hooked
    r = _run_hook(project, _stub_demon(tmp_path, 0))
    assert r.returncode == 0
    assert "stub demon check --fast" in (tmp_path / "calls").read_text()


def test_hook_fails_when_check_fails(hooked, tmp_path):
    project = hooked
    assert _run_hook(project, _stub_demon(tmp_path, 1)).returncode == 1


def test_hook_without_demon_warns_and_passes(hooked):
    project = hooked
    r = subprocess.run(["/bin/sh", str(project.root / ".git/hooks/pre-commit")],
                       cwd=project.root, env={"PATH": "/nonexistent"},
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert "warning" in r.stderr and "demon" in r.stderr


def test_existing_hook_is_chained(tmp_path):
    root, hooks = _repo_with_hook(tmp_path, f'#!/bin/sh\necho ran >> "{tmp_path}/local"\n')
    proj = init_project(root, "p")
    assert (hooks / "pre-commit.local").read_text().endswith('/local"\n')
    r = _run_hook(proj, _stub_demon(tmp_path, 0))
    assert r.returncode == 0
    assert (tmp_path / "local").read_text() == "ran\n"
    assert (tmp_path / "calls").exists()


def test_failing_local_hook_fails_and_skips_check(tmp_path):
    root, _ = _repo_with_hook(tmp_path, "#!/bin/sh\nexit 3\n")
    proj = init_project(root, "p")
    r = _run_hook(proj, _stub_demon(tmp_path, 0))
    assert r.returncode == 3
    assert not (tmp_path / "calls").exists()


def test_install_is_idempotent(hooked):
    project = hooked
    hooks = project.root / ".git" / "hooks"
    before = (hooks / "pre-commit").read_text()
    install_git_hook(project)
    install_git_hook(project)
    assert (hooks / "pre-commit").read_text() == before
    assert not (hooks / "pre-commit.local").exists()


def test_install_does_not_clobber_local_name(hooked):
    project = hooked
    hooks = project.root / ".git" / "hooks"
    (hooks / "pre-commit.local").write_text("#!/bin/sh\n# mine\n")
    (hooks / "pre-commit").write_text("#!/bin/sh\n# foreign\n")
    assert install_git_hook(project) is False
    assert "# foreign" in (hooks / "pre-commit").read_text()
    assert "# mine" in (hooks / "pre-commit.local").read_text()


def test_init_refuses_existing_demon_project(project):
    with pytest.raises(InitError, match=r"\.demon"):
        init_project(project.root, "again")


def test_init_refuses_non_empty_dir(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "notes.txt").write_text("mine")
    with pytest.raises(InitError, match="not empty"):
        init_project(root, "p")
    assert not (root / ".demon").exists()


def test_init_allows_empty_existing_dir(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    init_project(root, "p")
    assert (root / ".demon" / "config.yaml").is_file()


def test_init_in_fresh_repo_stages_only_its_own_files(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
    (root / "staged.txt").write_text("not mine")
    subprocess.run(["git", "add", "staged.txt"], cwd=root, check=True)
    # staged.txt makes the dir non-empty -> refused; remove it from the tree but keep it staged
    (root / "staged.txt").unlink()
    init_project(root, "p")
    files = subprocess.run(["git", "show", "--name-only", "--format=", "HEAD"], cwd=root,
                           capture_output=True, text=True, check=True).stdout.split()
    assert "staged.txt" not in files
    assert ".demon/config.yaml" in files


def test_cli_init_error_exit_1(project, monkeypatch):
    monkeypatch.chdir(project.root.parent)
    r = CliRunner().invoke(app, ["init", "proj"])
    assert r.exit_code == 1
    assert "error:" in r.output


def test_hook_is_silent_noop_outside_demon_project(tmp_path):
    from maxwells_demon.scaffold import HOOK
    root, hooks = _repo_with_hook(tmp_path, HOOK)
    env = dict(os.environ)
    env["PATH"] = f"{_stub_demon(tmp_path, 1)}{os.pathsep}{env['PATH']}"
    r = subprocess.run([str(hooks / "pre-commit")], cwd=root, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert r.stdout == "" and r.stderr == ""
    assert not (tmp_path / "calls").exists()


def test_hook_uses_parameter_expansion_not_dirname():
    from maxwells_demon.scaffold import HOOK
    assert "${0%/*}" in HOOK and "dirname" not in HOOK


def _global_hooks_path(tmp_path, monkeypatch):
    shared = tmp_path / "shared-hooks"
    shared.mkdir()
    cfg = tmp_path / "gitconfig"
    cfg.write_text(f"[core]\n\thooksPath = {shared}\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg))
    return shared


def test_install_refuses_hooks_dir_outside_git_dir(project, tmp_path, monkeypatch):
    shared = _global_hooks_path(tmp_path, monkeypatch)
    assert install_git_hook(project) is False
    assert list(shared.iterdir()) == []


def test_cli_init_warns_when_hook_not_installed(tmp_path, monkeypatch):
    shared = _global_hooks_path(tmp_path, monkeypatch)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    r = CliRunner().invoke(app, ["init", "proj"])
    assert r.exit_code == 0, r.output
    assert "warning: pre-commit hook not installed (" in r.output
    assert list(shared.iterdir()) == []
    assert (work / "proj" / ".demon" / "config.yaml").is_file()
