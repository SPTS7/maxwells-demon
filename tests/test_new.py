from pathlib import Path

from typer.testing import CliRunner

from maxwells_demon import gitutil
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_md, read_yaml, write_md
from maxwells_demon.ids import next_id
from maxwells_demon.new import new_claim, new_decision, new_review, new_study

HEADINGS = ["## Hypothesis", "## Measured quantity", "## Predictions",
            "## Falsification criterion", "## Analysis plan", "## Stopping rules"]


def test_next_id_skips_archived(project):
    (project.root / "archive").mkdir(exist_ok=True)
    (project.root / "archive" / "C-0003.md").write_text("x")
    assert next_id(project, "claim") == "C-0004"


def test_next_id_first(project):
    assert next_id(project, "study") == "S-001"


def test_new_study_layout(project):
    d = new_study(project, "x", "Q-01")
    assert d.name == "S-001-x"
    prereg = (d / "prereg.md").read_text()
    for h in HEADINGS:
        assert h in prereg
    assert read_yaml(d / "params.yaml")["seed"] == 0
    assert read_yaml(d / "study.yaml")["status"] == "draft"
    for sub in ["amendments", "runs", "analysis", "reviews", "notes"]:
        assert (d / sub).is_dir()
    assert next_id(project, "study") == "S-002"


def test_new_claim_and_decision(project):
    c = new_claim(project, "E = mc^2")
    meta, _ = read_md(c)
    assert c.name == "C-0001.md" and meta["status"] == "open"
    d = new_decision(project, "pick-solver")
    assert d.name == "D-001-pick-solver.md"
    assert read_md(d)[0]["status"] == "open"


def test_new_claim_keeps_index_current(project):
    from maxwells_demon.checks import run_checks
    new_claim(project, "first")
    new_claim(project, "second")
    assert [f for f in run_checks(project, fast=True) if f.rule == "generated-current"] == []
    assert "C-0002" in (project.root / "claims" / "INDEX.md").read_text()


def test_new_review_for_study(project):
    d = new_study(project, "x", "Q-01")
    gitutil.commit(project.root, [d], "study", {})
    p = new_review(project, "S-001", "L1")
    assert p.parent == d / "reviews" and p.name == "RV-001-S-001.md"
    assert read_md(p)[0]["reviewed_commit"] == gitutil.head(project.root)


def test_new_review_for_claim_goes_to_source_study(project):
    d = new_study(project, "x", "Q-01")
    c = new_claim(project, "stmt")
    meta, body = read_md(c)
    meta["source"] = {"study": "S-001", "run": "r1", "commit": "abc"}
    write_md(c, meta, body)
    gitutil.commit(project.root, [d, c, project.claims_dir / "INDEX.md"], "claim", {})
    p = new_review(project, "C-0001", "L2")
    assert p.parent == d / "reviews"


def test_cli_new(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["new", "study", "x", "--question", "Q-01"])
    assert r.exit_code == 0, r.output
    r = CliRunner().invoke(app, ["new", "claim", "hello"])
    assert r.exit_code == 0 and "C-0001.md" in r.output


def test_outside_project_clean_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["new", "claim", "x"])
    assert r.exit_code == 2
    assert "not a maxwells-demon project" in r.output
    assert "Traceback" not in r.output
