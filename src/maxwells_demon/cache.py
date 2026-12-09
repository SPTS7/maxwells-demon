"""Content-addressed run cache.

A cached result may only be reused when everything that could change it is
identical: command, params, code tree, environment, and the preregistration
lock. The lock hash is part of the key, so a result computed before a
prediction was locked can never be reused as confirmation of it.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import sys
from pathlib import Path

from maxwells_demon import gitutil
from maxwells_demon.model.run import RunMetadata
from maxwells_demon.project import Project


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def env_hash(project: Project) -> str:
    """Hash of the declared environment: uv.lock if present; else pyproject.toml
    plus any requirements*.txt; else the Python version and installed packages
    of the current interpreter. Never an empty or failed output."""
    root = project.root
    lock = root / "uv.lock"
    if lock.is_file():
        return _sha(lock.read_bytes())
    files = [root / "pyproject.toml", *sorted(root.glob("requirements*.txt"))]
    present = [f for f in files if f.is_file()]
    if present:
        return _sha(b"".join(f.read_bytes() for f in present))
    pkgs = sorted({f"{d.metadata['Name']}=={d.version}"
                   for d in importlib.metadata.distributions()
                   if d.metadata["Name"]})
    return _sha("\n".join([sys.version, *pkgs]).encode("utf-8"))


def cache_key(project: Project, command: list[str], params: dict,
              lock_hash: str | None, study_id: str, env: str | None = None) -> str:
    """Key over command, params, study, lock, tracked tree and environment.

    Callers must not use the cache when the working tree is dirty."""
    payload = {
        "command": command,
        "params": params,
        "study": study_id,
        "lock_hash": lock_hash,
        "tree": gitutil.tracked_tree(project.root, project.config.cache_exclude),
        "env": env if env is not None else env_hash(project),
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return _sha(blob.encode("utf-8"))


def _index(project: Project) -> Path:
    return project.root / ".demon" / "cache" / "index.jsonl"


def record(project: Project, meta: RunMetadata) -> None:
    idx = _index(project)
    idx.parent.mkdir(parents=True, exist_ok=True)
    with idx.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(meta.model_dump(mode="json")) + "\n")


def lookup(project: Project, key: str) -> RunMetadata | None:
    idx = _index(project)
    if not idx.is_file():
        return None
    found: RunMetadata | None = None
    for line in idx.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            meta = RunMetadata(**json.loads(line))
        except (ValueError, TypeError):
            continue
        if meta.cache_key == key and meta.exit_code == 0:
            found = meta
    if found is not None and (project.store_dir / key).is_dir():
        return found
    return None
