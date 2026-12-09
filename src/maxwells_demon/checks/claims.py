"""Claim rules: what may back a claim, and when a promotion counts.

A promotion (claim `measured|exact|refuted`, study `closed`) may be committed at
any time; it is *pending* until a passed review at the configured level and a
human approval both postdate the target's last change. Pending targets are a
warning; using a pending claim (quoting it, or backing a closed verdict) is an error.
"""
import re
from pathlib import Path

from ruamel.yaml import YAML

from maxwells_demon import gitutil
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import (load_records, load_runs, markdown_files, rel,
                                           study_dirs)
from maxwells_demon.lock import lock_commit
from maxwells_demon.model.claim import Claim
from maxwells_demon.model.review import Review
from maxwells_demon.model.study import StudyMeta

PROMOTED = ("measured", "exact", "refuted")
BACKED = ("measured", "exact")
_LEVEL = {"L1": 1, "L2": 2}
CLAIM_TAG = re.compile(r"\[(C-\d{4,})\]")


def _id(target) -> str:
    return target if isinstance(target, str) else target.id


def committed_review_records(project, target_id: str | None = None) -> list:
    """Review records (parsed, for `target_id` if given) whose file is tracked and has
    no uncommitted change. A review that exists only in the working tree, or whose
    committed version was since edited, satisfies nothing."""
    recs = [r for r in load_records(project) if r.kind == "review" and not r.error
            and (target_id is None or r.model.target == target_id)]
    if not recs:
        return []
    root = project.root
    where = rel(project, project.studies_dir)
    try:
        tracked = set(gitutil.git(root, "ls-files", "-z", "--", where).split("\0"))
        # staged or unstaged, against the last commit
        changed = set(gitutil.git(root, "diff", "--name-only", "-z", "--no-renames",
                                  "HEAD", "--", where).split("\0"))
    except gitutil.GitError:
        return []
    return [r for r in recs if r.rel in tracked and r.rel not in changed]


def committed_reviews(project, target_id: str | None = None) -> list[Review]:
    """Reviews whose file is tracked and clean; see `committed_review_records`."""
    return [r.model for r in committed_review_records(project, target_id)]


def target_path(project, target_id: str) -> Path | None:
    """The file whose last change a review/approval of `target_id` must postdate:
    claims/C-nnnn.md for a claim, study.yaml for a study."""
    if target_id.startswith("C-"):
        return project.claims_dir / f"{target_id}.md"
    sdir = study_dirs(project).get(target_id)
    return sdir / "study.yaml" if sdir else None


def _last_change(project, path: Path | None) -> str | None:
    """Last commit touching `path`, or None if missing, uncommitted or dirty."""
    if path is None or not path.is_file():
        return None
    root = project.root
    if gitutil.git(root, "status", "--porcelain", "--", str(path)):
        return None  # uncommitted change: pending
    return gitutil.last_commit_touching(root, path)


def _status_free(data: bytes | None):
    """study.yaml content without its `status` key, or None if unreadable."""
    if data is None:
        return None
    try:
        parsed = YAML(typ="safe").load(data.decode("utf-8"))
    except Exception:
        return None
    if not isinstance(parsed, dict):
        return None
    parsed.pop("status", None)
    return parsed


def substantive_last_change(project, path: Path | None) -> str | None:
    """For a study.yaml: the newest commit touching it whose content differs from its
    first parent's in any key other than `status` (the commit adding it counts). For
    any other path, or a dirty or missing file, the same answer as `_last_change`.
    Reviews are judged against this, so a status-only step keeps a review valid."""
    last = _last_change(project, path)
    if last is None or path.name != "study.yaml":
        return last
    root = project.root
    rp = path.relative_to(root).as_posix()
    log = gitutil.git(root, "log", "--format=%H %P", "--", rp)
    for line in log.splitlines():
        sha, *parents = line.split()
        here = gitutil.show_bytes(root, sha, rp)
        if not parents:
            return sha
        before = gitutil.show_bytes(root, parents[0], rp)
        if before is None or here is None:
            return sha
        a, b = _status_free(here), _status_free(before)
        if a is None or b is None or a != b:
            return sha
    return last


def _after(root, last: str, sha: str) -> bool:
    try:
        return gitutil.is_ancestor(root, last, sha)
    except gitutil.GitError:
        return False


def review_qualifies(project, target_id: str, path: Path | None = None,
                     reviews=None) -> bool:
    """The target file is clean and committed, and a committed passed review at >= the
    promotion level was made at or after its last substantive change. `reviews`, if
    given, must already be committed ones (`committed_reviews`). Shared by the checks
    and `demon approve`."""
    if path is None:
        path = target_path(project, target_id)
    try:
        last = substantive_last_change(project, path)
        if last is None:
            return False
        need = _LEVEL[project.config.review.promotion_level]
        return any(
            rv.target == target_id and rv.result == "passed"
            and _LEVEL[rv.level] >= need and _after(project.root, last, rv.reviewed_commit)
            for rv in (committed_reviews(project, target_id) if reviews is None
                       else reviews))
    except gitutil.GitError:
        return False


def _approved(project, target_id: str, path: Path | None, reviews=None) -> bool:
    """Qualifying review, and an approval after the literal last change (so a
    status-only step such as `closed` still needs a fresh approval)."""
    if not review_qualifies(project, target_id, path, reviews):
        return False
    try:
        last = _last_change(project, path)
        return last is not None and any(
            _after(project.root, last, c) for c in
            gitutil.commits_with_trailer(project.root, "Demon-Approved", target_id))
    except gitutil.GitError:
        return False


def claim_approved(project, claim: Claim | str, reviews=None) -> bool:
    """Accepts a Claim or a claim ID. `reviews` (list of Review) avoids re-reading files."""
    cid = _id(claim)
    return _approved(project, cid, project.claims_dir / f"{cid}.md", reviews)


def study_approved(project, study: StudyMeta | str, reviews=None) -> bool:
    """Accepts a StudyMeta or a study ID. Last change = last commit touching study.yaml."""
    sid = _id(study)
    sdir = study_dirs(project).get(sid)
    return _approved(project, sid, sdir / "study.yaml" if sdir else None, reviews)


def pending_claims(project) -> dict[str, str]:
    """IDs of promoted claims that are not yet approved, mapped to their record path."""
    records = load_records(project)
    reviews = committed_reviews(project)
    return {r.model.id: r.rel for r in records
            if r.kind == "claim" and not r.error and r.model.status in PROMOTED
            and not claim_approved(project, r.model, reviews)}


CONFIRMING = ("supported", "refuted", "inconclusive")
VERDICT_STATUSES = ("analysed", "reviewed", "closed")


def verdict_problems(project, study: StudyMeta, runs=None) -> list[str]:
    """Why `study`'s status/verdict combination is not allowed (empty if it is).
    Shared by the `verdict` rule and `demon approve`."""
    out: list[str] = []
    v, sid = study.verdict, study.id
    if study.status == "closed" and v is None:
        out.append(f"{sid} is closed but has no verdict")
    if v is None:
        return out
    if study.status not in VERDICT_STATUSES:
        out.append(f"{sid} has verdict {v!r} but status {study.status!r}; "
                   "a verdict is only allowed from 'analysed' on")
    if study.mode == "exploratory" and v != "exploratory":
        out.append(f"{sid} is an exploratory study; its verdict must be 'exploratory', "
                   f"not {v!r}")
    if study.mode != "exploratory" and v == "exploratory":
        out.append(f"{sid} is confirmatory; verdict 'exploratory' is only for "
                   "exploratory studies")
    if v in CONFIRMING:
        if study.lock_hash is None:
            out.append(f"{sid} verdict {v!r} needs a locked preregistration (no lock_hash)")
        else:
            try:
                locked = lock_commit(project, sid) is not None
            except gitutil.GitError:
                locked = False
            if not locked:
                out.append(f"{sid} verdict {v!r} needs a Demon-Lock commit for the study")
        if runs is None:
            runs = load_runs(project)
        if not any(r.study_id == sid and not r.error and r.model.exit_code == 0
                   and r.model.mode == "confirmatory"
                   and r.model.lock_hash is not None
                   and r.model.lock_hash == study.lock_hash for r in runs):
            out.append(f"{sid} verdict {v!r} needs at least one successful "
                       "confirmatory run under the current lock_hash")
    return out


@register("verdict")
def verdict(project) -> list[Finding]:
    runs = load_runs(project)
    return [Finding("error", "verdict", r.rel, msg)
            for r in load_records(project)
            if r.kind == "study" and not r.error
            for msg in verdict_problems(project, r.model, runs)]


@register("exploratory-backing")
def exploratory_backing(project) -> list[Finding]:
    out = []
    records = [r for r in load_records(project) if not r.error]
    mode = {r.model.id: r.model.mode for r in records if r.kind == "study"}
    run_mode = {(r.study_id, r.model.run_id): r.model.mode
                for r in load_runs(project) if not r.error}
    for r in records:
        if r.kind != "claim" or r.model.status not in BACKED:
            continue
        sid, run = r.model.source.get("study"), r.model.source.get("run")
        if sid and mode.get(sid) == "exploratory":
            out.append(Finding("error", "exploratory-backing", r.rel,
                               f"{r.model.status} claim backed by exploratory study {sid}"))
        if run and any(m == "exploratory" for (s, rid), m in run_mode.items()
                       if rid == run and (not sid or s == sid)):
            out.append(Finding("error", "exploratory-backing", r.rel,
                               f"{r.model.status} claim backed by exploratory run {run}"))
    return out


def _run_problem(runs: dict, sid, run) -> str | None:
    """Why `run` cannot back a claim from study `sid`, or None if it can."""
    if not run:
        return "no source.run given"
    if not sid:
        return "source.run given without source.study"
    m = runs.get((sid, run))
    if m is None:
        return f"source.run {run} is not a run of {sid}"
    if m.exit_code != 0:
        return f"source.run {run} failed (exit code {m.exit_code})"
    if m.mode != "confirmatory":
        return f"source.run {run} is {m.mode}, not confirmatory"
    return None


@register("backing")
def backing(project) -> list[Finding]:
    """measured needs a successful confirmatory run of its study; exact needs one or a
    non-empty source.derivation (spec 5.3, 9)."""
    out = []
    runs = {(r.study_id, r.model.run_id): r.model for r in load_runs(project) if not r.error}
    for r in load_records(project):
        if r.kind != "claim" or r.error or r.model.status not in BACKED:
            continue
        src = r.model.source
        problem = _run_problem(runs, src.get("study"), src.get("run"))
        if problem is None:
            continue
        derivation = src.get("derivation")
        if r.model.status == "exact":
            if isinstance(derivation, str) and derivation.strip():
                continue
            msg = (f"exact claim {r.model.id} needs a successful confirmatory source.run "
                   f"or a source.derivation: {problem}")
        else:
            msg = (f"measured claim {r.model.id} needs a successful confirmatory "
                   f"source.run of source.study: {problem}")
        out.append(Finding("error", "backing", r.rel, msg))
    return out


@register("promotion", fast=False)
def promotion(project) -> list[Finding]:
    out = []
    records = load_records(project)
    reviews = committed_reviews(project)
    for r in records:
        if r.error:
            continue
        m = r.model
        if r.kind == "claim" and m.status in PROMOTED and not claim_approved(project, m, reviews):
            out.append(Finding("warning", "promotion", r.rel,
                               f"{m.id} ({m.status}) pending approval: needs a passed "
                               f"{project.config.review.promotion_level} review and "
                               "`demon approve` after its last change"))
        elif r.kind == "study" and m.status == "closed" and not study_approved(project, m, reviews):
            out.append(Finding("warning", "promotion", r.rel,
                               f"{m.id} (closed) pending approval: needs a passed "
                               f"{project.config.review.promotion_level} review and "
                               "`demon approve` after its last change"))
    return out


@register("pending-use", fast=False)
def pending_use(project) -> list[Finding]:
    out = []
    pending = pending_claims(project)
    if not pending:
        return out
    closed = {r.model.id for r in load_records(project)
              if r.kind == "study" and not r.error and r.model.status == "closed"}
    for r in load_records(project):
        if r.kind == "claim" and not r.error and r.model.id in pending:
            sid = r.model.source.get("study")
            if sid in closed:
                out.append(Finding("error", "pending-use", r.rel,
                                   f"pending claim {r.model.id} backs the verdict of "
                                   f"closed study {sid}"))
    for p in markdown_files(project):
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for cid in dict.fromkeys(CLAIM_TAG.findall(text)):
            if cid in pending:
                out.append(Finding("error", "pending-use", rel(project, p),
                                   f"pending claim {cid} is quoted before approval"))
    return out
