from pathlib import Path

import typer

from maxwells_demon.scaffold import InitError, init_project


def register(app: typer.Typer) -> None:
    @app.command("init")
    def init(name: str) -> None:
        """Create a new demon project in ./<name>."""
        try:
            proj = init_project(Path.cwd() / name, name)
        except InitError as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        typer.echo(f"Initialised demon project at {proj.root}")
        if proj.hook_warning:
            typer.echo(f"warning: pre-commit hook not installed ({proj.hook_warning})", err=True)
