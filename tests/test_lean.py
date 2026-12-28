"""The lean flow (`review.policy: paper`): one independent review and one approval per paper."""
import json
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from maxwells_demon import approve, export, lock, new, runs, transitions
from maxwells_demon.checks import run_checks
from maxwells_demon.checks.claims import claim_approved
from maxwells_demon.checks.paper_review import paper_approved
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_md, read_yaml, write_md, write_yaml
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.papers import get_paper
from maxwells_demon.project import Project
from maxwells_demon.scaffold import new_config
from maxwells_demon.state import status_text

PREREG = "".join(f"## {h}\n\nValue 1.0 within 0.1.\n\n" for h in new.PREREG_HEADINGS)
SCRIPT = ("import json, os, pathlib\n"
          "pathlib.Path(os.environ['DEMON_RUN_DIR'], 'o.json').write_text("
          "json.dumps({'fit': {'x': 1.0203, 'err': 0.03}, 'all': [1.5, 'a']}))\n")


class Tty:
    def isatty(self):
        return True


def commit(proj, msg="work"):
    subprocess.run(["git", "add", "-A"], cwd=proj.root, check=True)
    subprocess.run(["git", "commit", "-qm", msg], cwd=proj.root, check=True)


@pytest.fixture
def lean(project):
    cfg = project.root / ".demon" / "config.yaml"
    data = read_yaml(cfg)
    data["review"]["policy"] = "paper"
    write_yaml(cfg, data)
    commit(project, "lean")
    return Project.find(project.root)


def study(proj, slug="s"):
    d = new.new_study(proj, slug, "Q-01")
    (d / "prereg.md").write_text(PREREG, encoding="utf-8", newline="\n")
    (proj.root / "library" / "x.py").write_text(SCRIPT, encoding="utf-8", newline="\n")
    commit(proj)
    return d


def closed(proj):
    d = study(proj)
    lock.lock_study(proj, "S-001")
    run = runs.run_study(proj, "S-001", [sys.executable, "library/x.py"])
    (d / "verdict.md").write_text("Within tolerance.\n", encoding="utf-8", newline="\n")
    commit(proj)
    transitions.advance(proj, "S-001", "closed", "supported")
    return run


def closed_each(proj):
    """A closed study on the per-record flow."""
    study(proj)
    lock.lock_study(proj, "S-001")
    return runs.run_study(proj, "S-001", [sys.executable, "library/x.py"])


def paper(proj):
    run = closed(proj)
    new.new_claim(proj, "x is one", run.run_id, ["x=o.json#fit.x+-fit.err"])
    commit(proj)
    d = new.new_paper(proj, "p", "P", ["S-001"])
    data = read_yaml(d / "paper.yaml")
    data["claims"] = ["C-0001"]
    write_yaml(d / "paper.yaml", data)
    (d / "manuscript" / "main.md").write_text("# P\n\nWe find 1.02 ± 0.03 [C-0001].\n",
                                              encoding="utf-8", newline="\n")
    commit(proj)
    return d


def review(proj, target="p", result="passed", major=0, text="", level="L2"):
    path = new.new_review(proj, target, level, by="model", reviewer="m")
    meta, body = read_md(path)
    meta["result"] = result
    meta["findings"]["major"] = major
    write_md(path, dict(meta), body + text)
    commit(proj, "review")
    return path


def errors(proj):
    return [f"{f.rule}: {f.message}" for f in run_checks(proj) if f.level == "error"]


def test_new_projects_are_lean_and_old_configs_keep_their_rules():
    assert new_config().review.policy == "paper"
    assert DemonConfig(toolkit_version="0.5.0", review={}).review.policy == "each"


def test_close_goes_straight_from_the_run_with_a_verdict(lean):
    closed(lean)
    meta = read_yaml(lean.root / "studies" / "S-001-s" / "study.yaml")
    assert (meta["status"], meta["verdict"]) == ("closed", "supported")
    assert errors(lean) == []


def test_close_still_needs_a_run_a_verdict_and_verdict_md(lean):
    study(lean)
    lock.lock_study(lean, "S-001")
    with pytest.raises(transitions.TransitionError, match="confirmatory run"):
        transitions.advance(lean, "S-001", "closed", "supported")
    runs.run_study(lean, "S-001", [sys.executable, "library/x.py"])
    with pytest.raises(transitions.TransitionError, match="needs a verdict"):
        transitions.advance(lean, "S-001", "closed")
    with pytest.raises(transitions.TransitionError, match="verdict.md"):
        transitions.advance(lean, "S-001", "closed", "supported")


def test_draft_quotes_an_unapproved_claim_with_a_warning_only(lean):
    paper(lean)
    assert errors(lean) == []
    assert any(f.rule == "pending-use" and f.level == "warning" for f in run_checks(lean))


def test_export_needs_the_review_then_the_approval(lean, tmp_path):
    paper(lean)
    out = tmp_path / "out"
    with pytest.raises(export.ExportError, match="no passed L2 review"):
        export.export_paper(lean, "p", out)
    review(lean)
    with pytest.raises(export.ExportError, match="not approved"):
        export.export_paper(lean, "p", out)
    assert "demon approve p" in status_text(lean)
    approve.approve(lean, "p", stdin=Tty(), input_fn=lambda _: "yes")
    assert claim_approved(lean, "C-0001")
    assert not any(f.rule == "pending-use" for f in run_checks(lean))
    export.export_paper(lean, "p", out)
    assert (out / "CLAIMS.md").is_file()


@pytest.mark.parametrize("edit", ["claims/C-0001.md", "studies/S-001-s/verdict.md",
                                  "papers/p/manuscript/main.md"])
def test_any_later_change_undoes_review_and_approval(lean, edit):
    paper(lean)
    review(lean)
    approve.approve(lean, "p", stdin=Tty(), input_fn=lambda _: "yes")
    assert paper_approved(lean, get_paper(lean, "p"))
    f = lean.root / edit
    f.write_text(f.read_text(encoding="utf-8") + "\nmore\n", encoding="utf-8", newline="\n")
    commit(lean)
    assert not paper_approved(lean, get_paper(lean, "p"))
    assert not claim_approved(lean, "C-0001")


def test_approval_needs_a_person_and_a_review(lean):
    paper(lean)
    with pytest.raises(approve.ApproveError, match="no passed L2 review"):
        approve.approve(lean, "p", stdin=Tty(), input_fn=lambda _: "yes")
    review(lean)
    with pytest.raises(approve.ApproveError, match="aborted"):
        approve.approve(lean, "p", stdin=Tty(), input_fn=lambda _: "no")


def test_an_open_major_finding_blocks_the_paper(lean):
    paper(lean)
    review(lean, major=1)
    with pytest.raises(approve.ApproveError, match="no passed L2 review"):
        approve.approve(lean, "p", stdin=Tty(), input_fn=lambda _: "yes")


def test_follow_up_review_lists_what_changed_and_the_old_findings(lean):
    d = paper(lean)
    review(lean, result="blocked", major=1, text="\nMAJOR main.md:3 no systematic error\n")
    m = d / "manuscript" / "main.md"
    m.write_text(m.read_text(encoding="utf-8") + "\nStatistical only.\n",
                 encoding="utf-8", newline="\n")
    commit(lean)
    meta, body = read_md(new.new_review(lean, "p", "L2", by="model", reviewer="m"))
    assert meta["follows"] == "RV-001"
    assert "- papers/p/manuscript/main.md" in body and "claims/C-0001.md" not in body
    assert "no systematic error" in body


def test_a_review_by_an_agent_never_carries_the_users_name(lean, monkeypatch):
    study(lean)
    monkeypatch.setenv("CLAUDECODE", "1")
    meta, _ = read_md(new.new_review(lean, "S-001", "L1"))
    assert meta["by"] == "model" and meta["reviewer"] != "Test"
    meta, _ = read_md(new.new_review(lean, "S-001", "L1", by="person"))
    assert (meta["by"], meta["reviewer"]) == ("person", "Test")


def test_lock_can_require_a_review_of_this_very_prereg(lean):
    lean.config.review.prereg = "required"
    d = study(lean)
    with pytest.raises(lock.LockError, match="review"):
        lock.lock_study(lean, "S-001")
    review(lean, "S-001", level="L1")
    (d / "prereg.md").write_text(PREREG + "looser\n", encoding="utf-8", newline="\n")
    commit(lean)
    with pytest.raises(lock.LockError, match="review"):
        lock.lock_study(lean, "S-001")
    review(lean, "S-001", level="L1")
    lock.lock_study(lean, "S-001")


def test_explore_needs_nothing_and_backs_nothing(lean, monkeypatch):
    monkeypatch.chdir(lean.root)
    (lean.root / "library" / "x.py").write_text(SCRIPT, encoding="utf-8", newline="\n")
    (lean.root / "PLAN.md").open("a", encoding="utf-8").write("\nedited\n")
    res = CliRunner().invoke(app, ["run", "--explore", "--", sys.executable, "library/x.py"])
    assert res.exit_code == 0, res.output
    (rdir,) = (lean.root / "explore").iterdir()
    meta = json.loads((rdir / "metadata.json").read_text(encoding="utf-8"))
    assert meta["mode"] == "exploratory" and list(meta["outputs"]) == ["o.json"]
    assert "library/x.py" in meta["uncommitted_files"]
    assert "+edited" in (rdir / "uncommitted.diff").read_text(encoding="utf-8")
    commit(lean)
    path = new.new_claim(lean, "x is one")
    cm, body = read_md(path)
    cm.update(status="measured", values={"x": 1.02}, source={"run": rdir.name})
    write_md(path, dict(cm), body)
    assert any(e.startswith("backing") for e in errors(lean))


def test_a_claim_is_made_from_a_run_in_one_command(lean, monkeypatch):
    monkeypatch.chdir(lean.root)
    run = closed(lean)
    ok = CliRunner().invoke(app, ["new", "claim", "x is one", "--run", run.run_id,
                                  "--value", "x=1.02+-0.03:m", "--value", "n=4"])
    assert ok.exit_code == 0, ok.output
    meta, _ = read_md(lean.root / "claims" / "C-0001.md")
    assert meta["status"] == "measured" and dict(meta["units"]) == {"x": "m"}
    assert dict(meta["values"]) == {"x": 1.02, "x_err": 0.03, "n": 4.0}
    assert dict(meta["source"]) == {"study": "S-001", "run": run.run_id}
    assert any(e.startswith("claim-values") for e in errors(lean))  # typed, not from the run
    for bad in (["--run", "R-none"], ["--run", run.run_id, "--value", "x"]):
        res = CliRunner().invoke(app, ["new", "claim", "y", *bad])
        assert res.exit_code == 1 and "error:" in res.output


@pytest.mark.parametrize("text, found", [
    ("1.02 ± 0.03 (95 %) [C-0001]", "1.02"), ("1.02 ± 0.03 m (95% CI) [C-0001]", "1.02"),
    ("1.02 (see above) [C-0001]", None)])
def test_a_quoted_number_may_state_its_confidence_level(text, found):
    from maxwells_demon.checks.numbers import NUMBER_TAG
    m = NUMBER_TAG.search(text)
    assert (m and m.group(1)) == found


def replace(proj, rel, old, new_):
    p = proj.root / rel
    text = p.read_text(encoding="utf-8")
    assert old in text
    p.write_text(text.replace(old, new_), encoding="utf-8", newline="\n")


MAIN = "papers/p/manuscript/main.md"
CLAIM = "claims/C-0001.md"


@pytest.mark.parametrize("edits, rule", [
    ([(MAIN, "1.02 ", "1.03 ")], "numbers"),
    ([(CLAIM, "1.0203", "7.77"), (MAIN, "1.02 ", "7.77 ")], "claim-values"),
    ([(CLAIM, "o.json#fit.x", "o.json#all.0")], "claim-values"),
    ([(CLAIM, "o.json#fit.x", "o.json#gone")], "claim-values"),
    ([("studies/S-001-s/prereg.md", "within 0.1", "within 0.9")], "prereg-integrity"),
])
def test_planted_errors_are_caught(lean, edits, rule):
    """Each of these passes a reader who sees only the paper."""
    paper(lean)
    assert errors(lean) == []
    for edit in edits:
        replace(lean, *edit)
    commit(lean)
    assert any(e.startswith(rule) for e in errors(lean)), errors(lean)


def test_a_value_typed_by_hand_fails(lean):
    run = closed(lean)
    new.new_claim(lean, "x is one", run.run_id, ["x=1.02"])
    found = [f for f in run_checks(lean) if f.rule == "claim-values"]
    assert [f.level for f in found] == ["error"] and "nothing ties x" in found[0].message


def test_a_typed_value_stays_allowed_where_claims_are_approved_one_by_one(project):
    run = closed_each(project)
    new.new_claim(project, "x is one", run.run_id, ["x=1.02"])
    assert [f for f in run_checks(project) if f.rule == "claim-values"] == []


def test_a_rounded_claim_value_fails(lean):
    """The paper may round; the claim holds the run's number."""
    paper(lean)
    replace(lean, CLAIM, "1.0203", "1.02")
    commit(lean)
    assert any(e.startswith("claim-values") for e in errors(lean)), errors(lean)


def test_the_paper_approval_shows_each_verdict_and_output(lean, capsys):
    paper(lean)
    review(lean)
    approve.approve(lean, "p", stdin=Tty(), input_fn=lambda prompt: "yes")
    shown = capsys.readouterr().out
    assert "Within tolerance." in shown
    assert "o.json" in shown and "1.0203" in shown.split("Results")[1]


def test_new_projects_require_a_prereg_review(tmp_path):
    assert new_config().review.prereg == "required"


@pytest.mark.parametrize("value", ["x=o.json#gone", "x=no.json#fit.x", "x=o.json#all.1", "x=y"])
def test_a_claim_refuses_an_address_with_no_number(lean, value):
    run = closed(lean)
    with pytest.raises(new.NewError):
        new.new_claim(lean, "x is one", run.run_id, [value])
    assert not (lean.claims_dir / "C-0001.md").exists()


def test_a_draft_ahead_of_its_story_is_reported(lean):
    d = paper(lean)
    assert (d / "story.md").is_file()

    def found():
        return [f.message for f in run_checks(lean) if f.rule == "paper-story"]
    assert found() == []  # a line of text is not a draft
    main = d / "manuscript" / "main.md"
    main.write_text(main.read_text(encoding="utf-8") + "\n" + "word " * 200,
                    encoding="utf-8", newline="\n")
    assert "'Question' is empty" in found() and any("C-0001 is in none" in m for m in found())
    from maxwells_demon.story import HEADINGS
    body = {h: "Text." for h in HEADINGS} | {"Main article": "C-0001, the result."}
    (d / "story.md").write_text("".join(f"## {h}\n\n{b}\n\n" for h, b in body.items()),
                                encoding="utf-8", newline="\n")
    assert found() == []
    body["Supplement"] = "C-0001"
    (d / "story.md").write_text("".join(f"## {h}\n\n{b}\n\n" for h, b in body.items()),
                                encoding="utf-8", newline="\n")
    assert found() == ["C-0001 is in more than one of Main article, Supplement, Left out"]
    (d / "story.md").unlink()
    assert found() == []  # papers older than the page
