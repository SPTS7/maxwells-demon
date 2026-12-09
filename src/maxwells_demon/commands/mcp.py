import os
import shlex
from pathlib import Path

import typer
from pydantic import ValidationError

from maxwells_demon import mcp, sync
from maxwells_demon.gitutil import GitError
from maxwells_demon.model.mcp import McpServer, load_mcp
from maxwells_demon.project import Project
from maxwells_demon.versioning import VersionError

# Values a preset's README asks for (mcp.yaml keeps the names only).
ENV_HINTS = {"ZOTERO_LOCAL": "true"}


def _fail(msg: str) -> None:
    typer.echo(f"error: {msg}", err=True)
    raise typer.Exit(1)


def _caps(server: McpServer) -> str:
    return "; ".join(f"{c}:{','.join(t)}" if t else c for c, t in server.capabilities.items())


def split_command(command: str) -> list[str]:
    """Split a launch command as the user's shell would (Windows: keep backslashes).

    On Windows only whole-argument double quotes are understood ("C:\\Program Files\\x.exe");
    cmd.exe escapes (^, doubled quotes, quotes inside an argument) are not: write such a
    command into `.demon/mcp.yaml` by hand as a list."""
    if os.name != "nt":
        return shlex.split(command, posix=True)
    return [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a
            for a in shlex.split(command, posix=False)]


def _sync(proj: Project) -> None:
    """Run the sync and commit it together with the new declaration."""
    try:
        plan = sync.build_plan(proj)
        for path, reason in plan.skipped:
            typer.echo(f"skipped {path}: {reason}")
        for note in plan.notes:
            typer.echo(f"note: configure by hand: {note}")
        h = sync.apply(proj, plan, also=(sync.MCP_YAML,))
    except (sync.SyncError, VersionError, GitError) as e:
        typer.echo(f"error: {e}", err=True)
        typer.echo(f"the server stays declared in {sync.MCP_YAML}; fix the above, "
                   "then run demon sync", err=True)
        raise typer.Exit(1)
    except OSError as e:
        typer.echo(f"error: sync stopped partway ({e}); the server stays declared in "
                   f"{sync.MCP_YAML}; fix the cause and run demon sync again to finish",
                   err=True)
        raise typer.Exit(1)
    if h is not None:
        typer.echo(f"synced ({h[:7]})")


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
        """Add a preset, or a custom server; then sync and commit.

        Rewrites .demon/mcp.yaml from its parsed contents: comments are not kept."""
        if any("=" in e for e in env):
            _fail("--env takes a variable name, never a value")
        preset = command is None and url is None and not capability
        if preset and env:
            _fail("--env is for a custom server (--command or --url with --capability); "
                  "a preset declares its own env vars")
        proj = Project.find(Path.cwd())
        # Hand edits would be lost (the file is rewritten from the model) and then swept
        # into the sync commit, so they must be committed or discarded first. A file left
        # by an earlier add that died before its commit is demon's own: carry on.
        try:
            edited = sync.uncommitted(proj, [sync.MCP_YAML])
            journal = sync.journal_read(proj)
        except GitError as e:
            _fail(str(e))
        if edited and not (sync.MCP_YAML in journal
                           and sync.disk_hash(proj, sync.MCP_YAML) == journal[sync.MCP_YAML]):
            _fail(f"commit or discard your edits to {sync.MCP_YAML} first "
                  "(demon mcp add rewrites it and does not keep comments)")
        before: dict[str, str] | None = None

        def record(text: str) -> None:
            # Listed (with the hash of what is written) before the write, so a sync that
            # fails afterwards still commits the declaration on the next `demon sync`.
            nonlocal before
            before = sync.journal_add(proj, {sync.MCP_YAML: sync.sha256_text(text)})

        try:
            if preset:
                server = mcp.add_preset(proj, name, record)
            else:
                server = McpServer(
                    name=name,
                    command=split_command(command) if command is not None else None,
                    url=url, env=env,
                    capabilities=dict(mcp.parse_capability(c) for c in capability))
                mcp.add_server(proj, server, record)
        except (mcp.McpError, ValidationError, ValueError) as e:
            _fail(" ".join(str(e).split()))  # raised before anything was recorded or written
        except OSError as e:
            if before is not None:
                sync.journal_restore(proj, before)
            _fail(f"cannot write {sync.MCP_YAML} ({e}); nothing was changed")
        typer.echo(f"added {server.name}")
        for var in server.env:
            value = f"={ENV_HINTS[var]}" if var in ENV_HINTS else ""
            typer.echo(f"you must set {var}{value} in the environment the agent starts from "
                       "(demon stores only its name)")
        _sync(proj)

    @group.command("list")
    def list_() -> None:
        """List declared servers and available presets."""
        proj = Project.find(Path.cwd())
        try:
            declared = load_mcp(proj).servers
        except ValueError as e:
            _fail(" ".join(str(e).split()))
        for s in declared:
            typer.echo(f"declared {s.name}: {_caps(s)}")
        names = {s.name for s in declared}
        for n, s in mcp.presets().items():
            if n not in names:
                typer.echo(f"preset {n}: {_caps(s)}  (demon mcp add {n})")
