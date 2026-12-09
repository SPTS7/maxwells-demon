from pathlib import Path

import typer

from maxwells_demon import runs
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    @app.command("run")
    def run(
        study_id: str,
        command: list[str] = typer.Argument(..., help="Command to run, after `--`."),
        exploratory: bool = typer.Option(False, "--exploratory",
                                         help="Exploratory run: dirty tree allowed, never confirms."),
        no_cache: bool = typer.Option(False, "--no-cache", help="Ignore the run cache."),
    ) -> None:
        """Run a command for a study, recording provenance and using the cache."""
        proj = Project.find(Path.cwd())
        try:
            meta = runs.run_study(proj, study_id, command, exploratory, no_cache)
        except runs.RunError as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        typer.echo(f"run {meta.run_id} ({meta.mode})")
