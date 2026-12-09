"""numbers: every number quoted with a claim tag must match that claim's values."""
import math
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import load_records, markdown_files, rel

# The lookbehind keeps dates (2026-12-09), ranges (0.7-0.8), thousands separators
# (1,234), ratios (3/4) and times (12:30) from yielding a partial number.
NUMBER_TAG = re.compile(r"(?<![\w.,/:-])(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*\[(C-\d{4,})\]")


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
        for m in NUMBER_TAG.finditer(text):
            quoted, cid = m.group(1), m.group(2)
            line = text.count("\n", 0, m.start()) + 1

            def bad(msg):
                out.append(Finding("error", "numbers", path, f"line {line}: {msg}"))

            r = claims.get(cid)
            if r is None:
                bad(f"{quoted} [{cid}]: claim {cid} does not exist")
            elif r.error:
                continue  # schema reports the unreadable claim
            elif r.model.status == "refuted":
                bad(f"{quoted} [{cid}]: claim {cid} is refuted")
            elif r.model.superseded_by:
                bad(f"{quoted} [{cid}]: claim {cid} is superseded by {r.model.superseded_by}")
            elif not quoted_matches(quoted, _flatten(r.model.values)):
                bad(f"{quoted} [{cid}] does not match any value of {cid} "
                    f"({', '.join(repr(v) for v in _flatten(r.model.values)) or 'none'})")
    return out
