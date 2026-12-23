import sys
from pathlib import Path

import typer

from maxwells_demon import approve as core
from maxwells_demon.gitutil import GitError
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    @app.command("approve")
    def approve(target_id: str = typer.Argument(..., metavar="ID")) -> None:
        """Record human sign-off for a paper (or one study or claim) (interactive only)."""
        proj = Project.find(Path.cwd())
        try:
            sha = core.approve(proj, target_id, stdin=sys.stdin, input_fn=input)
        except (core.ApproveError, GitError) as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        typer.echo(f"approved {target_id} ({sha[:8]})")
