"""OpenCode adapter: skills (roles as `role-<name>` skills) under .opencode/skills; MCP servers
merged into the project's opencode.json (V2 shape `mcp.servers`). AGENTS.md is read unprompted.
No subagent files (V1 and V2 formats differ, unverified which an install accepts) and no hooks
(JS/TS plugins only). See docs/harnesses.md for the sources."""
from maxwells_demon.adapters import Rendered, adapter
from maxwells_demon.adapters.claude import (
    _dump, _load_object, front_matter, skill_files, with_footer)
from maxwells_demon.model.mcp import McpConfig

SKILLS = ".opencode/skills"
CONFIG = "opencode.json"
CONFIG_JSONC = "opencode.jsonc"
SCHEMA = "https://opencode.ai/config.json"


@adapter("opencode")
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
            e: dict = {"type": "local", "command": list(s.command)}
            if s.env:
                e["environment"] = {n: "{env:" + n + "}" for n in s.env}
        else:
            e = {"type": "remote", "url": s.url}
        out[s.name] = e
    return out


def _by_hand(mcp: McpConfig, where: str, why: str) -> list[str]:
    return [f"opencode: {s.name}: add to {where} by hand ({why}): "
            + (" ".join(s.command) if s.command else s.url)
            + (f"; env {', '.join(s.env)} (as {{env:NAME}})" if s.env else "")
            + f"; capabilities {', '.join(s.capabilities)}" for s in mcp.servers]


def merge_config(existing: str | None, jsonc_exists: bool, mcp: McpConfig,
                 owned_before: list[str]) -> tuple[str | None, list[str]]:
    """Merge demon's servers into opencode.json. Returns (new text or None for "leave the
    file alone", notes). Pass an empty McpConfig to take demon's servers back out. A flat V1
    `mcp` object and an opencode.jsonc without opencode.json are never edited: notes instead."""
    if existing is None and jsonc_exists:
        return None, _by_hand(mcp, CONFIG_JSONC, "comments would be lost if demon rewrote it")
    entries = _entries(mcp)
    if existing is None and not entries:
        return None, []  # never create the file just to take servers out
    data = _load_object(existing)
    block = data.get("mcp")
    if block is not None and not isinstance(block, dict):
        raise ValueError("'mcp' is not an object")
    if any(isinstance(v, dict) and "type" in v for v in (block or {}).values()):
        return None, _by_hand(mcp, CONFIG, "it uses the flat V1 `mcp` shape, "
                              "which demon does not rewrite")
    if not entries and not owned_before:
        return None, []  # nothing of demon's to add or remove
    servers = (block or {}).get("servers", {})
    if not isinstance(servers, dict):
        raise ValueError("'mcp.servers' is not an object")
    servers = {k: v for k, v in servers.items() if k not in owned_before}
    for name, entry in entries.items():
        if name in servers:
            raise ValueError(f"MCP server {name!r} already exists in {CONFIG} and is not demon's")
        servers[name] = entry
    new_block = {**(block or {}), "servers": servers}
    if not servers:
        del new_block["servers"]
    if new_block:
        data["mcp"] = new_block
    else:
        data.pop("mcp", None)
    if entries:
        data.setdefault("$schema", SCHEMA)
    return _dump(data), []
