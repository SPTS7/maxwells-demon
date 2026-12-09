"""Content-addressed run cache.

A cached result may only be reused when everything that could change it is
identical: command, params, code tree, environment, and the preregistration
lock. The lock hash is part of the key, so a result computed before a
prediction was locked can never be reused as confirmation of it.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from maxwells_demon import gitutil
from maxwells_demon.model.run import RunMetadata
from maxwells_demon.project import Project

_EXCLUDE_ENTRY = ".demon/cache/"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def env_hash(project: Project) -> str:
    lock = project.root / "uv.lock"
    if lock.is_file():
        return _sha(lock.read_bytes())
    proc = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                          capture_output=True, cwd=project.root)
    return _sha(proc.stdout)


def cache_key(project: Project, command: list[str], params: dict,
              lock_hash: str | None) -> str:
    tree = gitutil.tracked_tree(project.root, project.config.cache_exclude)
    payload: dict = {
        "command": command,
        "params": params,
        "lock_hash": lock_hash,
        "tree": tree,
        "env": env_hash(project),
    }
    if not gitutil.is_clean(project.root):
        # tracked_tree reads the index; fold in uncommitted edits so that a
        # dirty (exploratory) run can never reuse a result from other code.
        payload["worktree"] = _sha(gitutil.git(project.root, "diff", "HEAD").encode("utf-8"))
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return _sha(blob.encode("utf-8"))


def _index(project: Project) -> Path:
    return project.root / ".demon" / "cache" / "index.jsonl"


def _ignore_locally(project: Project) -> None:
    """Keep the cache index out of git status without touching tracked files."""
    path = Path(gitutil.git(project.root, "rev-parse", "--git-path", "info/exclude"))
    if not path.is_absolute():
        path = project.root / path
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if _EXCLUDE_ENTRY not in existing.split():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as f:
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write(_EXCLUDE_ENTRY + "\n")


def record(project: Project, meta: RunMetadata) -> None:
    idx = _index(project)
    idx.parent.mkdir(parents=True, exist_ok=True)
    _ignore_locally(project)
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
