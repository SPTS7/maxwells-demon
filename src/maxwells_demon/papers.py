"""Papers in `papers/<slug>/`: loading (never raises) and manuscript scanning.

Manuscripts are Markdown only (`manuscript/**/*.md`); `demon export` writes a LaTeX draft
converted from them. Cite keys use the one key grammar of `literature.citations` (`[@key]`)."""
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path

from maxwells_demon.checks.numbers import TAG
from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.literature.citations import _BRACKET, _KEY, mask_code
from maxwells_demon.model.paper import PaperMeta
from maxwells_demon.project import Project

# ![alt](<path with spaces>) or ![alt](path) whose path may hold balanced (...) pairs
_MD_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*(?:<([^<>\n]*)>|((?:[^()\s]|\([^()\s]*\))+))"
                       r"(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^()]*\)))?\s*\)")
_URL = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+:")  # a scheme; not a drive letter


class PaperError(Exception):
    """A paper could not be found or read."""


@dataclass
class PaperRecord:
    slug: str              # folder name: the paper's ID
    dir: Path
    rel: str               # posix path of paper.yaml relative to the project root
    model: PaperMeta | None = None
    error: str | None = None


@dataclass
class ManuscriptFile:
    path: Path
    rel: str               # posix path relative to the project root
    text: str


def _papers_dir(project: Project) -> Path:
    return project.root / "papers"


def _load(project: Project, d: Path) -> PaperRecord:
    py = d / "paper.yaml"
    rec = PaperRecord(d.name, d, py.relative_to(project.root).as_posix())
    if not py.is_file():
        rec.error = "paper folder has no paper.yaml"
        return rec
    try:
        data = read_yaml(py)
        if not isinstance(data, dict):
            raise ValueError("paper.yaml is not a mapping")
        rec.model = PaperMeta.model_validate(dict(data))
    except Exception as e:  # malformed file must not crash the run
        rec.error = " ".join(str(e).split())
    return rec


def load_papers(project: Project) -> list[PaperRecord]:
    """Every directory directly under `papers/`; a file there is not a paper."""
    pd = _papers_dir(project)
    if not pd.is_dir():
        return []
    return [_load(project, d) for d in sorted(pd.iterdir()) if d.is_dir()]


def get_paper(project: Project, slug: str) -> PaperRecord:
    d = _papers_dir(project) / slug
    if not slug or "/" in slug or "\\" in slug or slug in (".", "..") or not d.is_dir():
        known = ", ".join(r.slug for r in load_papers(project)) or "none"
        raise PaperError(f"unknown paper {slug!r} (papers: {known})")
    rec = _load(project, d)
    if rec.error:
        raise PaperError(f"{rec.rel}: {rec.error}")
    return rec


def manuscript_files(rec: PaperRecord) -> list[ManuscriptFile]:
    """`manuscript/**/*.md`, sorted; undecodable files are skipped (paper-schema reports
    them, export refuses them). Other files (PDF,
    images, `.tex`) are never parsed."""
    root = rec.dir.parent.parent
    mdir = rec.dir / "manuscript"
    if not mdir.is_dir():
        return []
    out = []
    for p in sorted(mdir.rglob("*")):
        if p.suffix.lower() != ".md" or not p.is_file():
            continue
        try:
            text = p.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        out.append(ManuscriptFile(p, p.relative_to(root).as_posix(), text))
    return out


def latex_sources(rec: PaperRecord) -> dict[str, str]:
    """Each manuscript `.md` (posix path relative to `manuscript/`) mapped to its text."""
    prefix = rec.dir.relative_to(rec.dir.parent.parent).as_posix() + "/manuscript/"
    return {f.rel[len(prefix):]: f.text for f in manuscript_files(rec)}


def figure_outputs(rec: PaperRecord) -> dict[str, str]:
    """`{fig.output: name}` for the declared figures."""
    if rec.model is None:
        return {}
    return {f.output: name for name, f in rec.model.figures.items()}


def manuscript_problems(rec: PaperRecord) -> tuple[list[str], list[str]]:
    """(Markdown files that are not UTF-8, other files that hold a claim tag), as posix
    paths relative to the project root. Never raises."""
    root = rec.dir.parent.parent
    mdir = rec.dir / "manuscript"
    bad, foreign = [], []
    if not mdir.is_dir():
        return bad, foreign
    for p in sorted(mdir.rglob("*")):
        if not p.is_file():
            continue
        try:
            data = p.read_bytes()
        except OSError:
            continue
        r = p.relative_to(root).as_posix()
        if p.suffix.lower() == ".md":
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                bad.append(r)
        elif TAG.search(data.decode("latin-1")):
            foreign.append(r)
    return bad, foreign


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def tagged_claims(files: list[ManuscriptFile]) -> dict[str, list[tuple[str, int]]]:
    out: dict[str, list[tuple[str, int]]] = {}
    for f in files:
        for m in TAG.finditer(f.text):
            out.setdefault(m.group(1), []).append((f.rel, _line(f.text, m.start())))
    return out


def cite_keys(f: ManuscriptFile) -> list[tuple[str, int]]:
    """Cited keys with line numbers: every `@key` in `[@a; @b, p. 3]`, outside code."""
    out: list[tuple[str, int]] = []
    text = mask_code(f.text)
    for b in _BRACKET.finditer(text):
        for k in _KEY.finditer(b.group(1)):
            out.append((k.group(1), _line(text, b.start(1) + k.start())))
    return out


def figure_refs(f: ManuscriptFile) -> list[tuple[str, int]]:
    """Image paths outside code, as posix paths relative to the paper folder, without
    `#fragment` or `?query`; URLs are ignored."""
    parts = f.rel.split("/")
    here = "/".join(parts[2:-1])  # the manuscript file's folder, relative to the paper
    out = []
    text = mask_code(f.text)
    for m in _MD_IMAGE.finditer(text):
        p = re.split(r"[#?]", (m.group(1) or m.group(2) or "").strip(), maxsplit=1)[0]
        if not p or _URL.match(p) or p.startswith("//"):
            continue
        out.append((posixpath.normpath(posixpath.join(here, p)), _line(text, m.start())))
    return out
