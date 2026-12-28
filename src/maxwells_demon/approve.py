"""Human sign-off: a verdict or claim promotion only counts once a person approves it."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from maxwells_demon import cache, gitutil
from maxwells_demon.checks.claims import (approval_commits, committed_review_records,
                                          committed_reviews,
                                          review_qualifies, target_path, verdict_problems)
from maxwells_demon.checks.prereg import lock_provenance, prereg_integrity
from maxwells_demon.checks.records import RunRecord, load_runs
from maxwells_demon.frontmatter import read_md, read_yaml
from maxwells_demon.lock import lock_commit
from maxwells_demon.model.claim import Claim
from maxwells_demon.model.review import Review
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.project import Project
from maxwells_demon.transitions import _verdict_md_problem

_STUDY_ID = re.compile(r"^S-\d+$")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")  # a paper slug (new.SLUG)
MAX_LINES = 80
SECTION_LINES = 15
AMENDMENT_LINES = 5
VERDICT_LINES = 20
OUTPUT_LINES = 20
TEXT_BYTES = 2048


class ApproveError(Exception):
    pass


def _reviews_for(project: Project, target_id: str) -> list[tuple[Path, Review]]:
    found: list[tuple[Path, Review]] = []
    for path in sorted(project.studies_dir.glob("*/reviews/*.md")):
        try:
            meta, _ = read_md(path)
            if isinstance(meta, dict) and meta.get("target") == target_id:
                found.append((path, Review(**meta)))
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


def _rel(project: Project, p: Path) -> str:
    return p.relative_to(project.root).as_posix()


def _review_lines(project: Project, target_id: str) -> list[str]:
    reviews = _reviews_for(project, target_id)
    if not reviews:
        return ["Reviews: none"]
    committed = {r.path.resolve() for r in committed_review_records(project, target_id)}
    lines = ["Reviews:"]
    for path, r in reviews:
        tag = "" if path.resolve() in committed else " [uncommitted: does not count]"
        lines.append(f"  {r.id} {r.level} {r.result} "
                     f"(fatal={r.findings.fatal}, major={r.findings.major}) "
                     f"{_rel(project, path)}{tag}")
    return lines


def _trim(lines: list[str]) -> list[str]:
    while lines and not lines[0].strip():
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    return lines


def _capped(lines: list[str], limit: int, where: str) -> list[str]:
    out = [f"  {ln}" for ln in lines[:limit]]
    if len(lines) > limit:
        out.append(f"  … ({len(lines) - limit} more lines in {where})")
    return out


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        return None


def _decode(data: bytes | None) -> str | None:
    if data is None:
        return None
    try:
        return data.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return None


def _prereg_lines(project: Project, sdir: Path, sid: str) -> list[str]:
    """The prediction and falsification criterion as locked by the Demon-Lock commit
    (never the working copy, which may have been edited since)."""
    prereg = sdir / "prereg.md"
    where = _rel(project, prereg)
    lock = lock_commit(project, sid)
    if lock is not None:
        text = _decode(gitutil.show_bytes(project.root, lock, where))
        source = f"locked in {lock[:12]}"
    else:
        text = _read_text(prereg)
        source = "NOT LOCKED"
    if text is None:
        return [f"Predictions: {where} is missing or unreadable ({source})"]
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.split("\n"):
        if line.startswith("## "):
            current = line[3:].strip()
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    out: list[str] = []
    for heading in ("Predictions", "Falsification criterion"):
        body = _trim(sections.get(heading, []))
        out.append(f"{heading} ({where}, {source}):" + ("" if body else " (empty)"))
        out += _capped(body, SECTION_LINES, where)
    return out


def _strip_front(text: str) -> str:
    if text.startswith("---\n"):
        end = text.find("\n---\n", 3)
        if end != -1:
            return text[end + 5:]
    return text


def _locked_amendment(project: Project, sdir: Path, sid: str, aid: str):
    """(path, text, source) of an amendment as its Demon-Lock commit stored it."""
    lock = lock_commit(project, sid, aid)
    adir = _rel(project, sdir / "amendments")
    if lock is not None:
        names = gitutil.git(project.root, "diff-tree", "--no-commit-id", "--name-only",
                            "-r", "--root", lock).splitlines()
        for name in names:
            if name.startswith(f"{adir}/{aid}-") and name.endswith(".md"):
                return (name, _decode(gitutil.show_bytes(project.root, lock, name)),
                        f"locked in {lock[:12]}")
    files = sorted((sdir / "amendments").glob(f"{aid}-*.md"))
    if not files:
        return None, None, "NOT LOCKED"
    return _rel(project, files[0]), _read_text(files[0]), "NOT LOCKED"


def _amendment_lines(project: Project, sdir: Path, s: StudyMeta) -> list[str]:
    if not s.amendments:
        return ["Amendments: none"]
    out = ["Amendments:"]
    for a in s.amendments:
        where, text, source = _locked_amendment(project, sdir, s.id, a.id)
        out.append(f"  {a.id} hash={a.hash} results_seen={a.results_seen} ({source})")
        if text is None:
            out.append("    (amendment file missing or unreadable)")
            continue
        body_lines = _trim(_strip_front(text).split("\n"))
        out += [f"    {ln}" for ln in body_lines[:AMENDMENT_LINES]]
        if len(body_lines) > AMENDMENT_LINES:
            out.append(f"    … ({len(body_lines) - AMENDMENT_LINES} more lines in {where})")
    return out


def _verdict_lines(project: Project, sdir: Path) -> list[str]:
    path = sdir / "verdict.md"
    where = _rel(project, path)
    text = _read_text(path) if path.is_file() else None
    if text is None:
        return [f"verdict.md: missing ({where})"]
    dirty = gitutil.git(project.root, "status", "--porcelain", "--", str(path))
    head = f"verdict.md ({where})" + (" [uncommitted changes]" if dirty else "") + ":"
    return [head, *_capped(_trim(text.split("\n")), VERDICT_LINES, where)]


def _output_bytes(project: Project, run: RunRecord, name: str, digest: str):
    """(bytes or None, size or None) of one run output, as recorded."""
    if name in run.model.stored_only:
        obj = cache.object_path(project, digest)
        return None, (obj.stat().st_size if obj.is_file() else None)
    f = run.run_dir / "outputs" / name
    # Prefer the committed bytes: a later edit of the working copy is not the result.
    data = gitutil.show_bytes(project.root, "HEAD", _rel(project, f))
    if data is None and f.is_file():
        data = f.read_bytes()
    return data, (len(data) if data is not None else None)


def _output_lines(project: Project, run: RunRecord) -> list[str]:
    out = [f"  outputs of {run.model.run_id}:" + ("" if run.model.outputs else " none")]
    for name, digest in sorted(run.model.outputs.items()):
        data, size = _output_bytes(project, run, name, digest)
        text = None
        if data is not None and len(data) <= TEXT_BYTES and b"\0" not in data:
            try:
                text = data.decode("utf-8").replace("\r\n", "\n")
            except UnicodeDecodeError:
                text = None
        if text is None:
            out.append(f"    {name} ({size} bytes)" if size is not None
                       else f"    {name} (missing)")
            continue
        body = _trim(text.split("\n"))
        out.append(f"    {name}:")
        out += [f"      {ln}" for ln in body[:OUTPUT_LINES]]
        if len(body) > OUTPUT_LINES:
            out.append(f"      … ({len(body) - OUTPUT_LINES} more lines)")
    return out


def _cap(lines: list[str], folder: str) -> str:
    if len(lines) > MAX_LINES:
        lines = lines[:MAX_LINES - 1] + [f"… truncated; see {folder}"]
    return "\n".join(lines)


def _counts(run: RunRecord, lock_hash: str | None) -> bool:
    return (not run.error and run.model.exit_code == 0 and run.model.mode == "confirmatory"
            and run.model.lock_hash is not None and run.model.lock_hash == lock_hash)


def _claim_study(c: Claim) -> str | None:
    sid = c.source.get("study")
    return sid if isinstance(sid, str) and _STUDY_ID.match(sid) else None


def _study_problems(project: Project, sdir: Path, s: StudyMeta,
                    is_target: bool) -> list[str]:
    """Why the person would not be seeing the study as locked and committed."""
    root = project.root
    paths = [sdir / "prereg.md", sdir / "amendments", sdir / "verdict.md"]
    dirty = gitutil.git(root, "status", "--porcelain", "--", *[str(p) for p in paths])
    out = []
    if dirty:
        out.append("uncommitted changes to the preregistration, amendments or verdict.md "
                   "(commit or revert them first):\n" + dirty)
    if is_target and s.mode != "exploratory":  # a hand edit may have skipped analysed
        problem = _verdict_md_problem(project, s.id, sdir)
        if problem:
            out.append(problem)
    where = _rel(project, sdir) + "/"
    for f in [*prereg_integrity(project), *lock_provenance(project)]:
        if f.level == "error" and (f.path + "/").startswith(where):
            out.append(f"{f.rule} {f.path}: {f.message}")
    return out


def approval_summary(project: Project, target_id: str) -> str:
    reviews = _review_lines(project, target_id)
    if target_id.startswith("C-"):
        path = project.claims_dir / f"{target_id}.md"
        if not path.is_file():
            raise ApproveError(f"unknown claim {target_id}")
        try:
            c = Claim(**read_md(path)[0])
        except Exception as e:
            raise ApproveError(f"malformed claim {target_id}: {' '.join(str(e).split())}") from e
        lines = [
            f"Claim {c.id}: {c.statement}",
            f"Status: {c.status}",
            f"Values: {c.values}",
            f"Source: {c.source}",
        ]
        sid, run_id = _claim_study(c), c.source.get("run")
        sdir = _study_dir(project, sid) if sid else None
        run_lines: list[str] = []
        if sdir is not None:
            lines += _prereg_lines(project, sdir, sid)
            if run_id:
                run = next((r for r in load_runs(project) if r.study_id == sid
                            and r.run_dir.name == run_id), None)
                if run is None or run.error:
                    run_lines.append(f"Run {run_id}: not found or unreadable")
                else:
                    run_lines.append(f"Run {run_id} {run.model.mode} "
                                     f"exit {run.model.exit_code}")
                    run_lines += _output_lines(project, run)
        # reviews before the (possibly long) outputs, so the cap never hides them
        lines += reviews + run_lines
        return _cap(lines, _rel(project, sdir) if sdir is not None else _rel(project, path))
    sdir = _study_dir(project, target_id)
    if sdir is None:
        raise ApproveError(f"unknown target {target_id}")
    try:
        s = StudyMeta(**read_yaml(sdir / "study.yaml"))
    except Exception as e:
        raise ApproveError(f"malformed study {target_id}: {' '.join(str(e).split())}") from e
    run_lines: list[str] = []
    counted: list[RunRecord] = []
    for r in load_runs(project):
        if r.study_id != s.id:
            continue
        if r.error:
            run_lines.append(f"  {r.run_dir.name} (unreadable metadata: {r.error})")
            continue
        run_lines.append(f"  {r.run_dir.name} {r.model.mode} exit {r.model.exit_code}")
        if _counts(r, s.lock_hash):
            counted.append(r)
    lines = [
        f"Study {s.id}: {s.question}",
        f"Status: {s.status} (mode {s.mode})",
        f"Verdict: {s.verdict}",
        f"Prereg: {_rel(project, sdir / 'prereg.md')}",
        f"Lock hash: {s.lock_hash}",
        *_prereg_lines(project, sdir, s.id),
        *_amendment_lines(project, sdir, s),
        *_verdict_lines(project, sdir),
        "Runs:" + ("" if run_lines else " none"), *run_lines,
        *reviews,  # before the (possibly long) outputs, so the cap never hides them
    ]
    if counted:
        lines.append("Results (successful confirmatory runs under the current lock):")
        for r in counted:
            lines += _output_lines(project, r)
    return _cap(lines, _rel(project, sdir))


def _approve_paper(project: Project, slug: str, input_fn) -> str:
    """One sign-off for a paper and the studies and claims it lists."""
    from maxwells_demon.checks.paper_review import qualifying_review, review_problem
    from maxwells_demon.papers import get_paper
    if problem := review_problem(project, slug):
        raise ApproveError(problem)
    rec = get_paper(project, slug)
    lines = [f"Paper {slug}: {rec.model.title}",
             f"Review: {qualifying_review(project, slug)}"]
    problems: list[str] = []
    runs = load_runs(project)
    for r in committed_review_records(project, slug):
        rv = r.model
        lines.append(f"  {rv.id} {rv.level} {rv.result} by {rv.by} ({rv.reviewer}): "
                     f"fatal={rv.findings.fatal}, major={rv.findings.major}, "
                     f"minor={rv.findings.minor} {_rel(project, r.path)}")
    for sid in rec.model.studies:
        sdir = _study_dir(project, sid)
        if sdir is None:
            problems.append(f"no study {sid}")
            continue
        s = StudyMeta(**read_yaml(sdir / "study.yaml"))
        problems += verdict_problems(project, s)
        problems += _study_problems(project, sdir, s, True)
        lines += ["", f"Study {sid} ({s.status}): {s.verdict}",
                  *_prereg_lines(project, sdir, sid), *_amendment_lines(project, sdir, s),
                  *_verdict_lines(project, sdir),
                  "Results (successful confirmatory runs under the current lock):"]
        for r in runs:
            if r.study_id == s.id and _counts(r, s.lock_hash):
                lines += _output_lines(project, r)
    lines.append("")
    for cid in rec.model.claims:
        path = project.claims_dir / f"{cid}.md"
        if not path.is_file():
            problems.append(f"no claim {cid}")
            continue
        c = Claim(**read_md(path)[0])
        lines.append(f"Claim {cid} ({c.status}): {c.statement}")
        tied = c.source.get("values") or {}
        lines += [f"  {n} = {v}  ({tied.get(n, 'typed by hand')})" for n, v in c.values.items()]
    if problems:
        raise ApproveError("cannot approve: " + "; ".join(problems))
    print("\n".join(lines))
    return _sign(project, slug, input_fn)


def _sign(project: Project, target_id: str, input_fn) -> str:
    if input_fn(f"Type 'yes' to approve {target_id}: ").strip() != "yes":
        raise ApproveError("aborted: approval not given")
    return gitutil.commit(
        project.root, [], f"approve: {target_id}",
        {"Demon-Approved": target_id, "Demon-Approver": gitutil.user_name(project.root)},
        allow_empty=True, sign=project.config.require_signed_approvals,
        verify=False)  # an empty bookkeeping commit: nothing for the hook to check


def latest_approval(project: Project, target_id: str) -> str | None:
    commits = approval_commits(project, target_id)
    return commits[0] if commits else None


def approve(project: Project, target_id: str, *, stdin=sys.stdin, input_fn=input) -> str:
    if not stdin.isatty():
        raise ApproveError("demon approve must be run by a person in an interactive terminal")
    if (not target_id.startswith(("C-", "S-")) and _SLUG.match(target_id)
            and (project.root / "papers" / target_id).is_dir()):
        if project.config.review.policy == "paper":
            return _approve_paper(project, target_id, input_fn)
        level = project.config.review.external_level
        raise ApproveError(f"papers are not approved; {target_id} needs an {level} review, "
                           "then demon export")
    summary = approval_summary(project, target_id)
    all_reviews = _reviews_for(project, target_id)
    level = project.config.review.promotion_level
    path = target_path(project, target_id)
    if path is None or not path.is_file():
        raise ApproveError(f"unknown target {target_id}")
    rel = _rel(project, path)
    if gitutil.git(project.root, "status", "--porcelain", "--", str(path)):
        raise ApproveError(f"{rel} has uncommitted changes; commit it and get it "
                           "reviewed before approving")
    study = None
    if not target_id.startswith("C-"):
        study = StudyMeta(**read_yaml(path))
        if study.status != "closed":
            raise ApproveError(f"{target_id} is {study.status}; close it first: "
                               f"demon study close {target_id}")
    # Only committed review files count: one that exists only in the working tree
    # (or was edited since it was committed) satisfies nothing.
    reviews = committed_reviews(project, target_id)
    if not review_qualifies(project, target_id, path, reviews):
        hint = ""
        if len(reviews) < len(all_reviews):
            hint = " (an uncommitted review counts for nothing: commit it)"
        raise ApproveError(f"no committed passed review of {target_id} at level {level} "
                           f"or higher postdates the last change to {rel}; "
                           f"review it again{hint}")
    if study is not None:
        problems = verdict_problems(project, study)
        if problems:
            raise ApproveError("cannot approve this verdict: " + "; ".join(problems))
    if study is not None:
        sdir = path.parent
    else:
        sid = _claim_study(Claim(**read_md(path)[0]))
        sdir = _study_dir(project, sid) if sid else None
    if sdir is not None:
        try:
            smeta = StudyMeta(**read_yaml(sdir / "study.yaml"))
        except Exception as e:
            raise ApproveError(f"malformed study {_rel(project, sdir)}: "
                               f"{' '.join(str(e).split())}") from e
        problems = _study_problems(project, sdir, smeta, study is not None)
        if problems:
            raise ApproveError("cannot approve: " + "; ".join(problems))
    print(summary)
    return _sign(project, target_id, input_fn)
