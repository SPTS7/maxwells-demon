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
    # study reviews live in studies/*/reviews/, paper reviews in papers/*/reviews/
    where = [rel(project, project.studies_dir), "papers"]
    try:
        tracked = set(gitutil.git(root, "ls-files", "-z", "--", *where).split("\0"))
        # staged or unstaged, against the last commit
        changed = set(gitutil.git(root, "diff", "--name-only", "-z", "--no-renames",
                                  "HEAD", "--", *where).split("\0"))
    except gitutil.GitError:
        return []
    return [r for r in recs if r.rel in tracked and r.rel not in changed]


def _study_review(r) -> bool:
    """A study or claim review file lives in `studies/<dir>/reviews/`."""
    parts = r.rel.split("/")
    return len(parts) == 4 and parts[0] == "studies" and parts[2] == "reviews"


def committed_reviews(project, target_id: str | None = None) -> list[Review]:
    """Study and claim reviews (files under `studies/*/reviews/` only; a paper review
    never counts for a study or claim) that are tracked and clean; see
    `committed_review_records`."""
    return [r.model for r in committed_review_records(project, target_id)
            if _study_review(r)]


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


def _substantive(root, sha: str, rp: str) -> bool:
    """Commit `sha` changed `rp` (a study.yaml) in a key other than `status`, compared
    with its first parent (an added, removed or unparseable file counts)."""
    here = gitutil.show_bytes(root, sha, rp)
    before = gitutil.show_bytes(root, f"{sha}^1", rp)
    if here is None or before is None:
        return True
    a, b = _status_free(here), _status_free(before)
    return a is None or b is None or a != b


def substantive_last_change(project, path: Path | None) -> str | None:
    """For a study.yaml: the newest commit (in topological order, so a backdated
    commit cannot hide behind an older one) touching it whose content differs from its
    first parent's in any key other than `status` (the commit adding it counts). For
    any other path, or a dirty or missing file, the same answer as `_last_change`.
    Reviews are judged against this, so a status-only step keeps a review valid."""
    last = _last_change(project, path)
    if last is None or path.name != "study.yaml":
        return last
    root = project.root
    rp = path.relative_to(root).as_posix()
    log = gitutil.git(root, "log", "--topo-order", "--format=%H", "--", rp)
    for sha in log.split():
        if _substantive(root, sha, rp):
            return sha
    return last


def _companions(path: Path | None) -> list[Path]:
    """Files whose committed change counts like a change to the target itself:
    the study's verdict.md beside its study.yaml."""
    if path is not None and path.name == "study.yaml":
        return [path.parent / "verdict.md"]
    return []


def _dirty(project, path: Path) -> bool:
    return bool(gitutil.git(project.root, "status", "--porcelain", "--", str(path)))


def _changed_since(project, base: str, path: Path, substantive: bool) -> bool:
    """A commit reachable from HEAD but not from `base` changed `path` (for a
    study.yaml with `substantive`: in a key other than `status`). Merge topology and
    commit dates do not matter: every such commit is looked at."""
    root = project.root
    rp = path.relative_to(root).as_posix()
    shas = gitutil.git(root, "rev-list", f"{base}..HEAD", "--", rp).split()
    if not substantive or path.name != "study.yaml":
        return bool(shas)
    return any(_substantive(root, sha, rp) for sha in shas)


def _after(root, last: str, sha: str) -> bool:
    try:
        return gitutil.is_ancestor(root, last, sha)
    except gitutil.GitError:
        return False


def _in_history(root, sha: str) -> bool:
    """`sha` is HEAD or one of its ancestors: a review of a commit on some other branch
    saw another tree and covers nothing here."""
    return _after(root, sha, "HEAD")


def _still_current(project, path: Path, base: str, substantive: bool) -> bool:
    """Nothing that counts changed in the target (or its verdict.md) after `base`."""
    if _changed_since(project, base, path, substantive):
        return False
    return not any(_changed_since(project, base, c, False) for c in _companions(path))


def review_qualifies(project, target_id: str, path: Path | None = None,
                     reviews=None) -> bool:
    """The target file (and a study's verdict.md) is clean and committed, and a
    committed passed review at >= the promotion level was made at or after its last
    substantive change, of a commit in HEAD's history: no commit the review cannot see changed the target in a key
    other than `status`, or changed verdict.md at all. `reviews`, if given, must
    already be committed ones (`committed_reviews`). Shared by the checks and
    `demon approve`."""
    if path is None:
        path = target_path(project, target_id)
    try:
        last = substantive_last_change(project, path)
        if last is None or any(_dirty(project, c) for c in _companions(path)):
            return False
        need = _LEVEL[project.config.review.promotion_level]
        return any(
            rv.target == target_id and rv.result == "passed"
            and _LEVEL[rv.level] >= need and _after(project.root, last, rv.reviewed_commit)
            and _in_history(project.root, rv.reviewed_commit)
            and _still_current(project, path, rv.reviewed_commit, substantive=True)
            for rv in (committed_reviews(project, target_id) if reviews is None
                       else reviews))
    except gitutil.GitError:
        return False


def approval_commits(project, target_id: str) -> list[str]:
    """Commits that count as an approval of `target_id`, newest first: they carry
    `Demon-Approved: <id>` and change no file (as `demon approve` makes them), and with
    `require_signed_approvals` they carry a good signature (%G? G or U)."""
    signed = project.config.require_signed_approvals
    return [c for c in gitutil.commits_with_trailer(project.root, "Demon-Approved", target_id)
            if gitutil.changes_no_tree(project.root, c)
            and (not signed or gitutil.signature_ok(project.root, c))]


def per_paper(project) -> bool:
    """One review and one approval per paper cover the studies and claims it lists."""
    return project.config.review.policy == "paper"


def _approved(project, target_id: str, path: Path | None, reviews=None) -> bool:
    if per_paper(project):
        from maxwells_demon.checks.paper_review import approved_through_paper  # late: cycle
        if approved_through_paper(project, target_id):
            return True
    return _approved_itself(project, target_id, path, reviews)


def _approved_itself(project, target_id: str, path: Path | None, reviews=None) -> bool:
    """Qualifying review, and an approval after the literal last change of the target
    and of a study's verdict.md (so a status-only step such as `closed` still needs a
    fresh approval)."""
    if not review_qualifies(project, target_id, path, reviews):
        return False
    try:
        last = _last_change(project, path)
        return last is not None and any(
            _after(project.root, last, c) and _still_current(project, path, c, False)
            for c in approval_commits(project, target_id))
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


@register("claim-status")
def claim_status(project) -> list[Finding]:
    """A claim's status is about its own statement, not its study's verdict."""
    recs = load_records(project)
    refuted = {r.model.id for r in recs
               if r.kind == "study" and not r.error and r.model.verdict == "refuted"}
    return [Finding("warning", "claim-status", r.rel,
                    f"{r.model.id} is refuted, like its study's verdict; a claim's status "
                    "is about its own statement \u2014 a measurement that refutes a "
                    "hypothesis is `measured`")
            for r in recs
            if r.kind == "claim" and not r.error and r.model.status == "refuted"
            and isinstance(r.model.source, dict) and r.model.source.get("study") in refuted]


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


def _imported_with_commit(src: dict) -> bool:
    """An adopted claim: a non-empty `source.imported` label and a `source.commit`.
    Its backing is the original commit, checked by import-provenance; it is still
    pending under `promotion` until reviewed and approved like any claim."""
    label, commit = src.get("imported"), src.get("commit")
    return (isinstance(label, str) and bool(label.strip())
            and isinstance(commit, str) and bool(commit.strip()))


@register("backing")
def backing(project) -> list[Finding]:
    """measured needs a successful confirmatory run of its study; exact needs one or a
    non-empty source.derivation (spec 5.3, 9). An imported claim with its original
    commit is exempt (see `_imported_with_commit`)."""
    out = []
    runs = {(r.study_id, r.model.run_id): r.model for r in load_runs(project) if not r.error}
    for r in load_records(project):
        if r.kind != "claim" or r.error or r.model.status not in BACKED:
            continue
        src = r.model.source
        if _imported_with_commit(src):
            continue  # backed by its original commit (import-provenance); still pending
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


@register("claim-values")
def claim_values(project) -> list[Finding]:
    """A claim's values are the ones its run produced: each address in `source.values`
    must hold exactly the claim's number (a paper may round it; the claim may not). Under
    `policy: paper` nobody signs a claim on its own, so a measured value with no address
    fails: nothing else ties it to the run."""
    from maxwells_demon.outputs import OutputError, read_value
    out = []
    runs = {(r.study_id, r.model.run_id): r for r in load_runs(project) if not r.error}
    for r in load_records(project):
        if r.kind != "claim" or r.error or r.model.status not in BACKED:
            continue
        c, src = r.model, r.model.source
        run = runs.get((src.get("study"), src.get("run")))
        if run is None:
            continue  # `backing` says so when it matters
        addresses = src.get("values")
        addresses = addresses if isinstance(addresses, dict) else {}
        for name, address in addresses.items():
            if name not in c.values:
                out.append(Finding("error", "claim-values", r.rel,
                                   f"source.values names {name}, which {c.id} does not have"))
                continue
            try:
                got = read_value(project, run.run_dir, run.model, str(address))
            except OutputError as e:
                out.append(Finding("error", "claim-values", r.rel, f"{name}: {e}"))
                continue
            said = c.values[name]
            if isinstance(said, list) or said != got:
                out.append(Finding("error", "claim-values", r.rel,
                                   f"{c.id} says {name} = {said}, but {address} of "
                                   f"{run.model.run_id} is {got!r}"))
        loose = [n for n in c.values if n not in addresses]
        if (loose and c.status == "measured" and per_paper(project)
                and not _imported_with_commit(src)):
            out.append(Finding("error", "claim-values", r.rel,
                               f"{c.id}: nothing ties {', '.join(loose)} to an output of "
                               f"{run.model.run_id}; add source.values "
                               "(name: <file>.json#<key>)"))
    return out


@register("promotion", fast=False)
def promotion(project) -> list[Finding]:
    out = []
    if per_paper(project):
        return out  # nothing is due until a paper quotes it; export is the gate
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
    if per_paper(project):
        for p in markdown_files(project):
            try:
                tags = dict.fromkeys(CLAIM_TAG.findall(p.read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError):
                continue
            if quoted := [c for c in tags if c in pending]:
                out.append(Finding("warning", "pending-use", rel(project, p),
                                   f"quotes {', '.join(quoted)}, not yet approved through "
                                   "a paper"))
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


_STEP = {"analysed": "analysed {sid} --verdict <verdict>",
         "reviewed": "reviewed {sid}", "closed": "close {sid}"}


def _status_at(root, commit: str, rp: str):
    data = gitutil.show_bytes(root, commit, rp)
    if data is None:
        return None
    try:
        parsed = YAML(typ="safe").load(data.decode("utf-8"))
    except Exception:
        return None
    return parsed.get("status") if isinstance(parsed, dict) else None


@register("transition")
def transition(project) -> list[Finding]:
    """A study reaches analysed/reviewed/closed only through `demon study`, whose commit
    carries `Demon-Transition: <sid> <status>`; a hand edit skips its preconditions."""
    out = []
    root = project.root
    for r in load_records(project):
        if r.kind != "study" or r.error:
            continue
        sid = r.model.id
        try:
            # -G: only commits whose diff touches a `status:` line
            log = gitutil.git(root, "log", "-G^status:", "--format=%H%x00%(trailers:"
                              "key=Demon-Transition,valueonly,separator=%x2C)", "--", r.rel)
        except gitutil.GitError:
            continue
        for line in log.splitlines():
            if "\0" not in line:
                continue
            sha, trailers = line.split("\0", 1)
            new = _status_at(root, sha, r.rel)
            if new not in _STEP or new == _status_at(root, f"{sha}^1", r.rel):
                continue
            if f"{sid} {new}" in (t.strip() for t in trailers.split(",")):
                continue
            step = _STEP[new].format(sid=sid)
            out.append(Finding("warning", "transition", r.rel,
                               f"commit {sha[:12]} set {sid} to {new!r} by hand, skipping "
                               f"its preconditions; use `demon study {step}`"))
    return out
