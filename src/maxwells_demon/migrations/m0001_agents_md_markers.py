"""0001: give AGENTS.md the managed-block markers `demon sync` needs, and add CLAUDE.md.

Projects created before the managed block existed have an AGENTS.md without (or with
broken) markers. The old text is kept under `## This project`; sync fills the block."""
from __future__ import annotations

from maxwells_demon.managed import END, START
from maxwells_demon.migrations import Op, Write, migration

HEADING = "## This project"


def _markers_ok(text: str) -> bool:
    return (text.count(START) == 1 and text.count(END) == 1
            and text.index(START) < text.index(END))


def _rewrite(text: str, name: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[0].startswith("# "):
        heading, rest = lines[0].rstrip(), lines[1:]
    else:
        heading, rest = f"# {name}", lines
    rest = [ln for ln in rest
            if START not in ln and END not in ln and ln.strip() != HEADING]
    body = "\n".join(rest).strip("\n")
    out = f"{heading}\n\n{START}\n{END}\n\n{HEADING}\n"
    return out + (f"\n{body}\n" if body else "")


@migration(1, "AGENTS.md managed block")
def plan(project) -> list[Op]:
    ops: list[Op] = []
    agents = project.root / "AGENTS.md"
    if agents.is_file():
        text = agents.read_text(encoding="utf-8")
        if not _markers_ok(text):
            ops.append(Write("AGENTS.md", _rewrite(text, project.root.name)))
    if not (project.root / "CLAUDE.md").exists():
        ops.append(Write("CLAUDE.md", "@AGENTS.md\n"))
    return ops
