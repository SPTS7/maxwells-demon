"""archive/reasons.yaml: why each archived path is kept, and where it came from."""
from dataclasses import dataclass
from pathlib import Path

from maxwells_demon.frontmatter import read_yaml, write_yaml

REASONS = "archive/reasons.yaml"


@dataclass
class Reason:
    path: str  # a path or glob below archive/
    origin: str
    reason: str
    date: str


def load(project) -> list[Reason]:
    path = Path(project.root) / REASONS
    if not path.is_file():
        return []
    data = read_yaml(path)
    return [Reason(str(r["path"]), str(r.get("origin", "")), str(r.get("reason", "")),
                   str(r.get("date", ""))) for r in (data.get("reasons") or [])]


def record(project, reasons: list[Reason]) -> None:
    path = Path(project.root) / REASONS
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"path": r.path, "origin": r.origin, "reason": r.reason, "date": r.date}
            for r in [*load(project), *reasons]]
    write_yaml(path, {"reasons": rows})
