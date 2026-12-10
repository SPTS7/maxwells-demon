"""Block pass of the Markdown subset: lines in, blocks and `file:line` problems out.

Pure. Anything outside the subset is a problem, never plain text."""
import re
from dataclasses import dataclass

from maxwells_demon.latex.common import LABEL, Problem
from maxwells_demon.literature.citations import mask_code


@dataclass(frozen=True)
class Heading:
    line: int
    level: int
    text: str


@dataclass(frozen=True)
class Paragraph:
    line: int
    text: str


@dataclass(frozen=True)
class ListBlock:
    line: int
    ordered: bool
    start: int
    items: tuple[tuple["Block", ...], ...]


@dataclass(frozen=True)
class Quote:
    line: int
    children: tuple["Block", ...]


@dataclass(frozen=True)
class Code:
    line: int
    lang: str
    text: str


@dataclass(frozen=True)
class Display:
    line: int
    math: str
    label: str | None


@dataclass(frozen=True)
class Image:
    line: int
    caption: str
    path: str
    label: str | None


@dataclass(frozen=True)
class Table:
    line: int
    header: tuple[str, ...]
    align: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    caption: str | None
    label: str | None
    caption_line: int | None = None  # the line of `Table:`, when there is a caption


@dataclass(frozen=True)
class Include:
    line: int
    path: str


Block = Heading | Paragraph | ListBlock | Quote | Code | Display | Image | Table | Include

MAX_LIST_DEPTH = 4

_FENCE = re.compile(r"( {0,3})(`{3,}|~{3,})(.*)")
_DISPLAY = re.compile(r" {0,3}\$\$")
_HEADING = re.compile(r" {0,3}(#+)(?:[ \t]+(.*?))?[ \t]*")
_CLOSING_HASHES = re.compile(r"(?:^|[ \t]+)#+$")
_INCLUDE = re.compile(r" {0,3}!include(?:[ \t]+(.*?))?[ \t]*")
_IMAGE_TAIL = re.compile(r"\(([^()\s]+)\)(?:\{#([^{}]*)\})?[ \t]*")
_TABLE_ROW = re.compile(r" {0,3}\|")
_DELIMITER = re.compile(r" {0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*")
_CAPTION = re.compile(r" {0,3}Table:(.*)")
_LABEL_SUFFIX = re.compile(r"[ \t]*\{#([^{}]*)\}[ \t]*$")
_THEMATIC = re.compile(r" {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*")
_SETEXT = re.compile(r" {0,3}(?:=+|-+)[ \t]*")
_HTML = re.compile(r" {0,3}(?:</?[A-Za-z][A-Za-z0-9-]*(?=[\s/>]|$)|<[!?])")
_FOOTNOTE = re.compile(r" {0,3}\[\^[^\]]*\]:")
_LINK_DEF = re.compile(r" {0,3}\[[^\]]+\]:")
_QUOTE = re.compile(r" {0,3}> ?")
_MARKER = re.compile(r"( {0,3})([-*+]|(\d{1,9})([.)]))( +|$)")
_TRAILER = re.compile(r"[ \t]*(?:\[C-\d{4,}\][ \t]*)*(?:\{#([^{}]*)\})?[ \t]*")
_LEADING_TAB = re.compile(r" *\t")
_MARKER_TAB = re.compile(r" {0,3}(?:[-*+]|\d{1,9}[.)]) *\t")


def parse_blocks(text: str, file: str) -> tuple[list[Block], list[Problem]]:
    """Split a manuscript file into blocks. Line numbers are those of the source file."""
    problems: list[Problem] = []
    text = text.replace("\r\n", "\n")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    _drop_front_matter(lines)
    lines = _drop_comments("\n".join(lines), file, problems).split("\n")
    blocks = _Parser(file, problems).parse(lines, 0, list_depth=0, nested=False)
    return blocks, sorted(problems)


def _drop_front_matter(lines: list[str]) -> None:
    if not lines or lines[0] != "---":
        return
    for end in range(1, len(lines)):
        if lines[end] in ("---", "..."):
            if not any(_blank(s) or _HEADING.fullmatch(s) for s in lines[1:end]):
                lines[: end + 1] = [""] * (end + 1)
            return


def _drop_comments(text: str, file: str, problems: list[Problem]) -> str:
    """Remove HTML comments outside code, keeping their newlines so line numbers hold."""
    masked = mask_code(text)
    out: list[str] = []
    pos = 0
    while (start := masked.find("<!--", pos)) != -1:
        end = masked.find("-->", start + 4)
        if end == -1:
            problems.append(Problem(file, text.count("\n", 0, start) + 1, "unclosed HTML comment"))
            end = len(text)
        else:
            end += 3
        before, after = text[pos:start], text[end:end + 1]
        if after in ("", "\n"):
            before = before.rstrip(" \t") if not before.endswith("\n") else before
        elif before[-1:] not in ("", "\n", " ", "\t") and after not in (" ", "\t"):
            before += " "
        out.append(before)
        out.append("\n" * text.count("\n", start, end))
        pos = end
    out.append(text[pos:])
    return "".join(out)


def _blank(line: str) -> bool:
    return not line.strip()


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _image(line: str) -> tuple[str, str, str | None] | None:
    """(caption, path, label) if the line is exactly one image; the caption's brackets
    must balance, so two images on a line are not one."""
    s = line[_indent(line):] if _indent(line) <= 3 else ""
    if not s.startswith("!["):
        return None
    depth, i = 0, 1
    while i < len(s):
        if s[i] == "\\":
            i += 2
            continue
        if s[i] == "[":
            depth += 1
        elif s[i] == "]":
            depth -= 1
            if depth == 0:
                break
        i += 1
    else:
        return None
    m = _IMAGE_TAIL.fullmatch(s, i + 1)
    return (s[2:i], m.group(1), m.group(2)) if m else None


def _find_close(s: str, pos: int) -> int:
    """Index of the first unescaped `$$` at or after `pos`, or -1."""
    while pos < len(s) - 1:
        if s[pos] == "\\":
            pos += 2
        elif s.startswith("$$", pos):
            return pos
        else:
            pos += 1
    return -1


def _fence_close(line: str, char: str, length: int) -> bool:
    m = re.fullmatch(r" {0,3}(`+|~+)[ \t]*", line)
    return bool(m) and m.group(1)[0] == char and len(m.group(1)) >= length


def _fence_open(line: str) -> re.Match | None:
    m = _FENCE.fullmatch(line)
    if m and m.group(2)[0] == "`" and "`" in m.group(3):
        return None
    return m


def _table_start(lines: list[str], i: int) -> bool:
    return (bool(_TABLE_ROW.match(lines[i])) and i + 1 < len(lines)
            and bool(_DELIMITER.fullmatch(lines[i + 1])))


def _interrupts(lines: list[str], i: int) -> bool:
    """Whether line `i` ends a paragraph instead of continuing it."""
    line = lines[i]
    m = _MARKER.match(line)
    marker = bool(m) and bool(m.group(5)) and line[m.end():].strip() != ""
    if marker and m.group(3) is not None and int(m.group(3)) != 1:
        marker = False
    return bool(
        _fence_open(line) or _DISPLAY.match(line) or _HEADING.fullmatch(line)
        or _INCLUDE.fullmatch(line) or _image(line) or _table_start(lines, i)
        or _THEMATIC.fullmatch(line) or _HTML.match(line) or _QUOTE.match(line) or marker)


def _open_block(lines: list[str]) -> bool:
    """Whether a fence or `$$` block is still open at the end of `lines`."""
    fence: tuple[str, int] | None = None
    in_math = False
    for line in lines:
        if fence:
            if _fence_close(line, *fence):
                fence = None
        elif in_math:
            in_math = _find_close(line, 0) == -1
        elif m := _fence_open(line):
            fence = (m.group(2)[0], len(m.group(2)))
        elif m := _DISPLAY.match(line):
            in_math = _find_close(line, m.end()) == -1
    return fence is not None or in_math


def _split_row(line: str) -> list[str]:
    cells: list[str] = []
    cell: list[str] = []
    s = line.strip()
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cell.append("|")
            i += 2
            continue
        if s[i] == "|":
            cells.append("".join(cell))
            cell = []
        else:
            cell.append(s[i])
        i += 1
    cells.append("".join(cell))
    if s.startswith("|"):
        cells.pop(0)
    if s.endswith("|") and not s.endswith("\\|"):
        cells.pop()
    return [c.strip() for c in cells]


def _maths_pipe(line: str) -> bool:
    """Whether `\\|` stands inside `$…$` in a table row, where unescaping it would turn a
    norm into an absolute value. A bare `|` ends the cell, and the maths with it."""
    in_math = in_code = False
    i = 0
    while i < len(line):
        c = line[i]
        if c == "\\" and not in_code:
            if line[i + 1:i + 2] == "|" and in_math:
                return True
            i += 2
            continue
        if c == "|":
            in_math = in_code = False
        elif c == "`" and not in_math:
            in_code = not in_code
        elif c == "$" and not in_code:
            in_math = not in_math and not line[i + 1:i + 2].isspace()
        i += 1
    return False


def _align(cell: str) -> str:
    if cell.startswith(":") and cell.endswith(":") and len(cell) > 1:
        return "c"
    return "r" if cell.endswith(":") else "l"


class _Parser:
    def __init__(self, file: str, problems: list[Problem]):
        self.file = file
        self.problems = problems

    def problem(self, line: int, message: str) -> None:
        self.problems.append(Problem(self.file, line, message))

    def parse(self, lines: list[str], base: int, list_depth: int, nested: bool) -> list[Block]:
        """Parse `lines`, whose first line is source line `base + 1`. `nested` is true
        inside a list item or a quote."""
        blocks: list[Block] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            ln = base + i + 1
            if _blank(line):
                i += 1
                continue
            if _LEADING_TAB.match(line):
                self.problem(ln, "leading tab: indent with spaces")
                i += 1
                continue
            if _MARKER_TAB.match(line):
                self.problem(ln, "tab after list marker: use spaces")
                i = self._skip_paragraph(lines, i)
                continue
            if _indent(line) >= 4:
                self.problem(ln, "indented code block: use a fenced block")
                i = self._skip_paragraph(lines, i)
                continue
            if m := _fence_open(line):
                i = self._fence(lines, i, base, m, blocks)
            elif _DISPLAY.match(line):
                i = self._display(lines, i, base, blocks)
            elif m := _HEADING.fullmatch(line):
                level = len(m.group(1))
                text = _CLOSING_HASHES.sub("", m.group(2) or "").strip()
                if level > 4:
                    self.problem(ln, f"heading {m.group(1)} is deeper than ####")
                elif not text:
                    self.problem(ln, "empty heading")
                elif nested:
                    self.problem(ln, "heading inside a list or quote")
                else:
                    blocks.append(Heading(ln, level, text))
                i += 1
            elif m := _INCLUDE.fullmatch(line):
                if nested:
                    self.problem(ln, "!include inside a list or quote")
                elif not m.group(1):
                    self.problem(ln, "!include needs a path")
                elif re.search(r"\s", m.group(1)):
                    self.problem(ln, "bad !include path: it takes one path, with no spaces")
                else:
                    blocks.append(Include(ln, m.group(1)))
                i += 1
            elif image := _image(line):
                caption, path, label = image
                blocks.append(Image(ln, caption, path, self._label(ln, label, "fig")))
                i += 1
            elif _table_start(lines, i):
                i = self._table(lines, i, base, blocks)
            elif _CAPTION.match(line):
                self.problem(ln, "Table: caption does not follow a table")
                i = self._skip_paragraph(lines, i)
            elif _THEMATIC.fullmatch(line):
                self.problem(ln, "thematic break (horizontal rule) is not supported")
                i += 1
            elif _HTML.match(line):
                self.problem(ln, "HTML block is not supported")
                i = self._skip_paragraph(lines, i)
            elif _FOOTNOTE.match(line):
                self.problem(ln, "footnote definition is not supported")
                i = self._skip_paragraph(lines, i)
            elif _LINK_DEF.match(line):
                self.problem(ln, "link reference definition is not supported")
                i = self._skip_paragraph(lines, i)
            elif _QUOTE.match(line):
                i = self._quote(lines, i, base, list_depth, blocks)
            elif _MARKER.match(line):
                i = self._list(lines, i, base, list_depth, blocks)
            else:
                i = self._paragraph(lines, i, base, blocks)
        return blocks

    def _label(self, ln: int, label: str | None, kind: str) -> str | None:
        if label is None:
            return None
        if not (LABEL.fullmatch(label) and label.startswith(kind + ":")):
            self.problem(ln, f"bad label {{#{label}}}: expected {{#{kind}:name}}"
                             " with name in [a-z0-9][a-z0-9_-]*")
            return None
        return label

    def _skip_paragraph(self, lines: list[str], i: int) -> int:
        i += 1
        while i < len(lines) and not _blank(lines[i]):
            i += 1
        return i

    def _fence(self, lines, i, base, m, blocks) -> int:
        indent, marker, info = len(m.group(1)), m.group(2), m.group(3).strip()
        for j in range(i + 1, len(lines)):
            if _fence_close(lines[j], marker[0], len(marker)):
                body = [ln[min(indent, _indent(ln)):] for ln in lines[i + 1:j]]
                lang = info.split()[0] if info else ""
                blocks.append(Code(base + i + 1, lang, "".join(b + "\n" for b in body)))
                return j + 1
        self.problem(base + i + 1, f"unclosed fence {marker}")
        return len(lines)

    def _display(self, lines, i, base, blocks) -> int:
        ln = base + i + 1
        open_end = _DISPLAY.match(lines[i]).end()
        text = "\n".join(lines[i:])
        close = _find_close(text, open_end)
        if close == -1:
            self.problem(ln, "unclosed $$")
            return len(lines)
        math = text[open_end:close]
        for k, body in enumerate(math.split("\n")[1:-1], start=1):
            if _blank(body):  # pdflatex ends the paragraph, and the maths with it
                self.problem(ln + k, "blank line inside display maths")
        j = i + text.count("\n", 0, close)
        trailer = lines[j][close - (text.rfind("\n", 0, close) + 1) + 2:]
        m = _TRAILER.fullmatch(trailer)
        if not m:
            self.problem(base + j + 1, "text after closing $$")
            return j + 1
        label = m.group(1)
        if label is not None and math.strip().startswith("\\begin{"):
            self.problem(base + j + 1, f"put \\label{{{label}}} inside the environment"
                             f" instead of {{#{label}}}")
            label = None
        else:
            label = self._label(base + j + 1, label, "eq")
        blocks.append(Display(ln, math, label))
        return j + 1

    def _table(self, lines, i, base, blocks) -> int:
        ln = base + i + 1
        for k in (i, *range(i + 2, len(lines))):
            if k > i + 1 and not _TABLE_ROW.match(lines[k]):
                break
            if _maths_pipe(lines[k]):
                self.problem(base + k + 1, "\\| inside maths in a table cell would become |:"
                                           " write \\Vert or \\lVert … \\rVert")
        header = _split_row(lines[i])
        delims = _split_row(lines[i + 1])
        if len(delims) != len(header):
            self.problem(base + i + 2, f"delimiter row has {len(delims)} cells,"
                                       f" header has {len(header)}")
        rows = []
        j = i + 2
        while j < len(lines) and _TABLE_ROW.match(lines[j]):
            row = _split_row(lines[j])
            if len(row) != len(header):
                self.problem(base + j + 1, f"table row has {len(row)} cells,"
                                           f" header has {len(header)}")
            rows.append(tuple(row))
            j += 1
        caption = label = caption_line = None
        k = j + 1 if j < len(lines) and _blank(lines[j]) else j
        if k < len(lines) and (m := _CAPTION.match(lines[k])):
            end = self._skip_paragraph(lines, k)
            text = "\n".join([m.group(1)] + [s.lstrip(" ") for s in lines[k + 1:end]])
            if lm := _LABEL_SUFFIX.search(text):
                label = self._label(base + k + 1, lm.group(1), "tab")
                text = text[:lm.start()]
            caption = text.strip()
            caption_line = base + k + 1
            j = end
        blocks.append(Table(ln, tuple(header), tuple(_align(d) for d in delims),
                            tuple(rows), caption, label, caption_line))
        return j

    def _lazy(self, lines: list[str], j: int, collected: list[str]) -> bool:
        """Whether line `j` is a lazy continuation of the paragraph that ends `collected`."""
        line = lines[j]
        return (not _blank(line) and bool(collected) and not _blank(collected[-1])
                and not _MARKER.match(line) and not _SETEXT.fullmatch(line)
                and not _CAPTION.match(line) and not _interrupts(lines, j)
                and not _open_block(collected))

    def _quote(self, lines, i, base, list_depth, blocks) -> int:
        body: list[str] = []
        j = i
        while j < len(lines):
            if m := _QUOTE.match(lines[j]):
                body.append(lines[j][m.end():])
            elif self._lazy(lines, j, body):
                body.append(lines[j].lstrip(" "))
            else:
                break
            j += 1
        children = self.parse(body, base + i, list_depth, nested=True)
        blocks.append(Quote(base + i + 1, tuple(children)))
        return j

    def _list(self, lines, i, base, list_depth, blocks) -> int:
        ln = base + i + 1
        first = _MARKER.match(lines[i])
        ordered = first.group(3) is not None
        kind = first.group(4) if ordered else first.group(2)
        depth = list_depth + 1
        if depth == MAX_LIST_DEPTH + 1:
            self.problem(ln, f"list nested deeper than {MAX_LIST_DEPTH} levels")
        items = []
        j = i
        while j < len(lines):
            m = _MARKER.match(lines[j])
            if not m or (m.group(4) if m.group(3) is not None else m.group(2)) != kind:
                break
            j = self._item(lines, j, base, depth, m, items)
            k = j
            while k < len(lines) and _blank(lines[k]):
                k += 1
            if k < len(lines) and _MARKER.match(lines[k]) and not _THEMATIC.fullmatch(lines[k]):
                j = k
            else:
                break
        blocks.append(ListBlock(ln, ordered, int(first.group(3) or 1), tuple(items)))
        return j

    def _item(self, lines, i, base, depth, m, items) -> int:
        column = m.end() if m.group(5) else m.end() + 1
        body = [lines[i][m.end():]]
        j = i + 1
        while j < len(lines):
            line = lines[j]
            if _blank(line):
                k = j
                while k < len(lines) and _blank(lines[k]):
                    k += 1
                if k == len(lines) or _indent(lines[k]) < column:
                    break
                body.extend([""] * (k - j))
                j = k
                continue
            if _indent(line) >= column:
                body.append(line[column:])
            elif self._lazy(lines, j, body):
                body.append(line.lstrip(" "))
            else:
                break
            j += 1
        items.append(tuple(self.parse(body, base + i, depth, nested=True)))
        return j

    def _paragraph(self, lines, i, base, blocks) -> int:
        body = [lines[i].lstrip(" ")]
        j = i + 1
        while j < len(lines) and not _blank(lines[j]):
            line = lines[j]
            if _SETEXT.fullmatch(line):
                self.problem(base + j + 1, "setext heading underline: use # headings")
                j += 1
                break
            if _interrupts(lines, j):
                break
            if _LEADING_TAB.match(line):
                self.problem(base + j + 1, "leading tab: indent with spaces")
            elif _MARKER_TAB.match(line):
                self.problem(base + j + 1, "tab after list marker: use spaces")
            body.append(line.lstrip(" "))
            j += 1
        blocks.append(Paragraph(base + i + 1, "\n".join(body)))
        return j
