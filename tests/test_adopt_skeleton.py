import pytest
from ruamel.yaml import YAML

from maxwells_demon import scaffold
from maxwells_demon.adopt import AdoptError
from maxwells_demon.adopt.skeleton import files
from maxwells_demon.checks import run_checks
from maxwells_demon.frontmatter import write_yaml
from maxwells_demon.model.adopt import Mapping
from maxwells_demon.model.paper import PaperMeta
from maxwells_demon.project import Project
from messy_repo import mapping_yaml


def _mapping(m) -> Mapping:
    return Mapping(**YAML(typ="safe").load(mapping_yaml(m)))


@pytest.fixture
def moved(messy):
    """The messy repository after its CLAUDE.md was moved away by hand."""
    (messy.root / "archive").mkdir()
    (messy.root / "CLAUDE.md").rename(messy.root / "archive" / "CLAUDE.md")
    return messy


def test_plan_rows_from_questions_and_table_last(moved):
    out = files(moved.root, _mapping(moved))
    plan = out["PLAN.md"]
    tpl = scaffold.template_files("toy-walk")["PLAN.md"]
    assert plan.startswith(tpl)
    rows = plan[len(tpl):].splitlines()
    assert rows == [
        "| Q-01 | How fast does the first-return probability of a walk decay? | open | S-001 |",
        "| Q-02 | How does the finite-size plateau scale with system size? | open | S-002 |"]
    assert plan.rstrip("\n").splitlines()[-1].startswith("| Q-02")


def test_template_files_created_and_existing_one_is_error(moved):
    out = files(moved.root, _mapping(moved))
    tpl = scaffold.template_files("toy-walk")
    for name in ("AGENTS.md", "CLAUDE.md", "STATE.md"):
        assert out[name] == tpl[name]
    (moved.root / "STATE.md").write_text("mine\n", encoding="utf-8")
    with pytest.raises(AdoptError, match="STATE.md"):
        files(moved.root, _mapping(moved))
    (moved.root / "STATE.md").unlink()
    (moved.root / "CLAUDE.md").write_text("mine\n", encoding="utf-8")
    with pytest.raises(AdoptError, match="CLAUDE.md"):
        files(moved.root, _mapping(moved))


def test_gitkeep_only_for_missing_or_empty_not_ignored(moved):
    out = files(moved.root, _mapping(moved))
    assert "decisions/.gitkeep" in out and "claims/.gitkeep" in out
    assert "tests/.gitkeep" not in out          # has files
    assert "archive/.gitkeep" not in out        # holds the moved file
    assert "literature/refs/.gitkeep" not in out  # ignored by the new .gitignore


def test_gitignore_appended_not_replaced(moved):
    out = files(moved.root, _mapping(moved))
    old = (moved.root / ".gitignore").read_text(encoding="utf-8")
    new = out[".gitignore"]
    assert new.startswith(old)
    for line in scaffold.GITIGNORE.splitlines():
        assert line in new.splitlines()
    assert new.count("__pycache__/") == 1
    # complete already: nothing to add
    (moved.root / ".gitignore").write_text(old + scaffold.GITIGNORE, encoding="utf-8")
    assert ".gitignore" not in files(moved.root, _mapping(moved))


def test_gitattributes_never_sets_eol(moved):
    out = files(moved.root, _mapping(moved))
    assert out[".gitattributes"] == "studies/*/runs/** -text\n"
    assert "eol" not in out[".gitattributes"]
    (moved.root / ".gitattributes").write_text("*.png binary", encoding="utf-8")
    assert files(moved.root, _mapping(moved))[".gitattributes"] == \
        "*.png binary\nstudies/*/runs/** -text\n"


def test_study_folders_declared(moved):
    s1 = moved.root / "studies" / "S-001-decay"
    s1.mkdir(parents=True)
    (s1 / "study.md").write_text("mine\n", encoding="utf-8")
    (s1 / "notes").mkdir()
    (s1 / "notes" / "n.md").write_text("x\n", encoding="utf-8")
    out = files(moved.root, _mapping(moved))
    assert "studies/S-001-decay/study.md" not in out
    assert "studies/S-001-decay/notes/.gitkeep" not in out
    assert "studies/S-001-decay/runs/.gitkeep" in out
    s2 = "studies/S-002-scaling/"
    assert out[s2 + "study.md"] == (
        "# S-002 scaling\n\nQuestion: Q-02\n\n"
        "Only three sizes were run before the scope was frozen.\n")
    assert out[s2 + "params.yaml"] == "seed: 0\n"
    for d in ("amendments", "runs", "analysis", "reviews", "notes"):
        assert out[f"{s2}{d}/.gitkeep"] == ""


def test_paper_dir_gets_minimal_paper_yaml(moved):
    p = moved.root / "papers" / "paper-x"
    (p / "manuscript").mkdir(parents=True)
    (p / "manuscript" / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    out = files(moved.root, _mapping(moved))
    meta = PaperMeta(**YAML(typ="safe").load(out["papers/paper-x/paper.yaml"]))
    assert meta.slug == "paper-x" and meta.status == "draft" and meta.figures == {}
    assert "papers/.gitkeep" not in out


def test_existing_or_ignored_paper_yaml_untouched(moved):
    p = moved.root / "papers" / "paper-x"
    p.mkdir(parents=True)
    (p / "paper.yaml").write_text("slug: paper-x\n", encoding="utf-8")
    assert "papers/paper-x/paper.yaml" not in files(moved.root, _mapping(moved))
    (p / "paper.yaml").unlink()
    (p / "a.tex").write_text("x", encoding="utf-8")
    (moved.root / ".gitignore").write_text("paper.yaml\n", encoding="utf-8")
    assert "papers/paper-x/paper.yaml" not in files(moved.root, _mapping(moved))
    # a directory with a bad slug is left for the mapping validation
    bad = moved.root / "papers" / "Bad_Name"
    bad.mkdir()
    (bad / "a.tex").write_text("x", encoding="utf-8")
    assert "papers/Bad_Name/paper.yaml" not in files(moved.root, _mapping(moved))


def test_applied_skeleton_passes_paper_schema(moved):
    p = moved.root / "papers" / "paper-x"
    p.mkdir(parents=True)
    (p / "main.tex").write_text("x", encoding="utf-8")
    for rel, text in files(moved.root, _mapping(moved)).items():
        path = moved.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    write_yaml(moved.root / ".demon" / "config.yaml", scaffold.new_config().model_dump())
    proj = Project(moved.root, scaffold.new_config())
    assert [f for f in run_checks(proj) if f.rule.startswith("paper")] == []


def test_gitkeep_not_fooled_by_ignored_only_contents(moved):
    (moved.root / "decisions").mkdir()
    (moved.root / "decisions" / ".DS_Store").write_text("x", encoding="utf-8")
    (moved.root / ".gitignore").write_text(".DS_Store\n", encoding="utf-8")
    assert "decisions/.gitkeep" in files(moved.root, _mapping(moved))
