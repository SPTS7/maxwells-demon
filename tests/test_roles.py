import subprocess

from maxwells_demon import new
from maxwells_demon.checks import RULES, run_checks


def _commit(project, msg):
    subprocess.run(["git", "add", "-A"], cwd=project.root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=project.root, check=True)
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=project.root,
                          capture_output=True, text=True, check=True).stdout.strip()


def _roles(project):
    return [f for f in run_checks(project) if f.rule == "role-trailer"]


def _claim(project, msg):
    new.new_claim(project, "stmt")
    return _commit(project, msg)


def test_commit_without_role_reported(project):
    h = _claim(project, "add claim")
    f = _roles(project)
    assert len(f) == 1 and f[0].level == "warning" and h in f[0].message and f[0].path == ""


def test_commit_with_role_clean(project):
    _claim(project, "add claim\n\nDemon-Role: researcher")
    assert _roles(project) == []


def test_tool_commits_exempt(project):
    _claim(project, "tool\n\nDemon-Lock: S-001")
    _claim(project, "tool\n\nDemon-Run: abc")
    assert _roles(project) == []


def test_new_study_commit_has_tool_trailer(project):
    new.new_study(project, "demo", "Q-01")
    msg = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=project.root,
                         capture_output=True, text=True, check=True).stdout
    assert "Demon-New: S-001" in msg
    assert _roles(project) == []


def test_unknown_role_reported(project):
    h = _claim(project, "x\n\nDemon-Role: wizard")
    f = _roles(project)
    assert len(f) == 1 and "unknown Demon-Role 'wizard'" in f[0].message and h in f[0].message


def test_project_role_known(project):
    d = project.root / ".demon" / "agents"
    d.mkdir(parents=True, exist_ok=True)
    (d / "theorist.md").write_text(
        "---\nname: theorist\ndescription: thinks\ntier: standard\ntools: [read]\n---\nThink.\n",
        encoding="utf-8")
    _claim(project, "x\n\nDemon-Role: theorist")
    assert _roles(project) == []


def test_code_only_commit_ignored(project):
    (project.root / "library").mkdir(exist_ok=True)
    (project.root / "library" / "a.py").write_text("x = 1\n")
    _commit(project, "code")
    assert _roles(project) == []


def test_many_fold(project):
    for i in range(7):
        _claim(project, f"c{i}")
    f = _roles(project)
    assert len(f) == 1 and "7 commits" in f[0].message and "and 2 more" in f[0].message


def test_not_in_fast_checks(project):
    _claim(project, "add claim")
    assert not any(f.rule == "role-trailer" for f in run_checks(project, fast=True))
    assert any(n == "role-trailer" and not fast for n, fast, _ in RULES)


def test_f03_role_trailer_message_explains_one_block(project):
    _claim(project, "add claim")
    msg = _roles(project)[0].message
    assert "one block" in msg and "no blank line" in msg


def test_f03_blank_line_splits_trailers(project):
    _claim(project, "x\n\nDemon-Role: researcher\n\nCo-Authored-By: A <a@b.c>")
    assert len(_roles(project)) == 1
