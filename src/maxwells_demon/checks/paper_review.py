"""A paper as a review target, and the gate before it leaves the repo.

A paper leaves the repo through `demon export` or by being `submitted|published`.
Both need a committed, passed review of the paper at `config.review.external_level`
made at or after the last change to the paper (`paper.yaml`, `manuscript/`,
`figures/`) or to any claim it lists. A commit whose only `paper.yaml` change is the
`status` key does not count as a change, so marking a reviewed paper `submitted`
keeps its review. Review files (`papers/<slug>/reviews/`) are not paper paths.
"""
from pathlib import Path

from maxwells_demon import gitutil
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.claims import (_LEVEL, _after, _in_history, _substantive,
                                          approval_commits, committed_review_records,
                                          per_paper)
from maxwells_demon.checks.records import study_dirs
from maxwells_demon.papers import PaperError, PaperRecord, get_paper, load_papers

LEAVING = ("submitted", "published")


def paper_paths(project, rec: PaperRecord) -> list[Path]:
    """`paper.yaml`, `manuscript/`, `figures/`, and `claims/<cid>.md` for every listed
    claim that exists."""
    out = [rec.dir / "paper.yaml", rec.dir / "manuscript", rec.dir / "figures"]
    claims = rec.model.claims if rec.model is not None else []
    out += [p for p in (project.claims_dir / f"{cid}.md" for cid in claims) if p.is_file()]
    if per_paper(project) and rec.model is not None:  # the review covers the studies too
        dirs = study_dirs(project)
        out += [p for sid in rec.model.studies if sid in dirs
                for p in (dirs[sid] / "study.yaml", dirs[sid] / "prereg.md",
                          dirs[sid] / "amendments", dirs[sid] / "verdict.md") if p.exists()]
    return out


def _rels(project, paths: list[Path]) -> list[str]:
    return [p.relative_to(project.root).as_posix() for p in paths]


def dirty_paths(project, rec: PaperRecord) -> list[str]:
    """Uncommitted or untracked files among `paper_paths`."""
    return gitutil.porcelain_paths(project.root, "--", *_rels(project, paper_paths(project, rec)))


def _split(project, rec: PaperRecord) -> tuple[str, list[str]]:
    """(`paper.yaml`, the other paper paths), relative posix."""
    rels = _rels(project, paper_paths(project, rec))
    return rels[0], rels[1:]


def _counts(root, sha: str, yaml_rel: str, others: set[str]) -> bool:
    """Commit `sha` changed the paper in a way that counts: any non-`paper.yaml` path,
    or `paper.yaml` in a key other than `status`."""
    return sha in others or _substantive(root, sha, yaml_rel)


def paper_last_change(project, rec: PaperRecord) -> str | None:
    """The newest commit (topological order) that changed any of `paper_paths`, not
    counting status-only `paper.yaml` commits; None when any of them has uncommitted or
    untracked changes, or none was ever committed."""
    root = project.root
    if dirty_paths(project, rec):
        return None
    yaml_rel, other_rels = _split(project, rec)
    log = gitutil.git(root, "log", "--topo-order", "--format=%H", "--",
                      yaml_rel, *other_rels).split()
    if not log:
        return None
    others = set(gitutil.git(root, "log", "--format=%H", "--", *other_rels).split())
    for sha in log:
        if _counts(root, sha, yaml_rel, others):
            return sha
    return log[0]


def _still_current(project, rec: PaperRecord, base: str) -> bool:
    """No commit reachable from HEAD but not from `base` changed the paper (merge
    topology and dates do not matter; status-only `paper.yaml` commits excepted)."""
    root = project.root
    yaml_rel, other_rels = _split(project, rec)
    if gitutil.git(root, "rev-list", f"{base}..HEAD", "--", *other_rels):
        return False
    shas = gitutil.git(root, "rev-list", f"{base}..HEAD", "--", yaml_rel).split()
    return not any(_substantive(root, sha, yaml_rel) for sha in shas)


def _qualifying(project, rec: PaperRecord, last: str | None) -> str | None:
    if last is None:
        return None
    need = _LEVEL[project.config.review.external_level]
    found = None
    home = rec.dir / "reviews"
    for r in committed_review_records(project, rec.slug):
        rv = r.model
        # only the paper's own reviews/ folder counts
        if r.path.parent != home or rv.result != "passed" or _LEVEL[rv.level] < need:
            continue
        if per_paper(project) and rv.findings.major:
            continue  # the only review there is: a major finding stays blocking
        try:
            ok = (_after(project.root, last, rv.reviewed_commit)
                  and _in_history(project.root, rv.reviewed_commit)
                  and _still_current(project, rec, rv.reviewed_commit))
        except gitutil.GitError:
            ok = False
        if ok:
            found = rv.id  # reviews come in file order: keep the newest
    return found


def qualifying_review(project, slug: str) -> str | None:
    """ID of the newest committed, passed review in `papers/<slug>/reviews/` of paper
    `slug` at >= `external_level` that is current (of a commit in HEAD's history, at or
    after the paper's last change, and nothing that counts changed since); None if there is none or the paper is dirty."""
    try:
        rec = get_paper(project, slug)
        return _qualifying(project, rec, paper_last_change(project, rec))
    except (PaperError, gitutil.GitError):
        return None


def paper_approved(project, rec: PaperRecord) -> bool:
    """A person approved the paper (`demon approve <slug>`) after its qualifying review
    and its last change."""
    try:
        last = paper_last_change(project, rec)
        if _qualifying(project, rec, last) is None:
            return False
        return any(_after(project.root, last, c) and _still_current(project, rec, c)
                   for c in approval_commits(project, rec.slug))
    except gitutil.GitError:
        return False


def approved_through_paper(project, target_id: str) -> bool:
    """An approved paper lists `target_id` (a claim or a study)."""
    return any(target_id in (*rec.model.claims, *rec.model.studies)
               and paper_approved(project, rec)
               for rec in load_papers(project) if not rec.error)


def approval_problem(project, slug: str) -> str | None:
    """With one approval per paper: why the paper is not approved, else None."""
    if not per_paper(project):
        return None
    try:
        rec = get_paper(project, slug)
    except PaperError as e:
        return str(e)
    if paper_approved(project, rec):
        return None
    return f"{slug} is not approved after its review (the user runs: demon approve {slug})"


def _problem(project, rec: PaperRecord) -> str | None:
    level = project.config.review.external_level
    try:
        if dirty_paths(project, rec):
            return f"{rec.slug} has uncommitted changes; commit them first"
        if _qualifying(project, rec, paper_last_change(project, rec)) is not None:
            return None
    except gitutil.GitError:
        pass
    return (f"{rec.slug} has no passed {level} review after its last change; "
            f"run: demon new review {rec.slug} --level {level}")


def review_problem(project, slug: str) -> str | None:
    """None when paper `slug` has a qualifying review (`qualifying_review`); otherwise
    one line saying what is missing and the command that fixes it."""
    try:
        rec = get_paper(project, slug)
    except PaperError as e:
        return str(e)
    return _problem(project, rec)


@register("paper-review", fast=False)
def paper_review(project) -> list[Finding]:
    """A `submitted` or `published` paper needs a current, passed review at
    `external_level`. Drafts (and dropped papers) are not gated."""
    out = []
    for rec in load_papers(project):
        if rec.error or rec.model.status not in LEAVING:
            continue
        msg = _problem(project, rec) or approval_problem(project, rec.slug)
        if msg:
            out.append(Finding("error", "paper-review", rec.rel, msg))
    return out
