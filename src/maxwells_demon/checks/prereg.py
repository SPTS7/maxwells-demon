"""prereg-integrity: a locked prediction must not change after the lock."""
from maxwells_demon import gitutil
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import load_records, rel
from maxwells_demon.lock import _AMENDMENT_NAME, content_hash, lock_commit, prereg_hash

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


@register("lock-provenance", fast=False)
def lock_provenance(project) -> list[Finding]:
    """The recorded hashes must be the ones the Demon-Lock commits actually locked,
    so rewriting lock_hash (or an amendment hash) in study.yaml cannot hide an edit."""
    out = []

    def bad(path, msg):
        out.append(Finding("error", "lock-provenance", path, msg))

    for r in load_records(project):
        if r.kind != "study" or r.error or r.model.lock_hash is None:
            continue
        sid, sdir = r.model.id, r.path.parent
        lock = lock_commit(project, sid)
        if lock is None:
            bad(r.rel, f"{sid} has a lock_hash but no Demon-Lock commit")
        else:
            prereg = sdir / "prereg.md"
            locked = gitutil.show_bytes(project.root, lock, rel(project, prereg))
            if locked is None:
                bad(rel(project, prereg), f"prereg.md is not in the lock commit {lock[:12]}")
            else:
                h = content_hash(locked)
                if h != r.model.lock_hash:
                    bad(r.rel, f"lock_hash in study.yaml differs from the prereg.md locked "
                               f"in {lock[:12]}")
                if prereg.is_file() and prereg_hash(prereg) != h:
                    bad(rel(project, prereg),
                        f"prereg.md differs from the version locked in {lock[:12]}")
        for a in r.model.amendments:
            alock = lock_commit(project, sid, a.id)
            if alock is None:
                bad(r.rel, f"amendment {a.id} has no Demon-Lock commit")
                continue
            files = [p for p in sorted((sdir / "amendments").glob(f"{a.id}-*.md"))
                     if _AMENDMENT_NAME.match(p.name)]
            if not files:
                continue  # prereg-integrity reports the missing file
            f = files[0]
            locked = gitutil.show_bytes(project.root, alock, rel(project, f))
            if locked is None:
                bad(rel(project, f), f"amendment {a.id} is not in its lock commit {alock[:12]}")
                continue
            h = content_hash(locked)
            if h != a.hash:
                bad(r.rel, f"amendment {a.id} hash in study.yaml differs from the file "
                           f"locked in {alock[:12]}")
            if prereg_hash(f) != h:
                bad(rel(project, f),
                    f"amendment {a.id} differs from the version locked in {alock[:12]}")
    return out


@register("amendment-unlocked")
def amendment_unlocked(project) -> list[Finding]:
    """An amendment file nobody locked changes nothing; say so before it is relied on."""
    out = []
    for r in load_records(project):
        if r.kind != "study" or r.error:
            continue
        locked = {a.id for a in r.model.amendments}
        for p in sorted((r.path.parent / "amendments").glob("A-*.md")):
            m = _AMENDMENT_NAME.match(p.name)
            if m and m.group(1) not in locked:
                out.append(Finding("warning", "amendment-unlocked", rel(project, p),
                                   f"amendment {m.group(1)} of {r.model.id} is not locked; "
                                   f"run `demon lock {r.model.id} --amendment {rel(project, p)}`"))
    return out
