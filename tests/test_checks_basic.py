import shutil

from typer.testing import CliRunner

from maxwells_demon import gitutil, new
from maxwells_demon.checks import RULES, register, run_checks
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_md, write_md


def _rules(findings, rule):
    return [f for f in findings if f.rule == rule]


def test_clean_project_has_no_findings(project):
    new.new_study(project, "x", "Q-01")
    new.new_claim(project, "stmt")
    new.new_decision(project, "d")
    from maxwells_demon.index import write_claims_index
    write_claims_index(project)  # a project with claims keeps its index current
    assert run_checks(project) == []


def test_schema_parse_error_and_id_mismatch(project):
    d = new.new_study(project, "x", "Q-01")
    (d / "study.yaml").write_text("id: S-001\nslug: x\nquestion: bogus\nstatus: nope\n")
    c = new.new_claim(project, "s")
    meta, body = read_md(c)
    meta["id"] = "C-0099"
    write_md(c, meta, body)
    f = run_checks(project)
    assert any(x.rule == "schema" and x.level == "error" and x.path.endswith("study.yaml") for x in f)
    assert any(x.rule == "schema" and "C-0099" in x.message for x in f)
    assert not any(x.path.endswith("study.yaml") and x.rule != "schema" for x in f)


def test_malformed_yaml_does_not_crash(project):
    d = new.new_study(project, "x", "Q-01")
    (d / "study.yaml").write_text("id: [unclosed\n")
    assert _rules(run_checks(project), "schema")


def test_ids_unique_including_archive(project):
    new.new_claim(project, "s")
    arch = project.root / "archive"
    arch.mkdir(exist_ok=True)
    shutil.copy(project.claims_dir / "C-0001.md", arch / "C-0001.md")
    f = _rules(run_checks(project), "ids-unique")
    assert f and f[0].level == "error"


def test_refs_rules(project):
    new.new_study(project, "x", "Q-07")
    c = new.new_claim(project, "s")
    meta, body = read_md(c)
    meta["source"] = {"study": "S-042"}
    meta["supersedes"] = ["C-0500"]
    write_md(c, meta, body)
    msgs = [x.message for x in _rules(run_checks(project), "refs")]
    assert any("Q-07" in m for m in msgs)
    assert any("S-042" in m for m in msgs)
    assert any("C-0500" in m for m in msgs)


def test_refs_review_target(project):
    d = new.new_study(project, "x", "Q-01")
    gitutil.commit(project.root, [d], "study", {})
    r = new.new_review(project, "S-001", "L1")
    meta, body = read_md(r)
    meta["target"] = "S-099"
    write_md(r, meta, body)
    f = _rules(run_checks(project), "refs")
    assert f and "S-099" in f[0].message


def test_budgets(project):
    (project.root / "AGENTS.md").write_text("x" * 20000)
    (project.root / "STATE.md").write_text("l\n" * 100)
    (project.root / "PLAN.md").write_text("Q-01\n" * 400)
    sk = project.root / ".demon" / "skills" / "s"
    sk.mkdir(parents=True)
    (sk / "SKILL.md").write_text("y" * 8000)
    (project.root / ".demon" / "agents" / "r.md").write_text("z" * 5000)
    paths = {f.path for f in _rules(run_checks(project), "budgets")}
    assert paths == {"AGENTS.md", "STATE.md", "PLAN.md",
                     ".demon/skills/s/SKILL.md", ".demon/agents/r.md"}


def test_budgets_skip_missing(project):
    (project.root / "STATE.md").unlink(missing_ok=True)
    assert _rules(run_checks(project), "budgets") == []


def test_fast_filter_and_register(project):
    @register("slow-demo", fast=False)
    def slow(p):
        return []
    try:
        assert any(n == "slow-demo" for n, _, _ in RULES)
        assert "slow-demo" not in [n for n, fast, _ in RULES if fast]
        run_checks(project, fast=True)
    finally:
        RULES[:] = [r for r in RULES if r[0] != "slow-demo"]


def test_cli_check_exit_code(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["check"])
    assert r.exit_code == 0 and "0 errors, 0 warnings" in r.output
    new.new_study(project, "x", "Q-09")
    r = CliRunner().invoke(app, ["check", "--fast"])
    assert r.exit_code == 1
    assert "ERROR refs studies/S-001-x/study.yaml: " in r.output
    assert "1 errors, 0 warnings" in r.output


def test_study_folder_without_study_yaml_is_schema_error(project):
    d = project.root / "studies" / "S-007-orphan"
    d.mkdir(parents=True)
    (d / "prereg.md").write_text("x\n", encoding="utf-8")
    (project.root / "studies" / "notes").mkdir()  # not a study folder: ignored
    f = _rules(run_checks(project, fast=True), "schema")
    assert len(f) == 1 and f[0].level == "error"
    assert f[0].path == "studies/S-007-orphan/study.yaml" and "missing" in f[0].message
