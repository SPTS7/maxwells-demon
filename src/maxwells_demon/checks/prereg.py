"""prereg-integrity: a locked prediction must not change after the lock."""
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import load_records, rel
from maxwells_demon.lock import _AMENDMENT_NAME, prereg_hash

RULE = "prereg-integrity"


@register(RULE)
def prereg_integrity(project) -> list[Finding]:
    out = []
    for r in load_records(project):
        if r.kind != "study" or r.error or r.model.lock_hash is None:
            continue
        sdir = r.path.parent
        prereg = sdir / "prereg.md"
        if not prereg.is_file():
            out.append(Finding("error", RULE, rel(project, prereg),
                               f"{r.model.id} is locked but prereg.md is missing"))
        elif prereg_hash(prereg) != r.model.lock_hash:
            out.append(Finding("error", RULE, rel(project, prereg),
                               f"prereg.md changed since {r.model.id} was locked "
                               "(hash mismatch); restore it and write an amendment"))
        for a in r.model.amendments:
            files = [p for p in sorted((sdir / "amendments").glob(f"{a.id}-*.md"))
                     if _AMENDMENT_NAME.match(p.name)]
            if not files:
                out.append(Finding("error", RULE, r.rel,
                                   f"locked amendment {a.id} file is missing"))
            elif prereg_hash(files[0]) != a.hash:
                out.append(Finding("error", RULE, rel(project, files[0]),
                                   f"amendment {a.id} changed since it was locked "
                                   "(hash mismatch)"))
    return out
