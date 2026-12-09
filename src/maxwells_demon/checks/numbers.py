"""numbers: every number quoted with a claim tag must match that claim's values;
a tag with no number before it is reported as unchecked (warning), and a tag of a
refuted or superseded claim is an error wherever it appears."""
import math
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import load_records, markdown_files, rel

# The lookbehind keeps dates (2026-12-09), ranges (0.7-0.8), thousands separators
# (1,234), ratios (3/4) and times (12:30) from yielding a partial number.
# Between the number and its tag we allow closing markup (`**5.0**`, `$1.5$`), a
# percent sign, or a short unit (up to three tokens such as `GeV`, `m/s`, `GeV/c^2`).
_MARKUP = r"(?:\*{1,2}|_{1,2}|\$|`)"
_UNIT_ATOM = r"[A-Za-zµμΩÅ°]{1,5}(?:\^[-+]?\d{1,2})?"
_UNIT_TOKEN = rf"{_UNIT_ATOM}(?:[/·]{_UNIT_ATOM})*"
NUMBER_TAG = re.compile(
    r"(?<![\w.,/:-])(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)"
    rf"{_MARKUP}?(?:\s?%|(?:\s+{_UNIT_TOKEN}){{1,3}})?{_MARKUP}?"
    r"\s*\[(C-\d{4,})\]")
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
            cid, quoted = t.group(1), quoted_at.get(t.start())
            line = text.count("\n", 0, t.start()) + 1
            label = f"{quoted} [{cid}]" if quoted is not None else f"[{cid}]"

            def finding(msg, level="error", rule="numbers"):
                out.append(Finding(level, rule, path, f"line {line}: {msg}"))

            r = claims.get(cid)
            if r is None:
                finding(f"{label}: claim {cid} does not exist")
            elif r.error:
                continue  # schema reports the unreadable claim
            elif r.model.status == "refuted":
                finding(f"{label}: claim {cid} is refuted")
            elif r.model.superseded_by:
                finding(f"{label}: claim {cid} is superseded by {r.model.superseded_by}")
            elif quoted is None:
                finding(f"[{cid}] tag not checked: no number found directly before it",
                        level="warning", rule="unchecked-tag")
            elif not quoted_matches(quoted, _flatten(r.model.values)):
                finding(f"{label} does not match any value of {cid} "
                        f"({', '.join(repr(v) for v in _flatten(r.model.values)) or 'none'})")
    return out
