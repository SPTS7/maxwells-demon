"""The user's sign-off on the mapping, one batch at a time.

An approval counts only when history proves it: a commit carrying `Demon-Adopt: approved
<batch>` whose committed mapping gives the batch the same hash as the mapping on disk now.
`state.approved` is a cache; editing it approves nothing."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from maxwells_demon import gitutil
from maxwells_demon.adopt import (MAPPING_FILE, PLAN_BATCH, STATE_FILE, AdoptError, _root, load_adopt_state,
                                  load_mapping, save_adopt_state)
from maxwells_demon.adopt.inventory import inventory, reader
from maxwells_demon.adopt.mapping import batch_hash, batch_ids, pending_lines, problems, resolve, show_batch
from maxwells_demon.model.adopt import Mapping

Status = Literal["approved", "stale", "unapproved"]


def _signed(project) -> bool:
    config = getattr(project, "config", None)
    return bool(getattr(config, "require_signed_approvals", False))


def _hash_at(root: Path, commit: str, batch: str) -> str | None:
    """The batch hash of the mapping as `commit` stored it; None if unreadable."""
    data = gitutil.show_bytes(root, commit, MAPPING_FILE)
    if data is None:
        return None
    try:
        raw = YAML(typ="safe").load(data.decode("utf-8"))
        return batch_hash(Mapping(**raw), batch)
    except (YAMLError, UnicodeDecodeError, TypeError, ValueError, AdoptError):
        return None


def status(project) -> dict[str, Status]:
    root = _root(project)
    mapping = load_mapping(project)
    signed = _signed(project)
    out: dict[str, Status] = {}
    for batch in batch_ids(mapping):
        now = batch_hash(mapping, batch)
        commits = gitutil.commits_with_trailer(root, "Demon-Adopt", f"approved {batch}")
        commits = [c for c in commits if not signed or gitutil.signature_ok(root, c)]
        hashes = [_hash_at(root, c, batch) for c in commits]
        out[batch] = ("approved" if now in hashes
                      else "stale" if any(h is not None for h in hashes) else "unapproved")
    return out


def approve(project, batch_id: str, *, stdin=sys.stdin, input_fn=input) -> str:
    if not stdin.isatty():
        raise AdoptError("demon adopt approve must be run by a person in an interactive terminal")
    root = _root(project)
    state = load_adopt_state(project)
    mapping = load_mapping(project)
    if batch_id not in batch_ids(mapping):
        raise AdoptError(f"no batch {batch_id}; batches: {', '.join(batch_ids(mapping))}")
    items = inventory(root, state.base)
    res = resolve(mapping, items)
    own = [p for p in problems(mapping, res, items) if p.startswith(f"{batch_id}: ")]
    if own:
        body = "\n".join(f"  {p}" for p in own)
        raise AdoptError(f"{batch_id} has {len(own)} problem(s); fix them first:\n{body}")
    print(show_batch(mapping, res, items, batch_id, reader(root, state.base)), end="")
    prompt = f"Approve {batch_id}? Type yes: "
    if batch_id == PLAN_BATCH and mapping.pending:
        print("\n".join(pending_lines(mapping)))
        prompt = f"Approve {batch_id} with these assumed answers? Type yes: "
    if input_fn(prompt).strip() != "yes":
        raise AdoptError("not approved")
    state.approved[batch_id] = batch_hash(mapping, batch_id)
    save_adopt_state(project, state)
    return gitutil.commit(
        root, [Path(MAPPING_FILE), Path(STATE_FILE)], f"adopt: approve {batch_id}",
        {"Demon-Adopt": f"approved {batch_id}"}, allow_empty=True,
        sign=_signed(project), verify=False)
