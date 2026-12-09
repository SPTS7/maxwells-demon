"""Match PDFs dropped into literature/refs/ to references and rename them to their key.

A wrong rename is worse than none: when in doubt, the file is left alone and
listed with the reason.
"""
import difflib
import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from maxwells_demon.literature.store import pdf_dir
from maxwells_demon.model.ref import Ref, norm_arxiv, norm_doi
from maxwells_demon.project import Project

_DOI = re.compile(r'10\.\d{4,9}/[^\s"<>]+')
_ARXIV = re.compile(
    r"(?i:arxiv):\s*(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)")
_TITLE_WORDS = 80
_MIN_TITLE_WORDS = 4
_RATIO = 0.9
_FRAME_WORDS = 6
_FRAMING = ("comment on", "reply to", "response to", "erratum", "corrigendum",
            "addendum")
_DOI_TAIL = "]}':"

NO_TOOL = "pdftotext not installed (poppler-utils); rename it to <key>.pdf by hand"
NO_TEXT = "no text layer (scanned or protected); rename it to <key>.pdf by hand"
NO_MATCH = "no DOI, arXiv ID or title match"


class PdfToolMissing(Exception):
    """pdftotext is not on PATH."""


def first_pages(path: Path, pages: int = 2) -> str:
    if shutil.which("pdftotext") is None:
        raise PdfToolMissing("pdftotext")
    try:
        done = subprocess.run(["pdftotext", "-l", str(pages), "-q", str(path), "-"],
                              capture_output=True, timeout=30)
    except (subprocess.TimeoutExpired, OSError):
        return ""
    if done.returncode != 0:
        return ""
    return done.stdout.decode("utf-8", errors="replace")


def _ids_in_order(text: str) -> list[tuple[str, str]]:
    """(kind, normalised id) for every DOI and arXiv ID, by position, no duplicates."""
    found: list[tuple[int, str, str]] = []
    for m in _DOI.finditer(text):
        try:
            found.append((m.start(), "doi",
                          norm_doi(m.group(0).rstrip(_DOI_TAIL + ".,;)"))))
        except ValueError:
            pass
    for m in _ARXIV.finditer(text):
        try:
            found.append((m.start(), "arxiv", norm_arxiv(m.group(1))))
        except ValueError:
            pass
    out: list[tuple[str, str]] = []
    for _, kind, val in sorted(found):
        if (kind, val) not in out:
            out.append((kind, val))
    return out


def find_ids(text: str) -> tuple[list[str], list[str]]:
    ids = _ids_in_order(text)
    return ([v for k, v in ids if k == "doi"], [v for k, v in ids if k == "arxiv"])


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[\W_]+", " ", s).split())


def _title_scan(title: str, text: str) -> str | None:
    """Return "match" if the title is in the first 80 words, "framed" if any
    occurrence follows comment/reply/erratum wording (a paper about it, not the
    paper itself), else None."""
    tw = _norm(title).split()
    n = len(tw)
    if n < _MIN_TITLE_WORDS:
        return None
    t = " ".join(tw)
    words = _norm(text).split()[:_TITLE_WORDS]
    matcher = difflib.SequenceMatcher(None, b=t)  # seq2 is the cached side
    found = None
    for i in range(max(len(words) - n + 1, 0)):
        run = words[i:i + n]
        if run != tw:
            if run[0] != tw[0] or run[-1] != tw[-1]:
                continue
            matcher.set_seq1(" ".join(run))
            if matcher.ratio() < _RATIO:
                continue
        before = f" {' '.join(words[max(i - _FRAME_WORDS, 0):i])} "
        if any(f" {f} " in before for f in _FRAMING):
            return "framed"
        found = "match"
    return found


def title_in(title: str, text: str) -> bool:
    return _title_scan(title, text) == "match"


def _by_name(stem: str, refs: dict[str, Ref]) -> tuple[str | None, str]:
    if stem in refs:
        return stem, "name"
    try:
        a = norm_arxiv(stem)
    except ValueError:
        return None, NO_MATCH
    for key, r in refs.items():
        if r.ids.arxiv == a:
            return key, "arxiv-name"
    return None, NO_MATCH


def match_pdf(name: str, text: str, refs: dict[str, Ref]) -> tuple[str | None, str]:
    key, how = _by_name(Path(name).stem, refs)
    if key:
        return key, how
    owner = {}
    for k, r in refs.items():
        if r.ids.doi:
            owner["doi", r.ids.doi] = k
        if r.ids.arxiv:
            owner["arxiv", r.ids.arxiv] = k
    ids = _ids_in_order(text)
    hits: dict[str, str] = {}  # key -> kind of its first hit
    for kind, val in ids:
        k = owner.get((kind, val))
        if k and k not in hits:
            hits[k] = kind
    if len(hits) > 1:
        return None, f"mentions several known papers: {', '.join(sorted(hits))}"
    if hits:
        (k, kind), = hits.items()
        scan = _title_scan(refs[k].title, text)
        if scan == "framed":
            return None, _framed(k)
        if owner.get(ids[0]) == k or scan == "match":
            return k, kind
        return None, f"mentions {k} but does not look like it"
    scans = {k: _title_scan(r.title, text) for k, r in refs.items()}
    titled = sorted(k for k, s in scans.items() if s == "match")
    if len(titled) == 1:
        return titled[0], "title"
    if titled:
        return None, f"title matches several entries: {', '.join(titled)}"
    framed = sorted(k for k, s in scans.items() if s == "framed")
    if framed:
        return None, _framed(", ".join(framed))
    return None, NO_MATCH


def _framed(keys: str) -> str:
    return f"reads like a comment, reply or erratum on {keys}"


@dataclass
class Intake:
    renamed: list[tuple[str, str, str]] = field(default_factory=list)
    unmatched: list[tuple[str, str]] = field(default_factory=list)
    present: set[str] = field(default_factory=set)


def intake(project: Project, refs: dict[str, Ref],
           extract: Callable[[Path], str] | None = None) -> Intake:
    folder = pdf_dir(project)
    if not folder.is_dir():
        return Intake()
    if extract is None:
        extract = first_pages  # looked up now, so a monkeypatched module attribute wins
    files = sorted((p for p in folder.iterdir()
                    if p.is_file() and not p.name.startswith(".")), key=lambda p: p.name)
    unmatched: dict[str, str] = {}
    matched: dict[str, tuple[str, str]] = {}  # name -> (key, how)
    tool_missing = False
    for p in files:
        if p.suffix.lower() != ".pdf":
            unmatched[p.name] = "not a PDF"
            continue
        if p.stat().st_size == 0:
            unmatched[p.name] = "empty file"
            continue
        key, how = match_pdf(p.name, "", refs)
        if key is None:
            if tool_missing:
                unmatched[p.name] = NO_TOOL
                continue
            try:
                text = extract(p)
            except PdfToolMissing:
                tool_missing = True
                unmatched[p.name] = NO_TOOL
                continue
            except OSError:
                text = ""
            if not text.strip():
                unmatched[p.name] = NO_TEXT
                continue
            key, how = match_pdf(p.name, text, refs)
        if key is None:
            unmatched[p.name] = how
        else:
            matched[p.name] = (key, how)

    names = {p.name for p in files}
    claims: dict[str, list[str]] = {}
    for name, (key, _) in matched.items():
        claims.setdefault(key, []).append(name)
    renamed: list[tuple[str, str, str]] = []
    for name, (key, how) in matched.items():
        target = f"{key}.pdf"
        if name == target:
            continue
        others = [n for n in claims[key] if n != name]
        if target in names and target not in others:
            others.append(target)
        if others:
            unmatched[name] = f"also matches {key}: {', '.join(sorted(others))}"
            continue
        src, dst = folder / name, folder / target
        if dst.exists() and not _same_file(src, dst):  # never overwrite
            unmatched[name] = f"also matches {key}: {target}"
            continue
        try:
            src.rename(dst)
        except OSError as e:
            unmatched[name] = f"cannot rename to {target}: {e.strerror or e}"
            continue
        renamed.append((name, key, how))
    now = {p.name: p for p in folder.iterdir() if p.is_file()}
    present = {k for k in refs
               if f"{k}.pdf" in now and now[f"{k}.pdf"].stat().st_size > 0}
    return Intake(renamed=renamed, unmatched=sorted(unmatched.items()), present=present)


def _same_file(a: Path, b: Path) -> bool:
    """True on a case-insensitive file system when only the case differs."""
    try:
        return a.samefile(b)
    except OSError:
        return False
