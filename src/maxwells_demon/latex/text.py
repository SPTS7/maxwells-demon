"""Character-level escaping for pdflatex: the fixed ASCII escapes and the Unicode table.

Pure. A character with no fixed mapping is a `file:line` problem, never guessed."""
import re

from maxwells_demon.checks.numbers import TAG
from maxwells_demon.latex.common import Problem

_ASCII = {
    "&": "\\&", "%": "\\%", "$": "\\$", "#": "\\#", "_": "\\_", "{": "\\{", "}": "\\}",
    "~": "\\textasciitilde{}", "^": "\\textasciicircum{}", "\\": "\\textbackslash{}",
}

_LOWER_GREEK = (  # U+03B1 to U+03C9, in code point order; None has no command
    "alpha", "beta", "gamma", "delta", "varepsilon", "zeta", "eta", "theta", "iota",
    "kappa", "lambda", "mu", "nu", "xi", None, "pi", "rho", "varsigma", "sigma", "tau",
    "upsilon", "varphi", "chi", "psi", "omega",
)
_OTHER_GREEK = {
    "ϵ": "epsilon", "ϑ": "vartheta", "ϕ": "phi", "ϖ": "varpi", "ϱ": "varrho",
    "Γ": "Gamma", "Δ": "Delta", "Θ": "Theta", "Λ": "Lambda", "Ξ": "Xi", "Π": "Pi",
    "Σ": "Sigma", "Υ": "Upsilon", "Φ": "Phi", "Ψ": "Psi", "Ω": "Omega",
}

UNICODE: dict[str, str] = {
    "±": "\\ensuremath{\\pm}",
    "≠": "\\ensuremath{\\neq}",
    "−": "\\ensuremath{-}",
    "→": "\\ensuremath{\\rightarrow}",
    "∞": "\\ensuremath{\\infty}",
    "·": "\\ensuremath{\\cdot}",
    "\u00a0": "~",
    "×": "\\ensuremath{\\times}",
    "µ": "\\textmu{}",
    "°": "\\textdegree{}",
    "Å": "\\AA{}",
    "≈": "\\ensuremath{\\approx}",
    "–": "--",
    "—": "---",
    "‘": "`",
    "’": "'",
    "“": "``",
    "”": "''",
    "…": "\\ldots{}",
    "≤": "\\ensuremath{\\leq}",
    "≥": "\\ensuremath{\\geq}",
    **{chr(0x03B1 + i): f"$\\{name}$" for i, name in enumerate(_LOWER_GREEK) if name},
    **{c: f"$\\{name}$" for c, name in _OTHER_GREEK.items()},
}


_MATH_SCRIPT = re.compile(r"<(sub|sup)>(.*?)</\1>", re.I | re.S)


def html_in_math(math: str) -> str:
    """`<sub>x</sub>` and `<sup>x</sup>` written inside maths become `_{x}` and `^{x}`."""
    return _MATH_SCRIPT.sub(lambda m: ("_{" if m.group(1).lower() == "sub" else "^{")
                            + m.group(2) + "}", math)


def _math_symbols() -> dict[str, str]:
    out = {}
    for c, v in UNICODE.items():
        if v.startswith("\\ensuremath{"):
            out[c] = v[len("\\ensuremath{"):-1]
        elif v.startswith("$\\") and v.endswith("$"):
            out[c] = v[1:-1]
    out.update({"µ": "\\mu", "°": "^\\circ", "−": "-", "·": "\\cdot", "\u00a0": " "})
    # a command word needs a delimiter, or `$αx$` would read `\alphax`
    return {c: v + " " if v[-1:].isalpha() else v for c, v in out.items()}


MATH_SYMBOLS = _math_symbols()


def normalize_math(math: str) -> str:
    """Maths with `<sub>`/`<sup>` and the Unicode symbols of the text table as commands."""
    return "".join(MATH_SYMBOLS.get(c, c) for c in html_in_math(math))


def _add(problems: list[Problem], problem: Problem) -> None:
    if problem not in problems:
        problems.append(problem)


def _latin1_letter(c: str) -> bool:
    return "À" <= c <= "ÿ" and c not in "×÷"


def _control(c: str) -> bool:
    return (c < " " and c not in "\n\t") or c == "\x7f"


def _escape(s: str, file: str, line: int, problems: list[Problem], table: dict[str, str],
            where: str) -> str:
    out: list[str] = []
    for i, c in enumerate(s):
        if _control(c):
            _add(problems, Problem(file, line + s.count("\n", 0, i),
                                   f"control character U+{ord(c):04X}"))
        elif c in _ASCII:
            out.append(_ASCII[c])
        elif c < "\x80" or _latin1_letter(c):
            out.append(c)
        elif c in table:
            out.append(table[c])
        else:
            _add(problems, Problem(file, line + s.count("\n", 0, i),
                                   f"character U+{ord(c):04X} is not supported{where}"
                                   " by the pdflatex draft"))
    return "".join(out)


def escape_text(s: str, file: str, line: int, problems: list[Problem]) -> str:
    """Escape prose for pdflatex; `line` is the line of `s`'s first character."""
    return _escape(s, file, line, problems, UNICODE, "")


def escape_code(s: str, file: str, line: int, problems: list[Problem]) -> str:
    """Escape a code span for `\\texttt`; only Latin-1 letters pass as non-ASCII."""
    return _escape(s, file, line, problems, {}, " in code")


def check_math(math: str, file: str, line: int, problems: list[Problem]) -> None:
    """Maths is copied byte for byte; report what pdflatex maths or the claim checks cannot take."""
    for m in TAG.finditer(math):
        _add(problems, Problem(file, line + math.count("\n", 0, m.start()),
                               "claim tag inside maths: put it after the closing $"))
    for i, c in enumerate(math):
        if c >= "\x80":
            _add(problems, Problem(file, line + math.count("\n", 0, i),
                                   f"non-ASCII character U+{ord(c):04X} in maths; use a command"))


def escape_url(url: str) -> str:
    """Escape a URL for `\\url` and `\\href`."""
    return "".join("\\" + c if c in "%#\\" else c for c in url)
