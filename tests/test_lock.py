import pytest
from typer.testing import CliRunner

from maxwells_demon import gitutil
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.lock import (LockError, lock_amendment, lock_commit,
                                 lock_study, prereg_hash, prereg_weaknesses,
                                 validate_prereg)
from maxwells_demon.new import PREREG_HEADINGS, new_study


def _fill(sdir):
    body = "\n".join(f"## {h}\n\nx = 1 within 0.1 ({h})\n" for h in PREREG_HEADINGS)
    (sdir / "prereg.md").write_text(body, encoding="utf-8", newline="\n")


def _prereg(**sections):
    return "\n".join(f"## {h}\n\n{sections.get(h, 'x')}\n" for h in PREREG_HEADINGS)


@pytest.fixture
def study(project):
    sdir = new_study(project, "demo", "Q-01")
    _fill(sdir)
    return sdir


def test_lock_rejects_empty_section(project):
    sdir = new_study(project, "demo", "Q-01")
    problems = validate_prereg((sdir / "prereg.md").read_text(encoding="utf-8"))
    assert len(problems) == 6
    with pytest.raises(LockError):
        lock_study(project, "S-001")
    assert read_yaml(sdir / "study.yaml")["status"] == "draft"


def test_validate_missing_heading():
    text = "\n".join(f"## {h}\n\nx\n" for h in PREREG_HEADINGS[1:])
    assert validate_prereg(text) == [PREREG_HEADINGS[0]]


def test_lock_records_hash_and_trailer(project, study):
    h = lock_study(project, "S-001")
    meta = read_yaml(study / "study.yaml")
    assert meta["status"] == "preregistered"
    assert meta["lock_hash"] == prereg_hash(study / "prereg.md")
    assert gitutil.commits_with_trailer(project.root, "Demon-Lock", "S-001") == [h]
    assert gitutil.is_clean(project.root)


def test_lock_refuses_dirty_outside_study(project, study):
    (project.root / "stray.txt").write_text("x", encoding="utf-8")
    with pytest.raises(LockError):
        lock_study(project, "S-001")


def test_double_lock_rejected(project, study):
    lock_study(project, "S-001")
    with pytest.raises(LockError):
        lock_study(project, "S-001")


def _amend(study, name="A-01-2026-12-09.md"):
    f = study / "amendments" / name
    f.write_text("change of plan\n", encoding="utf-8")
    return f


def test_amendment_locked_with_results_seen_flag(project, study):
    lock_study(project, "S-001")
    f = _amend(study)
    h = lock_amendment(project, "S-001", f, results_seen=True)
    am = read_yaml(study / "study.yaml")["amendments"]
    assert am == [{"id": "A-01", "hash": prereg_hash(f), "results_seen": True}]
    assert gitutil.commits_with_trailer(project.root, "Demon-Lock", "S-001/A-01") == [h]


def test_amendment_bad_name_or_unlocked(project, study):
    with pytest.raises(LockError):
        lock_amendment(project, "S-001", _amend(study), results_seen=False)
    lock_study(project, "S-001")
    with pytest.raises(LockError):
        lock_amendment(project, "S-001", _amend(study, "notes.md"), results_seen=False)
    outside = project.root / "A-01-2026-12-09.md"
    outside.write_text("x", encoding="utf-8")
    with pytest.raises(LockError):
        lock_amendment(project, "S-001", outside, results_seen=False)


def test_lock_commit_found(project, study):
    assert lock_commit(project, "S-001") is None
    h = lock_study(project, "S-001")
    assert lock_commit(project, "S-001") == h
    a = lock_amendment(project, "S-001", _amend(study), results_seen=False)
    assert lock_commit(project, "S-001", "A-01") == a
    assert lock_commit(project, "S-001") == h


def test_cli_lock(project, study, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["lock", "S-001"])
    assert r.exit_code == 0, r.output
    f = _amend(study)
    r = CliRunner().invoke(app, ["lock", "S-001", "--amendment", str(f), "--results-seen"])
    assert r.exit_code == 0, r.output
    r = CliRunner().invoke(app, ["lock", "S-001"])
    assert r.exit_code == 1

def _failing_hook(project):
    hook = project.root / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    return hook


@pytest.fixture
def failing_commit(monkeypatch):
    real = gitutil.commit

    def fail(*a, **k):
        raise gitutil.GitError("simulated commit failure")

    monkeypatch.setattr(gitutil, "commit", fail)
    return lambda: monkeypatch.setattr(gitutil, "commit", real)


def test_lock_study_commit_failure_restores_state(project, study, failing_commit):
    before = (study / "study.yaml").read_bytes()
    with pytest.raises(LockError):
        lock_study(project, "S-001")
    assert (study / "study.yaml").read_bytes() == before
    assert gitutil.git(project.root, "diff", "--cached", "--name-only") == ""
    assert lock_commit(project, "S-001") is None
    failing_commit()
    assert lock_study(project, "S-001")


def test_lock_amendment_commit_failure_restores_state(project, study, monkeypatch):
    lock_study(project, "S-001")
    f = _amend(study)
    before = (study / "study.yaml").read_bytes()
    real = gitutil.commit
    monkeypatch.setattr(gitutil, "commit",
                        lambda *a, **k: (_ for _ in ()).throw(gitutil.GitError("boom")))
    with pytest.raises(LockError):
        lock_amendment(project, "S-001", f, results_seen=True)
    assert (study / "study.yaml").read_bytes() == before
    assert gitutil.git(project.root, "diff", "--cached", "--name-only") == ""
    assert f.exists()
    monkeypatch.setattr(gitutil, "commit", real)
    assert lock_amendment(project, "S-001", f, results_seen=True)


def test_lock_commits_skip_hooks(project, study):
    _failing_hook(project)
    assert lock_study(project, "S-001")
    assert lock_amendment(project, "S-001", _amend(study), results_seen=False)


def test_lock_preflight_refuses_failing_tree(project, study):
    bad = project.root / "claims" / "C-0001.md"
    bad.write_text("---\nid: C-0001\nstatus: nonsense\n---\n", encoding="utf-8")
    gitutil.git(project.root, "add", "-A")
    gitutil.git(project.root, "commit", "-q", "-m", "bad claim")
    with pytest.raises(LockError, match="schema"):
        lock_study(project, "S-001")
    assert read_yaml(study / "study.yaml")["status"] == "draft"


def test_crlf_prereg_locks_and_checks_clean(project, tmp_path):
    import subprocess

    from maxwells_demon.checks import run_checks
    from maxwells_demon.project import Project
    sdir = new_study(project, "demo", "Q-01")
    body = "".join(f"## {h}\r\n\r\nx = 1 within 0.1 ({h})\r\n\r\n" for h in PREREG_HEADINGS)
    (sdir / "prereg.md").write_bytes(body.encode("utf-8"))
    gitutil.git(project.root, "add", "-A")
    gitutil.git(project.root, "commit", "-q", "-m", "crlf prereg")
    lock_study(project, "S-001")
    errors = [f for f in run_checks(project) if f.level == "error"]
    assert errors == []
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(project.root), str(clone)], check=True)
    cproj = Project.find(clone)
    errors = [f for f in run_checks(cproj) if f.level == "error"]
    assert errors == []


def test_lock_commits_only_prereg_and_study_yaml(project, study):
    data = study / "analysis" / "raw.csv"
    data.write_text("1,2\n")
    sha = lock_study(project, "S-001")
    changed = gitutil.git(project.root, "show", "--name-only", "--format=", sha).split()
    rel = study.relative_to(project.root).as_posix()
    assert set(changed) <= {f"{rel}/prereg.md", f"{rel}/study.yaml"}
    assert f"{rel}/study.yaml" in changed
    assert "??" in gitutil.git(project.root, "status", "--porcelain", "--", str(data))


def test_new_lock_run_with_no_manual_commit(project):
    import sys
    from maxwells_demon.runs import run_study
    sdir = new_study(project, "flow", "Q-01")
    assert gitutil.is_clean(project.root)  # the scaffold commits itself
    _fill(sdir)
    lock_study(project, "S-001")
    meta = run_study(project, "S-001", [sys.executable, "-c", "pass"])
    assert meta.mode == "confirmatory" and meta.exit_code == 0


def test_weak_prereg_names_each_weak_section():
    text = _prereg(Predictions="it will be large", **{"Falsification criterion": "if it is wrong"})
    assert prereg_weaknesses(text) == ["Predictions: no number",
                                       "Falsification criterion: no number"]


def test_numeric_prereg_has_no_weaknesses():
    text = _prereg(Predictions="T_c = 2.2692 within 0.010",
                   **{"Falsification criterion": "refuted if the difference exceeds 0.010"})
    assert prereg_weaknesses(text) == []


def test_ids_and_fenced_code_are_not_numbers():
    text = _prereg(Predictions="see S-001, Q-01, C-0001, A-01, RV-0002 and R-2026-12-13",
                   **{"Falsification criterion": "```\nx = 5\n```\nnothing else"})
    assert prereg_weaknesses(text) == ["Predictions: no number",
                                       "Falsification criterion: no number"]


def test_lock_refuses_weak_prereg(project, study):
    (study / "prereg.md").write_text(
        _prereg(Predictions="it will be large", **{"Falsification criterion": "if it is wrong"}),
        encoding="utf-8", newline="\n")
    with pytest.raises(LockError, match="Predictions: no number"):
        lock_study(project, "S-001")
    assert read_yaml(study / "study.yaml")["status"] == "draft"


def test_f02_tbd_prereg_refused(project):
    sdir = new_study(project, "demo", "Q-01")
    (sdir / "prereg.md").write_text(
        "\n".join(f"## {h}\n\ntbd\n" for h in PREREG_HEADINGS), encoding="utf-8", newline="\n")
    with pytest.raises(LockError, match="too vague to lock"):
        lock_study(project, "S-001")
    assert read_yaml(sdir / "study.yaml")["status"] == "draft"
