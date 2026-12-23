"""`demon export`: a paper leaves the repo as a standalone folder pinned to one commit.

Only a paper with a current, passed review at `config.review.external_level` is
exported, from a clean tree whose checks pass. The export holds the paper's manuscript
(claim tags stripped from Markdown; every other file byte-for-byte), its figures with
run-scoped inputs rewritten to the export's own paths, the listed studies (without
`reviews/` and `notes/`) with their large outputs fetched from the store, the listed
claims, the tracked code named on the needed runs' command lines (`<script path>`,
`-m pkg.mod`), the library modules the exported scripts import, `CLAIMS.md` (the number ->
claim map the tags carried), `PROVENANCE.md` and `EXPORT.json`. A Markdown manuscript
also gives a LaTeX draft in `latex/`; a re-export refuses while any file there differs
from what demon wrote, is missing or was added.

Run code named on a command is exported only when it is a `.py` file, under `library/`
or in a listed study's folder (never its `notes/` or `reviews/`, a manuscript source or
a generated name). No source of any kind is copied when it is a symlink, resolves
outside the project or has a secret-looking name (`.env*`, `*.pem`, `*.key`, `id_rsa*`,
`id_ed25519*`, `*credentials*`, `*secret*`); each refusal is one warning line.

The output folder may be a companion repository: only files the previous `EXPORT.json`
listed are replaced or removed; anything else in it is never touched. Working-tree bytes
are copied (the tree is required clean). Nothing is committed or pushed."""
import ast
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath

from maxwells_demon import __version__, gitutil
from maxwells_demon.cache import file_sha256, object_path
from maxwells_demon.checks import run_checks
from maxwells_demon.checks.numbers import NUMBER_TAG, TAG
from maxwells_demon.checks.paper_numbers import legacy_pattern, quotes, strip_tags
from maxwells_demon.checks.paper_review import (approval_problem, qualifying_review,
                                                review_problem)
from maxwells_demon.checks.records import load_records, load_runs, study_dirs
from maxwells_demon.figures import FigureError, resolve_runs
from maxwells_demon.latex import convert
from maxwells_demon.papers import (
    ManuscriptFile,
    PaperError,
    cite_keys,
    figure_outputs,
    get_paper,
)
from maxwells_demon.project import Project

MANIFEST = "EXPORT.json"
_RUN_OUTPUT = re.compile(r"^studies/[^/]+/runs/[^/]+/outputs/")
_PROVENANCE_LINES = 40
_SHOWN_ERRORS = 10
_TOP_FILES = ("pyproject.toml", "uv.lock", ".python-version")
_DYNAMIC = ("Library modules were selected by static import analysis; a module loaded "
            "dynamically is not included.")
_PROVENANCE_LATEX = 6
LATEX_README = """# LaTeX draft

Written by `demon export` from the Markdown manuscript. Compile it here with:

    latexmk -pdf main.tex

Finish it by hand: journal template, authors, polish. Figures are read from
`../figures/` and citations from `references.bib`.

A re-export refuses while any file in this folder differs from what demon wrote,
is missing, or was added. Move or delete this folder first. Files LaTeX tools build
(.aux, .log, .pdf, .bbl, .synctex.gz and the like, in any subfolder) are ignored and
left in place.
"""


_LATEX_BUILD = (".aux", ".log", ".out", ".fls", ".fdb_latexmk", ".pdf", ".toc", ".lof", ".lot",
                ".bbl", ".blg", ".synctex.gz", ".bcf", ".run.xml", ".nav", ".snm", ".vrb",
                ".xdv", ".dvi")


class ExportError(RuntimeError):
    """The paper cannot be exported as asked; nothing was written. `blockers` holds every
    reason found by the gates in one run; the message of several is a numbered list."""

    def __init__(self, message: str | list[str]):
        self.blockers = [message] if isinstance(message, str) else list(message)
        if len(self.blockers) == 1:
            text = self.blockers[0]
        else:
            items = ["\n     ".join(b.split("\n")) for b in self.blockers]
            text = (f"export blocked by {len(items)} problems:\n"
                    + "\n".join(f"  {k}. {b}" for k, b in enumerate(items, 1)))
        super().__init__(text)


@dataclass
class ExportPlan:
    copies: dict[str, Path] = field(default_factory=dict)  # destination -> source
    texts: dict[str, str] = field(default_factory=dict)    # destination -> text
    remove: list[str] = field(default_factory=list)        # stale files of the last export
    missing: list[str] = field(default_factory=list)       # "<run ref>/outputs/<rel>"
    warnings: list[str] = field(default_factory=list)      # printed, never fatal
    manifest: dict = field(default_factory=dict)


# ---------------------------------------------------------------- library closure

def _parse(path: Path, show: str) -> ast.Module:
    try:
        return ast.parse(path.read_bytes(), filename=show)
    except (SyntaxError, ValueError, OSError) as e:
        raise ExportError(f"{show}: cannot parse ({e.__class__.__name__}: {e})") from e


def _module_files(base: Path, parts: list[str]) -> list[Path]:
    if not parts:
        return [base / "__init__.py"]
    stem = base.joinpath(*parts)
    return [stem.with_name(stem.name + ".py"), stem / "__init__.py"]


def _candidates(lib: Path, src: Path, node: ast.AST) -> list[Path]:
    """Files an import statement may load, under `library/` or (relative) beside `src`."""
    def absolute(dotted: str) -> list[list[str]]:
        parts = dotted.split(".")
        out = [parts]
        if parts[0] == "library":
            out.append(parts[1:])
        return out

    found: list[Path] = []
    if isinstance(node, ast.Import):
        for alias in node.names:
            for parts in absolute(alias.name):  # [] is `library` itself
                found += _module_files(lib, parts)
    elif isinstance(node, ast.ImportFrom):
        names = [a.name for a in node.names if a.name != "*"]
        if node.level:
            base = src.parent
            for _ in range(node.level - 1):
                base = base.parent
            bases = [(base, node.module.split(".") if node.module else [])]
        else:
            bases = [(lib, parts) for parts in absolute(node.module or "")]
        for base, parts in bases:
            found += _module_files(base, parts)
            for n in names:
                found += _module_files(base, [*parts, n])
    return found


def library_closure(project: Project, entries: list[Path],
                    skipped: list[str] | None = None,
                    links: frozenset[str] | set[str] = frozenset()) -> list[str]:
    """Sorted posix paths of the tracked `library/` files the `entries` import,
    transitively, with the `__init__.py` of every package above each of them."""
    root = project.root
    lib = root / "library"
    tracked = {p for p, _ in gitutil.tracked_tree(root, []) if p.startswith("library/")}

    def rel(p: Path) -> str | None:
        try:
            r = Path(os.path.normpath(p)).relative_to(root).as_posix()
        except ValueError:
            return None
        if r not in tracked:
            return None
        if r in links or _linked(root, r):
            if skipped is not None:
                skipped.append(r)  # a symlink or outside the project: never followed
            return None
        return r

    found: set[str] = set()
    todo = [(e, e.relative_to(root).as_posix()) for e in entries]
    while todo:
        src, show = todo.pop()
        for node in ast.walk(_parse(src, show)):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for cand in _candidates(lib, src, node):
                r = rel(cand)
                if r is None or r in found:
                    continue
                chain = [r]
                parent = PurePosixPath(r).parent
                while parent != PurePosixPath("."):
                    init = f"{parent.as_posix()}/__init__.py"
                    if init in tracked:
                        chain.append(init)
                    parent = parent.parent
                for c in chain:
                    if c not in found:
                        found.add(c)
                        todo.append((root / c, c))
    return sorted(found)


# ---------------------------------------------------------------- safety

_SECRET = (".env*", "*.pem", "*.key", "id_rsa*", "id_ed25519*", "*credentials*",
           "*secret*")


def secret_name(rel: str) -> bool:
    """A file name that usually holds a secret (case-insensitive); never exported."""
    name = rel.rsplit("/", 1)[-1].lower()
    return any(fnmatch.fnmatchcase(name, g) for g in _SECRET)


def _linked(root: Path, rel: str) -> bool:
    """A symlink, or a path that resolves outside the project (through a linked
    folder); never exported."""
    p = root.joinpath(*rel.split("/"))
    try:
        if p.is_symlink():
            return True
        p.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return True
    return False


def _git_links(root: Path) -> set[str]:
    """Tracked paths whose git mode is a symlink (120000), whatever the checkout made
    of them (a plain text file on Windows without symlink support)."""
    out = gitutil.git(root, "ls-files", "-s", "-z")
    links = set()
    for rec in out.split("\0"):
        if rec.startswith("120000 ") and "\t" in rec:
            links.add(rec.split("\t", 1)[1])
    return links


# ---------------------------------------------------------------- run code

def _project_rel(root: Path, arg: str) -> str | None:
    """`arg` as a posix path relative to the project root (runs start there), or None
    when it is not a path inside the project."""
    if not arg or arg.startswith("-"):
        return None
    try:
        p = Path(arg)
        p = p if p.is_absolute() else root / p
        r = Path(os.path.normpath(p)).relative_to(root).as_posix()
    except (ValueError, OSError):
        return None
    return None if r == "." else r


def _exists(root: Path, r: str) -> bool:
    try:
        return root.joinpath(*r.split("/")).exists()
    except (OSError, ValueError):
        return False


def run_code(root: Path, command: list[str], tracked: set[str]) -> tuple[list[str], list[str]]:
    """(tracked files, project files that are not tracked) named on a run's command
    line: any argument that is a project path, and the module of `-m pkg.mod` with the
    `__init__.py` of the packages above it. The interpreter (`command[0]`) and folders
    are never reported as untracked."""
    found: list[str] = []
    other: list[str] = []
    for k, arg in enumerate(command):
        if k > 0 and command[k - 1] == "-m":
            stem = arg.replace(".", "/")
            hits = [c for c in (f"{stem}.py", f"{stem}/__main__.py", f"{stem}/__init__.py")
                    if c in tracked]
            if not hits:
                if _exists(root, arg.split(".")[0]) or _exists(root, f"{stem}.py"):
                    other.append(arg)
                continue
            parent = PurePosixPath(hits[0]).parent
            while parent != PurePosixPath("."):
                init = f"{parent.as_posix()}/__init__.py"
                if init in tracked:
                    hits.append(init)
                parent = parent.parent
            found += hits
            continue
        r = _project_rel(root, arg)
        if r is None:
            continue
        if r in tracked:
            found.append(r)
        elif k > 0 and _exists(root, r) and not root.joinpath(*r.split("/")).is_dir():
            other.append(r)  # not the interpreter, not a folder: a file left untracked
    return list(dict.fromkeys(found)), list(dict.fromkeys(other))


def _absolute(arg: str) -> bool:
    return os.path.isabs(arg) or PureWindowsPath(arg).is_absolute() or arg.startswith("/")


# ---------------------------------------------------------------- build

def _inside(p: Path, folder: Path) -> bool:
    try:
        p.relative_to(folder)
        return True
    except ValueError:
        return False


def _safe_rel(r: object) -> bool:
    """A relative posix path that stays inside the folder and outside `.git/`."""
    if not isinstance(r, str) or not r or "\\" in r or r.startswith("/") or ":" in r:
        return False
    parts = r.split("/")
    return all(s not in ("", ".", "..") for s in parts) and parts[0].lower() != ".git"


_STARTERS = {"readme", "readme.md", "readme.txt", "readme.rst", "license", "license.md",
             "license.txt", "copying", ".gitignore"}


def _starter(r: str) -> bool:
    """A companion repository's own file (case-insensitive): anything under `.git`, or
    a top-level README, LICENSE, COPYING or .gitignore. The export never removes one,
    and never overwrites one it did not write."""
    top = r.split("/")[0].lower()
    return top == ".git" or ("/" not in r and top in _STARTERS)


def _no_symlinked_parent(out: Path, rel: str) -> None:
    p = out
    for part in rel.split("/")[:-1]:
        p = p / part
        if p.is_symlink():
            raise ExportError(f"{out}: {p.relative_to(out).as_posix()} is a symlink; "
                              "export does not write through links")


def _previous(out: Path, slug: str) -> dict:
    """The previous export's `files` map; refuse a foreign non-empty folder."""
    if not out.exists():
        return {}
    if not out.is_dir():
        raise ExportError(f"{out} exists and is not a folder")
    man = out / MANIFEST
    if not man.is_file():
        if all(_starter(p.name) for p in out.iterdir()):
            return {}  # empty, or a fresh companion repository (.git, README, LICENSE)
        raise ExportError(f"{out} is not empty and holds no {MANIFEST}; export into an "
                          "empty folder, a fresh repository or a previous export of this "
                          "paper")
    try:
        data = json.loads(man.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise ExportError(f"{out / MANIFEST} cannot be read: {e}") from e
    paper = data.get("paper") if isinstance(data, dict) else None
    if paper != slug:
        raise ExportError(f"{out} holds the export of paper {paper!r}, not {slug!r}")
    files = data.get("files")
    return {k: v for k, v in files.items() if _safe_rel(k)} if isinstance(files, dict) else {}


def _latex_edits(out: Path, previous: dict[str, str]) -> list[str]:
    """Sorted `latex/<p> (changed|missing|not written by demon)` against the previous
    export's hashes; [] when `out/latex` does not exist. A file demon did not write whose
    name ends in a LaTeX build extension (`_LATEX_BUILD`) is not an edit."""
    folder = out / "latex"
    if not folder.exists():
        return []
    edits = []
    for rel, digest in previous.items():
        if not rel.startswith("latex/"):
            continue
        target = out.joinpath(*rel.split("/"))
        if not target.is_file():
            edits.append(f"{rel} (missing)")
        elif file_sha256(target) != digest:
            edits.append(f"{rel} (changed)")
    for p in folder.rglob("*"):
        rel = p.relative_to(out).as_posix()
        if ((p.is_file() or p.is_symlink()) and rel not in previous
                and not p.name.endswith(_LATEX_BUILD)):
            edits.append(f"{rel} (not written by demon)")
    return sorted(edits)


def _cell(v: object) -> str:
    s = v if isinstance(v, str) else json.dumps(v, sort_keys=True, ensure_ascii=False)
    return " ".join(s.split()).replace("|", "\\|")


def _sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json_text(data: dict) -> str:
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def _under(tracked: list[str], prefix: str) -> list[str]:
    return [p for p in tracked if p.startswith(prefix)]


def build_export(project: Project, slug: str, out: Path, include: list[str] = (),
                 allow_missing: bool = False) -> ExportPlan:
    """Everything `apply_export` will write; writes nothing. Raises ExportError."""
    root = project.root
    try:
        rec = get_paper(project, slug)
    except PaperError as e:
        raise ExportError(str(e)) from e
    paper = rec.model
    if paper.status == "dropped":
        raise ExportError(f"paper {slug} is dropped")
    out = Path(out).absolute()
    if _inside(out.resolve(), root.resolve()):
        raise ExportError(f"{out} is inside the project; export outside {root}")
    blockers: list[str] = []
    previous = _previous(out, slug)
    edits = _latex_edits(out, previous)
    if edits:
        rest = len(edits) - _SHOWN_ERRORS
        more = f" … and {rest} more" if rest > 0 else ""
        blockers.append(f"{out}: latex/ differs from what demon wrote: "
                        f"{', '.join(edits[:_SHOWN_ERRORS])}{more}; "
                        f"move or delete {out / 'latex'} first")
    if not gitutil.is_clean(root):
        blockers.append("working tree is not clean; commit or remove changes first")
    errors = [f for f in run_checks(project) if f.level == "error"]
    if errors:
        shown = "\n".join(f"  {f.rule} {f.path}: {f.message}"
                          for f in errors[:_SHOWN_ERRORS])
        rest = len(errors) - _SHOWN_ERRORS
        more = f"\n  … and {rest} more" if rest > 0 else ""
        blockers.append(f"demon check has {len(errors)} errors:\n{shown}{more}")
    problem = review_problem(project, slug)
    if problem:
        blockers.append(problem)
    elif unapproved := approval_problem(project, slug):
        blockers.append(unapproved)
    if blockers:
        raise ExportError(blockers)
    review = qualifying_review(project, slug)
    source_commit = gitutil.head(root)

    tracked = [p for p, _ in gitutil.tracked_tree(root, [])]
    plan = ExportPlan()
    pdir = rec.dir.relative_to(root).as_posix()

    links = _git_links(root)
    skipped_links: list[str] = []
    skipped_secrets: list[str] = []

    def unsafe(src_rel: str) -> bool:
        """Record and refuse a symlink, a path outside the project or a secret name."""
        if src_rel in links or _linked(root, src_rel):
            skipped_links.append(src_rel)
            return True
        if secret_name(src_rel):
            skipped_secrets.append(src_rel)
            return True
        return False

    def copy(dest: str, src_rel: str) -> None:
        if not unsafe(src_rel):
            plan.copies[dest] = root.joinpath(*src_rel.split("/"))

    # manuscript: Markdown loses its tags, everything else is copied
    md_files: list[ManuscriptFile] = []
    for p in _under(tracked, f"{pdir}/manuscript/"):
        dest = p[len(pdir) + 1:]
        src = root.joinpath(*p.split("/"))
        if PurePosixPath(p).suffix.lower() == ".md":
            if unsafe(p):
                continue
            try:
                text = src.read_bytes().decode("utf-8")
            except UnicodeDecodeError as e:
                raise ExportError(f"{p} is not UTF-8; re-save it as UTF-8") from e
            md_files.append(ManuscriptFile(src, dest, text))
            plan.texts[dest] = strip_tags(text, legacy_pattern(rec))
        else:
            copy(dest, p)

    # the LaTeX draft of the Markdown manuscript
    tracked_set = set(tracked)
    sources = {f.rel[len("manuscript/"):]: strip_tags(f.text, legacy_pattern(rec))
               for f in md_files}
    if sources:
        macros = "manuscript/macros.tex" in plan.copies  # tracked, and safe to copy
        draft = convert(sources, figure_outputs(rec),
                        "literature/references.bib" in tracked_set, macros)
        if draft.problems:
            shown = "\n".join(f"  {pdir}/manuscript/{p}"
                              for p in draft.problems[:_SHOWN_ERRORS])
            rest = len(draft.problems) - _SHOWN_ERRORS
            more = f"\n  … and {rest} more" if rest > 0 else ""
            raise ExportError(f"the LaTeX draft cannot be written:\n{shown}{more}")
        for k, v in draft.files.items():
            plan.texts[f"latex/{k}"] = v
        plan.texts["latex/README.md"] = LATEX_README
        if macros:
            copy("latex/macros.tex", f"{pdir}/manuscript/macros.tex")
        if draft.cited:
            copy("latex/references.bib", "literature/references.bib")
        plan.warnings += [f"{pdir}/manuscript/{w}" for w in draft.warnings]
        plan.warnings += [f"figure {name} is declared but never placed in the manuscript; "
                          "the LaTeX draft leaves it out" for name in draft.unplaced]

    # figures
    for p in _under(tracked, f"{pdir}/figures/"):
        copy(p[len(pdir) + 1:], p)

    # studies and runs
    sdirs = study_dirs(project)
    for sid in paper.studies:
        if sid not in sdirs:
            raise ExportError(f"study {sid} listed in {rec.rel} does not exist")
    folders = {sid: sdirs[sid].relative_to(root).as_posix() for sid in paper.studies}
    for sid, folder in folders.items():
        for p in _under(tracked, f"{folder}/"):
            sub = p[len(folder) + 1:]
            if sub.split("/")[0] in ("reviews", "notes"):
                continue
            copy(p, p)

    records = [r for r in load_records(project) if not r.error]
    claims = {r.model.id: r.model for r in records if r.kind == "claim"}
    studies = {r.expected_id: r.model for r in records if r.kind == "study"}
    runs_by_ref = {f"{r.study_id}/{r.run_dir.name}": r for r in load_runs(project)
                   if r.model is not None}

    figure_runs: dict[str, dict] = {}
    for name in sorted(paper.figures):
        if paper.figures[name].schematic:
            continue
        try:
            figure_runs[name] = resolve_runs(project, rec, name)
        except FigureError as e:
            raise ExportError(str(e)) from e
    needed: dict[str, object] = {}
    for rr in figure_runs.values():
        needed.update(rr)
    for cid in paper.claims:
        c = claims.get(cid)
        if c is None:
            raise ExportError(f"claim {cid} listed in {rec.rel} does not exist")
        ref = f"{c.source.get('study')}/{c.source.get('run')}"
        if c.source.get("study") in folders and ref in runs_by_ref:
            needed.setdefault(ref, runs_by_ref[ref])

    def export_output(run, rel: str) -> str:
        return f"{folders[run.study_id]}/runs/{run.run_dir.name}/outputs/{rel}"

    expected: dict[str, str] = {}  # store copies: destination -> recorded sha256
    for ref in sorted(needed):
        run = needed[ref]
        for rel in sorted(run.model.stored_only):
            digest = run.model.outputs.get(rel)
            obj = object_path(project, digest) if digest else None
            if obj is None or not obj.is_file():
                plan.missing.append(f"{ref}/outputs/{rel}")
                continue
            dest = export_output(run, rel)
            plan.copies[dest] = obj
            expected[dest] = digest
    if plan.missing and not allow_missing:
        raise ExportError("outputs not in the store (" + str(project.store_dir) + "): "
                          + ", ".join(plan.missing)
                          + "; fetch them, or pass --allow-missing-outputs")

    # figure inputs, with paths inside the export
    listed = {cid: {"values": claims[cid].values, "units": claims[cid].units}
              for cid in paper.claims if cid in claims}
    for name, rr in figure_runs.items():
        inputs = {"figure": name, "claims": listed, "runs": {
            ref: {"params": r.model.params,
                  "outputs": {rel: export_output(r, rel) for rel in sorted(r.model.outputs)}}
            for ref, r in rr.items()}}
        dest = f"figures/{name}.inputs.json"
        if dest in plan.copies:
            raise ExportError(f"{pdir}/{dest} is tracked, but export generates {dest}; "
                              "remove it from the paper")
        plan.texts[dest] = _json_text(inputs)

    # claims
    for cid in paper.claims:
        copy(f"claims/{cid}.md", f"claims/{cid}.md")

    # the code that produced the runs, as named on their command lines
    code: list[str] = []
    untracked: list[str] = []
    by_run: dict[str, list[str]] = {}
    for ref in sorted(needed):
        found, other = run_code(root, list(needed[ref].model.command or []), tracked_set)
        by_run[ref] = found
        code += found
        untracked += [f"{o} ({ref})" for o in other]
    code = list(dict.fromkeys(code))
    generated = {"CLAIMS.md", "PROVENANCE.md", MANIFEST, *plan.texts}
    excluded: list[str] = []
    kept: list[str] = []
    for p in code:
        if p in plan.copies:
            kept.append(p)
            continue
        if secret_name(p) or p in links or _linked(root, p):
            unsafe(p)  # reported with every other copy refused for safety
            continue
        parts = p.split("/")
        in_study = any(p.startswith(f"{f}/") for f in folders.values())
        if (p in generated
                or (parts[0] in ("studies", "papers") and len(parts) > 3
                    and parts[2] in ("notes", "reviews"))
                or (parts[0] == "papers" and "manuscript" in parts[2:3])
                or not (p.endswith(".py") or parts[0] == "library" or in_study)):
            excluded.append(p)
            continue
        copy(p, p)
        kept.append(p)
    code = kept
    if untracked:
        plan.warnings.append("run code not exported (not a tracked file): "
                             + ", ".join(dict.fromkeys(untracked)))
    if excluded:
        plan.warnings.append(
            "run code not exported (only .py files, library/ and the listed studies' "
            "folders are; excluded paths never are): "
            + ", ".join(f"{p} ({', '.join(r for r in sorted(needed) if p in by_run[r])})"
                        for p in excluded))

    # library
    entries = [src for d, src in sorted(plan.copies.items())
               if d.endswith(".py") and d.split("/")[0] in ("studies", "figures")
               and not _RUN_OUTPUT.match(d) and _inside(src, root)]
    entries += [root.joinpath(*p.split("/")) for p in code if p.endswith(".py")]
    library = sorted(set(library_closure(project, entries, skipped_links, links))
                     | {p for p in code if p.startswith("library/")})
    for p in library:
        copy(p, p)

    # references, environment, includes
    if "literature/references.bib" in tracked_set and any(cite_keys(f) for f in md_files):
        copy("references.bib", "literature/references.bib")
    for p in _TOP_FILES:
        if p in tracked_set:
            copy(p, p)
    generated = {"CLAIMS.md", "PROVENANCE.md", MANIFEST, *plan.texts}
    for p in tracked:
        if not any(gitutil.glob_match(p, g) for g in include):
            continue
        src = root.joinpath(*p.split("/"))
        if p in generated or plan.copies.get(p, src) != src:
            raise ExportError(f"--include matches {p}, which the export already writes "
                              "from elsewhere; narrow the glob")
        copy(p, p)
    if skipped_links:
        plan.warnings.append("not exported (a symlink, or outside the project): "
                             + ", ".join(dict.fromkeys(skipped_links)))
    if skipped_secrets:
        plan.warnings.append("not exported (a secret-looking name): "
                             + ", ".join(dict.fromkeys(skipped_secrets)))

    # CLAIMS.md
    lines = ["# Claims", "",
             "| claim | statement | values | units | status | study | run | commit |",
             "|---|---|---|---|---|---|---|---|"]
    for cid in paper.claims:
        c = claims[cid]
        run = runs_by_ref.get(f"{c.source.get('study')}/{c.source.get('run')}")
        lines.append("| " + " | ".join(_cell(v) for v in (
            cid, c.statement, c.values, c.units, c.status, c.source.get("study", ""),
            c.source.get("run", ""), run.model.commit if run else "")) + " |")
    lines += ["", "Numbers quoted in the manuscript (the claim tags removed on export):", "",
              "| file | line | quoted | claim |", "|---|---|---|---|"]
    bare: list[tuple[str, int, str]] = []
    for f in md_files:
        for q in quotes(f):
            lines.append(f"| {f.rel} | {q.line} | {_cell(q.number)} | {q.claim} |")
        paired = {m.start(2) - 1 for m in NUMBER_TAG.finditer(f.text)}
        bare += [(f.rel, f.text.count("\n", 0, m.start()) + 1, m.group(1))
                 for m in TAG.finditer(f.text) if m.start() not in paired]
    if bare:
        lines += ["", "Claim tags without a number (removed on export):", "",
                  "| file | line | claim |", "|---|---|---|"]
        lines += [f"| {rel} | {line} | {cid} |" for rel, line, cid in bare]
    plan.texts["CLAIMS.md"] = "\n".join(lines) + "\n"

    # PROVENANCE.md
    def sha(d: str) -> str:
        return file_sha256(plan.copies[d]) if d in plan.copies else _sha_text(plan.texts[d])

    latex = sorted(d for d in set(plan.copies) | set(plan.texts) if d.startswith("latex/"))
    latex_lines = [f"    {sha(d)}  {d}" for d in latex]
    if len(latex_lines) > _PROVENANCE_LATEX:
        latex_lines = latex_lines[:_PROVENANCE_LATEX - 1] + [
            f"    … and {len(latex) - _PROVENANCE_LATEX + 1} more (hashes in {MANIFEST})"]
    if latex:
        latex_lines.insert(0, "- LaTeX draft (compile in latex/ with: latexmk -pdf main.tex):")
    prov = [f"# {paper.title or slug}", "",
            f"- Paper: {slug}" + (f" ({paper.venue})" if paper.venue else ""),
            f"- Source commit: {source_commit}",
            f"- Toolkit: maxwells-demon {__version__}",
            f"- Review: {review}",
            "- Studies: " + (", ".join(
                f"{sid} ({getattr(studies.get(sid), 'verdict', None) or 'no verdict'})"
                for sid in paper.studies) or "none"),
            *latex_lines,
            "", "Regenerate a figure from this folder (POSIX shell):", ""]
    absolute = next((a for a in paper.figure_command if _absolute(a)), None)
    if figure_runs and absolute:
        plan.warnings.append(f"figure_command {absolute} is absolute: the absolute "
                             "interpreter path will be published in PROVENANCE.md")
    figs = []
    for name in figure_runs:
        fig = paper.figures[name]
        figs.append("    " + shlex.join([f"DEMON_FIGURE_INPUTS=figures/{name}.inputs.json",
                                         f"DEMON_FIGURE_OUT={fig.output}",
                                         *paper.figure_command, fig.script]))
    room = _PROVENANCE_LINES - len(prov) - 2
    if len(figs) > room:
        figs = figs[:room - 1] + [f"    … and {len(figs) - room + 1} more, the same way "
                                  "with figures/<name>.inputs.json"]
    prov += figs or ["    (no generated figures)"]
    prov += ["", _DYNAMIC]
    plan.texts["PROVENANCE.md"] = "\n".join(prov) + "\n"

    # every destination must be ours to write
    dests = set(plan.copies) | set(plan.texts)
    for d in sorted(dests):
        target = out.joinpath(*d.split("/"))
        if d not in previous and (target.exists() or target.is_symlink()):
            kind = "a starter file of the companion repository" if _starter(d) else "a file"
            raise ExportError(f"{out}: {d} exists ({kind}) and was not written by the last "
                              "export; move it away first")
    plan.remove = sorted(r for r in previous
                         if r not in dests and r != MANIFEST and not _starter(r))
    for d in sorted(dests | set(plan.remove)):
        _no_symlinked_parent(out, d)

    files: dict[str, str] = {d: sha(d) for d in dests}
    for d, want in expected.items():
        if files[d] != want:
            raise ExportError(f"store object for {d} is corrupt (sha256 {files[d]}, "
                              f"recorded {want})")
    plan.manifest = {
        "paper": slug, "title": paper.title, "source_commit": source_commit,
        "toolkit_version": __version__, "review": review,
        "studies": list(paper.studies), "claims": list(paper.claims),
        "runs": sorted(needed), "run_code": code, "library": library, "missing_outputs": list(plan.missing),
        "files": dict(sorted(files.items())),
    }
    return plan


# ---------------------------------------------------------------- apply

def _write(target: Path, data: bytes | Path) -> None:
    """Write bytes, or copy a file, through a temp name beside the target."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f".{target.name}.part")
    if isinstance(data, Path):
        shutil.copyfile(data, part)
    else:
        part.write_bytes(data)
    os.replace(part, target)


def apply_export(plan: ExportPlan, out: Path) -> None:
    """Remove the previous export's stale files (and folders they leave empty), write
    texts and copies, then the manifest. Touches no path outside the plan."""
    out = Path(out)
    for r in plan.remove:
        _no_symlinked_parent(out, r)
        target = out.joinpath(*r.split("/"))
        if target.is_file():
            target.unlink()
        parent = target.parent
        while parent != out and _inside(parent, out):
            try:
                parent.rmdir()  # only when empty
            except OSError:
                break
            parent = parent.parent
    out.mkdir(parents=True, exist_ok=True)
    for d, text in sorted(plan.texts.items()):
        _write(out.joinpath(*d.split("/")), text.encode("utf-8"))
    for d, src in sorted(plan.copies.items()):
        _write(out.joinpath(*d.split("/")), src)
    _write(out / MANIFEST, _json_text(plan.manifest).encode("utf-8"))


def export_paper(project: Project, slug: str, out: Path, include: list[str] = (),
                 allow_missing: bool = False) -> ExportPlan:
    plan = build_export(project, slug, out, include, allow_missing)
    apply_export(plan, Path(out).absolute())
    return plan
