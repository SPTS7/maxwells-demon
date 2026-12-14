"""untagged-number: a result-like number in a Markdown manuscript without a claim tag.

A number needs a tag when it is a decimal (`0.5`), in scientific notation (`1e-3`,
`1.2 × 10^-3`), carries an uncertainty (`3 ± 1`) or is a percentage (`50%`). Plain
integers never do (years, sample sizes, section numbers). Not reported: numbers inside
a tagged quote (uncertainty included), dotted versions (`1.2.3`), cross-references
(`Section 3.2`, `Eq. (4.5)`), anything in code, HTML comments, link targets or URLs,
and values numerically equal to an entry of the paper's `untagged_ok`.

A number written in words (`seven thousandths`, `zero point zero seven`, `plus or minus two`,
`twenty percent`) is reported per phrase; a claim tag right after it silences it.

Tagged numbers themselves are checked by the `numbers` rule, which already reads every
Markdown manuscript. `quotes` and `strip_tags` serve `demon export`."""
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from maxwells_demon import aliases, papers
from maxwells_demon import checks
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.numbers import NUMBER_TAG, judge, number_tag
from maxwells_demon.checks.records import load_records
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
# a heading's own section number (`1.`, `3.2.1`, `A.`, `A.1`) is numbering, not a result
_HEADING_NUMBER = re.compile(
    r"^(#{1,6}[ \t]+)(\d+(?:\.\d+)*\.?|[A-Z](?:\.\d+)+\.?|[A-Z]\.)(?=[ \t])", re.M)
_CITATION = re.compile(r"\[@[^\]\n]*\]")

_UNITS = (r"zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|"
          r"fourteen|fifteen|sixteen|seventeen|eighteen|nineteen")
_TENS = r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
_NUMWORD = rf"(?:(?:{_TENS})(?:-(?:{_UNITS}))?|{_UNITS}|hundred|thousand|million)\b"
_NUMWORDS = rf"{_NUMWORD}(?:[ \t]+(?:and[ \t]+)?{_NUMWORD})*"
_FRACTION = r"(?:tenths?|hundredths?|thousandths?|millionths?|percent|per[ \t]+cent)"
_SPELLED = re.compile(
    rf"\b(?:plus[ \t-]+or[ \t-]+minus[ \t]+{_NUMWORDS}(?:[ \t]+{_FRACTION}\b)?"
    rf"|{_NUMWORDS}[ \t]+point[ \t]+{_NUMWORDS}\b"
    rf"|{_NUMWORDS}[ \t]+{_FRACTION}\b)", re.I)
_TAG_AFTER = re.compile(r"[ \t]*\[C-\d{4,}\]")


@dataclass
class Quote:
    line: int
    number: str
    claim: str


def legacy_pattern(rec) -> str | None:
    """The paper's `legacy_tags` pattern, or None."""
    lt = getattr(rec.model, "legacy_tags", None)
    return lt.pattern if lt else None


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _blank(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def strip_tags(text: str, legacy: str | None = None) -> str:
    """Remove every claim tag (and legacy tag) and the blanks before it; no other
    character changes."""
    text = TAG_STRIP.sub("", text)
    return re.sub(rf"[ \t]*(?:{legacy})", "", text) if legacy else text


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


def _skip_references(text: str, legacy: str | None) -> str:
    """`text` with section numbers in headings, `[@key]` citations and legacy tags
    blanked (same length)."""
    text = _HEADING_NUMBER.sub(lambda m: m.group(1) + _blank_str(m.group(2)), text)
    text = _CITATION.sub(_blank, text)
    return re.sub(legacy, _blank, text) if legacy else text


def _blank_str(s: str) -> str:
    return " " * len(s)


def untagged(text: str, ok: list[float | str],
             legacy: str | None = None) -> list[tuple[int, str]]:
    """`(line, number)` for every number that needs a claim tag and has none. `legacy`
    is the paper's extra tag pattern: its tags count as tags and their text is skipped."""
    text = mask(text)
    tagged = [(m.start(), m.end()) for m in NUMBER_TAG.finditer(text)]
    if legacy:
        tagged += [(m.start(), m.end()) for m in number_tag(legacy).finditer(text)]
    text = _skip_references(text, legacy)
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


def spelled_numbers(text: str) -> list[tuple[int, str]]:
    """`(line, phrase)` for each number written in words (`seven thousandths`,
    `zero point zero seven`, `plus or minus two`) that no claim tag follows."""
    text = mask(text)
    out = []
    for m in _SPELLED.finditer(text):
        if _TAG_AFTER.match(text, m.end()):
            continue
        out.append((_line(text, m.start()), " ".join(m.group(0).split())))
    return out


_SECTION = re.compile(r"^#{1,2}[ \t]+(.*?)[ \t#]*$", re.M)


def by_section(text: str, hits: list[tuple[int, str]]) -> str:
    """`Results 412, Methods 120`: findings per nearest preceding `#`/`##` heading,
    most first (ties in document order)."""
    heads = [(_line(text, m.start()), m.group(1)) for m in _SECTION.finditer(mask(text))]
    counts: dict[str, int] = {}
    for ln, _ in hits:
        name = "(before first heading)"
        for h_ln, h in heads:
            if h_ln > ln:
                break
            name = h
        counts[name] = counts.get(name, 0) + 1
    return ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))


@register("untagged-number")
def untagged_number(project) -> list[Finding]:
    out = []
    for rec in papers.load_papers(project):
        if rec.error or rec.model.status == "dropped":
            continue
        for f in papers.manuscript_files(rec):
            for ln, phrase in spelled_numbers(f.text):
                out.append(Finding(
                    "warning", "untagged-number", f.rel,
                    f'line {ln}: "{phrase}" is a number in words; write it as digits and '
                    "tag it [C-nnnn], or rephrase without a value"))
            hits = untagged(f.text, rec.model.untagged_ok, legacy_pattern(rec))
            if not hits:
                continue
            cap = len(hits) if checks.FULL else _SHOWN
            shown = ", ".join(f"line {ln} ({n})" for ln, n in hits[:cap])
            if len(hits) > cap:
                shown += f", … and {len(hits) - cap} more"
            out.append(Finding(
                "warning", "untagged-number", f.rel,
                f"{len(hits)} untagged numbers: {shown} — tag them [C-nnnn] or list "
                "parameters under untagged_ok in paper.yaml\n"
                f"  by section: {by_section(f.text, hits)}"))
    return out


_FOREIGN_LIMIT = 20
# `[...]` that is not a link, image, task box or reference definition, and holds a digit
_BRACKET = re.compile(r"\[(?!@|C-\d{4,}\])[^\[\]\n]{0,40}\d[^\[\]\n]{0,40}\](?![(\[:])")


def legacy_tags(rec, text: str) -> list[tuple[int, str, str | None]]:
    """`(line, old id, number quoted with it or None)` per legacy tag in `text`."""
    pattern = legacy_pattern(rec)
    if not pattern:
        return []
    text = mask(text)
    quoted_at = {m.start("tag"): m.group(1)
                 for m in number_tag(f"(?P<tag>{pattern})").finditer(text)}
    return [(_line(text, t.start()), t.group(1), quoted_at.get(t.start()))
            for t in re.finditer(pattern, text)]


@register("legacy-tags")
def legacy_tag_rule(project) -> list[Finding]:
    out = []
    claims = {r.expected_id: r for r in load_records(project) if r.kind == "claim"}
    for rec in papers.load_papers(project):
        if rec.error or rec.model.status == "dropped":
            continue
        total = foreign = 0
        for f in papers.manuscript_files(rec):
            if not legacy_pattern(rec):
                foreign += len(_BRACKET.findall(mask_code(f.text)))
                continue
            for ln, old, quoted in legacy_tags(rec, f.text):
                total += 1
                cid = aliases.resolve(project, old)
                if cid is None or cid not in claims:
                    out.append(Finding("error", "legacy-tags", f.rel,
                                       f"line {ln}: unknown legacy tag {old}"))
                    continue
                if quoted is None:
                    continue  # a tag with no number before it has nothing to check
                bad = judge(claims, cid, quoted, shown=old)
                if bad:
                    out.append(Finding(bad[0], bad[1], f.rel, f"line {ln}: {bad[2]}"))
        if total:
            out.append(Finding("warning", "legacy-tags", rec.rel,
                               f"{total} legacy tags; retag them as [C-NNNN]"))
        if foreign > _FOREIGN_LIMIT:
            out.append(Finding(
                "warning", "legacy-tags", rec.rel,
                f"{foreign} bracketed tags not of the form [C-NNNN]; set legacy_tags in "
                "paper.yaml if they are claim ids"))
    return out
