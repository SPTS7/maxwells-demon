"""What an adopted repository still needs once its files have moved: the demon files,
as path -> text, computed against the tree as it is. Nothing here writes or overwrites."""
import re
import subprocess
from io import StringIO
from pathlib import Path

from ruamel.yaml import YAML

from maxwells_demon import scaffold
from maxwells_demon.adopt import AdoptError, _root
from maxwells_demon.model.adopt import Mapping
from maxwells_demon.model.paper import SLUG, PaperMeta

_GITATTRIBUTES_LINE = "studies/*/runs/** -text"
_STUDY_DIRS = ("amendments", "runs", "analysis", "reviews", "notes")


def _empty(root: Path, path: Path) -> bool:
    """No file that git would track (ignored files do not count)."""
    if not path.is_dir():
        return True
    rel = path.relative_to(root).as_posix()
    try:
        out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others",
                              "--exclude-standard", "--", rel],
                             cwd=root, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return not any(path.iterdir())
    return not out


def _ignored(root: Path, rel: str, new_lines: list[str]) -> bool:
    """Is `rel` ignored by the repository's rules, or by the lines about to be added?"""
    for line in new_lines:
        d = line.strip().strip("/")
        if line.strip().endswith("/") and "/" in d and (rel == d or rel.startswith(d + "/")):
            return True
    try:
        return subprocess.run(["git", "check-ignore", "-q", "--no-index", "--", rel],
                              cwd=root, capture_output=True).returncode == 0
    except OSError:
        return False


def _appended(old: str, lines: list[str]) -> str | None:
    have = {x.strip() for x in old.splitlines()}
    missing = [x for x in lines if x not in have]
    if not missing:
        return None
    sep = "" if not old or old.endswith("\n") else "\n"
    return old + sep + "\n".join(missing) + "\n"


APPENDED = (".gitignore", ".gitattributes")  # tracked files the skeleton appends lines to


def _read(path: Path) -> str:
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise AdoptError(f"{path.name}: not UTF-8; demon appends lines to it. Re-save it as "
                         "UTF-8 and commit, or archive it") from None


def unreadable(root, names=APPENDED) -> list[str]:
    """Problems with the files among `names` the skeleton would append to."""
    out = []
    for name in names:
        try:
            _read(_root(root) / name)
        except AdoptError as e:
            out.append(str(e))
    return out


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def _dump(meta: PaperMeta) -> str:
    y = YAML()
    y.default_flow_style = False
    buf = StringIO()
    y.dump(meta.model_dump(), buf)
    return buf.getvalue()


def files(root, mapping: Mapping) -> dict[str, str]:
    root = _root(root)
    out: dict[str, str] = {}
    tpl = scaffold.template_files(mapping.name)
    for name in ("AGENTS.md", "CLAUDE.md", "STATE.md", "PLAN.md"):
        if (root / name).exists():
            raise AdoptError(f"{name}: exists; demon would overwrite it. "
                             "Move or archive it first.")
    for name in ("AGENTS.md", "CLAUDE.md", "STATE.md"):
        out[name] = tpl[name]
    plan = tpl["PLAN.md"]
    plan += "" if plan.endswith("\n") else "\n"
    for q in mapping.questions:
        ids = ", ".join(s.id for s in mapping.studies if s.question == q.id)
        plan += f"| {q.id} | {_cell(q.question)} | {_cell(q.status)} | {ids} |\n"
    out["PLAN.md"] = plan

    ignore_lines = scaffold.GITIGNORE.splitlines()
    for d in scaffold.DIRS:
        if _empty(root, root / d) and not _ignored(root, d + "/.gitkeep", ignore_lines):
            out[f"{d}/.gitkeep"] = ""
    text = _appended(_read(root / ".gitignore"), ignore_lines)
    if text is not None:
        out[".gitignore"] = text
    text = _appended(_read(root / ".gitattributes"), [_GITATTRIBUTES_LINE])
    if text is not None:
        out[".gitattributes"] = text

    for s in mapping.studies:
        base = f"studies/{s.id}-{s.slug}"
        if not (root / base / "study.md").exists():
            out[f"{base}/study.md"] = f"# {s.id} {s.slug}\n\nQuestion: {s.question}\n\n{s.why}\n"
        if not (root / base / "params.yaml").exists():
            out[f"{base}/params.yaml"] = "seed: 0\n"
        for d in _STUDY_DIRS:
            if _empty(root, root / base / d):
                out[f"{base}/{d}/.gitkeep"] = ""

    papers = root / "papers"
    if papers.is_dir():
        for p in sorted(papers.iterdir()):
            rel = f"papers/{p.name}/paper.yaml"
            if (not p.is_dir() or (p / "paper.yaml").exists() or not re.match(SLUG, p.name)
                    or not any(f.is_file() for f in p.rglob("*"))
                    or _ignored(root, rel, ignore_lines)):
                continue
            out[rel] = _dump(PaperMeta(slug=p.name))
    return out
