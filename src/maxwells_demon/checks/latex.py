"""latex: Markdown the LaTeX draft cannot convert, reported with `file:line`.

Skips unreadable and `dropped` papers, and papers with no Markdown manuscript."""
from maxwells_demon import papers
from maxwells_demon.checks import Finding, register
from maxwells_demon.latex import convert


@register("latex", fast=True)
def latex(project) -> list[Finding]:
    out = []
    has_bib = (project.root / "literature" / "references.bib").is_file()
    for r in papers.load_papers(project):
        if r.model is None or r.model.status == "dropped":
            continue
        sources = papers.latex_sources(r)
        if not sources:
            continue
        has_macros = (r.dir / "manuscript" / "macros.tex").is_file()
        draft = convert(sources, papers.figure_outputs(r), has_bib, has_macros)
        base = r.dir.relative_to(project.root).as_posix() + "/manuscript/"
        for level, items in (("error", draft.problems), ("warning", draft.warnings)):
            for p in items:
                out.append(Finding(level, "latex", f"{base}{p.file}",
                                   f"line {p.line}: {p.message}"))
        for name in draft.unplaced:
            out.append(Finding("warning", "latex", r.rel,
                               f"figure {name} is declared but never placed in the manuscript"))
    return out
