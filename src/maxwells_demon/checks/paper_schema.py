"""paper-schema: every `papers/<slug>/` has a valid paper.yaml naming its own folder."""
from maxwells_demon import papers
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.paper_numbers import parse_ok

CACHE_PATTERN = "papers/**"


@register("paper-schema")
def paper_schema(project) -> list[Finding]:
    out = []
    live = False
    for r in papers.load_papers(project):
        if r.error:
            out.append(Finding("error", "paper-schema", r.rel, r.error))
            live = True
            continue
        if r.model.status == "dropped":
            continue
        live = True
        if r.model.slug != r.slug:
            out.append(Finding("error", "paper-schema", r.rel,
                               f"slug {r.model.slug} does not match folder name {r.slug}"))
        bad, foreign = papers.manuscript_problems(r)
        for f in bad:
            out.append(Finding("error", "paper-schema", f,
                               f"{f} is not UTF-8; re-save it as UTF-8"))
        for f in foreign:
            out.append(Finding("warning", "paper-schema", f,
                               f"tags in {f} are not checked (Markdown only)"))
        for v in r.model.untagged_ok:
            if parse_ok(v) is None:
                out.append(Finding("warning", "paper-schema", r.rel,
                                   f"untagged_ok entry {v!r} is not a number; it silences "
                                   "nothing"))
    if live and CACHE_PATTERN not in project.config.cache_exclude:
        out.append(Finding("warning", "paper-schema", ".demon/config.yaml",
                           f'add "{CACHE_PATTERN}" to cache_exclude: editing a figure '
                           "script currently invalidates the run cache"))
    return out
