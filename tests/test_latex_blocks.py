import pytest

from maxwells_demon.latex.blocks import (
    Code, Display, Heading, Image, Include, ListBlock, Paragraph, Quote, Table, parse_blocks,
)
from maxwells_demon.latex.common import Problem

P = parse_blocks


def _blocks(text):
    blocks, problems = P(text, "main.md")
    assert problems == []
    return blocks


def _problems(text):
    return P(text, "main.md")[1]


def test_problem_str():
    assert str(Problem("sections/a.md", 3, "bad")) == "sections/a.md:3: bad"


def test_headings():
    assert _blocks("# T\n\n## A\n### B\n#### C\n") == [
        Heading(1, 1, "T"), Heading(3, 2, "A"), Heading(4, 3, "B"), Heading(5, 4, "C")]
    problems = _problems("##### D\n")
    assert len(problems) == 1 and problems[0].line == 1 and "#####" in problems[0].message


def test_paragraph_keeps_lines():
    assert _blocks("a\nb  \nc\n\nd\n") == [Paragraph(1, "a\nb  \nc"), Paragraph(5, "d")]


def test_front_matter_and_comments_dropped():
    assert _blocks("---\ntitle: x\n---\n# T\n<!-- a\nb -->\ntext\n") == [
        Heading(4, 1, "T"), Paragraph(7, "text")]
    assert _blocks("`<!-- kept -->`\n") == [Paragraph(1, "`<!-- kept -->`")]


def test_nested_lists():
    blocks = _blocks("- a\n  - b\n    1. c\n- d\n\n  cont\n")
    inner = ListBlock(3, True, 1, ((Paragraph(3, "c"),),))
    middle = ListBlock(2, False, 1, ((Paragraph(2, "b"), inner),))
    assert blocks == [ListBlock(1, False, 1, (
        (Paragraph(1, "a"), middle),
        (Paragraph(4, "d"), Paragraph(6, "cont")),
    ))]


def test_ordered_start():
    (block,) = _blocks("3. a\n4. b\n")
    assert block.ordered and block.start == 3 and len(block.items) == 2


def test_list_depth_limit():
    text = "- a\n  - b\n    - c\n      - d\n        - e\n"
    problems = _problems(text)
    assert len(problems) == 1 and problems[0].line == 5 and "nest" in problems[0].message


def test_quote():
    assert _blocks("> a\n> b\n") == [Quote(1, (Paragraph(1, "a\nb"),))]


def test_fences():
    assert _blocks("```latex\n\\foo{1}\n```\n") == [Code(1, "latex", "\\foo{1}\n")]
    assert _blocks("~~~\nx\n~~~\n") == [Code(1, "", "x\n")]
    problems = _problems("```py\nx\n")
    assert len(problems) == 1 and problems[0].line == 1 and "unclosed" in problems[0].message


def test_display_math():
    assert _blocks("$$\nE = mc^2\n$$ {#eq:energy}\n") == [
        Display(1, "\nE = mc^2\n", "eq:energy")]
    assert _blocks("$$a$$\n") == [Display(1, "a", None)]
    assert _blocks("$$x$$ [C-0001] {#eq:a}\n") == [Display(1, "x", "eq:a")]
    problems = _problems("$$\nx\n")
    assert len(problems) == 1 and problems[0].line == 1 and "unclosed" in problems[0].message
    problems = _problems("$$x$$ {#sec:a}\n")
    assert len(problems) == 1 and "label" in problems[0].message
    problems = _problems("$$\\begin{align}a\\end{align}$$ {#eq:a}\n")
    assert len(problems) == 1 and "\\label" in problems[0].message


@pytest.mark.parametrize("text", [
    "$$\na\n\nb\n$$\n", "$$\\begin{align}\na\n   \nb\n\\end{align}$$\n"])
def test_blank_line_inside_display_maths(text):
    problems = _problems(text)
    assert [(p.line, p.message) for p in problems] == [(3, "blank line inside display maths")]


def test_image_line():
    assert _blocks("![A caption](../figures/x.pdf){#fig:x}\n") == [
        Image(1, "A caption", "../figures/x.pdf", "fig:x")]
    (image,) = _blocks("![A caption](../figures/x.pdf)\n")
    assert image.label is None


def test_table_with_caption():
    text = "| a | b |\n|:--|--:|\n| 1 | x\\|y |\n\nTable: Cap {#tab:t}\n"
    assert _blocks(text) == [Table(1, ("a", "b"), ("l", "r"), (("1", "x|y"),), "Cap", "tab:t", 5)]
    (table,) = _blocks("| a |\n|---|\n| 1 |\nTable: Cap\n")
    assert table.caption_line == 4
    (table,) = _blocks("| a | b |\n|:-:|---|\n")
    assert table.align == ("c", "l") and table.caption is None and table.label is None


def test_table_errors():
    problems = _problems("| a | b |\n|---|---|\n| 1 | 2 |\n| 3 |\n")
    assert len(problems) == 1 and problems[0].line == 4
    problems = _problems("Table: lone\n")
    assert len(problems) == 1 and problems[0].line == 1


def test_escaped_pipe_inside_table_cell_maths():
    problems = _problems("| a | b |\n|---|---|\n| $\\|v\\|$ | 1 |\n")
    assert len(problems) == 1 and problems[0].line == 3 and "\\Vert" in problems[0].message
    problems = _problems("| $\\|v\\|$ |\n|---|\n")
    assert len(problems) == 1 and problems[0].line == 1
    assert _blocks("| a | b |\n|---|---|\n| x\\|y $v$ | \\$ \\| `$` \\| |\n")[0].rows == (
        ("x|y $v$", "\\$ | `$` |"),)


def test_include():
    assert _blocks("!include sections/a.md\n") == [Include(1, "sections/a.md")]
    assert len(_problems("- !include a.md\n")) == 1


@pytest.mark.parametrize(("text", "line", "needle"), [
    ("a\n===\n", 2, "setext"),
    ("    code\n", 1, "indented"),
    ("\tx\n", 1, "tab"),
    ("<div>\nx\n</div>\n", 1, "HTML"),
    ("[^1]: n\n", 1, "footnote"),
    ("[a]: http://x\n", 1, "reference"),
])
def test_unsupported_blocks(text, line, needle):
    problems = _problems(text)
    assert len(problems) == 1
    assert problems[0].line == line and problems[0].file == "main.md"
    assert needle.lower() in problems[0].message.lower()


def test_crlf_same_as_lf():
    assert P("# T\r\n\r\ntext  \r\nmore\r\n", "main.md") == P("# T\n\ntext  \nmore\n", "main.md")


def test_two_images_on_a_line_are_not_one_image():
    blocks, _ = P("![a](x.pdf) and ![b](y.pdf)\n", "main.md")
    assert not any(isinstance(b, Image) for b in blocks)
    assert _blocks("![see [@a1999x] here](x.pdf){#fig:x}\n") == [
        Image(1, "see [@a1999x] here", "x.pdf", "fig:x")]


def test_front_matter_with_blank_or_heading_is_not_dropped():
    # the `---` lines are rules now, but what lies between them is kept as content
    blocks, _ = P("---\n# Title\n---\ntext\n", "main.md")
    assert "Title" in repr(blocks) and "text" in repr(blocks)
    _, problems = P("---\na: 1\n\nb: 2\n---\ntext\n", "main.md")
    assert problems and problems[0].line == 5  # `b: 2` over `---` is a setext heading


def test_mid_line_comment_keeps_words_apart():
    assert _blocks("a<!-- c -->b\nc  <!-- d -->\ne\n") == [Paragraph(1, "a b\nc\ne")]


def test_tab_after_list_marker():
    for text in ("-\tx\n", "1.\tx\n", "text\n-\tx\n"):
        problems = _problems(text)
        assert len(problems) == 1 and "tab" in problems[0].message


def test_empty_heading():
    problems = _problems("#\n")
    assert len(problems) == 1 and problems[0].line == 1 and "empty heading" in problems[0].message


@pytest.mark.parametrize("rule", ["---", "***", "___", "- - -", "* * *"])
def test_horizontal_rule_is_dropped(rule):
    text = f"a\n\n{rule}\n\nb\n"
    assert _problems(text) == []
    assert [b.text for b in _blocks(text)] == ["a", "b"]
