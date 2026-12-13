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
    assert gitutil.is_clean(project.root)  # new study commits its own scaffold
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


def _cli(project, monkeypatch, *args):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, list(args))
    assert "Traceback" not in r.output
    assert r.exception is None or isinstance(r.exception, SystemExit), repr(r.exception)
    return r


def test_cli_new_bad_inputs_clean_errors(project, monkeypatch):
    r = _cli(project, monkeypatch, "new", "study", "ok", "--question", "what?")
    assert r.exit_code == 1 and "error:" in r.output and "question" in r.output
    for slug in ("Bad_Slug", "a/b", "", "x y"):
        r = _cli(project, monkeypatch, "new", "study", slug, "--question", "Q-01")
        assert r.exit_code == 1 and "error:" in r.output and "slug" in r.output, slug
        r = _cli(project, monkeypatch, "new", "decision", slug)
        assert r.exit_code == 1 and "slug" in r.output, slug
    assert not any((project.root / "studies").glob("S-*"))
    r = _cli(project, monkeypatch, "new", "review", "C-0042", "--level", "L1")
    assert r.exit_code == 1 and "error:" in r.output and "C-0042" in r.output
    new_study(project, "x", "Q-01")
    gitutil.git(project.root, "add", "-A")
    gitutil.git(project.root, "commit", "-q", "--allow-empty", "-m", "s")
    r = _cli(project, monkeypatch, "new", "review", "S-001", "--level", "L3")
    assert r.exit_code == 1 and "error:" in r.output and "level" in r.output
    assert not list((project.root / "studies").glob("*/reviews/RV-*"))


def test_slug_validated_in_core(project):
    import pytest

    from maxwells_demon.new import NewError
    for slug in ("-lead", "UPPER", "dots.no", "a/b"):
        with pytest.raises(NewError, match="slug"):
            new_study(project, slug, "Q-01")
        with pytest.raises(NewError, match="slug"):
            new_decision(project, slug)
    assert new_study(project, "ok-2", "Q-01").name == "S-001-ok-2"


def test_next_id_ignores_non_record_files(project):
    sdir = new_study(project, "x", "Q-01")
    (sdir / "analysis" / "C-14-decay.png").write_bytes(b"png")
    (sdir / "analysis" / "C-15.md").write_text("notes")
    (sdir / "notes" / "S-099-idea").mkdir()
    (sdir / "notes" / "RV-050-draft.md").write_text("x")
    (project.root / "archive" / "studies" / "S-007-old" / "analysis").mkdir(parents=True)
    (project.root / "archive" / "studies" / "S-007-old" / "analysis" / "C-0040.md").write_text("x")
    assert next_id(project, "claim") == "C-0001"
    assert next_id(project, "study") == "S-008"  # archived study folder counts
    assert next_id(project, "review") == "RV-001"
    from maxwells_demon.checks.records import scan_ids
    ids = scan_ids(project)
    assert "C-0015" not in ids and "C-15" not in ids and "S-099" not in ids
    assert "RV-050" not in ids and "C-0040" not in ids and "S-007" in ids


def test_malformed_config_clean_error(project, monkeypatch):
    (project.root / ".demon" / "config.yaml").write_text("budgets: [unclosed\n")
    r = _cli(project, monkeypatch, "status")
    assert r.exit_code != 0 and "error:" in r.output and "config.yaml" in r.output
    (project.root / ".demon" / "config.yaml").write_text("setup: maybe\n")
    r = _cli(project, monkeypatch, "check")
    assert r.exit_code != 0 and "error:" in r.output and "config.yaml" in r.output


def test_git_errors_are_clean_in_new_review_and_lock(project, monkeypatch):
    from maxwells_demon import gitutil
    sdir = new_study(project, "x", "Q-01")
    (sdir / "prereg.md").write_text("\n".join(f"{h}\n\ntext 1\n" for h in HEADINGS))

    def broken(*a, **k):
        raise gitutil.GitError("git status failed: simulated")

    monkeypatch.setattr(gitutil, "git", broken)
    r = _cli(project, monkeypatch, "new", "review", "S-001", "--level", "L1")
    assert r.exit_code == 1 and "error:" in r.output and "simulated" in r.output
    r = _cli(project, monkeypatch, "lock", "S-001")
    assert r.exit_code == 1 and "error:" in r.output and "simulated" in r.output


def test_new_study_commit_failure_leaves_nothing(project, monkeypatch):
    import pytest
    from maxwells_demon import new as new_mod
    from maxwells_demon.new import NewError

    def failing(*a, **k):
        raise gitutil.GitError("simulated")

    monkeypatch.setattr(new_mod.gitutil, "commit", failing)
    with pytest.raises(NewError, match="simulated"):
        new_study(project, "x", "Q-01")
    assert list(project.studies_dir.glob("S-001-*")) == []
    assert gitutil.is_clean(project.root)
