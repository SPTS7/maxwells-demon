from pathlib import Path

import typer

from maxwells_demon.scaffold import InitError, init_project, pdftotext_warning


def register(app: typer.Typer) -> None:
    @app.command("init")
    def init(name: str, author: str = typer.Option(
            None, "--author", help="Git identity for this project, 'Name <email>'")) -> None:
        """Create a new demon project in ./<name>."""
        try:
            proj = init_project(Path.cwd() / name, name, author)
        except InitError as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        typer.echo(f"Initialised demon project at {proj.root}")
        if author is None and proj.first_author:
            typer.echo(f"first commit authored as {proj.first_author} (git config); "
                       "use --author to choose another identity")
        if proj.hook_warning:
            typer.echo(f"warning: pre-commit hook not installed ({proj.hook_warning})", err=True)
        typer.echo(f"Next: cd {name} && claude   (the session opens the setup conversation)")
        typer.echo("Other harnesses: ask the agent to follow setup.md of the demon skill "
                   "(see AGENTS.md).")
        if warn := pdftotext_warning():
            typer.echo(f"warning: {warn}", err=True)
