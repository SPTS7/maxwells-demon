import os
import re
import unicodedata
from datetime import date
from pathlib import Path

from pydantic import ValidationError
from ruamel.yaml.error import YAMLError

from maxwells_demon.frontmatter import _plain, read_yaml, write_yaml
from maxwells_demon.model.ref import KEY_RE, Ref, norm_arxiv, norm_doi
from maxwells_demon.project import Project

_PREFIX = "literature/refs.yaml: "
_STOPWORDS = {"a", "an", "the", "on", "of", "in", "for", "and", "to", "with",
              "from", "at", "by", "is", "are"}
_SPECIAL = {"ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d", "ð": "d",
            "þ": "th", "ß": "ss"}


class RefsError(Exception):
    """literature/refs.yaml cannot be read, or a requested change is refused."""


def refs_path(project: Project) -> Path:
    return project.literature_dir / "refs.yaml"


def pdf_dir(project: Project) -> Path:
    return project.literature_dir / "refs"


def summaries_dir(project: Project) -> Path:
    return project.literature_dir / "summaries"


def _msg(text: str) -> str:
    return _PREFIX + " ".join(text.split())


def _one_error(e: ValidationError) -> str:
    first = e.errors()[0]
    where = ".".join(str(p) for p in first["loc"])
    return f"{where + ': ' if where else ''}{first['msg']}"


def load_refs(project: Project) -> dict[str, Ref]:
    path = refs_path(project)
    if not path.is_file():
        return {}
    try:
        data = read_yaml(path)
    except YAMLError as e:
        problem = getattr(e, "problem", None) or str(e)
        m = re.search(r"duplicate key\W+(.+?)\W+with value", problem)
        if m:
            raise RefsError(_msg(f"duplicated key {m.group(1)}")) from e
        raise RefsError(_msg(f"invalid YAML: {problem}")) from e
    except ValueError as e:  # includes UnicodeDecodeError and bad dates
        raise RefsError(_msg(f"invalid YAML: {e}")) from e
    except OSError as e:
        raise RefsError(_msg(f"cannot read: {e}")) from e
    if not isinstance(data, dict):
        raise RefsError(_msg("must be a mapping of key to entry"))
    refs: dict[str, Ref] = {}
    for key, entry in _plain(data).items():
        key = str(key)
        if not re.match(KEY_RE, key):
            raise RefsError(_msg(f"{key}: key does not match {KEY_RE}"))
        if not isinstance(entry, dict):
            raise RefsError(_msg(f"{key}: entry must be a mapping"))
        try:
            refs[key] = Ref.model_validate(entry)
        except ValidationError as e:
            raise RefsError(_msg(f"{key}: {_one_error(e)}")) from e
    seen: dict[tuple[str, str], str] = {}
    for key, r in refs.items():
        for kind, val in (("DOI", r.ids.doi), ("arXiv ID", r.ids.arxiv)):
            if val is None:
                continue
            if (kind, val) in seen:
                raise RefsError(_msg(f"{seen[kind, val]} and {key} share {kind} {val}"))
            seen[kind, val] = key
    return refs


def save_refs(project: Project, refs: dict[str, Ref]) -> None:
    path = refs_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {k: refs[k].model_dump(exclude_defaults=True) for k in sorted(refs)}
    tmp = path.with_name(path.name + ".tmp")
    try:
        write_yaml(tmp, data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    s = "".join(_SPECIAL.get(c, c) for c in s)
    return re.sub(r"[^a-z]", "", s)


def make_key(authors: list[str], year: int, title: str, taken: set[str]) -> str:
    family = _fold(authors[0].split(",")[0]) if authors else ""
    word = ""
    for w in title.split():
        f = _fold(w)
        if f and f not in _STOPWORDS:
            word = f
            break
    base = f"{family or 'anon'}{year:04d}{word}"
    if base not in taken:
        return base
    for suffix in [*"bcdefghijklmnopqrstuvwxyz", *map(str, range(2, 10_000))]:
        if base + suffix not in taken:
            return base + suffix
    raise RefsError(_msg(f"no free key for {base}"))  # pragma: no cover


def find_existing(refs: dict[str, Ref], doi: str | None, arxiv: str | None) -> str | None:
    try:
        d = norm_doi(doi) if doi else None
    except ValueError:
        d = None
    try:
        a = norm_arxiv(arxiv) if arxiv else None
    except ValueError:
        a = None
    for key, r in refs.items():
        if (d and r.ids.doi == d) or (a and r.ids.arxiv == a):
            return key
    return None


def add_ref(project: Project, *, title: str, authors: list[str], year: int, why: str,
            doi: str | None = None, arxiv: str | None = None, url: str | None = None,
            venue: str | None = None, kind: str | None = None, wanted_by=(),
            priority: str = "medium", key: str | None = None) -> str:
    refs = load_refs(project)
    hit = find_existing(refs, doi, arxiv)
    if hit:
        raise RefsError(
            f"already known as {hit} ({refs[hit].status}); use: demon refs want {hit}")
    if key is not None:
        if not re.match(KEY_RE, key):
            raise RefsError(f"key {key!r} does not match {KEY_RE}")
        if key in refs:
            raise RefsError(f"key {key} is already taken")
    ids = {k: v for k, v in (("doi", doi), ("arxiv", arxiv)) if v}
    try:
        ref = Ref.model_validate({
            "title": title, "authors": list(authors), "year": year, "why": why,
            "ids": ids, "url": url, "venue": venue,
            "kind": kind or ("article" if venue or doi else "misc"),
            "wanted_by": list(dict.fromkeys(wanted_by)), "priority": priority,
            "added": date.today()})
    except ValidationError as e:
        raise RefsError(" ".join(f"invalid reference: {_one_error(e)}".split())) from e
    if key is None:
        key = make_key(ref.authors, ref.year, ref.title, set(refs))
    refs[key] = ref
    save_refs(project, refs)
    return key


def want(project: Project, key: str, by=(), priority: str | None = None) -> Ref:
    refs = load_refs(project)
    if key not in refs:
        raise RefsError(_msg(f"{key}: unknown key"))
    cur = refs[key]
    wanted_by = list(cur.wanted_by) + [b for b in dict.fromkeys(by)
                                       if b not in cur.wanted_by]
    update = {"wanted_by": wanted_by}
    if priority is not None:
        update["priority"] = priority
    try:
        new = Ref.model_validate({**cur.model_dump(), **update})
    except ValidationError as e:
        raise RefsError(_msg(f"{key}: {_one_error(e)}")) from e
    refs[key] = new
    save_refs(project, refs)
    return new


def settle_status(current: str, has_pdf: bool, summary_read: str | None) -> str:
    if summary_read == "full-text":
        return "summarized"
    if has_pdf or current in ("have", "summarized"):
        return "have"
    return "wanted"
