from maxwells_demon.checks import Finding, register
from maxwells_demon.model.agent import BUILTIN_CAPABILITIES
from maxwells_demon.model.mcp import load_mcp
from maxwells_demon.resources import load_agents, load_skills

PATH = ".demon/mcp.yaml"


@register("mcp-capabilities", fast=True)
def mcp_capabilities(project) -> list[Finding]:
    cfg = load_mcp(project)
    skills = load_skills(project)
    out: list[Finding] = []

    def hint(cap: str) -> str:
        return f"demon mcp add <name> --command \"<cmd>\" --capability {cap}"

    covered = set()
    for s in skills.values():
        for cap, fb in s.needs.items():
            if fb is not None:
                covered.add(cap)
            if not cfg.providers(cap) and fb is None:
                out.append(Finding("warning", "mcp-capabilities", PATH,
                                   f"skill {s.name} needs a {cap} server and has no fallback; "
                                   + hint(cap)))
    for a in load_agents(project).values():
        if "web" in a.capabilities:  # web search is the documented fallback
            continue
        for cap in a.capabilities:
            if cap in BUILTIN_CAPABILITIES or cfg.providers(cap) or cap in covered:
                continue
            out.append(Finding("warning", "mcp-capabilities", PATH,
                               f"agent {a.name} needs a {cap} server and no skill has a "
                               f"fallback; " + hint(cap)))
    return out
