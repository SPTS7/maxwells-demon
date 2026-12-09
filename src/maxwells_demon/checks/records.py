"""Shared discovery and parsing of project records (never raises on bad files)."""
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from maxwells_demon.frontmatter import read_md, read_yaml
from maxwells_demon.model.claim import Claim
from maxwells_demon.model.decision import Decision
from maxwells_demon.model.review import Review
from maxwells_demon.model.run import RunMetadata
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.project import Project


# One decision-file pattern for load_records and scan_ids.
DECISION_FILE = re.compile(r"^(D-\d{3,})(-.*)?\.md$")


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
            elif m:
                out.append(Record("study", sy, rel(project, sy), m.group(1),
                                  error="study folder has no study.yaml (missing)"))
            for rp in sorted((d / "reviews").glob("RV-*.md")):
                rm = re.match(r"^(RV-\d+)-", rp.name)
                if rm:
                    out.append(_record(project, "review", rp, rm.group(1), _md_meta, Review))
    papers = project.root / "papers"
    if papers.is_dir():
        for rp in sorted(papers.glob("*/reviews/RV-*.md")):
            rm = re.match(r"^(RV-\d+)-", rp.name)
            if rm:
                out.append(_record(project, "review", rp, rm.group(1), _md_meta, Review))
    if project.claims_dir.is_dir():
        for p in sorted(project.claims_dir.glob("C-*.md")):
            out.append(_record(project, "claim", p, p.stem, _md_meta, Claim))
    if project.decisions_dir.is_dir():
        for p in sorted(project.decisions_dir.glob("D-*.md")):
            m = DECISION_FILE.match(p.name)
            out.append(_record(project, "decision", p, m.group(1) if m else p.stem,
                               _md_meta, Decision))
    return out


_STUDY_DIR = re.compile(r"^(S-\d+)-")
_CLAIM_FILE = re.compile(r"^(C-\d+)\.md$")
_REVIEW_FILE = re.compile(r"^(RV-\d+)-.*\.md$")


def _id_of(p: Path) -> str | None:
    """The record ID a path carries, judged by name and kind only."""
    pats = [_STUDY_DIR] if p.is_dir() else [_CLAIM_FILE, DECISION_FILE, _REVIEW_FILE]
    for pat in pats:
        m = pat.match(p.name)
        if m:
            return m.group(1)
    return None


# Where each kind of record lives: the folder name a record's parent must have
# (inside archive/, the archive folder itself also counts).
_CONTAINER = {"S": "studies", "C": "claims", "D": "decisions", "RV": "reviews"}


def iter_ids(project: Project):
    """Yield (ID, path) for every record in its canonical location: studies/S-nnn-*/,
    claims/C-n.md, decisions/D-n*.md, studies/*/reviews/RV-n-*.md,
    papers/*/reviews/RV-n-*.md, and the same shapes
    anywhere under archive/ (or directly in it). Other files that merely look like an
    ID (`analysis/C-14-decay.png`) are ignored."""
    live = [p for p in (project.studies_dir, project.claims_dir, project.decisions_dir)
            if p.is_dir()]
    for base in live:
        for p in sorted(base.iterdir()):
            rid = _id_of(p)
            if rid and base.name == _CONTAINER[rid.split("-")[0]]:
                yield rid, p
    for base in (project.studies_dir, project.root / "papers"):
        if base.is_dir():
            for p in sorted(base.glob("*/reviews/RV-*.md")):
                rid = _id_of(p)
                if rid:
                    yield rid, p
    archive = project.root / "archive"
    if archive.is_dir():
        for p in sorted(archive.rglob("*")):
            rid = _id_of(p)
            if rid and (p.parent == archive
                        or p.parent.name == _CONTAINER[rid.split("-")[0]]):
                yield rid, p


def scan_ids(project: Project) -> dict[str, list[str]]:
    """Map every ID found in live folders and archive/ to its paths."""
    found: dict[str, list[str]] = {}
    for rid, p in iter_ids(project):
        found.setdefault(rid, []).append(rel(project, p))
    return found


@dataclass
class RunRecord:
    study_id: str
    run_dir: Path
    rel: str           # posix path of metadata.json (or the run folder if it is missing)
    model: RunMetadata | None = None
    error: str | None = None


def study_dirs(project: Project) -> dict[str, Path]:
    """Map study ID to its folder (`studies/S-nnn-slug`)."""
    found: dict[str, Path] = {}
    if project.studies_dir.is_dir():
        for d in sorted(p for p in project.studies_dir.iterdir() if p.is_dir()):
            m = re.match(r"^(S-\d+)-", d.name)
            if m:
                found.setdefault(m.group(1), d)
    return found


def load_runs(project: Project) -> list[RunRecord]:
    """Every run folder under studies/*/runs/ with its parsed metadata (never raises)."""
    out: list[RunRecord] = []
    for sid, sdir in study_dirs(project).items():
        runs = sdir / "runs"
        if not runs.is_dir():
            continue
        for rdir in sorted(p for p in runs.iterdir() if p.is_dir()):
            mpath = rdir / "metadata.json"
            if not mpath.is_file():
                out.append(RunRecord(sid, rdir, rel(project, rdir),
                                     error="metadata.json is missing"))
                continue
            rec = RunRecord(sid, rdir, rel(project, mpath))
            try:
                data = json.loads(mpath.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("metadata.json is not a JSON object")
                rec.model = RunMetadata.model_validate(data)
            except Exception as e:
                rec.error = " ".join(str(e).split())
            out.append(rec)
    return out


# .claude/.agents/.github hold generated instructions, not prose that quotes claims.
_SKIP_DIRS = {".git", ".venv", ".demon", ".claude", ".agents", ".github"}
_SKIP_TOP = {"claims", "log", "archive"}


def markdown_files(project: Project) -> list[Path]:
    """`*.md` files where claims are quoted: everything except claims/, log/, archive/,
    studies/*/reviews/, papers/*/reviews/, .demon/, .venv/, .git/ and the generated .claude/, .agents/, .github/."""
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(project.root):
        d = Path(dirpath)
        parts = d.relative_to(project.root).parts
        keep = []
        for name in sorted(dirnames):
            if name in _SKIP_DIRS or (not parts and name in _SKIP_TOP):
                continue
            if len(parts) == 2 and parts[0] in ("studies", "papers") and name == "reviews":
                continue
            keep.append(name)
        dirnames[:] = keep
        found.extend(d / f for f in sorted(filenames) if f.endswith(".md"))
    return found
