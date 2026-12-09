import re

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from maxwells_demon.literature import store
from maxwells_demon.literature.store import RefsError
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.model.ref import KEY_RE, Ref, norm_arxiv, norm_doi

TITLE = "Tracer dispersion in a self-organized critical system"


def _add(project, **kw):
    args = dict(title=TITLE, authors=["Christensen, Kim", "Corral, Álvaro"],
                year=1996, why="background", doi="10.1103/PhysRevLett.77.107")
    args.update(kw)
    return store.add_ref(project, **args)


def test_key_from_spec_example():
    assert store.make_key(["Christensen, Kim", "Corral, Álvaro"], 1996, TITLE,
                          set()) == "christensen1996tracer"


def test_key_skips_stopwords_and_folds():
    assert store.make_key(["Jøssang, Torstein"], 2001, "On the Öre of things",
                          set()) == "jossang2001ore"


def test_key_collision_suffix():
    base = "christensen1996tracer"
    args = (["Christensen, Kim"], 1996, TITLE)
    assert store.make_key(*args, {base}) == base + "b"
    assert store.make_key(*args, {base, base + "b"}) == base + "c"


@settings(max_examples=200)
@given(st.text(), st.text(), st.integers(1500, 2100))
def test_key_always_valid(author, title, year):
    assert re.match(KEY_RE, store.make_key([author], year, title, set()))


def test_key_no_latin_author_is_anon():
    assert store.make_key(["王, 伟"], 2020, "x", set()) == "anon2020x"


def test_norm_doi_forms():
    want = "10.1103/physrevlett.77.107"
    assert norm_doi("https://doi.org/10.1103/PhysRevLett.77.107.") == want
    assert norm_doi("doi:10.1103/PhysRevLett.77.107") == want
    assert norm_doi(" http://dx.doi.org/10.1103/PhysRevLett.77.107) ") == want
    with pytest.raises(ValueError):
        norm_doi("not a doi")


def test_norm_arxiv_forms():
    assert norm_arxiv("arXiv:2301.01234v2") == "2301.01234"
    assert norm_arxiv("https://arxiv.org/pdf/2301.01234v3.pdf") == "2301.01234"
    assert norm_arxiv("https://arxiv.org/abs/2301.01234") == "2301.01234"
    assert norm_arxiv("cond-mat/9601001") == "cond-mat/9601001"
    with pytest.raises(ValueError):
        norm_arxiv("hello")


def test_ref_needs_some_locator():
    with pytest.raises(ValidationError):
        Ref(title="t", authors=["A, B"], year=2000, added="2026-01-01")
    Ref(title="t", authors=["A, B"], year=2000, added="2026-01-01",
        url="https://example.org/x")
    with pytest.raises(ValidationError):
        Ref(title="t", authors=["A, B"], year=2000, added="2026-01-01",
            url="ftp://example.org/x")


def test_ref_field_rules():
    base = dict(title="t", authors=["A, B"], year=2000, added="2026-01-01",
                url="https://e.org")
    for bad in ({"title": "a\nb"}, {"authors": []}, {"year": 1400},
                {"wanted_by": ["X-1"]}, {"status": "lost"}):
        with pytest.raises(ValidationError):
            Ref(**{**base, **bad})
    Ref(**{**base, "wanted_by": ["S-001", "C-0001", "Q-01", "papers/a-b"]})


def test_add_then_load_roundtrip(project):
    key = _add(project, wanted_by=["S-001"], venue="PRL")
    assert key == "christensen1996tracer"
    r = store.load_refs(project)[key]
    assert r.ids.doi == "10.1103/physrevlett.77.107"
    assert r.kind == "article" and r.status == "wanted" and r.venue == "PRL"
    assert r.wanted_by == ["S-001"] and r.added.isoformat()
    text = store.refs_path(project).read_text(encoding="utf-8")
    assert "bib:" not in text and "status:" not in text
    assert re.search(r"added: \d{4}-\d{2}-\d{2}\n", text)
    assert _add(project, title="Another thing", doi="10.1000/zzz", year=1997,
                authors=["Alpha, B"]) == "alpha1997another"


def test_kind_default_and_explicit_key(project):
    k = _add(project, doi=None, url="https://example.org/a", key="mine2020x")
    assert k == "mine2020x" and store.load_refs(project)[k].kind == "misc"
    with pytest.raises(RefsError, match="Bad"):
        _add(project, key="Bad", doi="10.1000/a")
    with pytest.raises(RefsError, match="mine2020x"):
        _add(project, key="mine2020x", doi="10.1000/a")


def test_add_duplicate_doi_refused_and_file_unchanged(project):
    key = _add(project)
    path = store.refs_path(project)
    before = path.read_bytes()
    for doi in ("10.1103/PHYSREVLETT.77.107", "https://doi.org/10.1103/physrevlett.77.107"):
        with pytest.raises(RefsError) as e:
            _add(project, title="Other", doi=doi)
        assert str(e.value).endswith(
            f"already known as {key} (wanted); use: demon refs want {key}")
    assert path.read_bytes() == before


def test_want_adds_wanter_and_priority_once(project):
    key = _add(project)
    store.want(project, key, by=["S-001"], priority="high")
    r = store.want(project, key, by=["S-001", "C-0002"])
    assert r.wanted_by == ["S-001", "C-0002"] and r.priority == "high"
    assert store.load_refs(project)[key].wanted_by == ["S-001", "C-0002"]
    with pytest.raises(RefsError, match="nope"):
        store.want(project, "nope")


def test_missing_file_is_empty(project):
    assert store.load_refs(project) == {}
    store.refs_path(project).parent.mkdir(exist_ok=True)
    store.refs_path(project).write_text("", encoding="utf-8")
    assert store.load_refs(project) == {}


GOOD = """\
a1999x:
  title: T
  authors: ["A, B"]
  year: 1999
  ids: {doi: 10.1000/x}
  added: 2026-01-01
"""
OTHER = GOOD.replace("a1999x", "b1999y")


@pytest.mark.parametrize("text,names", [
    ("a: [unclosed\n", []),
    (GOOD + GOOD, ["a1999x"]),
    (GOOD.replace("a1999x", "Smith2001"), ["Smith2001"]),
    (GOOD + "  status: lost\n", ["a1999x"]),
    (GOOD + OTHER, ["a1999x", "b1999y"]),
    (GOOD + OTHER.replace("10.1000/x", "10.1000/X"), ["a1999x", "b1999y"]),
    (GOOD.replace("doi: 10.1000/x", "arxiv: \"2301.01234\"") +
     OTHER.replace("doi: 10.1000/x", "arxiv: 2301.01234v2"), ["a1999x", "b1999y"]),
    ("- a list\n", []),
    (GOOD.replace("2026-01-01", "2026-13-01"), []),
    (GOOD.replace("2026-01-01", "2026-02-30"), []),
    (GOOD.replace("doi: 10.1000/x", "arxiv: 2301.01234"), ["a1999x", "quote it"]),
])
def test_bad_files_raise_refs_error(project, text, names):
    p = store.refs_path(project)
    p.parent.mkdir(exist_ok=True)
    p.write_text(text, encoding="utf-8")
    with pytest.raises(RefsError) as e:
        store.load_refs(project)
    assert str(e.value).startswith("literature/refs.yaml: ")
    for n in names:
        assert n in str(e.value)


@pytest.mark.parametrize("cur,pdf,read,want", [
    ("wanted", True, None, "have"),
    ("have", False, None, "have"),
    ("wanted", False, "full-text", "summarized"),
    ("summarized", False, "abstract-only", "have"),
    ("wanted", False, "abstract-only", "wanted"),
    ("summarized", False, None, "have"),
])
def test_settle_status_table(cur, pdf, read, want):
    assert store.settle_status(cur, pdf, read) == want


def test_old_config_gets_summary_budget():
    cfg = DemonConfig(toolkit_version="0.1.0", budgets={"agents_md_tokens": 2500})
    assert cfg.budgets.summary_words == 600


def test_literature_dir(project):
    assert project.literature_dir == project.root / "literature"
    assert store.pdf_dir(project) == project.root / "literature" / "refs"
    assert store.summaries_dir(project) == project.root / "literature" / "summaries"


def test_add_dedupes_wanted_by_and_leaves_no_tmp(project):
    key = _add(project, wanted_by=["S-001", "S-001"])
    assert store.load_refs(project)[key].wanted_by == ["S-001"]
    assert not list(store.refs_path(project).parent.glob("*.tmp"))



def test_save_refs_removes_tmp_when_write_fails(project, monkeypatch):
    key = _add(project)
    refs = store.load_refs(project)

    def broken(path, data):
        path.write_text("partial", encoding="utf-8")
        raise OSError("disk full")
    monkeypatch.setattr(store, "write_yaml", broken)
    with pytest.raises(OSError):
        store.save_refs(project, refs)
    assert not list(store.refs_path(project).parent.glob("*.tmp"))
    assert key in store.load_refs(project)


def test_add_ref_error_says_invalid_reference_without_file_prefix(project):
    with pytest.raises(RefsError) as e:
        _add(project, doi=None)
    assert str(e.value).startswith("invalid reference: ")



def test_network_is_refused_in_every_test():
    import urllib.request
    with pytest.raises(AssertionError, match="network"):
        urllib.request.urlopen("https://example.org/", timeout=1)
