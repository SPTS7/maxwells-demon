"""Study transitions after the runs: running -> analysed -> reviewed -> closed.

Each step edits only `study.yaml` and commits it alone with a `Demon-Transition`
trailer. Exploratory studies skip analysis and review and close directly.
"""

from __future__ import annotations

from typing import Literal

from maxwells_demon import gitutil
from maxwells_demon.checks.claims import CONFIRMING, review_qualifies, verdict_problems
from maxwells_demon.checks.records import study_dirs
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.project import Project

TRAILER = "Demon-Transition"
Target = Literal["analysed", "reviewed", "closed"]
_EXPLORATORY_FROM = ("draft", "running", "analysed")


class TransitionError(RuntimeError):
    """A transition precondition failed; nothing was changed."""


def _rel(project: Project, p) -> str:
    return p.relative_to(project.root).as_posix()


def _verdict_md_problem(project: Project, sid: str, sdir) -> str | None:
    path = sdir / "verdict.md"
    rel = _rel(project, path)
    hint = f"write {rel} (what the runs show against the prediction) and commit it"
    if not path.is_file():
        return f"{sid} has no {rel}; {hint}"
    root = project.root
    if not gitutil.git(root, "ls-files", "--", str(path)) or gitutil.git(
            root, "status", "--porcelain", "--", str(path)):
        return f"{rel} has uncommitted changes; commit it first"
    data = gitutil.show_bytes(root, "HEAD", rel)
    if data is None or not data.strip():
        return f"{rel} is empty; {hint}"
    return None


def _check_errors(project: Project) -> list[str]:
    # The transition commit skips the pre-commit hook, so run its checks here instead,
    # on the tree as it will be committed (study.yaml already written).
    from maxwells_demon.checks import run_checks
    return [f"{f.level.upper()} {f.rule} {f.path}: {f.message}"
            for f in run_checks(project, fast=True) if f.level == "error"]


def _plan(project: Project, sid: str, sdir, meta: StudyMeta, to: str,
          verdict: str | None) -> dict:
    """The keys to change, or a TransitionError naming what is missing."""
    level = project.config.review.promotion_level
    status = meta.status
    if meta.mode == "exploratory":
        if to != "closed":
            raise TransitionError(f"exploratory studies close directly: demon study close {sid}")
        if verdict not in (None, "exploratory"):
            raise TransitionError(f"{sid} is exploratory; its verdict is 'exploratory', "
                                  f"not {verdict!r}")
        if status not in _EXPLORATORY_FROM:
            raise TransitionError(f"{sid} is {status}; an exploratory study closes from "
                                  "draft, running or analysed")
        return {"status": "closed", "verdict": "exploratory"}
    if to == "closed" and project.config.review.policy == "paper":
        # One step: the paper's review covers the study.
        if status not in ("running", "analysed", "reviewed"):
            raise TransitionError(f"{sid} is {status}; close follows a successful "
                                  f"confirmatory run: demon run {sid} -- <command>")
        verdict = verdict or meta.verdict
        if verdict not in CONFIRMING:
            raise TransitionError(f"{sid} needs a verdict: demon study close {sid} --verdict "
                                  "supported|refuted|inconclusive")
        if meta.verdict not in (None, verdict):
            raise TransitionError(f"{sid} already has the verdict {meta.verdict!r}")
        problem = _verdict_md_problem(project, sid, sdir)
        problems = [problem] if problem else verdict_problems(
            project, meta.model_copy(update={"status": "closed", "verdict": verdict}))
        if problems:
            raise TransitionError("; ".join(problems))
        return {"status": "closed", "verdict": verdict}
    if to == "analysed":
        if status != "running":
            raise TransitionError(
                f"{sid} is {status}; analysed follows running (a successful confirmatory "
                f"run of the locked study: demon run {sid} -- <command>)")
        if verdict not in CONFIRMING:
            raise TransitionError(
                f"{sid} needs a verdict: demon study analysed {sid} --verdict "
                "supported|refuted|inconclusive")
        problem = _verdict_md_problem(project, sid, sdir)
        if problem:
            raise TransitionError(problem)
        candidate = meta.model_copy(update={"status": "analysed", "verdict": verdict})
        problems = verdict_problems(project, candidate)
        if problems:
            raise TransitionError("; ".join(problems) + f"; run: demon run {sid} -- <command>")
        return {"status": "analysed", "verdict": verdict}
    if to == "reviewed":
        if status != "analysed":
            raise TransitionError(f"{sid} is {status}; reviewed follows analysed: "
                                  f"demon study analysed {sid} --verdict <verdict>")
        if not review_qualifies(project, sid):
            raise TransitionError(f"{sid} has no passed {level} review after its last change; "
                                  f"run: demon new review {sid} --level {level} "
                                  "(and commit the review once it has passed)")
        return {"status": "reviewed"}
    if to == "closed":
        if status != "reviewed":
            raise TransitionError(f"{sid} is {status}; close follows reviewed: "
                                  f"demon study reviewed {sid}")
        # Still true? A substantive edit since `reviewed` would leave it unapprovable.
        if not review_qualifies(project, sid):
            raise TransitionError(f"{sid} has no passed {level} review after its last change; "
                                  f"run: demon new review {sid} --level {level}")
        problems = verdict_problems(project, meta.model_copy(update={"status": "closed"}))
        if problems:
            raise TransitionError("; ".join(problems))
        return {"status": "closed"}
    raise TransitionError(f"unknown transition {to!r}; use analysed, reviewed or closed")


def advance(project: Project, study_id: str, to: Target, verdict: str | None = None) -> str:
    """Move `study_id` to `to`, committing only its study.yaml. Returns the commit hash."""
    sdir = study_dirs(project).get(study_id)
    if sdir is None or not (sdir / "study.yaml").is_file():
        raise TransitionError(f"no study {study_id}")
    yaml_path = sdir / "study.yaml"
    rel = _rel(project, yaml_path)
    if gitutil.git(project.root, "status", "--porcelain", "--", str(yaml_path)):
        raise TransitionError(f"{rel} has uncommitted changes; commit or revert them first")
    try:
        meta = StudyMeta(**read_yaml(yaml_path))
    except Exception as e:
        raise TransitionError(f"malformed {rel}: {' '.join(str(e).split())}") from e
    changes = _plan(project, study_id, sdir, meta, to, verdict)
    original = yaml_path.read_bytes()
    data = read_yaml(yaml_path)
    data.update(changes)
    write_yaml(yaml_path, data)
    try:
        errors = _check_errors(project)
    except BaseException:
        yaml_path.write_bytes(original)
        raise
    if errors:
        yaml_path.write_bytes(original)
        raise TransitionError("`demon check --fast` fails; fix these first, nothing "
                              "changed:\n" + "\n".join(errors))
    try:
        # Preflighted above and only demon's own file: skip the hook.
        return gitutil.commit(project.root, [yaml_path], f"study: {study_id} {to}",
                              {TRAILER: f"{study_id} {to}"}, verify=False)
    except gitutil.GitError as e:
        yaml_path.write_bytes(original)
        try:
            gitutil.git(project.root, "reset", "-q", "--", str(yaml_path))
        except gitutil.GitError:
            pass
        raise TransitionError(f"transition commit failed, nothing changed: {e}") from e
