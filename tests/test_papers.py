"""Papers: model, loader, `demon new paper`, manuscript scanning, paper-schema rule."""
import pytest
from paperkit import approved_claim, closed_study, commit_all, make_paper
from pydantic import ValidationError
from typer.testing import CliRunner

from maxwells_demon import gitutil
from maxwells_demon.checks import run_checks
from maxwells_demon.checks.claims import claim_approved, study_approved
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.model.paper import Figure, PaperMeta
from maxwells_demon.new import NewError, new_paper, new_study
from maxwells_demon.papers import (
    ManuscriptFile, PaperError, cite_keys, figure_refs, get_paper, load_papers,
    manuscript_files, tagged_claims,
)
from maxwells_demon.project import Project


def _schema(project):
    return [f for f in run_checks(project, fast=True) if f.rule == "paper-schema"]


def _mf(rel: str, text: str) -> ManuscriptFile:
    return ManuscriptFile(path=None, rel=rel, text=text)


def test_new_paper_scaffold_and_commit(project):
    new_study(project, "s", "Q-01")
    before = gitutil.head(project.root)
    d = new_paper(project, "paper-a", title="A paper", studies=["S-001"])
    assert d == project.root / "papers" / "paper-a"
    for rel in ("paper.yaml", "manuscript/main.md", "figures/.gitkeep", "reviews/.gitkeep"):
        assert (d / rel).is_file(), rel
    assert (d / "manuscript" / "main.md").read_text(encoding="utf-8") == "# A paper\n"
    assert gitutil.git(project.root, "rev-parse", "HEAD~1") == before
    touched = gitutil.git(project.root, "show", "--name-only", "--format=", "HEAD").split()
    assert touched and all(p.startswith("papers/paper-a/") for p in touched)
    msg = gitutil.git(project.root, "log", "-1", "--format=%B")
    assert msg.startswith("new: paper paper-a") and "Demon-New: papers/paper-a" in msg
    assert gitutil.is_clean(project.root)
    data = read_yaml(d / "paper.yaml")
    meta = PaperMeta.model_validate(data)
    assert meta.slug == "paper-a" and meta.title == "A paper" and meta.studies == ["S-001"]
    assert set(data) == set(PaperMeta.model_fields)  # every field, defaults included
    assert meta.model_dump(mode="json") == data


def test_new_paper_twice_refused(project):
    new_paper(project, "paper-a")
    head = gitutil.head(project.root)
    with pytest.raises(NewError, match="exists"):
        new_paper(project, "paper-a")
    assert gitutil.head(project.root) == head


@pytest.mark.parametrize("slug", ["Paper_A", "../x"])
def test_bad_slug_refused(project, slug):
    head = gitutil.head(project.root)
    with pytest.raises(NewError, match="invalid slug"):
        new_paper(project, slug)
    assert gitutil.head(project.root) == head
    assert not any(p.is_dir() for p in (project.root / "papers").iterdir())


def test_new_paper_cli(project, monkeypatch):
    new_study(project, "s", "Q-01")
    new_study(project, "t", "Q-01")
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["new", "paper", "paper-a", "--title", "T",
                                 "--study", "S-001", "--study", "S-002"])
    assert r.exit_code == 0, r.output
    assert "created papers/paper-a" in r.output
    assert "warning: S-001 is draft" in r.output
    meta = PaperMeta.model_validate(read_yaml(project.root / "papers/paper-a/paper.yaml"))
    assert meta.studies == ["S-001", "S-002"] and meta.title == "T"
    assert (project.root / "papers/paper-a/manuscript/main.md").read_text() == "# T\n"
    assert CliRunner().invoke(app, ["new", "paper", "paper-b", "--tex"]).exit_code != 0
    r = CliRunner().invoke(app, ["new", "paper", "paper-a"])
    assert r.exit_code == 1 and r.output.count("\n") == 1 and "error:" in r.output


@pytest.mark.parametrize("field,path", [
    ("output", "../../claims/C-0001.md"), ("output", "/etc/x.pdf"),
    ("output", "figures\\a.pdf"), ("script", "figures/../../x.py"),
    ("output", "manuscript/a.pdf"), ("output", "C:/figures/a.pdf"),
    ("output", "figures/"), ("script", "figures/a/../../../x.py"),
    ("output", "figures/a.pdf\n"),
])
def test_figure_paths_must_stay_in_figures(field, path):
    kw = {"output": "figures/a.pdf", "script": "figures/a.py"}
    kw[field] = path
    with pytest.raises(ValidationError):
        Figure(**kw)


def test_figure_good():
    f = Figure(output="figures/sub/a.pdf", script="figures/a.py",
               runs=["S-001/R-20261204-101500-a1b2c3"])
    assert f.runs == ["S-001/R-20261204-101500-a1b2c3"]


def test_schematic_takes_no_script():
    assert Figure(output="figures/s.svg", schematic=True).script is None
    with pytest.raises(ValidationError):
        Figure(output="figures/s.svg", schematic=True, script="figures/s.py")
    with pytest.raises(ValidationError):
        Figure(output="figures/s.svg", schematic=True, runs=["S-001/R-1"])
    with pytest.raises(ValidationError):  # not schematic: a script is required
        Figure(output="figures/a.pdf")


def test_bad_run_ref_rejected():
    with pytest.raises(ValidationError):
        Figure(output="figures/a.pdf", script="figures/a.py", runs=["R-1"])


@pytest.mark.parametrize("kw", [
    {"slug": "Bad"}, {"slug": "p", "status": "accepted"}, {"slug": "p", "studies": ["S-1"]},
    {"slug": "p", "claims": ["C-01"]}, {"slug": "p", "figure_command": []},
    {"slug": "p", "figures": {"Bad Name": {"output": "figures/a.pdf", "schematic": True}}},
])
def test_paper_meta_rejects(kw):
    with pytest.raises(ValidationError):
        PaperMeta(**kw)


def test_load_papers_ignores_files_in_papers_dir(project):
    (project.root / "papers" / "demo.md").write_text("x [C-0001]\n", encoding="utf-8")
    assert load_papers(project) == []
    new_paper(project, "paper-a")
    recs = load_papers(project)
    assert [r.slug for r in recs] == ["paper-a"]
    assert recs[0].rel == "papers/paper-a/paper.yaml" and recs[0].error is None
    assert recs[0].model.slug == "paper-a"


def test_folder_without_yaml_is_schema_error(project):
    (project.root / "papers" / "orphan").mkdir()
    rec = load_papers(project)[0]
    assert rec.model is None and rec.error == "paper folder has no paper.yaml"
    f = _schema(project)
    assert [(x.level, x.path) for x in f] == [("error", "papers/orphan/paper.yaml")]
    with pytest.raises(PaperError):
        get_paper(project, "orphan")


def test_bad_yaml_is_schema_error_never_raises(project):
    d = project.root / "papers" / "bad"
    d.mkdir()
    (d / "paper.yaml").write_text("slug: bad\nstatus: [\n", encoding="utf-8")
    (project.root / "papers" / "bad2").mkdir()
    (project.root / "papers" / "bad2" / "paper.yaml").write_text(
        "slug: bad2\nstatus: accepted\n", encoding="utf-8")
    recs = load_papers(project)
    assert all(r.model is None and r.error for r in recs)
    assert "status" in recs[1].error
    assert {x.path for x in _schema(project)} == {"papers/bad/paper.yaml",
                                                  "papers/bad2/paper.yaml"}


def test_slug_mismatch_is_schema_error(project):
    d = new_paper(project, "paper-a")
    data = read_yaml(d / "paper.yaml")
    data["slug"] = "paper-b"
    write_yaml(d / "paper.yaml", data)
    f = _schema(project)
    assert [x.message for x in f] == ["slug paper-b does not match folder name paper-a"]
    assert f[0].level == "error" and f[0].path == "papers/paper-a/paper.yaml"


def test_get_paper_unknown_lists_slugs(project):
    new_paper(project, "paper-a")
    new_paper(project, "paper-b")
    assert get_paper(project, "paper-a").model.slug == "paper-a"
    with pytest.raises(PaperError, match="paper-a, paper-b"):
        get_paper(project, "nope")


def test_cache_exclude_warning_only_when_missing(project):
    assert "papers/**" in project.config.cache_exclude
    new_paper(project, "paper-a")
    assert _schema(project) == []
    cfg = project.root / ".demon" / "config.yaml"
    data = read_yaml(cfg)
    data["cache_exclude"] = [p for p in data["cache_exclude"] if p != "papers/**"]
    write_yaml(cfg, data)
    proj = Project.find(project.root)
    f = _schema(proj)
    assert [(x.level, x.path) for x in f] == [("warning", ".demon/config.yaml")]
    assert f[0].message == ('add "papers/**" to cache_exclude: editing a figure script '
                            "currently invalidates the run cache")
    # no paper, no warning
    import shutil
    shutil.rmtree(project.root / "papers" / "paper-a")
    assert _schema(proj) == []


def test_manuscript_files_skip_binary_and_latin1(project):
    d = new_paper(project, "paper-a")
    (d / "manuscript" / "fig.pdf").write_bytes(b"%PDF-1.4\n\xff\xfe\x00")
    (d / "manuscript" / "old.md").write_bytes("caf\xe9 [@a2020x]\n".encode("latin-1"))
    (d / "manuscript" / "main.tex").write_text("x 1.2 [C-0009]\n", encoding="utf-8")
    (d / "manuscript" / "crlf.md").write_bytes(b"a\r\nb 1.2 [C-0001]\r\n")
    (d / "manuscript" / "sub").mkdir()
    (d / "manuscript" / "sub" / "empty.md").write_bytes(b"")
    files = manuscript_files(get_paper(project, "paper-a"))
    assert [f.rel for f in files] == ["papers/paper-a/manuscript/crlf.md",
                                      "papers/paper-a/manuscript/main.md",
                                      "papers/paper-a/manuscript/sub/empty.md"]
    assert files[0].text == "a\r\nb 1.2 [C-0001]\r\n"
    assert files[2].text == ""
    assert tagged_claims(files) == {"C-0001": [("papers/paper-a/manuscript/crlf.md", 2)]}


def test_cite_keys_md():
    md = _mf("papers/p/manuscript/main.md",
             "# T\n\nAs shown [@a2020x; @b2021y, p. 3].\nMail user@example.org today.\n"
             "```\n[@d2020q]\n```\nand `[@e2020q]`.\n")
    assert cite_keys(md) == [("a2020x", 3), ("b2021y", 3)]


def test_figure_refs_resolved_to_paper_folder():
    top = _mf("papers/p/manuscript/main.md", "x\n![f](../figures/fig1.pdf)\n![g](figures/g.png)\n")
    assert figure_refs(top) == [("figures/fig1.pdf", 2), ("manuscript/figures/g.png", 3)]
    md = _mf("papers/p/manuscript/sec/a.md",
             "![a](../../figures/fig1.pdf)\n\n![b](https://example.org/x.png)\n"
             '![c](../../figures/c.svg "title")\n')
    assert figure_refs(md) == [("figures/fig1.pdf", 1), ("figures/c.svg", 4)]


def test_tagged_claims_line_numbers():
    a = _mf("papers/p/manuscript/a.md", "x = 1.2 [C-0001]\n\ny = 3 [C-0002] and 4 [C-0001]\n")
    b = _mf("papers/p/manuscript/b.md", "\n\n$0.73$ [C-0002]\n")
    assert tagged_claims([a, b]) == {
        "C-0001": [("papers/p/manuscript/a.md", 1), ("papers/p/manuscript/a.md", 3)],
        "C-0002": [("papers/p/manuscript/a.md", 3), ("papers/p/manuscript/b.md", 3)],
    }


@pytest.mark.slow
def test_paperkit_builds_closed_approved_study(project):
    sid, run_id = closed_study(project)
    cid = approved_claim(project, sid, run_id)
    assert study_approved(project, sid) and claim_approved(project, cid)
    rec = make_paper(project, studies=[sid], claims=[cid],
                     files={"manuscript/main.md": f"# T\n\nx = 1.234 [{cid}]\n"}, title="T")
    assert rec.model.studies == [sid] and rec.model.claims == [cid] and rec.model.title == "T"
    assert gitutil.is_clean(project.root)
    errors = [f for f in run_checks(project) if f.level == "error"]
    assert errors == []
    commit_all(project, "noop")


@pytest.mark.parametrize("kw", [
    {"slug": "p\n"}, {"slug": "p", "studies": ["S-001\n"]}, {"slug": "p", "claims": ["C-0001\n"]},
    {"slug": "p", "figures": {"a\n": {"output": "figures/a.pdf", "schematic": True}}},
    {"slug": "p", "figures": {"a": {"output": "figures/a.pdf", "script": "figures/a.py",
                                    "runs": ["S-001/R-1\n"]}}},
])
def test_newline_suffixed_values_rejected(kw):
    with pytest.raises(ValidationError):
        PaperMeta(**kw)


def test_figure_refs_skip_code_and_strip_suffixes():
    md = _mf("papers/p/manuscript/main.md",
             "```\n![a](../figures/x.png)\n```\nand `![b](../figures/y.png)` here\n"
             "![c](../figures/f.pdf#page=2)\n![d](../figures/g.svg?v=1)\n"
             "![e](../figures/h(1).pdf)\n![f](<../figures/i j.png>)\n")
    assert figure_refs(md) == [("figures/f.pdf", 5), ("figures/g.svg", 6),
                               ("figures/h(1).pdf", 7), ("figures/i j.png", 8)]


def test_mask_code_keeps_offsets():
    from maxwells_demon.literature.citations import mask_code
    text = "a `[@x2020a]` b\n```\n[@y2020b]\n```\nc [@z2020c]\n"
    masked = mask_code(text)
    assert len(masked) == len(text) and masked.count("\n") == text.count("\n")
    assert "x2020a" not in masked and "y2020b" not in masked and "[@z2020c]" in masked


def test_manuscript_suffix_case_insensitive(project):
    d = new_paper(project, "paper-a")
    (d / "manuscript" / "B.MD").write_text("y 2 [C-0002]\n", encoding="utf-8")
    rels = [f.rel for f in manuscript_files(get_paper(project, "paper-a"))]
    assert rels == ["papers/paper-a/manuscript/B.MD", "papers/paper-a/manuscript/main.md"]


def test_new_paper_accepts_tuple_studies(project):
    new_study(project, "s", "Q-01")
    new_study(project, "t", "Q-01")
    d = new_paper(project, "paper-a", studies=("S-001", "S-002"))
    assert read_yaml(d / "paper.yaml")["studies"] == ["S-001", "S-002"]


def test_new_paper_rolls_back_when_commit_fails(project, monkeypatch):
    head = gitutil.head(project.root)

    def boom(*a, **k):
        raise gitutil.GitError("commit refused")
    monkeypatch.setattr(gitutil, "commit", boom)
    with pytest.raises(NewError, match="nothing was created"):
        new_paper(project, "paper-a")
    assert not (project.root / "papers" / "paper-a").exists()
    assert gitutil.head(project.root) == head and gitutil.is_clean(project.root)


def test_dropped_paper_skipped_by_schema(project):
    d = new_paper(project, "paper-a")
    data = read_yaml(d / "paper.yaml")
    data.update(slug="other", status="dropped")
    write_yaml(d / "paper.yaml", data)
    cfg = project.root / ".demon" / "config.yaml"
    c = read_yaml(cfg)
    c["cache_exclude"] = [p for p in c["cache_exclude"] if p != "papers/**"]
    write_yaml(cfg, c)
    assert _schema(Project.find(project.root)) == []


def test_new_paper_unknown_study_refused(project):
    head = gitutil.head(project.root)
    with pytest.raises(NewError, match="unknown study S-009"):
        new_paper(project, "paper-a", studies=["S-009"])
    assert gitutil.head(project.root) == head
    assert not (project.root / "papers" / "paper-a").exists()


def test_new_paper_warns_on_unclosed_study_but_commits(project):
    new_study(project, "s", "Q-01")
    warned = []
    d = new_paper(project, "paper-a", studies=["S-001"], warn=warned.append)
    assert warned == ["S-001 is draft; a paper draws only on closed studies "
                      "(demon check reports it until it is closed)"]
    assert d.is_dir() and gitutil.is_clean(project.root)


def test_undecodable_manuscript_is_schema_error(project):
    make_paper(project, files={"manuscript/main.md": "# T\n"})
    m = project.root / "papers" / "paper-a" / "manuscript" / "sub"
    m.mkdir()
    (m / "x.md").write_bytes(b"caf\xe9 [C-0001]\n")
    found = [f for f in _schema(project) if f.level == "error"]
    assert [(f.path, f.message) for f in found] == [
        ("papers/paper-a/manuscript/sub/x.md",
         "papers/paper-a/manuscript/sub/x.md is not UTF-8; re-save it as UTF-8")]


def test_tags_in_non_markdown_manuscript_warn(project):
    make_paper(project, files={"manuscript/main.md": "# T\n",
                               "manuscript/notes.tex": "x = 0.5 [C-0001]\n",
                               "manuscript/plain.txt": "no tags here\n"})
    (project.root / "papers/paper-a/manuscript/fig.pdf").write_bytes(b"\xff[C-0002]")
    msgs = [(f.level, f.path, f.message) for f in _schema(project)]
    assert ("warning", "papers/paper-a/manuscript/notes.tex",
            "tags in papers/paper-a/manuscript/notes.tex are not checked (Markdown only)"
            ) in msgs
    assert not any("plain.txt" in m[1] for m in msgs)
    assert ("warning", "papers/paper-a/manuscript/fig.pdf",
            "tags in papers/paper-a/manuscript/fig.pdf are not checked (Markdown only)"
            ) in msgs
