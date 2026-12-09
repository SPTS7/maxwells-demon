import shlex
from pathlib import Path

import typer
from pydantic import ValidationError

from maxwells_demon import mcp
from maxwells_demon.model.mcp import McpServer, load_mcp
from maxwells_demon.project import Project


def _fail(msg: str) -> None:
    typer.echo(f"error: {msg}", err=True)
    raise typer.Exit(1)


def _caps(server: McpServer) -> str:
    return "; ".join(f"{c}:{','.join(t)}" if t else c for c, t in server.capabilities.items())


def register(app: typer.Typer) -> None:
    group = typer.Typer(help="Declare MCP servers by capability.", no_args_is_help=True)
    app.add_typer(group, name="mcp")

    @group.command("add")
    def add(
        name: str = typer.Argument(..., help="A preset name, or a new server name."),
        command: str | None = typer.Option(None, "--command", help="Launch command (stdio)."),
        url: str | None = typer.Option(None, "--url", help="Server URL (http)."),
        capability: list[str] = typer.Option([], "--capability",
                                             help="<cap>[:tool,tool]; repeatable."),
        env: list[str] = typer.Option([], "--env", help="Env var NAME the server needs."),
    ) -> None:
        """Add a preset, or a custom server."""
        if any("=" in e for e in env):
            _fail("--env takes a variable name, never a value")
        proj = Project.find(Path.cwd())
        try:
            if command is None and url is None and not capability:
                server = mcp.add_preset(proj, name)
            else:
                server = McpServer(
                    name=name,
                    command=shlex.split(command) if command is not None else None,
                    url=url, env=env,
                    capabilities=dict(mcp.parse_capability(c) for c in capability))
                mcp.add_server(proj, server)
        except (mcp.McpError, ValidationError, ValueError) as e:
            _fail(" ".join(str(e).split()))
        typer.echo(f"added {server.name}; run demon sync")

    @group.command("list")
    def list_() -> None:
        """List declared servers and available presets."""
        proj = Project.find(Path.cwd())
        declared = load_mcp(proj).servers
        for s in declared:
            typer.echo(f"declared {s.name}: {_caps(s)}")
        names = {s.name for s in declared}
        for n, s in mcp.presets().items():
            if n not in names:
                typer.echo(f"preset {n}: {_caps(s)}  (demon mcp add {n})")
