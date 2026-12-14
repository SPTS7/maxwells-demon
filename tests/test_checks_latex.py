"""The latex rule: Markdown the draft cannot convert."""
from paperkit import commit_all, make_paper

from maxwells_demon.checks import RULES, run_checks

P = "papers/paper-a"


def _latex(project):
    return [f for f in run_checks(project, fast=True) if f.rule == "latex"]


def _main(text):
    return {"manuscript/main.md": text}


def test_clean_paper_has_no_findings(project):
    make_paper(project, files=_main("# T\n\nText with $x$.\n"))
    assert _latex(project) == []


def test_unsupported_markdown_reported_with_line(project):
    make_paper(project, files=_main("# T\n\nx<span>2</span>\n"))
    (f,) = _latex(project)
    assert f.level == "error" and f.path == f"{P}/manuscript/main.md"
    assert f.message.startswith("line 3:") and "HTML" in f.message


def test_unincluded_file_reported(project):
    make_paper(project, files={"manuscript/main.md": "# T\n", "manuscript/b.md": "B text\n"})
    (f,) = _latex(project)
    assert f.path == f"{P}/manuscript/b.md" and "nothing includes" in f.message


def test_cite_without_bib_is_error(project):
    make_paper(project, files=_main("# T\n\nAs [@smith2020].\n"))
    (f,) = _latex(project)
    assert f.level == "error" and "references.bib" in f.message


def test_unplaced_figure_warns_on_paper_yaml(project):
    make_paper(project, files=_main("# T\n\nx\n") | {"figures/s.svg": "<svg/>"},
               figures={"s": {"output": "figures/s.svg", "schematic": True}})
    (f,) = _latex(project)
    assert f.level == "warning" and f.path == f"{P}/paper.yaml"


def test_latex_rule_skips_dropped(project):
    make_paper(project, status="dropped", files=_main("<div>\n"))
    assert _latex(project) == []


def test_latex_rule_ignores_md_less_manuscript(project):
    p = make_paper(project, files={"manuscript/main.tex": "\\section{x}\n",
                                   "manuscript/main.md": "# t\n"})
    (p.dir / "manuscript" / "main.md").unlink()
    commit_all(project, "drop md")
    assert _latex(project) == []


def test_latex_rule_is_fast(project):
    run_checks(project, fast=True)
    assert ("latex", True) in [(n, f) for n, f, _ in RULES]


# ---- F-08: label inside display maths, unknown or undefined cross-references

def test_label_inside_display_maths_is_error(project):
    make_paper(project, files=_main(
        "# T\n\nIntro.\n\n$$U = 1, \\quad {#eq:binder}$$\n"))
    (f,) = _latex(project)
    assert f.level == "error" and f.path == f"{P}/manuscript/main.md"
    assert f.message.startswith("line 5:")
    assert "{#eq:binder}" in f.message and "after the closing $$" in f.message


def test_label_inside_multiline_display_reports_its_line(project):
    make_paper(project, files=_main("# T\n\n$$\na = b\n{#eq:x}\n$$\n"))
    (f,) = _latex(project)
    assert f.message.startswith("line 5:") and "closing $$" in f.message


def test_label_after_display_is_fine(project):
    make_paper(project, files=_main("# T\n\n$$a = b$$ {#eq:ok}\n\nSee @eq:ok.\n"))
    assert _latex(project) == []


def test_unknown_prefix_suggests_supported_one(project):
    make_paper(project, files=_main(
        "# T\n\n| a |\n|---|\n| 1 |\n\nTable: Cap {#tab:summary}\n\n"
        "See (@eq:nope, @tbl:summary).\n"))
    found = {f.message for f in _latex(project)}
    assert any(m.startswith("line 9:") and "@tbl:summary" in m
               and "did you mean @tab:summary?" in m for m in found)
    assert all(f.level == "error" for f in _latex(project))


def test_unknown_prefix_without_match_lists_supported(project):
    make_paper(project, files=_main("# T\n\nSee @sec:intro.\n"))
    (f,) = _latex(project)
    assert f.level == "error" and "@sec:intro" in f.message
    assert "eq, fig or tab" in f.message and "did you mean" not in f.message


def test_undefined_supported_label_is_error(project):
    make_paper(project, files=_main("# T\n\nSee @fig:binder.\n"))
    (f,) = _latex(project)
    assert f.level == "error" and f.message == "line 3: @fig:binder: no such label"


def test_label_defined_in_included_file_resolves(project):
    make_paper(project, files={
        "manuscript/main.md": "# T\n\nSee @tab:s and @tbl:s.\n\n!include b.md\n",
        "manuscript/b.md": "| a |\n|---|\n| 1 |\n\nTable: Cap {#tab:s}\n"})
    (f,) = _latex(project)
    assert f.path.endswith("main.md") and "did you mean @tab:s?" in f.message


def test_ordinary_at_signs_are_not_reported(project):
    text = ("# T\n\nMail jane@lab.org:8080 or a@b.com.\n\n"
            "Visit https://example.org/@tbl:x and <https://example.org/@sec:y>.\n\n"
            "Code `@tbl:z` is literal.\n\n"
            "```\n@tbl:q and @sec:w\n```\n\n"
            "```latex\n% @tbl:q\n```\n\n"
            "Cite [@smith2020] here.\n")
    (project.root / "literature").mkdir(exist_ok=True)
    (project.root / "literature" / "references.bib").write_text("@misc{smith2020}\n")
    make_paper(project, files=_main(text))
    assert _latex(project) == []
