"""Document assembly: manuscript sources in, the `latex/` draft files and problems out.

Pure and deterministic: files are visited in `sorted` order and includes depth first, so
the same sources give the same bytes. A non-empty `Draft.problems` means `files` is unusable."""
import posixpath
import re
from dataclasses import dataclass, field, replace

from maxwells_demon.checks.paper_numbers import strip_tags
from maxwells_demon.latex.blocks import (
    Block, Code, Display, Heading, Image, Include, ListBlock, Paragraph, Quote, Table, parse_blocks,
)
from maxwells_demon.latex.common import Problem
from maxwells_demon.latex.inline import Refs, convert_inline
from maxwells_demon.latex.text import check_math, escape_code, normalize_math

MAIN = "main.md"
PDFLATEX_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".eps")
_INCLUDE_PATH = re.compile(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.md")
_TEX_LABEL = re.compile(r"\\label\{((?:eq|fig|tab):[a-z0-9][a-z0-9_-]*)\}")
_DISPLAY_ENV = re.compile(r"\\begin\{((?:equation|align|gather|multline|flalign|alignat)\*?)\}")
_LABEL_IN_MATH = re.compile(r"\{#[^{}]*\}")
_ANY_LABEL = re.compile(r"\\label\{")
_UNSAFE_PATH = re.compile(r"[%# {}\\~^$]")
_ENUM_COUNTERS = ("enumi", "enumii", "enumiii", "enumiv")
_SECTIONS = {2: "section", 3: "subsection", 4: "subsubsection"}
_TITLE_PROBLEM = "main.md needs exactly one # title as its first block"
_PREAMBLE = (
    "\\documentclass{article}",
    "\\usepackage[T1]{fontenc}",
    "\\usepackage[utf8]{inputenc}",
    "\\usepackage{lmodern}",
    "\\usepackage{amsmath}",
    "\\usepackage{amssymb}",
    "\\usepackage{graphicx}",
    "\\usepackage{booktabs}",
    "\\usepackage{hyperref}",
    "\\graphicspath{{../}}",
)


@dataclass
class Draft:
    """The draft: `files` maps `latex/`-relative posix paths to text, in sorted keys."""

    files: dict[str, str] = field(default_factory=dict)
    cited: bool = False
    problems: list[Problem] = field(default_factory=list)
    warnings: list[Problem] = field(default_factory=list)
    unplaced: list[str] = field(default_factory=list)


def convert(sources: dict[str, str], figures: dict[str, str], has_bib: bool,
            has_macros: bool) -> Draft:
    """Convert a manuscript. `sources` maps each `.md` (posix, relative to `manuscript/`) to
    its raw text; `figures` maps each declared output (paper-relative) to its figure name."""
    if not sources:
        return Draft()
    return _Assembler(sources, figures).run(has_bib, has_macros)


def _display_env(math: str) -> str | None:
    """The stripped maths if it is exactly one amsmath display environment, else None;
    inner environments (pmatrix, aligned, cases) need the surrounding \\[ \\]."""
    stripped = math.strip()
    m = _DISPLAY_ENV.match(stripped)
    if not m:
        return None
    end = "\\end{" + m.group(1) + "}"
    return stripped if stripped.find(end) == len(stripped) - len(end) else None


def _tex_name(md: str) -> str:
    return md[:-len(".md")] if md.endswith(".md") else md


class _Assembler:
    def __init__(self, sources: dict[str, str], figures: dict[str, str]):
        self.figures = figures
        self.problems: list[Problem] = []
        self.warnings: list[Problem] = []
        self.refs = Refs()
        self.labels: dict[str, tuple[str, int]] = {}
        self.placed: set[str] = set()
        self.rendered: dict[str, str] = {}  # .md name -> its body text
        self.visited: set[str] = set()
        self.stack: list[str] = []
        self.title = ""
        self.title_reported = False  # main.md's title problem is reported once
        self.parsed: dict[str, list[Block]] = {}
        for name in sorted(sources):
            blocks, problems = parse_blocks(sources[name], name)
            self.parsed[name] = blocks
            self.problems.extend(problems)

    def problem(self, file: str, line: int, message: str) -> None:
        self.problems.append(Problem(file, line, message))

    # -- files and includes -----------------------------------------------------------

    def run(self, has_bib: bool, has_macros: bool) -> Draft:
        if MAIN in self.parsed:
            self.render_file(MAIN)
        else:
            self.problem(MAIN, 1, "manuscript has .md files but no main.md")
        for name in sorted(self.parsed):  # still parsed and rendered, so all problems show
            if name not in self.visited:
                if MAIN in self.parsed:
                    self.problem(name, 1, f"nothing includes {name}; add !include {name}"
                                          " to main.md")
                self.render_file(name)
        self.resolve(has_bib)
        files = {_tex_name(n) + ".tex": text + "\n" for n, text in self.rendered.items()
                 if n != MAIN}
        if MAIN in self.rendered:
            files["main.tex"] = self.main_tex(self.rendered[MAIN], has_macros)
        unplaced = sorted({n for out, n in self.figures.items() if out not in self.placed})
        return Draft({k: files[k] for k in sorted(files)}, bool(self.refs.cites),
                     sorted(set(self.problems)), sorted(set(self.warnings)), unplaced)

    def render_file(self, name: str) -> None:
        self.visited.add(name)
        self.stack.append(name)
        self.rendered[name] = self.top(name, self.parsed[name])
        self.stack.pop()

    def include(self, file: str, inc: Include) -> str:
        path = inc.path
        if not _INCLUDE_PATH.fullmatch(path):
            message = (f"bad !include path {path}: segments of [A-Za-z0-9_-]"
                       " relative to manuscript/, ending in .md")
        elif path == MAIN:
            message = "main.md cannot be included"
        elif path not in self.parsed:
            message = f"!include {path}: the file is missing"
        elif path in self.stack:
            message = f"!include {path}: include cycle {' -> '.join(self.stack + [path])}"
        elif path in self.visited:
            message = f"!include {path}: the file is included twice"
        else:
            self.render_file(path)
            return "\\input{" + _tex_name(path) + "}"
        self.problem(file, inc.line, message)
        return ""

    def main_tex(self, body: str, has_macros: bool) -> str:
        lines = list(_PREAMBLE)
        if has_macros:
            lines.append("\\input{macros}")
        lines += [f"\\title{{{self.title}}}", "\\author{}", "\\date{}", "\\begin{document}",
                  "\\maketitle"]
        if body:
            lines += ["", body]
        if self.refs.cites:
            lines += ["", "\\bibliographystyle{unsrt}", "\\bibliography{references}"]
        lines += ["", "\\end{document}"]
        return "\n".join(lines) + "\n"

    # -- labels, references, citations ------------------------------------------------

    def define(self, label: str, file: str, line: int) -> None:
        if label in self.labels:
            first = self.labels[label]
            self.problem(file, line, f"duplicate label {label}: first defined at"
                                     f" {first[0]}:{first[1]}")
        else:
            self.labels[label] = (file, line)

    def tex_labels(self, text: str, file: str, line: int, kind: str | None) -> None:
        """Define each `\\label{...}` in raw LaTeX; `kind` is the prefix it must have."""
        for m in _TEX_LABEL.finditer(text):
            at = line + text.count("\n", 0, m.start())
            if kind and not m.group(1).startswith(kind + ":"):
                self.problem(file, at, f"\\label{{{m.group(1)}}} in display maths must be"
                                       f" {kind}:name")
            else:
                self.define(m.group(1), file, at)

    def resolve(self, has_bib: bool) -> None:
        for label, file, line in self.refs.refs:
            if label not in self.labels:
                self.problem(file, line, f"@{label}: no such label")
        for prefix, name, file, line in self.refs.unknown:
            hint = next((f"did you mean @{p}:{name}?" for p in ("eq", "fig", "tab")
                         if f"{p}:{name}" in self.labels), "")
            self.problem(file, line, f"@{prefix}:{name}: unsupported cross-reference prefix"
                                     f" (use eq, fig or tab)" + (f"; {hint}" if hint else ""))
        if not has_bib:
            for _, file, line in self.refs.cites:
                self.problem(file, line, "cited, but literature/references.bib is not tracked")

    # -- blocks -----------------------------------------------------------------------

    def inline(self, text: str, file: str, line: int) -> str:
        return convert_inline(text, file, line, self.problems, self.refs)

    def top(self, file: str, blocks: list[Block]) -> str:
        """A file's top-level blocks; in main.md, the title and the abstract."""
        parts: list[str] = []
        i = 0
        if file == MAIN:
            first = blocks[0] if blocks else None
            if isinstance(first, Heading) and first.level == 1:
                self.title = self.inline(first.text, file, first.line)
                i = 1
            else:
                self.problem(file, first.line if first else 1, _TITLE_PROBLEM)
                self.title_reported = True
        while i < len(blocks):
            b = blocks[i]
            if file == MAIN and isinstance(b, Heading) and b.level == 2:
                text = self.inline(b.text, file, b.line)
                if text.strip().lower() == "abstract":
                    j = i + 1
                    while j < len(blocks) and not (
                            isinstance(blocks[j], Include)
                            or isinstance(blocks[j], Heading) and blocks[j].level <= 2):
                        j += 1
                    inner = self.render_blocks(file, blocks[i + 1:j], nested=True, enum=0)
                    parts.append("\\begin{abstract}\n" + (inner + "\n" if inner else "")
                                 + "\\end{abstract}")
                    i = j
                    continue
                parts.append(f"\\section{{{text}}}")
            else:
                parts.append(self.block(file, b, nested=False, enum=0))
            i += 1
        return "\n\n".join(p for p in parts if p)

    def render_blocks(self, file: str, blocks: tuple[Block, ...] | list[Block], nested: bool,
                      enum: int) -> str:
        return "\n\n".join(p for b in blocks if (p := self.block(file, b, nested, enum)))

    def block(self, file: str, b: Block, nested: bool, enum: int) -> str:
        if isinstance(b, Paragraph):
            return self.inline(b.text, file, b.line)
        if isinstance(b, Heading):
            return self.heading(file, b)
        if isinstance(b, Include):
            return self.include(file, b)
        if isinstance(b, ListBlock):
            return self.list_env(file, b, enum)
        if isinstance(b, Quote):
            inner = self.render_blocks(file, b.children, nested=True, enum=enum)
            return "\\begin{quote}\n" + (inner + "\n" if inner else "") + "\\end{quote}"
        if isinstance(b, Display):
            return self.display(file, b)
        if isinstance(b, Code):
            return self.code(file, b)
        if nested:  # a figure or table: LaTeX floats need outer paragraph mode
            self.problem(file, b.line, "a figure or table cannot be inside a list, quote"
                                       " or the abstract")
        if isinstance(b, Image):
            return self.figure(file, b)
        return self.table(file, b)

    def heading(self, file: str, h: Heading) -> str:
        if h.level == 1:
            if file != MAIN:
                self.problem(file, h.line, "# heading outside main.md")
            elif not self.title_reported:
                self.problem(file, h.line, _TITLE_PROBLEM)
            return ""
        return f"\\{_SECTIONS[h.level]}{{{self.inline(h.text, file, h.line)}}}"

    def list_env(self, file: str, lst: ListBlock, enum: int) -> str:
        env = "enumerate" if lst.ordered else "itemize"
        depth = enum + 1 if lst.ordered else enum
        lines = [f"\\begin{{{env}}}"]
        if lst.ordered and lst.start != 1:
            counter = _ENUM_COUNTERS[min(depth, len(_ENUM_COUNTERS)) - 1]
            lines.append(f"\\setcounter{{{counter}}}{{{lst.start - 1}}}")
        for item in lst.items:
            parts = [(b, self.block(file, b, nested=True, enum=depth)) for b in item]
            parts = [(b, p) for b, p in parts if p]
            head = "\\item"
            if parts and isinstance(parts[0][0], Paragraph):
                text = parts.pop(0)[1]
                head += " {}" + text if text.startswith("[") else " " + text
            lines.append(head + "".join("\n\n" + p for _, p in parts))
        lines.append(f"\\end{{{env}}}")
        return "\n".join(lines)

    def display(self, file: str, d: Display) -> str:
        d = replace(d, math=normalize_math(d.math))
        check_math(d.math, file, d.line, self.problems)
        if env := _display_env(d.math):
            self.tex_labels(d.math, file, d.line, "eq")
            return env
        if m := _ANY_LABEL.search(d.math):
            at = d.line + d.math.count("\n", 0, m.start())
            self.problem(file, at, "two labels: drop the \\label inside the maths" if d.label
                         else "\\label outside an equation environment: use {#eq:name}"
                         " after the closing $$")
        for m in _LABEL_IN_MATH.finditer(d.math):
            self.problem(file, d.line + d.math.count("\n", 0, m.start()),
                         f"{m.group()} inside $$…$$: put the label after the closing $$,"
                         f" as $$…$$ {m.group()}")
        if d.label:  # written after the closing $$
            self.define(d.label, file, d.line + d.math.count("\n"))
            return "\\begin{equation}\\label{" + d.label + "}" + d.math + "\\end{equation}"
        return "\\[" + d.math + "\\]"

    def code(self, file: str, c: Code) -> str:
        text = strip_tags(c.text)
        if c.lang == "latex":
            self.tex_labels(text, file, c.line + 1, None)
            return text[:-1] if text.endswith("\n") else text
        escape_code(text, file, c.line + 1, self.problems)  # only for its non-ASCII check
        if (at := text.find("\\end{verbatim}")) != -1:
            self.problem(file, c.line + 1 + text.count("\n", 0, at),
                         "a code block cannot contain \\end{verbatim}")
        return "\\begin{verbatim}\n" + text + "\\end{verbatim}"

    def figure(self, file: str, img: Image) -> str:
        path = posixpath.normpath(posixpath.join("manuscript", posixpath.dirname(file), img.path))
        if path in self.figures:
            self.placed.add(path)
            if _UNSAFE_PATH.search(path):
                self.problem(file, img.line, "figure path has characters LaTeX cannot read"
                                             f" (% # space {{ }} \\ ~ ^ $): {path}")
            ext = posixpath.splitext(path)[1]
            if ext not in PDFLATEX_EXTENSIONS:
                self.warnings.append(Problem(file, img.line,
                                             f"pdflatex cannot include {ext or 'extensionless'}"
                                             " files"))
        elif not path.startswith("figures/"):
            self.problem(file, img.line, f"image {img.path} is not under figures/")
        else:
            self.problem(file, img.line, f"image {img.path} is not the output of a figure in"
                                         " paper.yaml")
        lines = ["\\begin{figure}", "\\centering",
                 "\\includegraphics[width=\\linewidth]{" + path + "}"]
        caption = self.inline(img.caption, file, img.line)
        if caption.strip():
            lines.append("\\caption{" + caption + "}")
        elif img.label:
            self.problem(file, img.line, f"a labelled figure needs a caption: {{#{img.label}}}"
                                         " would number nothing")
        if img.label:
            self.define(img.label, file, img.line)
            lines.append("\\label{" + img.label + "}")
        lines.append("\\end{figure}")
        return "\n".join(lines)

    def table(self, file: str, t: Table) -> str:
        def row(cells, line: int) -> str:
            out = [convert_inline(c, file, line, self.problems, self.refs, cell=True)
                   for c in cells]
            if out and out[0][:1] in ("[", "*"):  # after \\ or \toprule LaTeX reads [ or *
                out[0] = "{}" + out[0]
            return " & ".join(out) + " \\\\"

        lines = ["\\begin{table}", "\\centering"]
        caption = self.inline(t.caption, file, t.caption_line or t.line) if t.caption else ""
        if caption.strip():
            lines.append("\\caption{" + caption + "}")
        elif t.label:
            self.problem(file, t.caption_line or t.line, f"a labelled table needs a caption:"
                                                         f" {{#{t.label}}} would number nothing")
        if t.label:
            self.define(t.label, file, t.caption_line or t.line)
            lines.append("\\label{" + t.label + "}")
        lines += ["\\begin{tabular}{" + "".join(t.align) + "}", "\\toprule",
                  row(t.header, t.line), "\\midrule"]
        lines += [row(r, t.line + 2 + k) for k, r in enumerate(t.rows)]
        lines += ["\\bottomrule", "\\end{tabular}", "\\end{table}"]
        return "\n".join(lines)
