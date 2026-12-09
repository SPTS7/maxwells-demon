"""MCP server declarations: presets, adding servers, capability parsing."""
from collections.abc import Callable

from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.model.mcp import McpServer, dump_mcp, load_mcp, save_mcp
from maxwells_demon.resources import data_dir


class McpError(Exception):
    pass


def presets() -> dict[str, McpServer]:
    data = read_yaml(data_dir() / "mcp_presets.yaml") or {}
    servers = [McpServer.model_validate(s) for s in data.get("servers", [])]
    return {s.name: s for s in servers}


def add_server(project, server: McpServer,
               before_write: Callable[[str], None] | None = None) -> None:
    """Append `server` and rewrite `.demon/mcp.yaml` (comments are not kept).
    `before_write` gets the new file text just before it is written."""
    cfg = load_mcp(project)
    if any(s.name == server.name for s in cfg.servers):
        raise McpError(f"server {server.name!r} is already declared in .demon/mcp.yaml")
    cfg.servers.append(server)
    text = dump_mcp(cfg)
    if before_write is not None:
        before_write(text)
    save_mcp(project, cfg, text)


def add_preset(project, name: str,
               before_write: Callable[[str], None] | None = None) -> McpServer:
    known = presets()
    if name not in known:
        raise McpError(f"unknown preset {name!r}; presets: {', '.join(known) or 'none'}")
    add_server(project, known[name], before_write)
    return known[name]


def parse_capability(arg: str) -> tuple[str, list[str]]:
    cap, _, tools = arg.partition(":")
    return cap.strip(), [t.strip() for t in tools.split(",") if t.strip()]
