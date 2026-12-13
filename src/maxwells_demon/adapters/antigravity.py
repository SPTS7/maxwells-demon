"""Antigravity adapter: skills (roles as `role-<name>` skills) under .agents/skills; MCP servers
merged into .agents/mcp_config.json. AGENTS.md is read unprompted. No hooks, no native
subagents: their formats are unverified (see docs/harnesses.md)."""
from maxwells_demon.adapters import Rendered, adapter
from maxwells_demon.adapters.claude import front_matter, merge_mcp_entries, skill_files, with_footer
from maxwells_demon.model.mcp import McpConfig

SKILLS = ".agents/skills"
MCP_FILE = ".agents/mcp_config.json"


@adapter("antigravity")
def render(project, agents, skills, mcp) -> Rendered:
    r = Rendered(skills_dir=SKILLS)
    r.files.update(skill_files(skills, SKILLS))
    for name, a in agents.items():
        r.files[f"{SKILLS}/role-{name}/SKILL.md"] = front_matter(
            name=f"role-{name}",
            description=f"Use when acting as the {name} role: {a.description}"
        ) + with_footer(a, SKILLS)
    for s in mcp.servers:
        if s.env:  # whether ${VAR} is expanded in env values is unverified: configure by hand
            where = " ".join(s.command) if s.command else s.url
            r.notes.append(f"{s.name}: add to {MCP_FILE} by hand ({where}); "
                           f"env {', '.join(s.env)}; capabilities {', '.join(s.capabilities)}")
    return r


def _entries(mcp: McpConfig) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for s in mcp.servers:
        if s.env:
            continue
        if s.command is not None:
            out[s.name] = {"command": s.command[0], "args": s.command[1:]}
        else:
            out[s.name] = {"serverUrl": s.url}
    return out


def merge_mcp(existing: str | None, mcp: McpConfig, owned_before: list[str]) -> str | None:
    return merge_mcp_entries(existing, _entries(mcp), owned_before, MCP_FILE)
