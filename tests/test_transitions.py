import sys

import pytest
from typer.testing import CliRunner

from maxwells_demon import gitutil
from maxwells_demon.approve import approve
from maxwells_demon.checks import run_checks
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_md, read_yaml, write_md, write_yaml
from maxwells_demon.lock import lock_study
from maxwells_demon.new import PREREG_HEADINGS, new_review, new_study
from maxwells_demon.runs import RunError, run_study
from maxwells_demon.transitions import TransitionError, advance


class Tty:
    def isatty(self):
        return True


def _commit_all(project, msg="wip"):
    gitutil.git(project.root, "add", "-A")
    gitutil.git(project.root, "commit", "-q", "--allow-empty", "-m", msg)


def _study(project, mode="confirmatory"):
    sdir = new_study(project, "demo", "Q-01")
    body = "\n".join(f"## {h}\n\ncontent for {h}\n" for h in PREREG_HEADINGS)
    (sdir / "prereg.md").write_text(body, encoding="utf-8", newline="\n")
    if mode != "confirmatory":
        data = read_yaml(sdir / "study.yaml")
        data["mode"] = mode
        write_yaml(sdir / "study.yaml", data)
    _commit_all(project, "study")
    return sdir


def _running(project, code="pass", verdict_md=True):
    """A locked confirmatory study with one run (successful unless `code` fails)."""
    sdir = _study(project)
    lock_study(project, "S-001")
    try:
        run_study(project, "S-001", [sys.executable, "-c", code], no_cache=True)
    except RunError:
        pass
    if verdict_md:
        (sdir / "verdict.md").write_text("# Verdict\n\nSupported: tau matches.\n",
                                         encoding="utf-8", newline="\n")
        _commit_all(project, "verdict")
    return sdir


def _status(sdir):
    return read_yaml(sdir / "study.yaml")


def _pass_review(project, target="S-001"):
    p = new_review(project, target, "L1")
    meta, body = read_md(p)
    meta["result"] = "passed"
    write_md(p, meta, body)
    _commit_all(project, "review")
    return p


def test_analysed_needs_successful_confirmatory_run(project):
    sdir = _study(project)
    lock_study(project, "S-001")
    run_study(project, "S-001", [sys.executable, "-c", "pass"], exploratory=True,
              no_cache=True)
    # an exploratory run leaves the study preregistered
    with pytest.raises(TransitionError, match="running"):
        advance(project, "S-001", "analysed", verdict="supported")
    sdir2 = sdir  # a failed confirmatory run moves it to running but counts for nothing
    with pytest.raises(RunError):
        run_study(project, "S-001", [sys.executable, "-c", "raise SystemExit(3)"],
                  no_cache=True)
    assert _status(sdir2)["status"] == "running"
    (sdir / "verdict.md").write_text("# Verdict\n\nyes\n", encoding="utf-8")
    _commit_all(project)
    before = gitutil.head(project.root)
    with pytest.raises(TransitionError, match="confirmatory run.*demon run S-001"):
        advance(project, "S-001", "analysed", verdict="supported")
    assert gitutil.head(project.root) == before
    assert _status(sdir)["status"] == "running"


def test_analysed_needs_verdict_md(project):
    sdir = _running(project, verdict_md=False)
    with pytest.raises(TransitionError, match="verdict.md"):
        advance(project, "S-001", "analysed", verdict="supported")
    (sdir / "verdict.md").write_text("# Verdict\n\nyes\n", encoding="utf-8")
    with pytest.raises(TransitionError, match="commit"):  # uncommitted
        advance(project, "S-001", "analysed", verdict="supported")
    (sdir / "verdict.md").write_text("  \n", encoding="utf-8")
    _commit_all(project)
    with pytest.raises(TransitionError, match="empty"):
        advance(project, "S-001", "analysed", verdict="supported")


def test_analysed_needs_a_confirming_verdict(project):
    _running(project)
    with pytest.raises(TransitionError, match="--verdict"):
        advance(project, "S-001", "analysed")
    with pytest.raises(TransitionError, match="--verdict"):
        advance(project, "S-001", "analysed", verdict="exploratory")


def test_analysed_sets_verdict_and_trailer(project):
    sdir = _running(project)
    sha = advance(project, "S-001", "analysed", verdict="refuted")
    assert gitutil.head(project.root) == sha
    data = _status(sdir)
    assert data["status"] == "analysed" and data["verdict"] == "refuted"
    assert gitutil.git(project.root, "log", "-1", "--format=%s") == "study: S-001 analysed"
    got = gitutil.git(project.root, "log", "-1",
                      "--format=%(trailers:key=Demon-Transition,valueonly)")
    assert got == "S-001 analysed"
    files = gitutil.git(project.root, "show", "--name-only", "--format=", "HEAD")
    assert files.splitlines() == [(sdir / "study.yaml").relative_to(project.root).as_posix()]
    assert gitutil.is_clean(project.root)


def test_reviewed_needs_qualifying_review(project):
    sdir = _running(project)
    advance(project, "S-001", "analysed", verdict="supported")
    with pytest.raises(TransitionError,
                       match=r"S-001 has no passed L1 review after its last change; "
                             r"run: demon new review S-001 --level L1"):
        advance(project, "S-001", "reviewed")
    p = new_review(project, "S-001", "L1")
    meta, body = read_md(p)
    meta["result"] = "passed"
    write_md(p, meta, body)  # passed but not committed: does not count
    with pytest.raises(TransitionError, match="no passed L1 review"):
        advance(project, "S-001", "reviewed")
    _commit_all(project, "review")
    advance(project, "S-001", "reviewed")
    assert _status(sdir)["status"] == "reviewed"


def test_close_requires_reviewed(project):
    sdir = _running(project)
    advance(project, "S-001", "analysed", verdict="supported")
    with pytest.raises(TransitionError, match="demon study reviewed S-001"):
        advance(project, "S-001", "closed")
    assert _status(sdir)["status"] == "analysed"


def test_skipping_a_step_refused(project):
    sdir = _running(project)
    before = gitutil.head(project.root)
    with pytest.raises(TransitionError, match="S-001 is running"):
        advance(project, "S-001", "closed")
    with pytest.raises(TransitionError, match="S-001 is running"):
        advance(project, "S-001", "reviewed")
    assert gitutil.head(project.root) == before
    assert _status(sdir)["status"] == "running"


def test_full_path_then_approve(project, monkeypatch):
    sdir = _running(project)
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["study", "analysed", "S-001", "--verdict", "supported"])
    assert r.exit_code == 0, r.output
    _pass_review(project)
    r = CliRunner().invoke(app, ["study", "reviewed", "S-001"])
    assert r.exit_code == 0, r.output
    r = CliRunner().invoke(app, ["study", "close", "S-001"])
    assert r.exit_code == 0, r.output
    assert "ask the user to run: demon approve S-001" in r.output
    data = _status(sdir)
    assert data["status"] == "closed" and data["verdict"] == "supported"
    promo = [f for f in run_checks(project) if f.rule == "promotion"]
    assert promo and "S-001" in promo[0].message  # closed, not yet approved
    approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")  # no second review
    assert [f for f in run_checks(project) if f.rule == "promotion"] == []
    assert [f for f in run_checks(project) if f.level == "error"] == []


def test_exploratory_closes_directly_with_exploratory_verdict(project):
    sdir = _study(project, mode="exploratory")
    advance(project, "S-001", "closed")
    data = _status(sdir)
    assert data["status"] == "closed" and data["verdict"] == "exploratory"
    got = gitutil.git(project.root, "log", "-1",
                      "--format=%(trailers:key=Demon-Transition,valueonly)")
    assert got == "S-001 closed"
    assert [f for f in run_checks(project, fast=True) if f.rule == "verdict"] == []
    with pytest.raises(TransitionError, match="S-001 is closed"):
        advance(project, "S-001", "closed")


def test_exploratory_analysed_refused(project):
    _study(project, mode="exploratory")
    for to in ("analysed", "reviewed"):
        with pytest.raises(TransitionError,
                           match="exploratory studies close directly: demon study close S-001"):
            advance(project, "S-001", to, verdict="supported")


def test_dirty_study_yaml_refused(project):
    sdir = _running(project)
    data = _status(sdir)
    data["slug"] = "edited"
    write_yaml(sdir / "study.yaml", data)
    before = gitutil.head(project.root)
    with pytest.raises(TransitionError, match="uncommitted"):
        advance(project, "S-001", "analysed", verdict="supported")
    assert gitutil.head(project.root) == before
    assert _status(sdir)["slug"] == "edited"


def test_failed_commit_restores_study_yaml(project, monkeypatch):
    sdir = _running(project)
    original = (sdir / "study.yaml").read_bytes()

    def boom(*a, **k):
        raise gitutil.GitError("nope")
    monkeypatch.setattr(gitutil, "commit", boom)
    with pytest.raises(TransitionError, match="nothing changed"):
        advance(project, "S-001", "analysed", verdict="supported")
    assert (sdir / "study.yaml").read_bytes() == original
    assert gitutil.is_clean(project.root)


def test_unknown_study(project):
    with pytest.raises(TransitionError, match="S-042"):
        advance(project, "S-042", "closed")


def test_cli_error_exit(project, monkeypatch):
    _study(project)
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["study", "close", "S-001"])
    assert r.exit_code == 1
    assert "error: S-001 is draft" in r.output
