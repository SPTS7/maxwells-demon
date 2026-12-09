"""Shared discovery and parsing of project records (never raises on bad files)."""
import re
from dataclasses import dataclass
from pathlib import Path

from maxwells_demon.frontmatter import read_md, read_yaml
from maxwells_demon.model.claim import Claim
from maxwells_demon.model.decision import Decision
from maxwells_demon.model.review import Review
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.project import Project


@dataclass
class Record:
    kind: str          # study | claim | decision | review
    path: Path
    rel: str           # posix path relative to project root
    expected_id: str   # ID implied by the file/folder name
    model: object | None = None
    error: str | None = None


def rel(project: Project, p: Path) -> str:
    return p.relative_to(project.root).as_posix()


def _parse(model_cls, data) -> object:
    if not isinstance(data, dict):
        raise ValueError("front matter is missing or not a mapping")
    return model_cls.model_validate(dict(data))


def _record(project: Project, kind: str, path: Path, expected: str, loader, model_cls) -> Record:
    rec = Record(kind, path, rel(project, path), expected)
    try:
        rec.model = _parse(model_cls, loader(path))
    except Exception as e:  # malformed file must not crash the run
        rec.error = " ".join(str(e).split())
    return rec


def _md_meta(path: Path):
    meta, _ = read_md(path)
    return meta


def load_records(project: Project) -> list[Record]:
    out: list[Record] = []
    if project.studies_dir.is_dir():
        for d in sorted(p for p in project.studies_dir.iterdir() if p.is_dir()):
            m = re.match(r"^(S-\d+)-", d.name)
            sy = d / "study.yaml"
            if m and sy.is_file():
                out.append(_record(project, "study", sy, m.group(1), read_yaml, StudyMeta))
            for rp in sorted((d / "reviews").glob("RV-*.md")):
                rm = re.match(r"^(RV-\d+)-", rp.name)
                if rm:
                    out.append(_record(project, "review", rp, rm.group(1), _md_meta, Review))
    if project.claims_dir.is_dir():
        for p in sorted(project.claims_dir.glob("C-*.md")):
            out.append(_record(project, "claim", p, p.stem, _md_meta, Claim))
    if project.decisions_dir.is_dir():
        for p in sorted(project.decisions_dir.glob("D-*.md")):
            m = re.match(r"^(D-\d+)", p.name)
            out.append(_record(project, "decision", p, m.group(1) if m else p.stem,
                               _md_meta, Decision))
    return out


_ID_PATTERNS = [
    (re.compile(r"^(S-\d+)-"), True),
    (re.compile(r"^(C-\d+)\.md$"), False),
    (re.compile(r"^(D-\d+)-.*\.md$"), False),
    (re.compile(r"^(RV-\d+)-.*\.md$"), False),
]


def scan_ids(project: Project) -> dict[str, list[str]]:
    """Map every ID found in live folders and archive/ (recursively) to its paths."""
    found: dict[str, list[str]] = {}
    for base in (project.studies_dir, project.claims_dir, project.decisions_dir,
                 project.root / "archive"):
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            for pat, want_dir in _ID_PATTERNS:
                m = pat.match(p.name)
                if m and p.is_dir() == want_dir:
                    found.setdefault(m.group(1), []).append(rel(project, p))
                    break
    return found
