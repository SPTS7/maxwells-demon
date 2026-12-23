import shutil

from maxwells_demon.checks import run_checks
from maxwells_demon.frontmatter import read_md, write_md
from maxwells_demon.literature import store, summaries
from maxwells_demon.literature.render import render_bib, render_wanted

RULES = {"literature", "literature-generated", "citations"}
DOI = "10.1103/physrevlett.77.107"


def _lit(project, fast=False):
    return [f for f in run_checks(project, fast=fast)
            if f.rule in RULES or f.rule == "rule-crash"]


def _add(project, **kw):
    args = dict(title="Tracer dispersion in a self-organized critical system",
                authors=["Christensen, Kim"], year=1996, why="background", doi=DOI)
    args.update(kw)
    return store.add_ref(project, **args)


def _set(project, key, **fields):
    refs = store.load_refs(project)
    refs[key] = refs[key].model_copy(update=fields)
    store.save_refs(project, refs)


def _summary(project, key, read="full-text", fill=True):
    path = summaries.new_summary(project, key, "empirical",
                                 abstract_only=(read == "abstract-only"))
    meta, body = read_md(path)
    if fill:
        for h in summaries.HEADINGS:
            body = body.replace(f"{h}\n\n", f"{h}\n\nsome text\n\n", 1)
    write_md(path, dict(meta), body)
    return path


def _render(project):
    refs = store.load_refs(project)
    lit = project.literature_dir
    (lit / "WANTED.md").write_text(render_wanted(refs), encoding="utf-8", newline="\n")
    (lit / "references.bib").write_text(render_bib(refs), encoding="utf-8", newline="\n")
    (lit / "summaries" / "INDEX.md").write_text(
        summaries.render_summaries_index(project, refs), encoding="utf-8", newline="\n")


def _w(project, rel, text):
    p = project.root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _claim(project, n, status, source, checks=None):
    meta = {"id": f"C-{n:04d}", "statement": "s", "status": status, "source": source}
    if checks:
        meta["checks"] = checks
    write_md(project.root / "claims" / f"C-{n:04d}.md", meta, "body\n")


def _msgs(findings, rule=None):
    return [(f.level, f.path, f.message) for f in findings if rule is None or f.rule == rule]


def test_project_without_literature_is_clean(project):
    assert _lit(project) == []


def test_broken_refs_yaml_is_one_error_not_rule_crash(project):
    for text in ("a: [unclosed\n", "a1999x: {}\na1999x: {}\n", "- 1\n- 2\n"):
        (project.literature_dir / "refs.yaml").write_text(text, encoding="utf-8")
        out = _lit(project)
        assert len(out) == 1, out
        assert out[0].rule == "literature" and out[0].level == "error"
        assert out[0].path == "literature/refs.yaml"


def test_summary_without_entry_is_error(project):
    key = _add(project)
    _summary(project, key)
    _set(project, key, status="summarized")
    refs = store.load_refs(project)
    del refs[key]
    store.save_refs(project, refs)
    out = _msgs(_lit(project), "literature")
    assert ("error", f"literature/summaries/{key}.md",
            f"no entry for {key} in literature/refs.yaml") in out


def test_summary_key_must_match_file_name(project):
    key = _add(project)
    path = _summary(project, key)
    _set(project, key, status="summarized")
    meta, body = read_md(path)
    meta["key"] = "other1999x"
    write_md(path, dict(meta), body)
    out = [f for f in _lit(project) if f.rule == "literature"]
    assert any(f.level == "error" and f.path == f"literature/summaries/{key}.md"
               and "other1999x" in f.message for f in out)


def test_unparseable_summary_is_error(project):
    key = _add(project)
    _w(project, f"literature/summaries/{key}.md", "no front matter\n")
    out = [f for f in _lit(project) if f.rule == "literature"]
    assert [f.path for f in out if f.level == "error"] == [f"literature/summaries/{key}.md"]


def test_full_text_summary_missing_sections_is_error(project):
    key = _add(project)
    _summary(project, key, fill=False)
    _set(project, key, status="summarized")
    out = [f for f in _lit(project) if f.rule == "literature"]
    assert len(out) == 1 and out[0].level == "error"
    assert "## TL;DR" in out[0].message and "## Relevance to this project" in out[0].message


def test_abstract_only_needs_two_sections(project):
    key = _add(project)
    path = _summary(project, key, read="abstract-only", fill=False)
    out = [f for f in _lit(project) if f.rule == "literature"]
    assert len(out) == 1 and "## TL;DR" in out[0].message
    assert "## Method" not in out[0].message
    meta, body = read_md(path)
    for h in summaries.ABSTRACT_ONLY_REQUIRED:
        body = body.replace(f"{h}\n\n", f"{h}\n\ntext\n\n", 1)
    write_md(path, dict(meta), body)
    assert [f for f in _lit(project) if f.rule == "literature"] == []


def test_long_summary_warns(project):
    key = _add(project)
    path = _summary(project, key)
    _set(project, key, status="summarized")
    meta, body = read_md(path)
    n = summaries.word_count(body)
    write_md(path, dict(meta), body + " ".join(["w"] * (601 - n)) + "\n")
    assert summaries.word_count(read_md(path)[1]) == 601
    out = [f for f in _lit(project) if f.rule == "literature"]
    assert [(f.level, f.path) for f in out] == [("warning", f"literature/summaries/{key}.md")]
    assert "601" in out[0].message and "600" in out[0].message


def test_status_summarized_without_full_text_summary_is_error(project):
    key = _add(project)
    _set(project, key, status="summarized")
    _summary(project, key, read="abstract-only")
    out = _msgs(_lit(project), "literature")
    assert len(out) == 1
    assert out[0][0] == "error" and out[0][1] == "literature/refs.yaml"
    assert key in out[0][2] and "run demon refs" in out[0][2]


def test_full_text_summary_with_status_wanted_is_error(project):
    key = _add(project)
    _summary(project, key)
    out = _msgs(_lit(project), "literature")
    assert len(out) == 1 and "run demon refs" in out[0][2] and key in out[0][2]


def test_have_without_pdf_is_clean(project):
    key = _add(project)
    _set(project, key, status="have")
    _render(project)
    assert not (project.literature_dir / "refs" / f"{key}.pdf").exists()
    assert _lit(project) == []
    shutil.rmtree(project.literature_dir / "refs")
    assert _lit(project) == []


def test_unknown_wanted_by_is_error(project):
    (project.root / "papers" / "draft").mkdir(parents=True)
    key = _add(project, wanted_by=["Q-01", "papers/draft"])
    _render(project)
    assert _lit(project) == []
    for bad in ("Q-77", "S-123", "C-0042", "papers/nope"):
        store.want(project, key, by=[bad])
        _render(project)
        out = _msgs(_lit(project), "literature")
        assert len(out) == 1 and bad in out[0][2] and out[0][1] == "literature/refs.yaml"
        _set(project, key, wanted_by=["Q-01", "papers/draft"])


def test_clean_literature_record(project):
    k1 = _add(project)
    k2 = _add(project, title="Another paper", doi="10.1000/xyz")
    _summary(project, k1)
    _set(project, k1, status="summarized")
    _summary(project, k2, read="abstract-only")
    _render(project)
    _w(project, "notes.md", f"See [@{k1}; @{k2}].\n")
    assert _lit(project) == []


def test_stale_generated_files_are_errors(project):
    key = _add(project)
    _summary(project, key, read="abstract-only")
    _render(project)
    assert _lit(project) == []
    _set(project, key, title="A different title")
    out = _msgs(_lit(project), "literature-generated")
    assert sorted(out) == sorted([
        ("error", "literature/WANTED.md", "run demon refs"),
        ("error", "literature/references.bib", "run demon refs"),
        ("error", "literature/summaries/INDEX.md", "run demon refs")])


def test_missing_generated_files_warn(project):
    _add(project)
    out = _msgs(_lit(project), "literature-generated")
    assert sorted(out) == sorted([
        ("warning", "literature/WANTED.md", "run demon refs"),
        ("warning", "literature/references.bib", "run demon refs"),
        ("warning", "literature/summaries/INDEX.md", "run demon refs")])


def test_unknown_citation_is_error_at_citing_file(project):
    _w(project, "studies/S-001-foo/notes.md", "As shown [@nobody2001thing].\n")
    out = _msgs(_lit(project), "citations")
    assert out == [("error", "studies/S-001-foo/notes.md",
                    "unknown reference nobody2001thing; add it: demon refs add …")]


def test_literature_claim_needs_resolving_source(project):
    key = _add(project)
    _summary(project, key)
    _set(project, key, status="summarized")
    _render(project)
    _claim(project, 1, "literature", {})
    _claim(project, 2, "literature", {"ref": "zzz1999x"})
    _claim(project, 3, "literature", {"doi": DOI.upper()})
    out = _msgs(_lit(project), "citations")
    assert sorted(out) == [
        ("error", "claims/C-0001.md", "a literature claim needs source.ref"),
        ("error", "claims/C-0002.md", "source names no entry in literature/refs.yaml")]


def test_verified_citation_needs_full_text_summary(project):
    key = _add(project)
    path = _summary(project, key, read="abstract-only")
    _render(project)
    _claim(project, 1, "literature", {"ref": key}, checks={"citation": "verified"})
    out = _msgs(_lit(project), "citations")
    assert out == [("error", "claims/C-0001.md",
                    f"citation marked verified but {key} was not read in full")]
    meta, body = read_md(path)
    meta["read"] = "full-text"
    write_md(path, dict(meta), body)
    _set(project, key, status="summarized")
    _render(project)
    assert _lit(project) == []


def test_cited_without_summary_warns_once_per_key(project):
    key = _add(project)
    _render(project)
    _w(project, "notes.md", f"[@{key}]\n")
    _w(project, "studies/S-001-foo/notes.md", f"[@{key}]\n")
    _claim(project, 1, "literature", {"ref": key})
    out = _msgs(_lit(project), "citations")
    assert len(out) == 1
    assert out[0][0] == "warning"
    assert out[0][2] == f"{key} is cited but has no summary (demon new summary)"


def test_rules_are_fast(project):
    from maxwells_demon.checks import RULES as registered
    _w(project, "notes.md", "[@nobody2001thing]\n")
    (project.literature_dir / "refs.yaml").write_text("a: [\n", encoding="utf-8")
    assert {f.rule for f in _lit(project, fast=True)} == {"literature"}
    (project.literature_dir / "refs.yaml").unlink()
    _add(project)
    assert {f.rule for f in _lit(project, fast=True)} == {"literature-generated", "citations"}
    fast = {name for name, is_fast, _ in registered if is_fast}
    assert fast >= RULES



def test_summary_ids_must_match_refs_yaml(project):
    key = _add(project)
    path = _summary(project, key)
    _set(project, key, status="summarized")
    meta, body = read_md(path)
    meta["ids"] = {"doi": "10.9999/other"}
    write_md(path, dict(meta), body)
    out = _msgs(_lit(project), "literature")
    assert ("error", f"literature/summaries/{key}.md",
            f"ids.doi 10.9999/other differs from literature/refs.yaml ({DOI})") in out


def test_summary_without_ids_or_with_matching_ids_is_clean(project):
    key = _add(project)
    path = _summary(project, key)
    _set(project, key, status="summarized")
    assert not [f for f in _lit(project) if "ids." in f.message]
    meta, body = read_md(path)
    meta["ids"] = {}
    write_md(path, dict(meta), body)
    assert not [f for f in _lit(project) if "ids." in f.message]
