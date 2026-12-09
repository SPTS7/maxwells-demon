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
    make_paper(project, files=_main("# T\n\nx<sup>2</sup>\n"))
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
