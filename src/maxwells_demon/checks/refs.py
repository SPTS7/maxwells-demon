import re

from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import load_records, scan_ids
from maxwells_demon.papers import load_papers


@register("refs")
def refs(project) -> list[Finding]:
    out = []
    plan = project.root / "PLAN.md"
    questions = (set(re.findall(r"\bQ-\d{2}\b", plan.read_text(encoding="utf-8")))
                 if plan.is_file() else None)
    known = set(scan_ids(project))
    slugs = {p.slug for p in load_papers(project)}  # a paper's ID is its folder name

    def bad(path, msg):
        out.append(Finding("error", "refs", path, msg))

    for r in load_records(project):
        if r.error:
            continue
        m = r.model
        if r.kind == "study" and questions is not None and m.question not in questions:
            bad(r.rel, f"question {m.question} not found in PLAN.md")
        elif r.kind == "claim":
            study = m.source.get("study")
            if study and study not in known:
                bad(r.rel, f"source.study {study} does not exist")
            for ref in [*m.supersedes, *([m.superseded_by] if m.superseded_by else [])]:
                if ref not in known:
                    bad(r.rel, f"claim {ref} does not exist")
        elif r.kind == "review" and m.target not in known and m.target not in slugs:
            bad(r.rel, f"review target {m.target} does not exist")
    return out
