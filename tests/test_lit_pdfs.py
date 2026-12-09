import shutil
from datetime import date
from pathlib import Path

import pytest

from maxwells_demon.literature import pdfs
from maxwells_demon.literature.pdfs import Intake, PdfToolMissing, intake
from maxwells_demon.literature.store import pdf_dir
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.model.ref import Ref
from maxwells_demon.project import Project

TRACER = "Tracer dispersion in a self-organized critical system"
SANDPILE = "Self-organized criticality in a rice pile model"


def _ref(title, doi=None, arxiv=None, year=1996):
    ids = {k: v for k, v in (("doi", doi), ("arxiv", arxiv)) if v}
    return Ref.model_validate({"title": title, "authors": ["Christensen, Kim"],
                               "year": year, "ids": ids, "url": "https://example.org",
                               "added": date(2026, 12, 9)})


REFS = {
    "christensen1996tracer": _ref(TRACER, doi="10.1103/PhysRevLett.77.107"),
    "frette1996self": _ref(SANDPILE, arxiv="2301.01234"),
}


@pytest.fixture
def proj(tmp_path) -> Project:
    p = Project(tmp_path, DemonConfig(toolkit_version="0.1.0"))
    pdf_dir(p).mkdir(parents=True)
    return p


def _drop(proj, name, data=b"%PDF-1.4 fake"):
    path = pdf_dir(proj) / name
    path.write_bytes(data)
    return path


def _texts(mapping):
    """An extractor returning canned text by file name."""
    def extract(path: Path) -> str:
        return mapping[path.name]
    return extract


def _names(proj):
    return sorted(p.name for p in pdf_dir(proj).iterdir())


# --- matching -----------------------------------------------------------------

def test_match_by_doi_case_insensitive_with_trailing_period(proj):
    _drop(proj, "download.pdf")
    text = "Phys. Rev. Lett. 77, 107. doi: 10.1103/PHYSREVLETT.77.107.\nAbstract ..."
    res = intake(proj, REFS, extract=_texts({"download.pdf": text}))
    assert res.renamed == [("download.pdf", "christensen1996tracer", "doi")]
    assert "christensen1996tracer.pdf" in _names(proj)
    assert "christensen1996tracer" in res.present


def test_match_by_arxiv_id_with_version(proj):
    _drop(proj, "paper.pdf")
    text = "arXiv:2301.01234v3 [cond-mat.stat-mech] 4 Jan 2023\nSome title"
    res = intake(proj, REFS, extract=_texts({"paper.pdf": text}))
    assert res.renamed == [("paper.pdf", "frette1996self", "arxiv")]


def test_match_by_arxiv_file_name(proj):
    _drop(proj, "2301.01234v2.pdf")
    res = intake(proj, REFS, extract=_texts({"2301.01234v2.pdf": ""}))
    assert res.renamed == [("2301.01234v2.pdf", "frette1996self", "arxiv-name")]
    assert _names(proj) == ["frette1996self.pdf"]


def test_file_already_named_by_key_needs_no_text(proj):
    _drop(proj, "christensen1996tracer.pdf")

    def boom(path):
        raise AssertionError("extract must not be called")
    res = intake(proj, REFS, extract=boom)
    assert res.renamed == [] and res.unmatched == []
    assert res.present == {"christensen1996tracer"}


def test_title_match_across_line_breaks_and_case(proj):
    _drop(proj, "x.pdf")
    text = "JOURNAL OF STUFF\nTRACER DISPERSION IN A\nSelf-Organized\nCritical System\nK. Christensen"
    res = intake(proj, REFS, extract=_texts({"x.pdf": text}))
    assert res.renamed == [("x.pdf", "christensen1996tracer", "title")]


def test_title_fuzzy_match():
    assert pdfs.title_in(TRACER, "Tracer dispersion in a self organised critical system")


def test_short_title_never_title_matches(proj):
    refs = {"bak1987soc": _ref("Self-organized criticality", doi="10.1103/x.1", year=1987)}
    _drop(proj, "x.pdf")
    res = intake(proj, refs, extract=_texts({"x.pdf": "On self-organized criticality today"}))
    assert res.renamed == []
    assert res.unmatched == [("x.pdf", "no DOI, arXiv ID or title match")]
    assert not pdfs.title_in("A short one", "a short one")


def test_title_matching_two_entries_is_unmatched(proj):
    refs ={"a1996tracer": _ref(TRACER, doi="10.1234/aa"),
            "b1997tracer": _ref(TRACER + ".", doi="10.1234/bb", year=1997)}
    _drop(proj, "x.pdf")
    res = intake(proj, refs, extract=_texts({"x.pdf": TRACER}))
    assert res.renamed == []
    assert res.unmatched == [("x.pdf", "title matches several entries: a1996tracer, b1997tracer")]


def test_pdf_citing_known_doi_not_renamed(proj):
    _drop(proj, "comment.pdf")
    text = ("Comment on a paper\ndoi:10.5555/comment.2024.1\nWe comment on ...\n"
            "References\n[1] K. Christensen et al., PRL 77, 107 (1996), "
            "doi:10.1103/PhysRevLett.77.107")
    res = intake(proj, REFS, extract=_texts({"comment.pdf": text}))
    assert res.renamed == []
    assert res.unmatched == [
        ("comment.pdf", "mentions christensen1996tracer but does not look like it")]
    assert _names(proj) == ["comment.pdf"]
    assert res.present == set()


def test_cited_doi_with_own_title_matches(proj):
    _drop(proj, "x.pdf")
    text = (f"Received 1 May 1996; see also doi:10.5555/other.1\n{TRACER}\n"
            "K. Christensen\nPRL doi:10.1103/PhysRevLett.77.107")
    res = intake(proj, REFS, extract=_texts({"x.pdf": text}))
    assert res.renamed == [("x.pdf", "christensen1996tracer", "doi")]


def test_several_known_papers_is_unmatched():
    text = "doi:10.1103/PhysRevLett.77.107 and arXiv:2301.01234"
    assert pdfs.match_pdf("x.pdf", text, REFS) == (
        None, "mentions several known papers: christensen1996tracer, frette1996self")


def test_find_ids_order_dedup_and_bad_candidates():
    text = ("doi 10.1103/PhysRevLett.77.107. then arXiv: 2301.01234v2, "
            "10.1103/physrevlett.77.107 again, arXiv:cond-mat/9601001v1 "
            "and arXiv:nonsense")
    assert pdfs.find_ids(text) == (["10.1103/physrevlett.77.107"],
                                   ["2301.01234", "cond-mat/9601001"])


# --- intake edge cases --------------------------------------------------------

def test_two_files_for_one_entry_both_left(proj):
    _drop(proj, "preprint.pdf")
    _drop(proj, "published.pdf")
    text = f"doi:10.1103/PhysRevLett.77.107\n{TRACER}"
    res = intake(proj, REFS, extract=_texts({"preprint.pdf": text, "published.pdf": text}))
    assert res.renamed == []
    assert res.unmatched == [
        ("preprint.pdf", "also matches christensen1996tracer: published.pdf"),
        ("published.pdf", "also matches christensen1996tracer: preprint.pdf")]
    assert _names(proj) == ["preprint.pdf", "published.pdf"]
    assert res.present == set()


def test_existing_key_pdf_never_overwritten(proj):
    existing = _drop(proj, "christensen1996tracer.pdf", b"%PDF original bytes")
    _drop(proj, "new.pdf", b"%PDF new bytes")
    res = intake(proj, REFS, extract=_texts({"new.pdf": f"doi:10.1103/PhysRevLett.77.107 {TRACER}"}))
    assert res.renamed == []
    assert res.unmatched == [("new.pdf", "also matches christensen1996tracer: "
                                         "christensen1996tracer.pdf")]
    assert existing.read_bytes() == b"%PDF original bytes"
    assert _names(proj) == ["christensen1996tracer.pdf", "new.pdf"]
    assert res.present == {"christensen1996tracer"}


def test_non_pdf_and_empty_file_listed(proj):
    _drop(proj, "notes.txt", b"hello")
    _drop(proj, "half.pdf", b"")
    _drop(proj, ".gitkeep", b"")
    (pdf_dir(proj) / "sub").mkdir()
    res = intake(proj, REFS, extract=_texts({}))
    assert res.renamed == []
    assert res.unmatched == [("half.pdf", "empty file"), ("notes.txt", "not a PDF")]


def test_upper_case_suffix_is_a_pdf(proj):
    _drop(proj, "2301.01234.PDF")
    res = intake(proj, REFS, extract=_texts({"2301.01234.PDF": ""}))
    assert res.renamed == [("2301.01234.PDF", "frette1996self", "arxiv-name")]
    assert _names(proj) == ["frette1996self.pdf"]


def test_no_pdftotext_falls_back_to_names(proj):
    _drop(proj, "a-unknown.pdf")
    _drop(proj, "b-2301.01234.pdf")
    _drop(proj, "2301.01234v1.pdf")
    _drop(proj, "z-other.pdf")
    calls = []

    def missing(path):
        calls.append(path.name)
        raise PdfToolMissing("pdftotext")
    res = intake(proj, REFS, extract=missing)
    hint = "pdftotext not installed (poppler-utils); rename it to <key>.pdf by hand"
    assert res.renamed == [("2301.01234v1.pdf", "frette1996self", "arxiv-name")]
    assert res.unmatched == [("a-unknown.pdf", hint), ("b-2301.01234.pdf", hint),
                             ("z-other.pdf", hint)]
    assert calls == ["a-unknown.pdf"]  # not retried after the tool was found missing
    assert res.present == {"frette1996self"}


def test_unreadable_pdf_listed_with_reason(proj):
    _drop(proj, "scan.pdf")
    res = intake(proj, REFS, extract=_texts({"scan.pdf": ""}))
    assert res.unmatched == [
        ("scan.pdf", "no text layer (scanned or protected); rename it to <key>.pdf by hand")]


def test_missing_folder_is_empty_intake(tmp_path):
    p = Project(tmp_path, DemonConfig(toolkit_version="0.1.0"))
    assert intake(p, REFS) == Intake(renamed=[], unmatched=[], present=set())


def test_default_extractor_looked_up_at_call_time(proj, monkeypatch):
    _drop(proj, "x.pdf")
    monkeypatch.setattr(pdfs, "first_pages", lambda path: "doi:10.1103/PhysRevLett.77.107")
    res = intake(proj, REFS)
    assert res.renamed == [("x.pdf", "christensen1996tracer", "doi")]


# --- pdftotext ----------------------------------------------------------------

def test_first_pages_without_tool_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(pdfs.shutil, "which", lambda name: None)
    with pytest.raises(PdfToolMissing):
        pdfs.first_pages(tmp_path / "x.pdf")


def _minimal_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream
        + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext not installed")
def test_first_pages_real_pdf(tmp_path):
    good = tmp_path / "good.pdf"
    good.write_bytes(_minimal_pdf("doi:10.1234/abc"))
    assert pdfs.find_ids(pdfs.first_pages(good))[0] == ["10.1234/abc"]
    junk = tmp_path / "junk.pdf"
    junk.write_bytes(bytes(range(256)) * 8)
    assert pdfs.first_pages(junk) == ""


# --- fix round 1: comments, errata, fuzzy edges, rename errors ---------------

FRAMED = "reads like a comment, reply or erratum on christensen1996tracer"
COMMENT = (f"Comment on “{TRACER}”\nA. Critic\nWe argue that the analysis in "
           "the paper is incomplete.")


@pytest.mark.parametrize("framing", ["Comment on", "Reply to the", "Response to",
                                     "Erratum:", "CORRIGENDUM", "Addendum to"])
def test_comment_heading_with_title_not_renamed(proj, framing):
    _drop(proj, "c.pdf")
    text = f"{framing} “{TRACER}”\nA. Critic\nSome words."
    res = intake(proj, REFS, extract=_texts({"c.pdf": text}))
    assert res.renamed == []
    assert res.unmatched == [("c.pdf", FRAMED)]
    assert _names(proj) == ["c.pdf"]


def test_comment_heading_with_cited_known_doi_not_renamed(proj):
    _drop(proj, "c.pdf")
    text = COMMENT + "\n[1] K. Christensen et al., doi:10.1103/PhysRevLett.77.107"
    res = intake(proj, REFS, extract=_texts({"c.pdf": text}))
    assert res.renamed == []
    assert res.unmatched == [("c.pdf", FRAMED)]


def test_comment_heading_with_cited_doi_first_not_renamed(proj):
    _drop(proj, "c.pdf")
    text = "doi:10.1103/PhysRevLett.77.107\n" + COMMENT
    res = intake(proj, REFS, extract=_texts({"c.pdf": text}))
    assert res.renamed == []
    assert res.unmatched == [("c.pdf", FRAMED)]


def test_reply_paper_with_its_own_entry_matches(proj):
    reply = "Reply to the comment on " + TRACER
    refs = {**REFS, "christensen1997reply": _ref(reply, doi="10.1103/x.2", year=1997)}
    _drop(proj, "r.pdf")
    res = intake(proj, refs, extract=_texts({"r.pdf": reply + "\nK. Christensen"}))
    assert res.renamed == [("r.pdf", "christensen1997reply", "title")]


@pytest.mark.parametrize("framing", ["Comment:", "Comments on", "Reply:", "Replies to",
                                     "Reply by the authors to"])
def test_framing_word_without_preposition_not_renamed(proj, framing):
    _drop(proj, "c.pdf")
    text = f"{framing} {TRACER}\nA. Critic\nSome words."
    res = intake(proj, REFS, extract=_texts({"c.pdf": text}))
    assert res.renamed == []
    assert res.unmatched == [("c.pdf", FRAMED)]


def test_reply_with_own_entry_citing_original_doi_left_alone(proj):
    # Fail-safe: the cited original's DOI is the only known ID and its title is
    # framed, so the reply is listed rather than renamed (to either key).
    reply = "Reply to the comment on " + TRACER
    refs = {**REFS, "christensen1997reply": _ref(reply, doi="10.1103/x.2", year=1997)}
    _drop(proj, "r.pdf")
    text = reply + "\nK. Christensen\n[1] doi:10.1103/PhysRevLett.77.107"
    res = intake(proj, refs, extract=_texts({"r.pdf": text}))
    assert res.renamed == []
    assert res.unmatched == [("r.pdf", FRAMED)]
    assert _names(proj) == ["r.pdf"]


def test_title_beyond_first_80_words_does_not_match():
    assert not pdfs.title_in(TRACER, f"{' '.join(['word'] * 80)} {TRACER}")
    assert pdfs.title_in(TRACER, f"{' '.join(['word'] * 60)} {TRACER}")


def test_fuzzy_title_needs_exact_first_and_last_words():
    assert pdfs.title_in(TRACER, "Tracer dispersion in a self organised critical system")
    assert not pdfs.title_in(TRACER, "Tracers dispersion in a self-organized critical system")
    assert not pdfs.title_in(TRACER, "Tracer dispersion in a self-organized critical systems")


def test_doi_trailing_brackets_and_quotes_stripped():
    text = "[doi:10.1103/PhysRevLett.77.107] {10.1234/abc} '10.1234/xyz': 10.1234/q]."
    assert pdfs.find_ids(text)[0] == ["10.1103/physrevlett.77.107", "10.1234/abc",
                                      "10.1234/xyz", "10.1234/q"]


def test_rename_error_listed_not_raised(proj, monkeypatch):
    _drop(proj, "2301.01234.pdf")

    def refuse(self, target):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(Path, "rename", refuse)
    res = intake(proj, REFS, extract=_texts({}))
    assert res.renamed == []
    assert res.unmatched == [
        ("2301.01234.pdf", "cannot rename to frette1996self.pdf: Permission denied")]
    assert res.present == set()
