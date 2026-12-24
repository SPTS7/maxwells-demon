"""Paper rules: listed references exist, manuscript and paper.yaml agree, claims are approved.

All skip unreadable and `dropped` papers. `paper-claims` repeats what `numbers` and
`pending-use` say about tags in a manuscript, but on `paper.yaml` too (different file).
Cite keys are checked by Plan 2's `citations` rule, not here."""
from maxwells_demon import papers
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.claims import (claim_approved, committed_reviews, per_paper,
                                          study_approved)
from maxwells_demon.checks.records import load_records, scan_ids
from maxwells_demon.story import gaps


def _live(project):
    for r in papers.load_papers(project):
        if r.model is not None and r.model.status != "dropped":
            yield r, papers.manuscript_files(r)


def _index(project):
    recs = load_records(project)
    studies = {x.model.id: x.model for x in recs if x.kind == "study" and not x.error}
    claims = {x.model.id: x.model for x in recs if x.kind == "claim" and not x.error}
    return studies, claims


@register("paper-refs", fast=True)
def paper_refs(project) -> list[Finding]:
    ids = scan_ids(project)
    out = []
    for r, _ in _live(project):
        for kind, listed in (("study", r.model.studies), ("claim", r.model.claims)):
            seen = set()
            for i in listed:
                if i in seen:
                    out.append(Finding("error", "paper-refs", r.rel,
                                       f"{kind} {i} is listed twice"))
                    continue
                seen.add(i)
                if i not in ids:
                    out.append(Finding("error", "paper-refs", r.rel,
                                       f"listed {kind} {i} does not exist"))
    return out


@register("paper-consistency", fast=True)
def paper_consistency(project) -> list[Finding]:
    studies, claims = _index(project)
    out = []
    for r, files in _live(project):
        listed = set(r.model.claims)
        tagged = papers.tagged_claims(files)
        for cid, places in sorted(tagged.items()):
            if cid not in listed:
                for rel, line in places:
                    out.append(Finding("error", "paper-consistency", rel,
                                       f"line {line}: [{cid}] is not listed in paper.yaml"))
        for sid in r.model.studies:
            s = studies.get(sid)
            if s is not None and s.status != "closed":
                out.append(Finding("error", "paper-consistency", r.rel,
                                   f"{sid} is {s.status}; a paper draws only on closed studies"))
        for cid in r.model.claims:
            c = claims.get(cid)
            if c is None:
                continue
            sid = c.source.get("study")
            if sid and sid not in r.model.studies:
                out.append(Finding("error", "paper-consistency", r.rel,
                                   f"{cid} comes from {sid}, which is not in studies"))
            if cid not in tagged:
                out.append(Finding("warning", "paper-consistency", r.rel,
                                   f"{cid} is listed but never quoted in the manuscript"))
    return out


def _archived(ids: dict[str, list[str]], i: str) -> bool:
    paths = ids.get(i, [])
    return bool(paths) and all(p.startswith("archive/") for p in paths)


@register("paper-claims", fast=False)
def paper_claims(project) -> list[Finding]:
    studies, claims = _index(project)
    reviews = committed_reviews(project)
    ids = scan_ids(project)
    out = []
    for r, files in _live(project):
        for i in dict.fromkeys(list(r.model.studies) + list(r.model.claims)):
            if _archived(ids, i):
                out.append(Finding("error", "paper-claims", r.rel, f"{i} is archived"))
        used = list(dict.fromkeys(list(r.model.claims) + list(papers.tagged_claims(files))))
        for cid in used:
            c = claims.get(cid)
            if c is None:
                continue  # paper-refs / paper-consistency say so
            msg = None
            if c.superseded_by:
                msg = f"{cid} is superseded by {c.superseded_by}"
            elif c.status == "refuted":
                msg = f"{cid} is refuted"
            elif c.status == "open":
                msg = f"{cid} is open; a paper quotes only approved claims"
            elif c.status in ("measured", "exact"):
                if not per_paper(project) and not claim_approved(project, c, reviews):
                    msg = f"{cid} is pending approval (the user runs: demon approve {cid})"
            elif c.status == "literature" and c.checks.get("citation") != "verified":
                msg = f"{cid} is a literature claim whose citation is not verified"
            if msg:
                out.append(Finding("error", "paper-claims", r.rel, msg))
        for sid in r.model.studies:
            s = studies.get(sid)
            if (not per_paper(project) and s is not None and s.status == "closed"
                    and not study_approved(project, s, reviews)):
                out.append(Finding("error", "paper-claims", r.rel,
                                   f"{sid} is closed but not approved"))
    return out


@register("paper-story", fast=True)
def paper_story(project) -> list[Finding]:
    """A manuscript being written before its one-page story is complete. Papers from before
    `story.md` existed have none and are left alone."""
    out = []
    for r, files in _live(project):
        page = r.dir / "story.md"
        if not page.is_file():
            continue
        words = sum(len(f.text.split()) for f in files)
        if words < 150:
            continue  # nothing drafted yet
        rel = page.relative_to(project.root).as_posix()
        out += [Finding("warning", "paper-story", rel, g)
                for g in gaps(page.read_text(encoding="utf-8"), r.model.claims)]
    return out
