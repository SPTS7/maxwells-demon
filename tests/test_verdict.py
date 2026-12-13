import sys

import pytest

from maxwells_demon import gitutil
from maxwells_demon.approve import ApproveError, approve
from maxwells_demon.checks import run_checks
from maxwells_demon.frontmatter import read_md, read_yaml, write_md, write_yaml
from maxwells_demon.lock import lock_study
from maxwells_demon.new import PREREG_HEADINGS, new_review, new_study
from maxwells_demon.runs import RunError, run_study


class Tty:
    def isatty(self):
        return True


def _commit_all(project, msg="wip"):
    gitutil.git(project.root, "add", "-A")
    gitutil.git(project.root, "commit", "-q", "--allow-empty", "-m", msg)


def _verdict(project):
    return [f for f in run_checks(project, fast=True) if f.rule == "verdict"]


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


def _set_study(sdir, **kv):
    data = read_yaml(sdir / "study.yaml")
    data.update(kv)
    write_yaml(sdir / "study.yaml", data)


def _pass_review(project, target):
    p = new_review(project, target, "L1")
    meta, body = read_md(p)
    meta["result"] = "passed"
    write_md(p, meta, body)
    _commit_all(project, "review")


def _run(project, code="pass"):
    try:
        return run_study(project, "S-001", [sys.executable, "-c", code], no_cache=True)
    except RunError:
        return None


def test_never_locked_supported_study_is_error_and_approve_refuses(project):
    sdir = _study(project)
    _set_study(sdir, status="closed", verdict="supported")
    _commit_all(project, "close")
    f = _verdict(project)
    assert f and all(x.level == "error" for x in f)
    assert any("lock" in x.message for x in f)
    _pass_review(project, "S-001")
    before = gitutil.head(project.root)
    with pytest.raises(ApproveError, match="lock"):
        approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")
    assert gitutil.head(project.root) == before


def test_locked_but_no_successful_confirmatory_run(project):
    sdir = _study(project)
    lock_study(project, "S-001")
    _run(project, "raise SystemExit(2)")  # failed run does not count
    _set_study(sdir, status="closed", verdict="refuted")
    _commit_all(project, "close")
    f = _verdict(project)
    assert f and any("confirmatory run" in x.message for x in f)


def test_exploratory_study_cannot_be_supported(project):
    sdir = _study(project, mode="exploratory")
    _set_study(sdir, status="closed", verdict="supported")
    _commit_all(project)
    f = _verdict(project)
    assert f and any("exploratory" in x.message for x in f)
    _pass_review(project, "S-001")
    with pytest.raises(ApproveError, match="exploratory"):
        approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")


def test_confirmatory_study_cannot_have_exploratory_verdict(project):
    sdir = _study(project)
    _set_study(sdir, status="closed", verdict="exploratory")
    assert _verdict(project)


def test_closed_without_verdict(project):
    sdir = _study(project)
    _set_study(sdir, status="closed")
    f = _verdict(project)
    assert f and "verdict" in f[0].message and f[0].path.endswith("study.yaml")


def test_verdict_on_non_closed_study(project):
    sdir = _study(project)
    _set_study(sdir, status="running", verdict="inconclusive")
    f = _verdict(project)
    assert f and any("only allowed from 'analysed' on" in x.message for x in f)


def test_verdict_allowed_at_analysed_not_at_running(project):
    sdir = _study(project)
    lock_study(project, "S-001")
    assert _run(project) is not None
    for status in ("analysed", "reviewed", "closed"):
        _set_study(sdir, status=status, verdict="supported")
        assert _verdict(project) == [], status
    for status in ("draft", "preregistered", "running"):
        _set_study(sdir, status=status, verdict="supported")
        f = _verdict(project)
        assert f and any("only allowed from 'analysed' on" in x.message for x in f)
    _set_study(sdir, status="analysed", verdict=None)
    assert _verdict(project) == []  # only a closed study must have one


def test_valid_closed_studies_are_clean(project):
    sdir = _study(project)
    lock_study(project, "S-001")
    assert _run(project) is not None
    _set_study(sdir, status="closed", verdict="supported")
    (sdir / "verdict.md").write_text("# Verdict\n\nsupported\n", encoding="utf-8")
    _commit_all(project, "close")
    assert _verdict(project) == []
    _pass_review(project, "S-001")
    approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")
    # an exploratory study closes with verdict exploratory
    other = new_study(project, "look", "Q-01")
    _set_study(other, mode="exploratory", status="closed", verdict="exploratory")
    assert _verdict(project) == []
    # draft study with no verdict is fine
    new_study(project, "later", "Q-01")
    assert _verdict(project) == []


def test_counted_run_must_carry_current_lock_hash(project):
    import json
    sdir = _study(project)
    lock_study(project, "S-001")
    meta = _run(project)
    _set_study(sdir, status="closed", verdict="supported")
    _commit_all(project, "close")
    assert _verdict(project) == []
    mpath = sdir / "runs" / meta.run_id / "metadata.json"
    data = json.loads(mpath.read_text())
    data["lock_hash"] = "0" * 64
    mpath.write_text(json.dumps(data))
    f = _verdict(project)
    assert f and any("confirmatory run" in x.message for x in f)
