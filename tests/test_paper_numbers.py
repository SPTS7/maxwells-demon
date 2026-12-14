"""Numbers in Markdown manuscripts: untagged-number warnings, `untagged_ok`, tag
stripping and the quote map (consumed by export)."""
import pytest
from hypothesis import assume, given, settings, strategies as st
from paperkit import make_paper

from maxwells_demon.checks import run_checks
from maxwells_demon.checks.numbers import TAG
from maxwells_demon.checks.paper_numbers import Quote, mask, quotes, strip_tags, untagged
from maxwells_demon.papers import ManuscriptFile


def _untagged(project):
    return [f for f in run_checks(project, fast=True) if f.rule == "untagged-number"]


def _nums(text, ok=()):
    return [n for _, n in untagged(text, list(ok))]


# --- what needs a tag ------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("x is 0.5 here", ["0.5"]),
    ("a rate of 1e-3 per step", ["1e-3"]),
    ("a rate of 2.5E+4 per step", ["2.5E+4"]),
    ("a rate of 1.2 × 10^-3 per step", ["1.2e-3"]),
    ("we find 3 ± 1 events", ["3"]),
    ("we find 3 +/- 1 events", ["3"]),
    ("an efficiency of 50% overall", ["50"]),
    ("an efficiency of 12.5 % overall", ["12.5"]),
    ("a shift of -0.25 units", ["-0.25"]),
    ("range 0.7-0.8 seen", ["0.7", "0.8"]),
    ("x is 0.731 ± 0.002 here", ["0.731"]),  # the uncertainty belongs to the value
    ("a p of .05 here", [".05"]),
    ("a total of 1,234.5 counts", ["1,234.5"]),
    ("a total of 12,34.5 counts", []),  # never a partial `34.5`
])
def test_forms_that_need_a_tag(text, expected):
    assert _nums(text) == expected


def test_integers_years_and_sections_not_reported():
    text = "In 2026 we ran 12 samples (Section 3), with L = 64 and N=1000 sites.\n"
    assert untagged(text, []) == []


@pytest.mark.parametrize("text", [
    "see version 1.2.3 of the code",
    "see Section 3.2 for details",
    "as in Fig. 2.1 and Eq. (4.5)",
    "the v1.5 release",
])
def test_versions_and_cross_references_not_reported(text):
    assert untagged(text, []) == []


def test_tagged_number_and_its_uncertainty_not_reported():
    text = ("x = 0.731 ± 0.002 [C-0001] and y = **5.04** [C-0002], "
            "z = 1.2e-3 GeV [C-0003], w = 12.5% [C-0004]\n")
    assert untagged(text, []) == []


def test_tag_not_attached_to_a_number_leaves_the_number_reported():
    # the numbers rule warns about the unchecked tag; this one still sees the value
    assert _nums("0.5 as shown in Table 2 [C-0001]") == ["0.5"]


@pytest.mark.parametrize("text", [
    "```python\nx = 0.5\n```\n",
    "~~~\ny = 1e-3\n~~~\n",
    "set `alpha = 0.5` in the config\n",
    "<!-- draft: 0.5 maybe -->\n",
    "<!--\nmulti 0.25\nline -->\n",
    "![a](figures/fig0.5.png)\n",
    "[the code](https://example.org/v1.2/x)\n",
    "see https://arxiv.org/abs/2101.00001v2 for it\n",
])
def test_masked_regions_not_reported(text):
    assert untagged(text, []) == []


def test_front_matter_masked():
    text = "---\nalpha: 0.5\nbeta: 1e-3\n---\nx is 0.25\n"
    assert untagged(text, []) == [(5, "0.25")]
    m = mask(text)
    assert len(m) == len(text) and m.count("\n") == text.count("\n")
    assert "0.5" not in m and "0.25" in m
    # only a leading block; a later `---` pair is a thematic break, not front matter
    assert _nums("x\n---\ny 0.5\n---\n") == ["0.5"]


def test_thousands_separator_matches_untagged_ok():
    assert _nums("a total of 1,234.5 counts", [1234.5]) == []


def test_crlf_line_numbers():
    text = "# Title\r\n\r\nx is 0.5\r\nand 1e-3\r\n"
    assert untagged(text, []) == [(3, "0.5"), (4, "1e-3")]


def test_untagged_ok_matches_numerically():
    text = "beta = 0.50, step 0.001, other 0.25\n"
    assert _nums(text, [0.5, "1e-3"]) == ["0.25"]
    assert _nums("a 50% cut", [50]) == []
    assert _nums("x 0.5", ["not a number"]) == ["0.5"]  # unreadable entries are ignored


# --- the rule --------------------------------------------------------------------

def test_untagged_decimal_reported_once_per_file(project):
    make_paper(project, files={
        "manuscript/main.md": "# T\n\nx is 0.5 and y is 1e-3.\n\nz = 2.5%\n",
        "manuscript/appendix/a.md": "w = 0.75\n",
        "manuscript/clean.md": "N = 64 sites in 2026.\n",
    })
    found = {f.path: f for f in _untagged(project)}
    assert set(found) == {"papers/paper-a/manuscript/main.md",
                          "papers/paper-a/manuscript/appendix/a.md"}
    main = found["papers/paper-a/manuscript/main.md"]
    assert main.level == "warning"
    assert main.message == (
        "3 untagged numbers: line 3 (0.5), line 3 (1e-3), line 5 (2.5) — tag them "
        "[C-nnnn] or list parameters under untagged_ok in paper.yaml\n"
        "  by section: T 3")


def test_more_than_eight_are_summarised(project):
    body = "".join(f"x{i} = 0.{i + 1}\n" for i in range(11))
    make_paper(project, files={"manuscript/main.md": body})
    [f] = _untagged(project)
    assert f.message.startswith("11 untagged numbers: line 1 (0.1), ")
    assert "line 8 (0.8), … and 3 more — tag them" in f.message
    assert "line 9 " not in f.message


def test_untagged_ok_in_paper_yaml(project):
    make_paper(project, files={"manuscript/main.md": "beta = 0.50, step 0.001\n"},
               untagged_ok=[0.5, "1e-3"])
    assert _untagged(project) == []


def test_crlf_and_empty_manuscript(project):
    make_paper(project, files={"manuscript/main.md": "",
                               "manuscript/b.md": "# T\r\n\r\nx is 0.5\r\n"})
    [f] = _untagged(project)
    assert f.path == "papers/paper-a/manuscript/b.md"
    assert "line 3 (0.5)" in f.message


def test_unparseable_untagged_ok_is_a_schema_warning(project):
    make_paper(project, untagged_ok=[0.5, "1e-3", "beta", "nan"])
    found = [f for f in run_checks(project, fast=True) if f.rule == "paper-schema"]
    msgs = [f.message for f in found if f.level == "warning"]
    assert any("'beta'" in m and "untagged_ok" in m for m in msgs)
    assert any("'nan'" in m for m in msgs)
    assert not any("0.5" in m or "1e-3" in m for m in msgs)


def test_dropped_and_broken_papers_skipped(project):
    make_paper(project, "gone", status="dropped", files={"manuscript/main.md": "0.5\n"})
    d = project.root / "papers" / "broken" / "manuscript"
    d.mkdir(parents=True)
    (d / "main.md").write_text("0.5\n", encoding="utf-8")
    (d.parent / "paper.yaml").write_text("slug: [\n", encoding="utf-8")
    assert _untagged(project) == []


def test_non_utf8_and_non_md_files_ignored(project):
    make_paper(project, files={"manuscript/main.md": "# T\n"})
    m = project.root / "papers" / "paper-a" / "manuscript"
    (m / "latin.md").write_bytes("caf\xe9 0.5\n".encode("latin-1"))
    (m / "notes.tex").write_text("x = 0.5\n", encoding="utf-8")
    (m / "fig.pdf").write_bytes(b"%PDF-1.4\x00\xff 0.5")
    assert _untagged(project) == []
    # the untagged rule cannot read latin.md, so paper-schema says so (an error)
    schema = [f for f in run_checks(project, fast=True) if f.rule == "paper-schema"]
    assert [(f.level, f.path) for f in schema if "UTF-8" in f.message] == [
        ("error", "papers/paper-a/manuscript/latin.md")]


# --- quotes and strip_tags (consumed by export) ----------------------------------

def test_quotes_one_per_number_tag():
    f = ManuscriptFile(path=None, rel="papers/p/manuscript/main.md",
                       text="# T\n\nx = 0.731 ± 0.002 [C-0001]\nas shown below [C-0002]\n"
                            "y = 5.0 cm^-1 [C-0003]\n")
    assert quotes(f) == [Quote(3, "0.731", "C-0001"), Quote(5, "5.0", "C-0003")]


def test_strip_tags_examples():
    assert strip_tags("x = 0.5 [C-0001], y\r\n") == "x = 0.5, y\r\n"
    assert strip_tags("a\t[C-12345] b") == "a b"
    assert strip_tags("[C-01] [D-0001]") == "[C-01] [D-0001]"


_TEXT = st.text(alphabet=st.characters(codec="utf-8") | st.sampled_from(
    list("[]C-0123 \t\r\n")), max_size=200)


@settings(deadline=None)
@given(_TEXT)
def test_strip_tags_without_tags_is_identity(t):
    assume(not TAG.search(t))
    assert strip_tags(t) == t


@settings(deadline=None)
@given(_TEXT, st.lists(st.tuples(st.integers(0, 200), st.integers(0, 99999)), max_size=5))
def test_strip_tags_removes_inserted_tags_only(t, inserts):
    assume(not TAG.search(t))
    # a tag is inserted with one leading space, after a character that is not blank
    # (strip_tags also removes blanks before a tag, which the original would lose)
    offsets = sorted({min(o, len(t)) for o, _ in inserts}, reverse=True)
    offsets = [o for o in offsets if o > 0 and t[o - 1] not in " \t"]
    s = t
    for o, (_, n) in zip(offsets, inserts):
        s = s[:o] + f" [C-{n:04d}]" + s[o:]
    assert strip_tags(s) == t


@settings(deadline=None)
@given(_TEXT | st.text(alphabet=st.sampled_from(list("`~<!->()[]h:/ps\n0.5")), max_size=200))
def test_mask_preserves_length_and_newlines(t):
    m = mask(t)
    assert len(m) == len(t)
    assert [i for i, c in enumerate(m) if c == "\n"] == [i for i, c in enumerate(t) if c == "\n"]
    assert all(a == b or a == " " for a, b in zip(m, t))
    untagged(t, [])  # never raises


def test_thousands_separator_in_tagged_quote_not_untagged():
    assert untagged("total 1,234.0 [C-0001]\n", []) == []


# --- F-06: numbers spelled in words ---------------------------------------------

from maxwells_demon.checks.paper_numbers import spelled_numbers  # noqa: E402


def _words(text):
    return [p for _, p in spelled_numbers(text)]


@pytest.mark.parametrize("text, phrase", [
    ("an error of seven thousandths here", "seven thousandths"),
    ("about twenty-five percent of runs", "twenty-five percent"),
    ("roughly three per cent", "three per cent"),
    ("one tenth of the span", "one tenth"),
    ("a spread of two hundredths", "two hundredths"),
])
def test_f06_spelled_fraction_flagged(text, phrase):
    assert _words(text) == [phrase]


@pytest.mark.parametrize("text, phrase", [
    ("a value of zero point zero seven here", "zero point zero seven"),
    ("beta is one point five", "one point five"),
])
def test_f06_spelled_decimal_flagged(text, phrase):
    assert _words(text) == [phrase]


def test_f06_plus_or_minus_words_flagged(project):
    text = "the slope is 3 plus or minus seven thousandths overall\n"
    assert _words(text) == ["plus or minus seven thousandths"]
    assert _words("a shift, plus or minus two, was seen") == ["plus or minus two"]
    make_paper(project, files={"manuscript/main.md": "x\n\n" + text})
    found = [f for f in _untagged(project) if "in words" in f.message]
    assert len(found) == 1
    assert found[0].level == "warning"
    assert found[0].message == ('line 3: "plus or minus seven thousandths" is a number in '
                                "words; write it as digits and tag it [C-nnnn], or "
                                "rephrase without a value")


@pytest.mark.parametrize("text", [
    "one of the two lattices", "the second point", "three seeds", "a hundred runs",
    "point of view", "the first percentile", "one-to-one", "a tenth run",
    "`seven percent` in code", "<!-- two tenths -->", "see https://x.org/five-percent",
])
def test_f06_no_false_positives(text):
    assert _words(text) == []


# --- section numbering and reference brackets (A-12) -------------------------------

@pytest.mark.parametrize("text, expected", [
    ("### 9.8 Results\n", []),
    ("# 1. Intro\n", []),
    ("## 3.2.1 Setup\n", []),
    ("## A. Appendix\n", []),
    ("## A.1 Extra\n", []),
    ("## 3.2 Rates of 0.5 here\n", ["0.5"]),  # other numbers in a heading still count
    ("## The 0.5 case\n", ["0.5"]),
    ("text 9.8 here\n", ["9.8"]),  # not a heading
])
def test_heading_numbering_skipped(text, expected):
    assert _nums(text) == expected


def test_citation_bracket_contents_skipped():
    assert _nums("as shown [@smith2020; @lee1.5] elsewhere 0.5\n") == ["0.5"]


def test_legacy_bracket_contents_skipped_only_with_pattern():
    text = "see [L 2.65] and 0.5\n"
    assert _nums(text) == ["2.65", "0.5"]
    assert [n for _, n in untagged(text, [], legacy=r"\[L ([\d.]+)\]")] == ["0.5"]


# --- `demon check --full` and the per-section count (A-08) ---------------------------

def _check_cli(project, monkeypatch, *args):
    from typer.testing import CliRunner

    from maxwells_demon.cli import app
    monkeypatch.chdir(project.root)
    return CliRunner().invoke(app, ["check", "--fast", *args]).output


def _sectioned(project):
    body = ("# Methods\n\n" + "".join(f"a{i} = 0.{i + 1}\n" for i in range(4))
            + "\n## Results\n\n" + "".join(f"b{i} = 1.{i + 1}\n" for i in range(9)))
    make_paper(project, files={"manuscript/main.md": body})


def test_check_keeps_the_cap_and_counts_by_section(project, monkeypatch):
    _sectioned(project)
    out = _check_cli(project, monkeypatch)
    assert "… and 5 more" in out
    assert "by section: Results 9, Methods 4" in out
    assert "(1.9)" not in out


def test_check_full_lists_every_number(project, monkeypatch):
    _sectioned(project)
    out = _check_cli(project, monkeypatch, "--full")
    assert "… and" not in out
    assert "(1.9)" in out and "(0.4)" in out
    assert "by section: Results 9, Methods 4" in out


def test_numbers_before_any_heading_count_under_start(project, monkeypatch):
    make_paper(project, files={"manuscript/main.md": "x = 0.5\n"})
    assert "by section: (before first heading) 1" in _check_cli(project, monkeypatch)
