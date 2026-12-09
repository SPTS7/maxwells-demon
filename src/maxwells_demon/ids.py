from typing import Literal

from maxwells_demon.checks.records import iter_ids
from maxwells_demon.project import Project

Kind = Literal["study", "claim", "decision", "review"]

_SPEC = {
    "study": ("S", "S-{:03d}"),
    "claim": ("C", "C-{:04d}"),
    "decision": ("D", "D-{:03d}"),
    "review": ("RV", "RV-{:03d}"),
}


def next_id(project: Project, kind: Kind) -> str:
    """One past the highest ID of `kind` among records in their canonical locations
    (live and archived)."""
    prefix, fmt = _SPEC[kind]
    highest = 0
    for rid, _ in iter_ids(project):
        p, _, n = rid.partition("-")
        if p == prefix:
            highest = max(highest, int(n))
    return fmt.format(highest + 1)
