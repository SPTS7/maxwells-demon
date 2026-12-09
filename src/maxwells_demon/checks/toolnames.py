import re

from maxwells_demon.checks import Finding, register
from maxwells_demon.managed import END, START

_TOOL = re.compile(r"\bmcp__[A-Za-z0-9_]+")


def _outside_block(text: str) -> str:
    if text.count(START) == 1 and text.count(END) == 1:
        s, e = text.index(START), text.index(END)
        if s < e:
            return text[:s] + text[e + len(END):]
    return text


@register("hardcoded-tools", fast=True)
def hardcoded_tools(project) -> list[Finding]:
    root = project.root
    files = sorted((root / ".demon" / "agents").glob("*.md"))
    files += sorted((root / ".demon" / "skills").rglob("SKILL.md"))
    files.append(root / "AGENTS.md")
    out: list[Finding] = []
    for p in files:
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        names = list(dict.fromkeys(_TOOL.findall(_outside_block(text))))
        if names:
            out.append(Finding(
                "warning", "hardcoded-tools", p.relative_to(root).as_posix(),
                f"names the tool {', '.join(names[:3])}; declare the server "
                f"(demon mcp add) and ask for a capability instead"))
    return out
