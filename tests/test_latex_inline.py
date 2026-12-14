import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from maxwells_demon.latex.common import Problem
from maxwells_demon.latex.inline import Refs, convert_inline
from maxwells_demon.latex.text import UNICODE, escape_code, escape_text, escape_url


def C(s, line=1):
    problems: list[Problem] = []
    refs = Refs()
    out = convert_inline(s, "main.md", line, problems, refs)
    return out, problems, refs


@pytest.mark.parametrize("src, out", [
    ("5% of A&B #1 {x} ~ ^ a\\\\b",
     "5\\% of A\\&B \\#1 \\{x\\} \\textasciitilde{} \\textasciicircum{} a\\textbackslash{}b"),
    ("snake_case a_b_c", "snake\\_case a\\_b\\_c"),
    ("*em* _em_ **bold** ***both***",
     "\\emph{em} \\emph{em} \\textbf{bold} \\textbf{\\emph{both}}"),
    ("`x_1 & y`", "\\texttt{x\\_1 \\& y}"),
    ("$x_1 + \\alpha$ [C-0001] here", "$x_1 + \\alpha$ here"),
    ("costs \\$5", "costs \\$5"),
    ("[link](https://e.org/a%20b#s)", "\\href{https://e.org/a\\%20b\\#s}{link}"),
    ("<https://e.org/x>", "\\url{https://e.org/x}"),
    ("see [@smith2020; @doe2021]", "see \\cite{smith2020,doe2021}"),
    ("[@smith2020, p. 3]", "\\cite[p.~3]{smith2020}"),
    ("@eq:energy, @fig:x and @tab:t.",
     "\\eqref{eq:energy}, Figure~\\ref{fig:x} and Table~\\ref{tab:t}."),
    ("a  \nb", "a\\\\\nb"),
    ("a\\\nb", "a\\\\\nb"),
    ("café ± 0.1 µm, 5 °C, 2 \u212b, a–b—c, ‘q’ “qq” … ≈ ≤ ≥ α Ω",
     "café \\ensuremath{\\pm} 0.1 \\textmu{}m, 5 \\textdegree{}C, 2 \\AA{}, a--b---c,"
     " `q' ``qq'' \\ldots{} \\ensuremath{\\approx} \\ensuremath{\\leq} \\ensuremath{\\geq}"
     " $\\alpha$ $\\Omega$"),
])
def test_conversions(src, out):
    got, problems, _ = C(src)
    assert problems == []
    assert got == out


def test_refs_and_cites_recorded():
    _, _, refs = C("see [@smith2020; @doe2021]")
    assert refs.cites == [("smith2020", "main.md", 1), ("doe2021", "main.md", 1)]
    _, _, refs = C("@eq:energy, @fig:x and @tab:t.", line=7)
    assert refs.refs[0] == ("eq:energy", "main.md", 7)


@pytest.mark.parametrize("src, out", [
    ("mail a@b.org or @ alone", "mail a@b.org or @ alone"),
    ("[sic] and 5 * 3", "[sic] and 5 * 3"),
    ("50%", "50\\%"),
    ("x = 1.234 [C-0001], so y", "x = 1.234, so y"),
])
def test_prose_that_looks_like_syntax(src, out):
    got, problems, _ = C(src)
    assert problems == []
    assert got == out


@pytest.mark.parametrize("src, needle", [
    ("$x", "unclosed $"),
    ("$5 and $10", "unmatched $"),
    ("$\\alpha [C-0001]$", "claim tag inside maths"),
    ("$§$", "non-ASCII"),
    ("[see @smith2020]", "citation"),
    ("[@a2020; @b2021, p. 3]", "locator"),
    ("as @smith2020 shows", "[@key]"),
    ("x<span>2</span>", "HTML"),
    ("x<sub>2", "unclosed <sub>"),
    ("note[^1]", "footnote"),
    ("t {#sec:x}", "label"),
    ("an ![a](b.png) image", "own line"),
    ("$$x$$ inline", "display"),
    ("*open", "unclosed"),
    ("__x__", "emphasis"),
    ("§", "U+00A7"),
    ("ο", "U+03BF"),
])
def test_inline_errors(src, needle):
    _, problems, _ = C(src)
    assert len(problems) == 1, problems
    assert needle.lower() in problems[0].message.lower()
    assert problems[0].line == 1 and problems[0].file == "main.md"


def test_error_line_numbers():
    _, problems, _ = C("a\nb $x", line=10)
    assert [p.line for p in problems] == [11]


def test_image_with_text_or_two_images_is_an_error():
    # The block pass leaves these as paragraph text; only the inline pass rejects them.
    for src in ("![a](figures/a.pdf) ![b](figures/b.pdf)", "text ![a](figures/a.pdf){#fig:a}"):
        _, problems, _ = C(src)
        assert problems and all("own line" in p.message for p in problems)


@pytest.mark.parametrize("src", [
    "a [@smith2020;\n@doe2021] b\nc",
    "[@smith2020,\np. 3] and\n*em\nem* $x\n+ y$ `co\nde`",
    "[@smith2020, eq. $a\nb$ and\n`c\nd`] z",
    "[li\nnk](https://e.org) x<b\nr> end",
    "plain\n\n  indented [C-0001]\nlast",
])
def test_output_lines_map_onto_input_lines(src):
    got, _, _ = C(src)
    assert got.count("\n") == src.count("\n")


def test_multiline_cite_and_locator():
    # The `%` padding goes before the command: the space after `]` survives and no
    # blank line (paragraph break) appears.
    got, problems, refs = C("a [@smith2020;\n@doe2021] b")
    assert problems == [] and got == "a %\n\\cite{smith2020,doe2021} b"
    assert refs.cites == [("smith2020", "main.md", 1), ("doe2021", "main.md", 2)]
    got, _, _ = C("x [@smith2020;\n@doe2021]\nnext")
    assert got == "x %\n\\cite{smith2020,doe2021}\nnext"
    got, problems, _ = C("[@smith2020, pp.\n3-4]")
    assert problems == [] and got == "%\n\\cite[pp.~3-4]{smith2020}"


def test_locator_keeps_maths_and_code_and_braces_a_bracket():
    got, problems, _ = C("[@smith2020, eq. $a b$ and `c d`]")
    assert problems == []
    assert got == "\\cite[eq.~$a b$~and~\\texttt{c d}]{smith2020}"
    got, problems, _ = C("[@smith2020, see [1]]")
    assert problems == [] and got == "\\cite[{see~[1]}]{smith2020}"
    got, _, _ = C("[@smith2020, eq. $a\nb$]")
    assert got == "\\cite[eq.~$a\nb$]{smith2020}"


def test_hard_break_before_bracket_or_star_is_shielded():
    assert C("a  \n[sic] b")[0] == "a\\\\{}\n[sic] b"
    assert C("a\\\n  \\* b")[0] == "a\\\\{}\n  * b"
    assert C("a  \nb")[0] == "a\\\\\nb"


def test_star_in_url_does_not_close_emphasis():
    got, problems, _ = C("*see <https://e.org/a*b>*")
    assert problems == [] and got == "\\emph{see \\url{https://e.org/a*b}}"
    got, problems, _ = C("*see [x](https://e.org/a*b)*")
    assert problems == [] and got == "\\emph{see \\href{https://e.org/a*b}{x}}"


@pytest.mark.parametrize("src, needle", [
    ("[t](https://e.org/a{b)", "URL"),
    ("<https://e.org/a}b>", "URL"),
    ("<https://e.org/caf\u00e9>", "URL"),
    ("x = 1.2 \\[C-0001]", "escaped"),
    ("costs 5 $", "unclosed $"),
])
def test_fix_round_errors(src, needle):
    got, problems, _ = C(src)
    assert len(problems) == 1 and needle.lower() in problems[0].message.lower(), problems
    assert "C-0001" not in got


def test_shared_grammars():
    from maxwells_demon.checks.paper_numbers import TAG_STRIP
    from maxwells_demon.literature.citations import _KEY, KEY_GRAMMAR
    assert _KEY.pattern == r"(?<![A-Za-z0-9_])@([a-z][a-z0-9]*\d{4}[a-z0-9]*)"
    assert KEY_GRAMMAR in _KEY.pattern
    assert TAG_STRIP.pattern == r"[ \t]*\[C-\d{4,}\]"


def test_nested_emphasis_and_link_text():
    got, problems, _ = C("**a *b* c** and [*x* $y$](https://e.org)")
    assert problems == []
    assert got == "\\textbf{a \\emph{b} c} and \\href{https://e.org}{\\emph{x} $y$}"


def test_claim_tag_in_code_is_removed():
    got, problems, _ = C("`x [C-0001]` y")
    assert problems == [] and got == "\\texttt{x} y"


def test_more_errors():
    for src, needle in [("[a](https://e.org \"t\")", "url"), ("****x****", "4 or more"),
                        ("[@smith2020, see @doe2021]", "locator"), ("a\x01b", "U+0001"),
                        ("`é ±`", "U+00B1")]:
        _, problems, _ = C(src)
        assert len(problems) == 1 and needle.lower() in problems[0].message.lower(), (src, problems)


def test_text_helpers():
    problems: list[Problem] = []
    assert escape_text("é\n", "f.md", 4, problems) == "é\n" and problems == []
    escape_text("é\n§", "f.md", 4, problems)
    assert [p.line for p in problems] == [5] and "U+00A7" in problems[0].message
    assert escape_code("a\\b ~", "f.md", 1, []) == "a\\textbackslash{}b \\textasciitilde{}"
    assert escape_url("a%b#c\\d") == "a\\%b\\#c\\\\d"
    assert UNICODE["ε"] == "$\\varepsilon$" and UNICODE["ϕ"] == "$\\phi$"
    assert "ο" not in UNICODE and "Α" not in UNICODE and "\u00c5" not in UNICODE


_TOKENS = ["a", "b", "x", "1", "2", "+", "-", "=", "(", ")", "[", "]", "{", "}", "^", "_",
           ",", ".", "\\alpha", "\\frac{a}{b}", "\\\\", "\\$", "\\%", "\\&", "\\sum_{i}",
           "\\mathrm{d}", "'", "|"]


@settings(max_examples=200)
@given(st.lists(st.sampled_from(_TOKENS), min_size=1).map("".join))
def test_inline_math_property(m):
    assume(not m[0].isspace() and not m[-1].isspace())
    got, problems, _ = C(f"Let ${m}$ hold.")
    assert f"${m}$" in got
    assert problems == []


@pytest.mark.parametrize("src", [
    "\\(a+b\\)", "\\(\\gamma\\)", "see \\cite{foo}", "Figure \\ref{fig:a}", "\\[x\\]",
    "*a \\emph{b}*",
])
def test_latex_in_prose_is_a_problem(src):
    _, problems, _ = C("x\n" + src)
    assert problems and all(p.line == 2 and "LaTeX" in p.message for p in problems)


@pytest.mark.parametrize("src, out", [
    ("a \\* b \\_ c \\# d \\\\ e", "a * b \\_ c \\# d \\textbackslash{} e"),
    ("`\\cite{x}` and $\\gamma$", "\\texttt{\\textbackslash{}cite\\{x\\}} and $\\gamma$"),
])
def test_markdown_escapes_code_and_maths_keep_backslashes(src, out):
    got, problems, _ = C(src)
    assert problems == [] and got == out


def test_escaped_claim_tag_keeps_its_own_problem():
    _, problems, _ = C("a \\[C-0001] b")
    assert [p.message for p in problems] == ["a claim tag cannot be escaped"]


# --- common Markdown that converts instead of reporting -------------------------------

@pytest.mark.parametrize("src, out", [
    ("H<sub>2</sub>O", "H\\textsubscript{2}O"),
    ("x<sup>2</sup> and <SUP>*n*</SUP>", "x\\textsuperscript{2} and \\textsuperscript{\\emph{n}}"),
    ("$x<sub>i</sub> + y<sup>2</sup>$", "$x_{i} + y^{2}$"),
    ("a<br>b", "a\\\\{}b"),
    ("a<br/>b<br />c", "a\\\\{}b\\\\{}c"),
    ("α ≤ β ≥ γ ≠ δ ≈ ε", "$\\alpha$ \\ensuremath{\\leq} $\\beta$ \\ensuremath{\\geq} "
     "$\\gamma$ \\ensuremath{\\neq} $\\delta$ \\ensuremath{\\approx} $\\varepsilon$"),
    ("2 × 3 ± 1 − 4 → ∞", "2 \\ensuremath{\\times} 3 \\ensuremath{\\pm} 1 "
     "\\ensuremath{-} 4 \\ensuremath{\\rightarrow} \\ensuremath{\\infty}"),
    ("a·b 5° 3 µm", "a\\ensuremath{\\cdot}b 5\\textdegree{} 3 \\textmu{}m"),
    ("1–2 and 1—2", "1--2 and 1---2"),
    ("a\u00a0b", "a~b"),
])
def test_common_markup_converts(src, out):
    got, problems, _ = C(src)
    assert problems == []
    assert got == out


def test_br_in_table_cell_is_a_space():
    problems: list[Problem] = []
    assert convert_inline("a<br>b", "m.md", 1, problems, Refs(), cell=True) == "a b"
    assert problems == []


def test_other_inline_html_still_reports():
    _, problems, _ = C("a <span>b</span>")
    assert [p.message for p in problems] == ["inline HTML is not supported"]


def test_converted_latex_is_checked_without_compiling():
    """Compiles nothing: the produced LaTeX of a whole document holds the converted forms."""
    from maxwells_demon.latex.document import convert
    draft = convert({"main.md": "# T\n\nH<sub>2</sub>O at 5° ≠ 4 µm<br>next\n\n---\n\n"
                                "| a<br>b | c |\n|---|---|\n| α | x<sup>2</sup> |\n\n"
                                "$$E<sub>0</sub>$$\n"}, {}, False, False)
    assert draft.problems == []
    tex = draft.files["main.tex"] if "main.tex" in draft.files else "".join(draft.files.values())
    for needle in ("H\\textsubscript{2}O", "5\\textdegree{}", "\\ensuremath{\\neq}",
                   "\\textmu{}m\\\\{}next", "a b & c", "$\\alpha$ & x\\textsuperscript{2}",
                   "E_{0}"):
        assert needle in tex, needle
    assert "---" not in tex.replace("--- ", "")


@pytest.mark.parametrize("src, out", [
    ("$x_i + α$", "$x_i + \\alpha $"),
    ("$αx ≤ β$", "$\\alpha x \\leq  \\beta $"),
    ("$a ± b × c − d$", "$a \\pm  b \\times  c - d$"),
    ("$5° µ$", "$5^\\circ  \\mu $"),
])
def test_unicode_symbols_in_maths(src, out):
    got, problems, _ = C(src)
    assert problems == []
    assert got == out


def test_unicode_symbols_in_display_maths_and_unknown_still_errors():
    from maxwells_demon.latex.document import convert
    draft = convert({"main.md": "# T\n\nIn maths $x_i + α$ ok.\n\n$$a ≤ b$$\n"}, {}, False, False)
    assert draft.problems == []
    assert "\\leq" in "".join(draft.files.values())
    _, problems, _ = C("$§$")
    assert "non-ASCII" in problems[0].message
