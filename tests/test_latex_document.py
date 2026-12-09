from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from maxwells_demon.latex import Draft, Problem, convert

DATA = Path(__file__).parent / "data" / "latex"
FIGURES = {"figures/decay.pdf": "decay"}


def _golden_sources():
    root = DATA / "manuscript"
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(root.rglob("*.md"))}


def _main(text, figures=None, has_bib=True, has_macros=False):
    draft = convert({"main.md": text}, figures or {}, has_bib, has_macros)
    assert draft.problems == [], draft.problems
    return draft.files["main.tex"]


def _problems(sources, figures=None, has_bib=True):
    return convert(sources, figures or {}, has_bib, False).problems


def test_golden():
    draft = convert(_golden_sources(), FIGURES, True, True)
    assert draft.problems == [], [str(p) for p in draft.problems]
    assert draft.warnings == [] and draft.unplaced == [] and draft.cited
    assert draft.files.keys() == {"main.tex", "sections/methods.tex"}
    for key, text in draft.files.items():
        assert text == (DATA / "expected" / key).read_text(encoding="utf-8"), key


def test_main_tex_minimal():
    assert _main("# T\n\ntext\n", has_bib=False) == (
        "\\documentclass{article}\n"
        "\\usepackage[T1]{fontenc}\n"
        "\\usepackage[utf8]{inputenc}\n"
        "\\usepackage{lmodern}\n"
        "\\usepackage{amsmath}\n"
        "\\usepackage{amssymb}\n"
        "\\usepackage{graphicx}\n"
        "\\usepackage{booktabs}\n"
        "\\usepackage{hyperref}\n"
        "\\graphicspath{{../}}\n"
        "\\title{T}\n"
        "\\author{}\n"
        "\\date{}\n"
        "\\begin{document}\n"
        "\\maketitle\n"
        "\n"
        "text\n"
        "\n"
        "\\end{document}\n")


def test_title_only_has_no_body():
    assert _main("# T\n").endswith("\\maketitle\n\n\\end{document}\n")


def test_macros_line_only_with_macros():
    assert "\\input{macros}" in _main("# T\n", has_macros=True)
    assert "\\input{macros}" not in _main("# T\n", has_macros=False)


def test_bibliography_only_when_cited():
    assert "\\bibliography" not in _main("# T\n\ntext\n")
    draft = convert({"main.md": "# T\n\nsee [@smith2020]\n"}, {}, True, False)
    assert draft.problems == [] and draft.cited
    assert draft.files["main.tex"].endswith(
        "\\bibliographystyle{unsrt}\n\\bibliography{references}\n\n\\end{document}\n")
    assert not convert({"main.md": "# T\n"}, {}, True, False).cited


def test_cite_without_bib_is_error():
    problems = _problems({"main.md": "# T\n\nx\nsee [@smith2020; @doe2021]\n"}, has_bib=False)
    assert len(problems) == 1
    assert problems[0].line == 4 and "references.bib" in problems[0].message


def test_abstract_environment():
    out = _main("# T\n\n## Abstract\n\nShort.\n\n## Intro\n\nx\n")
    assert "\\begin{abstract}\nShort.\n\\end{abstract}\n\n\\section{Intro}" in out


def test_abstract_only_in_main_md():
    draft = convert({"main.md": "# T\n\n!include s.md\n", "s.md": "## Abstract\n\nx\n"},
                    {}, True, False)
    assert draft.problems == []
    assert draft.files["s.tex"] == "\\section{Abstract}\n\nx\n"


def test_includes():
    draft = convert({"main.md": "# T\n\n!include a/b.md\n", "a/b.md": "## S\n\n!include a/c.md\n",
                     "a/c.md": "x\n"}, {}, True, False)
    assert draft.problems == []
    assert list(draft.files) == ["a/b.tex", "a/c.tex", "main.tex"]
    assert "\n\\input{a/b}\n" in draft.files["main.tex"]
    assert draft.files["a/b.tex"] == "\\section{S}\n\n\\input{a/c}\n"
    assert draft.files["a/c.tex"] == "x\n"


@pytest.mark.parametrize("sources, needle", [
    ({"main.md": "# T\n\n!include a.md\n"}, "missing"),
    ({"main.md": "# T\n\n!include a.md\n\n!include a.md\n", "a.md": "x\n"}, "twice"),
    ({"main.md": "# T\n\n!include a.md\n", "a.md": "!include b.md\n", "b.md": "!include a.md\n"},
     "cycle"),
    ({"main.md": "# T\n", "extra.md": "x\n"}, "nothing includes extra.md"),
    ({"main.md": "# T\n\n!include main.md\n"}, "main.md"),
    ({"main.md": "# T\n\n!include ../x.md\n"}, "include path"),
    ({"main.md": "# T\n\n!include a b.md\n"}, "include path"),
    ({"a.md": "x\n"}, "main.md"),
])
def test_include_errors(sources, needle):
    problems = _problems(sources)
    assert len(problems) == 1, problems
    assert needle in problems[0].message


def test_no_sources_gives_empty_draft():
    assert convert({}, FIGURES, False, False) == Draft({}, False, [], [], [])


@pytest.mark.parametrize("sources, line", [
    ({"main.md": "text\n"}, 1),
    ({"main.md": "# T\n\n# U\n"}, 3),
    ({"main.md": "text\n\n# T\n"}, 1),
    ({"main.md": "# T\n\n!include s.md\n", "s.md": "# U\n"}, 1),
])
def test_title_errors(sources, line):
    problems = _problems(sources)
    assert len(problems) == 1, problems
    assert problems[0].line == line and "#" in problems[0].message


def test_labels():
    problems = _problems({"main.md": "# T\n\n$$x$$ {#eq:a}\n\n$$y$$ {#eq:a}\n"})
    assert len(problems) == 1 and problems[0].line == 5 and "eq:a" in problems[0].message
    problems = _problems({"main.md": "# T\n\nsee @eq:nope\n"})
    assert len(problems) == 1 and problems[0].line == 3
    assert "no such label" in problems[0].message
    assert _problems({"main.md": "# T\n\n$$\\begin{align}\na \\label{eq:b}\n\\end{align}$$\n\n"
                                 "see @eq:b\n"}) == []
    assert _problems({"main.md": "# T\n\n```latex\n\\label{fig:raw}\n```\n\n@fig:raw\n"}) == []
    problems = _problems({"main.md": "# T\n\n| a |\n|---|\n\nTable: Cap {#fig:x}\n"})
    assert len(problems) == 1 and "tab:" in problems[0].message
    problems = _problems({"main.md": "# T\n\n$$\n\\label{tab:m}\n$$\n"})
    assert len(problems) == 1 and problems[0].line == 4 and "eq:" in problems[0].message


def test_duplicate_label_across_files_reported_in_document_order():
    sources = {"main.md": "# T\n\n!include z.md\n\n$$x$$ {#eq:a}\n", "z.md": "$$y$$ {#eq:a}\n"}
    (problem,) = _problems(sources)
    assert (problem.file, problem.line) == ("main.md", 5)


def test_figures():
    figures = {"figures/a.pdf": "a", "figures/b.pdf": "b"}
    draft = convert({"main.md": "# T\n\n![A caption](../figures/a.pdf){#fig:x}\n\n@fig:x\n"},
                    figures, True, False)
    assert draft.problems == [] and draft.warnings == [] and draft.unplaced == ["b"]
    assert ("\\begin{figure}\n\\centering\n\\includegraphics[width=\\linewidth]{figures/a.pdf}\n"
            "\\caption{A caption}\n\\label{fig:x}\n\\end{figure}") in draft.files["main.tex"]
    problems = _problems({"main.md": "# T\n\n![c](../figures/z.pdf)\n"}, figures)
    assert len(problems) == 1 and "paper.yaml" in problems[0].message
    problems = _problems({"main.md": "# T\n\n![c](../other/a.pdf)\n"}, figures)
    assert len(problems) == 1 and "not under figures/" in problems[0].message


def test_figure_without_caption_or_label():
    out = _main("# T\n\n![](../figures/a.pdf)\n", {"figures/a.pdf": "a"})
    assert ("\\begin{figure}\n\\centering\n\\includegraphics[width=\\linewidth]{figures/a.pdf}\n"
            "\\end{figure}") in out


def test_image_path_is_relative_to_its_file():
    sources = {"main.md": "# T\n\n!include s/f.md\n", "s/f.md": "![c](../../figures/a.pdf)\n"}
    draft = convert(sources, {"figures/a.pdf": "a"}, True, False)
    assert draft.problems == [] and draft.unplaced == []


def test_float_inside_list_is_error():
    problems = _problems({"main.md": "# T\n\n- ![c](../figures/a.pdf)\n"}, {"figures/a.pdf": "a"})
    assert len(problems) == 1 and "cannot be inside" in problems[0].message
    problems = _problems({"main.md": "# T\n\n## Abstract\n\n| a |\n|---|\n"})
    assert len(problems) == 1 and "abstract" in problems[0].message


def test_non_pdflatex_figure_warns():
    draft = convert({"main.md": "# T\n\n![s](../figures/s.svg)\n"}, {"figures/s.svg": "s"},
                    True, False)
    assert draft.problems == []
    assert len(draft.warnings) == 1 and ".svg" in draft.warnings[0].message


def test_display_forms():
    out = _main("# T\n\n$$\nE = mc^2\n$$\n\n$$\nF = ma\n$$ {#eq:f}\n\n"
                "$$\n\\begin{align}\na &= b \\label{eq:g}\n\\end{align}\n$$\n")
    assert "\\[\nE = mc^2\n\\]" in out
    assert "\\begin{equation}\\label{eq:f}\nF = ma\n\\end{equation}" in out
    assert "\n\\begin{align}\na &= b \\label{eq:g}\n\\end{align}\n" in out
    problems = _problems({"main.md": "# T\n\n$$\nx [C-0001]\n$$\n"})
    assert len(problems) == 1 and "claim tag inside maths" in problems[0].message
    problems = _problems({"main.md": "# T\n\n$$\n\u03b1\n$$\n"})
    assert len(problems) == 1 and "non-ASCII" in problems[0].message


@pytest.mark.parametrize("math", [
    "\\begin{equation}\nx\n\\end{equation}",
    "\\begin{align*}\na &= b\n\\end{align*}",
    "\\begin{alignat}{2}\na &= b\n\\end{alignat}",
    "\\begin{gather}\nx\n\\end{gather}",
    "\\begin{multline}\nx\n\\end{multline}",
    "\\begin{flalign}\nx\n\\end{flalign}",
])
def test_display_environment_copied_bare(math):
    out = _main("# T\n\n$$\n" + math + "\n$$\n")
    assert "\n\n" + math + "\n\n" in out and "\\[" not in out


@pytest.mark.parametrize("math", [
    "\\begin{pmatrix} a \\\\ b \\end{pmatrix}",
    "\\begin{aligned} a &= b \\end{aligned}",
    "\\begin{cases} 1 & x \\end{cases}",
    "\\begin{align} a \\end{gather}",
    "\\begin{align} a \\end{align} + \\begin{align} b \\end{align}",
])
def test_other_environments_wrapped_in_display_maths(math):
    assert "\\[" + math + "\\]" in _main("# T\n\n$$" + math + "$$\n")


def test_label_in_plain_display_maths_is_error():
    (problem,) = _problems({"main.md": "# T\n\n$$\nx \\label{eq:q}\n$$\n"})
    assert problem.line == 4 and "use {#eq:name}" in problem.message
    (problem,) = _problems({"main.md": "# T\n\n$$\nx \\label{eq:b}\n$$ {#eq:a}\n"})
    assert problem.line == 4 and "two labels" in problem.message


def test_labelled_float_needs_caption():
    (problem,) = _problems({"main.md": "# T\n\n![](../figures/a.pdf){#fig:a}\n"},
                           {"figures/a.pdf": "a"})
    assert problem.line == 3 and "a labelled figure needs a caption" in problem.message
    (problem,) = _problems({"main.md": "# T\n\n| a |\n|---|\n\nTable: {#tab:t}\n"})
    assert problem.line == 6 and "a labelled table needs a caption" in problem.message


def test_table_caption_problems_use_the_caption_line():
    (problem,) = _problems({"main.md": "# T\n\n| a |\n|---|\n| 1 |\nTable: *x\n"})
    assert problem.line == 6


@pytest.mark.parametrize("output", ["figures/a%.pdf", "figures/a#.pdf",
                                    "figures/a~.pdf", "figures/a^.pdf", "figures/a$.pdf",
                                    "figures/a{b}.pdf"])
def test_figure_path_latex_cannot_read(output):
    name = output[len("figures/"):]
    (problem,) = _problems({"main.md": f"# T\n\n![c](../figures/{name})\n"}, {output: "a"})
    assert "figure path has characters LaTeX cannot read" in problem.message


def test_lists_and_tables_render():
    assert ("\\begin{enumerate}\n\\setcounter{enumi}{2}\n\\item a\n\\item b\n\\end{enumerate}"
            in _main("# T\n\n3. a\n4. b\n"))
    out = _main("# T\n\n| a | b |\n|:--|--:|\n| 1 | x\\|y |\n\nTable: Cap {#tab:t}\n")
    assert ("\\begin{table}\n\\centering\n\\caption{Cap}\n\\label{tab:t}\n\\begin{tabular}{lr}\n"
            "\\toprule\na & b \\\\\n\\midrule\n1 & x|y \\\\\n\\bottomrule\n"
            "\\end{tabular}\n\\end{table}") in out


def test_list_items_and_quotes():
    out = _main("# T\n\n- [sic] a\n\n  more\n- b\n  1. c\n\n> q\n")
    assert ("\\begin{itemize}\n\\item {}[sic] a\n\nmore\n\\item b\n\n\\begin{enumerate}\n"
            "\\item c\n\\end{enumerate}\n\\end{itemize}\n\n\\begin{quote}\nq\n\\end{quote}") in out
    assert "\\setcounter{enumii}{4}" in _main("# T\n\n1. a\n\n   5. b\n")


def test_table_row_starting_with_bracket_is_shielded():
    out = _main("# T\n\n| [a] |\n|---|\n| [b] |\n")
    assert "\\toprule\n{}[a] \\\\\n\\midrule\n{}[b] \\\\\n" in out


def test_code_blocks():
    out = _main("# T\n\n```latex\n\\newcommand{\\x}{1}\n```\n\n```python\nx = 1  # a\n```\n")
    assert "\n\\newcommand{\\x}{1}\n\n\\begin{verbatim}\nx = 1  # a\n\\end{verbatim}\n" in out


def test_verbatim_end_is_error():
    problems = _problems({"main.md": "# T\n\n```python\n\\end{verbatim}\n```\n"})
    assert len(problems) == 1 and problems[0].line == 4 and "verbatim" in problems[0].message


def test_crlf_and_order_do_not_change_output():
    lf = convert(_golden_sources(), FIGURES, True, True)
    crlf_sources = {k: v.replace("\n", "\r\n") for k, v in reversed(_golden_sources().items())}
    crlf = convert(crlf_sources, FIGURES, True, True)
    assert crlf.problems == [] and crlf.files == lf.files
    assert list(crlf.files) == list(lf.files)


def test_problems_are_sorted_problem_objects():
    draft = convert({"main.md": "# T\n\n@eq:z\n\n@eq:y\n", "b.md": "x\n"}, {}, True, False)
    assert draft.problems == sorted(draft.problems) and len(draft.problems) == 3
    assert all(isinstance(p, Problem) for p in draft.problems)


# `\$` is left out: a `$` token could only be escaped here, and the display property is
# about maths copied between `$$` lines, which Task 2's inline property already covers.
_TOKENS = [t for t in ["a", "b", "x", "1", "2", "+", "-", "=", "(", ")", "[", "]", "{", "}", "^",
                       "_", ",", ".", "\\alpha", "\\frac{a}{b}", "\\\\", "\\$", "\\%", "\\&",
                       "\\sum_{i}", "\\mathrm{d}", "'", "|"] if "$" not in t]


@settings(max_examples=200)
@given(st.lists(st.sampled_from(_TOKENS), min_size=1).map("".join))
def test_display_math_property(m):
    out = _main("# T\n\n$$\n" + m + "\n$$\n")
    assert "\\[\n" + m + "\n\\]" in out
