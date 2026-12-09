"""Library routines need a docstring (the registry line) and a test that mentions them."""
from maxwells_demon.checks import Finding, register
from maxwells_demon.registry import routines, unparsable


def _tests_text(project) -> str:
    tdir = project.root / "tests"
    chunks = []
    if tdir.is_dir():
        for p in tdir.rglob("*.py"):
            try:
                chunks.append(p.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                pass
    return "\n".join(chunks)


@register("library", fast=True)
def library(project) -> list[Finding]:
    out = [Finding("error", "library", p, "cannot parse (syntax error)")
           for p in unparsable(project)]
    rs = routines(project)
    tests = _tests_text(project) if rs else ""
    for r in rs:
        label = f"{r.module}.{r.name}"
        if r.summary is None:
            out.append(Finding("warning", "library", r.path,
                               f"{label} has no docstring (the registry line comes from it)"))
        if r.name not in tests:
            out.append(Finding("warning", "library", r.path,
                               f"{label} has no test mentioning it"))
    return out
