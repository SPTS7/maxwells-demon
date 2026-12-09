"""import-provenance: imported preregistrations, amendments and claims must point at a
commit of this history that really holds their text. Imported claims are never
approved by this: they stay pending under `promotion` until reviewed and approved."""
from maxwells_demon.adopt.provenance import in_history, verify
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import load_records, rel
from maxwells_demon.lock import _AMENDMENT_NAME

RULE = "import-provenance"


def imported_claim(source: dict) -> bool:
    """The claim says it was imported from the old repository (a non-empty label)."""
    label = source.get("imported")
    return isinstance(label, str) and bool(label.strip())


def _study(project, r) -> list[Finding]:
    out = []
    m, sdir = r.model, r.path.parent
    imp = m.imported

    def bad(path, msg):
        out.append(Finding("error", RULE, path, msg))

    if m.lock_hash is None:
        bad(r.rel, f"{m.id} is imported but has no lock_hash")
    prereg = sdir / "prereg.md"
    if prereg.is_file():  # a missing prereg.md is reported by prereg-integrity
        problem = verify(project.root, imp.commit, imp.path,
                         prereg.read_text(encoding="utf-8"))
        if problem:
            bad(rel(project, prereg), f"{m.id} imported preregistration: {problem}")
    known = {a.id for a in m.amendments}
    for aid, src in sorted(imp.amendments.items()):
        if aid not in known:
            bad(r.rel, f"{m.id} imported amendment {aid} is not among the study's "
                       "locked amendments")
            continue
        files = [p for p in sorted((sdir / "amendments").glob(f"{aid}-*.md"))
                 if _AMENDMENT_NAME.match(p.name)]
        if not files:
            continue  # prereg-integrity reports the missing file
        problem = verify(project.root, src.commit, src.path,
                         files[0].read_text(encoding="utf-8"))
        if problem:
            bad(rel(project, files[0]), f"{m.id} imported amendment {aid}: {problem}")
    return out


@register(RULE, fast=False)
def import_provenance(project) -> list[Finding]:
    out = []
    for r in load_records(project):
        if r.error:
            continue
        if r.kind == "study" and r.model.imported is not None:
            out.extend(_study(project, r))
        elif r.kind == "claim" and imported_claim(r.model.source):
            commit = r.model.source.get("commit")
            if not isinstance(commit, str) or not commit.strip():
                out.append(Finding("error", RULE, r.rel,
                                   f"imported claim {r.model.id} needs source.commit "
                                   "(the original commit of its text)"))
                continue
            problem = in_history(project.root, commit.strip())
            if problem:
                out.append(Finding("error", RULE, r.rel,
                                   f"imported claim {r.model.id}: source.commit {problem}"))
    return out
