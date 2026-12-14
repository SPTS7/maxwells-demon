"""Inline pass of the Markdown subset: one paragraph's text in, LaTeX out.

Pure. One left-to-right pass: code spans and maths are found first (and masked), then
claim tags, then the rest. Output lines map one-to-one onto input lines, and anything
outside the subset is a `file:line` problem, never plain text."""
import re
import string
from dataclasses import dataclass, field

from maxwells_demon.checks.paper_numbers import TAG_STRIP, strip_tags
from maxwells_demon.latex.common import Problem
from maxwells_demon.latex.text import (
    check_math, escape_code, escape_text, escape_url, normalize_math)
from maxwells_demon.literature.citations import _KEY, KEY_GRAMMAR

_K = KEY_GRAMMAR
_CITES = re.compile(rf"@{_K}(?:\s*;\s*@{_K})*")
_KEY_IN = re.compile(rf"@({_K})")
_LOCATOR = re.compile(rf"@({_K})\s*,\s*(\S.*)", re.S)
_MULTI_LOCATOR = re.compile(rf"@{_K}(?:\s*;\s*@{_K})+\s*,.*", re.S)
_XREF = re.compile(r"(?<![A-Za-z0-9_.])@(eq|fig|tab):([a-z0-9][a-z0-9_-]*)")
_BAD_XREF = re.compile(r"(?:(?<=^)|(?<=[\s(\[{\"']))@([a-z]+):([a-z0-9][a-z0-9_-]*)")
_XREF_OUT = {"eq": "\\eqref{{{}}}", "fig": "Figure~\\ref{{{}}}", "tab": "Table~\\ref{{{}}}"}
_AUTOLINK = re.compile(r"<([A-Za-z][A-Za-z0-9+.-]{1,31}:[^\s<>]*)>")
_HTML = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(\s[^<>]*)?/?>")
_BR = re.compile(r"<br\s*/?>", re.I)
_SCRIPT = re.compile(r"<(sub|sup)>", re.I)
_SCRIPT_CMD = {"sub": "\\textsubscript{", "sup": "\\textsuperscript{"}
_PUNCT = frozenset(string.punctuation)
_COMMAND = re.compile(r"\\[A-Za-z]+")
_MASK = "\ue000"
_BREAK = "\ue001"  # a hard break, resolved once the whole paragraph is converted
_BREAK_BEFORE = re.compile(_BREAK + r"(?=\n[ \t]*[\[*])")  # LaTeX would read \\[ or \\*
_EMPHASIS = {1: ("\\emph{", "}"), 2: ("\\textbf{", "}"), 3: ("\\textbf{\\emph{", "}}")}


@dataclass
class Refs:
    """Cross-references and citation keys met, as `(label or key, file, line)`."""

    refs: list[tuple[str, str, int]] = field(default_factory=list)
    cites: list[tuple[str, str, int]] = field(default_factory=list)
    unknown: list[tuple[str, str, str, int]] = field(default_factory=list)  # prefix, name, file, line


def convert_inline(text: str, file: str, line: int, problems: list[Problem], refs: Refs,
                   cell: bool = False) -> str:
    """Convert inline Markdown to LaTeX. `line` is the line of `text`'s first character;
    in a table `cell` a `<br>` becomes a space (a `\\\\` would end the row)."""
    c = _Converter(text, file, line, problems, refs)
    c.cell = cell
    out = _BREAK_BEFORE.sub(lambda _: "\\\\{}", c.convert(0, len(text)))
    return out.replace(_BREAK, "\\\\")


class _Converter:
    def __init__(self, text: str, file: str, line: int, problems: list[Problem], refs: Refs):
        self.text, self.file, self.line = text, file, line
        self.problems, self.refs = problems, refs
        self.spans: dict[int, tuple[int, str]] = {}  # start -> (end, output)
        self.cell = False
        self.tie = False  # inside a citation locator: blanks in plain text become ~
        self._find_code_and_maths()
        masked = list(text)
        for start, (end, _) in self.spans.items():
            for k in range(start, end):
                if masked[k] != "\n":
                    masked[k] = _MASK
        self.masked = "".join(masked)
        for m in TAG_STRIP.finditer(self.masked):
            start = m.start() + len(m.group()) - len(m.group().lstrip(" \t"))
            slashes = len(text[:start]) - len(text[:start].rstrip("\\"))
            if slashes % 2:  # `\[C-0001]`: the escape would keep the tag in the text
                self.problem(start, "a claim tag cannot be escaped")
                self.spans[start - 1] = (m.end(), "")
            else:
                self.spans[m.start()] = (m.end(), "")

    # -- helpers ---------------------------------------------------------------------

    def line_at(self, pos: int) -> int:
        return self.line + self.text.count("\n", 0, pos)

    def problem(self, pos: int, message: str) -> None:
        p = Problem(self.file, self.line_at(pos), message)
        if p not in self.problems:
            self.problems.append(p)

    def newlines(self, start: int, end: int) -> str:
        return "\n" * self.text.count("\n", start, end)

    # -- code spans and maths ---------------------------------------------------------

    def _find_code_and_maths(self) -> None:
        t, n, i = self.text, len(self.text), 0
        while i < n:
            if t[i] == "\\":
                i += 2
            elif t[i] == "`":
                i = self._code(i)
            elif t[i] == "$":
                i = self._maths(i)
            else:
                i += 1

    def _code(self, i: int) -> int:
        t, n = self.text, len(self.text)
        j = i
        while j < n and t[j] == "`":
            j += 1
        run, k = j - i, j
        while k < n:
            if t[k] != "`":
                k += 1
                continue
            e = k
            while e < n and t[e] == "`":
                e += 1
            if e - k == run:
                body = t[j:k]
                if len(body) > 1 and body[0] == body[-1] == " " and body.strip(" "):
                    body, start = body[1:-1], j + 1
                else:
                    start = j
                out = escape_code(strip_tags(body), self.file, self.line_at(start), self.problems)
                self.spans[i] = (e, "\\texttt{" + out + "}")
                return e
            k = e
        return j  # no closing run: the backticks are literal

    def _maths(self, i: int) -> int:
        t, n = self.text, len(self.text)
        if t.startswith("$$", i):
            close = _find_dollar(t, i + 2, "$$")
            end = n if close == -1 else close + 2
            self.problem(i, "display maths must be its own block ($$ on its own lines)")
            self.spans[i] = (end, self.newlines(i, end))
            return end
        if i + 1 >= n:
            self.problem(i, "unclosed $ at the end of the paragraph (write \\$ for a dollar sign)")
            return i + 1
        if t[i + 1].isspace():
            return i + 1  # a literal dollar
        j = _find_dollar(t, i + 1, "$")
        if j == -1:
            self.problem(i, "unclosed $ (write \\$ for a dollar sign)")
            return i + 1
        if t[j - 1].isspace() or (j + 1 < n and t[j + 1].isdigit()):
            self.problem(i, "unmatched $: a closing $ needs no space before it and no digit"
                            " after it (write \\$ for a dollar sign)")
            self.spans[i] = (j + 1, self.newlines(i, j + 1))
            return j + 1
        body = normalize_math(t[i + 1:j])
        check_math(body, self.file, self.line_at(i + 1), self.problems)
        self.spans[i] = (j + 1, "$" + body + "$")
        return j + 1

    # -- the rest ---------------------------------------------------------------------

    def convert(self, a: int, b: int) -> str:
        """Convert `text[a:b]`; `a` and `b` never fall inside a span."""
        t = self.text
        out: list[str] = []
        plain = a  # start of the pending run of plain text

        def flush(upto: int) -> None:
            if plain < upto:
                piece = escape_text(t[plain:upto], self.file, self.line_at(plain), self.problems)
                out.append(re.sub(r"\s+", "~", piece) if self.tie else piece)

        i = a
        while i < b:
            got = self._token(i, b)
            if got is None:
                i += 1
                continue
            flush(i)
            i, piece = got
            out.append(piece)
            plain = i
        flush(b)
        return "".join(out)

    def _token(self, i: int, b: int) -> tuple[int, str] | None:
        """`(end, output)` for a construct starting at `i`, or None for a plain character."""
        t, m = self.text, self.masked
        if i in self.spans:
            end, out = self.spans[i]
            return end, out
        c = m[i]
        nxt = m[i + 1] if i + 1 < b else ""
        if c == "\\":
            if nxt == "\n" and not self.tie:
                return i + 1, _BREAK
            if nxt in "()[]" and nxt:
                self.problem(i, f"LaTeX maths delimiter \\{nxt} in text: use $…$ or $$…$$")
                return i + 2, ""
            if nxt in _PUNCT and nxt:
                return i + 2, escape_text(nxt, self.file, self.line_at(i), self.problems)
            if cmd := _COMMAND.match(m, i):
                self.problem(i, f"LaTeX command {cmd.group()} in text: use $…$, [@key],"
                                " @eq:name or a ```latex block")
                return cmd.end(), ""
            return None
        if c == " ":
            k = i
            while k < b and t[k] == " ":
                k += 1
            if k - i >= 2 and k < b and t[k] == "\n" and not self.tie:
                return k, _BREAK
            return None
        if c == "<":
            return self._angle(i, b)
        if c == "!" and nxt == "[":
            return self._image(i, b)
        if c == "[":
            return self._bracket(i, b)
        if c == "@":
            return self._at(i)
        if c in "*_":
            return self._emphasis(i, b)
        if c == "{" and nxt == "#":
            close = m.find("}", i, b)
            end = b if close == -1 else close + 1
            self.problem(i, "a {#...} label is allowed only after $$, an image or a Table: caption")
            return end, self.newlines(i, end)
        return None

    def _angle(self, i: int, b: int) -> tuple[int, str] | None:
        if a := _AUTOLINK.match(self.masked, i, b):
            url = self.text[i + 1:a.end() - 1]
            if not self._url_ok(i, url):
                return a.end(), ""
            return a.end(), "\\url{" + escape_url(url) + "}"
        if _BR.match(self.masked, i, b):
            end = _BR.match(self.masked, i, b).end()
            return end, " " if (self.cell or self.tie) else _BREAK + "{}"
        if sc := _SCRIPT.match(self.masked, i, b):
            kind = sc.group(1).lower()
            close = re.compile(f"</{kind}>", re.I).search(self.masked, sc.end(), b)
            if close is None:
                self.problem(i, f"unclosed <{kind}>")
                return sc.end(), ""
            inner = self.convert(sc.end(), close.start())
            return close.end(), _SCRIPT_CMD[kind] + inner + "}"
        if h := _HTML.match(self.masked, i, b):
            self.problem(i, "inline HTML is not supported")
            return h.end(), self.newlines(i, h.end())
        return None

    def _image(self, i: int, b: int) -> tuple[int, str]:
        self.problem(i, "an image must be on its own line")
        end = i + 2
        close = self._close(i + 1, b, "[", "]")
        if close != -1:
            end = close + 1
            if close + 1 < b and self.text[close + 1] == "(":
                paren = self._close(close + 1, b, "(", ")")
                if paren != -1:
                    end = paren + 1
                    brace = self.masked.find("}", end, b)
                    if self.masked.startswith("{#", end) and brace != -1:
                        end = brace + 1
        return end, self.newlines(i, end)

    def _bracket(self, i: int, b: int) -> tuple[int, str] | None:
        t = self.text
        close = self._close(i, b, "[", "]")
        if close == -1:
            return None
        content, start = self.masked[i + 1:close], i + 1
        end = close + 1
        if content.startswith("^"):
            self.problem(i, "footnotes are not supported")
            return end, self.newlines(i, end)
        if "@" in content:
            got = self._cite(i, start, content, end)
            if got is not None:
                return got
        if end < b and t[end] == "(":
            paren = self._close(end, b, "(", ")")
            if paren != -1:
                url = t[end + 1:paren]
                if not url or re.search(r"\s", url):
                    self.problem(i, "a link URL must be one word: no spaces and no title")
                    return paren + 1, self.newlines(i, paren + 1)
                if not self._url_ok(i, url):
                    return paren + 1, self.newlines(i, paren + 1)
                inner = self.convert(i + 1, close)
                return paren + 1, "\\href{" + escape_url(url) + "}{" + inner + "}"
        return None  # literal bracket; its content is converted as usual

    def _url_ok(self, i: int, url: str) -> bool:
        depth = 0
        for c in url:
            depth += (c == "{") - (c == "}")
            if depth < 0:
                break
        if depth or any(not " " < c < "\x7f" for c in url):
            self.problem(i, "a URL must be printable ASCII with balanced { }")
            return False
        return True

    def _cite(self, i: int, start: int, content: str, end: int) -> tuple[int, str] | None:
        """A citation, with `%` line ends first for each source newline its output drops, so
        lines still map and neither a paragraph break nor the following space is lost."""
        def pad(cite: str) -> str:
            return "%\n" * (self.text.count("\n", i, end) - cite.count("\n")) + cite

        if _CITES.fullmatch(content):
            keys = [(k.group(1), start + k.start()) for k in _KEY_IN.finditer(content)]
            for key, pos in keys:
                self.refs.cites.append((key, self.file, self.line_at(pos)))
            return end, pad("\\cite{" + ",".join(k for k, _ in keys) + "}")
        loc = _LOCATOR.fullmatch(content)
        if loc and not _KEY.search(loc.group(2)):
            a, z = start + loc.start(2), start + loc.end(2)
            while z > a and self.text[z - 1].isspace():
                z -= 1
            self.tie, tie = True, self.tie
            try:
                locator = self.convert(a, z)
            finally:
                self.tie = tie
            if "]" in locator:
                locator = "{" + locator + "}"
            self.refs.cites.append((loc.group(1), self.file, self.line_at(start)))
            return end, pad("\\cite[" + locator + "]{" + loc.group(1) + "}")
        if loc or _MULTI_LOCATOR.fullmatch(content):
            self.problem(i, "a locator takes one key: [@key, p. 3]")
        elif _KEY.search(content):
            self.problem(i, "a citation bracket holds only @keys: [@a] or [@a; @b]")
        else:
            return None
        return end, self.newlines(i, end)

    def _at(self, i: int) -> tuple[int, str] | None:
        if x := _XREF.match(self.masked, i):
            label = f"{x.group(1)}:{x.group(2)}"
            self.refs.refs.append((label, self.file, self.line_at(i)))
            return x.end(), _XREF_OUT[x.group(1)].format(label)
        if k := _KEY.match(self.masked, i):
            self.problem(i, f"bare @{k.group(1)} outside brackets: write [@key] to cite")
            return k.end(), ""
        if x := _BAD_XREF.match(self.masked, i):  # @tbl:name: a prefix demon does not know
            self.refs.unknown.append((x.group(1), x.group(2), self.file, self.line_at(i)))
            return x.end(), x.group()
        return None  # an email address or a lone @

    def _emphasis(self, i: int, b: int) -> tuple[int, str] | None:
        m, ch = self.masked, self.masked[i]
        k = i
        while k < b and m[k] == ch:
            k += 1
        n = k - i
        prev = m[i - 1] if i > 0 else " "
        nxt = m[k] if k < len(m) else " "
        if nxt.isspace() or (ch == "_" and prev.isalnum()):
            return k, escape_text(ch * n, self.file, self.line_at(i), self.problems)
        if n >= 4:
            self.problem(i, f"emphasis run of 4 or more {ch} is not supported")
        elif ch == "_" and n >= 2:
            self.problem(i, f"{ch * n} emphasis is not supported: use * for emphasis"
                            " and ** for strong")
        elif (close := self._closer(ch, n, k, b)) == -1:
            self.problem(i, f"unclosed emphasis {ch * n} (write \\{ch} for a literal {ch})")
        else:
            opening, closing = _EMPHASIS[n]
            return close + n, opening + self.convert(k, close) + closing
        return k, escape_text(ch * n, self.file, self.line_at(i), self.problems)

    def _closer(self, ch: str, n: int, j: int, b: int) -> int:
        """Start of the first run of exactly `n` `ch` that can close, or -1."""
        m = self.masked
        while j < b:
            if j in self.spans:
                j = self.spans[j][0]
            elif m[j] == "\\":
                j += 2
            elif m[j] == "<" and (a := _AUTOLINK.match(m, j, b)):
                j = a.end()
            elif m[j] == "[" and (close := self._close(j, b, "[", "]")) != -1:
                j = close + 1  # a link, citation or bracket is one group
                if j < b and m[j] == "(" and (paren := self._close(j, b, "(", ")")) != -1:
                    j = paren + 1
            elif m[j] == ch:
                e = j
                while e < b and m[e] == ch:
                    e += 1
                after = m[e] if e < len(m) else " "
                if e - j == n and not m[j - 1].isspace() and (ch == "*" or not after.isalnum()):
                    return j
                j = e
            else:
                j += 1
        return -1

    def _close(self, i: int, b: int, opening: str, closing: str) -> int:
        """Index of the `closing` that matches the `opening` at `i`, or -1."""
        m, depth, j = self.masked, 0, i
        while j < b:
            if j != i and j in self.spans:
                j = self.spans[j][0]
                continue
            if m[j] == "\\":
                j += 2
                continue
            if m[j] == opening:
                depth += 1
            elif m[j] == closing:
                depth -= 1
                if depth == 0:
                    return j
            j += 1
        return -1


def _find_dollar(t: str, pos: int, closer: str) -> int:
    """First unescaped `closer` at or after `pos`; inside maths `\\` skips a character."""
    while pos < len(t):
        if t[pos] == "\\":
            pos += 2
        elif t.startswith(closer, pos):
            return pos
        else:
            pos += 1
    return -1
