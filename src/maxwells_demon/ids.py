import re
from pathlib import Path
from typing import Literal

from maxwells_demon.project import Project

Kind = Literal["study", "claim", "decision", "review"]

_SPEC = {
    "study": (re.compile(r"^S-(\d+)"), "S-{:03d}"),
    "claim": (re.compile(r"^C-(\d+)"), "C-{:04d}"),
    "decision": (re.compile(r"^D-(\d+)"), "D-{:03d}"),
    "review": (re.compile(r"^RV-(\d+)"), "RV-{:03d}"),
}


def next_id(project: Project, kind: Kind) -> str:
    pattern, fmt = _SPEC[kind]
    root = project.root
    highest = 0
    for base in (root / "archive", project.studies_dir, project.claims_dir,
                 project.decisions_dir):
        if not base.is_dir():
            continue
        for p in base.rglob("*"):
            m = pattern.match(p.name)
            if m:
                highest = max(highest, int(m.group(1)))
    return fmt.format(highest + 1)
