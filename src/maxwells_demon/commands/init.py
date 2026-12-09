from pathlib import Path

import typer

from maxwells_demon.scaffold import init_project


def register(app: typer.Typer) -> None:
    @app.command("init")
    def init(name: str) -> None:
        """Create a new demon project in ./<name>."""
        proj = init_project(Path.cwd() / name, name)
        typer.echo(f"Initialised demon project at {proj.root}")
