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
    body = "\n".join(f"## {h}\n\nx = 1 within 0.1 ({h})\n" for h in PREREG_HEADINGS)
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


@pytest.mark.slow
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


# --- fix round 1 ----------------------------------------------------------------

def _set(sdir, **kv):
    d = read_yaml(sdir / "study.yaml")
    d.update(kv)
    write_yaml(sdir / "study.yaml", d)


def _closed(project):
    sdir = _running(project)
    advance(project, "S-001", "analysed", verdict="supported")
    _pass_review(project)
    advance(project, "S-001", "reviewed")
    advance(project, "S-001", "closed")
    return sdir


def _branch(project):
    return gitutil.git(project.root, "rev-parse", "--abbrev-ref", "HEAD")


def test_merge_side_branch_flips_verdict(project):
    from maxwells_demon.checks.claims import review_qualifies
    sdir = _running(project)
    advance(project, "S-001", "analysed", verdict="supported")
    base = gitutil.head(project.root)
    _pass_review(project)
    assert review_qualifies(project, "S-001")
    main = _branch(project)
    gitutil.git(project.root, "checkout", "-q", "-b", "side", base)
    _set(sdir, verdict="refuted")
    _commit_all(project, "flip on side")
    gitutil.git(project.root, "checkout", "-q", main)
    gitutil.git(project.root, "merge", "-q", "--no-edit", "side")
    assert read_yaml(sdir / "study.yaml")["verdict"] == "refuted"
    assert not review_qualifies(project, "S-001")


def test_merge_status_only_side_and_backdated_flip_on_main(project, monkeypatch):
    from maxwells_demon.checks.claims import review_qualifies, substantive_last_change
    sdir = _running(project)
    advance(project, "S-001", "analysed", verdict="supported")
    _pass_review(project)
    reviewed_at = gitutil.head(project.root)
    main = _branch(project)
    gitutil.git(project.root, "checkout", "-q", "-b", "side", reviewed_at)
    _set(sdir, status="reviewed")
    _commit_all(project, "side: status only")
    gitutil.git(project.root, "checkout", "-q", main)
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2000-01-01T00:00:00")
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2000-01-01T00:00:00")
    _set(sdir, verdict="refuted")
    _commit_all(project, "main: flip, backdated")
    flip = gitutil.head(project.root)
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    monkeypatch.delenv("GIT_AUTHOR_DATE")
    gitutil.git(project.root, "merge", "-q", "--no-edit", "side")
    d = read_yaml(sdir / "study.yaml")
    assert d["verdict"] == "refuted" and d["status"] == "reviewed"
    assert substantive_last_change(project, sdir / "study.yaml") == flip
    assert not review_qualifies(project, "S-001")


def test_merge_status_only_side_keeps_review(project):
    from maxwells_demon.checks.claims import review_qualifies
    sdir = _running(project)
    advance(project, "S-001", "analysed", verdict="supported")
    _pass_review(project)
    main = _branch(project)
    gitutil.git(project.root, "checkout", "-q", "-b", "side")
    _set(sdir, status="reviewed")
    _commit_all(project, "side: status only")
    gitutil.git(project.root, "checkout", "-q", main)
    (project.root / "notes.txt").write_text("x\n", encoding="utf-8")
    _commit_all(project, "main: unrelated")
    gitutil.git(project.root, "merge", "-q", "--no-edit", "side")
    assert review_qualifies(project, "S-001")


def test_dirty_prereg_not_shown_and_approval_refused(project):
    from maxwells_demon.approve import ApproveError, approval_summary
    from maxwells_demon.checks.claims import study_approved
    sdir = _closed(project)
    p = sdir / "prereg.md"
    p.write_text(p.read_text().replace("x = 1 within 0.1 (Predictions)", "DOCTORED"),
                 encoding="utf-8")
    s = approval_summary(project, "S-001")
    assert "DOCTORED" not in s and "x = 1 within 0.1 (Predictions)" in s
    with pytest.raises(ApproveError, match="uncommitted changes"):
        approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")
    assert not study_approved(project, "S-001")


def test_committed_prereg_edit_refuses_approval(project):
    from maxwells_demon.approve import ApproveError
    sdir = _closed(project)
    p = sdir / "prereg.md"
    p.write_text(p.read_text().replace("x = 1 within 0.1 (Predictions)", "DOCTORED"),
                 encoding="utf-8")
    _commit_all(project, "edit prereg")
    with pytest.raises(ApproveError, match="prereg-integrity"):
        approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")


def test_amendment_shown_as_locked(project):
    from maxwells_demon.approve import ApproveError, approval_summary
    from maxwells_demon.lock import lock_amendment
    sdir = _study(project)
    lock_study(project, "S-001")
    a = sdir / "amendments" / "A-01-2026-12-09.md"
    a.write_text("# Change\n\nLOCKEDTEXT\n", encoding="utf-8", newline="\n")
    lock_amendment(project, "S-001", a, results_seen=False)
    a.write_text("# Change\n\nEDITEDTEXT\n", encoding="utf-8", newline="\n")
    s = approval_summary(project, "S-001")
    assert "LOCKEDTEXT" in s and "EDITEDTEXT" not in s


def test_committed_verdict_md_rewrite_after_review(project):
    from maxwells_demon.approve import ApproveError
    from maxwells_demon.checks.claims import review_qualifies
    sdir = _running(project)
    advance(project, "S-001", "analysed", verdict="supported")
    _pass_review(project)
    assert review_qualifies(project, "S-001")
    (sdir / "verdict.md").write_text("# Verdict\n\nREWRITTEN\n", encoding="utf-8")
    assert not review_qualifies(project, "S-001")  # dirty: pending
    _commit_all(project, "rewrite")
    assert not review_qualifies(project, "S-001")
    with pytest.raises(TransitionError, match="no passed L1 review"):
        advance(project, "S-001", "reviewed")
    _pass_review(project)  # a fresh review covers the rewrite
    advance(project, "S-001", "reviewed")
    advance(project, "S-001", "closed")
    approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")


def test_verdict_md_change_after_approval_unapproves(project):
    from maxwells_demon.checks.claims import study_approved
    sdir = _closed(project)
    approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")
    assert study_approved(project, "S-001")
    (sdir / "verdict.md").write_text("# Verdict\n\nchanged\n", encoding="utf-8")
    assert not study_approved(project, "S-001")
    _commit_all(project, "edit verdict.md")
    assert not study_approved(project, "S-001")


def test_hand_close_without_verdict_md_refused_and_warned(project):
    from maxwells_demon.approve import ApproveError
    sdir = _running(project, verdict_md=False)
    _set(sdir, status="closed", verdict="supported")
    _commit_all(project, "hand close")
    _pass_review(project)
    with pytest.raises(ApproveError, match="verdict.md"):
        approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")
    w = [f for f in run_checks(project, fast=True) if f.rule == "transition"]
    assert len(w) == 1 and w[0].level == "warning"
    assert "demon study close S-001" in w[0].message and "closed" in w[0].message


def test_transition_rule_quiet_for_demon_study(project):
    _closed(project)
    _study(project, mode="exploratory")
    advance(project, "S-002", "closed")
    assert [f for f in run_checks(project, fast=True) if f.rule == "transition"] == []


def test_transition_rule_warns_each_hand_step(project):
    sdir = _running(project)
    _set(sdir, status="analysed", verdict="supported")
    _commit_all(project, "by hand")
    w = [f for f in run_checks(project, fast=True) if f.rule == "transition"]
    assert len(w) == 1 and "demon study analysed S-001 --verdict" in w[0].message


def test_fast_checks_run_on_written_yaml_and_restore(project, monkeypatch):
    import maxwells_demon.checks as checks
    from maxwells_demon.checks import Finding
    sdir = _running(project)
    original = (sdir / "study.yaml").read_bytes()
    seen = {}

    def fake(proj, fast=False):
        seen["status"] = read_yaml(sdir / "study.yaml")["status"]
        return [Finding("error", "x", "y", "broken")]
    monkeypatch.setattr(checks, "run_checks", fake)
    before = gitutil.head(project.root)
    with pytest.raises(TransitionError, match="broken"):
        advance(project, "S-001", "analysed", verdict="supported")
    assert seen["status"] == "analysed"
    assert (sdir / "study.yaml").read_bytes() == original
    assert gitutil.head(project.root) == before and gitutil.is_clean(project.root)


def test_cli_outside_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["study", "close", "S-001"])
    assert r.exit_code == 2
    assert "not a maxwells-demon project" in r.output
