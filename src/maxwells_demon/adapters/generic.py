"""Generic adapter: skills (roles included) under .agents/skills; MCP is configured by hand."""
from maxwells_demon.adapters import Rendered, adapter
from maxwells_demon.adapters.claude import front_matter, skill_files, with_footer


@adapter("generic")
def render(project, agents, skills, mcp) -> Rendered:
    r = Rendered(skills_dir=".agents/skills")
    r.files.update(skill_files(skills, ".agents/skills"))
    for name, a in agents.items():
        r.files[f".agents/skills/role-{name}/SKILL.md"] = front_matter(
            name=f"role-{name}",
            description=f"Use when acting as the {name} role: {a.description}") + with_footer(a, r.skills_dir)
    for s in mcp.servers:
        where = " ".join(s.command) if s.command else s.url
        env = ", ".join(s.env) or "none"
        r.notes.append(f"{s.name}: configure by hand: {where}; env {env}; capabilities {', '.join(s.capabilities)}")
    return r
