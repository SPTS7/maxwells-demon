"""`demon status` Next: deterministic suggestions computed from project state."""
import math

import pytest

from paperkit import (_approve, _pass_review, approved_claim, closed_study, commit_all,
                      l2_review, make_paper)

from maxwells_demon import hooks
from maxwells_demon.frontmatter import read_md, read_yaml, write_md, write_yaml
from maxwells_demon.new import new_claim, new_study
from maxwells_demon.nextsteps import LIMIT, next_steps
from maxwells_demon.state import status_text


def _study(project, slug="s", status="draft", mode="confirmatory", commit=True):
    sdir = new_study(project, slug, "Q-01")
    data = read_yaml(sdir / "study.yaml")
    data.update(status=status, mode=mode)
    if status not in ("draft",):
        data["lock_hash"] = "0" * 64 if mode == "confirmatory" else None
    write_yaml(sdir / "study.yaml", data)
    if commit:
        commit_all(project, f"study {slug} {status}")
    return data["id"]


def _steps(project):
    return next_steps(project, errors=0)


def _setup_done(project):
    cfg = project.root / ".demon" / "config.yaml"
    data = read_yaml(cfg)
    data["setup"] = "done"
    write_yaml(cfg, data)
    commit_all(project, "setup done")
    project.config.setup = "done"


def test_empty_project_has_no_steps(project):
    assert next_steps(project) == []
    _setup_done(project)
    assert "Next:\n- nothing due" in status_text(project)


def test_setup_pending_is_first_next_line_in_status(project):
    out = status_text(project)
    tail = out[out.index("Next:"):].splitlines()
    assert tail[1] == "- setup pending → `setup-project` (you run it with the user; never delegate)"
    _study(project)
    tail = (out := status_text(project))[out.index("Next:"):].splitlines()
    assert tail[1].startswith("- setup pending") and tail[2].startswith("- S-001 draft")


def test_draft_confirmatory(project):
    sid = _study(project)
    assert f"{sid} draft → fill prereg (`preregister`), then `demon lock {sid}`" in _steps(project)


def test_draft_exploratory(project):
    sid = _study(project, mode="exploratory")
    assert any(s.startswith(f"{sid} exploratory → `demon run {sid} --exploratory -- …`")
               and "(researcher)" in s for s in _steps(project))


def test_locked_study(project):
    sid = _study(project, status="preregistered")
    assert f"{sid} locked → `demon run {sid} -- …` (researcher)" in _steps(project)


def test_running_study(project):
    sid = _study(project, status="running")
    assert any(s.startswith(f"{sid} running → verdict.md, then `demon study analysed {sid}")
               for s in _steps(project))


def test_running_exploratory_closes(project):
    sid = _study(project, status="running", mode="exploratory")
    assert any(f"`demon study close {sid}`" in s for s in _steps(project))


def test_analysed_study(project):
    sid = _study(project, status="analysed")
    assert any(s.startswith(f"{sid} analysed → L1 review (`review`, reviewer)")
               and f"`demon study reviewed {sid}`" in s for s in _steps(project))


def test_reviewed_study(project):
    sid = _study(project, status="reviewed")
    assert f"{sid} reviewed → `demon study close {sid}`" in _steps(project)


def test_inactive_studies_give_nothing(project):
    for st in ("on-hold", "dropped"):
        _study(project, slug=st, status=st)
    assert _steps(project) == []


def test_closed_study_awaits_user_approval(project):
    sdir = new_study(project, "x", "Q-01")
    data = read_yaml(sdir / "study.yaml")
    data.update(mode="exploratory", status="closed", verdict="exploratory")
    write_yaml(sdir / "study.yaml", data)
    commit_all(project, "closed")
    assert "S-001 closed → L1 review (`review`, reviewer)" in _steps(project)
    _pass_review(project, "S-001")
    assert _steps(project)[0] == "S-001 reviewed → you: `demon approve S-001`"
    _approve(project, "S-001")
    assert _steps(project) == []


def test_promoted_claim_review_then_approve(project):
    sid = _study(project, status="on-hold")
    p = new_claim(project, "x")
    meta, body = read_md(p)
    meta.update(status="measured", source={"study": sid, "run": "R-x"})
    write_md(p, meta, body)
    commit_all(project, "claim")
    assert "C-0001 measured → L1 review (`review`, reviewer)" in _steps(project)
    _pass_review(project, "C-0001")
    assert _steps(project)[0] == "C-0001 reviewed → you: `demon approve C-0001`"


@pytest.mark.slow
def test_approved_claim_not_in_paper(project):
    sid, run = closed_study(project)
    cid = approved_claim(project, sid, run)
    assert f"{cid} approved, not in a paper → `new-paper`" in _steps(project)
    make_paper(project, "p", studies=[sid], claims=[cid])
    assert not any("not in a paper" in s for s in _steps(project))


def test_reviewed_paper_export(project):
    make_paper(project, "paper-a")
    assert "paper-a draft, not reviewed → L2 review (`export-paper`)" in _steps(project)
    assert not any("demon export" in s for s in _steps(project))
    l2_review(project, "paper-a")
    steps = next_steps(project, errors=0)
    assert ("paper-a L2-reviewed → `demon export` (if not done), then set status: "
            "submitted once sent") in steps
    assert not any("not reviewed" in s for s in steps)
    assert not any("export" in s for s in next_steps(project, errors=2))


@pytest.mark.slow
def test_closed_approved_study_without_claim(project):
    sid, run = closed_study(project)
    assert f"{sid} closed, no claim yet → `claim` (researcher)" in _steps(project)
    approved_claim(project, sid, run)
    assert not any("no claim yet" in s for s in _steps(project))


def test_check_errors_first(project):
    _study(project)
    steps = next_steps(project, errors=3)
    assert steps[0] == "3 check errors → `demon check`, fix them first"
    assert next_steps(project, errors=1)[0] == "1 check error → `demon check`, fix it first"


def test_new_pdfs(project):
    folder = project.root / "literature" / "refs"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "a.pdf").write_bytes(b"%PDF")
    (folder / "b.pdf").write_bytes(b"%PDF")
    assert "2 new PDFs → `demon refs`" in _steps(project)


def test_limit_and_order(project):
    for i in range(5):
        _study(project, slug=f"s{i}")
    steps = next_steps(project, errors=1)
    assert len(steps) == LIMIT == 3
    assert steps[0].startswith("1 check error")
    assert steps[1].startswith("S-001 ") and steps[2].startswith("S-002 ")
    assert next_steps(project, errors=1) == steps  # deterministic


def test_further_along_first(project):
    a = _study(project, slug="a")
    b = _study(project, slug="b", status="reviewed")
    steps = _steps(project)
    assert steps[0].startswith(f"{b} reviewed") and steps[1].startswith(f"{a} draft")


def test_broken_records_never_raise(project):
    sid = _study(project)
    (project.root / "studies").joinpath(f"{sid}-s", "study.yaml").write_text(
        "status: [unclosed\n", encoding="utf-8")
    (project.root / "claims").mkdir(exist_ok=True)
    (project.root / "claims" / "C-0009.md").write_text("---\n: : :\n", encoding="utf-8")
    (project.root / "papers" / "bad").mkdir(parents=True)
    (project.root / "papers" / "bad" / "paper.yaml").write_text("- x\n", encoding="utf-8")
    (project.root / "literature").mkdir(exist_ok=True)
    (project.root / "literature" / "refs.yaml").write_text("{{{", encoding="utf-8")
    steps = next_steps(project)
    assert isinstance(steps, list)
    assert "Next:" in status_text(project)


def test_lines_short(project):
    _study(project, slug="a-very-long-slug-name-for-a-study")
    for s in _steps(project):
        assert len(s) <= 100, s


def test_status_has_next_section(project):
    sid = _study(project)
    out = status_text(project)
    tail = out[out.index("Next:"):].splitlines()
    assert tail[0] == "Next:"
    assert any(line.startswith(f"- {sid} draft") for line in tail[1:])


def test_session_start_prints_first_next_line(project):
    sid = _study(project)
    (project.root / "STATE.md").write_text("# State\n", encoding="utf-8")
    _, out, _ = hooks.session_start({"cwd": str(project.root)})
    nxt = [line for line in out.splitlines() if line.startswith("Next: ")]
    assert len(nxt) == 1 and sid in nxt[0]
    assert math.ceil(len(nxt[0]) / 4) <= 25


def test_session_start_without_state_prints_next_section(project):
    sid = _study(project)
    (project.root / "STATE.md").unlink()
    _, out, _ = hooks.session_start({"cwd": str(project.root)})
    assert f"\nNext:\n- {sid} draft" in out


def test_session_start_no_next_when_nothing_due(project):
    (project.root / "STATE.md").write_text("# State\n", encoding="utf-8")
    _, out, _ = hooks.session_start({"cwd": str(project.root)})
    assert "Next:" not in out
