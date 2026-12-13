"""Gemini CLI adapter: skills (roles as `role-<name>` skills) under .gemini/skills; MCP servers
and the `context.fileName` entry that makes it read AGENTS.md are merged into
.gemini/settings.json (see docs/harnesses.md for the sources). No hooks: unverified."""
import json

from maxwells_demon.adapters import Rendered, adapter
from maxwells_demon.adapters.claude import (
    _dump, _load_object, front_matter, merge_mcp_entries, skill_files, with_footer)
from maxwells_demon.model.mcp import McpConfig

SKILLS = ".gemini/skills"
SETTINGS = ".gemini/settings.json"


@adapter("gemini-cli")
def render(project, agents, skills, mcp) -> Rendered:
    r = Rendered(skills_dir=SKILLS)
    r.files.update(skill_files(skills, SKILLS))
    for name, a in agents.items():
        r.files[f"{SKILLS}/role-{name}/SKILL.md"] = front_matter(
            name=f"role-{name}",
            description=f"Use when acting as the {name} role: {a.description}"
        ) + with_footer(a, SKILLS)
    return r


def _entries(mcp: McpConfig) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for s in mcp.servers:
        if s.command is not None:
            out[s.name] = {"command": s.command[0], "args": s.command[1:],
                           "env": {n: "${" + n + "}" for n in s.env}}
        else:
            out[s.name] = {"httpUrl": s.url}
    return out


def _with_agents_md(data: dict) -> None:
    ctx = data.get("context", {})
    if not isinstance(ctx, dict):
        raise ValueError("'context' is not an object")
    names = ctx.get("fileName")
    if names is None:
        names = ["GEMINI.md"]  # the default stays recognised
    elif isinstance(names, str):
        names = [names]
    elif not (isinstance(names, list) and all(isinstance(n, str) for n in names)):
        raise ValueError("'context.fileName' is not a string or a list of strings")
    if "AGENTS.md" not in names:
        names = [*names, "AGENTS.md"]
    data["context"] = {**ctx, "fileName": names}


def merge_settings(existing: str | None, mcp: McpConfig, owned_before: list[str]) -> str:
    text = merge_mcp_entries(existing, _entries(mcp), owned_before, SETTINGS, keep_empty=True)
    data = _load_object(text)
    _with_agents_md(data)
    return _dump(data)


def strip_settings(existing: str | None, owned_before: list[str]) -> str | None:
    """Remove demon's servers (dropped harness). `AGENTS.md` stays in context.fileName."""
    if existing is None:
        return None
    data = _load_object(existing)
    servers = data.get("mcpServers")
    if isinstance(servers, dict) and any(k in servers for k in owned_before):
        data["mcpServers"] = {k: v for k, v in servers.items() if k not in owned_before}
        if not data["mcpServers"]:
            del data["mcpServers"]
    return _dump(data)
