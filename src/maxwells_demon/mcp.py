"""MCP server declarations: presets, adding servers, capability parsing."""
from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.model.mcp import McpServer, load_mcp, save_mcp
from maxwells_demon.resources import data_dir


class McpError(Exception):
    pass


def presets() -> dict[str, McpServer]:
    data = read_yaml(data_dir() / "mcp_presets.yaml") or {}
    servers = [McpServer.model_validate(s) for s in data.get("servers", [])]
    return {s.name: s for s in servers}


def add_server(project, server: McpServer) -> None:
    cfg = load_mcp(project)
    if any(s.name == server.name for s in cfg.servers):
        raise McpError(f"server {server.name!r} is already declared in .demon/mcp.yaml")
    cfg.servers.append(server)
    save_mcp(project, cfg)


def add_preset(project, name: str) -> McpServer:
    known = presets()
    if name not in known:
        raise McpError(f"unknown preset {name!r}; presets: {', '.join(known) or 'none'}")
    add_server(project, known[name])
    return known[name]


def parse_capability(arg: str) -> tuple[str, list[str]]:
    cap, _, tools = arg.partition(":")
    return cap.strip(), [t.strip() for t in tools.split(",") if t.strip()]
