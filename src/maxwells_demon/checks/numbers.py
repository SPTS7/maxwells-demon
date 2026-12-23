"""numbers: every number quoted with a claim tag must match that claim's values;
a tag with no number before it is reported as unchecked (warning), and a tag of a
refuted or superseded claim is an error wherever it appears."""
import math
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import load_records, markdown_files, rel

# The lookbehind keeps dates (2026-12-09), ranges (0.7-0.8), ratios (3/4) and times (12:30) from yielding a partial number; a leading
# `_`/`__` counts as emphasis only when it does not follow a word character.
# Between the number and its tag we allow an uncertainty (`± 0.002`, `+/- 0.002`; the
# central value is the one checked), closing markup (`**5.0**`, `$1.5$`, `_5.0_`), a
# percent sign, or up to three unit tokens from an allowlist of unit symbols with
# optional SI prefixes (`GeV`, `m/s^2`, `GeV/c^2`, `cm^-1`), then a level `(95% CI)`. Anything else (prose such as
# `Table 2 shows [C-0001]`) is not a quoted number and the tag is reported unchecked.
_MARKUP = r"(?:\*{1,2}|_{1,2}|\$|`)"
_PREFIX = r"(?:da|[YZEPTGMkhdcmµμunpfazy])"
_BASE = (r"(?:eV|Hz|Pa|rad|sr|mol|cd|m|s|g|K|T|b|V|A|J|W|N|C|F|Ω|L)")
_EXP = r"(?:\^[-+]?\d{1,2}|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]{1,2})"
_UNIT_ATOM = rf"(?:{_PREFIX}?{_BASE}|c|σ){_EXP}?"
_UNIT_TOKEN = rf"{_UNIT_ATOM}(?:[/·]{_UNIT_ATOM})*(?![\w^])"
# Thousands separators (`1,234.5`) are read as part of the number, the same way
# `untagged-number` reads them; `12,34.5` never yields a partial `34.5`.
_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?"
_START = r"(?:(?<![\w.,/:-])|(?<=(?<!\w)_)|(?<=(?<!\w)__))"
_NUMBER_HEAD = (rf"{_START}(-?{_NUM})"
                rf"(?:\s*(?:±|\+/-|\+-)\s*{_NUM})?"
                rf"{_MARKUP}?(?:\s?%|(?:\s+{_UNIT_TOKEN}){{1,3}})?{_MARKUP}?\s*"
                rf"(?:\(\d{{2}}(?:\.\d+)?\s?%(?:\s?CI)?\)\s*)?")
NUMBER_TAG = re.compile(_NUMBER_HEAD + r"\[(C-\d{4,})\]")


def number_tag(tag_pattern: str) -> re.Pattern:
    """`NUMBER_TAG` for another tag form: the pattern (one group, the id) follows the
    number the same way; group 1 is the number, group 2 the id."""
    return re.compile(_NUMBER_HEAD + tag_pattern)


TAG = re.compile(r"\[(C-\d{4,})\]")


def _flatten(values: dict) -> list[float]:
    out: list[float] = []
    for v in values.values():
        out.extend(v if isinstance(v, list) else [v])
    return out


def _candidates(v: float, quoted: str) -> set[Decimal]:
    """`v` rounded the way `quoted` is written: to its decimal places, or (scientific
    notation) to its significant digits. Both the exact binary rounding (as Python's
    format does) and half-up rounding of the shortest decimal form are accepted."""
    mantissa, _, _ = quoted.lower().partition("e")
    if "e" in quoted.lower():
        sig = max(1, len(mantissa.lstrip("-").replace(".", "").lstrip("0")))
        d = Decimal(repr(v))
        if d == 0:
            half_up = d
        else:
            exp = d.adjusted() - sig + 1
            half_up = d.quantize(Decimal(1).scaleb(exp), rounding=ROUND_HALF_UP)
        return {Decimal(f"{v:.{sig - 1}e}"), half_up}
    places = len(mantissa.partition(".")[2])
    half_up = Decimal(repr(v)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return {Decimal(f"{v:.{places}f}"), half_up}


def quoted_matches(quoted: str, values: list[float]) -> bool:
    quoted = quoted.replace(",", "")
    q = Decimal(quoted)
    for v in values:
        if not math.isfinite(v):
            continue
        try:
            if q in _candidates(float(v), quoted):
                return True
        except InvalidOperation:
            continue
    return False


def judge(claims: dict, cid: str, quoted: str | None, shown: str | None = None):
    """What is wrong with `quoted` (a number or None) tagged with claim `cid`:
    `(level, rule, message)`, or None when fine. `shown` is how the tag is written."""
    shown = shown or cid
    label = f"{quoted} [{shown}]" if quoted is not None else f"[{shown}]"
    r = claims.get(cid)
    if r is None:
        return "error", "numbers", f"{label}: claim {cid} does not exist"
    if r.error:
        return None  # schema reports the unreadable claim
    if r.model.status == "refuted":
        return "error", "numbers", f"{label}: claim {cid} is refuted"
    if r.model.superseded_by:
        return ("error", "numbers",
                f"{label}: claim {cid} is superseded by {r.model.superseded_by}")
    if quoted is None:
        return ("warning", "unchecked-tag",
                f"[{shown}] tag not checked: no number found directly before it")
    if not quoted_matches(quoted, _flatten(r.model.values)):
        return ("error", "numbers", f"{label} does not match any value of {cid} "
                f"({', '.join(repr(v) for v in _flatten(r.model.values)) or 'none'})")
    return None


@register("numbers")
def numbers(project) -> list[Finding]:
    out = []
    claims = {r.expected_id: r for r in load_records(project) if r.kind == "claim"}
    for p in markdown_files(project):
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        path = rel(project, p)
        # tag position -> the number quoted with it
        quoted_at = {m.start(2) - 1: m.group(1) for m in NUMBER_TAG.finditer(text)}
        for t in TAG.finditer(text):
            cid = t.group(1)
            line = text.count("\n", 0, t.start()) + 1
            bad = judge(claims, cid, quoted_at.get(t.start()))
            if bad:
                out.append(Finding(bad[0], bad[1], path, f"line {line}: {bad[2]}"))
    return out
