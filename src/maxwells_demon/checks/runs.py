"""Run rules: metadata completeness and confirmatory runs strictly after the lock."""
from maxwells_demon import gitutil
from maxwells_demon.cache import file_sha256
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

    studies = {r.model.id: r.model for r in load_records(project)
               if r.kind == "study" and not r.error}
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
        study = studies.get(r.study_id)
        if m.mode == "confirmatory" and study is not None:
            current = [f"{a.id}:{a.hash}" for a in study.amendments]
            if m.amendments != current[:len(m.amendments)]:
                bad(r.rel, f"run {m.run_id} records amendments the study does not have")
    return out


@register("run-outputs")
def run_outputs(project) -> list[Finding]:
    """Committed outputs must be byte-for-byte the ones the run recorded."""
    out = []
    for r in load_runs(project):
        if r.error:
            continue  # run-metadata reports it
        m = r.model
        odir = r.run_dir / "outputs"

        def bad(msg):
            out.append(Finding("error", "run-outputs", r.rel, f"{m.run_id}: {msg}"))

        expected = {rel: h for rel, h in m.outputs.items() if rel not in m.stored_only}
        for rel, h in sorted(expected.items()):
            f = odir / rel
            if not f.is_file():
                bad(f"output {rel} is missing")
            elif file_sha256(f) != h:
                bad(f"output {rel} was modified (hash differs from metadata.json)")
        if odir.is_dir():
            for f in sorted(odir.rglob("*")):
                rel = f.relative_to(odir).as_posix()
                if f.is_file() and rel not in expected:
                    bad(f"extra file {rel} in outputs/ is not a recorded output")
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
