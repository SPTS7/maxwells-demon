"""Run rules: metadata completeness and confirmatory runs strictly after the lock."""
from maxwells_demon import gitutil
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import load_records, load_runs
from maxwells_demon.lock import lock_commit
from maxwells_demon.runs import TRAILER as RUN_TRAILER

MODES = ("confirmatory", "exploratory")


@register("run-metadata")
def run_metadata(project) -> list[Finding]:
    out = []

    def bad(path, msg):
        out.append(Finding("error", "run-metadata", path, msg))

    for r in load_runs(project):
        if r.error:
            bad(r.rel, r.error)
            continue
        m = r.model
        if m.run_id != r.run_dir.name:
            bad(r.rel, f"run_id {m.run_id} does not match folder {r.run_dir.name}")
        if m.study != r.study_id:
            bad(r.rel, f"study {m.study} does not match owning study {r.study_id}")
        if m.mode not in MODES:
            bad(r.rel, f"mode {m.mode!r} is not one of {', '.join(MODES)}")
        if m.mode == "confirmatory" and m.dirty:
            bad(r.rel, "confirmatory run was made from a dirty working tree")
    return out


def _ancestor(project, a: str, b: str) -> bool | None:
    try:
        return gitutil.is_ancestor(project.root, a, b)
    except gitutil.GitError:
        return None


@register("run-order", fast=False)
def run_order(project) -> list[Finding]:
    out = []
    studies = {r.model.id: r.model for r in load_records(project)
               if r.kind == "study" and not r.error}
    lock_commits: dict[str, str | None] = {}
    for r in load_runs(project):
        if r.error or r.model.mode != "confirmatory":
            continue
        m = r.model

        def bad(msg):
            out.append(Finding("error", "run-order", r.rel, f"{m.run_id}: {msg}"))

        study = studies.get(r.study_id)
        if study is None:
            continue  # schema reports an unreadable study.yaml
        if study.lock_hash is None or m.lock_hash != study.lock_hash:
            bad(f"lock_hash {m.lock_hash} does not match the study lock_hash {study.lock_hash}")
            continue
        if r.study_id not in lock_commits:
            lock_commits[r.study_id] = lock_commit(project, r.study_id)
        lock = lock_commits[r.study_id]
        if lock is None:
            bad(f"no Demon-Lock commit for {r.study_id}")
            continue
        run_commits = gitutil.commits_with_trailer(project.root, RUN_TRAILER, m.run_id)
        if not run_commits:
            bad("no Demon-Run commit records this run")
            continue
        for label, sha in (("code commit", m.commit), ("Demon-Run commit", run_commits[-1])):
            ok = _ancestor(project, lock, sha)
            if ok is None:
                bad(f"{label} {sha} is not a known commit")
                break
            if not ok:
                bad(f"{label} {sha[:12]} does not descend from the lock commit {lock[:12]} "
                    "(run made before the prediction was locked)")
                break
    return out
