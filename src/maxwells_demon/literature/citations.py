"""Who cites what: `[@key]` in Markdown, `\\cite{key}` in LaTeX, `source:` in claims."""
import re

from maxwells_demon.checks.records import Record, load_records, markdown_files, rel
from maxwells_demon.literature.store import find_existing
from maxwells_demon.model.ref import Ref
from maxwells_demon.project import Project

_FENCE = re.compile(r"^[ \t]*(```|~~~).*?(?:^[ \t]*\1[^\n]*$|\Z)", re.M | re.S)
_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1", re.S)
_BRACKET = re.compile(r"\[([^\[\]]*)\]")
_KEY = re.compile(r"(?<![A-Za-z0-9_])@([a-z][a-z0-9]*\d{4}[a-z0-9]*)")
_TEX = re.compile(r"\\[A-Za-z]*cite[A-Za-z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}")
_GENERATED = {"literature/WANTED.md", "literature/summaries/INDEX.md"}


def _blank(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def mask_code(text: str) -> str:
    """Blank out fenced and inline Markdown code, keeping length and newlines, so offsets
    and line numbers into the result match the original text."""
    return _SPAN.sub(_blank, _FENCE.sub(_blank, text))


def cited_keys(text: str, tex: bool = False) -> list[str]:
    found: list[str] = []
    if tex:
        for m in _TEX.finditer(text):
            found.extend(k.strip() for k in m.group(1).split(",") if k.strip())
    else:
        text = _SPAN.sub(" ", _FENCE.sub(" ", text))
        for b in _BRACKET.finditer(text):
            found.extend(_KEY.findall(b.group(1)))
    return list(dict.fromkeys(found))


def scan(project: Project) -> dict[str, list[str]]:
    files = [(p, False) for p in markdown_files(project)
             if rel(project, p) not in _GENERATED]
    files += [(p, True) for p in sorted((project.root / "papers").rglob("*.tex"))]
    out: dict[str, set[str]] = {}
    for p, is_tex in files:
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for key in cited_keys(text, tex=is_tex):
            out.setdefault(key, set()).add(rel(project, p))
    return {k: sorted(v) for k, v in out.items()}


def resolve_source(source: dict, refs: dict[str, Ref]) -> str | None:
    ref = source.get("ref")
    if isinstance(ref, str) and ref in refs:
        return ref
    doi, arxiv = source.get("doi"), source.get("arxiv")
    return find_existing(refs, str(doi) if doi else None, str(arxiv) if arxiv else None)


def claim_sources(project: Project, refs: dict[str, Ref]) -> list[tuple[Record, str | None]]:
    out = []
    for r in load_records(project):
        if r.kind != "claim" or r.model is None:
            continue
        src = r.model.source if isinstance(r.model.source, dict) else {}
        if r.model.status == "literature" or any(src.get(k) for k in ("ref", "doi", "arxiv")):
            out.append((r, resolve_source(src, refs)))
    return out


def used_by(project: Project, refs: dict[str, Ref], key: str) -> list[str]:
    users: set[str] = set()
    for path in scan(project).get(key, []):
        parts = path.split("/")
        m = re.match(r"^(S-\d+)-", parts[1]) if len(parts) > 2 and parts[0] == "studies" else None
        if m:
            users.add(m.group(1))
        elif len(parts) > 2 and parts[0] == "papers":
            users.add(f"papers/{parts[1]}")
        else:
            users.add(path)
    users.update(r.model.id for r, k in claim_sources(project, refs) if k == key)
    return sorted(users)
