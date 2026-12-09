"""Outline and split one text by heading rules and line ranges. Pure: text in, data out."""

import datetime
import re
import unicodedata
from dataclasses import dataclass, field

from maxwells_demon.adopt import AdoptError
from maxwells_demon.model.adopt import Entry

_HEADING = re.compile(r"^(#{1,6}) ")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LOG_DATE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")
# Groups a section rule's heading must capture, per kind (see model.adopt.SectionRule).
_REQUIRED = {"claim": ("alias", "statement"), "decision": ("title",), "log": ("date",)}


class SplitError(AdoptError):
    """A file cannot be split as the mapping says."""


def decode(data: bytes, path: str) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SplitError(f"{path} is not UTF-8; archive it or convert it first") from None
    return text.replace("\r\n", "\n")


def _lines(text: str) -> list[str]:
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


@dataclass
class Heading:
    line: int
    level: int
    text: str
    end: int


def outline(text: str) -> list[Heading]:
    lines = _lines(text)
    found: list[Heading] = []
    fence: tuple[str, int] | None = None
    for i, raw in enumerate(lines, 1):
        m = _FENCE.match(raw)
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1] \
                    and not raw.strip().strip(fence[0]):
                fence = None
            continue
        if m:
            fence = (m.group(1)[0], len(m.group(1)))
            continue
        h = _HEADING.match(raw)
        if h:
            found.append(Heading(i, len(h.group(1)), raw, len(lines)))
    for k, h in enumerate(found):
        for nxt in found[k + 1:]:
            if nxt.level <= h.level:
                h.end = nxt.line - 1
                break
    return found


def render_outline(text: str, level: int | None = None, grep: str | None = None,
                   limit: int = 200) -> str:
    try:
        rx = re.compile(grep) if grep else None
    except re.error as e:
        raise SplitError(f"--grep is not a valid regex: {e}") from None
    keep = [h for h in outline(text)
            if (level is None or h.level <= level) and (rx is None or rx.search(h.text))]
    out = [f"{h.line}-{h.end}  {h.level}  {h.text[:80]}" for h in keep[:limit]]
    if len(keep) > limit:
        out.append(f"… {len(keep) - limit} more; narrow with --grep or --level")
    return "\n".join(out)


def slugify(title: str) -> str:
    ascii_ = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")[:40].strip("-")
    return slug or "item"


@dataclass
class Piece:
    kind: str
    lines: tuple[int, int]
    text: str
    fields: dict = field(default_factory=dict)


def _check_date(value: str, where: str) -> datetime.date:
    try:
        return datetime.date.fromisoformat(value if len(value) == 10 else value + "-01")
    except ValueError:
        raise SplitError(f"{where}: date {value!r} is not YYYY-MM-DD or YYYY-MM") from None


def _text(lines: list[str], a: int, b: int) -> str:
    return "\n".join(lines[a - 1:b]) + "\n"


def pieces(text: str, entry: Entry) -> list[Piece]:
    where = entry.from_
    lines = _lines(text)
    n = len(lines)
    found: list[Piece] = []
    for part in entry.parts:
        a, b = part.lines
        if b > n:
            raise SplitError(f"{where}: lines {a}-{b} are past the end of the file ({n} lines)")
        fields = part.model_dump(exclude={"kind", "lines"}, include=part.model_fields_set)
        found.append(Piece(part.kind, (a, b), _text(lines, a, b), fields))

    heads = outline(text)
    for rule in entry.sections:
        rx = re.compile(rule.heading)
        within = re.compile(rule.within) if rule.within else None
        count = 0
        stack: list[Heading] = []
        for h in heads:
            while stack and stack[-1].level >= h.level:
                stack.pop()
            ancestors = list(stack)
            stack.append(h)
            m = rx.search(h.text)
            if not m or (within and not any(within.search(a.text) for a in ancestors)):
                continue
            count += 1
            g = {k: v for k, v in m.groupdict().items() if v is not None}
            at = f"{where} line {h.line}"
            for name in _REQUIRED[rule.kind]:
                if name not in g:
                    raise SplitError(f"{at}: heading {h.text!r} matches rule {rule.heading!r} "
                                     f"but captures no {name}")
            if rule.kind == "claim":
                g["alias"] = rule.alias_prefix + g["alias"]
            elif rule.kind == "decision":
                g["slug"] = slugify(g["title"])
                if "date" in g:
                    g["date"] = _check_date(g["date"], at)
            else:
                d = g["date"]
                if not _LOG_DATE.match(d):
                    raise SplitError(f"{at}: date {d!r} is not YYYY-MM-DD or YYYY-MM")
                _check_date(d, at)
                g["month"] = d[:7]
            found.append(Piece(rule.kind, (h.line, h.end), _text(lines, h.line, h.end), g))
        if count == 0:
            raise SplitError(f"{where}: section rule {rule.heading!r} matches no heading")

    found.sort(key=lambda p: p.lines)
    for prev, nxt in zip(found, found[1:]):
        if nxt.lines[0] <= prev.lines[1]:
            raise SplitError(f"{where}: lines {prev.lines[0]}-{prev.lines[1]} ({prev.kind}) and "
                             f"{nxt.lines[0]}-{nxt.lines[1]} ({nxt.kind}) share line "
                             f"{nxt.lines[0]}")
    seen: set[str] = set()
    for p in found:
        alias = p.fields.get("alias") if p.kind == "claim" else None
        if alias is not None:
            if alias in seen:
                raise SplitError(f"{where}: duplicate claim alias {alias!r}")
            seen.add(alias)
    return found


def uncovered(text: str, found: list[Piece]) -> list[tuple[int, int]]:
    lines = _lines(text)
    taken: set[int] = set()
    for p in found:
        taken.update(range(p.lines[0], p.lines[1] + 1))
    out: list[tuple[int, int]] = []
    start = None
    for i in range(1, len(lines) + 2):
        free = i <= len(lines) and i not in taken
        if free and start is None:
            start = i
        elif not free and start is not None:
            if any(lines[j - 1].strip() for j in range(start, i)):
                out.append((start, i - 1))
            start = None
    return out
