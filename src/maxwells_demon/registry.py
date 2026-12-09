"""Generated library registry: lets agents reuse routines instead of rewriting them."""
import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from maxwells_demon.index import HEADER, _cell


@dataclass
class Routine:
    module: str
    name: str
    kind: Literal["function", "class"]
    summary: str | None
    path: str


def registry_path(project) -> Path:
    return project.root / "library" / "REGISTRY.md"


def _files(project) -> list[Path]:
    lib = project.root / "library"
    if not lib.is_dir():
        return []
    return sorted(p for p in lib.rglob("*.py")
                  if p.is_file() and not p.name.startswith("test_"))


def _module(project, path: Path) -> str:
    parts = list(path.relative_to(project.root / "library").with_suffix("").parts)
    if parts[-1] == "__init__" and len(parts) > 1:
        parts.pop()
    return ".".join(parts)


def _parse(path: Path):
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, SyntaxError, ValueError):
        return None


def routines(project) -> list[Routine]:
    found: list[Routine] = []
    for path in _files(project):
        tree = _parse(path)
        if tree is None:
            continue
        rel = path.relative_to(project.root).as_posix()
        mod = _module(project, path)
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if node.name.startswith("_"):
                continue
            doc = ast.get_docstring(node)
            summary = doc.strip().splitlines()[0].strip() if doc and doc.strip() else None
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            found.append(Routine(mod, node.name, kind, summary, rel))
    return found


def unparsable(project) -> list[str]:
    return [p.relative_to(project.root).as_posix()
            for p in _files(project) if _parse(p) is None]


def render_registry(project) -> str:
    rows = sorted(routines(project), key=lambda r: (f"{r.module}.{r.name}", r.kind))
    lines = [HEADER, "", "| routine | kind | summary |", "|---------|------|---------|"]
    for r in rows:
        lines.append(f"| {r.module}.{r.name} | {r.kind} | {_cell(r.summary or '(no docstring)')} |")
    return "\n".join(lines) + "\n"


def write_registry(project) -> Path:
    path = registry_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_registry(project), encoding="utf-8", newline="\n")
    return path
