from pathlib import Path

import typer

from maxwells_demon import transitions
from maxwells_demon.gitutil import GitError
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    sub = typer.Typer(help="Move a study on: analysed, reviewed, close.", no_args_is_help=True)
    app.add_typer(sub, name="study")

    def _advance(study_id: str, to: str, verdict: str | None = None) -> str:
        proj = Project.find(Path.cwd())
        try:
            sha = transitions.advance(proj, study_id, to, verdict)
        except (transitions.TransitionError, GitError) as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        typer.echo(f"{study_id} {to} ({sha[:8]})")
        return sha

    @sub.command("analysed")
    def analysed(study_id: str = typer.Argument(..., metavar="SID"),
                 verdict: str = typer.Option(..., "--verdict",
                                             help="supported, refuted or inconclusive")) -> None:
        """Record the verdict once the confirmatory runs are analysed (needs verdict.md)."""
        _advance(study_id, "analysed", verdict)

    @sub.command("reviewed")
    def reviewed(study_id: str = typer.Argument(..., metavar="SID")) -> None:
        """Mark the analysed study as reviewed (needs a committed passed review)."""
        _advance(study_id, "reviewed")

    @sub.command("close")
    def close(study_id: str = typer.Argument(..., metavar="SID"),
              verdict: str = typer.Option(None, "--verdict",
                                          help="supported, refuted or inconclusive")) -> None:
        """Close a study with its verdict (needs verdict.md and a confirmatory run). With
        `review.policy: each`, close a reviewed study."""
        _advance(study_id, "closed", verdict)
        if Project.find(Path.cwd()).config.review.policy == "each":
            typer.echo(f"ask the user to run: demon approve {study_id}")
