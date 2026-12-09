"""Old IDs that outlive an import: a claim's `aliases` point an old name at its new ID."""
import re

from maxwells_demon.checks.records import load_records, scan_ids
from maxwells_demon.project import Project


def norm(s: str) -> str:
    """Case-folded, whitespace runs collapsed to one space, stripped."""
    return re.sub(r"\s+", " ", str(s)).strip().casefold()


def alias_map(project: Project) -> dict[str, list[str]]:
    """Normalised alias -> IDs of the claims that carry it (each claim once)."""
    found: dict[str, list[str]] = {}
    for rec in load_records(project):
        if rec.kind != "claim" or rec.model is None:
            continue
        for a in rec.model.aliases:
            n = norm(a)
            if n and rec.model.id not in found.setdefault(n, []):
                found[n].append(rec.model.id)
    return found


def resolve(project: Project, old_id: str) -> str | None:
    """The record ID `old_id` stands for: itself when it is a real ID, else the one
    claim carrying it as an alias; None when unknown or ambiguous."""
    raw = old_id.strip()
    if raw in scan_ids(project):
        return raw
    ids = alias_map(project).get(norm(raw), [])
    return ids[0] if len(ids) == 1 else None
