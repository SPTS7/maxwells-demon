"""pi adapter: skills (roles as `role-<name>` skills, pi has no subagents) under .pi/skills; MCP
servers merged into .pi/mcp.json. AGENTS.md is read without project trust; .pi/skills and
.pi/mcp.json load only after the user trusts the project, so sync says so. No hooks
(TypeScript extensions only). See docs/harnesses.md for the sources."""
from maxwells_demon.adapters import Rendered, adapter
from maxwells_demon.adapters.claude import (
    _dump, _load_object, front_matter, merge_mcp_entries, skill_files, with_footer)
from maxwells_demon.model.mcp import McpConfig

SKILLS = ".pi/skills"
MCP_FILE = ".pi/mcp.json"
TRUST_NOTE = ("pi: trust this project (answer the prompt or run /trust) so it loads "
              ".pi/skills and .pi/mcp.json")


@adapter("pi")
def render(project, agents, skills, mcp) -> Rendered:
    r = Rendered(skills_dir=SKILLS)
    r.files.update(skill_files(skills, SKILLS))
    for name, a in agents.items():
        r.files[f"{SKILLS}/role-{name}/SKILL.md"] = front_matter(
            name=f"role-{name}",
            description=f"Use when acting as the {name} role: {a.description}"
        ) + with_footer(a, SKILLS)
    r.notes.append(TRUST_NOTE)
    return r


def _entries(mcp: McpConfig) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for s in mcp.servers:
        if s.command is not None:
            e: dict = {"command": s.command[0], "args": s.command[1:]}
            if s.env:
                e["env"] = {n: "${" + n + "}" for n in s.env}
        else:
            e = {"url": s.url}
        out[s.name] = e
    return out


def merge_mcp(existing: str | None, mcp: McpConfig, owned_before: list[str]) -> str | None:
    return merge_mcp_entries(existing, _entries(mcp), owned_before, MCP_FILE)


def strip_mcp(existing: str | None, owned_before: list[str]) -> str | None:
    """Remove demon's servers (dropped harness); an emptied `mcpServers` goes too."""
    if existing is None:
        return None
    data = _load_object(existing)
    servers = data.get("mcpServers")
    if isinstance(servers, dict) and any(k in servers for k in owned_before):
        data["mcpServers"] = {k: v for k, v in servers.items() if k not in owned_before}
        if not data["mcpServers"]:
            del data["mcpServers"]
    return _dump(data)
