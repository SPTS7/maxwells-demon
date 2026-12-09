import pytest

from maxwells_demon.frontmatter import write_md
from maxwells_demon.literature import citations as c
from maxwells_demon.model.ref import Ref


def _ref(**ids):
    return Ref(title="T", authors=["A, B"], year=1999, why="w", added="2026-12-09", ids=ids)


def test_single_multiple_and_locator_forms():
    assert c.cited_keys("x [@a1999x] y") == ["a1999x"]
    assert c.cited_keys("[@a1999x; @b2001y]") == ["a1999x", "b2001y"]
    assert c.cited_keys("[see @a1999x, p. 3]") == ["a1999x"]
    assert c.cited_keys("[-@a1999x] and [@a1999x]") == ["a1999x"]


@pytest.mark.parametrize("text", [
    "me@example.com", "@dataclass", "[@someone]", "`[@a1999x]`",
    "```\n[@a1999x]\n```", "[email me@a1999x.org]", "@a1999x outside brackets",
])
def test_not_citations(text):
    assert c.cited_keys(text) == []


def test_tex_cite_variants():
    t = r"\cite{a1999x, b2001y} \citep[p.~3]{a1999x} \parencite*{c2002z} \nocite{d2003w}"
    assert c.cited_keys(t, tex=True) == ["a1999x", "b2001y", "c2002z", "d2003w"]


def _w(project, rel, text):
    p = project.root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_scan_skips_generated_literature_files_and_claims_dir(project):
    _w(project, "literature/WANTED.md", "[@a1999x]")
    _w(project, "literature/summaries/INDEX.md", "[@a1999x]")
    _w(project, "claims/C-0001.md", "[@a1999x]")
    _w(project, "notes.md", "[@a1999x]")
    assert c.scan(project) == {"a1999x": ["notes.md"]}


def test_scan_reads_tex_under_papers(project):
    _w(project, "papers/p1/main.tex", r"\cite{a1999x}")
    (project.root / "papers/p1/bad.tex").write_bytes(b"\xff\xfe\x00")
    assert c.scan(project) == {"a1999x": ["papers/p1/main.tex"]}


def test_resolve_by_ref_doi_arxiv():
    refs = {"a1999x": _ref(doi="10.1000/ABC"), "b2001y": _ref(arxiv="2101.00001")}
    assert c.resolve_source({"ref": "a1999x"}, refs) == "a1999x"
    assert c.resolve_source({"doi": "10.1000/abc"}, refs) == "a1999x"
    assert c.resolve_source({"doi": "10.1000/ABC"}, refs) == "a1999x"
    assert c.resolve_source({"arxiv": "arXiv:2101.00001v2"}, refs) == "b2001y"
    assert c.resolve_source({"ref": "zzz"}, refs) is None


def _claim(project, n, status, source):
    meta = {"id": f"C-{n:04d}", "statement": "s", "status": status, "source": source}
    write_md(project.root / "claims" / f"C-{n:04d}.md", meta, "body\n")


def test_literature_claim_without_source_listed_unresolved(project):
    _claim(project, 1, "literature", {})
    _claim(project, 2, "open", {})
    out = c.claim_sources(project, {})
    assert [(r.model.id, k) for r, k in out] == [("C-0001", None)]


def test_used_by_lists_study_paper_and_claim(project):
    refs = {"a1999x": _ref(doi="10.1000/abc")}
    _w(project, "studies/S-001-foo/notes.md", "[@a1999x]")
    _w(project, "papers/p1/main.tex", r"\cite{a1999x}")
    _w(project, "papers/note.md", "[@a1999x]")
    _claim(project, 3, "literature", {"doi": "10.1000/ABC"})
    assert c.used_by(project, refs, "a1999x") == [
        "C-0003", "S-001", "papers/note.md", "papers/p1"]
