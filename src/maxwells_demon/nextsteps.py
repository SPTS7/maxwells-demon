"""The `Next:` section of `demon status`: up to LIMIT suggested steps, from project state.

Deterministic and read-only. Each line names the exact command or skill and who runs it
("you:" for the user, a role in parentheses for a subagent, nothing for the PI). Order:
check errors, the user's approvals, reviews, studies (furthest along first), closed and
approved studies with no claim, papers (to review, or reviewed: to export), literature,
approved claims not yet in a paper. `demon status` puts a pending setup first. Never raises: a broken record
is skipped (`demon check` reports it).
"""
from maxwells_demon.checks.claims import (PROMOTED, claim_approved, committed_reviews,
                                          per_paper, review_qualifies, study_approved)
from maxwells_demon.checks.records import load_records

LIMIT = 3
# Furthest along first: the step nearest a result is usually the cheapest to finish.
_STAGE = {"reviewed": 0, "analysed": 1, "running": 2, "preregistered": 3, "draft": 4}


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _study_step(s, level: str, per_paper: bool = False) -> str | None:
    sid = s.id
    if per_paper and s.mode != "exploratory" and s.status in ("running", "analysed", "reviewed"):
        return f"{sid} {s.status} → verdict.md, then `demon study close {sid} --verdict …`"
    if s.mode == "exploratory":
        if s.status == "draft":
            return f"{sid} exploratory → `demon run {sid} --exploratory -- …`"
        if s.status in ("running", "analysed"):
            return f"{sid} exploratory → notes, then `demon study close {sid}`"
        return None
    return {
        "draft": f"{sid} draft → fill prereg.md, then `demon lock {sid}`",
        "preregistered": f"{sid} locked → `demon run {sid} -- …`",
        "running": (f"{sid} running → commit verdict.md, then "
                    f"`demon study analysed {sid} --verdict …`"),
        "analysed": (f"{sid} analysed → {level} review (reviewer), then "
                     f"`demon study reviewed {sid}`"),
        "reviewed": f"{sid} reviewed → `demon study close {sid}`",
    }.get(s.status)


def _records(project) -> tuple[list, list]:
    ok = [r for r in load_records(project) if not r.error]
    studies = sorted((r.model for r in ok if r.kind == "study"), key=lambda s: s.id)
    claims = sorted((r.model for r in ok if r.kind == "claim"), key=lambda c: c.id)
    return studies, claims


def _approvals(project, studies, claims, level: str) -> tuple[list[str], list[str]]:
    """(user approvals due, reviews due) for promoted claims and closed studies."""
    reviews = committed_reviews(project)
    approve, review = [], []
    if per_paper(project):
        return approve, review  # approvals come with the paper: see _papers
    targets = [(c.id, c.status, lambda c=c: claim_approved(project, c, reviews))
               for c in claims if c.status in PROMOTED]
    targets += [(s.id, "closed", lambda s=s: study_approved(project, s, reviews))
                for s in studies if s.status == "closed"]
    for tid, status, approved in sorted(targets, key=lambda t: t[0]):
        try:
            if approved():
                continue
            if review_qualifies(project, tid, reviews=reviews):
                approve.append(f"{tid} reviewed → you: `demon approve {tid}`")
            else:
                review.append(f"{tid} {status} → {level} review (reviewer)")
        except Exception:  # noqa: BLE001 - one unreadable target must not hide the rest
            continue
    return approve, review


def _unclaimed(project, studies, claims) -> list[str]:
    """Closed, approved confirmatory studies that no claim names as its source."""
    sourced = {c.source.get("study") for c in claims}
    reviews = committed_reviews(project)
    out = []
    for s in studies:
        if (s.status == "closed" and s.mode != "exploratory" and s.id not in sourced
                and (per_paper(project)
                     or _guard(study_approved, project, s, reviews, default=False))):
            out.append(f"{s.id} closed, no claim yet → `demon new claim`")
    return out


def _papers(project, errors: int) -> tuple[list[str], set[str]]:
    """(review and export suggestions, claim IDs a paper lists or tags)."""
    from maxwells_demon.checks.paper_review import approval_problem, qualifying_review
    from maxwells_demon.papers import load_papers, manuscript_files, tagged_claims
    level = project.config.review.external_level
    out, used = [], set()
    for rec in load_papers(project):
        if rec.error:
            continue
        used |= set(rec.model.claims)
        try:
            used |= set(tagged_claims(manuscript_files(rec)))
            if rec.model.status != "draft":
                continue
            if qualifying_review(project, rec.slug) is None:
                out.append(f"{rec.slug} draft, not reviewed → {level} review "
                           "(reviewer)")
            elif approval_problem(project, rec.slug):
                out.append(f"{rec.slug} reviewed → you: `demon approve {rec.slug}`")
            elif errors == 0:
                out.append(f"{rec.slug} {level}-reviewed → `demon export` (if not done), "
                           "then set status: submitted once sent")
        except Exception:  # noqa: BLE001
            continue
    return out, used


def _literature(project) -> list[str]:
    from maxwells_demon.literature.refresh import literature_counts
    c = literature_counts(project)
    if c is None:
        return []
    out = []
    if c["new"]:
        out.append(f"{_plural(c['new'], 'new PDF')} → `demon refs`")
    if c["due"]:
        out.append(f"{c['due']} to summarise → `demon new summary`")
    return out


def _guard(fn, *args, default):
    try:
        return fn(*args)
    except Exception:  # noqa: BLE001 - status must always print
        return default


def next_steps(project, errors: int | None = None) -> list[str]:
    """Up to LIMIT one-line suggestions; `errors` is the fast-check error count (counted
    here when None)."""
    try:
        if errors is None:
            from maxwells_demon.checks import run_checks
            errors = sum(f.level == "error" for f in run_checks(project, fast=True))
        level = project.config.review.promotion_level
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    if errors:
        it = "it" if errors == 1 else "them"
        out.append(f"{_plural(errors, 'check error')} → `demon check`, fix {it} first")
    studies, claims = _guard(_records, project, default=([], []))
    approve, review = _guard(_approvals, project, studies, claims, level, default=([], []))
    out += approve + review
    active = sorted((s for s in studies if s.status in _STAGE),
                    key=lambda s: (_STAGE[s.status], s.id))
    out += [line for s in active if (line := _study_step(s, level, per_paper(project)))]
    out += _guard(_unclaimed, project, studies, claims, default=[])
    exports, used = _guard(_papers, project, errors, default=([], set()))
    out += exports
    out += _guard(_literature, project, default=[])
    if len(out) < LIMIT:
        approved = [c.id for c in claims if c.status in PROMOTED and c.id not in used
                    and (per_paper(project)
                         or _guard(claim_approved, project, c, default=False))]
        if approved:
            more = f" (+{len(approved) - 1})" if len(approved) > 1 else ""
            out.append(f"{approved[0]}{more} not in a paper yet → `demon new paper` (`paper`)")
    return out[:LIMIT]
