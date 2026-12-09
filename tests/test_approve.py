import io

import pytest
from typer.testing import CliRunner

from maxwells_demon import gitutil
from maxwells_demon.approve import ApproveError, approval_summary, approve, latest_approval
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_md, write_md
from maxwells_demon.new import new_claim, new_review, new_study


class Tty:
    def isatty(self):
        return True


def _commit_all(project):
    gitutil.git(project.root, "add", "-A")
    gitutil.git(project.root, "commit", "-q", "--allow-empty", "-m", "wip")


def _pass_review(project, target, level="L1"):
    p = new_review(project, target, level)
    meta, body = read_md(p)
    meta["result"] = "passed"
    write_md(p, meta, body)
    _commit_all(project)


@pytest.fixture
def study(project):
    new_study(project, "x", "Q-01")
    _commit_all(project)
    return "S-001"


def test_non_tty_refused_no_commit(project, study):
    _pass_review(project, study)
    before = gitutil.head(project.root)
    with pytest.raises(ApproveError, match="interactive terminal"):
        approve(project, study, stdin=io.StringIO(), input_fn=lambda _: "yes")
    assert gitutil.head(project.root) == before


def test_requires_passed_review(project, study):
    with pytest.raises(ApproveError, match="review"):
        approve(project, study, stdin=Tty(), input_fn=lambda _: "yes")
    new_review(project, study, "L1")  # blocked
    _commit_all(project)
    before = gitutil.head(project.root)
    with pytest.raises(ApproveError):
        approve(project, study, stdin=Tty(), input_fn=lambda _: "yes")
    assert gitutil.head(project.root) == before


def test_level_too_low(project, study):
    project.config.review.promotion_level = "L2"
    _pass_review(project, study, "L1")
    with pytest.raises(ApproveError):
        approve(project, study, stdin=Tty(), input_fn=lambda _: "yes")


def test_l2_satisfies_l1(project, study):
    _pass_review(project, study, "L2")
    approve(project, study, stdin=Tty(), input_fn=lambda _: "yes")


def test_typed_no_aborts(project, study):
    _pass_review(project, study)
    before = gitutil.head(project.root)
    with pytest.raises(ApproveError, match="aborted"):
        approve(project, study, stdin=Tty(), input_fn=lambda _: "no")
    assert gitutil.head(project.root) == before
    assert latest_approval(project, study) is None


def test_approve_commit_trailers(project, study):
    _pass_review(project, study)
    sha = approve(project, study, stdin=Tty(), input_fn=lambda _: "yes")
    assert gitutil.head(project.root) == sha
    assert gitutil.git(project.root, "log", "-1", "--format=%s") == f"approve: {study}"
    got = gitutil.git(project.root, "log", "-1", "--format=%(trailers:key=Demon-Approved,valueonly)")
    assert got == study
    who = gitutil.git(project.root, "log", "-1", "--format=%(trailers:key=Demon-Approver,valueonly)")
    assert who == gitutil.user_name(project.root)
    assert latest_approval(project, study) == sha


def test_approve_commit_skips_hooks(project, study):
    _pass_review(project, study)
    hook = project.root / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    assert approve(project, study, stdin=Tty(), input_fn=lambda _: "yes")


def test_claim_summary_and_approve(project, study):
    c = new_claim(project, "E = mc^2")
    meta, body = read_md(c)
    meta["source"] = {"study": study, "run": "r1", "commit": "abc"}
    meta["values"] = {"E": 1.5}
    write_md(c, meta, body)
    _commit_all(project)
    _pass_review(project, "C-0001")
    s = approval_summary(project, "C-0001")
    assert "E = mc^2" in s and "RV-001" in s and "passed" in s
    approve(project, "C-0001", stdin=Tty(), input_fn=lambda _: "yes")


def test_study_summary(project, study):
    assert "Q-01" in approval_summary(project, study)


def test_unknown_target(project):
    with pytest.raises(ApproveError):
        approve(project, "S-099", stdin=Tty(), input_fn=lambda _: "yes")


def test_cli_non_tty(project, study, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["approve", study])
    assert r.exit_code == 1
    assert "error: demon approve must be run by a person" in r.output


def _claim_for(project, study):
    c = new_claim(project, "x")
    meta, body = read_md(c)
    meta["source"] = {"study": study}
    write_md(c, meta, body)
    _commit_all(project)
    return c


def test_approve_refuses_stale_review(project, study):
    from maxwells_demon.checks.claims import claim_approved
    c = _claim_for(project, study)
    _pass_review(project, "C-0001")
    meta, body = read_md(c)
    meta.update(status="exact", values={"x": 9.0})
    write_md(c, meta, body)
    _commit_all(project)  # promotion after the review
    before = gitutil.head(project.root)
    with pytest.raises(ApproveError, match="last change"):
        approve(project, "C-0001", stdin=Tty(), input_fn=lambda _: "yes")
    assert gitutil.head(project.root) == before
    assert not claim_approved(project, "C-0001")


def test_approve_refuses_dirty_target(project, study):
    c = _claim_for(project, study)
    _pass_review(project, "C-0001")
    meta, body = read_md(c)
    meta["values"] = {"x": 2.0}
    write_md(c, meta, body)
    with pytest.raises(ApproveError, match="uncommitted"):
        approve(project, "C-0001", stdin=Tty(), input_fn=lambda _: "yes")


def test_new_review_refuses_uncommitted_target(project, study):
    from maxwells_demon.new import NewError
    c = _claim_for(project, study)
    meta, body = read_md(c)
    meta["values"] = {"x": 2.0}
    write_md(c, meta, body)
    with pytest.raises(NewError, match="commit claims/C-0001.md first"):
        new_review(project, "C-0001", "L1")


def test_approve_malformed_review_clean_error(project, study):
    _pass_review(project, study)
    bad = next((project.root / "studies").glob("*/reviews")) / "RV-002-S-001.md"
    bad.write_text("---\nid: RV-002\ntarget: S-001\nlevel: L9\n---\n", encoding="utf-8")
    with pytest.raises(ApproveError, match="malformed review"):
        approve(project, study, stdin=Tty(), input_fn=lambda _: "yes")


def test_study_summary_lists_runs_amendments_and_prereg(project):
    import sys
    from maxwells_demon.lock import lock_amendment, lock_study
    from maxwells_demon.new import PREREG_HEADINGS
    from maxwells_demon.runs import RunError, run_study
    sdir = new_study(project, "x", "Q-01")
    body = "\n".join(f"## {h}\n\ncontent\n" for h in PREREG_HEADINGS)
    (sdir / "prereg.md").write_text(body, encoding="utf-8", newline="\n")
    _commit_all(project)
    lock_study(project, "S-001")
    ok = run_study(project, "S-001", [sys.executable, "-c", "pass"], no_cache=True)
    with pytest.raises(RunError):
        run_study(project, "S-001", [sys.executable, "-c", "raise SystemExit(2)"],
                  no_cache=True)
    a = sdir / "amendments" / "A-01-2026-12-09.md"
    a.write_text("# change\n", encoding="utf-8", newline="\n")
    lock_amendment(project, "S-001", a, results_seen=True)
    s = approval_summary(project, "S-001")
    run_lines = [ln.strip() for ln in s.splitlines() if ln.strip().startswith("R-")]
    assert len(run_lines) == 2  # .gitkeep is not a run
    assert f"{ok.run_id} confirmatory exit 0" in run_lines
    assert any(ln.endswith("confirmatory exit 2") for ln in run_lines)
    assert ".gitkeep" not in s
    assert "A-01" in s and "results_seen=True" in s
    assert f"Prereg: {(sdir / 'prereg.md').relative_to(project.root).as_posix()}" in s
