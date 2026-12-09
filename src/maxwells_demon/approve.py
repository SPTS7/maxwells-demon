"""Human sign-off: a verdict or claim promotion only counts once a person approves it."""

from __future__ import annotations

import sys
from pathlib import Path

from maxwells_demon import gitutil
from maxwells_demon.checks.claims import review_qualifies, target_path, verdict_problems
from maxwells_demon.checks.records import load_runs
from maxwells_demon.frontmatter import read_md, read_yaml
from maxwells_demon.model.claim import Claim
from maxwells_demon.model.review import Review
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.project import Project

class ApproveError(Exception):
    pass


def _reviews_for(project: Project, target_id: str) -> list[Review]:
    found: list[Review] = []
    for path in sorted(project.studies_dir.glob("*/reviews/*.md")):
        try:
            meta, _ = read_md(path)
            if isinstance(meta, dict) and meta.get("target") == target_id:
                found.append(Review(**meta))
        except Exception as e:  # malformed review: refuse cleanly, never a traceback
            rel = path.relative_to(project.root).as_posix()
            raise ApproveError(f"malformed review {rel}: {' '.join(str(e).split())}") from e
    return found


def _study_dir(project: Project, study_id: str) -> Path | None:
    for d in sorted(project.studies_dir.glob(f"{study_id}-*")):
        if d.is_dir():
            return d
    d = project.study_dir(study_id)
    return d if d.is_dir() else None


def _review_lines(reviews: list[Review]) -> list[str]:
    if not reviews:
        return ["Reviews: none"]
    lines = ["Reviews:"]
    for r in reviews:
        lines.append(f"  {r.id} {r.level} {r.result} "
                     f"(fatal={r.findings.fatal}, major={r.findings.major})")
    return lines


def approval_summary(project: Project, target_id: str) -> str:
    reviews = _review_lines(_reviews_for(project, target_id))
    if target_id.startswith("C-"):
        path = project.claims_dir / f"{target_id}.md"
        if not path.is_file():
            raise ApproveError(f"unknown claim {target_id}")
        try:
            c = Claim(**read_md(path)[0])
        except Exception as e:
            raise ApproveError(f"malformed claim {target_id}: {' '.join(str(e).split())}") from e
        return "\n".join([
            f"Claim {c.id}: {c.statement}",
            f"Status: {c.status}",
            f"Values: {c.values}",
            f"Source: {c.source}",
            *reviews,
        ])
    sdir = _study_dir(project, target_id)
    if sdir is None:
        raise ApproveError(f"unknown target {target_id}")
    try:
        s = StudyMeta(**read_yaml(sdir / "study.yaml"))
    except Exception as e:
        raise ApproveError(f"malformed study {target_id}: {' '.join(str(e).split())}") from e
    run_lines = []
    for r in load_runs(project):
        if r.study_id != s.id:
            continue
        if r.error:
            run_lines.append(f"  {r.run_dir.name} (unreadable metadata: {r.error})")
        else:
            run_lines.append(f"  {r.run_dir.name} {r.model.mode} exit {r.model.exit_code}")
    amendments = [f"  {a.id} hash={a.hash} results_seen={a.results_seen}"
                  for a in s.amendments]
    return "\n".join([
        f"Study {s.id}: {s.question}",
        f"Status: {s.status} (mode {s.mode})",
        f"Verdict: {s.verdict}",
        f"Prereg: {(sdir / 'prereg.md').relative_to(project.root).as_posix()}",
        f"Lock hash: {s.lock_hash}",
        "Amendments:" + ("" if amendments else " none"), *amendments,
        "Runs:" + ("" if run_lines else " none"), *run_lines,
        *reviews,
    ])


def latest_approval(project: Project, target_id: str) -> str | None:
    commits = gitutil.commits_with_trailer(project.root, "Demon-Approved", target_id)
    return commits[0] if commits else None


def approve(project: Project, target_id: str, *, stdin=sys.stdin, input_fn=input) -> str:
    if not stdin.isatty():
        raise ApproveError("demon approve must be run by a person in an interactive terminal")
    summary = approval_summary(project, target_id)
    reviews = _reviews_for(project, target_id)
    level = project.config.review.promotion_level
    path = target_path(project, target_id)
    if path is None or not path.is_file():
        raise ApproveError(f"unknown target {target_id}")
    rel = path.relative_to(project.root).as_posix()
    if gitutil.git(project.root, "status", "--porcelain", "--", str(path)):
        raise ApproveError(f"{rel} has uncommitted changes; commit it and get it "
                           "reviewed before approving")
    if not review_qualifies(project, target_id, path, reviews):
        raise ApproveError(f"no passed review of {target_id} at level {level} or higher "
                           f"postdates the last change to {rel}; review it again")
    if not target_id.startswith("C-"):
        problems = verdict_problems(project, StudyMeta(**read_yaml(path)))
        if problems:
            raise ApproveError("cannot approve this verdict: " + "; ".join(problems))
    print(summary)
    if input_fn(f"Type 'yes' to approve {target_id}: ").strip() != "yes":
        raise ApproveError("aborted: approval not given")
    return gitutil.commit(
        project.root, [], f"approve: {target_id}",
        {"Demon-Approved": target_id, "Demon-Approver": gitutil.user_name(project.root)},
        allow_empty=True, sign=project.config.require_signed_approvals,
        verify=False)  # an empty bookkeeping commit: nothing for the hook to check
