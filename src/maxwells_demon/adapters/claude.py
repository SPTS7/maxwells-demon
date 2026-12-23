"""Claude Code adapter: agents, skills, and merges into settings.json and .mcp.json."""
import json

from maxwells_demon.adapters import Rendered, adapter
from maxwells_demon.model.agent import RETURN_CONTRACT, TIERS, AgentDef
from maxwells_demon.model.mcp import McpConfig
from maxwells_demon.model.skill import SkillDef

HOOK_COMMANDS = {"SessionStart": "demon hook session-start",
                 "PreToolUse": "demon hook pre-tool-use",
                 "Stop": "demon hook stop"}
PRETOOL_MATCHER = "Edit|Write|MultiEdit|Bash|PowerShell"
BUILTIN_TOOLS = {"read": ["Read", "Grep", "Glob"], "edit": ["Edit", "Write"],
                 "shell": ["Bash"], "web": ["WebSearch", "WebFetch"]}
_DEMON_PREFIX = "demon hook "


def _scalar(v: str) -> str:
    """A YAML scalar: plain when safe, else a JSON string (valid YAML)."""
    safe = (v and v[0].isalnum() and ": " not in v and " #" not in v and not v.endswith(":")
            and v.lower() not in ("true", "false", "null", "yes", "no")
            and not v.replace(".", "").isdigit())
    return v if safe else json.dumps(v)


def front_matter(**kv: str) -> str:
    return "---\n" + "".join(f"{k}: {_scalar(v)}\n" for k, v in kv.items()) + "---\n"


def footer(agent: AgentDef, skills_dir: str) -> str:
    return (f"Skills: {skills_dir}/<name>/SKILL.md\n"
            f"May edit: {', '.join(agent.may_edit) or 'nothing'}\n"
            f"Output: {agent.output}\n{RETURN_CONTRACT}\n"
            f"Commit with the trailer `Demon-Role: {agent.name}`.\n")


def with_footer(agent: AgentDef, skills_dir: str) -> str:
    body = agent.body if agent.body.endswith("\n") else agent.body + "\n"
    return body + "\n" + footer(agent, skills_dir)


def skill_files(skills: dict[str, SkillDef], root: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for name, s in skills.items():
        for rel, text in s.files.items():
            if rel != "SKILL.md":
                out[f"{root}/{name}/{rel}"] = text
        out[f"{root}/{name}/SKILL.md"] = (
            front_matter(name=s.name, description=s.description) + s.body)
    return out


def tools_for(agent: AgentDef, mcp: McpConfig) -> list[str]:
    tools: list[str] = []

    def add(t: str) -> None:
        if t not in tools:
            tools.append(t)

    for cap, names in BUILTIN_TOOLS.items():
        if cap in agent.capabilities:
            for t in names:
                add(t)
    for cap in agent.capabilities:
        if cap in BUILTIN_TOOLS:
            continue
        for server, listed in mcp.providers(cap):
            if listed:
                for t in listed:
                    add(f"mcp__{server.name}__{t}")
            else:
                add(f"mcp__{server.name}__*")  # docs: a whole server needs the wildcard
    return tools


@adapter("claude-code")
def render(project, agents, skills, mcp) -> Rendered:
    r = Rendered(skills_dir=".claude/skills")
    for name, a in agents.items():
        r.files[f".claude/agents/{name}.md"] = front_matter(
            name=a.name, description=a.description,
            # Docs (sub-agents): an allowlist without `Skill` cannot invoke skills.
            tools=", ".join([*tools_for(a, mcp), "Skill"]), model=TIERS[a.tier],
        ) + with_footer(a, r.skills_dir)
    r.files.update(skill_files(skills, ".claude/skills"))
    return r


def _load_object(existing: str | None) -> dict:
    if existing is None:
        return {}
    try:
        data = json.loads(existing)
    except json.JSONDecodeError as e:
        raise ValueError(f"not valid JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return data


def _dump(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _is_demon(item) -> bool:
    return (isinstance(item, dict) and isinstance(item.get("command"), str)
            and item["command"].startswith(_DEMON_PREFIX))


def _hooks(data: dict) -> dict:
    hooks = data.get("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("'hooks' is not an object")
    return hooks


def _without_demon(hooks: dict, event: str) -> list:
    groups = hooks.get(event, [])
    if not isinstance(groups, list):
        raise ValueError(f"hooks.{event} is not a list")
    kept = []
    for g in groups:
        if isinstance(g, dict) and isinstance(g.get("hooks"), list):
            inner = [h for h in g["hooks"] if not _is_demon(h)]
            if len(inner) != len(g["hooks"]):
                if not inner:
                    continue
                g = {**g, "hooks": inner}
        kept.append(g)
    return kept


def strip_settings(existing: str | None) -> str | None:
    """Remove demon's hook entries (for a dropped harness); None when there is no file."""
    if existing is None:
        return None
    data = _load_object(existing)
    hooks = _hooks(data)
    changed = False
    for event in HOOK_COMMANDS:
        if event not in hooks:
            continue
        kept = _without_demon(hooks, event)
        if kept != hooks[event]:
            changed = True
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
    if changed and not hooks:
        del data["hooks"]
    return _dump(data)


def merge_settings(existing: str | None) -> str:
    data = _load_object(existing)
    hooks = _hooks(data)
    for event, command in HOOK_COMMANDS.items():
        kept = _without_demon(hooks, event)
        group: dict = {"hooks": [{"type": "command", "command": command}]}
        if event == "PreToolUse":
            group = {"matcher": PRETOOL_MATCHER, **group}
        hooks[event] = [*kept, group]
    data["hooks"] = hooks
    return _dump(data)


def merge_mcp_entries(existing: str | None, entries: dict[str, dict], owned_before: list[str],
                      where: str, *, keep_empty: bool = False) -> str | None:
    """Merge demon's `mcpServers` entries into a user-editable JSON file: drop what demon
    wrote before (`owned_before`), add `entries`, never touch other keys. None: nothing to do."""
    if existing is None and not entries and not keep_empty:
        return None
    data = _load_object(existing)
    if not entries and not owned_before and "mcpServers" not in data and not keep_empty:
        return None  # nothing of demon's to add or remove: leave the user's file alone
    servers = data.get("mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError("'mcpServers' is not an object")
    servers = {k: v for k, v in servers.items() if k not in owned_before}
    for name, entry in entries.items():
        if name in servers:
            raise ValueError(f"MCP server {name!r} already exists in {where} and is not demon's")
        servers[name] = entry
    data["mcpServers"] = servers
    return _dump(data)


def merge_mcp_json(existing: str | None, mcp: McpConfig, owned_before: list[str]) -> str | None:
    entries: dict[str, dict] = {}
    for s in mcp.servers:
        if s.command is not None:
            entries[s.name] = {"command": s.command[0], "args": s.command[1:],
                               "env": {n: "${" + n + "}" for n in s.env}}
        else:
            entries[s.name] = {"type": "http", "url": s.url}
    return merge_mcp_entries(existing, entries, owned_before, ".mcp.json")
