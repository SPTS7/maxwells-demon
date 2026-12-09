"""Run a study command with provenance, going through the content-addressed cache."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from maxwells_demon import cache, gitutil
from maxwells_demon.checks import run_checks
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.lock import prereg_hash
from maxwells_demon.model.run import RunMetadata
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.project import Project

TRAILER = "Demon-Run"


class RunError(RuntimeError):
    """A run precondition failed, or the command failed."""


def _study_dir(project: Project, study_id: str) -> Path:
    for d in sorted(project.studies_dir.glob(f"{study_id}-*")):
        if d.is_dir():
            return d
    raise RunError(f"no study folder for {study_id}")


def _hash_outputs(out_dir: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for f in sorted(out_dir.rglob("*")):
        if f.is_file():
            result[f.relative_to(out_dir).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
    return result


def _new_run_id(sdir: Path, key: str) -> str:
    t = datetime.now(timezone.utc)
    while True:
        rid = f"R-{t.strftime('%Y%m%d-%H%M%S')}-{key[:6]}"
        if not (sdir / "runs" / rid).exists():
            return rid
        t += timedelta(seconds=1)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_study(project: Project, study_id: str, command: list[str],
              exploratory: bool = False, no_cache: bool = False) -> RunMetadata:
    sdir = _study_dir(project, study_id)
    root = project.root
    meta_path = sdir / "study.yaml"
    study = StudyMeta(**read_yaml(meta_path))
    if not command:
        raise RunError("no command given")

    lock_hash: str | None = None
    if exploratory:
        dirty = not gitutil.is_clean(root)
    else:
        if study.lock_hash is None:
            raise RunError(f"{study_id} is not locked; run `demon lock {study_id}` first")
        if study.mode != "confirmatory":
            raise RunError(f"{study_id} is an exploratory study; use --exploratory")
        if prereg_hash(sdir / "prereg.md") != study.lock_hash:
            raise RunError("prereg.md changed since lock — write an amendment")
        if not gitutil.is_clean(root):
            raise RunError("working tree is not clean; commit or stash before a confirmatory run")
        lock_hash = study.lock_hash
        dirty = False

    # Preflight: the run commit skips the pre-commit hook, so refuse up front (before
    # anything executes) if the tree would fail it; finished results are never at risk.
    errors = [f for f in run_checks(project, fast=True) if f.level == "error"]
    if errors:
        lines = "\n".join(f"{f.level.upper()} {f.rule} {f.path}: {f.message}" for f in errors)
        raise RunError("`demon check --fast` fails; fix these before running "
                       "(nothing was executed):\n" + lines)

    params_path = sdir / "params.yaml"
    params = read_yaml(params_path) if params_path.is_file() else {}
    seed = params.get("seed")
    code_commit = gitutil.head(root)
    env_digest = cache.env_hash(project)
    key = cache.cache_key(project, command, params, lock_hash, study_id, env_digest)
    mode = "exploratory" if exploratory else "confirmatory"
    store = project.store_dir / key
    large = project.config.large_file_bytes
    started = _now()

    # A dirty tree can't be keyed reliably (untracked files, binary edits): never
    # look up or record; a false hit is worse than a rerun.
    use_cache = not no_cache and not dirty
    hit = cache.lookup(project, key) if use_cache else None
    # Defence in depth: provenance must match whatever the key says, and the
    # stored bytes must still be the ones that were recorded.
    if hit is not None and (hit.lock_hash != lock_hash or hit.mode != mode
                            or hit.study != study_id
                            or _hash_outputs(store) != hit.outputs):
        hit = None

    exit_code = 0
    tmp: Path | None = None
    if hit is not None:
        print(f"cache hit: reusing {hit.run_id}")
        src = store
    else:
        project.store_dir.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=f"{key}.tmp-", dir=project.store_dir))
        env = dict(os.environ, DEMON_PARAMS=str(params_path.resolve()),
                   DEMON_RUN_DIR=str(tmp.resolve()), DEMON_STUDY=study_id)
        try:
            exit_code = subprocess.run(command, cwd=root, env=env).returncode
        except OSError as e:  # missing or non-executable program: nothing ran
            shutil.rmtree(tmp, ignore_errors=True)
            raise RunError(f"cannot execute {command[0]!r}: {e.strerror or e}") from e
        src = tmp

    outputs = _hash_outputs(src)
    big = sorted(rel for rel in outputs if (src / rel).stat().st_size > large)
    if exit_code != 0:
        # Failed runs keep no store; large outputs are dropped with it.
        outputs = {r: h for r, h in outputs.items() if r not in big}
        big = []

    run_id = _new_run_id(sdir, key)
    rdir = sdir / "runs" / run_id
    rdir.mkdir(parents=True)
    for rel in outputs:
        if rel in big:
            continue
        dest = rdir / "outputs" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / rel, dest)

    meta = RunMetadata(
        run_id=run_id, study=study_id, mode=mode, command=list(command), params=params,
        seed=seed if isinstance(seed, int) else None, commit=code_commit, dirty=dirty,
        env_hash=env_digest, lock_hash=lock_hash, cache_key=key,
        cache_hit_of=hit.run_id if hit is not None else None,
        started=started, finished=_now(), exit_code=exit_code,
        outputs=outputs, stored_only=big)
    (rdir / "metadata.json").write_text(
        json.dumps(meta.model_dump(mode="json"), indent=2) + "\n",
        encoding="utf-8", newline="\n")

    paths = [rdir]
    original_study_yaml: bytes | None = None
    if not exploratory and study.status == "preregistered":
        original_study_yaml = meta_path.read_bytes()
        data = read_yaml(meta_path)
        data["status"] = "running"
        write_yaml(meta_path, data)
        paths.append(meta_path)
    try:
        # Preflighted above and only demon-generated paths: skip the hook.
        gitutil.commit(root, paths, f"run: {study_id} {run_id}", {TRAILER: run_id},
                       verify=False)
    except gitutil.GitError as e:
        if original_study_yaml is not None:
            meta_path.write_bytes(original_study_yaml)
        try:
            gitutil.git(root, "reset", "-q", "--", *[str(p) for p in paths])
        except gitutil.GitError:
            pass
        shutil.rmtree(rdir, ignore_errors=True)
        kept = ""
        if tmp is not None:
            # Never throw away a finished run's results: park them outside the cache.
            failed = project.store_dir / f"failed-{run_id}"
            tmp.rename(failed)
            kept = f"; outputs kept in {failed}"
        raise RunError(f"could not commit run {run_id}: {e}{kept}") from e

    if tmp is not None:
        if exit_code != 0:
            shutil.rmtree(tmp, ignore_errors=True)
        elif dirty:
            # Kept for stored_only files, but never a cache entry.
            tmp.rename(project.store_dir / f"{key}.dirty-{run_id}")
        else:
            if store.exists():
                shutil.rmtree(store)
            tmp.rename(store)
            cache.record(project, meta)
    if exit_code != 0:
        raise RunError(f"command exited with status {exit_code} (run {run_id})")
    return meta
