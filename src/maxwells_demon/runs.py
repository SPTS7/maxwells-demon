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
        if study.status == "preregistered":
            # Committed before the key is computed so the tree is stable across runs.
            data = read_yaml(meta_path)
            data["status"] = "running"
            write_yaml(meta_path, data)
            gitutil.commit(root, [meta_path], f"run: start {study_id}",
                           {"Demon-Study": study_id})

    params_path = sdir / "params.yaml"
    params = read_yaml(params_path) if params_path.is_file() else {}
    seed = params.get("seed")
    code_commit = gitutil.head(root)
    key = cache.cache_key(project, command, params, lock_hash)
    mode = "exploratory" if exploratory else "confirmatory"
    store = project.store_dir / key
    large = project.config.large_file_bytes
    started = _now()

    hit = None if no_cache else cache.lookup(project, key)
    # Defence in depth: provenance must match whatever the key says, and the
    # stored bytes must still be the ones that were recorded.
    if hit is not None and (hit.lock_hash != lock_hash or hit.mode != mode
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
        exit_code = subprocess.run(command, cwd=root, env=env).returncode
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
        env_hash=cache.env_hash(project), lock_hash=lock_hash, cache_key=key,
        cache_hit_of=hit.run_id if hit is not None else None,
        started=started, finished=_now(), exit_code=exit_code,
        outputs=outputs, stored_only=big)
    (rdir / "metadata.json").write_text(
        json.dumps(meta.model_dump(mode="json"), indent=2) + "\n",
        encoding="utf-8", newline="\n")

    if tmp is not None:
        if exit_code == 0:
            if store.exists():
                shutil.rmtree(store)
            tmp.rename(store)
            cache.record(project, meta)
        else:
            shutil.rmtree(tmp, ignore_errors=True)

    gitutil.commit(root, [rdir], f"run: {study_id} {run_id}", {TRAILER: run_id})
    if exit_code != 0:
        raise RunError(f"command exited with status {exit_code} (run {run_id})")
    return meta
