from pathlib import Path

import typer

from maxwells_demon.scaffold import InitError, init_project, pdftotext_warning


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
        typer.echo(f"Next: cd {name} && claude   (the session opens the setup conversation)")
        typer.echo("Other harnesses: ask the agent to run the setup-project skill "
                   "(see AGENTS.md).")
        if warn := pdftotext_warning():
            typer.echo(f"warning: {warn}", err=True)
