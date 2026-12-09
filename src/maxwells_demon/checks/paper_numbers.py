"""untagged-number: a result-like number in a Markdown manuscript without a claim tag.

A number needs a tag when it is a decimal (`0.5`), in scientific notation (`1e-3`,
`1.2 × 10^-3`), carries an uncertainty (`3 ± 1`) or is a percentage (`50%`). Plain
integers never do (years, sample sizes, section numbers). Not reported: numbers inside
a tagged quote (uncertainty included), dotted versions (`1.2.3`), cross-references
(`Section 3.2`, `Eq. (4.5)`), anything in code, HTML comments, link targets or URLs,
and values numerically equal to an entry of the paper's `untagged_ok`.

Tagged numbers themselves are checked by the `numbers` rule, which already reads every
Markdown manuscript. `quotes` and `strip_tags` serve `demon export`."""
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from maxwells_demon import papers
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.numbers import NUMBER_TAG
from maxwells_demon.literature.citations import mask_code
from maxwells_demon.papers import ManuscriptFile

_FRONT_MATTER = re.compile(r"\A---[ \t]*\r?\n.*?^---[ \t]*$", re.M | re.S)
TAG_STRIP = re.compile(r"[ \t]*\[C-\d{4,}\]")  # a claim tag and the blanks before it
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
_LINK_TARGET = re.compile(r"(?<=\])\([^)\n]*\)")
_URL = re.compile(r"https?://\S+")
_PM = r"(?:±|\+/-|\+-)"
_VALUE = re.compile(
    # 1: digits, possibly dotted (`1.2.3`), with thousands separators (`1,234.5`) or a
    # bare fraction (`.05`); `,` in the lookbehind keeps `12,34.5` from giving `34.5`
    r"(?<![\w.,])(-?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)*|\.\d+))"
    r"(?:([eE][-+]?\d+)|\s*×\s*10\^\{?([-+]?\d+)\}?)?"  # 2: e-exponent, 3: × 10^n
    rf"(\s*{_PM}|\s?%)?")                             # 4: uncertainty or percent follows
_AFTER_PM = re.compile(rf"{_PM}\s*$")
_XREF = re.compile(r"(?:§|\b(?:Sec(?:tion)?|Figs?|Figures?|Tab(?:le)?|Eqs?|Equations?"
                   r"|Appendix|Chapter|Ch)\.?)\s*\(?$", re.I)
_SHOWN = 8


@dataclass
class Quote:
    line: int
    number: str
    claim: str


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _blank(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def strip_tags(text: str) -> str:
    """Remove every claim tag and the blanks before it; no other character changes."""
    return TAG_STRIP.sub("", text)


def quotes(f: ManuscriptFile) -> list[Quote]:
    """One per tag that has a number before it (the `numbers` rule's pairing)."""
    return [Quote(_line(f.text, m.start(2)), m.group(1), m.group(2))
            for m in NUMBER_TAG.finditer(f.text)]


def mask(text: str) -> str:
    """Same length, newlines kept; a leading YAML front-matter block, code, HTML
    comments, link targets and URLs blanked."""
    text = mask_code(_FRONT_MATTER.sub(_blank, text))
    for pattern in (_COMMENT, _LINK_TARGET, _URL):
        text = pattern.sub(_blank, text)
    return text


def parse_ok(v: float | str) -> Decimal | None:
    """An `untagged_ok` entry as a finite Decimal, or None if it is not a number."""
    try:
        d = Decimal(str(v).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _ok_set(ok: list[float | str]) -> set[Decimal]:
    return {d for d in map(parse_ok, ok) if d is not None}


def untagged(text: str, ok: list[float | str]) -> list[tuple[int, str]]:
    """`(line, number)` for every number that needs a claim tag and has none."""
    text = mask(text)
    tagged = [(m.start(), m.end()) for m in NUMBER_TAG.finditer(text)]
    allowed = _ok_set(ok)
    out = []
    for m in _VALUE.finditer(text):
        digits, exp, times, follow = m.groups()
        if digits.count(".") > 1:
            continue  # a dotted version
        if not ("." in digits or exp or times or follow):
            continue  # a plain integer
        s = m.start()
        if any(a <= s < b for a, b in tagged):
            continue
        before = text[max(0, s - 16):s]
        if _AFTER_PM.search(before) or _XREF.search(before):
            continue  # an uncertainty of the value before, or a cross-reference
        number = f"{digits}e{times}" if times else digits + (exp or "")
        if Decimal(number.replace(",", "")) in allowed:
            continue
        out.append((_line(text, s), number))
    return out


@register("untagged-number")
def untagged_number(project) -> list[Finding]:
    out = []
    for rec in papers.load_papers(project):
        if rec.error or rec.model.status == "dropped":
            continue
        for f in papers.manuscript_files(rec):
            hits = untagged(f.text, rec.model.untagged_ok)
            if not hits:
                continue
            shown = ", ".join(f"line {ln} ({n})" for ln, n in hits[:_SHOWN])
            if len(hits) > _SHOWN:
                shown += f", … and {len(hits) - _SHOWN} more"
            out.append(Finding(
                "warning", "untagged-number", f.rel,
                f"{len(hits)} untagged numbers: {shown} — tag them [C-nnnn] or list "
                "parameters under untagged_ok in paper.yaml"))
    return out
